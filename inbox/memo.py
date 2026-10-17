"""ChatGPT のメモの形を読む。

形（設計書 5）：
  先頭の --- と --- の間に「日時」「会話」「会社」
  # 題名
  ## 決まったこと（1行に1件）／## 進み／## 残り
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

DECISIONS_HEADING = "決まったこと"
BULLET = re.compile(r"^(?:- |\* |・)\s*")
NONE_WORDS = {"なし", "ありません", "特になし"}


@dataclass(frozen=True)
class Memo:
    ok: bool                       # 形が合っているか（先頭の --- の囲みと「決まったこと」の見出しがある）
    when: str | None = None        # 「日時」（例：2026-10-17 09:30）
    date: str | None = None        # 「日時」の日付の部分
    chat: str | None = None        # 「会話」
    company: str | None = None     # 「会社」
    title: str | None = None       # 最初の「# 」の行
    decisions: list[str] = field(default_factory=list)


def _front_matter(lines: list[str]) -> tuple[dict[str, str] | None, int]:
    """先頭の --- の囲みを読む。囲みが無ければ (None, 0)。返す数は本文が始まる行。"""
    if not lines or lines[0].strip() != "---":
        return None, 0
    items: dict[str, str] = {}
    for i in range(1, len(lines)):
        line = lines[i]
        if line.strip() == "---":
            return items, i + 1
        m = re.match(r"^\s*([^:：]+?)\s*[:：]\s*(.*?)\s*$", line)
        if m:
            items[m.group(1)] = m.group(2)
    return None, 0          # 閉じの --- が無い


def _decisions(lines: list[str]) -> list[str] | None:
    """「## 決まったこと」の下の行を拾う。見出しが無ければ None。"""
    start = None
    for i, line in enumerate(lines):
        if line.startswith("## ") and line[3:].strip() == DECISIONS_HEADING:
            start = i + 1
            break
    if start is None:
        return None
    items: list[str] = []
    for line in lines[start:]:
        if line.startswith("#"):
            break
        if BULLET.match(line):
            items.append(BULLET.sub("", line, count=1).strip())
        elif line.strip() and line[:1].isspace() and items:
            items[-1] = f"{items[-1]} {line.strip()}"     # 字下げの続きの行は前の行につなぐ
    return [x for x in items if x and x.rstrip("。.") not in NONE_WORDS]


def parse_memo(text: str) -> Memo:
    lines = text.splitlines()
    front, body_start = _front_matter(lines)
    body = lines[body_start:]
    title = next((ln[2:].strip() for ln in body if ln.startswith("# ")), None)
    decisions = _decisions(body)
    if front is None or decisions is None:
        return Memo(ok=False, title=title)
    when = front.get("日時") or None
    date = when.split()[0] if when else None
    return Memo(ok=True, when=when, date=date, chat=front.get("会話") or None,
                company=front.get("会社") or None, title=title, decisions=decisions)
