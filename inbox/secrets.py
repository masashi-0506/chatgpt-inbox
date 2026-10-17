"""パスワード・鍵の検査。自動の入れ替えで使っている検査の道具（scan_secrets.py）を読み込んで使う（中身は写さない）。"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
from pathlib import Path

SCAN_TOOL = Path.home() / "クロードコード" / "auto-deploy" / "tools" / "scan_secrets.py"
MODULE_NAME = "scan_secrets_tool"


class SecretCheckUnavailable(Exception):
    """検査の道具が見つからない・読み込めない（安全のため、取り込まない）。"""


def _load(tool: Path):
    if not tool.is_file():
        raise SecretCheckUnavailable(f"秘密の検査の道具が見つかりません（{tool}）")
    try:
        spec = importlib.util.spec_from_file_location(MODULE_NAME, tool)
        module = importlib.util.module_from_spec(spec)
        sys.modules[MODULE_NAME] = module      # 道具の中の dataclass が自分の登録を探すため
        spec.loader.exec_module(module)
        return module
    except Exception as e:  # 道具が壊れていても止めずに知らせる
        sys.modules.pop(MODULE_NAME, None)
        raise SecretCheckUnavailable(f"秘密の検査の道具を読み込めません（{e}）") from e


def has_secret(text: str, tool: Path) -> bool:
    """メモ1つに、パスワードや鍵のようなものがあれば True。"""
    module = _load(tool)
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "memo.md").write_text(text, encoding="utf-8")
        return bool(module.scan(Path(d)))
