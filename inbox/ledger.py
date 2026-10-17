"""取り込みの台帳（同じメモを2回入れないため）。1件1行の JSON。"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

STATUSES = ("取り込んだ", "要確認", "形が違う", "二重")


@dataclass
class Entry:
    item_id: str | None            # Google ドライブの番号（読めなければ None）
    name: str                      # 元のファイル名（NFC）
    sha256: str                    # 中身の指紋
    at: str                        # 取り込んだ日時（YYYY-MM-DD HH:MM）
    status: str                    # STATUSES のどれか
    note: str | None = None        # 作った 99_受信箱 のノート名
    decisions: list[str] = field(default_factory=list)   # 03 に足した「決まったこと」の文
    reason: str | None = None      # 要確認・二重などの理由


class Ledger:
    def __init__(self, path: Path):
        self.path = Path(path)

    def entries(self) -> list[Entry]:
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []
        out: list[Entry] = []
        for line in lines:
            try:
                out.append(Entry(**json.loads(line)))
            except (ValueError, TypeError):
                continue        # 壊れた行は飛ばす（ほかの行は読む）
        return out

    def add(self, entry: Entry) -> None:
        line = json.dumps(asdict(entry), ensure_ascii=False) + "\n"
        if self.path.exists() and self.path.stat().st_size > 0:
            with open(self.path, "rb") as f:
                f.seek(-1, 2)
                if f.read(1) != b"\n":
                    line = "\n" + line     # 前の行が途中で切れていても、この記録は別の行にする
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(line)

    @staticmethod
    def _same_source(e: Entry, item_id: str | None, name: str) -> bool:
        return e.item_id == item_id if item_id else (e.item_id is None and e.name == name)

    def same(self, item_id: str | None, name: str, sha256: str) -> Entry | None:
        """同じメモ（番号があれば番号、無ければ名前）で同じ中身のものが台帳にあるか。"""
        for e in self.entries():
            if e.sha256 == sha256 and self._same_source(e, item_id, name):
                return e
        return None

    def by_sha(self, sha256: str) -> Entry | None:
        return next((e for e in self.entries() if e.sha256 == sha256), None)

    def decisions_of(self, item_id: str | None, name: str) -> set[str]:
        """そのメモから前に 03 に足した文。"""
        return {d for e in self.entries() if self._same_source(e, item_id, name) for d in e.decisions}

    def since(self, at: str) -> list[Entry]:
        return [e for e in self.entries() if e.at > at]
