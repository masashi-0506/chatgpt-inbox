"""ChatGPT のメモの形を読む部分の試験。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from inbox.memo import parse_memo  # noqa: E402

WELL_FORMED = """---
種類: ChatGPTの記録
日時: 2026-10-17 09:30
会話: 受け取りの相談
会社: 個人
---
# 受け取りの決まり

## 決まったこと
- 受け取りフォルダから保管庫に取り込む
- 取り込むのは12時と18時
## 進み
- 試しのメモができた
## 残り
- 本物で確かめる
"""


def memo_with_decisions(lines: str) -> str:
    return f"---\n日時: 2026-10-17 09:30\n---\n# 題\n\n## 決まったこと\n{lines}\n## 進み\n- 進みの行\n"


class ParseMemoTest(unittest.TestCase):
    def test_well_formed(self):
        m = parse_memo(WELL_FORMED)
        self.assertTrue(m.ok)
        self.assertEqual(m.when, "2026-10-17 09:30")
        self.assertEqual(m.date, "2026-10-17")
        self.assertEqual(m.chat, "受け取りの相談")
        self.assertEqual(m.company, "個人")
        self.assertEqual(m.title, "受け取りの決まり")
        self.assertEqual(m.decisions, ["受け取りフォルダから保管庫に取り込む", "取り込むのは12時と18時"])

    def test_fullwidth_colon(self):
        m = parse_memo(WELL_FORMED.replace("日時: ", "日時：").replace("会話: ", "会話："))
        self.assertEqual(m.when, "2026-10-17 09:30")
        self.assertEqual(m.chat, "受け取りの相談")

    def test_bullets_and_continuation(self):
        m = parse_memo(memo_with_decisions("- あ\n* い\n・う\n- え\n  えの続き"))
        self.assertEqual(m.decisions, ["あ", "い", "う", "え えの続き"])

    def test_none_items_skipped(self):
        m = parse_memo(memo_with_decisions("- なし\n- ありません。\n- 特になし"))
        self.assertTrue(m.ok)
        self.assertEqual(m.decisions, [])

    def test_section_ends_at_next_heading(self):
        m = parse_memo(memo_with_decisions("- 決めた"))
        self.assertEqual(m.decisions, ["決めた"])

    def test_no_front_matter(self):
        m = parse_memo("# 題\n\n## 決まったこと\n- 決めた\n")
        self.assertFalse(m.ok)

    def test_no_decisions_heading(self):
        m = parse_memo("---\n日時: 2026-10-17 09:30\n---\n# 題\n\n## 進み\n- 進んだ\n")
        self.assertFalse(m.ok)

    def test_plain_text(self):
        m = parse_memo("これは ChatGPT から保管庫への受け取りの試しです。")
        self.assertFalse(m.ok)
        self.assertEqual(m.decisions, [])


if __name__ == "__main__":
    unittest.main()
