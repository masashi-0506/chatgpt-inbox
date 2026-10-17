"""1回分の取り込みの試験。本物のフォルダは使わず、毎回仮の受け取りフォルダと仮の保管庫を作る。"""
import datetime
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from inbox import runner  # noqa: E402
from inbox.ledger import Ledger  # noqa: E402
from inbox.runner import Paths, read_item_id, run_once  # noqa: E402
from inbox.secrets import SCAN_TOOL  # noqa: E402

NOW = datetime.datetime(2026, 10, 17, 12, 0)
ATTR = "com.google.drivefs.item-id#S"
DECISIONS_START = "# 決まったこと\n- 前からある行\n"


def memo(decisions=("受け取りフォルダから取り込む", "12時と18時に取り込む"), title="受け取りの決まり"):
    lines = "\n".join(f"- {d}" for d in decisions)
    return (f"---\n日時: 2026-10-17 09:30\n会話: 受け取りの相談\n会社: 個人\n---\n# {title}\n\n"
            f"## 決まったこと\n{lines}\n## 進み\n- 試した\n## 残り\n- なし\n")


@unittest.skipUnless(SCAN_TOOL.exists(), "検査の道具が無い Mac")
class RunOnceTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.drop = root / "受け取り"
        self.vault = root / "まさしの箱"
        self.drop.mkdir()
        (self.vault / "99_受信箱").mkdir(parents=True)
        self.decisions = self.vault / "03_決まったこと.md"
        self.decisions.write_text(DECISIONS_START, encoding="utf-8")
        self.paths = Paths(drop=self.drop, vault=self.vault, ledger=root / "台帳.jsonl",
                           log=root / "import.log", scan_tool=SCAN_TOOL)

    def tearDown(self):
        self._tmp.cleanup()

    # 手伝い
    def put(self, name, text, age=300, item_id=None, raw=None):
        p = self.drop / name
        p.write_bytes(raw if raw is not None else text.encode("utf-8"))
        t = NOW.timestamp() - age
        os.utime(p, (t, t))
        if item_id:
            subprocess.run(["xattr", "-w", ATTR, item_id, str(p)], check=True)
        return p

    def notes(self):
        return sorted(p.name for p in (self.vault / "99_受信箱").iterdir())

    def added_lines(self):
        return self.decisions.read_text(encoding="utf-8")[len(DECISIONS_START):].splitlines()

    def done(self):
        return sorted(p.name for p in (self.drop / "取り込み済み").iterdir())

    def held(self):
        return sorted(p.name for p in (self.drop / "要確認").iterdir())

    # 試験
    def test_read_item_id(self):
        p = self.put("a.md", "x", item_id="abc123")
        self.assertEqual(read_item_id(p), "abc123")
        self.assertIsNone(read_item_id(self.put("b.md", "x")))

    def test_imports_well_formed(self):
        self.put("2026-10-17_0930_受け取り.md", memo(), item_id="id1")
        r = run_once(self.paths, NOW)
        self.assertTrue(r.ok)
        self.assertEqual(r.imported, ["ChatGPT_2026-10-17_0930_受け取り"])
        self.assertEqual(r.decisions_added, 2)
        self.assertEqual(self.notes(), ["ChatGPT_2026-10-17_0930_受け取り.md"])
        self.assertEqual(self.added_lines()[0],
                         "- 2026-10-17（ChatGPT から自動）：受け取りフォルダから取り込む（まさしさん。ChatGPT の会話"
                         "「受け取りの相談」。元のメモ：[[ChatGPT_2026-10-17_0930_受け取り]]）")
        self.assertEqual(len(self.added_lines()), 2)
        self.assertEqual(self.done(), ["2026-10-17_0930_受け取り.md"])
        [e] = Ledger(self.paths.ledger).entries()
        self.assertEqual((e.item_id, e.status, e.at), ("id1", "取り込んだ", "2026-10-17 12:00"))
        self.assertIn("OK 取り込み1 決まったこと2", self.paths.log.read_text(encoding="utf-8"))

    def test_repeated_bullet_counted_once(self):
        self.put("a.md", memo(decisions=("同じ決まり", "同じ決まり")))
        r = run_once(self.paths, NOW)
        self.assertEqual(r.decisions_added, 1)
        self.assertEqual(len(self.added_lines()), 1)
        self.assertEqual(Ledger(self.paths.ledger).entries()[0].decisions, ["同じ決まり"])

    def test_second_run_adds_nothing(self):
        self.put("a.md", memo(), item_id="id1")
        run_once(self.paths, NOW)
        before = (self.notes(), self.decisions.read_text(encoding="utf-8"), self.done())
        r = run_once(self.paths, NOW + datetime.timedelta(hours=6))
        self.assertEqual(r.imported, [])
        self.assertEqual((self.notes(), self.decisions.read_text(encoding="utf-8"), self.done()), before)
        self.assertEqual(len(Ledger(self.paths.ledger).entries()), 1)

    def test_recent_file_waits(self):
        self.put("a.md", memo(), age=60)
        r = run_once(self.paths, NOW)
        self.assertEqual(r.waiting, ["a.md"])
        self.assertEqual(self.notes(), [])
        self.assertEqual(self.added_lines(), [])
        self.assertTrue((self.drop / "a.md").exists())

    def test_secret_held(self):
        self.put("a.md", memo(decisions=("PASS" + 'WORD="abcd1234xyz" にする',)))
        r = run_once(self.paths, NOW)
        self.assertEqual(r.held, [("a.md", "パスワードや鍵のようなもの")])
        self.assertEqual(self.held(), ["a.md"])
        self.assertEqual(self.notes(), [])
        self.assertEqual(self.added_lines(), [])
        self.assertEqual(Ledger(self.paths.ledger).entries()[0].status, "要確認")

    def test_malformed_goes_to_inbox_only(self):
        self.put("2026-10-17_試し.md", "これは ChatGPT から保管庫への受け取りの試しです。")
        r = run_once(self.paths, NOW)
        self.assertEqual(r.malformed, ["ChatGPT_2026-10-17_試し"])
        self.assertEqual(r.imported, [])
        self.assertEqual(self.notes(), ["ChatGPT_2026-10-17_試し.md"])
        self.assertEqual(self.added_lines(), [])
        self.assertEqual(self.done(), ["2026-10-17_試し.md"])
        self.assertEqual(Ledger(self.paths.ledger).entries()[0].status, "形が違う")

    def test_duplicate_content(self):
        self.put("a.md", memo(), item_id="id1")
        self.put("b.md", memo(), item_id="id2")
        r = run_once(self.paths, NOW)
        self.assertEqual(r.duplicates, ["b.md"])
        self.assertEqual(self.notes(), ["ChatGPT_a.md"])
        self.assertEqual(len(self.added_lines()), 2)
        self.assertEqual(self.done(), ["a.md", "b.md"])

    def test_duplicate_then_updated(self):
        # 二重として飛ばしたメモ（b）が、あとで書き足された → 新しい決まりだけを足す
        self.put("a.md", memo(), item_id="id1")
        self.put("b.md", memo(), item_id="id2")
        run_once(self.paths, NOW)
        self.put("b.md", memo(decisions=("受け取りフォルダから取り込む", "12時と18時に取り込む", "報告にも載せる")),
                 item_id="id2")
        run_once(self.paths, NOW + datetime.timedelta(hours=6))
        added = self.added_lines()
        self.assertEqual(len(added), 3)
        self.assertIn("報告にも載せる", added[2])

    def test_resume_after_crash(self):
        from inbox.vault import append_decisions, decision_line, write_inbox_note
        text = memo()
        self.put("a.md", text, item_id="id1")
        stem = write_inbox_note(self.vault / "99_受信箱", "a.md", text, "2026-10-17 06:00")
        append_decisions(self.decisions, [decision_line(d, "2026-10-17", "受け取りの相談", "個人", stem)
                                          for d in ("受け取りフォルダから取り込む", "12時と18時に取り込む")])
        before_lines = self.added_lines()
        run_once(self.paths, NOW)
        self.assertEqual(self.notes(), ["ChatGPT_a.md"])
        self.assertEqual(self.added_lines(), before_lines)
        self.assertEqual(len(Ledger(self.paths.ledger).entries()), 1)
        self.assertEqual(self.done(), ["a.md"])

    def test_gdoc_and_hidden_left_alone(self):
        self.put("x.gdoc", "{}")
        self.put(".x.md", memo())
        self.put("~$x.md", memo())
        r = run_once(self.paths, NOW)
        self.assertEqual(r.unreadable, ["x.gdoc"])
        self.assertEqual(r.imported + r.malformed + r.waiting, [])
        self.assertEqual(sorted(p.name for p in self.drop.iterdir() if p.is_file()), [".x.md", "x.gdoc", "~$x.md"])
        self.assertIn("読めない形 x.gdoc", self.paths.log.read_text(encoding="utf-8"))

    def test_missing_drop_folder(self):
        self.drop.rmdir()
        r = run_once(self.paths, NOW)
        self.assertFalse(r.ok)
        self.assertIn("受け取りフォルダが見つかりません", r.errors[0])
        self.assertEqual(self.decisions.read_text(encoding="utf-8"), DECISIONS_START)
        self.assertIn("NG 受け取りフォルダが見つかりません", self.paths.log.read_text(encoding="utf-8"))

    def test_changed_after_import(self):
        self.put("a.md", memo(), item_id="id1")
        run_once(self.paths, NOW)
        self.put("a.md", memo(decisions=("受け取りフォルダから取り込む", "報告にも載せる")), item_id="id1")
        r = run_once(self.paths, NOW + datetime.timedelta(hours=6))
        self.assertEqual(r.imported, ["ChatGPT_a_2"])
        self.assertEqual(self.notes(), ["ChatGPT_a.md", "ChatGPT_a_2.md"])
        added = self.added_lines()
        self.assertEqual(len(added), 3)
        self.assertIn("報告にも載せる", added[2])
        self.assertIn("[[ChatGPT_a_2]]", added[2])

    def test_too_large_held(self):
        self.put("big.md", "あ" * 70000)
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("大きいファイルを全部読んだ")):
            r = run_once(self.paths, NOW)
        self.assertEqual(r.held, [("big.md", "大きすぎる")])
        self.assertEqual(self.held(), ["big.md"])

    def test_bad_encoding_held(self):
        self.put("bad.md", "", raw=b"\xff\xfe\x00\x81bad")
        r = run_once(self.paths, NOW)
        self.assertEqual(r.held, [("bad.md", "文字が読めない")])
        self.assertEqual(self.notes(), [])

    def test_move_name_clash(self):
        (self.drop / "取り込み済み").mkdir()
        (self.drop / "取り込み済み" / "a.md").write_text("前のもの", encoding="utf-8")
        self.put("a.md", memo())
        run_once(self.paths, NOW)
        self.assertEqual(self.done(), ["a.md", "a_2.md"])
        self.assertEqual((self.drop / "取り込み済み" / "a.md").read_text(encoding="utf-8"), "前のもの")

    def test_one_failure_does_not_stop_others(self):
        self.put("a.md", memo(title="一"))
        self.put("b.md", memo(decisions=("別の決まり",), title="二"))
        real = runner.append_decisions
        calls = []

        def flaky(*a):          # 1回目（a.md）だけ書けない
            calls.append(a)
            if len(calls) == 1:
                raise OSError("書けない")
            return real(*a)

        with mock.patch.object(runner, "append_decisions", side_effect=flaky):
            r = run_once(self.paths, NOW)
        self.assertEqual(len(r.errors), 1)
        self.assertIn("a.md", r.errors[0])
        self.assertEqual(r.imported, ["ChatGPT_b"])
        self.assertTrue((self.drop / "a.md").exists())      # 失敗したメモは動かさない（次の回にやり直す）

    def test_secret_tool_missing(self):
        self.put("a.md", memo())
        paths = Paths(drop=self.drop, vault=self.vault, ledger=self.paths.ledger, log=self.paths.log,
                      scan_tool=Path(self._tmp.name) / "無い道具.py")
        r = run_once(paths, NOW)
        self.assertFalse(r.ok)
        self.assertIn("秘密の検査の道具が見つかりません", r.errors[0])
        self.assertEqual(self.notes(), [])
        self.assertTrue((self.drop / "a.md").exists())


if __name__ == "__main__":
    unittest.main()
