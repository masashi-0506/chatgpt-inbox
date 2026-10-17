"""取り込みの台帳の試験。"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from inbox.ledger import Entry, Ledger  # noqa: E402


def entry(**kw) -> Entry:
    base = dict(item_id="id1", name="a.md", sha256="h1", at="2026-10-17 12:00", status="取り込んだ",
                note="ChatGPT_a", decisions=["決めた"])
    base.update(kw)
    return Entry(**base)


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "取り込み台帳.jsonl"
        self.ledger = Ledger(self.path)

    def tearDown(self):
        self._tmp.cleanup()

    def test_add_and_reload(self):
        e = entry(reason="理由")
        self.ledger.add(e)
        self.assertEqual(Ledger(self.path).entries(), [e])
        self.assertIn("決めた", self.path.read_text(encoding="utf-8"))   # 日本語のまま書く

    def test_same_by_id(self):
        self.ledger.add(entry())
        self.assertIsNotNone(self.ledger.same("id1", "別の名前.md", "h1"))
        self.assertIsNone(self.ledger.same("id1", "a.md", "h2"))
        self.assertIsNone(self.ledger.same("id2", "a.md", "h1"))

    def test_same_by_name_when_no_id(self):
        self.ledger.add(entry(item_id=None))
        self.assertIsNotNone(self.ledger.same(None, "a.md", "h1"))
        self.assertIsNone(self.ledger.same(None, "b.md", "h1"))

    def test_by_sha(self):
        self.ledger.add(entry())
        self.assertEqual(self.ledger.by_sha("h1").name, "a.md")
        self.assertIsNone(self.ledger.by_sha("h9"))

    def test_decisions_of(self):
        self.ledger.add(entry(decisions=["一"]))
        self.ledger.add(entry(sha256="h2", decisions=["二"]))
        self.ledger.add(entry(item_id="id9", decisions=["九"]))
        self.assertEqual(self.ledger.decisions_of("id1", "a.md"), {"一", "二"})
        self.ledger.add(entry(item_id=None, name="n.md", decisions=["名"]))
        self.assertEqual(self.ledger.decisions_of(None, "n.md"), {"名"})

    def test_since(self):
        self.ledger.add(entry(at="2026-10-17 11:00"))
        self.ledger.add(entry(at="2026-10-17 13:00", sha256="h2"))
        self.assertEqual([e.at for e in self.ledger.since("2026-10-17 12:00")], ["2026-10-17 13:00"])

    def test_missing_file_is_empty(self):
        self.assertEqual(self.ledger.entries(), [])

    def test_cut_last_line_does_not_swallow_next(self):
        # 最後の行が途中で切れていても（改行なし）、次に足す記録は読める
        self.ledger.add(entry())
        with open(self.path, "a", encoding="utf-8") as f:
            f.write('{"item_id": "切れた')
        self.ledger.add(entry(sha256="h2"))
        self.assertEqual([e.sha256 for e in self.ledger.entries()], ["h1", "h2"])

    def test_broken_line_ignored(self):
        self.ledger.add(entry())
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("{壊れた行\n")
        self.ledger.add(entry(sha256="h2"))
        self.assertEqual([e.sha256 for e in self.ledger.entries()], ["h1", "h2"])


if __name__ == "__main__":
    unittest.main()
