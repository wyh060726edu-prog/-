#!/usr/bin/env python3
"""build.py - render a short film from a plan.json (video clips + still images + music). Python stdlib + ffmpeg.

  python3 build.py plan.json            # renders segments, music, final mp4 and clips.csv next to the output
  python3 build.py plan.json --force    # re-encode every segment (otherwise cached segments in work/seg are reused)

plan.json (see README for a full example):
{
  "out": "film.mp4", "work": "work", "fps": 24, "size": [1920, 1080],
  "frame": "crop" | "pad",                 # crop = fill 16:9 (per-shot "y" anchors the crop); pad = letterbox/pillarbox in black
  "look": "bw_punch" | "sepia" | "warm" | "none", "grain": 7,      # grain 0 disables
  "beats": [0.0, 0.41, ...],               # optional beat times (seconds) from beats.py -> shots may use "beats": N instead of "dur"
  "music": {"file": "track.mp3", "meta": {"title": "...", "creator": "...", "page_url": "...", "license": "..."}, "end": 178.6, "splice": {"t1": 71.12, "t2": 143.87, "fade": 0.08},
            "fade_in": 0.05, "length": 105.0, "fade_out_start": 103.6, "fade_out_dur": 1.4, "target_lufs": -16},
  "video_fade_out": {"start": 102.9, "dur": 1.65},
  "shots": [
    {"src": "raw/a.mp4", "in": 2.0,  # "meta" = the pool.json entry from search_sources.py (source, title, page_url, license, attribution...)
     "dur": 1.6 | "beats": 4, "y": 0.5, "levels": [t, e], "slow": 1.0, "meta": {...}},
    {"src": "raw/b.jpg", "dur": 2.5, "motion": "zoom_in|zoom_out|pan_left|pan_right|pan_up|pan_down", "y": 0.4, "meta": {...}}
  ]
}
"levels" = publicfootagearchive per-shot [t, e] brightness/contrast hint (from its search JSON). Optional.
"""
import argparse, csv, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

LOOKS = {
    # high-contrast black & white with a slightly cool silver tone (used for the jazz film)
    "bw_punch": "hue=s=0,curves=master='0/0 0.18/0.10 0.5/0.5 0.82/0.92 1/1',format=rgb24,colorchannelmixer=rr=0.96:gg=0.99:bb=1.04,unsharp=5:5:0.6",
    # warm sepia with a soft vignette (used for the contemplative film)
    "sepia": "hue=s=0,format=rgb24,colorchannelmixer=rr=1.0:gg=0.93:bb=0.80,vignette=PI/5,unsharp=5:5:0.4",
    # keep colour, gentle warmth + vignette
    "warm": "eq=saturation=1.05:contrast=1.04,format=rgb24,colorchannelmixer=rr=1.03:gg=1.0:bb=0.94,vignette=PI/6",
    "none": "null",
}


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode: sys.exit("FAILED: " + " ".join(cmd[:8]) + " ...\n" + r.stderr[-1500:])
    return r


def probe_dur(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True)
    try: return float(r.stdout.strip().split("\n")[0])
    except Exception: return 0.0


def is_image(p): return p.lower().endswith((".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"))


def timeline(plan):
    fps = plan.get("fps", 24); B = plan.get("beats"); t = 0.0; i = 0; edges = []
    for s in plan["shots"]:
        if "beats" in s and B:
            end = B[i + s["beats"]]; i += s["beats"]
        else:
            end = t + s["dur"]
            if B: pass
        edges.append((t, end)); t = end
    # convert to exact frame counts so segments concatenate without drift
    frames, prev = [], 0
    for a, b in edges:
        f = round(b * fps); frames.append(f - prev); prev = f
    return edges, frames


def fit_filter(plan, s):
    W, H = plan.get("size", [1920, 1080]); y = s.get("y", 0.5)
    if plan.get("frame", "crop") == "pad":
        return f"scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black"
    return (f"crop=w='min(iw,ih*{W}/{H})':h='min(ih,iw*{H}/{W})':x='(iw-ow)/2':y='(ih-oh)*{y}',scale={W}:{H}:flags=lanczos")


def segment(plan, k, s, nfr, out, force):
    if os.path.exists(out) and not force: return
    fps = plan.get("fps", 24); W, H = plan.get("size", [1920, 1080]); dur = nfr / fps
    look = LOOKS[plan.get("look", "none")]
    if is_image(s["src"]):
        N = nfr; m = s.get("motion", "zoom_in"); y = s.get("y", 0.5); Z = 0.22
        zx = {"zoom_in": (f"1+{Z}*on/{N}", "(iw-iw/zoom)/2", f"(ih-ih/zoom)*{y}"),
              "zoom_out": (f"{1+Z}-{Z}*on/{N}", "(iw-iw/zoom)/2", f"(ih-ih/zoom)*{y}"),
              "pan_left": ("1.18", f"(iw-iw/zoom)*(1-on/{N})", f"(ih-ih/zoom)*{y}"),
              "pan_right": ("1.18", f"(iw-iw/zoom)*on/{N}", f"(ih-ih/zoom)*{y}"),
              "pan_up": ("1.18", "(iw-iw/zoom)/2", f"(ih-ih/zoom)*(1-on/{N})"),
              "pan_down": ("1.18", "(iw-iw/zoom)/2", f"(ih-ih/zoom)*on/{N}")}[m]
        # cover-fit to 16:9 at 2x, then Ken Burns with zoompan (smooth because the canvas is large)
        vf = (f"scale=3840:2160:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop=3840:2160:(iw-ow)/2:(ih-oh)*{y},zoompan=z='{zx[0]}':x='{zx[1]}':y='{zx[2]}':d={N}:s={W}x{H}:fps={fps},{look}")
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", s["src"], "-vf", vf + (",fade=t=in:st=0:d=0.4" if k == 0 else "") + ",format=yuv420p",
               "-frames:v", str(N), "-an", "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-r", str(fps), out]
    else:
        have = probe_dur(s["src"]) - s.get("in", 0) - 0.05
        slow = max(s.get("slow", 1.0), dur / have if have > 0 else 1.0)       # stretch short clips to fill the beat
        s["slow_used"] = round(slow, 3)
        f = []
        if s.get("levels"):                                                   # publicfootagearchive brightness/contrast hint
            t, e = s["levels"]; C = 1 + 2 * e * t; Bv = e / C
            f.append(f"lutyuv=y='clip(((val/255*{Bv:.4f}-0.5)*{C:.4f}+0.5)*255,16,235)':u=128:v=128")
        if s.get("trim", 4): f.append(f"crop=iw-{2*s.get('trim',4)}:ih-{2*s.get('trim',4)}")   # strip film-edge junk
        f.append(fit_filter(plan, s))
        if slow > 1.001:
            f += [f"minterpolate=fps={fps*slow:.3f}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir", f"setpts={slow:.4f}*PTS"]
        f += [f"fps={fps}", look]
        if k == 0: f.append("fade=t=in:st=0:d=0.4")
        f.append("format=yuv420p")
        cmd = ["ffmpeg", "-v", "error", "-y", "-ss", str(s.get("in", 0)), "-i", s["src"], "-vf", ",".join(f),
               "-frames:v", str(nfr), "-an", "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-r", str(fps), out]
    run(cmd)


def make_music(plan, work):
    m = plan.get("music")
    if not m: return None
    f = m.get("splice", {}).get("fade", 0.08); end = m.get("end", probe_dur(m["file"]))
    if m.get("splice"):
        t1, t2 = m["splice"]["t1"], m["splice"]["t2"]
        fc = (f"[0:a]atrim=0:{t1+f/2:.3f},asetpts=PTS-STARTPTS[a];[0:a]atrim={t2-f/2:.3f}:{end},asetpts=PTS-STARTPTS[b];"
              f"[a][b]acrossfade=d={f}:c1=tri:c2=tri[m0]")
    else:
        fc = f"[0:a]atrim=0:{end},asetpts=PTS-STARTPTS[m0]"
    chain = f"[m0]afade=t=in:st=0:d={m.get('fade_in',0.05)}"
    if m.get("length"): chain += f",atrim=0:{m['length']}"
    if m.get("fade_out_start") is not None: chain += f",afade=t=out:st={m['fade_out_start']}:d={m.get('fade_out_dur',1.5)}"
    chain += ",aresample=48000[m]"
    pre = os.path.join(work, "music_pre.wav")
    run(["ffmpeg", "-v", "error", "-y", "-i", m["file"], "-filter_complex", fc + ";" + chain, "-map", "[m]", "-c:a", "pcm_s24le", pre])
    # loudness: measure, then apply ONE linear gain (keeps dynamics) + safety limiter; target about -16 LUFS, true peak <= -1.5
    tgt = m.get("target_lufs", -16)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", pre, "-af", f"loudnorm=I={tgt}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True)
    j = json.loads(re.search(r"\{[^{}]*input_i[^{}]*\}", r.stderr, re.S).group(0))
    gain = min(tgt - float(j["input_i"]), -1.5 - float(j["input_tp"]))
    out = os.path.join(work, "music.wav")
    run(["ffmpeg", "-v", "error", "-y", "-i", pre, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.89:level=disabled", "-c:a", "pcm_s24le", out])
    print(f"music: input {j['input_i']} LUFS, tp {j['input_tp']} -> gain {gain:+.1f} dB")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan"); ap.add_argument("--force", action="store_true"); ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args(); plan = json.load(open(a.plan)); base = os.path.dirname(os.path.abspath(a.plan))
    os.chdir(base); work = plan.get("work", "work"); seg = os.path.join(work, "seg"); os.makedirs(seg, exist_ok=True)
    fps = plan.get("fps", 24); edges, frames = timeline(plan)
    outs = [os.path.join(seg, f"{k:03d}.mp4") for k in range(len(frames))]
    # a changed plan must not reuse stale segments: store a signature per segment
    for k, (s, nfr, o) in enumerate(zip(plan["shots"], frames, outs)):
        sig = json.dumps([s.get("src"), s.get("in"), s.get("slow"), s.get("y"), s.get("levels"), s.get("motion"), nfr, plan.get("look"), plan.get("frame"), plan.get("size")])
        sp = o + ".sig"
        if os.path.exists(sp) and open(sp).read() != sig and os.path.exists(o): os.remove(o)
        open(sp, "w").write(sig)
    with ThreadPoolExecutor(a.jobs) as ex:
        list(ex.map(lambda t: segment(plan, t[0], t[1], t[2], t[3], a.force), [(k, s, n, o) for k, (s, n, o) in enumerate(zip(plan["shots"], frames, outs))]))
    lst = os.path.join(work, "list.txt")
    open(lst, "w").write("".join(f"file '{os.path.abspath(o)}'\n" for o in outs))
    audio = make_music(plan, work)
    vf = []
    vfo = plan.get("video_fade_out")
    if vfo: vf.append(f"fade=t=out:st={vfo['start']}:d={vfo['dur']}")
    vf.append("tpad=stop_mode=add:stop_duration=6:color=black")
    if plan.get("grain", 7): vf.append(f"noise=alls={plan.get('grain',7)}:allf=t+u")
    vf.append("format=yuv420p")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst]
    if audio: cmd += ["-i", audio]
    cmd += ["-vf", ",".join(vf)]
    if audio: cmd += ["-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-crf", str(plan.get("crf", 21)), "-preset", "slow", "-profile:v", "high", "-pix_fmt", "yuv420p", "-shortest", "-movflags", "+faststart", plan["out"]]
    run(cmd)
    # clips.csv: provenance + licence + in/out times for every shot
    csvp = os.path.splitext(plan["out"])[0] + "-clips.csv"
    with open(csvp, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["order", "beat", "source", "shot_id", "page_url", "media_url", "license", "title", "source_in_s", "source_out_s", "slow_factor", "timeline_in_s", "timeline_out_s", "creator", "license_url", "attribution"])
        for n, (s, (t0, t1)) in enumerate(zip(plan["shots"], edges), 1):
            m = s.get("meta", {}); sl = s.get("slow_used", s.get("slow", 1.0)); sin = s.get("in", 0)
            w.writerow([n, s.get("beat", ""), m.get("source", ""), m.get("id", os.path.basename(s["src"])), m.get("page_url", ""), m.get("media_url", ""),
                        m.get("license", ""), m.get("title", ""), f"{sin:.2f}", f"{sin + (t1 - t0) / sl:.2f}", sl, f"{t0:.2f}", f"{t1:.2f}",
                        m.get("creator", ""), m.get("license_url", ""), m.get("attribution", "")])
        mu = plan.get("music") or {}
        if mu.get("meta"):  # music credit row (plan music.meta: title, creator, source, page_url, license, license_url, attribution)
            mm = mu["meta"]
            w.writerow(["music", "", mm.get("source", ""), os.path.basename(mu["file"]), mm.get("page_url", ""), mm.get("media_url", ""), mm.get("license", ""),
                        mm.get("title", ""), "", "", "", "", "", mm.get("creator", ""), mm.get("license_url", ""), mm.get("attribution", "")])
    d = probe_dur(plan["out"])
    print(f"rendered {plan['out']} ({d:.1f}s, {len(frames)} shots) + {csvp}")


if __name__ == "__main__":
    main()
