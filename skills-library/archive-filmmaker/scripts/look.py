#!/usr/bin/env python3
"""Look at footage before choosing it.

  python3 look.py probe FILE                     size, rate, length, interlacing; suggests a prep
  python3 look.py sheet FILE --from 0 --to 120 --every 2 --out sheet.jpg
  python3 look.py scenes FILE [--threshold 0.3] [--from 0 --to 600] --out shots.jpg
  python3 look.py frames FILE 12.5 40 61.2 --out stills/      full-size frames

Contact sheets label each tile with its source time, so in/out points can be read straight off
them. Open the JPEG and look: titles, burned-in text, logos, damage and faces show up here.
"""
import argparse
import json
import os
import re
import subprocess
import sys

import cv2
import numpy as np

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp", ".jp2")


def probe(path):
    if path.lower().endswith(IMAGE_EXT):
        im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if im is None:
            sys.exit(f"cannot read image {path}")
        return {"kind": "image", "width": im.shape[1], "height": im.shape[0]}
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                         capture_output=True, text=True)
    j = json.loads(out.stdout or "{}")
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), None)
    info = {"kind": "video" if v else "audio", "duration": float(j.get("format", {}).get("duration", 0) or 0)}
    if v:
        num, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "0/1").split("/")
        sar = v.get("sample_aspect_ratio", "1:1")
        sn, sd = (sar.split(":") + ["1"])[:2] if sar not in ("0:1", "N/A") else ("1", "1")
        info.update(width=int(v["width"]), height=int(v["height"]), fps=round(int(num) / max(int(den), 1), 3),
                    sar=f"{sn}:{sd}", codec=v.get("codec_name"), field_order=v.get("field_order", "unknown"),
                    matrix=v.get("color_space", ""))
        w = int(v["width"]) * int(sn) / max(int(sd), 1)
        info["display"] = [int(round(w / 2) * 2), int(v["height"])]
    if a:
        info["audio"] = {"codec": a.get("codec_name"), "channels": a.get("channels"), "rate": a.get("sample_rate")}
    return info


def idet(path, at, secs=20):
    r = subprocess.run(["ffmpeg", "-v", "info", "-hide_banner", "-ss", str(at), "-t", str(secs), "-i", path,
                        "-an", "-vf", "idet", "-f", "null", "-"], capture_output=True, text=True)
    m = re.findall(r"Multi frame detection: TFF:\s*(\d+)\s*BFF:\s*(\d+)\s*Progressive:\s*(\d+)\s*Undetermined:\s*(\d+)", r.stderr)
    if not m:
        return None
    tff, bff, prog, und = map(int, m[-1])
    return {"tff": tff, "bff": bff, "progressive": prog, "undetermined": und}


def suggest_prep(info, det):
    if info.get("kind") != "video":
        return "none"
    fps = info.get("fps", 0)
    inter = det and (det["tff"] + det["bff"]) > 0.25 * max(1, sum(det.values()))
    if abs(fps - 29.97) < 0.05 and inter:
        return "ivtc (if it was shot on film: an old educational or government film) or deinterlace (if shot on video)"
    if abs(fps - 29.97) < 0.05:
        return "decimate (film transferred at 29.97 with repeated frames), or none if motion looks smooth"
    if inter:
        return "deinterlace"
    return "none"


def frame_at(src, t, w=None):
    vf = "scale='trunc(iw*sar/2)*2':ih,setsar=1"
    if w:
        vf += f",scale={w}:-2:flags=lanczos"
    seek = [] if str(src).lower().endswith(IMAGE_EXT) else ["-ss", f"{t:.3f}"]
    out = subprocess.run(["ffmpeg", "-v", "error", *seek, "-i", src, "-frames:v", "1", "-vf", vf,
                          "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
    return cv2.imdecode(np.frombuffer(out, np.uint8), cv2.IMREAD_COLOR) if out else None


def label(img, t):
    m, s = divmod(t, 60)
    txt = f"{int(m)}:{s:05.2f}"
    cv2.putText(img, txt, (5, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, txt, (5, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1, cv2.LINE_AA)
    return img


def grid(tiles, cols):
    h = max(x.shape[0] for x in tiles)
    w = max(x.shape[1] for x in tiles)
    tiles = [cv2.copyMakeBorder(x, 0, h - x.shape[0], 0, w - x.shape[1], cv2.BORDER_CONSTANT) for x in tiles]
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    return np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)])


def scenes(path, thr, t0, t1):
    args = ["ffmpeg", "-v", "info", "-hide_banner", "-ss", str(t0)]
    if t1:
        args += ["-t", str(t1 - t0)]
    # PTS-STARTPTS: files whose streams start late (MPEG-PS from the Internet Archive often start at
    # 0.4-0.6 s) otherwise report every cut that much late, against the seek times the cut list uses
    args += ["-i", path, "-an", "-vf", f"scale=320:-2,setpts=PTS-STARTPTS,select='gt(scene,{thr})',showinfo",
             "-f", "null", "-"]
    r = subprocess.run(args, capture_output=True, text=True)
    cuts = [t0 + float(x) for x in re.findall(r"pts_time:([\d.]+)", r.stderr)]
    return cuts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("probe"); p.add_argument("file")
    s = sub.add_parser("sheet"); s.add_argument("file")
    s.add_argument("--from", dest="t0", type=float, default=0); s.add_argument("--to", dest="t1", type=float)
    s.add_argument("--every", type=float, default=2.0); s.add_argument("--cols", type=int, default=6)
    s.add_argument("--width", type=int, default=320); s.add_argument("--out", default="sheet.jpg")
    c = sub.add_parser("scenes"); c.add_argument("file")
    c.add_argument("--threshold", type=float, default=0.3)
    c.add_argument("--from", dest="t0", type=float, default=0); c.add_argument("--to", dest="t1", type=float)
    c.add_argument("--cols", type=int, default=6); c.add_argument("--out", default="shots.jpg")
    f = sub.add_parser("frames"); f.add_argument("file"); f.add_argument("times", nargs="+", type=float)
    f.add_argument("--out", default="stills")
    a = ap.parse_args()

    if a.cmd == "probe":
        info = probe(a.file)
        if info.get("kind") == "video":
            det = idet(a.file, max(0.0, info["duration"] / 3), 20)
            info["idet"] = det
            info["suggested_prep"] = suggest_prep(info, det)
        print(json.dumps(info, indent=1))
    elif a.cmd == "sheet":
        info = probe(a.file)
        t1 = a.t1 if a.t1 is not None else info.get("duration", 0)
        tiles, t = [], a.t0
        while t <= t1 + 1e-6:
            fr = frame_at(a.file, t, a.width)
            if fr is not None:
                tiles.append(label(fr, t))
            t += a.every
        if not tiles:
            sys.exit("no frames decoded")
        cv2.imwrite(a.out, grid(tiles, a.cols), [cv2.IMWRITE_JPEG_QUALITY, 85])
        print(f"{a.out}: {len(tiles)} frames, {a.t0:.1f}–{t1:.1f}s every {a.every}s")
    elif a.cmd == "scenes":
        cuts = scenes(a.file, a.threshold, a.t0, a.t1)
        starts = [a.t0] + cuts
        info = probe(a.file)
        end = a.t1 or info.get("duration", 0)
        shots = [(s, (starts[i + 1] if i + 1 < len(starts) else end)) for i, s in enumerate(starts)]
        for i, (s0, s1) in enumerate(shots, 1):
            print(f"{i:>3}. {s0:8.2f} – {s1:8.2f}  ({s1 - s0:5.2f}s)")
        tiles = []
        for s0, s1 in shots[:120]:
            fr = frame_at(a.file, min(s0 + 0.25, max(s0, s1 - 0.05)), 240)
            if fr is not None:
                tiles.append(label(fr, s0))
        if tiles:
            cv2.imwrite(a.out, grid(tiles, a.cols), [cv2.IMWRITE_JPEG_QUALITY, 85])
            print(f"{a.out}: first frame of each of {len(tiles)} shots")
    elif a.cmd == "frames":
        os.makedirs(a.out, exist_ok=True)
        base = os.path.splitext(os.path.basename(a.file))[0]
        for t in a.times:
            fr = frame_at(a.file, t)
            if fr is not None:
                p = os.path.join(a.out, f"{base}_{t:08.3f}.jpg")
                cv2.imwrite(p, fr, [cv2.IMWRITE_JPEG_QUALITY, 92])
                print(p)


if __name__ == "__main__":
    main()
