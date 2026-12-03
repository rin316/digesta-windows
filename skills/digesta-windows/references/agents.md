# 子エージェントの担当と依頼文

親(メインセッション)は指揮だけを行い、素材の理解・執筆・描画・ビルド・検査はすべて子に任せる。費用の大半は、長くなった文脈を1往復ごとに読み直すことで決まるため、文字起こし・手引き・画像・長いログを親の文脈に入れない。

- **全ての子は親が起動する。** 子の中から子を起動しない(入れ子にしない)。サブエージェントの中から digesta を回さない。
- 子は skill の文脈を持たない。依頼文に「読むファイル」「Windows の前置き」「返すもの」を必ず書く(下のひな形をそのまま埋める)。
- 子は Claude Code の Agent ツールで起動する(`subagent_type: general-purpose` に、担当表の `model` を指定)。CLAUDE.md や MCP を読み込まない軽いカスタムエージェント(`.claude/agents/*.md`)を用意していれば、それを使うと往復ごとの文脈が軽くなる。
- 外部の AI サービスには会議の内容を送らない。送ってよいのは、`external_api: allow` の会議で、スクリプトが使う Soniox(音声)と Gemini(原稿・BGM の指示)だけ。

## 担当表

| 工程 | model | やること | 待つもの | 並列の相手 |
|---|---|---|---|---|
| P 準備 | なし(親の bash 1本) | init → asr.py full ∥ sheet ∥ bgm | なし | なし |
| M 議事録+brief | opus | minutes.md・brief.md・episode.yaml の章の骨組み・digesta.md の事実と用語集、`minutes` の出力 | P | なし |
| G グラレコ | opus | grareco.<style>.html・icons、`image` で描画し収まりと誤字を直す | M | N・Q・R |
| N 文言・原稿 | opus | episode.yaml(章以外)・narration.md、`narration` → `check-narration` | M | G・Q・R |
| Q 事実確認 | haiku | 決定・TODO・数値・人名の根拠と、brief の抜けを探す。ファイルは書かない | M | G・N・R |
| R カット表 | sonnet | brief の秒から区間を引いて cuts.yaml、`plan` で cuts 側の誤りを直す。全文は読まない | M | G・N・Q |
| V ビルドと検査 | sonnet | ID 照合 → plan → video → check-video → frames → 冒頭静止画の前付け → 720p と検査 | G・N・R | なし |

- グラレコは HTML で描く(G)。画像生成ツールなどで作ったグラレコ画像を使うときは、下の「一部だけの依頼・直し依頼」の「既存のグラレコ画像を使う」に従う。そのとき動画の最初(0:00)に、右下へ「▶ ダイジェスト動画」の再生ボタンを重ねた静止画を付ける(グラレコ画像と見分けるため)。
- 判断の誤りが後工程すべてに響く M と、見せ方の判断が品質を決める G は、effort を上げられるなら高めにする。
- R は全文を読まず、brief の秒と `find` / `show` で必要な区間だけを読む(2026-10-02 の本番で、話者付き全文を読んだ R が1往復 約11万・計 424万トークンに膨らんだため)。録画マップ(recmap.md)の段は廃止し、話題の区切りと話者は brief に任せた。
- 同じ不良が2回直しても残るときだけ、その担当を1段上のモデル・effort(R・Q なら opus)で新しく起動し、根拠の箇所と判断点を渡す。全工程を上げはしない。

## 起動の順(DAG)

```text
[親] status・external_api の確認・依頼範囲の確定
  ▼
[P] 親が run_in_background で1本: init → ┬ asr.py full(Soniox 約2分。win/0.json も作る)
                                         ├ digest.py sheet
                                         └ digest.py bgm(external_api: allow のときだけ)
  ▼
[M] opus
  ├──────┬──────┬──────┐
  ▼      ▼      ▼      ▼
[G]    [N]    [Q]    [R]        ← 1つのメッセージで同時に起動
  └──────┴──────┴──────┘
  ▼
[V] sonnet → [親] 報告
```

P の1本(親が実行。`<会議>` は絶対パス):

```bash
SK="$(cygpath -m "$HOME/.claude/skills/digesta-windows")"; M="<会議>"; export PYTHONUTF8=1
[ -d "$M/digest" ] || uv run "$SK/scripts/digest.py" init "$M" 2>&1 | tail -3     # digest/ が無いときだけ
L="$M/digest/work"
uv run "$SK/scripts/asr.py" full "$M" > "$L/p_asr.log" 2>&1 &
uv run "$SK/scripts/digest.py" sheet "$M" > "$L/p_sheet.log" 2>&1 &
uv run "$SK/scripts/digest.py" bgm "$M" > "$L/p_bgm.log" 2>&1 &     # external_api: allow のときだけ。BGM のプロンプトは動画の style で決まる
wait; tail -n 2 "$L"/p_*.log
```

- 文字起こしが既にある(`transcript_asr.done` がある)ときは `asr.py full` を外す。
- 同時に走らせない組み合わせ: `image` と `video`(両方が `digest/lib` を同期し、別スタイルのファイルを消す)、`narration` と `video`、local で流すときの検査 ASR 2本(`check-narration` と `check-video`)、開始秒が同じ `asr.py windows`。上の順を守れば重ならない。
- Q の指摘は、M へ SendMessage で直させる(直したら M が `minutes` を再出力)。変わった ID だけを、走っている G・N・R へ SendMessage で伝える。Q を待ってから G・N・R を起動しない(最長の経路が延びる)。

## 親が読むもの・読まないもの

- 読む: `SKILL.md`、このファイル、`digest.py status` の出力、子の報告(1体15行以内)、最後の報告用に brief.md の「## 要確認」節だけ(`sed -n '/^## 要確認/,/^## /p' <会議>/digest/work/brief.md`)。
- 読まない: 文字起こし・メモ、rules.md、各手引き、brief.md の本文、minutes.md、画像・フレーム、ビルドのログ全文。
- 親が直接やってよいもの: `status`、P の1本、設定1行の変更(`bgm_gain` など)、M の直し後の `minutes` 再出力、`minutes --format`。`image` と `video` は必ず子に出す。
- ユーザーに中身を聞かれたら、親は素材を読まず、M に SendMessage で聞く。

## 共通の前置き(全員の依頼文の先頭に付ける)

子は skill の文脈を持たないので、省略せずに全部書く。

```
作業フォルダ(会議): <会議の絶対パス>
skill(以下 SK): ~/.claude/skills/digesta-windows
Windows・Git Bash。コマンドの前に必ず次を実行する(1つの bash の中で):
  SK="$(cygpath -m "$HOME/.claude/skills/digesta-windows")"; export PYTHONUTF8=1
  export PATH="$PATH:$(cygpath "$LOCALAPPDATA")/Pandoc"      # docx を出すときだけ
  (Gemini のキーは digest.py が .env・環境変数・~/.config/digesta/gemini.env から読む。N と V だけ使う)
  スクリプトは uv run "$SK/scripts/digest.py" <command> <会議> / uv run "$SK/scripts/asr.py" <command> <会議>
最初に読む: $SK/references/rules.md、<会議>/../digesta.md、<会議>/digesta.md(設定・ルール・用語集。会議のほうが優先)、
  あれば <会議>/digest/work/brief.md(M 以外)
禁止: API キー・.env の中身を表示しない、ファイルに書き写さない。元素材(録画・メモ・文字起こし)を変えない。
  担当外のファイルを書かない(下の「ファイルの持ち主」)。git commit・外部への投稿をしない。
文字起こしは全文を読まない: asr.py find <会議> <語> / show <会議> 0 <a-b> / words <会議> 0 <a> <b> で必要な文だけ
  (全編は work/win/0.json。話者付きの全文は work/transcript_asr.md)。
長いコマンドは run_in_background で起動し、完了の通知を1回だけ待つ。数十秒おきに確かめない。
  sleep 600 のような長い固定待ちはしない(様子見が要るなら sleep 60 以内)。
検査 ASR(check-narration / check-video)は既定で Soniox に1回だけ送る(10〜30秒。そのまま実行してよい)。
  失敗したら local に切り替えず、理由を報告して止まる。DIGESTA_ASR_BACKEND=local を指示されたときだけ、1本ずつ、スレッド4・優先度 Idle で:
  DIGESTA_ASR_BACKEND=local DIGESTA_ASR_THREADS=4 MSYS_NO_PATHCONV=1 cmd /c start "" /low /b /wait uv run "$SK/scripts/asr.py" <check-…> <会議>
Python でファイルを書くときは encoding='utf-8', newline='\n'。
事実: brief.md にない数値・固有名詞・決定事項を足さない。新しく見つけたものは報告の「申し送り」へ。
```

## 報告の形(全員共通。15行以内)

```
## 成果物      パスのみ(中身は貼らない)
## 判断した点  3行まで
## 要確認      文字起こしだけが根拠の人名・数値(brief の要確認に無いものだけ)
## 申し送り    他の担当に渡すこと(聞き違い候補、recap に入れてほしい ID など)
## 省略・失敗  手順｜⏭/❌｜理由(無ければ「省略なし」)
```

## 依頼文

### M 議事録+brief(opus)

```
目的: digest/minutes.md と digest/work/brief.md を書き、digest.py minutes で出力する。episode.yaml の章の骨組みも書く。
読む: $SK/references/minutes-guide.md(「0. 素材を理解する」から)、$SK/assets/templates/brief.md、
  $SK/assets/templates/minutes-meeting.md か minutes-study.md、work/sheet.jpg を1枚。
  work/transcript_*.md(メモ)は要約部と録画の無い区間だけ通読し、ほかは find/show で裏を取る。
手順:
1. 会議の種類・章立て・録画とメモの時刻のずれを決め、<会議>/digesta.md の事実の節と用語集に書く。
2. minutes.md を書き、決定事項に D1…、TODO に T1… の ID を振る。digest.py minutes <会議> を実行する。
3. brief.md をひな形どおりに書く(章、決定事項・TODO と根拠、章ごとの主張と必須 ID、録画なし話題、話者、要確認、使わない区間)。
   話者は別区間の番号を同じ人物と決めつけない。根拠が無ければ実名を書かない。
   章の「録画」欄に録画の秒範囲を、章ごとの主張に「話題と秒」(話題ごとのおおよその秒範囲と、find で引ける語)を書く。
   カット表担当(R)は全文を読まず、この秒と語だけを手がかりに区間を引く。
4. digest/episode.yaml が無ければ $SK/assets/templates/episode.yaml をもとに、label・date と chapters の
   title・who/short・color(録画なしの章は notice)だけを書く。recap・crop・ending・outro は書かない(N と R の担当)。
返す: 報告の形。章の一覧(番号と題名)と ID の件数を「判断した点」に。
```

### R カット表(sonnet。M の完了後に起動)

```
目的: digest/cuts.yaml を書き、digest.py plan で cuts 側の誤りを直す。尺の目安: <分>
読む: $SK/references/video-guide.md「2. カットの選び方」、$SK/assets/templates/cuts.yaml、digest/work/brief.md、work/sheet.jpg。
読まない: work/transcript_asr.md(話者付き全文)、work/win/0-*.txt、show <会議> 0 で章をまるごと(数百秒)出すこと。
  文字起こしは下の手順で必要な区間だけ引く(全文を読むと1往復が10万トークンを超え、往復のたびに読み直しになるため)。
区間の引き方(章ごとに繰り返す):
1. brief の「章」の録画の秒範囲、「決定事項・TODO」の根拠の秒、「章ごとの主張」の「話題と秒」を書き出す。これが候補の地図になる。
2. 必須 ID ごとに、根拠の秒の前後 20 秒を show で読む: asr.py show <会議> 0 <根拠の開始-20>-<根拠の終了+20>。
3. 秒が書いていない話題・補助の話題は、brief の語(固有名・数値・言い切りの語。「10月」のような短い一般語は避ける)を
   asr.py find <会議> <語> <語> で引き、当たった秒の前後 30 秒だけを show で読む。章の秒範囲の外で当たったものは捨てる。
4. clip の切れ目は、決めた区間の端だけ asr.py words <会議> 0 <a> <b> で語の時刻を見て、語の途中で切らない
   (始まりは語の 0.2〜0.4 秒前、終わりは語の後ろ)。
5. 話者・人名は brief の「話者」節だけを使う。brief に無い人名を字幕に出さない。
6. crop は画面共有の区切りごとに digest.py crop <会議> <秒>(画像は区切りごとに1枚まで)。brief の「会議」に crop 値があれば使う。
   既定は登壇者カメラのタイルも含む範囲(crop の検出値。スライドだけに絞らない)。会議の digesta.md の「## 表現」に「スライドだけ」とあるときだけスライド部分に絞る。
目安: show で読む量は章あたり 2〜4 回・各 60 秒以内。足りないと感じたら、範囲を広げる前に find の語を変える。
手順: brief の章・必須 ID・章ごとの主張に沿って、上で引いた区間から cuts.yaml を
  $SK/assets/templates/cuts.yaml の形式で書く。録画のある clip にはすべて crop を書く。
  各 clip の「- start:」行の末尾に「# 必須: D1 T3」の形で、その clip で触れた ID を書く。
  録画なし話題は brief の番号・順のまま slide で書く(順を変えない・足さない)。
  digest.py plan <会議> を実行し、cuts 側の誤り(YAML・字幕の長さ・区間外の字幕)だけ直す。原稿の見出し漏れの警告は N の担当なので無視してよい。
  尺が目安を大きく超えたら雑談・経緯から削る(必須 ID は削らない)。
  聞き違いは用語集に書かず、申し送りに書く。使わない区間(brief の「使わない区間」)は clip にしない。
返す: 報告の形。章ごとの話題と秒数、clip に入れた ID の一覧。
```

### G グラレコ(opus)

```
目的: digest/grareco.<image_style または style>.html(と必要なら icons.<同>.js)を書き、digest.py image <会議> で描画し、収まりと誤字を直す。
読む: $SK/references/grareco-guide.md、$SK/references/styles.md の該当スタイルの節(business 系・自作スタイルは
  スタイルのフォルダの grareco-base.html も)、digest/minutes.md、brief.md。
  「2a. 書く前に抜き出す」は brief の「章ごとの主張」をそのまま使う。章の色は brief の color。
手順: 書く → image → コンソールの余白・はみ出しを直す → output の 1920 版を1枚、4K のパネル切り出しはパネル数まで読む。
  video と同時に image を走らせない(親が順を守る)。
  タイトル(h1)に会議名を入れる。録画が無い章(episode.yaml の notice)には「録画なし」の札を付ける。
返す: 報告の形。載せた数値・固有名詞のうち brief に無いもの(0件が正常)。
```

### N 文言・原稿(opus)

```
目的: episode.yaml(章以外)と narration.md を書き、音声を作って読みを確かめる。
読む: $SK/references/video-guide.md「3. 動画の情報」「4. ナレーション原稿」「2b. 録画がないとき」の原稿の部分、
  $SK/assets/templates/episode.yaml・narration.md、brief.md、digest/episode.yaml(M が書いた章の骨組み)。
  cuts.yaml は読まない(並行して R が書いている)。
手順:
1. episode.yaml の章(title・who/short・color・notice)は変えない。recap(章ごとに必須 ID を優先して3つまで)、
   opening・ending・outro などを書く。各 recap 項目の「- icon:」行の末尾に「# 必須: D2」の形で ID を書く。crop は書かない。
2. narration.md: opening / ch* / recap* / ending / outro と、brief の録画なし話題 t章-話題 を書く。
3. digest.py narration <会議> → check-narration(前置きの検査 ASR の形で)。音として違う箇所だけ、用語集の「読み:」
   (書く直前に読み直し、自分の行だけ足す)か ## 読み で直し、--only <カード名> --force で作り直す。
   Soniox には用語集の語を渡すので、読み違えた語が用語集どおりに聞き取られて見逃すことがある。用語集の語の周りは
   原稿の前後の音(助詞・語尾)も見て、怪しければ wav を聞くか DIGESTA_ASR_BACKEND=local で確かめる。
4. 録画に話し声が無いとき(画面録画のデモなど)だけ: R の cuts.yaml ができてから、clip ごとの実況原稿を
   $SK/scripts/voiceover/README.md のとおり clip_voice.yaml に書いて声を作る(video-guide「4.」の無音の録画の項)。
   重ねるのは V が video の後に行う。
返す: 報告の形。recap に入れた ID の一覧。
```

### Q 事実確認(haiku)

```
目的: 議事録と brief の事実を、素材で確かめる。ファイルは書き換えない。
読む: digest/minutes.md、digest/work/brief.md、work/transcript_*.md(メモ)。
手順:
1. 決定事項・TODO・数値・人名を1件ずつ、メモか asr.py find/show で根拠を指させるか確かめる。
2. メモの議題見出しと各議題末尾の結論・未決を短く読み、brief に無い決定・TODO を探す。
返す: 「指させない/食い違う/抜けている」項目だけを15行以内で(ID・内容・根拠の秒かメモの時刻・どう違うか)。無ければ「なし」。
```

### V ビルドと検査(sonnet)

```
目的: 動画をビルドして検査し、720p 版を作る。文言(字幕・原稿・カード)は直さない。直すべき点は報告する。
手順:
1. ID 照合: brief の「決定事項・TODO」の ID 一覧と、grep -o '# 必須:.*' digest/cuts.yaml digest/episode.yaml の結果を突き合わせる。
   どちらにも無い ID があれば、ビルドせずに報告して止まる。
2. digest.py plan <会議>。誤り・原稿の欠け・余分な原稿・カードの省略の警告を挙げる。exit 0 だけで合格にしない。
   YAML の引用符忘れなど形式の誤りだけは直してよい。
3. digest.py video <会議>(run_in_background。通知を1回待つ)。音声の検査で止まったら、検査を外したり緩めたりせず、
   $SK/references/video-guide.md「音声を加工するときの決まり」を読んで原因を報告する。
   N が clip_voice.yaml を作った回(無音の録画)は、続けて $SK/scripts/voiceover/README.md の overlay で clip の声を重ねる。
4. check-video(前置きの検査 ASR の形で。Soniox なら動画全体を1回送って 10〜30 秒。local だと 6 分の動画で約16分かかる)。
   動画・カット・字幕を変えたあとは --reuse を付けない(古い聞き取りを使うため)。
   欠けの疑いは asr.py show で前後を読み、意味の判断が要るものは報告に回す。
5. digest.py frames <会議> の work/frames.png を1枚読む(必要なときだけ --all)。
   グラレコも grep で確かめる: grep -o '<h1.*</h1>' digest/grareco.*.html に minutes.md の会議名(例: 週次定例)が入っているか。
   grep -c 'notice:' digest/episode.yaml が1以上なら、grep -c '録画なし' digest/grareco.*.html も1以上か。欠けは戻し先 G で報告する。
6. 冒頭静止画の前付け: digest/work/opening_still.png を 1.0秒、続けて本編の先頭のタイトル画面(アジェンダ)を 2.5秒止めて延ばし
   (どちらも無音)、本編につないだ完全版(`uv run "$SK/scripts/digest.py" path "<会議>" 完全版` の出力先)を ffmpeg で作る。タイトル画面は 0.6秒ほどで消える作りのため
   (2026-11-02 林さん指示)。例: filter_complex で [静止画]→[1:v]tpad=start_mode=clone:start_duration=2.5、[1:a]adelay=2500:all=1、
   静止画側は anullsrc 1.0秒、concat=n=2:v=1:a=1。fps・解像度・音声形式は本編に合わせ、libx264 yuv420p・AAC で再エンコード。
   先頭4秒を数コマ抜いて Read で確かめる。
   opening_still.png が無い(HTML でグラレコを描いた回)ときはこの手順を飛ばし、7 の入力は本編にする。
7. 配る動画を 720p で作る: powershell -NoProfile -ExecutionPolicy Bypass -File "$SK/scripts/compress.ps1" "<完全版の出力先>" "<配布の出力先>"。出力先は `uv run "$SK/scripts/digest.py" path "<会議>" 完全版` と `... 配布` で得る(冒頭静止画が無いときは入力を本編にする)。
   続けて 720p に対して ffprobe(解像度・尺・音声)、ffmpeg -v error -i <720p> -f null -(復号)、
   ffmpeg -i <720p> -af ebur128=peak=true -f null -(LUFS・ピーク)。尺の差は 1080p と 0.1 秒以内が目安。
8. R・N から申し送られた聞き違いは、最後に用語集を読み直してから「聞き違い:」に追記する。
返す: 報告の形。成果物と尺・LUFS、直すべき箇所(ファイル・箇所・直し方・戻し先 M/R/N/G)。問題なければ「なし」。
```

## ファイルの持ち主(同時に書かないため)

| ファイル | 持ち主 |
|---|---|
| minutes.md・brief.md・digesta.md の事実の節 | M(完了後は親の指示でだけ変える) |
| episode.yaml の章(title・who/short・color・notice) | M |
| episode.yaml の章以外・narration.md | N |
| 用語集の「読み:」 | N(書く直前に読み直す) |
| 用語集の「聞き違い:」 | R・N は書かず申し送り → V が最後に読み直してから追記 |
| cuts.yaml | R |
| grareco.*.html・icons.*.js | G |

## 差し戻しの経路

| 不良 | 戻し先 |
|---|---|
| 事実・決定の抜け・数値 | M(直したら `minutes` を再出力。変わった ID を G・N・R に伝える) |
| 必須 ID が clip にない・字幕の欠け・crop | R(新しく起動し、brief と cuts.yaml と直す箇所を渡す) |
| 必須 ID が recap にない・読み・カード文言 | N(原稿を直したら N が `narration` を作り直してから V が `plan`。古い wav の尺で見積もらないため) |
| グラレコの誤字・はみ出し | G →(動画があれば)V の 6〜7 だけ |
| コマンドの失敗・音量 | V |

## 一部だけの依頼・直し依頼

| 依頼 | 担当 |
|---|---|
| `minutes` だけ | P(bgm なし)→ M →(Q) |
| `image` だけ | brief が無ければ M の短い版(minutes.md から brief だけ作る。通読しない)→ G |
| 既存のグラレコ画像を使うよう指示された | G を起動せず、親が画像を `output/<会議フォルダ名>_graphic_1920.png`(1920x1080 の白背景の中央に収める)に置き、その右下に再生ボタン(濃灰の角丸、赤丸の▶、白文字「ダイジェスト動画」)を重ねた `work/opening_still.png` も作る(子1体に任せてよい。Pillow は uv run --with pillow)。指示が無ければ通常どおり G が作る |
| `video` だけ | brief が無ければ M の短い版 → R・N → V |
| 議事録の文言・形式 | ユーザーが直したなら親が `minutes`。文言の直しを頼まれたら M を新規起動(brief も合わせて直させる) |
| 画像だけ直す | G →(動画があれば)V |
| 原稿・まとめカード・告知 | N → V |
| 字幕・カット・尺 | R(brief と cuts.yaml を読ませて新規起動)→ V |
| BGM 音量・声・スタイル | 親が設定1行 → V |
| 手で直したので作り直して | V だけ |

## 待ち方

- 子の完了は通知で届く。待つ間に `sleep` や `tail` で確かめる往復をしない。
- 時間のかかるコマンド(文字起こし、ビルド、音声合成)は、子の中でも `run_in_background` で起動し、通知を1回待つ。
- 並列に進められる担当は、1つのメッセージで同時に起動する。
- `sleep 600` のような長い固定待ちはしない。様子見が要るときは `sleep` 60秒以内で確かめ、終わっていればすぐ次へ進む(2026-10-16、V が固定待ちで約14分かかった)。
