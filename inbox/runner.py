"""受け取りフォルダから保管庫へ、1回分取り込む（設計書 6）。

1つのメモの順番：検査 → 形 → 99_受信箱 → 03_決まったこと → 台帳 → 「取り込み済み」へ移す。
途中で止まっても、次の回にやり直して二重にならない（ノートは同じ中身なら作らない・03 は印があれば足さない）。
"""
from __future__ import annotations

import datetime
import hashlib
import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .ledger import Entry, Ledger
from .memo import parse_memo
from .secrets import SecretCheckUnavailable, has_secret
from .vault import append_decisions, decision_line, write_inbox_note

ITEM_ID_ATTR = "com.google.drivefs.item-id#S"     # Google ドライブの番号（Mac の拡張属性）
WAIT_SECONDS = 120                                 # 書き換えから2分たっていないものは次の回
MAX_BYTES = 204800                                 # 200KB より大きいものは要確認
READABLE = (".md", ".txt")
DONE_DIR = "取り込み済み"
HOLD_DIR = "要確認"
INBOX_DIR = "99_受信箱"
DECISIONS_FILE = "03_決まったこと.md"
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass
class Paths:
    drop: Path          # 受け取りフォルダ（Google ドライブ）
    vault: Path         # 保管庫「まさしの箱」
    ledger: Path        # 取り込み台帳.jsonl
    log: Path           # import.log
    scan_tool: Path     # 秘密の検査の道具


@dataclass
class RunResult:
    ok: bool = True
    imported: list[str] = field(default_factory=list)            # 取り込んだノート名
    decisions_added: int = 0                                      # 03 に足した行
    held: list[tuple[str, str]] = field(default_factory=list)     # 要確認へ移した（元の名前, 理由）
    malformed: list[str] = field(default_factory=list)            # 形が違うので 99 にだけ入れたノート名
    duplicates: list[str] = field(default_factory=list)           # 二重なので取り込まなかった元の名前
    unreadable: list[str] = field(default_factory=list)           # .gdoc など、中身が Mac に届かない形
    waiting: list[str] = field(default_factory=list)              # 書き換えから2分たっていない
    errors: list[str] = field(default_factory=list)


def read_item_id(path: Path) -> str | None:
    """Google ドライブの番号を読む。読めなければ None（macOS の Python には os.getxattr が無いので xattr の命令で）。"""
    try:
        out = subprocess.run(["xattr", "-p", ITEM_ID_ATTR, str(path)], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    value = out.stdout.strip()
    return value if out.returncode == 0 and value else None


def _move(path: Path, dest_dir: Path) -> Path:
    """消さずに移す。同じ名前があれば _2、_3 … を付ける。"""
    dest_dir.mkdir(exist_ok=True)
    target = dest_dir / path.name
    n = 2
    while target.exists():
        target = dest_dir / f"{path.stem}_{n}{path.suffix}"
        n += 1
    os.rename(path, target)
    return target


def _sha_of_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_log(paths: Paths, lines: list[str]) -> None:
    with open(paths.log, "a", encoding="utf-8") as f:
        f.write("".join(line + "\n" for line in lines))


def _fail(paths: Paths, result: RunResult, stamp: str, message: str) -> RunResult:
    result.ok = False
    result.errors.append(message)
    _write_log(paths, [f"{stamp} NG {message}"])
    return result


class _Run:
    def __init__(self, paths: Paths, now: datetime.datetime, result: RunResult):
        self.paths = paths
        self.now = now
        self.stamp = now.strftime("%Y-%m-%d %H:%M")
        self.result = result
        self.ledger = Ledger(paths.ledger)
        self.inbox = paths.vault / INBOX_DIR
        self.decisions_file = paths.vault / DECISIONS_FILE

    def _hold(self, path: Path, name: str, sha: str, item_id: str | None, reason: str) -> None:
        _move(path, self.paths.drop / HOLD_DIR)
        self.ledger.add(Entry(item_id=item_id, name=name, sha256=sha, at=self.stamp, status="要確認", reason=reason))
        self.result.held.append((name, reason))

    def _done(self, path: Path, name: str) -> None:
        try:
            _move(path, self.paths.drop / DONE_DIR)
        except OSError as e:          # 台帳があるので二重にはならない。報告にだけ出す
            self.result.errors.append(f"{name}：「{DONE_DIR}」へ移せませんでした（{e}）")

    def one(self, path: Path, name: str) -> None:
        st = path.stat()
        if self.now.timestamp() - st.st_mtime < WAIT_SECONDS:
            self.result.waiting.append(name)
            return
        item_id = read_item_id(path)
        if st.st_size > MAX_BYTES:        # 全部は読まずに、指紋だけ少しずつ計って要確認へ
            self._hold(path, name, _sha_of_file(path), item_id, "大きすぎる")
            return
        data = path.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        prev = self.ledger.same(item_id, name, sha)
        if prev and prev.status != "要確認":
            self._done(path, name)            # もう取り込み済み。移すだけ
            return
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            self._hold(path, name, sha, item_id, "文字が読めない")
            return
        dup = self.ledger.by_sha(sha)
        if dup and dup.status in ("取り込んだ", "形が違う"):
            # 元のメモの決まりを引き継ぐ（このメモがあとで書き足されたとき、同じ決まりを 03 に二度足さないため）
            self.ledger.add(Entry(item_id=item_id, name=name, sha256=sha, at=self.stamp, status="二重",
                                  decisions=sorted(self.ledger.decisions_of(dup.item_id, dup.name)),
                                  reason=f"{dup.name} と同じ中身"))
            self.result.duplicates.append(name)
            self._done(path, name)
            return
        if has_secret(text, self.paths.scan_tool):
            self._hold(path, name, sha, item_id, "パスワードや鍵のようなもの")
            return
        memo = parse_memo(text)
        stem = write_inbox_note(self.inbox, name, text, self.stamp)
        added: list[str] = []
        if memo.ok:
            prior = self.ledger.decisions_of(item_id, name)
            added = list(dict.fromkeys(d for d in memo.decisions if d not in prior))   # 同じ決まりは1つに
            date = memo.date if memo.date and DATE.match(memo.date) else self.now.strftime("%Y-%m-%d")
            lines = [decision_line(d, date, memo.chat, memo.company, stem) for d in added]
            self.result.decisions_added += append_decisions(self.decisions_file, lines)
            self.result.imported.append(stem)
        else:
            self.result.malformed.append(stem)
        self.ledger.add(Entry(item_id=item_id, name=name, sha256=sha, at=self.stamp,
                              status="取り込んだ" if memo.ok else "形が違う", note=stem, decisions=added))
        self._done(path, name)


def run_once(paths: Paths, now: datetime.datetime) -> RunResult:
    result = RunResult()
    stamp = now.strftime("%Y-%m-%d %H:%M")
    if not paths.drop.is_dir():
        return _fail(paths, result, stamp, f"受け取りフォルダが見つかりません（{paths.drop}）")
    if not (paths.vault / INBOX_DIR).is_dir() or not (paths.vault / DECISIONS_FILE).is_file():
        return _fail(paths, result, stamp, f"保管庫が見つかりません（{paths.vault}）")
    if not paths.scan_tool.is_file():
        return _fail(paths, result, stamp, f"秘密の検査の道具が見つかりません（{paths.scan_tool}）")
    run = _Run(paths, now, result)
    for path in sorted(paths.drop.iterdir()):
        name = unicodedata.normalize("NFC", path.name)
        if path.is_dir() or name.startswith((".", "~$")):
            continue
        if path.suffix.lower() not in READABLE:
            result.unreadable.append(name)
            continue
        try:
            run.one(path, name)
        except SecretCheckUnavailable as e:
            return _fail(paths, result, stamp, str(e))
        except Exception as e:  # 1つのメモの失敗で、ほかのメモを止めない
            result.errors.append(f"{name}：{e}")
    lines = [f"{stamp} OK 取り込み{len(result.imported)} 決まったこと{result.decisions_added} "
             f"要確認{len(result.held)} 形が違う{len(result.malformed)} 二重{len(result.duplicates)} "
             f"待ち{len(result.waiting)} 読めない形{len(result.unreadable)} エラー{len(result.errors)}"]
    lines += [f"{stamp} 読めない形 {n}" for n in result.unreadable]      # 毎日の報告のまとめに出すため
    lines += [f"{stamp} エラー {e}" for e in result.errors]
    _write_log(paths, lines)
    return result
