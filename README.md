# ChatGPT からの受け取り
ChatGPT が Google ドライブの「まさしの箱（ChatGPTからの受け取り）」に書いたメモを、保管庫「まさしの箱」の 99_受信箱 へ取り込み、「決まったこと」を 03_決まったこと の最後に足す。設計書：docs/superpowers/specs/2026-10-17-chatgpt-inbox-design.md

- 取り込む：`python3 import_chatgpt_notes.py run`（12時・18時の片付けの定期実行が動かす）
- まとめ：`python3 import_chatgpt_notes.py summary --since "YYYY-MM-DD HH:MM"`（毎日の報告が使う）
- 試験：`python3 -m unittest discover -s tests -v`
