# digesta-windows

[tell-k/digesta](https://github.com/tell-k/digesta) を Windows で動くよう改変したフォークです。元の作者は [tell-k](https://github.com/tell-k) さんで、元のコミット [e9ccd09](https://github.com/tell-k/digesta/commit/e9ccd09)(2026-10-14)をもとにしています。ライセンスは元と同じ MIT です([LICENSE](LICENSE))。

会議や勉強会の録画と文字起こしがあるフォルダから、議事録(Markdown / docx)、グラフィックレコーディング画像、ダイジェスト動画を作る Agent Skill です。使い方・スタイルの見本など元の説明は [README.upstream.ja.md](README.upstream.ja.md)([English](README.upstream.md))を見てください。

> **注意: 会議の音声と内容を外部の API に送ります。**
> 文字起こしでは会議の音声を Soniox(または Groq)に、ナレーションと BGM では会議の要約(ナレーション原稿)と音楽の指示を Google の Gemini API に送ります。社外秘の会議に使う前に、所属する組織の規程で外部サービスへの送信が認められているかを確かめてください。
> 送る前にはプロジェクトごとに一度、送ってよいかを確認します(設定 `external_api`)。`deny` にすると、文字起こしはローカルの Whisper、ナレーションは VOICEVOX、BGM なしで作ります。

## 入れ方

このリポジトリの `skills/digesta-windows` を、Claude Code の skill フォルダ `~/.claude/skills/` にコピーするかリンクします。

```bat
:: コピーする
xcopy /E /I skills\digesta-windows "%USERPROFILE%\.claude\skills\digesta-windows"

:: リンクする(ジャンクション。git pull で更新できる)
mklink /J "%USERPROFILE%\.claude\skills\digesta-windows" "<このリポジトリ>\skills\digesta-windows"
```

Claude Code で `/digesta-windows <会議のディレクトリ>` と呼ぶか、「この会議の議事録とダイジェストを作って」と頼みます。

自分の環境だけの設定(会議フォルダの置き場所、API キーの読み方、使うサブエージェントの名前など)は、`skills/digesta-windows/LOCAL.md` に書けます。SKILL.md は、このファイルがあれば最初に読んでその指示を優先します。`LOCAL.md` は `.gitignore` に入っています。

## 必要なもの

- **Windows**(Windows 11 で動作確認)と **Git Bash**(スクリプトの前置きは Git Bash の書き方。`cygpath` を使う)
- **[Claude Code](https://code.claude.com/)**: 親が指揮し、作業はサブエージェント(Agent ツール)に任せる
- **[uv](https://docs.astral.sh/uv/)**: Python スクリプトの実行。Python(3.11 以上)と依存(PyYAML、Playwright、Pillow、faster-whisper、numpy)は uv が入れる。Playwright の Chromium と Whisper のモデルは初回に自動で取得される
- **ffmpeg 8.0**(full build。libass 付き。例 `winget install Gyan.FFmpeg`): 動画と音声の処理、字幕の焼き込み
- **PowerShell**: 配布用の 720p 版を作る `scripts/compress.ps1`
- **文字起こしの API キー**: 既定は Soniox(環境変数 `SONIOX_API_KEY`)。Groq なら `GROQ_API_KEY` と `DIGESTA_ASR_BACKEND=groq`。キーが無ければ `DIGESTA_ASR_BACKEND=local` でローカルの Whisper を使う(CPU が重くなる)
- **Gemini API キー**(ナレーションと BGM): 会議・プロジェクトの `.env`、環境変数 `GEMINI_API_KEY`、`~/.config/digesta/gemini.env` のどれかに置く。議事録とグラレコだけなら要らない
- 任意: **pandoc**(`winget install JohnMacFarlane.Pandoc`。docx の取り込みと議事録の docx 出力)、**VOICEVOX エンジン**(ローカルでナレーションを作るとき)

macOS の `say` は使えないので、ナレーションは `narration: gemini` か `voicevox` にします。詳しくは [skills/digesta-windows/references/windows.md](skills/digesta-windows/references/windows.md)。

## 元の digesta との違い

- **Windows で動くよう直した**: コンタクトシートの連番読み込み(Windows の ffmpeg には `-pattern_type glob` が無い)、Windows の Playwright の Chromium の場所、字幕フィルタのフォントのパス(`C:` の `:` が ffmpeg の区切りと衝突する)、`PYTHONUTF8=1` で文字コードを UTF-8 にそろえる。
- **文字起こしを API に**: 全編の文字起こしと検査用の聞き取りを、既定で Soniox の API で行う(`scripts/transcribe-file.py`)。ローカルの Whisper は CPU が張り付いて PC が使えなくなるため。`DIGESTA_ASR_BACKEND` で `soniox` / `groq` / `local` を選ぶ。local のときのスレッド数は `DIGESTA_ASR_THREADS`。
- **親は指揮だけ、作業は子エージェントに**: 議事録+brief・グラレコ・原稿・事実確認・カット表・ビルドと検査を担当ごとのサブエージェントに分け、並列に進める(`references/agents.md`)。担当どうしは `digest/work/brief.md` で受け渡し、決定事項・TODO に ID を振ってビルド前に網羅を照合する。
- **設定の追加**: グラレコだけ別のスタイルで描く `image_style`、録画の無い区間を示す `business-norec` スタイル。
- **仕上げ**: 配布用の 720p 版を作る `scripts/compress.ps1`、冒頭にグラレコの静止画を付けた版。

元のリポジトリのその後の更新(0.2.0 以降)は取り込んでいません。

## ライセンス

MIT。元の著作権表示(tell-k)はそのまま残し、改変分の表示を [LICENSE](LICENSE) に足しています。
