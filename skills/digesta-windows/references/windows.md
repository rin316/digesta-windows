# Windows で動かす

親も子も最初に読む。手引き(minutes / grareco / video)の本文は元の digesta とほぼ同じで、ここには Windows で要る前置き、実際の会議で分かったこと、担当と実測を書く。進め方(親は指揮だけ)は SKILL.md、依頼文は `references/agents.md`。

## 会議フォルダの置き場所

- 会議ごとに `<プロジェクト>/<日付>_<会議名>/`(例 `C:/meetings/digesta/20261014_team-meeting/`)を作り、録画と文字起こしを入れる。プロジェクト共通の設定は `<プロジェクト>/digesta.md`。
- Meet の録画が途中で2本以上に分かれたら(同じ会議の続き)、止めずに親が `ffmpeg -f concat -safe 0 -i list.txt -c copy -movflags +faststart recording.mp4` で1本につなぎ、継ぎ目の秒と欠けた時刻を会議の digesta.md の「事実」に書く。

## 実行時の前置き(Git Bash)

```bash
SK="$(cygpath -m "$HOME/.claude/skills/digesta-windows")"
DG="C:/meetings/digesta"                                      # プロジェクトフォルダ(会議フォルダの親)
export PYTHONUTF8=1                                           # read_text()/write_text() が cp932 で読み書きするのを防ぐ
export PATH="$PATH:$(cygpath "$LOCALAPPDATA")/Pandoc"         # docx を出すときだけ要る(winget で入れた pandoc が PATH に無いとき)
uv run "$SK/scripts/digest.py" status "$DG/<会議>"
```

- uv・ffmpeg 8.0(full build。libass 付き)・pandoc(winget `JohnMacFarlane.Pandoc`)が要る。Playwright の Chromium と Whisper のモデルは初回に自動で取得される。
- `say`(macOS の音声)は使えない。`narration: gemini` か `voicevox` にする。
- Gemini のキーは `digest.py` が、会議の `.env` → プロジェクトの `.env` → 実行した場所の `.env` → 環境変数 `GEMINI_API_KEY` → `~/.config/digesta/gemini.env` の順に探す。値は表示しない・会議フォルダへ書き写さない。

## 文字起こし(asr.py)は API(Soniox)が既定

`asr.py full` と `asr.py windows` は、音声を API に送って起こす(ローカルの faster-whisper は CPU が張り付いて PC が使えなくなるため)。実体は同梱の `scripts/transcribe-file.py`(標準ライブラリだけで動く。別の場所のものを使うときは環境変数 `DIGESTA_TRANSCRIBE_FILE`)。

- 切り替えは環境変数 `DIGESTA_ASR_BACKEND`: `soniox`(既定)/ `groq` / `local`。
  - soniox: 日本語の精度が高く、話者番号(`speaker`)が付く。$0.10/時間。
  - groq: ローカルと同じ Whisper large-v3-turbo を API で動かす。時刻の付き方がローカルと同じ。$0.04/時間。
- キー: 環境変数 `SONIOX_API_KEY` / `GROQ_API_KEY`。無ければ製品版 Whispering の設定(WebView2 の localStorage)から自動で読む。値は表示しない。
- API が失敗したら local に切り替えずにエラーで止まる。ローカルで起こすときは `DIGESTA_ASR_BACKEND=local` を付けて実行し直す(下の「local を選んだとき」に従う)。
- 用語集の語と `asr_prompt` は `--terms` として API に渡る。Soniox は語を渡さないと英語の製品名をカタカナで書く(JavaScript →「ジャワスクリプト」)ので、聞き違えた語は用語集へ足す。
- 区間は分けずに1回で渡してよく、並列にしても PC は重くならない。
- Soniox の出力は、ローカルより文が細かく(113秒で41文、ローカルは22文)、「えーと」「うん」などのフィラーや相づちも残る。字幕にするときは今までどおり文を整える。`words` はサブワード単位(`Java` `Script`)で出る。
- `full` は全編を1回で起こし、`work/transcript_asr.md` の各行に `話者N:` を付ける(番号と人名の対応は会議ごとに確かめる)。同じ結果を `work/win/0.json` と `0-<終了秒>.txt` にも書くので、`find` / `show <会議> 0 <a-b>` / `words <会議> 0 <a> <b>` が全編で使える。
- **準備(P)で `full` を1回だけ流す。** カット表の担当は区間を起こし直さない。追加の `windows` は全編の精度が足りない区間だけ(`win/` に区間が増えると `find` は重複して当たる)。
- **検査 ASR(`check-narration` / `check-video`)も同じ `DIGESTA_ASR_BACKEND` に従う(既定 soniox)。** どちらも API の呼び出しは1回: `check-video` は動画の音声全体を送って部品の境目で切り分け、`check-narration` は全カードの wav を 1.5 秒の無音を挟んでつないで送り、時刻でカードに戻す。話者分離は切る。失敗したら local に切り替えず止まる。
  - 実測(1分テスト。動画 1:52・ナレーション 7 枚 約51秒): check-video **11秒**(local は 5:49 の動画で約16分)、check-narration **10秒**(local 1分43秒)。欠けの疑いは local と同じ 3 本(同じ字幕)、ナレーションの聞き取りも同じ内容。
  - 用語集の語を `--terms` で渡すため、TTS が用語集の語を読み違えても用語集どおりに聞き取ることがある(local は「グラレコ」を「クラレコ」と聞いたが、Soniox は「グラレコ」と出した)。用語集の語の読みを確かめたいときは wav を聞くか local で起こす。
  - 書き出すもの: `work/digest_asr.json`・`digest_asr.txt`(check-video)、`work/narr_all.wav`・`narr_asr.json`(check-narration)。
  - **local のときは1本ずつ、スレッド4・優先度 Idle で流す**(グラレコの描画と重なると PC が重くなった)。6 分の動画で check-video が約16分かかる(部品ごとにモデルを動かすため)。
  `DIGESTA_ASR_BACKEND=local DIGESTA_ASR_THREADS=4 MSYS_NO_PATHCONV=1 cmd /c start "" /low /b /wait uv run "$SK/scripts/asr.py" check-narration <会議>`
- `check-video --reuse` は動画が変わっても古い聞き取りを使う。動画・カット・字幕を変えたあとは付けない。`plan` は原稿を直しても古い wav の尺で見積もるので、原稿を直したら先に `narration` を作り直す。

実測(録画 39:45 の会議を Soniox で全編):

- 所要時間 約2分(ffmpeg での変換 26秒 + アップロード〜結果の受け取り 99秒)。CPU は平均31%(待機時と同程度)で張り付かない。
- 費用 約10円($0.066)。60分の会議なら約15円。
- ローカルの結果(候補区間の約27分)と比べて、語の時刻のずれは中央値 0.12秒、±0.5秒以内が93%、1秒以上は2%。後半ほどずれていく傾向はない。抜けは無く、ローカルが出した幻覚(無音部分の「ご視聴ありがとうございました」)は Soniox には無かった。

## local を選んだとき: 優先度 Idle で1本ずつ

SKILL.md や asr.py の説明には「2〜3本に分けて並行実行すると速い」とあるが、Windows では**やらない**。並列にすると CPU が99%に張り付き、日本語入力もできなくなった。

- `DIGESTA_ASR_BACKEND=local` を付け、優先度 Idle・スレッド4(`DIGESTA_ASR_THREADS=4`。既定は6)で、1本ずつ順に実行する。
- 区間は 180 秒ぶんずつ、9回程度に分ける(60分の会議で 1,619 秒の区間を 1,122 秒で処理。1回 91〜167 秒)。
- Git Bash から Idle で起こすときは、`/low` がパスに変換されないよう `MSYS_NO_PATHCONV=1` を付ける。

```bash
DIGESTA_ASR_BACKEND=local DIGESTA_ASR_THREADS=4 MSYS_NO_PATHCONV=1 cmd /c start "" /low /b /wait uv run "$SK/scripts/asr.py" windows <会議> 248-428
```

- 止めても、終わった区間は `digest/work/win/` のキャッシュが使い回される。

## スタイル

- **動画は business 系がおすすめ。** グラレコは同梱のスタイルの HTML で描く(`references/agents.md` の G)。
- 動画とグラレコでスタイルを分けるときは `style: business`(動画)と `image_style: <グラレコのスタイル>` の2行で分ける。`image_style` は `digest.py image` のときだけ `style` を置き換え、グラレコの HTML も `grareco.<image_style>.html` を使う(Windows 版で足した設定。空なら `style`)。途中で `style` を書き換える手順は要らない。エンディングには `image_style` のグラレコが映る。`cards.html` と `frame.html` が無いスタイル(グラレコ専用の自作スタイルなど)は動画を作れないので、`style` には使わない。
- BGM のプロンプト(`bgm_prompt` が空のとき)は動画の `style` から決まるので、準備で `bgm` を先に作っても作り直しにならない。
- 自作のスタイル(非公開のロゴ入りなど)はスキルの外に置き、`styles_path: C:/path/to/styles` で参照する(区切りは `;`)。
- **録画が無い区間**(録画の開始が会議より遅れた等)は `business-norec`(このスキルの `assets/styles/business-norec/`。business の複製)を使い、`episode.yaml` のその章に `notice: この部分は録画が無いため、ナレーションのみ` と書く。章タイトル・本編の枠・まとめカードの隅に赤い札が出る。本編は `cuts.yaml` の `slide` とナレーションで作る。

## 用語集の読み替え

Gemini TTS は「グラレコ」を「クラレコ」と読んだ。プロジェクトの `digesta.md` の用語集に `読み: ぐられこ` を入れておく。新しい語で読み違えたら、同じように用語集へ `読み:` を足し、`asr.py check-narration` で聞き取れるか確かめる。

## 仕上げ: 720p へ再エンコード

完成動画(1080p)は大きいので、配布用に 720p 版を作る(36MB → 12MB、6分の動画で約67秒)。

```bash
powershell -NoProfile -ExecutionPolicy Bypass -File "$SK/scripts/compress.ps1" "<本編の出力先>" "<配布の出力先>"
```

第2引数を省くと同じフォルダに `<元の名前>_720p.mp4` ができる(1280x720・libx264・crf 28・preset slow・yuv420p・+faststart・AAC 128k ステレオ)。配る名前で出すには `uv run "$SK/scripts/digest.py" path "<会議>" 配布` の出力先を第2引数に渡す。

## 実測(録画 39:45、会議は約60分)

- Claude: 約1,050万トークン(作業担当 opus 750万・カット表 sonnet 200万・グラレコ opus 100万)。
- Gemini: 約16円(TTS 13回・Lyria 1回)。
- 所要: 約1時間(ASR はローカルで約19分。Soniox なら約2分、動画ビルド約7分、check-narration 約3分を含む)。
- 上は親1人で作った旧手順の値。親は指揮だけ・子に任せる今の手順では、録画 35〜43分の会議で Claude 約1,100〜1,700万トークン、所要 約25〜40分だった。

## 担当

詳細と依頼文は `references/agents.md`。見込みは推測で、下の方法で答え合わせする。

| 工程 | モデル | 見込み(フル版・推測) |
|---|---|---|
| 親 | メインセッション | opus 80〜150万 |
| P 準備 | なし(親の bash 1本) | - |
| M 議事録+brief | opus | opus 150〜250万 |
| R カット表 | sonnet | sonnet 40〜80万(全文を読まない。全文を読む旧手順では 424万) |
| G グラレコ | opus | opus 300〜350万 |
| N 文言・原稿 | opus | opus 60〜100万 |
| Q 事実確認 | haiku | haiku 未計測 |
| V ビルドと検査 | sonnet | sonnet 40〜80万 |
| 計 | | 約750〜1,140万、所要 約35分 |

合格の目安: Claude 合計 700万以下、親 150万以下、所要 40分以下。

### 実測の答え合わせ

1. 開始前と終了後に、ユーザーが `/usage` の利用枠の値を控える(割合の実測はこれしかない)。
2. 終了後、親が軽いモデル(sonnet)の子を1体起動し、次を集計させる。
   - 対象: `~/.claude/projects/<cwd を変換した名前>/<セッションID>.jsonl`(親)と、同じフォルダの `<セッションID>/subagents/agent-*.jsonl`(子)。
   - 方法: `message.id` で重複を除き、担当ごとに応答回数・`input`・`cache_read`・`cache_creation`・`output`・合計を出す。各ファイルの最初と最後のタイムスタンプを工程の開始・終了とする。`scripts/usage.py` は1応答を重複して数えるので使わない。
   - 毎回見る項目: 親の往復数・平均入力・子の最大入力。膨らんだ担当だけを見直す。
3. 上の表と並べ、外れた担当の往復数と1往復あたりの文脈量を見る。
4. 品質: 決定事項・TODO がすべて clip か recap に入っている(V の ID 照合)、check-video の本当の欠けが 0、グラレコと動画をユーザーが目と耳で前回と比べて劣化していない。

## 元の digesta から手直しした点

差分は git の履歴(upstream の e9ccd09 の `skills/digesta/` との比較)で見る。

- `digest.py sheet`: Windows の ffmpeg は `-pattern_type glob` が無いので、連番で読む。
- Chromium の候補に `AppData/Local/ms-playwright/.../chrome-headless-shell.exe` を追加。
- 字幕フィルタの `fontsdir` を相対パスにした(`C:` の `:` が ffmpeg の区切りと衝突するため。`ff_fontsdir()`)。
- `image_style`: グラレコだけ別のスタイルで描く設定を足した。
- `log_api()`: 環境変数 `DIGESTA_API_LOG` を指定したときだけ、Gemini の呼び出しを1行ずつ記録する(計測用。キーは書かない)。
- `asr.py`: スレッド数を `DIGESTA_ASR_THREADS` で変えられるようにした。`full` と `windows` を API(既定 Soniox。`DIGESTA_ASR_BACKEND`)で起こすようにした。API の呼び出しは同梱の `transcribe-file.py`。
- `compress.ps1`: 配布用の 720p 版を作る。
- `business-norec` スタイル、`brief.md` のひな形、子エージェントに分けた進め方(`references/agents.md`)を足した。
