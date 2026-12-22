#!/usr/bin/env python3
"""Render a cut list into finished picture, with ffmpeg doing the decoding, grading and encoding.

  python3 cut.py plan   cut.json                                   the timeline, and what looks wrong
  python3 cut.py frames cut.json --format wide --at 2 14.5 60      full-size stills of the finished picture
  python3 cut.py render cut.json --format wide [--only 3,4]        one file per shot, joined without re-encoding

The cut list format is in references/cutlist.md. In short: sources name files from the footage
ledger; shots run in order, each with an in point, a duration on screen, a speed, a framing
(centre x, centre y, zoom) that can move to a second framing, a grade, optional letterbox bars,
text, fades, and a dissolve into the next shot.

Pipeline per shot: ffmpeg decodes the source range with its prep (inverse telecine, deinterlace,
denoise), retimes it (frame blending when slowed) and applies the colour grade; Python places it
in the frame with sub-pixel accuracy (smooth moves, even on stills), mixes dissolves, draws bars,
text and fades; a second ffmpeg encodes, with any grain, glow and vignette the cut list asks for.
Each shot's file holds its own dissolve into the next, so the files join with -c copy.

Nothing is added to the picture that the cut list doesn't ask for. Colour goes out as it came in,
and a still stays still unless it is given somewhere to go.
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass, field

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fonts  # noqa: E402
from look import probe  # noqa: E402

VERSION = "1.1-beta.7"
PLAIN = {"grade": "none", "grain": 0, "vignette": 0, "still_push": 1, "levels_out": [0, 1]}
# What versions before 1.1 beta 6 added when a cut list said nothing about it.
BEFORE_BETA_6 = {"grade": "natural", "grain": 0.35, "vignette": 0.25, "still_push": 1.05, "levels_out": [0.02, 0.965]}

PREP = {
    "none": "",
    "deinterlace": "yadif=deint=interlaced",
    "ivtc": "fieldmatch=combmatch=full,yadif=deint=interlaced,decimate",
    "decimate": "decimate",
}
MIX = {"ir": (0.95, 0.35, -0.30), "luma": (0.299, 0.587, 0.114), "red": (0.80, 0.25, -0.05),
       "green": (0.20, 0.90, -0.10), "blue": (0.10, 0.30, 0.60)}
POS = {"center": 0.5, "upper": 0.24, "lower": 0.76, "top": 0.12, "bottom": 0.885}


# ------------------------------------------------------------------ cut list

@dataclass
class Source:
    name: str
    path: str
    kind: str
    w: int
    h: int
    fps: float = 0.0
    duration: float = 0.0
    prep: str = "none"
    denoise: float = 0.0
    ledger: dict | None = None
    uses: list = field(default_factory=list)   # ledger entries inside a piece built for the film
    matrix: str = ""                           # how the file says its colour is stored, if it does
    full: tuple = ()                           # its whole size, when w and h are only the part being kept
    keep: str = ""                             # ffmpeg crop that leaves that part


@dataclass
class Shot:
    i: int
    d: dict
    src: Source | None
    n: int          # frames on screen
    dis: int        # frames dissolving into the next shot
    f0: int = 0     # first film frame

    def get(self, key, fmt, default=None):
        return self.d.get(f"{key}_{fmt}", self.d.get(key, default))


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def keep_part(src, crop):
    """Use only part of every frame: [left, top, right, bottom] as fractions. For black edges printed into a film."""
    src.full = (src.w, src.h)
    if crop is None:
        return
    if len(crop) != 4 or not (0 <= crop[0] < crop[2] <= 1 and 0 <= crop[1] < crop[3] <= 1):
        sys.exit(f"source {src.name}: crop is [left, top, right, bottom], each from 0 to 1.")
    x, y = int(crop[0] * src.w) // 2 * 2, int(crop[1] * src.h) // 2 * 2
    src.w, src.h = max(2, int(crop[2] * src.w - x) // 2 * 2), max(2, int(crop[3] * src.h - y) // 2 * 2)
    src.keep = f"crop={src.w}:{src.h}:{x}:{y}"


def load(path):
    global _folder
    _folder = base = os.path.dirname(os.path.abspath(path))
    cut = read_json(path)
    fps = float(cut.get("fps", 24))
    led_path = os.path.join(base, cut.get("footage", "footage/ledger.json"))
    ledger = {e["key"]: e for e in read_json(led_path)} if os.path.exists(led_path) else {}
    sources = {}
    for name, s in cut.get("sources", {}).items():
        entry = None
        if "key" in s:
            entry = ledger.get(s["key"])
            if not entry and not os.path.exists(led_path):
                sys.exit(f"No ledger at {led_path}. Keep the cut list in the project folder, beside footage, or say where "
                         "the ledger is with \"footage\".")
            if not entry:
                sys.exit(f"source {name}: key {s['key']} is not in {led_path}")
            p = entry["file"]
            p = p if os.path.isabs(p) else os.path.join(base, p)
        else:
            p = s["file"] if os.path.isabs(s["file"]) else os.path.join(base, s["file"])
        if not os.path.exists(p):
            sys.exit(f"source {name}: {p} does not exist")
        unknown = [k for k in s.get("uses", []) if k not in ledger]
        if unknown:
            sys.exit(f"source {name}: \"uses\" names {', '.join(unknown)}, not in {led_path}")
        uses = [ledger[k] for k in s.get("uses", [])]
        info = probe(p)
        if info["kind"] == "image":
            sources[name] = Source(name, p, "image", info["width"], info["height"], ledger=entry, uses=uses)
        elif info["kind"] == "audio":
            sources[name] = Source(name, p, "audio", 0, 0, 0, info.get("duration", 0), ledger=entry, uses=uses)
        else:
            w, h = info["display"]
            sources[name] = Source(name, p, "video", w, h, info.get("fps", 0), info.get("duration", 0),
                                   s.get("prep", "none"), float(s.get("denoise", 0)), ledger=entry, uses=uses,
                                   matrix=info.get("matrix", ""))
        keep_part(sources[name], s.get("crop"))
    if not cut.get("shots") or not 0 < fps <= 240:
        sys.exit("The cut needs shots and a valid frame rate.")
    shots, f = [], 0
    for i, d in enumerate(cut["shots"]):
        if "black" in d and "src" not in d and d["black"] is not True:   # {"black": 3}, or {"black": true, "dur": 3}
            d = dict(d, dur=d["black"])
        src = sources.get(d.get("src")) if d.get("src") else None
        if d.get("src") and not src:
            sys.exit(f"shot {i + 1}: unknown source {d['src']}")
        if src is not None and src.kind == "audio":
            sys.exit(f"shot {i + 1}: {d['src']} is sound only; use it in the sound section")
        n = int(round(float(d["dur"]) * fps))
        dis = int(round(float(d.get("dissolve", 0)) * fps)) if i < len(cut["shots"]) - 1 else 0
        if n < 1 or dis < 0 or dis + (shots[-1].dis if shots else 0) >= n:
            sys.exit(f"Shot {i+1}: duration must exceed its combined dissolves.")
        if src is None and "black" not in d:
            sys.exit(f"Shot {i+1}: missing source. Use black for an intentional black card.")
        shots.append(Shot(i, d, src, n, dis))
    for i, s in enumerate(shots):
        s.f0 = f
        f += s.n - s.dis
    return cut, fps, sources, shots, base


def colour_in(src):
    """Files that don't say how their colour is stored are read the way players read them:
    BT.709 for high definition. ffmpeg would assume BT.601, which shifts every hue a little."""
    return ["setparams=colorspace=bt709"] if not src.matrix and (src.h >= 720 or src.w >= 1280) else []


# ------------------------------------------------------------------ grading (ffmpeg, at source size)

def grade_vf(name, o):
    o = o or {}
    vf = []
    if name in (None, "none"):
        pass
    elif name == "natural":
        vf.append(f"eq=saturation={o.get('sat', 0.92)}:contrast={o.get('contrast', 1.03)}")
    elif name in ("silver", "cyanotype", "sepia"):
        r, g, b = o.get("mix_rgb") or MIX[o.get("mix", "ir" if name == "silver" else "luma")]
        vf.append(f"colorchannelmixer=rr={r}:rg={g}:rb={b}:gr={r}:gg={g}:gb={b}:br={r}:bg={g}:bb={b}")
        if o.get("negative"):
            vf.append("negate")
        vf.append("curves=all='0/0.03 0.25/0.22 0.5/0.5 0.75/0.79 1/0.97'")
        if name == "cyanotype":
            vf.append("curves=r='0/0.02 0.5/0.20 1/0.82':g='0/0.08 0.5/0.40 1/0.93':b='0/0.22 0.5/0.62 1/0.98'")
        if name == "sepia":
            vf.append("curves=r='0/0.07 0.5/0.58 1/0.98':g='0/0.05 0.5/0.47 1/0.93':b='0/0.035 0.5/0.36 1/0.82'")
    elif name == "dye":
        vf.append(f"eq=saturation={o.get('sat', 0.65)}")
        vf.append("curves=r='0/0.06 0.5/0.60 1/0.985':g='0/0.034 0.5/0.42 1/0.945':b='0/0.046 0.5/0.39 1/0.84'")
    else:
        sys.exit(f"unknown grade {name}: use none, natural, silver, dye, sepia or cyanotype (or grade_opts.vf)")
    if name not in ("silver", "cyanotype", "sepia") and o.get("negative"):
        vf.append("negate")
    eq = []
    if "gamma" in o:
        eq.append(f"gamma={o['gamma']}")
    if "contrast" in o and name != "natural":
        eq.append(f"contrast={o['contrast']}")
    if "brightness" in o:
        eq.append(f"brightness={o['brightness']}")
    if eq:
        vf.append("eq=" + ":".join(eq))
    if o.get("vf"):
        vf.append(o["vf"])
    return vf


def levels_lut(lo, hi, gamma=1.0, out=(0, 1)):
    x = np.arange(256, dtype=np.float32) / 255.0
    y = np.clip((x - lo) / max(hi - lo, 1e-3), 0, 1) ** gamma
    y = out[0] + (out[1] - out[0]) * y
    return np.clip(y * 255 + 0.5, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ reading a shot's frames

class Reader:
    """Yields the graded source frames of one shot, at film rate, from local frame `start`."""

    def __init__(self, shot: Shot, fps: float, look: dict):
        self.s, self.fps, self.k = shot, fps, 0
        d = shot.d
        self.still = None
        self.proc = None
        self.last = None
        src = shot.src
        gname = d.get("grade", look.get("grade", "none"))
        gopts = dict(look.get("grade_opts", {}), **d.get("grade_opts", {}))
        vf_grade = grade_vf(gname, gopts)
        speed = float(d.get("speed", 1.0))
        if src is None:
            self.still = np.zeros((16, 16, 3), np.uint8)
            self.sw, self.sh = 16, 9
        elif src.kind == "image" or speed == 0:
            self.still = self._grab_still(src, d, vf_grade)
            self.sh, self.sw = self.still.shape[:2]
        else:
            self.sw, self.sh = src.w, src.h
            tin = float(d.get("in", 0))
            n_total = shot.n
            pre = 0.6 if src.prep in ("ivtc", "decimate") else 0.0
            ss = max(0.0, tin - pre)
            pre = tin - ss
            chain = colour_in(src)
            if PREP.get(src.prep):
                chain.append(PREP[src.prep])
            chain.append(f"scale={src.full[0]}:{src.full[1]}:flags=lanczos,setsar=1")
            if src.keep:
                chain.append(src.keep)
            if src.denoise:
                dn = src.denoise
                chain.append(f"hqdn3d={dn}:{dn}:{dn * 2.5}:{dn * 2.5}")
            chain.append(f"trim=start={pre:.4f},setpts=PTS-STARTPTS")
            if d.get("reverse"):
                chain.append(f"trim=duration={n_total / fps * speed:.6f},reverse,setpts=PTS-STARTPTS")
            chain.append(f"setpts=PTS/{speed}")
            blend = d.get("blend", speed < 0.999)
            if blend and speed < 0.999:
                chain.append(f"minterpolate=fps={fps}:mi_mode=blend")
            else:
                chain.append(f"fps={fps}")
            chain += vf_grade
            cmd = ["ffmpeg", "-v", "error", "-ss", f"{ss:.4f}", "-i", src.path, "-t", f"{n_total / fps + 1:.3f}",
                   "-an", "-vf", ",".join(chain), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=10 ** 7)
            self.fsize = self.sw * self.sh * 3
        self.lut = self._levels(d, look, gopts)

    def _grab_still(self, src, d, vf_grade):
        if src.kind == "image":
            cmd = ["ffmpeg", "-v", "error", "-i", src.path]
            pre = [src.keep] if src.keep else []
        else:
            cmd = ["ffmpeg", "-v", "error", "-ss", f"{float(d.get('in', 0)):.3f}", "-i", src.path]
            pre = colour_in(src) + ([PREP[src.prep]] if PREP.get(src.prep) else [])
            pre.append(f"scale={src.full[0]}:{src.full[1]}:flags=lanczos,setsar=1" + ("," + src.keep if src.keep else ""))
        chain = pre + vf_grade + ["format=bgr24"]
        out = subprocess.run(cmd + ["-frames:v", "1", "-vf", ",".join(chain), "-f", "image2pipe", "-vcodec", "png", "-"],
                             capture_output=True).stdout
        img = cv2.imdecode(np.frombuffer(out, np.uint8), cv2.IMREAD_COLOR) if out else None
        if img is None:
            sys.exit(f"{src.name}: no picture at {float(d.get('in', 0)):.2f}s" +
                     (f" (it runs {src.duration:.2f}s)." if src.kind == "video" else f": {src.path} can't be read."))
        big = max(img.shape[:2])
        if big > 5760:  # a 50-megapixel scan: keep 3x headroom over 1080p-4K framing, drop the rest once
            f = 5760 / big
            img = cv2.resize(img, (int(img.shape[1] * f), int(img.shape[0] * f)), interpolation=cv2.INTER_AREA)
        return img

    def _levels(self, d, look, gopts):
        lv = d.get("levels", look.get("levels"))
        if lv in (None, False):
            return None
        out = self.s.d.get("levels_out", look.get("levels_out", (0, 1)))
        if lv == "auto":
            samples = []
            if self.still is not None:
                samples = [self.still]
            else:
                # sample the decoded frames at three points of the shot without disturbing the stream
                tin, sp = float(self.s.d.get("in", 0)), float(self.s.d.get("speed", 1.0))
                for frac in (0.15, 0.5, 0.85):
                    t = tin + frac * self.s.n / self.fps * sp
                    img = self._grab_still(self.s.src, dict(self.s.d, **{"in": t}),
                                           grade_vf(self.s.d.get("grade", look.get("grade", "none")), gopts))
                    samples.append(img)
            Y = np.concatenate([cv2.cvtColor(x, cv2.COLOR_BGR2GRAY).ravel() for x in samples])
            lo, hi = np.percentile(Y, [0.5, 99.7]) / 255.0
            return levels_lut(float(lo), float(hi), out=out)
        lo, hi = lv[0], lv[1]
        g = lv[2] if len(lv) > 2 else 1.0
        return levels_lut(lo, hi, g, out)

    def _read_raw(self):
        b = self.proc.stdout.read(self.fsize)
        if len(b) < self.fsize:
            return None
        return np.frombuffer(b, np.uint8).reshape(self.sh, self.sw, 3)

    def next(self):
        if self.still is not None:
            img = self.still
        else:
            img = self._read_raw()
            if img is None:
                if self.last is None:
                    sys.exit(f"shot {self.s.i + 1}: no frames came out of {self.s.src.path} at in={self.s.d.get('in')}")
                img = self.last  # source ran out: hold the last frame (plan warns about this)
            self.last = img
        self.k += 1
        return cv2.LUT(img, self.lut) if self.lut is not None else img

    def close(self):
        if self.proc:
            self.proc.stdout.close()
            self.proc.kill()
            self.proc.wait()


# ------------------------------------------------------------------ geometry, bars, text

def ease(p, kind):
    p = min(max(p, 0.0), 1.0)
    if kind == "linear":
        return p
    if kind == "in":
        return p * p
    if kind == "out":
        return 1 - (1 - p) ** 2
    return p * p * (3 - 2 * p)  # inout


def crop_rect(sw, sh, aspect, cx, cy, z):
    if sw / sh > aspect:
        h = sh
        w = sh * aspect
    else:
        w = sw
        h = sw / aspect
    w, h = w / z, h / z
    # zoomed in, the view stays inside the picture; zoomed out past an edge, the picture stays inside the view
    x = min(max(cx * sw - w / 2, min(0, sw - w)), max(0, sw - w))
    y = min(max(cy * sh - h / 2, min(0, sh - h)), max(0, sh - h))
    return x, y, w, h


def framing(value, sw, sh, aspect):
    """"whole" is the zoom that shows all of a picture, whatever its shape."""
    return [0.5, 0.5, min(sw / sh / aspect, aspect * sh / sw)] if value == "whole" else value


def place(img, W, H, box, dx=0.0, dy=0.0):
    sh, sw = img.shape[:2]
    x, y, w, h = crop_rect(sw, sh, W / H, *box)
    s = W / w

    def sample(im):
        fx, fy = sw / im.shape[1], sh / im.shape[0]
        M = np.float32([[s * fx, 0, ((fx - 1) / 2 - x) * s + dx], [0, s * fy, ((fy - 1) / 2 - y) * s + dy]])
        return cv2.warpAffine(im, M, (W, H), flags=cv2.INTER_CUBIC if s > 1 else cv2.INTER_LINEAR,
                              borderMode=cv2.BORDER_REFLECT)

    # shown much smaller than it is, a picture is halved first, or fine lines shimmer as it moves;
    # blending neighbouring halvings keeps a zoom from stepping between them
    small = max(0.0, math.log2(1 / s) - 0.4)
    for _ in range(int(small)):
        img = cv2.resize(img, (max(img.shape[1] // 2, 1), max(img.shape[0] // 2, 1)), interpolation=cv2.INTER_AREA)
    out = sample(img)
    if small % 1 > 0.01:
        half = cv2.resize(img, (max(img.shape[1] // 2, 1), max(img.shape[0] // 2, 1)), interpolation=cv2.INTER_AREA)
        out = cv2.addWeighted(out, 1 - small % 1, sample(half), small % 1, 0)

    # black beyond the picture's edges, with a soft last pixel so a moving edge doesn't jump
    for size, at, seen, shift, axis in ((sw, x, w, dx, 1), (sh, y, h, dy, 0)):
        if seen > size + 0.01:
            i = np.arange(out.shape[axis])
            cover = np.clip(np.minimum(i + 0.5, (size - 0.5 - at) * s + shift)
                            - np.maximum(i - 0.5, (-0.5 - at) * s + shift), 0, 1)
            out = (out * (cover[None, :, None] if axis else cover[:, None, None]) + 0.5).astype(np.uint8)
    return out


def bars_mask(frame, aspect):
    if not aspect:
        return frame
    H, W = frame.shape[:2]
    if aspect > W / H:
        vis = W / aspect
        b = (H - vis) / 2
        top, bot = int(math.floor(b)), int(math.ceil(H - b))
        frame[:top] = 0
        frame[bot:] = 0
        # soft edge on the boundary row, so the bar edge doesn't stair-step while it moves
        f = b - top
        if 0 < top < H and f > 0:
            frame[top] = (frame[top] * (1 - f)).astype(np.uint8)
            frame[bot - 1] = (frame[bot - 1] * (1 - f)).astype(np.uint8)
    elif aspect < W / H:
        vis = H * aspect
        b = int(round((W - vis) / 2))
        frame[:, :b] = 0
        frame[:, W - b:] = 0
    return frame


ALIGN = {"left": 0.0, "center": 0.5, "right": 1.0}
_folder = "."      # the cut list's folder: font files are named from there, like every other path in it
_text_cache = {}


def text_items(d):
    for key, items in d.items():
        if key == "text" or key.startswith("text_"):
            yield from items or []


def face_for(item, look):
    return fonts.resolve(item.get("font", look.get("font")), item.get("weight", look.get("weight")), _folder)


def typefaces(cut):
    """Every face the cut asks for. Called before rendering, so a missing one stops there and not halfway."""
    found = set()
    for d in cut["shots"]:
        for it in text_items(d):
            if it.get("align", "center") not in ALIGN:
                sys.exit(f"Text align is left, center or right, not {it['align']!r}.")
            pos = it.get("pos", "lower")
            if not (isinstance(pos, list) and len(pos) == 2) and pos not in POS:
                sys.exit(f"Text pos is {', '.join(POS)} or [x, y], not {pos!r}.")
            face = face_for(it, cut.get("look", {}))
            fonts.check(face, it["say"])
            found.add(face)
    return found


def text_mask(say, size, face, tracking, leading, align):
    from PIL import Image, ImageDraw
    key = (say, size, face, tracking, leading, align)
    if key in _text_cache:
        return _text_cache[key]
    f = fonts.load(face, size)
    lines = say.split("\n")
    asc, desc = f.getmetrics()
    lh = int(round((asc + desc) * leading))

    def width(line):
        return int(sum(f.getlength(c) for c in line) + tracking * size * max(len(line) - 1, 0)) if tracking else int(f.getlength(line))
    # slanted letters and swashes reach past their own width, and tight leading past the last line
    over = 0
    for j, line in enumerate(lines):
        x0, y0, x1, y1 = f.getbbox(line or " ")
        over = max(over, -x0, x1 - f.getlength(line), -y0, j * lh + y1 - lh * len(lines))
    pad = 4 + math.ceil(over)
    widest = max(width(l) for l in lines)
    Wm, Hm = widest + 2 * pad, lh * len(lines) + 2 * pad
    im = Image.new("L", (Wm, Hm), 0)
    dr = ImageDraw.Draw(im)
    for j, line in enumerate(lines):
        x = pad + (widest - width(line)) * ALIGN[align]
        y = pad + j * lh
        if tracking:
            for c in line:
                dr.text((x, y), c, font=f, fill=255)
                x += f.getlength(c) + tracking * size
        else:
            dr.text((x, y), line, font=f, fill=255)
    a = np.asarray(im, np.float32) / 255.0
    _text_cache[key] = (a, pad)
    return _text_cache[key]


def shade(frame, a, x0, y0, size, strength):
    """Darken a soft halo around the letters so a light line reads over light or busy picture."""
    H, W = frame.shape[:2]
    r = max(4, int(size * 0.8))
    m = np.pad(a.astype(np.float32), r)
    k = max(3, int(size * 0.14) * 2 + 1)
    m = cv2.dilate(m, np.ones((k, k), np.uint8))
    m = cv2.GaussianBlur(m, (0, 0), max(1.0, size * 0.32))
    m = np.clip(m * 1.8, 0, 1) * strength
    X0, Y0 = x0 - r, y0 - r
    xs, ys, xe, ye = max(0, X0), max(0, Y0), min(W, X0 + m.shape[1]), min(H, Y0 + m.shape[0])
    if xe <= xs or ye <= ys:
        return
    sub = m[ys - Y0:ye - Y0, xs - X0:xe - X0][..., None]
    frame[ys:ye, xs:xe] = (frame[ys:ye, xs:xe].astype(np.float32) * (1 - sub)).astype(np.uint8)


def set_words(it, look, W, H):
    """The words as a mask, where its corner goes, and the size of the type in pixels."""
    size = int(round(H * float(it.get("size", 0.045)) if it.get("size", 0.045) < 1 else it["size"]))
    align = it.get("align", "center")
    mask, pad = text_mask(it["say"], size, face_for(it, look), float(it.get("tracking", 0)),
                          float(it.get("leading", 1.22)), align)
    pos = it.get("pos", "lower")
    # a named height keeps aligned text off the edge; with [x, y], x is where the text's own edge sits
    cx, cy = pos if isinstance(pos, list) else (0.07 + 0.86 * ALIGN[align], POS[pos])
    h, w = mask.shape
    return mask, pad, int(round(cx * W - pad - (w - 2 * pad) * ALIGN[align])), int(round(cy * H - h / 2)), size


def draw_text(frame, t_local, items, look):
    H, W = frame.shape[:2]
    for it in items or []:
        at, dur = float(it.get("at", 0)), float(it.get("dur", 3))
        fade = float(it.get("fade", 0.5))
        if not (at <= t_local < at + dur):
            continue
        u = t_local - at
        alpha = min(1.0, u / fade if fade else 1.0, (dur - u) / fade if fade else 1.0)
        a, _, x0, y0, size = set_words(it, look, W, H)
        h, w = a.shape
        xs, ys, xe, ye = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
        if xe <= xs or ye <= ys:
            continue
        sh = float(it.get("shadow", look.get("text_shadow", 0.0)))
        if sh > 0:
            shade(frame, a, x0, y0, size, sh * alpha)
        sub = a[ys - y0:ye - y0, xs - x0:xe - x0][..., None] * alpha
        col = np.array(it.get("color", [232, 232, 228]), np.float32)[::-1]  # given as RGB
        roi = frame[ys:ye, xs:xe].astype(np.float32)
        frame[ys:ye, xs:xe] = (roi * (1 - sub) + col * sub).astype(np.uint8)
    return frame


def smooth_noise(f, seed, rate=0.35):
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, 2 * np.pi, 4)
    fr = rng.uniform(0.6, 1.6, 4) * rate
    return float(np.sum(np.sin(f * fr + ph)) / 2.0)


def compose(shot: Shot, reader: Reader, fmt, W, H, fps, look, k, film_f):
    """Local frame k of a shot, finished except for any grain, glow and vignette."""
    d = shot.d
    img = reader.next()
    p = ease(k / max(shot.n - 1, 1), shot.get("ease", fmt, "inout"))
    fr = framing(shot.get("frame", fmt, look.get("frame", [0.5, 0.5, 1.0])), img.shape[1], img.shape[0], W / H)
    to = framing(shot.get("to", fmt, None), img.shape[1], img.shape[0], W / H)
    if to is None and shot.src is not None and (shot.src.kind == "image" or float(d.get("speed", 1)) == 0):
        to = [fr[0], fr[1], fr[2] * float(look.get("still_push", 1))]
    box = [a + (b - a) * p for a, b in zip(fr, to)] if to else fr
    weave = float(look.get("weave", 0))
    dx = weave * smooth_noise(film_f, 11) if weave else 0.0
    dy = weave * smooth_noise(film_f, 23) if weave else 0.0
    out = place(img, W, H, box, dx, dy) if shot.src is not None else np.zeros((H, W, 3), np.uint8)
    t = k / fps
    gain = 1.0
    fi, fo = float(d.get("fade_in", 0)), float(d.get("fade_out", 0))
    if fi and t < fi:
        gain *= ease(t / fi, "inout")
    dur = shot.n / fps
    if fo and t > dur - fo:
        gain *= ease((dur - t) / fo, "inout")
    fl = float(look.get("flicker", 0))
    if fl:
        gain *= 1.0 + fl * smooth_noise(film_f, 37, 1.7)
    if abs(gain - 1.0) > 1e-3:
        out = cv2.convertScaleAbs(out, alpha=gain)
    b0 = shot.get("bars", fmt, look.get(f"bars_{fmt}", look.get("bars")))
    b1 = shot.get("bars_to", fmt, None)
    if f"bars_to_{fmt}" in d or "bars_to" in d:   # null is meaningful: open to the full frame
        full = W / H
        a0 = b0 or full
        a1 = b1 or full
        w0, w1 = d.get("bars_when", [0.0, 1.0])
        pb = ease((k / max(shot.n - 1, 1) - w0) / max(w1 - w0, 1e-6), "inout")
        aspect = a0 + (a1 - a0) * pb
    else:
        aspect = b0
    out = bars_mask(out, aspect)
    return draw_text(out, t, shot.get("text", fmt, []), look)


def mix(a, b, alpha):
    return cv2.addWeighted(a, 1 - alpha, b, alpha, 0)


# ------------------------------------------------------------------ encoding

def look_vf(look, W, H):
    """The finishing chain on the whole frame: glow (in RGB), then luma-only grain and vignette."""
    glow = float(look.get("glow", 0))
    g = float(look.get("grain", 0))
    v = float(look.get("vignette", 0))
    parts = ["scale=out_color_matrix=bt709:out_range=tv", "format=yuv420p"]
    if g > 0:
        parts.append(f"noise=c0s={g * 14:.1f}:c0f=t")
    if v > 0:
        parts.append(f"vignette=angle={0.15 + 0.55 * v:.3f}")
    parts.append("setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709")
    if glow > 0:
        sigma = max(4, W / 160)
        return ("format=gbrp,split[a][b];[b]curves=all='0/0 0.72/0 1/1',gblur=sigma=%.1f,colorchannelmixer=rr=1:gg=0.62:bb=0.38[h];"
                "[a][h]blend=all_mode=screen:all_opacity=%.2f,%s" % (sigma, min(glow, 1.0), ",".join(parts)))
    return ",".join(parts)


def encoder(out_path, W, H, fps, look, crf, maxrate):
    vf = look_vf(look, W, H)
    flag = "-filter_complex" if ";" in vf else "-vf"
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", flag, vf, "-c:v", "libx264", "-preset", look.get("preset", "veryfast"), "-crf", str(crf),
           "-maxrate", maxrate, "-bufsize", f"{int(float(maxrate.rstrip('M')) * 2)}M",
           "-profile:v", "high", "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-colorspace", "bt709", "-color_range", "tv", "-r", str(fps), "-an", out_path]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, bufsize=10 ** 7)


# ------------------------------------------------------------------ commands

def fmt_size(cut, fmt):
    sizes = cut.get("formats", {"wide": [1920, 1080]})
    if fmt not in sizes:
        sys.exit(f"format {fmt} is not in the cut list's formats: {list(sizes)}")
    return sizes[fmt]


def begun_before_beta_6(cut, base):
    """A film with cuts from an older version counted on a look that is no longer added."""
    missing = {k: v for k, v in BEFORE_BETA_6.items() if k not in cut.get("look", {})}
    if not missing or cut.get("made_with"):
        return None
    for path in glob.glob(os.path.join(glob.escape(base), "exports", "*", "timeline.json")):
        try:
            with open(path, encoding="utf-8") as f:
                older = "made_with" not in json.load(f)
        except (OSError, ValueError):
            continue
        if older:
            return ("earlier cuts of this film were made when the tool added its own grade, grain, dark corners and "
                    f"a slow push on stills, and softened levels. It adds nothing now. To match them, put {json.dumps(missing)[1:-1]} in \"look\"")
    return None


def cmd_plan(cut, fps, sources, shots, base):
    old = begun_before_beta_6(cut, base)
    typefaces(cut)
    total = shots[-1].f0 + shots[-1].n
    print(f"{cut.get('title', 'untitled')}: {len(shots)} shots, {total / fps:.2f}s at {fps:g} fps; formats {list(cut.get('formats', {'wide': 0}))}")
    warn = [old] if old else []
    for s in shots:
        d = s.d
        sp = float(d.get("speed", 1))
        name = d.get("name", "")
        if s.src is None:
            what = "black"
        elif s.src.kind == "image":
            what = f"{s.src.name} (still)"
        else:
            tin = float(d.get("in", 0))
            span = s.n / fps * sp
            what = f"{s.src.name} {tin:.2f}→{tin + span:.2f} ×{sp:g}"
            if tin + span > s.src.duration + 0.05:
                warn.append(f"shot {s.i + 1}: needs the source to {tin + span:.2f}s but it ends at {s.src.duration:.2f}s (last frame will hold)")
        dis = f" ⤳{s.dis / fps:.2f}" if s.dis else ""
        print(f"{s.i + 1:>3}. {s.f0 / fps:7.2f}–{(s.f0 + s.n) / fps:7.2f}  {what:<38}{dis}  {name}")
        if s.dis and (s.dis >= s.n or (s.i + 1 < len(shots) and s.dis >= shots[s.i + 1].n)):
            warn.append(f"shot {s.i + 1}: the dissolve is as long as a shot it joins")
        for t in d.get("text", []) or []:
            words = len(t["say"].split())
            need = 1.2 + 0.3 * words
            if float(t.get("dur", 3)) < need:
                said = t["say"].replace("\n", " ")[:30]
                warn.append(f"shot {s.i + 1}: \"{said}\" is on for {t.get('dur', 3)}s; {words} words read in about {need:.1f}s (fine if it is meant to flash by)")
    for fmt, (W, H) in cut.get("formats", {"wide": [1920, 1080]}).items():
        for s in shots:
            for t in s.get("text", fmt, []) or []:
                mask, pad, x, y, _ = set_words(t, cut.get("look", {}), W, H)
                if min(x, y) + pad < 0 or x + mask.shape[1] - pad > W or y + mask.shape[0] - pad > H:
                    said = t["say"].replace("\n", " ")[:30]
                    warn.append(f"shot {s.i + 1}: \"{said}\" runs off the {fmt} screen. Break it with \\n or set it smaller, "
                                "if you didn't mean it to")
    for src in sources.values():
        if src.ledger is None and not cut["sources"][src.name].get("made"):
            warn.append(f"source {src.name} is a bare file, not from the ledger: check.py rights will flag it")
    target = cut.get("length")
    if target and abs(total / fps - float(target)) > 0.5:
        warn.append(f"the film runs {total / fps:.2f}s and \"length\" asks for {target}s (dissolves overlap, so they shorten it)")
    for w in warn:
        print("  ! " + w)


def render_segment(shots, i, fmt, W, H, fps, look, path, crf, maxrate):
    s = shots[i]
    start = shots[i - 1].dis if i > 0 else 0
    nxt = shots[i + 1] if s.dis and i + 1 < len(shots) else None
    ra = Reader(s, fps, look)
    for _ in range(start):  # these frames were drawn in the previous file, inside its dissolve
        ra.next()
    rb = Reader(nxt, fps, look) if nxt else None
    enc = encoder(path + ".tmp.mp4", W, H, fps, look, crf, maxrate)
    try:
        for k in range(start, s.n):
            film_f = s.f0 + k
            fa = compose(s, ra, fmt, W, H, fps, look, k, film_f)
            if rb is not None and k >= s.n - s.dis:
                j = k - (s.n - s.dis)
                fb = compose(nxt, rb, fmt, W, H, fps, look, j, film_f)
                fa = mix(fa, fb, ease((j + 1) / (s.dis + 1), "inout"))
            enc.stdin.write(fa.tobytes())
        enc.stdin.close()
        if enc.wait() != 0:
            sys.exit(f"encoder failed on shot {i + 1}")
    finally:
        ra.close()
        if rb:
            rb.close()
    os.replace(path + ".tmp.mp4", path)


def cmd_render(cut, fps, sources, shots, base, fmt, only, crf, maxrate, outdir):
    W, H = fmt_size(cut, fmt)
    typefaces(cut)
    look = dict(cut.get("look", {}))
    outdir = outdir or os.path.join(base, "render", fmt)
    os.makedirs(outdir, exist_ok=True)
    want = set(only) if only else set(range(1, len(shots) + 1))
    files = []
    for s in shots:
        p = os.path.join(outdir, f"{s.i + 1:03d}.mp4")
        files.append(p)
        if (s.i + 1) in want or not os.path.exists(p):
            print(f"shot {s.i + 1}/{len(shots)}  {s.d.get('name', '')}", flush=True)
            render_segment(shots, s.i, fmt, W, H, fps, look, p, crf, maxrate)
    lst = os.path.join(outdir, "join.txt")
    with open(lst, "w") as f:
        for p in files:
            f.write("file '" + os.path.basename(p) + "'\n")
    pic = os.path.join(base, f"picture_{fmt}.mp4")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                        "-movflags", "+faststart", pic + ".tmp.mp4"])
    if r.returncode:
        sys.exit("joining the shot files failed")
    os.replace(pic + ".tmp.mp4", pic)
    total = shots[-1].f0 + shots[-1].n
    print(f"{pic}: {total / fps:.2f}s, {W}x{H}")


def cmd_frames(cut, fps, sources, shots, base, fmt, times, outdir):
    W, H = fmt_size(cut, fmt)
    typefaces(cut)
    look = dict(cut.get("look", {}))
    outdir = outdir or os.path.join(base, "frames", fmt)
    os.makedirs(outdir, exist_ok=True)
    for t in times:
        f = int(round(t * fps))
        covering = [s for s in shots if s.f0 <= f < s.f0 + s.n]
        if not covering:
            print(f"{t}: past the end")
            continue
        layers = []
        for s in covering:
            k = f - s.f0
            d = dict(s.d)
            sp = float(d.get("speed", 1))
            if s.src is not None and s.src.kind == "video" and sp != 0:
                # decode just this frame: move the in point instead of reading up to it
                d = dict(d, **{"in": float(d.get("in", 0)) + (k / fps) * sp if not d.get("reverse") else float(d.get("in", 0)) + (s.n - k) / fps * sp})
            single = Shot(s.i, d, s.src, s.n, s.dis, s.f0)
            r = Reader(single, fps, look)
            r.next = (lambda rr=r, img=None: _first_frame(rr))  # noqa: E731
            layers.append((s, compose(single, r, fmt, W, H, fps, look, k, f)))
            r.close()
        img = layers[0][1]
        if len(layers) == 2:
            s0 = layers[0][0]
            j = f - (s0.f0 + s0.n - s0.dis)
            img = mix(img, layers[1][1], ease((j + 1) / (s0.dis + 1), "inout"))
        # run the same encoder look on the still so grain, glow and vignette show; a JPEG stores colour its own way
        vf = look_vf(look, W, H) + (",scale=in_color_matrix=bt709:in_range=tv:out_color_matrix=bt601:out_range=pc,"
                                    "format=yuvj420p")
        flag = "-filter_complex" if ";" in vf else "-vf"
        p = os.path.join(outdir, f"{fmt}_{t:07.2f}.jpg")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-i", "-",
                        flag, vf, "-frames:v", "1", "-q:v", "2", p], input=img.tobytes())
        print(p)


def _first_frame(r):
    if r.still is not None:
        img = r.still
    else:
        img = r._read_raw()
        if img is None:
            sys.exit(f"no frame at shot {r.s.i + 1}'s in point {r.s.d.get('in')}")
    return cv2.LUT(img, r.lut) if r.lut is not None else img


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("plan", "frames", "render"))
    ap.add_argument("cut")
    ap.add_argument("--format", default="wide", help="one of the cut list's formats")
    ap.add_argument("--at", nargs="*", type=float, default=[], help="for frames: seconds into the film, several if you like")
    ap.add_argument("--only", default="", help="shot numbers to re-render, e.g. 3,4 (others are reused if present)")
    ap.add_argument("--crf", type=int, default=17)
    ap.add_argument("--maxrate", default="20M")
    ap.add_argument("--out", default=None, help="folder to write to, instead of frames/FORMAT or render/FORMAT beside the cut list")
    a = ap.parse_args()
    cut, fps, sources, shots, base = load(a.cut)
    if a.cmd == "plan":
        cmd_plan(cut, fps, sources, shots, base)
    elif a.cmd == "frames":
        cmd_frames(cut, fps, sources, shots, base, a.format, a.at, a.out)
    else:
        only = [int(x) for x in a.only.split(",") if x.strip()]
        cmd_render(cut, fps, sources, shots, base, a.format, only, a.crf, a.maxrate, a.out)


if __name__ == "__main__":
    main()
