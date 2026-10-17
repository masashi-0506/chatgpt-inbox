"""保管庫「まさしの箱」に書く：99_受信箱 のノートと、03_決まったこと の最後の行。

ほかのノートは書き換えない。前からある中身は1文字も変えない（03 は最後に足すだけ）。
"""
from __future__ import annotations

import os
import tempfile
import unicodedata
from pathlib import Path

NOTE_PREFIX = "ChatGPT_"
HEADER_START = "> ChatGPT から自動で取り込んだメモ"
NO_COMPANY = {"", "個人", "なし"}
AUTO_TAG = "（ChatGPT から自動）："


def note_stem(source_name: str) -> str:
    """元のファイル名から、99_受信箱 のノート名（拡張子なし）を作る。"""
    name = unicodedata.normalize("NFC", source_name)
    for ext in (".md", ".txt"):
        if name.endswith(ext):
            name = name[: -len(ext)]
            break
    return NOTE_PREFIX + name


def _with_header(body: str, header: str) -> str:
    """取り込みの1行を足す。先頭が --- の囲みなら、Obsidian の項目の表示を壊さないよう囲みのすぐ後に入れる。"""
    lines = body.splitlines(keepends=True)
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                head = "".join(lines[: i + 1])
                if not head.endswith("\n"):
                    head += "\n"
                return head + header + "\n\n" + "".join(lines[i + 1:])
    return header + "\n\n" + body


def _without_header(text: str) -> str:
    """ノートから取り込みの1行（とその後の空行）を除いて、元の本文に戻す。"""
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith(HEADER_START):
            rest = lines[i + 1:]
            if rest and rest[0].strip() == "":
                rest = rest[1:]
            return "".join(lines[:i] + rest)
    return text


def _write_atomic(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".取り込み中_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_inbox_note(inbox_dir: Path, source_name: str, body: str, imported_at: str) -> str:
    """99_受信箱 にノートを作り、使ったノート名（拡張子なし）を返す。
    同じ名前で同じ中身があれば作り直さない。中身が違えば _2、_3 … を付ける。"""
    body = body.replace("\r\n", "\n").replace("\r", "\n")   # 改行の形をそろえる（読み直すときと同じ形にする）
    base = note_stem(source_name)
    header = f"{HEADER_START}（取り込み：{imported_at}・元のファイル：{unicodedata.normalize('NFC', source_name)}）"
    n = 1
    while True:
        stem = base if n == 1 else f"{base}_{n}"
        path = inbox_dir / f"{stem}.md"
        if not path.exists():
            _write_atomic(path, _with_header(body, header))
            return stem
        if _without_header(path.read_text(encoding="utf-8")) == body:
            return stem
        n += 1


def decision_line(decision: str, date: str, chat: str | None, company: str | None, stem: str) -> str:
    """03_決まったこと に足す1行。"""
    source = f"ChatGPT の会話「{chat}」" if chat else "ChatGPT"
    work = "" if (company or "") in NO_COMPANY else f"・{company}の仕事"
    return f"- {date}{AUTO_TAG}{decision}（まさしさん。{source}{work}。{marker(stem)}）"


def marker(stem: str) -> str:
    """03 の行の最後にある、元のメモの印。"""
    return f"元のメモ：[[{stem}]]"


def _identity(line: str) -> str:
    """同じ決まりかどうかを見る部分：日付を除いた「決まりの文＋元のメモの印」（やり直した日が違っても同じとみなす）。"""
    return line.split(AUTO_TAG, 1)[1] if AUTO_TAG in line else line


def append_decisions(decisions_file: Path, lines: list[str]) -> int:
    """03_決まったこと の最後に行を足し、足した行数を返す。
    同じ決まり（日付を除いて同じ行）がもうあれば足さない（途中で止まったあとにやり直しても、残りの行だけが足される）。"""
    text = decisions_file.read_text(encoding="utf-8")
    seen = {_identity(line) for line in text.splitlines()}
    new = []
    for line in lines:
        if _identity(line) not in seen:
            seen.add(_identity(line))
            new.append(line)
    if not new:
        return 0
    with open(decisions_file, "a", encoding="utf-8") as f:
        if text and not text.endswith("\n"):
            f.write("\n")
        f.write("".join(line + "\n" for line in new))
    return len(new)
