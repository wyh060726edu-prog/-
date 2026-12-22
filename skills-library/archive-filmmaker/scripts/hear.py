#!/usr/bin/env python3
"""hear.py — ears for a model that can't hear: describe, question and draw sound.

    python3 hear.py describe music.mp3 [--from 40 --to 70]      moods, character, style, instruments, voice
    python3 hear.py ask music.mp3 "eerie, like 2001" "upbeat and happy" [--from --to]
    python3 hear.py timeline film.mp4 [--win 10 --hop 5]         the mood of each stretch, start to end
    python3 hear.py map music.mp3 [more.mp3 …] --out map.png     one picture per file: loudness, spectrum,
                                                                 harmony, pulse, mood over time, structure
    python3 hear.py map film.mp4 --out strip.png                 a video adds a row of frames on the same clock
    python3 hear.py words film.mp4 [--expect script.txt]         what a listener would make out of the speech

Listening uses LAION's CLAP (larger_clap_music_and_speech, Apache-2.0), run on CPU through ONNX
(Xenova's quantized export). It is fetched once into ~/.cache/afm-hear (~205 MB).
Needs: numpy, onnxruntime, tokenizers, matplotlib, ffmpeg; `words` also needs faster-whisper.

These are translations of sound into numbers, words and pictures, not hearing. Treat a verdict as a
second opinion; when a person has heard the film, their ears win.
"""
import argparse, json, os, re, subprocess, sys, urllib.request
import numpy as np

CACHE = os.path.expanduser(os.environ.get("AFM_HEAR_CACHE", "~/.cache/afm-hear"))
REPO = "Xenova/larger_clap_music_and_speech"
MODEL_DIR = os.path.join(CACHE, "larger_clap_music_and_speech")
FILES = ["tokenizer.json", "onnx/audio_model_quantized.onnx", "onnx/text_model_quantized.onnx"]
UA = "archive-filmmaker-hear/1.0"
SR = 48000
SCALE = 30.0          # softmax sharpness over cosine similarities

# Each label is embedded in several phrasings and averaged ("prompt ensembling"): one phrasing alone
# swings the verdict by tens of points; the average is stable.
MOOD_T = ["{} music", "{}", "this is {} music", "a piece of music that sounds {}"]
ASK_T = ["{}", "{} music", "this is {}", "a piece of music that sounds {}"]
AXES = {
    "mood": (MOOD_T, ["happy, upbeat", "cheerful, playful", "triumphant, epic", "hopeful, uplifting",
                      "calm, peaceful", "dreamy, ethereal", "nostalgic, old-fashioned", "sad, melancholic",
                      "lonely, desolate", "mysterious, dark", "eerie, unsettling", "tense, suspenseful",
                      "ominous, threatening", "scary, horror", "awe-inspiring, cosmic"]),
    "character": (["music that is {}", "{}", "a recording that is {}"],
                  ["slow and sustained with no beat", "slow with a gentle pulse", "a steady mid-tempo beat",
                   "fast with a driving rhythm", "sparse and quiet", "dense and loud"]),
    "style": (["{}", "this is {}", "a recording of {}"],
              ["ambient drone music", "orchestral film score", "choir music", "solo piano music",
               "electronic dance music", "synthesizer pad music", "a vintage 1910s gramophone recording",
               "a pop song", "jazz", "rock music", "classical music", "folk music",
               "sound effects and noise", "people talking", "a voice speaking over background music"]),
}
INSTRUMENTS = (["the sound of {}", "{}", "music with {}", "a recording of {}"],
               ["choir voices", "a string section", "piano", "a synthesizer", "drums", "brass", "bells",
                "acoustic guitar", "electric guitar", "bass", "an organ", "a flute", "a singing voice",
                "a man speaking", "radio static", "a crowd", "silence"])
UPBEAT = {"happy, upbeat", "cheerful, playful", "triumphant, epic", "hopeful, uplifting"}


# ── model ────────────────────────────────────────────────────────────────
def fetch_model():
    for f in FILES:
        p = os.path.join(MODEL_DIR, f)
        if os.path.exists(p) and os.path.getsize(p) > 0:
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        url = f"https://huggingface.co/{REPO}/resolve/main/{f}"
        print(f"fetching {f} …", file=sys.stderr)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=600) as r, open(p + ".part", "wb") as out:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                out.write(b)
        os.replace(p + ".part", p)


class Ear:
    def __init__(self):
        fetch_model()
        import onnxruntime as ort
        from tokenizers import Tokenizer
        so = ort.SessionOptions()
        so.intra_op_num_threads = max(1, min(4, os.cpu_count() or 2))
        so.log_severity_level = 3
        self.audio = ort.InferenceSession(os.path.join(MODEL_DIR, FILES[1]), so, providers=["CPUExecutionProvider"])
        self.text = ort.InferenceSession(os.path.join(MODEL_DIR, FILES[2]), so, providers=["CPUExecutionProvider"])
        self.tok = Tokenizer.from_file(os.path.join(MODEL_DIR, FILES[0]))
        self.fb = mel_filters()
        self.win = np.hanning(1025)[:-1]
        self.cache_path = os.path.join(CACHE, "text_embeds.json")
        try:
            self.tcache = json.load(open(self.cache_path))
        except Exception:
            self.tcache = {}

    def text_vec(self, s):
        if s not in self.tcache:
            ids = np.array([self.tok.encode(s).ids], dtype=np.int64)
            e = self.text.run(None, {"input_ids": ids})[0][0]
            self.tcache[s] = (e / np.linalg.norm(e)).tolist()
        return np.array(self.tcache[s], dtype=np.float32)

    def save(self):
        try:
            json.dump(self.tcache, open(self.cache_path, "w"))
        except Exception:
            pass

    def features(self, x):
        L = SR * 10
        if len(x) < L:      # CLAP's own rule: repeat a short clip, then pad
            x = np.tile(x, int(L / max(1, len(x)))) if len(x) else np.zeros(L, np.float32)
            x = np.pad(x, (0, L - len(x)))
        x = x[:L].astype(np.float64)
        xp = np.pad(x, (512, 512), mode="reflect")
        n = 1 + (len(xp) - 1024) // 480
        idx = np.arange(1024)[None, :] + 480 * np.arange(n)[:, None]
        S = np.abs(np.fft.rfft(xp[idx] * self.win, n=1024, axis=1)) ** 2
        mel = 10 * np.log10(np.maximum(S @ self.fb, 1e-10))
        return mel[None, None].astype(np.float32)

    def audio_vec(self, x):
        e = self.audio.run(None, {"input_features": self.features(x)})[0][0]
        return e / np.linalg.norm(e)


def mel_filters(n_bins=513, n_mels=64, fmin=50.0, fmax=14000.0, sr=SR):
    """Slaney mel filters, identical to CLAP's feature extractor."""
    def h2m(f):
        f = np.asarray(f, float)
        return np.where(f >= 1000, 15 + np.log(np.maximum(f, 1e-9) / 1000) / (np.log(6.4) / 27), 3 * f / 200)

    def m2h(m):
        m = np.asarray(m, float)
        return np.where(m >= 15, 1000 * np.exp((np.log(6.4) / 27) * (m - 15)), 200 * m / 3)
    fft_f = np.linspace(0, sr // 2, n_bins)
    hz = m2h(np.linspace(h2m(fmin), h2m(fmax), n_mels + 2))
    fd = np.diff(hz)
    sl = hz[None, :] - fft_f[:, None]
    fb = np.maximum(0, np.minimum(-sl[:, :-2] / fd[:-1], sl[:, 2:] / fd[1:]))
    return fb * (2.0 / (hz[2:] - hz[:-2]))[None, :]


# ── audio ────────────────────────────────────────────────────────────────
def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True).stdout.strip()
    return float(r or 0)


def has_video(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_type",
                        "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return "video" in r and not path.lower().endswith((".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac"))


def load(path, t0=0.0, dur=None, sr=SR):
    cmd = ["ffmpeg", "-v", "error", "-ss", str(t0)] + (["-t", str(dur)] if dur else []) + \
          ["-i", path, "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.float32).copy()


def windows(t0, t1, win, hop):
    out, t = [], t0
    while t < t1 - 0.5:
        out.append((t, min(win, t1 - t)))
        t += hop
    return out or [(t0, max(0.5, t1 - t0))]


def embed_range(ear, path, t0, t1, win=10.0, hop=None, limit=24):
    hop = hop or win
    ws = windows(t0, t1, win, hop)
    if len(ws) > limit:     # spread a fixed budget of windows across a long stretch
        ws = [ws[int(round(i))] for i in np.linspace(0, len(ws) - 1, limit)]
    x = load(path, t0, t1 - t0)
    vecs, kept = [], []
    for (a, d) in ws:
        seg = x[int((a - t0) * SR):int((a - t0 + d) * SR)]
        if len(seg) < SR // 2 or np.sqrt(np.mean(seg ** 2)) < 1e-4:
            continue        # skip silence: it has no mood
        vecs.append(ear.audio_vec(seg))
        kept.append((a, d))
    return np.array(vecs), kept


def label_vec(ear, templates, label):
    v = np.mean([ear.text_vec(t.format(label)) for t in templates], axis=0)
    return v / np.linalg.norm(v)


def rank(ear, vec, templates, labels):
    T = np.stack([label_vec(ear, templates, l) for l in labels])
    sims = T @ vec
    p = np.exp(SCALE * (sims - sims.max()))
    p /= p.sum()
    return sorted(zip(labels, p, sims), key=lambda r: -r[1])


# ── commands ─────────────────────────────────────────────────────────────
def describe_vec(ear, v):
    out = {}
    for axis, (tpl, labels) in AXES.items():
        out[axis] = [(l, float(p)) for l, p, _ in rank(ear, v, tpl, labels)[:3]]
    tpl, labels = INSTRUMENTS
    r = rank(ear, v, tpl, labels)
    out["sounds like"] = [(l, float(p)) for l, p, _ in r[:4]]
    return out


def cmd_describe(a):
    ear = Ear()
    t1 = a.to or duration(a.file)
    vecs, kept = embed_range(ear, a.file, a.frm, t1)
    if not len(vecs):
        sys.exit("only silence in that stretch")
    v = vecs.mean(0)
    v /= np.linalg.norm(v)
    d = describe_vec(ear, v)
    ear.save()
    print(f"{os.path.basename(a.file)}  {a.frm:.1f}–{t1:.1f}s  ({len(kept)} windows of 10 s)")
    for k, items in d.items():
        print(f"  {k:12s} " + " · ".join(f"{l} {p * 100:.0f}%" for l, p in items))
    up = sum(p for l, p, _ in rank(ear, v, *AXES["mood"]) if l in UPBEAT)
    print(f"  upbeat share {up * 100:.0f}% (happy, cheerful, triumphant, hopeful together)")
    if a.json:
        json.dump(d, open(a.json, "w"), indent=1)


def cmd_ask(a):
    ear = Ear()
    t1 = a.to or duration(a.file)
    vecs, kept = embed_range(ear, a.file, a.frm, t1)
    if not len(vecs):
        sys.exit("only silence in that stretch")
    v = vecs.mean(0)
    v /= np.linalg.norm(v)
    r = rank(ear, v, ASK_T, a.descriptions)
    ear.save()
    print(f"{os.path.basename(a.file)}  {a.frm:.1f}–{t1:.1f}s")
    for l, p, s in r:
        print(f"  {p * 100:5.1f}%  (cosine {s:+.3f})  {l}")


def timeline(ear, path, t0, t1, win, hop):
    vecs, kept = embed_range(ear, path, t0, t1, win, hop, limit=10 ** 6)
    rows = []
    for v, (a, d) in zip(vecs, kept):
        m = rank(ear, v, *AXES["mood"])
        s = rank(ear, v, *AXES["style"])
        up = sum(p for l, p, _ in m if l in UPBEAT)
        rows.append({"t": a, "dur": d, "mood": m[0][0], "mood_p": float(m[0][1]), "mood2": m[1][0],
                     "style": s[0][0], "upbeat": float(up)})
    return rows


def cmd_timeline(a):
    ear = Ear()
    t1 = a.to or duration(a.file)
    rows = timeline(ear, a.file, a.frm, t1, a.win, a.hop)
    ear.save()
    for r in rows:
        flag = "  ← upbeat" if r["upbeat"] > 0.5 else ""
        print(f"  {r['t']:7.1f}s  {r['mood']:26s} {r['mood_p'] * 100:3.0f}%  then {r['mood2']:24s} {r['style']}{flag}")
    if a.json:
        json.dump(rows, open(a.json, "w"), indent=1)


# ── pictures ─────────────────────────────────────────────────────────────
def analysis(x, sr=22050):
    n, hop = 2048, 512
    xp = np.pad(x.astype(np.float64), (n // 2, n // 2), mode="reflect")
    nf = 1 + (len(xp) - n) // hop
    win = np.hanning(n + 1)[:-1]
    S = np.empty((nf, n // 2 + 1), np.float32)
    for i in range(0, nf, 2048):        # in blocks, to keep memory small on long films
        j = min(nf, i + 2048)
        idx = np.arange(n)[None, :] + hop * np.arange(i, j)[:, None]
        S[i:j] = np.abs(np.fft.rfft(xp[idx] * win, axis=1))
    freqs = np.fft.rfftfreq(n, 1 / sr)
    fb = mel_filters(n // 2 + 1, 96, 30, sr / 2 * 0.95, sr)
    mel = 10 * np.log10(np.maximum((S ** 2) @ fb, 1e-10))
    m = (freqs > 55) & (freqs < 4200)
    pc = np.round(69 + 12 * np.log2(freqs[m] / 440)).astype(int) % 12
    C = np.zeros((nf, 12), np.float32)
    P = S[:, m] ** 2
    for k in range(12):
        C[:, k] = P[:, pc == k].sum(1)
    C /= C.max(1, keepdims=True) + 1e-12
    flux = np.r_[0, np.maximum(np.diff(np.log1p(S[:, (freqs > 60) & (freqs < 8000)]), axis=0), 0).sum(1)]
    rms = np.sqrt(np.mean(np.lib.stride_tricks.sliding_window_view(np.pad(x, (0, n)), n)[::hop][:nf] ** 2, axis=1))
    return {"mel": mel, "chroma": C, "flux": flux, "rms_db": 20 * np.log10(rms + 1e-9), "fps": sr / hop}


def key_and_tempo(an):
    maj = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
    mnr = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
    names = "C C# D D# E F F# G G# A A# B".split()
    loud = an["rms_db"] > an["rms_db"].max() - 35
    cm = an["chroma"][loud].mean(0) if loud.any() else an["chroma"].mean(0)
    best = max(((np.corrcoef(np.roll(p, r), cm)[0, 1], f"{names[r]} {nm}") for r in range(12)
                for nm, p in (("major", maj), ("minor", mnr))), key=lambda t: t[0])
    f = an["flux"]
    z = (f - f.mean()) / (f.std() + 1e-9)
    ac = np.correlate(z, z, "full")[len(z) - 1:] / len(z)
    lo, hi = int(0.3 * an["fps"]), int(1.5 * an["fps"])
    if hi >= len(ac):
        return best, None, 0.0
    k = lo + int(np.argmax(ac[lo:hi]))
    return best, 60 * an["fps"] / k, float(ac[k])


MOOD_COLOURS = {"happy, upbeat": "#f2c14e", "cheerful, playful": "#f7a072", "triumphant, epic": "#e4572e",
                "hopeful, uplifting": "#9bc53d", "calm, peaceful": "#5bc0be", "dreamy, ethereal": "#a3c4f3",
                "nostalgic, old-fashioned": "#c9a227", "sad, melancholic": "#577590", "lonely, desolate": "#6c757d",
                "mysterious, dark": "#5e4b8b", "eerie, unsettling": "#7b2d8e", "tense, suspenseful": "#b23a48",
                "ominous, threatening": "#7a1f2b", "scary, horror": "#3d0814", "awe-inspiring, cosmic": "#3a86ff"}


def frames_row(path, t0, t1, n):
    ims = []
    for i in range(n):
        t = t0 + (i + 0.5) * (t1 - t0) / n
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1",
                              "-vf", "scale=192:108", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True).stdout
        ims.append(np.frombuffer(raw, np.uint8).reshape(108, 192, 3) if len(raw) == 192 * 108 * 3
                   else np.zeros((108, 192, 3), np.uint8))
    return np.concatenate(ims, axis=1)


def draw_map(ear, path, t0, t1, out, win, hop):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec
    x = load(path, t0, t1 - t0, sr=22050)
    an = analysis(x)
    (kc, key), bpm, clarity = key_and_tempo(an)
    rows = timeline(ear, path, t0, t1, win, hop)
    vecs, _ = embed_range(ear, path, t0, t1)
    overall = None
    if len(vecs):
        v = vecs.mean(0)
        overall = describe_vec(ear, v / np.linalg.norm(v))
    video = has_video(path)
    T = len(x) / 22050
    ext = [t0, t0 + T]
    hr = ([1.1] if video else []) + [0.6, 2.2, 1.0, 0.5, 0.45]
    fig = plt.figure(figsize=(18, 2.2 + 1.6 * sum(hr)), facecolor="#111")
    gs = GridSpec(len(hr), 2, figure=fig, width_ratios=[4.2, 1], height_ratios=hr, hspace=0.32, wspace=0.08)
    ax_i = 0

    def panel(title):
        nonlocal ax_i
        ax = fig.add_subplot(gs[ax_i, 0])
        ax_i += 1
        ax.set_facecolor("#111")
        ax.tick_params(colors="#aaa", labelsize=8)
        for s in ax.spines.values():
            s.set_color("#333")
        ax.set_title(title, color="#ddd", fontsize=9, loc="left", pad=3)
        return ax
    if video:
        ax = panel("picture")
        n = max(6, min(30, int(T / 8)))
        ax.imshow(frames_row(path, t0, t1, n), aspect="auto", extent=[t0, t1, 0, 1])
        ax.set_xlim(ext)
        ax.set_yticks([])
    ax = panel("loudness (dB, 2048-sample windows)")
    tt = t0 + np.arange(len(an["rms_db"])) / an["fps"]
    ax.plot(tt, an["rms_db"], color="#e9c46a", lw=0.6)
    ax.set_xlim(ext)
    ax.set_ylim(max(-80, an["rms_db"].max() - 60), an["rms_db"].max() + 3)
    ax = panel("spectrum (mel, 30 Hz–10 kHz; brighter = louder)")
    ax.imshow(an["mel"].T, origin="lower", aspect="auto", extent=[*ext, 0, 96], cmap="magma",
              vmin=an["mel"].max() - 80, vmax=an["mel"].max())
    ax.set_yticks([])
    ax = panel(f"harmony (pitch classes)   key guess: {key} ({kc:.2f})")
    ax.imshow(an["chroma"].T, origin="lower", aspect="auto", extent=[*ext, 0, 12], cmap="viridis")
    ax.set_yticks(np.arange(12) + 0.5)
    ax.set_yticklabels("C C# D D# E F F# G G# A A# B".split(), fontsize=6)
    ax = panel("pulse (onsets)" + (f"   ~{bpm:.0f} bpm, clarity {clarity:.2f}" if bpm else ""))
    ax.fill_between(tt, an["flux"] / (an["flux"].max() + 1e-9), color="#90be6d", lw=0)
    ax.set_xlim(ext)
    ax.set_yticks([])
    ax = panel("mood (CLAP, each window)")
    for r in rows:
        ax.axvspan(r["t"], r["t"] + min(hop, r["dur"]), color=MOOD_COLOURS.get(r["mood"], "#888"), lw=0)
        if min(hop, r["dur"]) > (ext[1] - ext[0]) / 26:
            ax.text(r["t"] + 0.2, 0.5, r["mood"].split(",")[0], color="white", fontsize=7, va="center",
                    rotation=0, clip_on=True)
    ax.set_xlim(ext)
    ax.set_yticks([])
    ax.set_xlabel("seconds", color="#aaa", fontsize=8)
    # structure: self-similarity of chroma+spectrum, ~2 frames a second
    step = max(1, int(an["fps"] / 2))
    f = np.c_[an["chroma"], (an["mel"] - an["mel"].mean()) / (an["mel"].std() + 1e-9) * 0.3][::step]
    f = f / (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9)
    ss = f @ f.T
    axs = fig.add_subplot(gs[0:max(2, len(hr) // 2), 1])
    axs.imshow(ss, cmap="gray", extent=[*ext, ext[1], ext[0]], vmin=np.percentile(ss, 5), vmax=1)
    axs.set_title("structure (where it repeats)", color="#ddd", fontsize=9, loc="left")
    axs.tick_params(colors="#aaa", labelsize=7)
    axt = fig.add_subplot(gs[max(2, len(hr) // 2):, 1])
    axt.axis("off")
    lines = [os.path.basename(path), f"{t0:.0f}–{t1:.0f} s"]
    if overall:
        for k, items in overall.items():
            label = "style (unreliable under speech)" if (video and k == "style") else k
            lines.append(f"{label}: " + ", ".join(f"{l.split(',')[0]} {p * 100:.0f}%" for l, p in items[:3]))
    axt.text(0, 1, "\n".join(lines), color="#ddd", fontsize=8, va="top", wrap=True, family="monospace")
    fig.savefig(out, dpi=100, facecolor="#111", bbox_inches="tight")
    plt.close(fig)


def cmd_map(a):
    ear = Ear()
    outs = []
    for i, f in enumerate(a.files):
        t1 = a.to or duration(f)
        o = a.out if len(a.files) == 1 else re.sub(r"(\.\w+)$", rf"_{i + 1}\1", a.out)
        draw_map(ear, f, a.frm, t1, o, a.win, a.hop)
        outs.append(o)
        print(o)
    ear.save()
    if len(outs) > 1:
        from PIL import Image
        ims = [Image.open(o) for o in outs]
        W = max(i.width for i in ims)
        sheet = Image.new("RGB", (W, sum(i.height for i in ims)), "#111")
        y = 0
        for im in ims:
            sheet.paste(im, (0, y))
            y += im.height
        sheet.save(a.out)
        print(a.out)


# ── speech ───────────────────────────────────────────────────────────────
def norm_words(s):
    return re.findall(r"[a-z0-9']+", s.lower().replace("’", "'"))


def cmd_words(a):
    from faster_whisper import WhisperModel
    from difflib import SequenceMatcher
    model = WhisperModel(a.model, device="cpu", compute_type="int8")
    x = load(a.file, a.frm, (a.to - a.frm) if a.to else None, sr=16000)
    segs, _ = model.transcribe(x, language="en", word_timestamps=True, vad_filter=False)
    words = []
    for s in segs:
        for w in s.words:
            words.append((a.frm + w.start, a.frm + w.end, w.word.strip()))
    heard, when = [], []
    for s0, _, w in words:          # one token list, each token keeping its word's start time
        for tkn in norm_words(w):
            heard.append(tkn)
            when.append(s0)
    print(f"heard {len(heard)} words")
    if not a.expect:
        for s, e, w in words:
            print(f"  {s:7.2f} {w}")
        return
    lines = [l.strip() for l in open(a.expect) if l.strip()]
    report = []
    for line in lines:
        want = norm_words(line)
        if not want:
            continue
        best, where = 0.0, None
        n = len(want)
        for i in range(0, max(1, len(heard) - n + 1)):
            r = SequenceMatcher(None, want, heard[i:i + n + 2]).ratio()
            if r > best:
                best, where = r, i
        t = when[where] if where is not None and where < len(when) else None
        report.append((best, t, line))
    for r, t, line in report:
        mark = "ok " if r >= 0.8 else ("~  " if r >= 0.6 else "LOW")
        ts = f"{t:7.1f}s" if t is not None else "      ?"
        print(f"  {mark} {r * 100:3.0f}%  {ts}  {line[:80]}")
    low = [l for r, _, l in report if r < 0.6]
    print(f"{len(report) - len(low)}/{len(report)} lines clearly understood" + (f"; check: {len(low)}" if low else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--from", dest="frm", type=float, default=0.0)
        p.add_argument("--to", type=float, default=None)
    p = sub.add_parser("describe"); p.add_argument("file"); common(p); p.add_argument("--json")
    p.set_defaults(fn=cmd_describe)
    p = sub.add_parser("ask"); p.add_argument("file"); p.add_argument("descriptions", nargs="+"); common(p)
    p.set_defaults(fn=cmd_ask)
    p = sub.add_parser("timeline"); p.add_argument("file"); common(p)
    p.add_argument("--win", type=float, default=10.0); p.add_argument("--hop", type=float, default=5.0)
    p.add_argument("--json"); p.set_defaults(fn=cmd_timeline)
    p = sub.add_parser("map"); p.add_argument("files", nargs="+"); common(p); p.add_argument("--out", required=True)
    p.add_argument("--win", type=float, default=10.0); p.add_argument("--hop", type=float, default=5.0)
    p.set_defaults(fn=cmd_map)
    p = sub.add_parser("words"); p.add_argument("file"); common(p); p.add_argument("--expect")
    p.add_argument("--model", default="small.en"); p.set_defaults(fn=cmd_words)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
