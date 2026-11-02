# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6", "pillow>=10"]
# ///
"""digest.py video で作った動画に、本編 clip の実況の声を重ね、BGM を混ぜ直す(後処理。使い方は README.md)。

usage: uv run overlay.py <会議> [--lufs -20]
  入力: work/digest.mp4(digest.py の出力。初回に work/voiceover/digest_base.mp4 へ控える)、work/voice.wav(カードの声を並べた音)、
        BGM(digest.py と同じもの)、work/seg/list.txt(区切りの順)、work/clip_voice.yaml、work/voiceover/voice/*.wav
  出力: work/voiceover/digest_vo.mp4 → 検査に通れば work/digest.mp4 と output/<名前>_digest.mp4 に上書きコピー
  音: 声(カード + clip)を 1 本にし、digest.py と同じ設定で BGM をサイドチェーンで下げて混ぜ、全体を --lufs に合わせる
  映像(clip_voice.yaml に書いたときだけ): 用語メモ notes・ぼかし masks・見どころ枠 marks
skill の digest.py は変更しない。
"""
import argparse, array, importlib.util, re, shutil, subprocess, sys
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("digest", HERE.parent / "digest.py")
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
spec2 = importlib.util.spec_from_file_location("clip_voice", HERE / "clip_voice.py")
CV = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(CV)

FONTS = Path.home() / ".cache/digesta/fonts"
NOTE_POS, NOTE_W = (1420, 500), 456   # 用語メモの位置(右パネルの話題一覧の下)。clip_voice.yaml の note_pos で変えられる
PANEL = (44, 104, 1344, 756)            # 本編の録画の枠(digest.py の build_topic: 1344x756 を (44,104) に置く)
TAG = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]


def run(cmd, cwd=None):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit("失敗: " + " ".join(map(str, cmd))[:400] + "\n" + r.stderr[-2000:])
    return r


def frames(p):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(p)])
    return int(out.split()[0].strip(b","))


def loud(p):
    err = run(["ffmpeg", "-hide_banner", "-i", p, "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"]).stderr
    s = err[err.rfind("Summary"):]
    return float(re.search(r"I:\s+(-?[\d.]+) LUFS", s).group(1)), float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", s).group(1))


def rec_size(p):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(p)], text=True)
    w, h = out.strip().split(",")[:2]
    return int(w), int(h)


def geom(crop, W, H):
    """録画の座標 → 動画の座標の変換 (cx, cy, 倍率, 枠の左上 x, y, 枠の幅, 高さ)。digest.py の crop_filter と同じ置き方"""
    px, py, pw, ph = PANEL
    if not crop or crop == "full":
        sc = min(pw / W, ph / H)
        w, h = round(W * sc), round(H * sc)
        return 0, 0, sc, px + (pw - w) // 2, py + (ph - h) // 2, w, h
    w0, h0, cx, cy = (int(x) for x in str(crop).split(":"))
    if abs(w0 / h0 - 16 / 9) < 0.02:
        return cx, cy, pw / w0, px, py, pw, ph
    if w0 / h0 < 16 / 9:
        sc = ph / h0; w = round(w0 * sc) // 2 * 2
        return cx, cy, sc, px + (pw - w) // 2, py, w, ph
    sc = pw / w0; h = round(h0 * sc) // 2 * 2
    return cx, cy, sc, px, py + (ph - h) // 2, pw, h


def note_png(dst, term, text):
    bold = ImageFont.truetype(str(FONTS / "BIZUDPGothic-Bold.ttf"), 38)
    reg = ImageFont.truetype(str(FONTS / "BIZUDPGothic-Regular.ttf"), 28)
    small = ImageFont.truetype(str(FONTS / "BIZUDPGothic-Bold.ttf"), 22)
    lines = text.split("\n")
    h = 112 + len(lines) * 40 + 18
    im = Image.new("RGBA", (NOTE_W, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, NOTE_W - 1, h - 1], fill=(243, 246, 250, 255), outline=(201, 211, 224, 255), width=2)
    d.rectangle([0, 0, 8, h - 1], fill=(47, 95, 158, 255))
    d.text((30, 16), "用語メモ", font=small, fill=(47, 95, 158, 255))
    d.text((30, 50), term, font=bold, fill=(31, 58, 95, 255))
    for i, x in enumerate(lines):
        d.text((30, 110 + i * 40), x, font=reg, fill=(51, 51, 51, 255))
    im.save(dst)


def main():
    if len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    target = float(sys.argv[sys.argv.index("--lufs") + 1]) if "--lufs" in sys.argv else -20.0
    ep, cv, _ = CV.load(sys.argv[1])
    root, work = ep.root, ep.work
    vo = work / "voiceover"; vo.mkdir(parents=True, exist_ok=True)
    fps = float(ep.fps)
    diff = CV.check_same_cuts(ep, cv)
    if diff:
        sys.exit("clip_voice.yaml と cuts.yaml で clip の区間が違う: " + ", ".join(diff) + "(clip_voice.py を先に通す)")

    # 控え: digest.py の出力(声を重ねる前)。work/digest.mp4 が前回この後処理で書いたものなら控えを使い回す
    src, base, stamp = work / "digest.mp4", vo / "digest_base.mp4", vo / "overlaid.stamp"
    sig = f"{src.stat().st_size}:{src.stat().st_mtime_ns}"
    if not (base.exists() and stamp.exists() and stamp.read_text() == sig):
        shutil.copy2(src, base)
        print(f"控え: {base}")

    # 区切りの開始秒(フレーム数から。digest.py の結合と同じ数え方)
    order = re.findall(r"file '(.+?)\.mkv'", (work / "seg" / "list.txt").read_text(encoding="utf-8"))
    starts, durs, t = {}, {}, 0.0
    for n in order:
        starts[n] = t
        durs[n] = frames(work / "seg" / f"{n}.mkv") / fps
        t += durs[n]
    total = t

    W, H = rec_size(ep.video)
    notes, masks, marks = cv.get("notes") or {}, cv.get("masks") or {}, cv.get("marks") or {}
    nx, ny = cv.get("note_pos") or NOTE_POS
    voices, notes_abs, masks_abs, marks_abs = [], [], [], []
    lead = float(cv.get("lead", CV.LEAD))
    for c in cv["chapters"]:
        ch = int(c["chapter"])
        for ti, tp in enumerate(c["topics"]):
            seg = f"t{ch}{ti}"
            if seg not in starts:
                sys.exit(f"区切り {seg} が work/seg/list.txt にない(digest.py video をやり直す)")
            off = starts[seg]
            span = sum(float(k["end"]) - float(k["start"]) for k in tp["clips"])
            if abs(span - durs[seg]) > 0.1:
                sys.exit(f"区切り {seg} の長さ {durs[seg]:.2f}s が clip の合計 {span:.2f}s と合わない(digest.py video をやり直す)")
            for ci, k in enumerate(tp["clips"]):
                a, b = float(k["start"]), float(k["end"])
                name = CV.name_of(ch, ti, ci)
                cx, cy, sc, X0, Y0, FW, FH = geom(k.get("crop") or (c.get("crop")), W, H)
                if str(k.get("voice") or "").strip():
                    p = CV.voice_dir(ep) / f"{name}.wav"
                    if not p.exists():
                        sys.exit(f"声がない: {p}(clip_voice.py を先に通す)")
                    voices.append((name, off + float(k.get("at", lead)), p))
                for s, e, term, text in notes.get(name, []):
                    notes_abs.append((off + float(s) - a, off + float(e) - a, term, str(text).replace("\\n", "\n")))
                ev = lambda v: int(v) // 2 * 2
                for x, y, w, h in masks.get(name, []):
                    X, Y = X0 + (x - cx) * sc, Y0 + (y - cy) * sc
                    masks_abs.append((off, off + b - a, ev(X), ev(Y), ev(w * sc + 2), ev(h * sc + 2), name))
                for r in marks.get(name, []):
                    t0, x, y, w, h = map(float, r)
                    if not a <= t0 <= b - 0.65:
                        sys.exit(f"見どころ枠の秒 {t0} が clip {name}({a}〜{b})の外")
                    X, Y = max(X0, round(X0 + (x - cx) * sc)), max(Y0, round(Y0 + (y - cy) * sc))
                    Wb, Hb = min(round(w * sc), X0 + FW - X), min(round(h * sc), Y0 + FH - Y)
                    marks_abs.append((off + t0 - a, X, Y, Wb, Hb, name))
                off += b - a
    print("clip の声:", ", ".join(f"{n}@{s:.2f}" for n, s, _ in voices))

    # 1) 声: カードの声(voice.wav)+ clip の声。clip の声はカードと同じ loudnorm → 時刻を付け直す → 開始秒まで遅らせる
    ins = ["-i", work / "voice.wav"]
    fc = ["[0:a]aresample=48000,aformat=channel_layouts=stereo,asettb=1/48000,asetpts=N[v0]"]
    for i, (n, s, p) in enumerate(voices, 1):
        ins += ["-i", p]
        fc.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-17:TP=-1.5:LRA=11,aresample=48000,asettb=1/48000,asetpts=N,"
                  f"adelay={int(round(s * 1000))}:all=1[v{i}]")
    nv = len(voices) + 1
    fc.append("".join(f"[v{i}]" for i in range(nv)) + f"amix=inputs={nv}:normalize=0:duration=first,asettb=1/48000,asetpts=N[vo]")
    vall = vo / "voice_all.wav"
    run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(fc), "-map", "[vo]", "-c:a", "pcm_s16le", "-t", f"{total:.3f}", vall])

    # 2) BGM を混ぜる(digest.py と同じ設定・同じ曲)
    bgm = D.cmd_bgm(ep, argparse.Namespace(force=False, cmd="video"), need=total)
    mix = vo / "mix.wav"
    if bgm:
        gain = float(ep.cfg["bgm_gain"])
        run(["ffmpeg", "-v", "error", "-y", "-i", vall, "-i", bgm, "-filter_complex",
             f"[1:a]aresample=48000,volume={gain},afade=t=in:st=0:d=1.0,afade=t=out:st={total - 3.0:.2f}:d=3.0[b];[0:a]asplit[m][k];"
             f"[b][k]sidechaincompress=threshold=0.05:ratio=4:attack=15:release=500[bd];[m][bd]amix=inputs=2:normalize=0:duration=first,"
             f"alimiter=limit=0.84:level=false,asettb=1/48000,asetpts=N[a]", "-map", "[a]", "-c:a", "pcm_s16le", "-t", f"{total:.3f}", mix])
    else:
        shutil.copy2(vall, mix)
    i0, p0 = loud(mix)
    g = target - i0
    final = vo / "mix_final.wav"
    run(["ffmpeg", "-v", "error", "-y", "-i", mix, "-af", f"volume={g:.2f}dB,alimiter=limit=0.85:level=false,asettb=1/48000,asetpts=N",
         "-c:a", "pcm_s16le", final])
    print(f"音量: 混ぜた直後 {i0} LUFS / ピーク {p0} dBFS → {g:+.2f} dB(BGM {'あり' if bgm else 'なし'})")

    # 3) 映像: ぼかし・見どころ枠・用語メモ(書いたときだけ)
    vins, vfc, prev = [], [], "[0:v]"
    for j, (s, e, X, Y, Wm, Hm, name) in enumerate(masks_abs, 1):
        vfc.append(f"{prev}split[ma{j}][mb{j}];[mb{j}]crop={Wm}:{Hm}:{X}:{Y},boxblur=luma_radius=6:luma_power=4:chroma_radius=3:chroma_power=4[mc{j}];"
                   f"[ma{j}][mc{j}]overlay={X}:{Y}:enable='between(t,{s:.3f},{e:.3f})'[mo{j}]")
        prev = f"[mo{j}]"
        print(f"ぼかし {name}: {s:.2f}〜{e:.2f}s ({X},{Y}) {Wm}x{Hm}")
    for j, (s, X, Y, Wb, Hb, name) in enumerate(marks_abs, 1):  # 赤 50%・太さ 7px、0.25 秒表示 → 0.15 秒消 → 0.25 秒表示
        vfc.append(f"{prev}drawbox=x={X}:y={Y}:w={Wb}:h={Hb}:color=red@0.5:t=7:"
                   f"enable='between(t,{s:.3f},{s + 0.25:.3f})+between(t,{s + 0.40:.3f},{s + 0.65:.3f})'[mk{j}]")
        prev = f"[mk{j}]"
        print(f"見どころ枠 {name}: {s:.2f}s ({X},{Y}) {Wb}x{Hb}")
    if notes_abs:
        nd = vo / "notes"; nd.mkdir(exist_ok=True)
    for j, (s, e, term, text) in enumerate(notes_abs, 1):
        png = nd / f"note_{j:02d}.png"
        note_png(png, term, text)
        vins += ["-loop", "1", "-framerate", ep.fps, "-t", f"{total:.3f}", "-i", png]
        vfc.append(f"[{j}:v]format=rgba,fade=t=in:st={s:.3f}:d=0.25:alpha=1,fade=t=out:st={e - 0.25:.3f}:d=0.25:alpha=1[n{j}]")
        vfc.append(f"{prev}[n{j}]overlay={nx}:{ny}:enable='between(t,{s:.3f},{e:.3f})'[o{j}]")
        prev = f"[o{j}]"
        print(f"用語メモ {term}: {s:.2f}〜{e:.2f}s")
    na = len(notes_abs) + 1
    out = vo / "digest_vo.mp4"
    if vfc:  # 映像に手を入れるときだけ再エンコード
        vfc.append(f"{prev}format=yuv420p[v]")
        vmap = ["-filter_complex", ";".join(vfc), "-map", "[v]", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", *TAG, "-r", ep.fps]
    else:
        vmap = ["-map", "0:v", "-c:v", "copy"]
    run(["ffmpeg", "-v", "error", "-y", "-i", base, *vins, "-i", final, *vmap, "-map", f"{na}:a",
         "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-t", f"{total:.3f}", "-movflags", "+faststart", out])

    # 検査(digest.py の video と同じもの): パケット時刻の連続・音と映像の長さ・時刻どおりに再生したときの欠け
    pk = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "packet=pts", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.split()
    pts = [int(x.strip(",")) for x in pk if x.strip(",").lstrip("-").isdigit()]
    bad = sum(1 for x, y in zip(pts, pts[1:]) if y - x != 1024)

    def pcm(extra):
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-vn", *extra, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True).stdout
        return array.array("h", r[: len(r) // 2 * 2])
    x0, x1 = pcm([]), pcm(["-af", "aresample=async=1:first_pts=0"])
    h = 2000
    prof = lambda x: [sum(abs(v) for v in x[k:k + h]) / h for k in range(0, len(x) - h + 1, h)]
    q0, q1 = prof(x0), prof(x1)
    lost = sum(1 for u, v in zip(q0, q1) if u > 300 and v < u * 0.3)
    got = len(x0) / 8000
    print(f"検査: パケット時刻の不連続 {bad} か所 / 音の長さ {got:.2f}s(映像 {total:.2f}s)/ 時刻どおりの再生で欠ける区間 {lost}")
    if bad or abs(total - got) > 0.1 or lost or abs(len(q0) - len(q1)) > 4:
        sys.exit("検査に通らない。出力をコピーしない: " + str(out))
    shutil.copy2(out, src)
    stamp.write_text(f"{src.stat().st_size}:{src.stat().st_mtime_ns}")
    movie = ep.movie
    try:
        shutil.copy2(out, movie)
    except OSError as ex:  # 再生中のプレーヤーが掴んでいると書けない
        sys.exit(f"output に書けない({ex})。プレーヤーを閉じて {out} を {movie} へコピーする")
    i1, p1 = loud(movie)
    m, s = divmod(total, 60)
    print(f"出力: {movie}({int(m)}:{s:05.2f}、{i1} LUFS、ピーク {p1} dBFS)")


if __name__ == "__main__":
    main()
