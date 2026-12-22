#!/usr/bin/env python3
"""Build the soundtrack from the cut list's "sound" section and master it.

  python3 sound.py cut.json [--out mix.wav]

The film's sound is made only from the sources: clips of their own sound (narration, room,
machines, music recordings that are themselves public domain), and beds made from them.
A "freeze" bed takes a second or two of a source and holds its spectrum as a sustained tone
(random-phase resynthesis), so a single breath of an old soundtrack can become the score.
Silences listed under "silence" are digital zero, which reads as a hard cut.

Mastering is ffmpeg's two-pass loudnorm to the target loudness with a true-peak ceiling.
See references/cutlist.md for every field.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cut as C  # noqa: E402


def decode(path, t0, dur, rate, af=None, mono=False):
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{t0:.4f}", "-t", f"{dur:.4f}", "-i", path, "-vn",
           "-ac", "1" if mono else "2", "-ar", str(rate)]
    if af:
        cmd += ["-af", af]
    cmd += ["-f", "f32le", "-"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout
    a = np.frombuffer(raw, np.float32).copy()
    return a if mono else a.reshape(-1, 2)


def through(x, rate, af):
    """Run a numpy stereo buffer through an ffmpeg audio filter."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(rate), "-ac", "2", "-i", "-",
                        "-af", af, "-f", "f32le", "-"], input=x.astype(np.float32).tobytes(), stdout=subprocess.PIPE, check=True)
    y = np.frombuffer(r.stdout, np.float32).reshape(-1, 2).copy()
    out = np.zeros_like(x)
    out[:min(len(x), len(y))] = y[:len(x)]
    return out


def ramp(n, kind="cos"):
    t = np.linspace(0, 1, max(n, 1), dtype=np.float32)
    return (0.5 - 0.5 * np.cos(np.pi * t)) if kind == "cos" else t


def fades(x, rate, fi, fo):
    n = len(x)
    a, b = int(fi * rate), int(fo * rate)
    if a:
        x[:a] *= ramp(min(a, n))[:, None]
    if b:
        x[n - min(b, n):] *= ramp(min(b, n))[::-1][:, None]
    return x


def spectra(x, nfft=8192):
    hop = nfft // 4
    win = np.hanning(nfft).astype(np.float32)
    if len(x) < nfft:
        x = np.pad(x, (0, nfft - len(x)))
    frames = [x[i:i + nfft] * win for i in range(0, max(1, len(x) - nfft), hop)]
    return np.abs(np.fft.rfft(np.stack(frames), axis=1))


def noise_floor(path, rate, nfft=8192, span=60.0):
    """The steady hiss under a recording: a low percentile of its spectrum over the first minute."""
    x = decode(path, 0, span, rate, mono=True)
    return np.percentile(spectra(x, nfft), 15, axis=0) if len(x) > nfft else None


def freeze(seg, rate, length, nfft=8192, anchors=3, seed=7, floor=None, clean=0.0):
    """Hold the spectrum of a short segment as a sustained, slowly turning tone.
    `clean` subtracts that much of the recording's noise floor first (1.0 removes most surface hiss)."""
    rng = np.random.default_rng(seed)
    hop = nfft // 4
    win = np.hanning(nfft).astype(np.float32)
    mags = spectra(seg, nfft)
    idx = np.linspace(0, len(mags) - 1, max(1, anchors)).astype(int)
    keys = [mags[max(0, i - 1):i + 2].mean(axis=0) for i in idx]
    if floor is not None and clean > 0:
        keys = [np.maximum(k - clean * floor, 0.05 * k) for k in keys]
    # evolve turns the timbre, not the level: a plucked or struck note decays inside its segment,
    # and without this the whole bed would sink with it over its length
    e = [float(np.sqrt(np.sum(k ** 2))) or 1.0 for k in keys]
    keys = [k * (np.mean(e) / ek) for k, ek in zip(keys, e)]
    n_out = int(length * rate)
    out = np.zeros(n_out + nfft, np.float32)
    nframes = n_out // hop + 1
    for j in range(nframes):
        u = (j / max(nframes - 1, 1)) * (len(keys) - 1)
        a = int(np.floor(u))
        b = min(a + 1, len(keys) - 1)
        f = u - a
        m = keys[a] * (1 - f) + keys[b] * f
        spec = m * np.exp(1j * rng.uniform(0, 2 * np.pi, m.shape))
        out[j * hop:j * hop + nfft] += np.fft.irfft(spec, nfft).astype(np.float32) * win
    out = out[:n_out]
    pk = np.max(np.abs(out)) or 1.0
    return out / pk * 0.5


def master(raw_wav, out_wav, lufs, tp):
    first = subprocess.run(["ffmpeg", "-hide_banner", "-i", raw_wav, "-af",
                            f"loudnorm=I={lufs}:TP={tp}:LRA=14:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
    js = first[first.rfind("{"):first.rfind("}") + 1]
    m = json.loads(js)
    af = (f"loudnorm=I={lufs}:TP={tp}:LRA=14:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw_wav, "-af", af, "-ar", "48000", "-c:a", "pcm_s24le", out_wav])
    if r.returncode:
        sys.exit("mastering failed")


def measure(path):
    e = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    tail = e[e.rfind("Summary:"):]
    import re
    i = re.search(r"I:\s*(-?[\d.]+) LUFS", tail)
    p = re.search(r"Peak:\s*(-?[\d.]+) dBFS", tail)
    return (float(i.group(1)) if i else None), (float(p.group(1)) if p else None)


def when(spec, key, shots, fps, default=0.0):
    """A film time: a number of seconds, or {"shot": name, "offset": s} for the start of a named shot
    (black cards can be named too), or with "sync": true a clip's own moment inside a shot cut from
    the same source, so the sound stays on its picture when shots before it are retimed."""
    at = spec.get(key, default)
    if at == "end":
        return (shots[-1].f0 + shots[-1].n) / fps
    if not isinstance(at, dict):
        return float(at)
    sh = next((x for x in shots if x.d.get("name") == at["shot"]), None)
    if sh is None:
        sys.exit(f"sound: no shot named {at['shot']!r}")
    t = sh.f0 / fps
    if at.get("sync"):
        if sh.d.get("src") != spec.get("src") or "in" not in sh.d:
            sys.exit(f"sound: sync needs a clip from the same source as shot {at['shot']!r}")
        t += (float(spec["in"]) - float(sh.d["in"])) / float(sh.d.get("speed", 1) or 1)
    return t + float(at.get("offset", 0))


def lasts(cue, key, at, shots, fps):
    """How long a cue plays: its own length, or until a moment in the film."""
    if key not in cue and "until" not in cue:
        sys.exit(f"The sound from {cue['src']} needs \"{key}\" or \"until\".")
    length = when(cue, "until", shots, fps) - at if "until" in cue else float(cue[key])
    if length <= 0:
        sys.exit(f"The sound from {cue['src']} ends before it begins: check its \"at\", \"until\" and \"{key}\".")
    return length


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cut")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    cut, fps, sources, shots, base = C.load(a.cut)
    snd = cut.get("sound", {})
    rate = int(snd.get("rate", 48000))
    length = float(snd.get("length") or (shots[-1].f0 + shots[-1].n) / fps)
    n = int(round(length * rate))
    beds = np.zeros((n, 2), np.float32)
    voice = np.zeros((n, 2), np.float32)
    floors = {}

    def put(buf, x, at):
        s0 = int(round(at * rate))
        if s0 < 0:
            x, s0 = x[-s0:], 0
        if s0 >= n or not len(x):
            sys.exit(f"Sound at {at}s falls outside the film.")
        x = x[:n - s0]
        buf[s0:s0 + len(x)] += x

    for b in snd.get("beds", []):
        src = sources[b["src"]]
        b_at = when(b, "at", shots, fps)
        blen = lasts(b, "len", b_at, shots, fps)
        if b.get("type", "freeze") == "freeze":
            nfft = int(b.get("nfft", 8192))
            seg = decode(src.path, float(b["in"]), float(b.get("dur", 1.5)), rate, b.get("pre_af"), mono=True)
            clean = float(b.get("clean", 0))
            fl = None
            if clean:
                if (src.path, nfft) not in floors:
                    floors[(src.path, nfft)] = noise_floor(src.path, rate, nfft)
                fl = floors[(src.path, nfft)]
            args = (rate, blen, nfft, int(b.get("evolve", 3)))
            seed = int(b.get("seed", 7))
            # two independent phase draws: wide, and it still sums to mono without combing
            x = np.stack([freeze(seg, *args, seed=seed, floor=fl, clean=clean),
                          freeze(seg, *args, seed=seed + 1000, floor=fl, clean=clean)], axis=1)
        else:
            x = decode(src.path, float(b["in"]), blen, rate, b.get("pre_af"))
        if b.get("af"):
            x = through(x, rate, b["af"])
        x = fades(x * 10 ** (float(b.get("gain", -18)) / 20), rate, float(b.get("fade_in", 3)), float(b.get("fade_out", 4)))
        put(beds, x, b_at)
        print(f"bed   {b.get('type', 'freeze'):<6} {b['src']} {b['in']} @ {b_at:.2f}s for {blen:.2f}s")

    duck = snd.get("duck", {"db": -6, "attack": 0.25, "release": 0.6})
    held = np.zeros(n, bool)
    for c in snd.get("clips", []):
        src = sources[c["src"]]
        c_at = when(c, "at", shots, fps)
        c_len = lasts(c, "dur", c_at, shots, fps)
        x = decode(src.path, float(c["in"]), c_len, rate, c.get("af"))
        if not len(x):
            sys.exit(f"No audio from {src.path} at {c['in']}")
        x = fades(x * 10 ** (float(c.get("gain", 0)) / 20), rate, float(c.get("fade_in", 0.02)), float(c.get("fade_out", 0.05)))
        put(voice, x, c_at)
        if c.get("duck", True):
            s0 = int(round(c_at * rate))
            held[max(0,s0):s0 + len(x)] = True
        print(f"clip  {c['src']} {c['in']}–{float(c['in']) + c_len:.2f} @ {c_at:.2f}–{c_at + c_len:.2f}s")

    if duck and held.any():
        # beds dip under every clip that ducks (all of them unless "duck": false); the dip starts a
        # little before the first word and comes back up after the last one
        hop = max(1, rate // 100)                       # work at 100 steps a second
        att, rel = float(duck.get("attack", 0.25)), float(duck.get("release", 0.6))
        m = held[::hop].copy()
        lead = int(round(att * 1.5 * 100))
        pre = m.copy()
        for k in range(1, lead + 1):
            pre[:-k] |= m[k:]
        target = np.where(pre, 10 ** (float(duck.get("db", -6)) / 20), 1.0)
        ka, kr = 1 - np.exp(-1 / max(att * 100, 1)), 1 - np.exp(-1 / max(rel * 100, 1))
        e = np.empty_like(target)
        e[0] = target[0]
        for i in range(1, len(e)):
            k = ka if target[i] < e[i - 1] else kr
            e[i] = e[i - 1] + (target[i] - e[i - 1]) * k
        env = np.interp(np.arange(n), np.arange(len(e)) * hop, e).astype(np.float32)
        beds *= env[:, None]
        print(f"duck  beds {duck.get('db', -6)} dB under {held.sum() / rate:.1f}s of clips")
    mix = beds + voice

    m = snd.get("master", {})
    lufs, tp = float(m.get("lufs", -16)), float(m.get("true_peak", -1.5))
    out = a.out or os.path.join(base, "mix.wav")
    with tempfile.TemporaryDirectory() as td:
        raw = os.path.join(td, "raw.wav")
        pk = float(np.max(np.abs(mix))) if len(mix) else 0
        if not np.isfinite(pk) or pk == 0:
            sys.exit("Empty mix. Add a playable sound source or choose an intentionally silent cut.")
        if pk > 0.98:
            mix *= 0.98 / pk
        sub = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(rate), "-ac", "2", "-i", "-",
                              "-c:a", "pcm_f32le", raw], input=mix.tobytes())
        if sub.returncode:
            sys.exit("could not write the mix")
        master(raw, out, lufs, tp)
    # the silences are cut after mastering, so they stay digital zero
    if snd.get("silence"):
        y = decode(out, 0, length + 1, 48000)
        for rng in snd["silence"]:
            t0 = when({"a": rng[0]}, "a", shots, fps)
            t1 = when({"a": rng[1]}, "a", shots, fps)
            y[int(t0 * 48000):int(t1 * 48000)] = 0
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", "48000", "-ac", "2", "-i", "-",
                        "-c:a", "pcm_s24le", out], input=y.astype(np.float32).tobytes())
    i, p = measure(out)
    print(f"{out}: {length:.2f}s, {i} LUFS integrated, true peak {p} dBFS (target {lufs} / {tp})")


if __name__ == "__main__":
    main()
