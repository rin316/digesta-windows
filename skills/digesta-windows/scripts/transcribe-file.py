"""音声・動画ファイルを API で文字起こしし、タイムスタンプ付きで保存する（アプリを起動しない CLI）。

会議録画の区間を起こし直すとき、ローカルの Whisper（CPU）だと PC が重くなるため、API に任せる用。
出力の json は digesta の `asr.py windows` と同じ形（[{start, end, text, words: [[開始, 終了, 語], ...]}]）。
Soniox では各文に speaker（話者番号の文字列）も付く。

使い方:
    python transcribe-file.py <音声/動画> [--range 開始秒-終了秒] [--provider soniox|groq]
                              [--format json|srt|vtt|txt] [--out 出力先] [--terms 語,語,...]

    # 録画の 1306〜1419 秒だけを起こし、asr.py windows と同じ場所・形式で保存する
    python transcribe-file.py audio16k.wav --range 1306-1419 --out digest/work/win/1306.json

    # 録画全体を字幕にする（60分で Soniox 約15円・Groq 約6円）
    python transcribe-file.py recording.mp4 --format srt --out recording.srt

provider:
    soniox（既定）  stt-async-v5。日本語の精度が高く、話者分離あり。$0.10/時間
    groq            whisper-large-v3-turbo。digesta のローカル Whisper と同じモデルで、時刻の付き方も同じ。$0.04/時間
                    1ファイル 25MB まで（32kbps に圧縮して送るので約100分まで）

時刻は元ファイルの先頭からの秒。--range を付けても元ファイル上の秒で出す（asr.py windows と同じ）。
音声は ffmpeg で 16kHz モノラルの Opus 32kbps に変換してから送る（動画をそのまま送らないため）。

APIキーは環境変数 SONIOX_API_KEY / GROQ_API_KEY。無ければ製品版 Whispering の設定（WebView2 の localStorage）から読む。
"""

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid

SONIOX_BASE = "https://api.soniox.com/v1"
GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = "whisper-large-v3-turbo"

# 文を区切る無音の長さ。asr.py が faster-whisper に渡している min_silence_duration_ms=300 より長めにしてあるのは、
# Soniox は句点を打つので、無音での区切りは句点の無い長い発話を割るためだけに使えばよいから
SENTENCE_GAP_MS = 600

# 文字として数える範囲（英数字・かな・漢字）。句読点だけの文を見分けるのに使う
WORD_CHAR = re.compile(r"[0-9A-Za-z\u3040-\u30ff\u4e00-\u9fff]")

LOCAL_STORAGE_GLOB = os.path.join(
    os.environ.get("LOCALAPPDATA", ""),
    "com.bradenwong.whispering",
    "EBWebView",
    "Default",
    "Local Storage",
    "leveldb",
    "*",
)


# ── APIキー ──────────────────────────────────────────────────────────────


def read_app_api_key(provider: str) -> str:
    """製品版 Whispering が localStorage に保存したキーを読む。

    leveldb にはキー名の直後に「varint長 + 0x01 + UTF-8のJSON値」で並ぶ。
    同じキーが何度も書かれるので、ファイル名順（古い順）に読んで最後の値を使う。
    """
    name = f"whispering.device.apiKeys.{provider}".encode()
    found = ""
    for path in sorted(glob.glob(LOCAL_STORAGE_GLOB)):
        if not path.endswith((".log", ".ldb")):
            continue
        data = open(path, "rb").read()
        for m in re.finditer(re.escape(name), data):
            i, length, shift = m.end(), 0, 0
            while i < len(data):
                b = data[i]
                i += 1
                length |= (b & 0x7F) << shift
                shift += 7
                if b < 0x80:
                    break
            if i >= len(data) or data[i] != 1:
                continue
            try:
                value = json.loads(data[i + 1 : i + length].decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if isinstance(value, str) and value:
                found = value
    return found


def api_key(provider: str) -> str:
    key = os.environ.get(f"{provider.upper()}_API_KEY") or read_app_api_key(provider)
    if not key:
        sys.exit(f"{provider.upper()}_API_KEY が無く、Whispering の設定にもキーが無い")
    return key


# ── HTTP（標準ライブラリだけで済ませる） ─────────────────────────────────────


def http_json(url: str, key: str, *, method="GET", body: bytes | None = None, content_type: str | None = None):
    # Groq の手前の Cloudflare は urllib 既定の User-Agent を 403（error code 1010）で弾くので名乗る
    headers = {"Authorization": f"Bearer {key}", "User-Agent": "whispering-transcribe-file"}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=600) as res:
            text = res.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {url} が {e.code} で失敗: {e.read().decode('utf-8', 'replace')[:500]}")
    return json.loads(text) if text else None


def multipart(fields: list[tuple[str, str]], file_field: str, file_path: str) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in fields:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{os.path.basename(file_path)}"\r\n'
        "Content-Type: audio/ogg\r\n\r\n".encode()
    )
    parts.append(open(file_path, "rb").read())
    parts.append(f"\r\n--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


# ── 文字起こし ────────────────────────────────────────────────────────────


def soniox_tokens_to_segments(tokens: list[dict], offset: float) -> list[dict]:
    """Soniox のトークン（語より細かい単位）を文にまとめる。

    句点・疑問符、一定以上の無音、話者の交代で区切る。
    """
    segments, current = [], []

    def flush():
        if not current:
            return
        text = "".join(t["text"] for t in current).strip().lstrip("、，, ")
        if text and not WORD_CHAR.search(text):
            # 話者の交代の直後に句点だけが残ることがある。1文として出すと show / find のノイズになるので前の文へ付ける
            if segments:
                segments[-1]["text"] += text
        elif text:
            segment = {
                "start": round(offset + current[0]["start_ms"] / 1000, 2),
                "end": round(offset + current[-1]["end_ms"] / 1000, 2),
                "text": text,
                "words": [
                    [round(offset + t["start_ms"] / 1000, 2), round(offset + t["end_ms"] / 1000, 2), t["text"]]
                    for t in current
                ],
            }
            if current[0].get("speaker"):
                segment["speaker"] = current[0]["speaker"]
            segments.append(segment)
        current.clear()

    for token in tokens:
        # 英単語は「JavaScri」「pt」のように割れたトークンの間に無音が入ることがあるので、語の途中では無音で区切らない
        mid_word = bool(current) and bool(re.search(r"[A-Za-z0-9]$", current[-1]["text"]) and re.match(r"[A-Za-z0-9]", token["text"]))
        if current and (
            (token["start_ms"] - current[-1]["end_ms"] >= SENTENCE_GAP_MS and not mid_word)
            or token.get("speaker") != current[-1].get("speaker")
        ):
            flush()
        current.append(token)
        if re.search(r"[。？！?!]$", token["text"]):
            flush()
    flush()
    return segments


def transcribe_soniox(audio: str, offset: float, language: str, terms: list[str], diarize: bool) -> list[dict]:
    key = api_key("soniox")
    body, ctype = multipart([], "file", audio)
    file_id = http_json(f"{SONIOX_BASE}/files", key, method="POST", body=body, content_type=ctype)["id"]
    request = {"model": "stt-async-v5", "file_id": file_id, "language_hints": [language], "enable_speaker_diarization": diarize}
    if terms:
        # 空の context を送ると 400 になるので、語があるときだけ付ける
        request["context"] = {"terms": terms}
    job = http_json(
        f"{SONIOX_BASE}/transcriptions", key, method="POST", body=json.dumps(request).encode(), content_type="application/json"
    )
    try:
        while True:
            status = http_json(f"{SONIOX_BASE}/transcriptions/{job['id']}", key)
            if status["status"] == "completed":
                break
            if status["status"] == "error":
                sys.exit(f"Soniox の文字起こしが失敗: {status.get('error_message')}")
            time.sleep(1)
        tokens = http_json(f"{SONIOX_BASE}/transcriptions/{job['id']}/transcript", key)["tokens"]
    finally:
        # Soniox は消すまでファイルと結果を保持し、保存容量の上限に数えるので必ず消す
        http_json(f"{SONIOX_BASE}/transcriptions/{job['id']}", key, method="DELETE")
        http_json(f"{SONIOX_BASE}/files/{file_id}", key, method="DELETE")
    return soniox_tokens_to_segments(tokens, offset)


def whisper_json_to_segments(result: dict, offset: float) -> list[dict]:
    """OpenAI 互換の verbose_json を asr.py の形にする。words は文の外に並んで返るので、開始時刻で文へ振り分ける"""
    words = result.get("words") or []
    segments = []
    for s in result.get("segments") or []:
        segments.append(
            {
                "start": round(offset + s["start"], 2),
                "end": round(offset + s["end"], 2),
                "text": s["text"].strip(),
                "words": [
                    [round(offset + w["start"], 2), round(offset + w["end"], 2), w["word"]]
                    for w in words
                    if s["start"] - 0.01 <= w["start"] < s["end"]
                ],
            }
        )
    return segments


def transcribe_groq(audio: str, offset: float, language: str, terms: list[str], diarize: bool) -> list[dict]:
    fields = [
        ("model", GROQ_MODEL),
        ("language", language),
        ("response_format", "verbose_json"),
        ("timestamp_granularities[]", "word"),
        ("timestamp_granularities[]", "segment"),
    ]
    if terms:
        fields.append(("prompt", "、".join(terms)))
    body, ctype = multipart(fields, "file", audio)
    return whisper_json_to_segments(http_json(GROQ_URL, api_key("groq"), method="POST", body=body, content_type=ctype), offset)


PROVIDERS = {"soniox": transcribe_soniox, "groq": transcribe_groq}


# ── 出力 ────────────────────────────────────────────────────────────────


def clock(seconds: float, sep: str) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3_600_000:02d}:{ms // 60_000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}"


def render(segments: list[dict], fmt: str) -> str:
    if fmt == "json":
        return json.dumps(segments, ensure_ascii=False)
    if fmt == "txt":
        # asr.py windows が保存する .txt と同じ形
        return "".join(f"{s['start']:8.2f}-{s['end']:8.2f} {s['text']}\n" for s in segments)
    sep = "," if fmt == "srt" else "."
    cues = [f"{clock(s['start'], sep)} --> {clock(s['end'], sep)}\n{s['text']}\n" for s in segments]
    if fmt == "srt":
        return "\n".join(f"{i}\n{cue}" for i, cue in enumerate(cues, 1))
    return "WEBVTT\n\n" + "\n".join(cues)


# ── 入口 ────────────────────────────────────────────────────────────────


def to_opus(src: str, dst: str, start: float, end: float | None) -> None:
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", str(start)]
    if end is not None:
        cmd += ["-t", str(end - start)]
    cmd += ["-i", src, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "libopus", "-b:a", "32k", dst]
    subprocess.run(cmd, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", help="音声または動画のファイル")
    parser.add_argument("--range", help="起こす区間（秒）。例: 1306-1419")
    parser.add_argument("--provider", choices=PROVIDERS, default="soniox")
    parser.add_argument("--format", choices=["json", "srt", "vtt", "txt"], help="省略時は --out の拡張子、それも無ければ json")
    parser.add_argument("--out", help="出力先。省略時は標準出力")
    parser.add_argument("--terms", default="", help="固有名詞のヒント。カンマ区切り")
    parser.add_argument("--language", default="ja")
    parser.add_argument("--no-diarize", action="store_true", help="話者分離をしない（Soniox のみ有効）")
    args = parser.parse_args()

    start, end = 0.0, None
    if args.range:
        a, b = args.range.split("-")
        start, end = float(a), float(b)
    fmt = args.format or (os.path.splitext(args.out)[1].lstrip(".") if args.out else "") or "json"
    if fmt not in ("json", "srt", "vtt", "txt"):
        sys.exit(f"出力形式 {fmt} には対応していない（json / srt / vtt / txt）")
    terms = [t.strip() for t in args.terms.split(",") if t.strip()]

    with tempfile.TemporaryDirectory() as tmp:
        audio = os.path.join(tmp, "audio.ogg")
        to_opus(args.input, audio, start, end)
        began = time.time()
        segments = PROVIDERS[args.provider](audio, start, args.language, terms, not args.no_diarize)
        took = time.time() - began

    text = render(segments, fmt)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"{len(segments)} 文 / {took:.1f}秒 ({args.provider}) → {args.out}", file=sys.stderr)
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
