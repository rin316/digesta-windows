# voiceover: 本編 clip に実況の声を重ねる(後処理)

`digest.py` は本編の clip に声を重ねられない(声が入るのはカードと slide 話題だけ)。話し声の無い録画(画面録画のデモ)では、カードの間が無音になるので、clip ごとの実況原稿から声を作り、`digest.py video` の出力に後から重ねて BGM を混ぜ直す。`digest.py` 本体は変えない(import して `tts` などを呼ぶ)。

## ファイル
| パス | 役割 |
|---|---|
| `<会議>/digest/work/clip_voice.yaml` | clip ごとの実況原稿。区間は `cuts.yaml` と同じにする(違うと止まる) |
| `clip_voice.py` | 声を作る(設定の `narration` / `voice` / `voice_style`。原文が変わった clip だけ)→ `work/voiceover/voice/<章>-<話題>-<clip>.wav`。収まるかを表示 |
| `overlay.py` | `work/digest.mp4` に声を重ね、BGM を混ぜ直し、音量を `--lufs` に合わせる。検査に通れば `work/digest.mp4` と `output/` の本編(`…_本編.mp4`)に上書き。控えは `work/voiceover/digest_base.mp4` |

## clip_voice.yaml
```yaml
yomi: {Backlog: バックログ, 「: '', 」: ''}   # 声だけの読み替え(narration.md の「## 読み」と用語集も効く)
chapters:
  - chapter: 1
    topics:
      - title: 許可リストを確認
        clips:
          - {start: 23.0, end: 31.0, crop: '1280:718:0:0', at: 0.35,
             voice: '許可リストも、画面でチェック。backlog で検索すると…0件!'}
```
- `voice` を空にした clip は声なし。`at` は clip の頭から声を始める秒(既定 0.35。全体の既定は `lead:`、終わりの余白は `tail:`)
- 任意(書いたときだけ効く): `marks`(見どころ枠の赤い点滅)・`notes`(用語メモ)・`masks`(ぼかし)。キーは `章-話題-clip`、座標は録画の座標(crop に合わせて変換する)。`marks: {1-2-1: [[秒, x, y, 幅, 高さ]]}` / `notes: {1-2-1: [[開始秒, 終了秒, 語, 説明]]}` / `masks: {1-2-1: [[x, y, 幅, 高さ]]}`(clip の間ずっと)
- `clip_voice.py --write-cuts` は、`cuts.yaml` を区間と「声と同じ文の字幕」で書き直す。字幕を別の文で持っているときは使わない

## 実行順
```bash
uv run "$SK/scripts/voiceover/clip_voice.py" "$M"          # 1. 声を作る。「★収まらない」なら原稿を短くする(作り直しで ±0.5 秒揺れる)
uv run "$SK/scripts/digest.py" video "$M"                  # 2. 通常のビルド(clip は無音 + 字幕)
uv run "$SK/scripts/voiceover/overlay.py" "$M" --lufs -20  # 3. 声を重ねて output/ に上書き
uv run "$SK/scripts/asr.py" check-video "$M"               # 4. 聞き取り。字幕と声が別の文なら「欠けの疑い」は全部出るので、全文(work/digest_asr.txt)を原稿と突き合わせる
```
- `digest.py video` を実行し直したら 3 からやり直す(video は声なしで output を上書きする)。`at` だけ変えたときは合成し直さない
- output の動画をプレーヤーで開いたままだとコピーに失敗する。閉じてからやり直す

## 原稿の書き方
- 字幕の読み上げではなく、言い換えて盛り上げる(YouTube の解説動画のテンポ。「出ました!」「手際がいい!」)。事実は brief と画面にあることだけ
- 1 秒に約 5.5〜6 字(読み替え後の音で数える)。clip の頭 0.35 秒後〜終わりの 0.35 秒前に収める(clip の白フェードと重ねない)。短い clip は短い一言でよい
- 間は場面(clip)の切り替わりで 1.5〜2.5 秒。clip の後半が 3 秒以上空くなら `at` を遅らせて、画面の出来事(「0件」「送信ボタン」)と声を合わせる
- 英字のファイル名・製品名は `yomi` でカタカナにする(`SKILL.md: スキル エムディー`)。かぎ括弧の前に「うっ」という音が入ることがあるので、かぎ括弧は `yomi` で消す
- 聞き違いやすい語(同音異義・短い語の連続)は言い換えて避ける。直したら check-video で確かめる

## 音の作り方(overlay.py)
1. clip の声は 1 本ずつ `loudnorm=I=-17:TP=-1.5`(カードと同じ)→ `asettb=1/48000,asetpts=N` → `adelay` で、`work/voice.wav`(カードの声。clip の間は無音)に `amix normalize=0` で重ねる。clip の開始秒は `work/seg/list.txt` の順に区切りのフレーム数から数える(digest.py の結合と同じ)
2. BGM は digest.py と同じ曲・同じ設定(`bgm_gain`、頭 1 秒・末尾 3 秒のフェード、声の全体をキーにしたサイドチェーン)→ `alimiter=0.84`
3. 全体を ebur128 で測って `--lufs` に合わせ → `alimiter=0.85`。どの段も最後に時刻を付け直す(`aresample=async` は使わない)
4. 映像は、marks・notes・masks が無ければコピー(再エンコードしない)。書き出し後に digest.py と同じ 3 つの検査(パケット時刻の連続・音と映像の長さ・時刻どおりの再生での欠け)を行い、通らなければ出力しない
