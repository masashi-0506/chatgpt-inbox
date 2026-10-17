"""ChatGPT からの受け取り：受け取りフォルダのメモを保管庫に取り込む（設計書 docs/superpowers/specs/2026-10-17-chatgpt-inbox-design.md）。

使い方：
  python3 import_chatgpt_notes.py run                                  取り込む（12時・18時の片付けの定期実行が動かす）
  python3 import_chatgpt_notes.py summary --since "YYYY-MM-DD HH:MM"   その時刻からの取り込みのまとめ（毎日の報告が使う）
"""
from __future__ import annotations

import argparse
import datetime
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from inbox.ledger import Ledger  # noqa: E402
from inbox.runner import Paths, RunResult, run_once  # noqa: E402
from inbox.secrets import SCAN_TOOL  # noqa: E402

DROP = Path.home() / "Library/CloudStorage/GoogleDrive-m44468008@gmail.com/マイドライブ/まさしの箱（ChatGPTからの受け取り）"
VAULT = Path.home() / "Library/Mobile Documents/iCloud~md~obsidian/Documents/まさしの箱"
LEDGER_NAME = "取り込み台帳.jsonl"
LOG_NAME = "import.log"
MAX_TITLES = 5


def _names(items: list[str]) -> str:
    return "、".join(items)


def _short(stem: str | None) -> str:
    return (stem or "").removeprefix("ChatGPT_")


def describe_run(r: RunResult) -> str:
    if not r.ok:
        return "取り込めませんでした：" + "／".join(r.errors)
    lines = []
    if r.imported:
        lines.append(f"取り込んだメモ：{len(r.imported)}件（{_names(r.imported)}）")
        lines.append(f"03_決まったこと に足した行：{r.decisions_added}行")
    if r.malformed:
        lines.append(f"形が違うので受信箱にだけ入れたメモ：{_names(r.malformed)}")
    if r.held:
        lines.append("要確認へ移したメモ：" + _names([f"{n}（{why}）" for n, why in r.held]))
    if r.duplicates:
        lines.append(f"同じ中身がもうあるので取り込まなかったメモ：{_names(r.duplicates)}")
    if r.unreadable:
        lines.append(f"中身が読めない形のファイル（.md で作り直してもらう）：{_names(r.unreadable)}")
    if r.waiting:
        lines.append(f"書いている途中かもしれないので次の回に回したメモ：{_names(r.waiting)}")
    if r.errors:
        lines.append("エラー：" + "／".join(r.errors))
    return "\n".join(lines) or "新しいメモはありませんでした"


def describe_since(state: Path, since: str) -> str:
    entries = Ledger(state / LEDGER_NAME).since(since)
    lines = []
    taken = [e for e in entries if e.status in ("取り込んだ", "形が違う")]
    if taken:
        titles = [_short(e.note) for e in taken]
        more = f" ほか{len(titles) - MAX_TITLES}件" if len(titles) > MAX_TITLES else ""
        added = sum(len(e.decisions) for e in taken)
        lines.append(f"取り込み {len(taken)}件（{_names(titles[:MAX_TITLES])}{more}）・03 に足した行 {added}行")
    stopped = [f"{e.name}（{e.reason or e.status}）" for e in entries if e.status == "要確認"]
    stopped += [f"{_short(e.note)}（形が違うので 03 には書いていない）" for e in entries if e.status == "形が違う"]
    stopped += [f"{e.name}（同じ中身がもうある）" for e in entries if e.status == "二重"]
    if stopped:
        lines.append("止めたメモ：" + _names(stopped))
    try:
        log = (state / LOG_NAME).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        log = []
    unreadable: list[str] = []
    for line in log:
        stamp, rest = line[:16], line[17:]
        if stamp <= since:
            continue
        if rest.startswith(("NG ", "エラー ")):
            lines.append("エラー：" + rest.split(" ", 1)[1])
        elif rest.startswith("読めない形 ") and rest.split(" ", 1)[1] not in unreadable:
            unreadable.append(rest.split(" ", 1)[1])      # 12時・18時の両方に出るので、名前は1回だけ
    if unreadable:
        lines.append(f"中身が読めない形のファイル（.md で作り直してもらう）：{_names(unreadable)}")
    return "\n".join(lines) or "ありません"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="ChatGPT からのメモを保管庫に取り込む")
    sub = parser.add_subparsers(dest="command", required=True)
    run_p = sub.add_parser("run", help="取り込む")
    run_p.add_argument("--drop", type=Path, default=DROP)
    run_p.add_argument("--vault", type=Path, default=VAULT)
    run_p.add_argument("--state-dir", type=Path, default=HERE)
    sum_p = sub.add_parser("summary", help="その時刻からのまとめ")
    sum_p.add_argument("--since", required=True, help="YYYY-MM-DD HH:MM")
    sum_p.add_argument("--state-dir", type=Path, default=HERE)
    args = parser.parse_args(argv)
    if args.command == "run":
        paths = Paths(drop=args.drop, vault=args.vault, ledger=args.state_dir / LEDGER_NAME,
                      log=args.state_dir / LOG_NAME, scan_tool=SCAN_TOOL)
        result = run_once(paths, datetime.datetime.now())
        print(describe_run(result))
        return 0 if result.ok else 1
    print(describe_since(args.state_dir, args.since))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
