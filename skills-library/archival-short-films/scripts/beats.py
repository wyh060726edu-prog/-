#!/usr/bin/env python3
"""beats.py - beat tracking + splice-point finder for cutting picture to music. Needs numpy + ffmpeg.

  python3 beats.py beats track.mp3 -o beats.json            # tempo + beat times (DP tracker), smoothed
  python3 beats.py splice track.mp3 beats.json --a 60 85 --b 128 152 --end 178.6 --len 100 116 [--multiple 16]
        # finds (t1, t2): play 0..t1 then jump to t2..end, landing beat-on-beat, scored by sound similarity.
        # Cut with: atrim=0:t1+f/2 ... atrim=t2-f/2:end ... acrossfade=d=f (build.py does this from plan "music.splice").
Always have a human listen to the splice. Live bands drift +-50 ms; cuts within 50 ms of an onset look locked.
"""
import argparse, json, subprocess, sys
import numpy as np

SR = 8000


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(float)


def onset_env(x):
    N, H = 512, 80  # 10 ms hop
    w = np.hanning(N); prev = None; env = []
    for i in range(0, len(x) - N, H):
        S = np.log1p(np.abs(np.fft.rfft(x[i:i + N] * w))[4:200])
        env.append(0 if prev is None else np.maximum(0, S - prev).sum()); prev = S
    env = np.array(env); env /= (np.percentile(env, 95) + 1e-9)
    return np.convolve(env, [.25, .5, .25], "same")


def tempo(env, lo=70, hi=200):
    e = env - env.mean(); ac = np.correlate(e, e, "full")[len(e) - 1:]
    lags = np.arange(len(ac)); sel = (lags >= 6000 / hi) & (lags <= 6000 / lo)   # 100 frames per second
    return 6000.0 / lags[sel][np.argmax(ac[sel])]


def track(env, bpm, alpha=680.0):
    P = 6000.0 / bpm; T = len(env); score = env.copy(); back = -np.ones(T, int)
    for t in range(T):
        lo, hi = max(int(t - P * 1.6), 0), int(t - P * 0.6)
        if hi < 0: continue
        prevs = np.arange(lo, hi + 1)
        c = score[prevs] - alpha * 0.01 * np.log((t - prevs) / P) ** 2
        k = np.argmax(c); score[t] = env[t] + c[k]; back[t] = prevs[k]
    t = int(np.argmax(score[T - 150:]) + T - 150); out = [t]
    while back[t] >= 0: t = back[t]; out.append(t)
    return np.array(out[::-1]) / 100.0


def smooth(B, k=3):
    S = B.copy()
    for i in range(len(B)):
        lo, hi = max(0, i - k), min(len(B) - 1, i + k)
        if hi == lo: continue
        P = (B[hi] - B[lo]) / (hi - lo); ks = np.arange(lo, hi + 1)
        S[i] = np.mean(B[ks] - (ks - i) * P)
    return S


def feat(x, a, b):
    s = x[int(a * SR):int(b * SR)]
    if len(s) < 256: return np.zeros(7)
    S = np.abs(np.fft.rfft(s * np.hanning(len(s)))); f = np.fft.rfftfreq(len(s), 1 / SR)
    e = [100, 250, 500, 1000, 1800, 3000, 4000]
    return np.array([np.log(S[(f >= lo) & (f < hi)].sum() + 1) for lo, hi in zip(e[:-1], e[1:])] + [np.log(np.sqrt(np.mean(s ** 2)) + 1)])


def cmd_beats(a):
    x = load(a.audio); env = onset_env(x); bpm = a.bpm or tempo(env)
    B = track(env, bpm); S = smooth(B); d = np.diff(S)
    json.dump({"bpm": round(float(60 / np.median(d)), 2), "beats": [round(float(t), 3) for t in S], "raw": [round(float(t), 3) for t in B]}, open(a.o, "w"))
    print(f"tempo guess {bpm:.1f} bpm | {len(S)} beats | median interval {np.median(d):.3f}s | wrote {a.o}")


def cmd_splice(a):
    x = load(a.audio); B = np.array(json.load(open(a.beats))["raw"]); c = []
    for i1 in range(np.searchsorted(B, a.a[0]), np.searchsorted(B, a.a[1])):
        for i2 in range(np.searchsorted(B, a.b[0]), np.searchsorted(B, a.b[1])):
            if (i2 - i1) % a.multiple: continue
            L = B[i1] + (a.end - B[i2])
            if not (a.len[0] <= L <= a.len[1]): continue
            d = sum(np.linalg.norm(feat(x, B[i1 - k], B[i1]) - feat(x, B[i2 - k], B[i2])) for k in (2, 4, 8))
            c.append((d, i1, i2, B[i1], B[i2], L))
    c.sort()
    if not c: sys.exit("no candidates: widen --a/--b/--len or lower --multiple")
    for r in c[:6]: print("score=%.2f i1=%d i2=%d t1=%.2f t2=%.2f new_length=%.1fs" % r)
    d, i1, i2, t1, t2, L = c[0]
    json.dump({"t1": round(float(t1), 3), "t2": round(float(t2), 3), "end": a.end, "length": round(float(L), 2), "fade": 0.08}, open(a.o, "w"))
    print(f"best -> {a.o}: {open(a.o).read()}   (listen to the join at ~{t1:.1f}s of the result!)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("beats"); b.add_argument("audio"); b.add_argument("-o", default="beats.json"); b.add_argument("--bpm", type=float)
    s = sub.add_parser("splice"); s.add_argument("audio"); s.add_argument("beats")
    s.add_argument("--a", type=float, nargs=2, required=True); s.add_argument("--b", type=float, nargs=2, required=True)
    s.add_argument("--end", type=float, required=True); s.add_argument("--len", type=float, nargs=2, default=[95, 120])
    s.add_argument("--multiple", type=int, default=16); s.add_argument("-o", default="splice.json")
    a = ap.parse_args(); {"beats": cmd_beats, "splice": cmd_splice}[a.cmd](a)
