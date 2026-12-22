#!/usr/bin/env python3
"""Find the words in a film's soundtrack, so narration can be cut by the word.

  listen.py transcribe SRC [--out words.json] [--from S --to S] [--model small.en]
  listen.py show  words.json [--from S --to S]          # segments with times
  listen.py find  words.json "phrase" [--pad 0.12] [--src SRC]
                                                          # exact in/dur for a sound clip; with --src the
                                                          # edges snap to the quietest moment between words
  listen.py notes SRC [--from S --to S] [--min 0.3]       # held notes in a music recording,
                                                          # with in/dur to freeze each one

SRC is a file or a ledger key (looked up in footage/ledger.json, or --ledger).
Transcription uses faster-whisper on the CPU (about a third of real time with small.en
on two cores); if it is missing, say so rather than installing things unasked.
"""
import argparse, json, os, re, subprocess, sys, tempfile


def resolve(src, ledger):
    if os.path.exists(src):
        return src
    path = ledger or "footage/ledger.json"
    if os.path.exists(path):
        project = os.path.dirname(os.path.dirname(os.path.abspath(path)))  # ledger paths are project-relative
        for e in json.load(open(path)):
            if src in (e.get("key"), e.get("id"), f"{e.get('source')}-{e.get('id')}"):   # key, or the library's own id
                f = e["file"]
                for p in (f, os.path.join(project, f)):
                    if os.path.exists(p):
                        return p
    sys.exit(f"listen: no file or ledger key {src!r}")


def transcribe(a):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("listen: faster-whisper is not installed (pip install faster-whisper). "
                 "Ask before installing; or watch the source and note times by ear.")
    import numpy as np
    src = resolve(a.src, a.ledger)
    t0 = a.start or 0.0
    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, "a.wav")
        cmd = ["ffmpeg", "-v", "error", "-y"]
        if a.start:
            cmd += ["-ss", str(a.start)]
        cmd += ["-i", src]
        if a.end:
            cmd += ["-t", str(a.end - t0)]
        cmd += ["-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", wav]
        subprocess.run(cmd, check=True)
        audio = np.fromfile(wav, dtype=np.int16).astype(np.float32) / 32768.0
    model = WhisperModel(a.model, device="cpu", compute_type="int8")
    segs, _ = model.transcribe(audio, word_timestamps=True, beam_size=5, vad_filter=False)
    res = []
    for s in segs:
        res.append({"start": round(s.start + t0, 2), "end": round(s.end + t0, 2), "text": s.text.strip(),
                    "words": [{"w": w.word, "s": round(w.start + t0, 2), "e": round(w.end + t0, 2),
                               "p": round(w.probability, 3)} for w in (s.words or [])]})
        print(f"{s.start + t0:8.2f} {s.end + t0:8.2f}  {s.text.strip()}", flush=True)
    out = a.out or os.path.join("listen", re.sub(r"[^\w.-]", "_", a.src) + ".json")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    json.dump(res, open(out, "w"), indent=1)
    print(f"→ {out}")


def words_of(path):
    out = []
    for s in json.load(open(path)):
        for w in s.get("words", []):
            out.append((w["w"].strip(), w["s"], w["e"], w.get("p", 1.0)))
    return out


def norm(t):
    return re.sub(r"[^a-z0-9']", "", t.lower())


def show(a):
    for s in json.load(open(a.words)):
        if a.start is not None and s["end"] < a.start:
            continue
        if a.end is not None and s["start"] > a.end:
            continue
        print(f'{s["start"]:8.2f} {s["end"]:8.2f}  {s["text"].strip()}')


def snap(src, t_in, t_out, first, last):
    """Move clip edges to the quietest 5 ms near the first word's start and the last word's end."""
    import numpy as np
    sr, t0 = 16000, max(0.0, first - 0.3)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t0), "-t", str(last - t0 + 0.6), "-i", src, "-vn",
                          "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32)
    if len(x) < sr // 2:
        return t_in, t_out
    hop, win = sr // 200, sr // 50
    e = np.array([np.sqrt(np.mean(x[i:i + win] ** 2) + 1e-12) for i in range(0, len(x) - win, hop)])
    db = 20 * np.log10(e)
    tt = t0 + (np.arange(len(e)) * hop + win / 2) / sr

    def at(t):
        return int(np.clip(np.searchsorted(tt, t), 0, len(tt) - 1))

    # in: the quietest moment just before the first word, then forward to where the voice rises
    lo, hi = at(first - 0.25), at(first + 0.02)
    q = lo + int(np.argmin(db[lo:hi + 1]))
    rise = next((i for i in range(q, min(len(db), at(first + 0.15))) if db[i] > db[q] + 8), None)
    t_in2 = max(tt[q], tt[rise] - 0.04) if rise is not None else tt[q]
    # out: the quietest moment just after the last word, then back to where the voice falls away
    lo, hi = at(last - 0.02), at(last + 0.35)
    q = lo + int(np.argmin(db[lo:hi + 1]))
    fall = next((i for i in range(q, max(0, at(last - 0.2)), -1) if db[i] > db[q] + 8), None)
    t_out2 = min(tt[q] + 0.02, tt[fall] + 0.08) if fall is not None else tt[q]
    return float(t_in2), float(t_out2)


def find(a):
    ws = words_of(a.words)
    want = [norm(t) for t in a.phrase.split() if norm(t)]
    keys = [norm(w[0]) for w in ws]
    hits = 0
    for i in range(len(ws) - len(want) + 1):
        if keys[i:i + len(want)] == want:
            hits += 1
            s, e = ws[i][1], ws[i + len(want) - 1][2]
            before = ws[i - 1][2] if i > 0 else s - 1
            after = ws[i + len(want)][1] if i + len(want) < len(ws) else e + 1
            # pad into the gaps, never into the neighbouring words
            cin = max(s - a.pad, (before + s) / 2)
            cout = min(e + a.pad * 2, (e + after) / 2)
            low = min(w[3] for w in ws[i:i + len(want)])
            print(f"{s:.2f}–{e:.2f}  clip in {cin:.2f} dur {cout - cin:.2f}   "
                  f"(gap before {s - before:.2f}s, after {after - e:.2f}s, lowest word confidence {low:.2f})")
            if a.src:
                si, so = snap(resolve(a.src, a.ledger), cin, cout, s, e)
                print(f"    snapped: clip in {si:.2f} dur {so - si:.2f}")
            ctx = " ".join(w[0] for w in ws[max(0, i - 6):i + len(want) + 6])
            print(f"    …{ctx}…")
    if not hits:
        sys.exit("listen: phrase not found (whisper may have heard it differently — try `show` around it)")


NAMES = "C C# D D# E F F# G G# A A# B".split()


def notes(a):
    """Held notes in a recording: harmonic-sum pitch tracking, then runs of steady pitch."""
    import numpy as np
    src = resolve(a.src, a.ledger)
    sr, N, H = 22050, 4096, 220
    t0 = a.start or 0.0
    cmd = ["ffmpeg", "-v", "error", "-ss", str(t0), "-i", src]
    if a.end:
        cmd += ["-t", str(a.end - t0)]
    raw = subprocess.run(cmd + ["-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32)
    if len(x) < N:
        sys.exit("listen: no sound decoded")
    win = np.hanning(N).astype(np.float32)
    cand = 55.0 * 2 ** (np.arange(0, 5 * 48) / 48)                # 55 Hz – 1.7 kHz, quarter semitones
    harm = np.array([1, 2, 3, 4, 5]); wts = np.array([1.0, 0.8, 0.6, 0.45, 0.35])
    K = np.clip(np.round(cand[:, None] * harm[None, :] / (sr / N)).astype(int), 1, N // 2 - 1)
    starts = np.arange(0, len(x) - N, H)
    f0 = np.empty(len(starts)); lvl = np.empty(len(starts))
    for c in range(0, len(starts), 1500):
        idx = starts[c:c + 1500]
        fr = np.stack([x[i:i + N] for i in idx]) * win
        L = np.log(np.abs(np.fft.rfft(fr, axis=1)) + 1e-9)
        Lm = np.maximum(np.maximum(L[:, :-2], L[:, 1:-1]), L[:, 2:])   # tolerate a bin of mistuning
        Lm = np.pad(Lm, ((0, 0), (1, 1)), mode="edge")
        score = (Lm[:, K] * wts).sum(axis=2)
        f0[c:c + len(idx)] = cand[np.argmax(score, axis=1)]
        lvl[c:c + len(idx)] = 20 * np.log10(np.sqrt((fr ** 2).mean(axis=1)) + 1e-9)
    t = t0 + (starts + N / 2) / sr
    midi = 69 + 12 * np.log2(f0 / 440)
    gate = np.percentile(lvl, 70) - 18                            # well above the surface noise
    out, s0 = [], 0
    for i in range(1, len(midi) + 1):
        if i == len(midi) or abs(midi[i] - np.median(midi[s0:i])) > 0.7 or lvl[i] < gate:
            if t[i - 1] - t[s0] >= a.min and np.median(lvl[s0:i]) > gate:
                m = float(np.median(midi[s0:i]))
                out.append((float(t[s0]), float(t[i - 1]), m, float(np.median(lvl[s0:i]))))
            s0 = i
    for a0, a1, m, l in out:
        r = int(round(m))
        d = a1 - a0
        print(f"{a0:8.2f}–{a1:7.2f}  {NAMES[r % 12] + str(r // 12 - 1):4s} ({m:6.2f})  {l:6.1f} dB   "
              f"freeze in {a0 + 0.25 * d:.2f} dur {max(0.35, 0.5 * d):.2f}")
    if not out:
        print("no held notes found (speech, noise, or very fast playing)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("transcribe")
    t.add_argument("src")
    t.add_argument("--out")
    t.add_argument("--ledger")
    t.add_argument("--from", dest="start", type=float)
    t.add_argument("--to", dest="end", type=float)
    t.add_argument("--model", default="small.en")
    s = sub.add_parser("show")
    s.add_argument("words")
    s.add_argument("--from", dest="start", type=float)
    s.add_argument("--to", dest="end", type=float)
    f = sub.add_parser("find")
    f.add_argument("words")
    f.add_argument("phrase")
    f.add_argument("--pad", type=float, default=0.12)
    f.add_argument("--src", help="the source (file or ledger key) to snap edges to quiet moments")
    f.add_argument("--ledger")
    n = sub.add_parser("notes")
    n.add_argument("src")
    n.add_argument("--ledger")
    n.add_argument("--from", dest="start", type=float)
    n.add_argument("--to", dest="end", type=float)
    n.add_argument("--min", type=float, default=0.3, help="shortest note, seconds")
    a = ap.parse_args()
    {"transcribe": transcribe, "show": show, "find": find, "notes": notes}[a.cmd](a)


if __name__ == "__main__":
    main()
