# ChatGPT からの受け取り 計画書

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ChatGPT が Google ドライブの受け取りフォルダに書いたメモを、12時・18時に保管庫の 99_受信箱 へ取り込み、「決まったこと」を 03_決まったこと の最後に足す。

**Architecture:** AI を使わない小さな Python のプログラム。メモを読む係・保管庫に書く係・台帳と秘密の検査の係・1回分を回す係・命令の入口に分ける。Claude の定期実行（片付け 12時・18時、毎日の報告 18時30分）から呼ぶ。

**Tech Stack:** Python 3.13（この Mac の `/Library/Frameworks/Python.framework/Versions/3.13/bin/python3`）、標準の部品だけ。試験は unittest（`python3 -m unittest discover -s tests -v`。ほかの道具 daily-report と同じ）。拡張属性は `xattr` の命令で読む（macOS の Python には os.getxattr が無い）。

**Spec:** `docs/superpowers/specs/2026-10-17-chatgpt-inbox-design.md`（保管庫：02_アプリ/ChatGPTからの受け取り_設計書）

## Global Constraints
- 置き場所：`~/クロードコード/chatgpt-inbox/`。台帳 `取り込み台帳.jsonl`・記録 `import.log` もここ（git には入れない）
- 受け取りフォルダ：`~/Library/CloudStorage/GoogleDrive-m44468008@gmail.com/マイドライブ/まさしの箱（ChatGPTからの受け取り）`。中に `取り込み済み`・`要確認` を作る
- 保管庫：`~/Library/Mobile Documents/iCloud~md~obsidian/Documents/まさしの箱`。書くのは `99_受信箱/ChatGPT_<元の名前から .md を除いたもの>.md` と `03_決まったこと.md` の最後だけ
- 消さない（移すだけ）。読むのは受け取りフォルダの一番上の `.md`・`.txt` だけ
- 書き換えから120秒たっていないものは次の回。200KB（204800 バイト）より大きいものは要確認
- 秘密の検査は `~/クロードコード/auto-deploy/tools/scan_secrets.py` の `scan(フォルダ)` を読み込んで使う。道具が無ければ取り込まない
- 03 の1行：`- {日付}（ChatGPT から自動）：{決まったこと}（まさしさん。{会話}{・会社の仕事}。元のメモ：[[{ノート名}]]）`
- 名前はすべて NFC にそろえる。時刻は Mac の時刻（日本時間）、形は `YYYY-MM-DD HH:MM`
- 画面・記録・報告の文はやさしい日本語。コード内のコメントも日本語（daily-report と同じ書き方）
- 鍵・個人情報をコードや試験に書かない（試験の偽の鍵の行には `# scan-secrets: sample` を付ける）

## Review Focus
- 同じ名前のノートが保管庫にあり、中身が違う → 上書きせず `_2` を付ける（作業2の試験）
- Google ドライブの中で「取り込み済み」に同じ名前のファイルがある → 上書きせず `_2` を付けて移す（作業4の試験）
- 文字が UTF-8 で読めないメモ → 落ちずに「要確認」へ（作業4の試験）
- 「決まったこと」の行の中に `[[` や `]]` があっても、03 の印の見分けが壊れない（印は行の最後の `元のメモ：[[ノート名]]）` で探す。作業2の試験）
- 1つのメモで失敗しても、ほかのメモの取り込みは続く（作業4の試験）

---

### 作業1：メモを読む係と土台

**Files:**
- Create: `inbox/__init__.py`（空）、`inbox/memo.py`、`tests/test_memo.py`、`.gitignore`（`取り込み台帳.jsonl`・`import.log`・`__pycache__/`）、`README.md`（使い方3行：run／summary／試験の動かし方）

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Memo: ok: bool; when: str | None; date: str | None; chat: str | None; company: str | None; title: str | None; decisions: list[str]`
  - `parse_memo(text: str) -> Memo`

- [ ] **Step 1: 試験を書く**（`tests/test_memo.py`）
  - `test_well_formed`：先頭 `---`〜`---` に `日時: 2026-10-17 09:30`・`会話: 受け取りの相談`・`会社: 個人`、`# 受け取りの決まり`、`## 決まったこと` に2行、`## 進み`・`## 残り` → `ok=True`、`when="2026-10-17 09:30"`、`date="2026-10-17"`、`chat="受け取りの相談"`、`company="個人"`、`title="受け取りの決まり"`、`decisions` が2件
  - `test_fullwidth_colon`：`日時：2026-10-17 09:30` でも読める
  - `test_bullets_and_continuation`：`- あ`・`* い`・`・う`、字下げの続き行 `  えの続き` → `["あ", "い", "う えの続き"]`（続き行は前の行に半角スペースでつなぐ）
  - `test_none_items_skipped`：`- なし`・`- ありません。`・`- 特になし` → `decisions == []`、`ok=True`
  - `test_section_ends_at_next_heading`：`## 進み` の下の行は decisions に入らない
  - `test_no_front_matter`：先頭に `---` が無い → `ok=False`（decisions は読めても使わない）
  - `test_no_decisions_heading`：`## 決まったこと` が無い → `ok=False`
  - `test_plain_text`：今朝の試しのメモ「これは ChatGPT から保管庫への受け取りの試しです。」→ `ok=False`、落ちない

- [ ] **Step 2: 試験が落ちることを確かめる**
  Run: `python3 -m unittest tests.test_memo -v` → Expected: `ModuleNotFoundError`（inbox.memo が無い）

- [ ] **Step 3: `parse_memo` を書く**（`inbox/memo.py`）
  先頭行が `---` のときだけ次の `---` までを項目として読む（`:` と `：` の両方）。題名は最初の `# ` の行。`## 決まったこと` の見出しは前後の空白を除いて比べる。

- [ ] **Step 4: 試験が通ることを確かめる**
  Run: `python3 -m unittest tests.test_memo -v` → Expected: 8件 OK

- [ ] **Step 5: 記録する**
  `git add -A && git commit -m "ChatGPT のメモの形を読む部分を作った"`

### 作業2：保管庫に書く係

**Files:**
- Create: `inbox/vault.py`、`tests/test_vault.py`

**Interfaces:**
- Consumes: なし（Memo の値は呼ぶ側が渡す）
- Produces:
  - `note_stem(source_name: str) -> str`：`"2026-10-17_0930_題名.md"` → `"ChatGPT_2026-10-17_0930_題名"`（拡張子 `.md`・`.txt` を除き、NFC）
  - `write_inbox_note(inbox_dir: Path, source_name: str, body: str, imported_at: str) -> str`：使ったノート名（拡張子なし）を返す
  - `decision_line(decision: str, date: str, chat: str | None, company: str | None, stem: str) -> str`
  - `append_decisions(decisions_file: Path, lines: list[str], stem: str) -> int`：足した行数を返す

- [ ] **Step 1: 試験を書く**（`tests/test_vault.py`、仮のフォルダは `tempfile.TemporaryDirectory`）
  - `test_note_stem`：`.md`・`.txt` を除く、NFD の名前も NFC になる
  - `test_write_new_note`：ノートができ、本文に `> ChatGPT から自動で取り込んだメモ（取り込み：2026-10-17 12:00・元のファイル：x.md）` の1行と元の中身がある。先頭が `---` の囲みのメモでは、その1行は囲みのすぐ後に入る（Obsidian の項目の表示を壊さない）
  - `test_same_content_reuses`：同じ本文でもう一度 → 同じ名前を返し、ファイルは1つのまま（取り込み日時が違っても同じとみなす）
  - `test_different_content_gets_suffix`：同じ名前で中身が違う → `ChatGPT_x_2` を返す。もう1回違う中身 → `_3`
  - `test_decision_line_full`：`decision_line("A にする", "2026-10-17", "受け取りの相談", "ヒューマンリレーションズ", "ChatGPT_x")` == `"- 2026-10-17（ChatGPT から自動）：A にする（まさしさん。ChatGPT の会話「受け取りの相談」・ヒューマンリレーションズの仕事。元のメモ：[[ChatGPT_x]]）"`
  - `test_decision_line_personal_and_no_chat`：会社が `個人`・`なし`・None なら「・〇〇の仕事」を書かない。会話が None なら `ChatGPT の会話「…」` のかわりに `ChatGPT`
  - `test_append_adds_newline_first`：最後に改行の無い 03 → 改行を1つ足してから行を足す。前からある中身は1文字も変わらない
  - `test_append_skips_when_marker_present`：03 に `元のメモ：[[ChatGPT_x]]）` がもうある → 0 を返し、何も足さない
  - `test_marker_not_confused_by_brackets`：決まったことの文に `[[別のノート]]` を含む行を足したあと、`ChatGPT_x` の印は見つかり、`ChatGPT_y` の印は見つからない

- [ ] **Step 2: 落ちることを確かめる**
  Run: `python3 -m unittest tests.test_vault -v` → Expected: `ModuleNotFoundError`

- [ ] **Step 3: 4つの関数を書く**（`inbox/vault.py`）
  ノートは仮の名前に書いてから `os.replace` で置く。03 は `open(..., "a")` で足す。「同じ中身」は、取り込みの1行（`> ChatGPT から自動で取り込んだメモ` で始まる行とその後の空行）を除いて元の本文と比べる。印は `f"元のメモ：[[{stem}]]）"` の文字列で探す。

- [ ] **Step 4: 通ることを確かめる**
  Run: `python3 -m unittest tests.test_vault -v` → Expected: 9件 OK

- [ ] **Step 5: 記録する**
  `git add -A && git commit -m "保管庫の受信箱と決まったことに書く部分を作った"`

### 作業3：台帳と秘密の検査

**Files:**
- Create: `inbox/ledger.py`、`inbox/secrets.py`、`tests/test_ledger.py`、`tests/test_secrets.py`

**Interfaces:**
- Produces:
  - `@dataclass class Entry: item_id: str | None; name: str; sha256: str; at: str; status: str; note: str | None = None; decisions: list[str] = field(default_factory=list); reason: str | None = None`（status は `"取り込んだ"`・`"要確認"`・`"形が違う"`・`"二重"` のどれか）
  - `class Ledger(path: Path)`：`entries() -> list[Entry]`、`add(entry: Entry) -> None`（1行の JSON を足す。`ensure_ascii=False`）、`same(item_id: str | None, name: str, sha256: str) -> Entry | None`（番号があれば番号と指紋、無ければ名前と指紋が同じもの）、`by_sha(sha256: str) -> Entry | None`、`decisions_of(item_id: str | None, name: str) -> set[str]`（その番号〈無ければ名前〉で前に 03 に足した文）、`since(at: str) -> list[Entry]`
  - `class SecretCheckUnavailable(Exception)`
  - `has_secret(text: str, tool: Path) -> bool`：道具が無い・読み込めないときは `SecretCheckUnavailable`

- [ ] **Step 1: 試験を書く**
  - `test_ledger.py`：`test_add_and_reload`（足して読み直すと同じ）、`test_same_by_id`、`test_same_by_name_when_no_id`、`test_by_sha`、`test_decisions_of`（同じ番号の2件の文がまとまる）、`test_since`（`"2026-10-17 12:00"` より後だけ）、`test_missing_file_is_empty`、`test_broken_line_ignored`（壊れた1行があっても、ほかの行は読める）
  - `test_secrets.py`：`test_clean_text`（ふつうの日本語のメモ → False）、`test_private_key`（`-----BEGIN RSA PRIVATE KEY-----` の行 → True。行の終わりに `# scan-secrets: sample` を付けると道具が見逃すので、試験では文字列をつないで作る）、`test_assigned_password`（`PASSWORD="abcd1234xyz"` を同じくつないで作る → True）、`test_missing_tool`（無い道具の場所 → `SecretCheckUnavailable`）。道具は本物の `~/クロードコード/auto-deploy/tools/scan_secrets.py` を使う（無い Mac では skip）

- [ ] **Step 2: 落ちることを確かめる**
  Run: `python3 -m unittest tests.test_ledger tests.test_secrets -v` → Expected: `ModuleNotFoundError`

- [ ] **Step 3: 書く**
  `has_secret` は `importlib.util.spec_from_file_location` で道具を読み込み、仮のフォルダに `memo.md` として書いて `scan()` が1件以上なら True。

- [ ] **Step 4: 通ることを確かめる**
  Run: `python3 -m unittest tests.test_ledger tests.test_secrets -v` → Expected: 12件 OK

- [ ] **Step 5: 記録する**
  `git add -A && git commit -m "取り込みの台帳と秘密の検査を作った"`

### 作業4：1回分の取り込みを回す係

**Files:**
- Create: `inbox/runner.py`、`tests/test_runner.py`

**Interfaces:**
- Consumes: 作業1〜3 のすべて
- Produces:
  - `@dataclass class Paths: drop: Path; vault: Path; ledger: Path; log: Path; scan_tool: Path`
  - `@dataclass class RunResult: ok: bool; imported: list[str]; decisions_added: int; held: list[tuple[str, str]]; malformed: list[str]; duplicates: list[str]; unreadable: list[str]; waiting: list[str]; errors: list[str]`（imported・malformed はノート名、held は（元の名前, 理由）、unreadable は `.gdoc` などの元の名前、waiting は2分待ちの元の名前）
  - `read_item_id(path: Path) -> str | None`：`xattr -p com.google.drivefs.item-id#S <path>` の結果。失敗は None
  - `run_once(paths: Paths, now: datetime) -> RunResult`

- [ ] **Step 1: 試験を書く**（仮の受け取りフォルダ・仮の保管庫〈`99_受信箱/` と `03_決まったこと.md`〉を毎回作る。ファイルの書き換え時刻は `os.utime` で `now` の5分前にする。秘密の道具は本物を使う）
  - `test_imports_well_formed`（設計書 試験1）：99 のノート・03 に2行・台帳に `取り込んだ`・元のメモが `取り込み済み/` へ
  - `test_second_run_adds_nothing`（2）
  - `test_recent_file_waits`（3）：書き換えが `now` の60秒前 → waiting に入り、何も書かない
  - `test_secret_held`（4）：秘密の入ったメモ → `要確認/` へ、held の理由 `"パスワードや鍵のようなもの"`、99・03 は変わらない
  - `test_malformed_goes_to_inbox_only`（5）：99 には入り、03 は変わらず、malformed に入る、台帳は `形が違う`
  - `test_duplicate_content`（6）：中身が同じで名前の違う2つ目 → duplicates、`取り込み済み/` へ、ノートは1つ
  - `test_resume_after_crash`（7）：先に `write_inbox_note` と `append_decisions` だけ済ませた状態から run → ノートも 03 の行も増えない、台帳に1件
  - `test_gdoc_left_alone`（9）：`x.gdoc` は unreadable に入り、動かない。`.x.md` と `~$x.md` はどの一覧にも入らず、動かない
  - `test_missing_drop_folder`（10）：受け取りフォルダが無い → `ok=False`、errors に `受け取りフォルダが見つかりません`、保管庫は変わらない、`import.log` に NG の1行
  - `test_changed_after_import`（13）：同じ番号（`xattr -w` で付ける）で中身を変えたメモを、もう一度受け取りフォルダの一番上に置く → `_2` のノート、03 には新しい文だけ足す
  - `test_too_large_held`：200KB を超える → `要確認/`、理由 `"大きすぎる"`
  - `test_bad_encoding_held`：UTF-8 で読めない → `要確認/`、理由 `"文字が読めない"`
  - `test_move_name_clash`：`取り込み済み/` に同じ名前がある → `_2` を付けて移し、前のものは残る
  - `test_one_failure_does_not_stop_others`：1つ目のメモの取り込みで例外が起きる（`append_decisions` を差し替えて例外）→ errors に1件、2つ目は取り込まれる
  - `test_secret_tool_missing`：道具の場所が無い → どのメモも取り込まず、errors に `秘密の検査の道具が見つかりません`

- [ ] **Step 2: 落ちることを確かめる**
  Run: `python3 -m unittest tests.test_runner -v` → Expected: `ModuleNotFoundError`

- [ ] **Step 3: `read_item_id` と `run_once` を書く**
  1つのメモの順番は設計書 6-2 のとおり（検査 → 形 → 99 → 03 → 台帳 → 移す）。前に `same()` が見つかれば移すだけ、`by_sha()` が別の番号で見つかれば二重。03 に足すときは `decisions_of()` にある文を除く。メモごとに try で囲み、例外は errors に `"<元の名前>：<理由>"`。最後に `import.log` へ `"{now} OK 取り込み{n} 決まったこと{d} 要確認{h} 形が違う{m} 二重{u} 待ち{w} エラー{e}"` か `"{now} NG {理由}"` の1行。

- [ ] **Step 4: 通ることを確かめる**
  Run: `python3 -m unittest discover -s tests -v` → Expected: 全部 OK（作業1〜4 で 44件）

- [ ] **Step 5: 記録する**
  `git add -A && git commit -m "受け取りフォルダから保管庫へ1回分取り込む部分を作った"`

### 作業5：命令の入口と、まとめ（summary）

**Files:**
- Create: `import_chatgpt_notes.py`、`tests/test_cli.py`

**Interfaces:**
- Consumes: `run_once`・`Paths`・`Ledger`
- Produces:
  - `python3 import_chatgpt_notes.py run [--drop D] [--vault V] [--state-dir S]`：結果を日本語で出す。`ok` なら終了コード0、NG なら1
  - `python3 import_chatgpt_notes.py summary --since "YYYY-MM-DD HH:MM" [--state-dir S]`：その時刻からの分を日本語で出す（毎日の報告用）
  - 決まった場所（Global Constraints の値）は、引数が無いときに使う

- [ ] **Step 1: 試験を書く**（`subprocess` で本物の命令として動かす）
  - `test_run_prints_japanese`：仮のフォルダで run → 出力に `取り込んだメモ：1件`、`03_決まったこと に足した行：2行`。何も無いときは `新しいメモはありませんでした`
  - `test_run_ng_exit_code`：受け取りフォルダが無い → 終了コード1、出力に `受け取りフォルダが見つかりません`
  - `test_summary_since`（設計書 試験14）：台帳に 11:00 と 13:00 の2件 → `--since "2026-10-17 12:00"` は13:00の1件だけ。出力の形：`取り込み 1件（題名…）・03 に足した行 2行`、要確認・形が違うがあれば `止めたメモ：…`、`import.log` のその時刻からの NG の行があれば `エラー：…`。何も無ければ `ありません`

- [ ] **Step 2: 落ちることを確かめる**
  Run: `python3 -m unittest tests.test_cli -v` → Expected: 命令のファイルが無いので失敗

- [ ] **Step 3: `import_chatgpt_notes.py` を書く**（`argparse`、`sys.path` に自分のフォルダを足して `inbox` を読む）

- [ ] **Step 4: 通ることを確かめる**
  Run: `python3 -m unittest discover -s tests -v` → Expected: 全部 OK（47件）

- [ ] **Step 5: 記録する**
  `git add -A && git commit -m "取り込みの命令とまとめの命令を作った"`

### 作業6：Codex の点検

- [ ] **Step 1:** `node ~/.claude/plugins/cache/openai-codex/codex/1.0.6/scripts/codex-companion.mjs review --wait --base f959ff9`（このフォルダで。作業1〜5 の全部を見てもらう。版は `~/.claude/plugins/installed_plugins.json` の installPath で確かめる）
- [ ] **Step 2:** 指摘を1つずつ確かめ（うのみにしない）、正しいものは試験を足してから直す。直したら全部の試験を動かす（Expected: 全部 OK）
- [ ] **Step 3:** `git commit -m "点検の指摘を直した"`

### 作業7：本物で使い始める

保管庫・定期実行・ChatGPT に触れる作業。ChatGPT の指示を書き換える前に、まさしさんに文を見せる。

- [ ] **Step 1: ChatGPT への決まりのノートを作る**：保管庫 `02_アプリ/ChatGPTからの受け取り_ChatGPTへの決まり.md`（設計書 5 の形と決まり＋受け取りフォルダのリンク）。写しを最新にする（`sync_vault_to_gdrive.sh`）
- [ ] **Step 2: ChatGPT のプロジェクトの指示に足す文を、まさしさんに見せる** →「よい」なら Claude が Chrome で足す（`textarea[name=project-instructions]` に React の値の書き方＋input イベント → 保存 → 読み込み直して残っているか確かめる）
- [ ] **Step 3: ChatGPT に本物のメモを1つ作ってもらう**（まさしさん。中身は「ChatGPT の決まったことを、受け取りフォルダから保管庫に12時・18時に自動で取り込む」）
- [ ] **Step 4: 手で1回取り込む**：`python3 ~/クロードコード/chatgpt-inbox/import_chatgpt_notes.py run`
  Expected: 取り込んだメモ 1件・03 に足した行 1行、今朝の試しのメモは「形が違う」で 99 に入る。99・03 の最後・受け取りフォルダの `取り込み済み/` を目で確かめる
- [ ] **Step 5: 定期実行を直す**：`desktop-cleanup-terminals` の手順3の最初に run を足し、報告に1〜2行。`daily-report-chatwork` に「■ ChatGPT からの記録（前回の報告のあと）」と summary の使い方を足す（`mcp__scheduled-tasks__update_scheduled_task` で）
- [ ] **Step 6: ChatGPT の新しいチャットで読み出す**（まさしさん。「最近決まったことは？」→ 説明なしで答えられるか）
- [ ] **Step 7: ノートを直す**：00_はじめに（ChatGPT との共有）・04_ファイルの置き場所・02_アプリ に「ChatGPTからの受け取り」・アプリの一覧・03（今日の決まり）・05_日誌。写しを最新にする
