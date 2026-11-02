# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6"]
# ///
"""本編 clip の実況の声を作る(digest.py は clip に声を重ねられないため、後処理で重ねる。使い方は README.md)。

usage: uv run clip_voice.py <会議> [--force] [--only 1-2-1,2-1-1] [--write-cuts]
  - <会議>/digest/work/clip_voice.yaml の各 clip の voice を、digest.py の tts(設定の narration / voice / voice_style)で合成する
    → digest/work/voiceover/voice/<章>-<話題>-<clip>.wav(原文が変わったものだけ作り直す。--force は全部、--only は指定の clip だけ作り直す)
  - 声の長さが clip に収まるかを表示する。収まらない clip があれば終了コード 1
  - clip の区間が cuts.yaml と違えば止まる(声の位置がずれるため)。--write-cuts のときだけ、cuts.yaml を
    clip_voice.yaml の区間と「声と同じ文の字幕」(声の長さで按分)で書き直す(字幕を声と同じ文にしたいときだけ使う)
skill の digest.py は変更しない(import して関数を呼ぶだけ)。
"""
import importlib.util, re, subprocess, sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("digest", HERE.parent / "digest.py")
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)

LEAD = 0.35   # clip の頭から声を始めるまで(既定。clip ごとに at、全体は clip_voice.yaml の lead で変えられる)
TAIL = 0.35   # clip の終わりの前に空ける秒(clip の白フェード 0.25 秒と重ねない。全体は tail で変えられる)


def load(meet):
    ep = D.Ep(meet)
    D.ENV_DIRS[:] = [ep.root, ep.root.parent, Path.cwd()]
    f = ep.work / "clip_voice.yaml"
    if not f.exists():
        D.die(f"{f} がない(書き方は {HERE / 'README.md'})")
    cv = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    _, yomi = ep.narration()
    yomi.update({str(k): str(v) for k, v in (cv.get("yomi") or {}).items()})
    return ep, cv, yomi


def clips(cv):
    """(章, 話題の番号 0〜, clip の番号 0〜, 話題, clip)。名前は f'{章}-{話題+1}-{clip+1}'"""
    for c in cv["chapters"]:
        for ti, t in enumerate(c["topics"]):
            for ci, k in enumerate(t["clips"]):
                yield int(c["chapter"]), ti, ci, t, k


def name_of(ch, ti, ci):
    return f"{ch}-{ti + 1}-{ci + 1}"


def voice_dir(ep):
    return ep.work / "voiceover" / "voice"


def check_same_cuts(ep, cv):
    """clip_voice.yaml と cuts.yaml の clip の区間が同じか。違う clip の名前のリストを返す"""
    cuts = ep.cuts()
    a = {name_of(ch, ti, ci): (float(k["start"]), float(k["end"])) for ch, ti, ci, _, k in clips(cv)}
    b = {name_of(ch, ti, ci): (float(k["start"]), float(k["end"]))
         for ch, ts in cuts.items() for ti, t in enumerate(ts) for ci, k in enumerate(t.get("clips") or [])}
    return sorted(set(a) ^ set(b)) + sorted(n for n in set(a) & set(b) if abs(a[n][0] - b[n][0]) > 1e-6 or abs(a[n][1] - b[n][1]) > 1e-6)


def speech_dur(p):
    """wav の (頭の無音, 声の終わり, 全長)。末尾の無音は除く"""
    out = subprocess.run(["ffmpeg", "-v", "info", "-i", str(p), "-af", "silencedetect=n=-45dB:d=0.25", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    d = D.dur_of(p)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
    head = ends[0] if starts and starts[0] < 0.05 and ends else 0.0
    tail = starts[-1] if starts and (len(ends) < len(starts)) else d
    return head, tail, d


def sub_lines(text):
    """声の原稿を字幕に分ける(--write-cuts 用)。文で区切り、28 字以内に収まる隣の文はまとめ、長いものは 2 行に折る"""
    sents = [x.strip() for x in re.split(r"(?<=[。！？!?])", text) if x.strip()]
    out = []
    for x in sents:
        short = out and (len(out[-1]) < 8 or len(x) < 7)   # 一瞬で消える短い字幕を作らない
        if out and (len(out[-1]) + len(x) + 1 <= 28 or short and len(out[-1]) + len(x) + 1 <= 54):
            out[-1] = out[-1] + " " + x if out[-1][-1] in "!?" else out[-1] + x
        else:
            out.append(x)

    def wrap(x):
        if len(x) <= 28:
            return x
        cands = [m.end() for m in re.finditer(r"[、。!?」]", x[:-1])] + [m.start() for m in re.finditer(r" ", x)]
        cands = [c for c in cands if 6 <= c <= len(x) - 6 and c <= 28 and len(x) - c <= 28] or [len(x) // 2]
        c = min(cands, key=lambda i: abs(i - len(x) / 2))
        return x[:c].rstrip() + "\\N" + x[c:].lstrip()
    return [wrap(x) for x in out]


def q(s):
    return "'" + str(s).replace("'", "''") + "'"


def write_cuts(ep, cv, info, lead):
    out = ["# カット表と字幕。時刻は録画の秒。",
           "# このファイルは scripts/voiceover/clip_voice.py --write-cuts が digest/work/clip_voice.yaml から書き出したもの。",
           "# 字幕は、後処理で重ねる実況の声(clip_voice.yaml の voice)と同じ文。直すときは clip_voice.yaml を直して書き出し直す。"]
    for c in cv["chapters"]:
        out += [f"- chapter: {c['chapter']}", "  topics:"]
        for ti, t in enumerate(c["topics"]):
            out += [f"    - title: {q(t['title'])}", f"      icons: [{', '.join(t.get('icons') or ['doc'])}]", "      clips:"]
            for ci, k in enumerate(t["clips"]):
                a, b = float(k["start"]), float(k["end"])
                out += [f"        - start: {a}" + (f"  # 必須: {k['must']}" if k.get("must") else ""), f"          end: {b}"]
                if k.get("crop"):
                    out.append(f"          crop: {q(k['crop']) if k['crop'] != 'full' else 'full'}")
                out.append("          subs:")
                r = info.get(name_of(int(c["chapter"]), ti, ci))
                if not r:
                    continue
                head, tail, at = r
                lines = sub_lines(str(k["voice"]))
                total = sum(len(x.replace("\\N", "")) for x in lines) or 1
                s0, span = a + at + head, max(tail - head, 0.5)
                cur = s0
                for i, x in enumerate(lines):
                    L = span * len(x.replace("\\N", "")) / total
                    s, e = cur, min(cur + L, b - 0.05)
                    if i == len(lines) - 1:
                        e = min(max(e, s0 + span + 0.4), b - 0.05)  # 最後の字幕は声の後も少し残す
                    out.append(f"            - [{s:.2f}, {e:.2f}, {q(x)}]")
                    cur += L
    (ep.digest / "cuts.yaml").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(f"書き出し: {ep.digest / 'cuts.yaml'}")


def main():
    if len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    meet = sys.argv[1]
    force, write = "--force" in sys.argv, "--write-cuts" in sys.argv
    only = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else set()
    ep, cv, yomi = load(meet)
    lead, tail_pad = float(cv.get("lead", LEAD)), float(cv.get("tail", TAIL))
    if not write:
        diff = check_same_cuts(ep, cv)
        if diff:
            D.die("clip_voice.yaml と cuts.yaml で clip の区間が違う: " + ", ".join(diff) + "(区間を cuts.yaml に合わせる。字幕ごと書き直すなら --write-cuts)")
    vd = voice_dir(ep); vd.mkdir(parents=True, exist_ok=True)
    info, ok, n_voice, n_all = {}, True, 0, 0
    for ch, ti, ci, t, k in clips(cv):
        n_all += 1
        name = name_of(ch, ti, ci)
        if not str(k.get("voice") or "").strip():
            print(f"{name} 声なし")
            continue
        n_voice += 1
        dst = vd / f"{name}.wav"
        spoken = D.apply_yomi(str(k["voice"]), yomi)
        key = D.narr_key(ep, spoken)
        if force or name in only or not D.fresh(dst, key):
            D.tts(ep, spoken, dst); D.mark(dst, key)
            print(f"合成: {dst.name}")
        head, tail, d = speech_dur(dst)
        at = float(k.get("at", lead))
        room = float(k["end"]) - float(k["start"]) - at - tail_pad
        fit = tail <= room
        ok &= fit
        info[name] = (head, tail, at)
        print(f"{name} 声 {tail:5.2f}s(頭の無音 {head:.2f}s、wav {d:.2f}s)/ 余地 {room:5.2f}s {'OK' if fit else '★収まらない'}  {spoken}")
    print(f"声のある clip: {n_voice}/{n_all}")
    if write:
        write_cuts(ep, cv, info, lead)
    if not ok:
        print("収まらない clip がある: 原稿を短くするか、clip を長くする(作り直すだけで収まることもある。TTS の長さは ±0.5 秒揺れる)")
        sys.exit(1)


if __name__ == "__main__":
    main()
