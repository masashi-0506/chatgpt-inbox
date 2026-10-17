"""保管庫の 99_受信箱 と 03_決まったこと に書く部分の試験。"""
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from inbox.vault import append_decisions, decision_line, note_stem, write_inbox_note  # noqa: E402

HEADER = "> ChatGPT から自動で取り込んだメモ（取り込み：2026-10-17 12:00・元のファイル：x.md）"


class NoteStemTest(unittest.TestCase):
    def test_note_stem(self):
        self.assertEqual(note_stem("2026-10-17_0930_題名.md"), "ChatGPT_2026-10-17_0930_題名")
        self.assertEqual(note_stem("メモ.txt"), "ChatGPT_メモ")
        nfd = unicodedata.normalize("NFD", "ガイド.md")
        self.assertEqual(note_stem(nfd), unicodedata.normalize("NFC", "ChatGPT_ガイド"))


class InboxNoteTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.inbox = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_write_new_note(self):
        stem = write_inbox_note(self.inbox, "x.md", "本文です。\n", "2026-10-17 12:00")
        self.assertEqual(stem, "ChatGPT_x")
        text = (self.inbox / "ChatGPT_x.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith(HEADER + "\n\n"))
        self.assertIn("本文です。\n", text)

    def test_header_goes_after_front_matter(self):
        body = "---\n日時: 2026-10-17 09:30\n---\n# 題\n"
        write_inbox_note(self.inbox, "x.md", body, "2026-10-17 12:00")
        text = (self.inbox / "ChatGPT_x.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n日時: 2026-10-17 09:30\n---\n" + HEADER + "\n\n# 題\n"))

    def test_same_content_reuses(self):
        write_inbox_note(self.inbox, "x.md", "本文\n", "2026-10-17 12:00")
        stem = write_inbox_note(self.inbox, "x.md", "本文\n", "2026-10-17 18:00")
        self.assertEqual(stem, "ChatGPT_x")
        self.assertEqual(sorted(p.name for p in self.inbox.iterdir()), ["ChatGPT_x.md"])
        self.assertIn("取り込み：2026-10-17 12:00", (self.inbox / "ChatGPT_x.md").read_text(encoding="utf-8"))

    def test_crlf_same_content_reuses(self):
        # Windows 式の改行（CRLF）のメモでも、同じ中身なら作り直さない
        self.assertEqual(write_inbox_note(self.inbox, "x.md", "一\r\n二\r\n", "2026-10-17 12:00"), "ChatGPT_x")
        self.assertEqual(write_inbox_note(self.inbox, "x.md", "一\r\n二\r\n", "2026-10-17 18:00"), "ChatGPT_x")
        self.assertEqual(sorted(p.name for p in self.inbox.iterdir()), ["ChatGPT_x.md"])

    def test_different_content_gets_suffix(self):
        write_inbox_note(self.inbox, "x.md", "一\n", "2026-10-17 12:00")
        self.assertEqual(write_inbox_note(self.inbox, "x.md", "二\n", "2026-10-17 12:00"), "ChatGPT_x_2")
        self.assertEqual(write_inbox_note(self.inbox, "x.md", "三\n", "2026-10-17 12:00"), "ChatGPT_x_3")
        self.assertIn("一\n", (self.inbox / "ChatGPT_x.md").read_text(encoding="utf-8"))
        self.assertIn("二\n", (self.inbox / "ChatGPT_x_2.md").read_text(encoding="utf-8"))


class DecisionLineTest(unittest.TestCase):
    def test_decision_line_full(self):
        self.assertEqual(
            decision_line("A にする", "2026-10-17", "受け取りの相談", "ヒューマンリレーションズ", "ChatGPT_x"),
            "- 2026-10-17（ChatGPT から自動）：A にする（まさしさん。ChatGPT の会話「受け取りの相談」・"
            "ヒューマンリレーションズの仕事。元のメモ：[[ChatGPT_x]]）")

    def test_decision_line_personal_and_no_chat(self):
        for company in ("個人", "なし", None, ""):
            self.assertEqual(
                decision_line("A にする", "2026-10-17", None, company, "ChatGPT_x"),
                "- 2026-10-17（ChatGPT から自動）：A にする（まさしさん。ChatGPT。元のメモ：[[ChatGPT_x]]）")


class AppendDecisionsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.file = Path(self._tmp.name) / "03_決まったこと.md"

    def tearDown(self):
        self._tmp.cleanup()

    def test_append_adds_newline_first(self):
        self.file.write_text("# 決まったこと\n- 前の行", encoding="utf-8")
        line = decision_line("A", "2026-10-17", None, None, "ChatGPT_x")
        self.assertEqual(append_decisions(self.file, [line]), 1)
        self.assertEqual(self.file.read_text(encoding="utf-8"), f"# 決まったこと\n- 前の行\n{line}\n")

    def test_append_skips_lines_already_present(self):
        line = decision_line("A", "2026-10-17", None, None, "ChatGPT_x")
        self.file.write_text(f"# 決まったこと\n{line}\n", encoding="utf-8")
        before = self.file.read_text(encoding="utf-8")
        self.assertEqual(append_decisions(self.file, [line]), 0)
        self.assertEqual(self.file.read_text(encoding="utf-8"), before)

    def test_append_resumes_partial(self):
        # 足している途中で止まり、1行目だけ書けていた → 残りの行だけを足す
        a = decision_line("A", "2026-10-17", None, None, "ChatGPT_x")
        b = decision_line("B", "2026-10-17", None, None, "ChatGPT_x")
        self.file.write_text(f"# 決まったこと\n{a}\n", encoding="utf-8")
        self.assertEqual(append_decisions(self.file, [a, b]), 1)
        self.assertEqual(self.file.read_text(encoding="utf-8"), f"# 決まったこと\n{a}\n{b}\n")

    def test_same_decision_other_date_not_added(self):
        # 日時の無いメモをやり直した日が変わっても、同じメモの同じ決まりは足さない
        self.file.write_text("# 決まったこと\n", encoding="utf-8")
        append_decisions(self.file, [decision_line("A", "2026-10-17", None, None, "ChatGPT_x")])
        self.assertEqual(append_decisions(self.file, [decision_line("A", "2026-10-18", None, None, "ChatGPT_x")]), 0)
        self.assertEqual(append_decisions(self.file, [decision_line("A", "2026-10-18", None, None, "ChatGPT_y")]), 1)

    def test_marker_not_confused_by_brackets(self):
        self.file.write_text("# 決まったこと\n", encoding="utf-8")
        line = decision_line("[[別のノート]] と ChatGPT_y の話", "2026-10-17", None, None, "ChatGPT_x")
        append_decisions(self.file, [line])
        self.assertEqual(append_decisions(self.file, [line]), 0)
        other = decision_line("C", "2026-10-17", None, None, "ChatGPT_y")
        self.assertEqual(append_decisions(self.file, [other]), 1)


if __name__ == "__main__":
    unittest.main()
