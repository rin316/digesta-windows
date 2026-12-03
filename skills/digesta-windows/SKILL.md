---
name: digesta-windows
description: 【Windows 向け改変版】tell-k/digesta を Windows で動くよう改変した版(元のプラグインの /digesta とは別の skill)。会議や勉強会の録画と文字起こしがあるフォルダから、議事録(Markdown / docx)、グラフィックレコーディング画像、ダイジェスト動画を作る、または作り直す。「この会議の議事録を作って」「tech-lunch/012 のグラレコとダイジェストを作って」「議事録を docx でも出して」「画像だけ作り直して」「ナレーションを直したから動画を更新して」「BGM を小さく」「この字幕を直して」のように、録画フォルダをもとにした議事録、グラレコ、ダイジェスト動画、ナレーション原稿、カット表、字幕に関わる依頼では、スクリプトを自作せず必ずこの skill を使う。
argument-hint: "<会議のディレクトリ> [minutes|image|video|all] [--fresh] [直したい内容]"
---

# digesta: 会議ダイジェスト

> tell-k/digesta(https://github.com/tell-k/digesta)のコミット e9ccd09(2026-10-14)をもとに Windows 向けに改変した版。ライセンスは同梱の `LICENSE`(MIT)。
>
> **このファイルは親(メインセッション)向け。親は指揮だけを行い、実作業は子エージェントに任せる。担当と依頼文は `references/agents.md`、Windows の前置きと実測は `references/windows.md`。**
>
> **このファイルと同じフォルダに `LOCAL.md` があれば最初に読み、その指示を優先する。**

会議1回分のフォルダ(録画と文字起こし)から、次の3つを作る。

- **議事録**: 決定事項や発表の要点をまとめた文書。Markdown と docx
- **グラレコ画像**: 内容を1枚にまとめた手描き風の画像(4K と 1920)
- **ダイジェスト動画**: 発言者本人の声の切り抜きに、字幕、ナレーション付きのカード、BGM を付けた数分の動画

見た目は**スタイル**で切り替える(`doodle` / `business` / `pop` / `mono`。`styles_path` で自作のスタイルも足せる)。動画とグラレコで分けるときは設定の `style`(動画)と `image_style`(グラレコ)を使う。内容はすべてテキストで持ち、ビルドはスクリプトに任せる。

## 引数

`$ARGUMENTS`

- 1つ目: 会議のディレクトリ(例 `C:/meetings/digesta/20261014_team-meeting`)。指定がなければ、どの会議かを尋ねる。
- 2つ目: 作るもの。`minutes`(議事録)、`image`(画像)、`video`(動画)、`all`(全部、既定)。`minutes,image` のように並べてもよい。
- `--fresh`: 既存のテキストを捨てて、素材から書き直す。これがない限り、既存のテキストは残して使う。
- それ以外の文は、直したい内容として読む(「TODO の期限を直して」「まとめカードの2つ目を短く」「docx でも出して」など)。

## フォルダ構成

```
<プロジェクト>/                 例: C:/meetings/digesta/
├── digesta.md                 プロジェクト共通の設定・ルール・用語集(人名・用語の表記、読み、聞き違い)  ← 人が編集する
└── <会議>/                    例: 20261014_team-meeting/
    ├── 録画(mp4 など)と文字起こし(docx / vtt / srt / txt / md)   元素材。変更しない
    ├── digesta.md             この会議だけの設定・ルール・用語集。プロジェクトより優先  ← 人が編集する
    ├── digest/
    │   ├── minutes.md         議事録の正本                  ← 人が編集する
    │   ├── grareco.<style>.html / icons.<style>.js   グラレコ本体と追加イラスト  ← 人が編集する
    │   ├── episode.yaml       動画のカードの文言            ← 人が編集する
    │   ├── cuts.yaml          動画のカット表と字幕          ← 人が編集する
    │   ├── narration.md       動画のナレーション原稿        ← 人が編集する
    │   ├── lib/               描画ライブラリ(自動生成。編集しない)
    │   └── work/              中間ファイル(消してよい)
    │       ├── brief.md       子どうしの受け渡し(章・決定事項と ID・章ごとの主張・話者・要確認)。持ち主は議事録担当
    │       └── win/0.json     全編の文字起こし(asr.py full が作る。find / show 0 で読む)
    └── output/                成果物。動画は <YYYYMMDD>_<動画名>_ダイジェスト.mp4(配布)、_本編.mp4・_完全版.mp4(途中)。動画名は episode.yaml の file_name、無ければ label
```

`digest/` 直下のテキストと `digesta.md` は、ユーザーが手で直している前提で扱う。頼まれていない箇所を書き換えない。`--fresh` のときだけ、素材から書き直してよい。

## スクリプト

```bash
SK="$(cygpath -m "$HOME/.claude/skills/digesta-windows")"; export PYTHONUTF8=1   # 前置きの全体は references/windows.md
uv run "$SK/scripts/digest.py" <command> <会議> [options]   # init / status / minutes / image / video / narration / bgm / voices / sheet / grid / crop / frames / plan
uv run "$SK/scripts/asr.py" <command> <会議> [引数]          # full / windows / show / find / words / check-narration / check-video
```

## 親は指揮だけ

費用の大半は、長くなった文脈を1往復ごとに読み直すことで決まる。親は起動と照合だけを行う。

- **会議1回につき、新しいセッションで始める。** 別の作業の続きで始めない。
- **全ての子は親が起動する。** 子の中から子を起動しない。サブエージェントの中から digesta を回さない。
- **親が読むのは** この SKILL.md、`references/agents.md`、`status` の出力、子の報告(1体15行以内)、最後に brief.md の「## 要確認」節だけ。文字起こし・メモ・rules.md・各手引き・minutes.md・画像・ログ全文は読まない。
- **親が直接やってよいのは** `status`、準備(P)の1本、設定1行の変更(`bgm_gain` など)、`minutes` の再出力だけ。`image` と `video` は必ず子に出す。
- **待ちは通知で。** 子もコマンドも完了の通知が届く。`sleep` や `tail` で確かめる往復をしない。
- ユーザーに中身を聞かれたら、素材を読まずに議事録担当(M)へ SendMessage で聞く。

## 進め方

### 0. 状況をつかむ

1. `digest.py status <会議>` で、何があり、何が古いかを見る。
2. 依頼がどれに当たるかを決める。
   - **テキストがまだない、または `--fresh`** → 下の 1〜4 を全部。
   - **ユーザーが手で直した(「直したので作り直して」)** → テキストには触らず、V(ビルドと検査)だけ。
   - **直しを頼まれた・一部だけ** → `references/agents.md`「一部だけの依頼・直し依頼」の表で担当を決める。
   - **議事録の形式だけ** → 親が `digest.py minutes <会議> --format docx`(または `both`)。
   - **声のサンプル** → 親が `digest.py voices <会議> 声の名前…` を実行し、ファイルの場所を伝える。
   - **スタイルを変えたい** → 親が設定(`style` / `image_style`)を1行変え、G・V を起動する。pop ならキャラクター定義が要る(`references/styles.md`。G に読ませる)。

途中で確認を挟まず、最後まで作ってから見せる。止めるのは、次の「外部送信の確認」と、API キーがない、録画が複数あってどれか特定できない(同じ会議が2本に分かれただけなら `references/windows.md` のとおりつないで進める)、といった先に進めない場合だけ。録画がないことは止める理由にならない(動画はスライドで作る)。

### 外部送信の確認

文字起こし(Soniox)、ナレーション(Gemini TTS)、BGM(Lyria)は、音声・原稿・音楽の指示を社外に送る。会議の内容は社外秘のことがあるので、プロジェクトごとに一度だけ確認する。

- `digesta.md` の設定 `external_api` が `ask` のままだと、スクリプトは送る前に止まる。そのときはユーザーに「音声を Soniox に、ナレーション原稿(会議の要約 10 文ほど)と音楽の指示を Google の Gemini API に送ってよいか」を尋ね、答えを `external_api: allow` か `deny` として書く。日付と一言の経緯もコメントに残す。
- `deny` のときは、文字起こしは `DIGESTA_ASR_BACKEND=local`(`references/windows.md`)、ナレーションは VOICEVOX、BGM なしで作る。
- スクリプトが使う上の送り先のほかに、会議の内容を外部の AI サービスへ送らない(子も同じ)。
- 確認待ちの間も、議事録と画像は先に進める。

### 1. 準備(P)

親が `run_in_background` で1本だけ流す(`references/agents.md`「P の1本」)。init → `asr.py full` ∥ `sheet` ∥ `bgm`。子は使わない。

### 2. 子を起動する

`references/agents.md` の担当表と依頼文のひな形を使う。並列にできる担当は1つのメッセージで同時に起動する。モデルの割り当ては担当表のとおり。

1. P の完了後: **M 議事録+brief**(opus)。
2. M の完了後: **G グラレコ**(HTML で描く。opus)・**N 文言・原稿**(opus)・**Q 事実確認**(haiku)・**R カット表**(sonnet。全文を読まず brief の秒から区間を引く)。
3. G・N・R がそろったら: **V ビルドと検査**(sonnet)。`image` と `video` は同時に走らせない。
   - `work/opening_still.png`(冒頭の静止画)があれば、動画の最初(0:00)にそれを1.0秒、続けて本編のタイトル画面を2.5秒止めて付け、配るのは完全版を 720p にした `<YYYYMMDD>_<動画名>_ダイジェスト.mp4`。無ければ本編を 720p にして同じ名前で出す

### 3. 照合する

- 子の報告の「申し送り」「省略・失敗」を見て、必要な担当へ SendMessage で回す(差し戻しの経路は `references/agents.md`)。
- Q の指摘は M に直させ、変わった ID だけを G・N・R に伝える。
- V が ID 照合で止まったら、clip 側の不足は R、recap 側の不足は N へ戻す。
- 同じ不良が2回直しても残るときだけ、その担当を1段上のモデル・effort で新しく起動する。

### 4. 報告する

次を短く伝える。

- 成果物の場所(動画は尺も)と、今回作り直した部分
- brief.md の「## 要確認」(文字起こしだけが根拠の人名・固有名詞、素材と食い違った事実)
- `digesta.md` の用語集に足した・直した語(子の報告から)
- 耳で確認してほしい点(声の抑揚、BGM の音量、整音の効き具合。エージェントは音を聞けない)
- 配布先(Google ドライブや Slack)にアップしたあと、プレビューで一度聞いてもらうこと
- 直したいときに編集するファイル(議事録 `digest/minutes.md`、原稿 `digest/narration.md`、字幕やカット `digest/cuts.yaml`、表記や読み `digesta.md`)

## 参照ファイル

| ファイル | 読む人・読むとき |
|---|---|
| `references/agents.md` | 親。担当表・起動順・依頼文・ファイルの持ち主・差し戻し・直し依頼の割り当て |
| `references/windows.md` | 親と子。Windows の前置き・ASR の負荷対策・スタイル・720p 化・実測と答え合わせ |
| `references/rules.md` | 子。毎回、最初に |
| `references/minutes-guide.md` | M。素材の理解(0章)・議事録の型・書き方・出力形式 |
| `references/grareco-guide.md` | G。部品、イラスト、収まりの調整 |
| `references/video-guide.md` | R・N・V。3つのテキストの書き方、音の設定、検証、よくある直し |
| `references/styles.md` | G。スタイルごとのグラレコの書き方・切り替え・追加 |
| `assets/templates/` | ひな形。`brief.md`、`minutes-meeting.md`、`minutes-study.md`、`episode.yaml`、`cuts.yaml`、`narration.md` |
| `assets/examples/study/` | 書き方の作例(架空の勉強会) |
