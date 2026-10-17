"""命令の入口（run・summary）の試験。本物の命令として動かす。"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from inbox.ledger import Entry, Ledger  # noqa: E402
from inbox.secrets import SCAN_TOOL  # noqa: E402

SCRIPT = Path(__file__).resolve().parent.parent / "import_chatgpt_notes.py"
MEMO = ("---\n日時: 2026-10-17 09:30\n会話: 相談\n会社: 個人\n---\n# 題\n\n"
        "## 決まったこと\n- 一つ目\n- 二つ目\n## 進み\n- なし\n")


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.drop, self.vault, self.state = root / "受け取り", root / "まさしの箱", root / "state"
        self.drop.mkdir()
        self.state.mkdir()
        (self.vault / "99_受信箱").mkdir(parents=True)
        (self.vault / "03_決まったこと.md").write_text("# 決まったこと\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)

    def run_cmd(self):
        return self.cli("run", "--drop", str(self.drop), "--vault", str(self.vault), "--state-dir", str(self.state))

    @unittest.skipUnless(SCAN_TOOL.exists(), "検査の道具が無い Mac")
    def test_run_prints_japanese(self):
        out = self.run_cmd()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("新しいメモはありませんでした", out.stdout)
        p = self.drop / "a.md"
        p.write_text(MEMO, encoding="utf-8")
        t = time.time() - 300
        os.utime(p, (t, t))
        out = self.run_cmd()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("取り込んだメモ：1件", out.stdout)
        self.assertIn("03_決まったこと に足した行：2行", out.stdout)
        self.assertTrue((self.state / "取り込み台帳.jsonl").exists())
        self.assertTrue((self.state / "import.log").exists())

    def test_run_ng_exit_code(self):
        self.drop.rmdir()
        out = self.run_cmd()
        self.assertEqual(out.returncode, 1)
        self.assertIn("受け取りフォルダが見つかりません", out.stdout)

    def test_summary_since(self):
        ledger = Ledger(self.state / "取り込み台帳.jsonl")
        ledger.add(Entry(item_id="1", name="old.md", sha256="h0", at="2026-10-17 11:00", status="取り込んだ",
                         note="ChatGPT_old", decisions=["前"]))
        ledger.add(Entry(item_id="2", name="new.md", sha256="h1", at="2026-10-17 13:00", status="取り込んだ",
                         note="ChatGPT_2026-10-17_1230_新しい決まり", decisions=["一", "二"]))
        ledger.add(Entry(item_id="3", name="key.md", sha256="h2", at="2026-10-17 13:00", status="要確認",
                         reason="パスワードや鍵のようなもの"))
        (self.state / "import.log").write_text(
            "2026-10-17 11:30 NG 古いエラー\n2026-10-17 18:00 NG 受け取りフォルダが見つかりません（x）\n",
            encoding="utf-8")
        out = self.cli("summary", "--since", "2026-10-17 12:00", "--state-dir", str(self.state))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("取り込み 1件（2026-10-17_1230_新しい決まり）・03 に足した行 2行", out.stdout)
        self.assertIn("止めたメモ：key.md（パスワードや鍵のようなもの）", out.stdout)
        self.assertIn("エラー：受け取りフォルダが見つかりません（x）", out.stdout)
        self.assertNotIn("old", out.stdout)
        self.assertNotIn("古いエラー", out.stdout)

    def test_summary_unreadable(self):
        (self.state / "import.log").write_text(
            "2026-10-17 11:00 読めない形 old.gdoc\n2026-10-17 12:10 読めない形 x.gdoc\n"
            "2026-10-17 18:10 読めない形 x.gdoc\n", encoding="utf-8")
        out = self.cli("summary", "--since", "2026-10-17 12:00", "--state-dir", str(self.state))
        self.assertIn("中身が読めない形のファイル（.md で作り直してもらう）：x.gdoc", out.stdout)
        self.assertEqual(out.stdout.count("x.gdoc"), 1)
        self.assertNotIn("old.gdoc", out.stdout)

    def test_summary_nothing(self):
        out = self.cli("summary", "--since", "2026-10-17 12:00", "--state-dir", str(self.state))
        self.assertEqual(out.stdout.strip(), "ありません")


if __name__ == "__main__":
    unittest.main()
