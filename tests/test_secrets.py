"""パスワード・鍵の検査の試験。検査の道具は本物（自動の入れ替えで使っているもの）を使う。"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from inbox.secrets import SCAN_TOOL, SecretCheckUnavailable, has_secret  # noqa: E402


@unittest.skipUnless(SCAN_TOOL.exists(), "検査の道具が無い Mac")
class HasSecretTest(unittest.TestCase):
    def test_clean_text(self):
        self.assertFalse(has_secret("## 決まったこと\n- 12時と18時に取り込む\n", SCAN_TOOL))

    def test_private_key(self):
        # 本物の鍵ではない。道具に見逃されないよう、文字をつないで作る
        self.assertTrue(has_secret("-----BEGIN RSA " + "PRIVATE KEY-----\n", SCAN_TOOL))

    def test_assigned_password(self):
        self.assertTrue(has_secret("PASS" + 'WORD="abcd1234xyz"\n', SCAN_TOOL))

    def test_missing_tool(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(SecretCheckUnavailable):
                has_secret("本文", Path(d) / "無い道具.py")


if __name__ == "__main__":
    unittest.main()
