"""Build a versioned preview or master, checking provenance and duration on the way."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import check
import cleanup
import cut as C
import deliver
import sound

HERE = Path(__file__).resolve().parent


def run(tool, *args):
    subprocess.run([sys.executable, str(HERE / (tool+".py")), *map(str, args)],
                   stdout=subprocess.DEVNULL, check=True)


def preflight(cut, fps, sources, shots, silent):
    frames = shots[-1].f0 + shots[-1].n
    duration = frames / fps
    snd = cut.get("sound", {})
    names = [s.d["name"] for s in shots if s.d.get("name")]
    if len(set(names)) != len(names):
        sys.exit("Give shots unique names so sound cues are unambiguous.")
    if not silent and not (snd.get("clips") or snd.get("beds")):
        sys.exit("Add a soundtrack, or specify --silent for a deliberate silent film.")
    if silent and (snd.get("clips") or snd.get("beds")):
        sys.exit("This cut contains sound. Remove --silent or make a separate cut without sound cues.")
    if snd.get("length") and abs(float(snd["length"]) - duration) > 0.05:
        sys.exit("Sound length differs from the timeline. Remove sound.length to follow the picture.")
    for sh in shots:
        if sh.src and sh.src.kind == "video":
            start, speed = float(sh.d.get("in",0)), float(sh.d.get("speed",1))
            if start < 0 or speed < 0 or start >= sh.src.duration or start + speed * sh.n / fps > sh.src.duration + .05:
                sys.exit(f"Shot {sh.i+1} extends outside {sh.src.name}. Adjust in, speed or duration.")
    for tag in ["clips","beds"]:
        for cue in snd.get(tag, []):
            src = sources.get(cue["src"])
            if src is None or src.kind == "image" or not C.probe(src.path).get("audio"):
                sys.exit(f"No audio stream for {cue['src']}.")
            at = sound.when(cue, "at", shots, fps)
            span = need = sound.lasts(cue, "dur" if tag == "clips" else "len", at, shots, fps)
            if tag == "beds" and cue.get("type", "freeze") == "freeze":
                need = float(cue.get("dur", 1.5))
            start = float(cue["in"])
            if min(span, need) <= 0 or at >= duration or at + span <= 0 or start < 0 or start+need > src.duration+.05:
                sys.exit(f"Check source range and placement of {cue['src']} at {at:g}s.")
    return frames


def typefaces(cut):
    """Part of each shot's signature, so replacing a font file redraws the words set in it."""
    return sorted([path, index, named or "", os.stat(path).st_size, os.stat(path).st_mtime_ns]
                  for _, _, path, index, named in C.typefaces(cut))


def render(cut, fps, sources, shots, fmt, cache, staging, hashes, preview):
    # A dissolve belongs to the earlier segment. The following segment skips its own head.
    width, height = C.fmt_size(cut, fmt)
    look = dict(cut.get("look", {}))
    crf = 22 if preview else 17
    if preview:
        factor = min(1, 768 / max(width,height))
        width, height = [max(2, round(v*factor/2)*2) for v in (width,height)]
        look["preset"] = "ultrafast"
    if min(width,height) < 2 or width % 2 or height % 2:
        sys.exit("Use positive even output dimensions for H.264.")
    signatures = []
    for sh in shots:
        d = sh.d
        if preview:
            d = dict(d)
            for field in ("text", "text_"+fmt):
                if d.get(field):
                    d[field] = [dict(t, size=max(2,round(t["size"]*factor))) if t.get("size",0)>1 else t for t in d[field]]
            sh.d = d
        name = d.get("src")
        signatures.append([d, sh.f0, sh.n, hashes.get(name), cut.get("sources",{}).get(name)])
    engine = [cleanup.digest(HERE / x) for x in ("cut.py","make.py","look.py","fonts.py")]
    common = [engine, width, height, fmt, fps, crf, look, typefaces(cut)]
    files = []
    for i, sh in enumerate(shots):
        details = [common, signatures[i], shots[i-1].dis if i else 0, signatures[i+1] if sh.dis else None]
        key = hashlib.sha256(json.dumps(details,sort_keys=True).encode()).hexdigest()
        file = cache / (key+".mp4")
        if file.exists() and cleanup.verified(file):
            print(f"Reusing shot {i+1}")
        else:
            print(f"Rendering {i+1}/{len(shots)} {sh.d.get('name','')}", flush=True)
            shot = staging / file.name
            C.render_segment(shots, i, fmt, width, height, fps, look, str(shot), crf, "20M")
            if os.path.lexists(file) or os.path.lexists(file.with_suffix(".sha256")):
                # Never overwrite an unverified file. Use this build's private copy.
                print(f"Leaving an unverified cache entry untouched: {file}", file=sys.stderr)
                file = shot
            else:
                shot.rename(file)
                cleanup.record(file)
        files.append(file)
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cut", nargs="?", default="cut.json")
    ap.add_argument("--format")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--silent", action="store_true")
    ap.add_argument("--keep-cache", action="store_true",
                    help="retain rendered shots after this master for further edits")
    ap.add_argument("--platform", choices=list(deliver.PLATFORMS), default="none")
    a = ap.parse_args()
    path = Path(a.cut).resolve()
    params = C.load(str(path))
    cut, fps, sources, shots, base = params
    fmt = a.format or next(iter(cut.get("formats", {"wide":[] })))
    C.cmd_plan(*params)
    frames = preflight(cut, fps, sources, shots, a.silent)
    check.cmd_rights(str(path))
    hashes = {}
    for n in check.used_sources(cut):
        source = sources[n]
        hashes[n] = cleanup.digest(source.path)
        if source.ledger and source.ledger.get("sha256") != hashes[n]:
            sys.exit(f"{n} differs from the archive receipt. Restore the original or fetch again.")
    project = Path(base)
    cache = cleanup.cache_dir(project)
    if any(Path(source.path).resolve().is_relative_to(cache) for source in sources.values()):
        sys.exit("Move source media out of .afm/shots before rendering.")
    cache.mkdir(parents=True, exist_ok=True)
    with cleanup.locked(cache):
        build(a, path, cut, fps, sources, shots, fmt, frames, hashes, project, cache)
        if not a.preview and not a.keep_cache:
            try:
                cleanup.clean(cache, apply=True)
            except OSError as exc:
                print(f"Export saved. Shot cleanup skipped: {exc}", file=sys.stderr)


def build(a, path, cut, fps, sources, shots, fmt, frames, hashes, project, cache):
    root = project / "exports"
    root.mkdir(exist_ok=True)
    label = re.sub(r"[^\w.-]+", "-", path.stem+"-"+fmt) + ("-preview" if a.preview else "-master")
    version = 1
    while (root / f"{label}-{version:02d}").exists():
        version += 1
    final = root / f"{label}-{version:02d}"
    with tempfile.TemporaryDirectory(dir=cache.parent) as scratch:
        temp = Path(scratch)
        out = temp / "ready"
        out.mkdir()
        # The look is written out in full, so this record still makes the same film if a default ever changes.
        record = dict(cut, look={**C.PLAIN, **cut.get("look", {})}, made_with=C.VERSION)
        (out / "timeline.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        from contextlib import redirect_stdout
        import io
        with redirect_stdout(io.StringIO()):
            check.cmd_credits(str(path), str(out / "CREDITS.md"))
        if not a.silent:
            run("sound", path, "--out", temp/"mix.wav")
        with tempfile.TemporaryDirectory(dir=cache) as listing:
            files = render(cut, fps, sources, shots, fmt, cache, Path(listing), hashes, a.preview)
            join = Path(listing) / "join.txt"
            join.write_text("".join(f"file '../{f.relative_to(cache).as_posix()}'\n" for f in files),encoding="utf-8")
            pic = temp/"picture.mp4"
            subprocess.run(["ffmpeg", "-v","error","-f","concat","-safe","0","-i",str(join),
                            "-c","copy",str(pic)], check=True)
        film = out/"film.mp4"
        audio = ["--silent"] if a.silent else ["--sound", temp/"mix.wav"]
        run("deliver","--picture",pic,*audio,"--out",film,"--platform",a.platform)
        video = deliver.stream(str(film),"video")
        if int(video.get("nb_frames",0)) != frames or abs(float(video["duration"]) - frames/fps) > .05:
            sys.exit("Rendered length differs from the cut. Check frame rates and segments.")
        report = io.StringIO()
        with redirect_stdout(report):
            check.cmd_film(str(film),str(out/"review.jpg"),max(0.1,frames/fps/18))
        print(report.getvalue().replace(str(out),str(final)), end="")
        (out/"sources.json").write_text(json.dumps({n:{"sha256":h, "source":sources[n].ledger or
                                                       dict(cut["sources"][n], uses=sources[n].uses)}
                                                   for n,h in hashes.items()},indent=2),encoding="utf-8")
        if final.exists():
            sys.exit("A second export finished first. Run again to reuse its cached shots.")
        out.rename(final)
    print(f"Ready for review: {final / 'film.mp4'}  ({frames} frames)")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f"Build stopped (exit {e.returncode}). Earlier exports are intact.")
    except (ValueError, KeyError, TypeError, OSError, IndexError) as e:
        sys.exit(f"Check the cut list and source files: {e}")
