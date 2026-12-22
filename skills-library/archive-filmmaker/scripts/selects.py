"""Contact sheets of everything in the ledger, from all the way through each film.

Every run looks at different moments, so run it again to see more: the best thing on a reel is
seldom in its first two minutes. --seed N repeats a run. --from and --span go in close and follow
the film's own cuts. --match KEY@SECONDS ranks everything by how like that frame it is in light and shape.
"""
import argparse
import json
from pathlib import Path
import random
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw

import fonts
from look import frame_at, probe, scenes

TILE, ACROSS, ROWS = 320, 4, 4


def descriptor(image):
    gray = cv2.cvtColor(cv2.resize(image, (128, 72), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    light = cv2.resize(gray, (16, 9), interpolation=cv2.INTER_AREA).astype(float)
    edges = cv2.resize(cv2.Canny(gray, 50, 130), (16, 9), interpolation=cv2.INTER_AREA).astype(float)
    return np.concatenate([light.ravel(), 1.6 * edges.ravel()])


def close_look(path, start, end, n):
    """The middle of each of the film's own shots in a stretch, or an even spread where there are few."""
    cuts = [start] + [x for x in scenes(path, .3, start, end) if start < x < end] + [end]
    middles = [(x + y) / 2 for x, y in zip(cuts, cuts[1:]) if y - x > .25]
    if len(middles) > n:
        return [middles[i] for i in np.linspace(0, len(middles) - 1, n, dtype=int)]
    for x in np.linspace(start, end, n, endpoint=False) + (end - start) / (2 * n):
        if len(middles) < n and all(abs(x - y) > .25 for y in middles):
            middles.append(float(x))
    return sorted(middles)


def wander(grab, start, end, n, rng):
    """One moment from each stretch of the reel, at random, passing over black leader and empty frames."""
    found, edges = [], np.linspace(start, end, n + 1)
    for a, b in zip(edges, edges[1:]):
        for _ in range(4):
            t = rng.uniform(a, b)
            image = grab(t)
            if image is not None and image.std() > 10:
                break
        if image is not None:
            found.append((t, image))
    return found


def bar(light):
    """How far in a black bar on the left reaches: nothing lit, then a straight, sudden edge. A night sky has neither."""
    white = np.percentile(light, 99)
    lit = (light > .15 * white).mean(axis=0)
    near = max(2, round(.03 * len(lit)))
    full = np.flatnonzero(lit > .5)
    dark = np.flatnonzero(lit[:full[0]] < .05) if full.size else full
    if not dark.size or full[0] - dark[-1] > near:
        return 0
    step = np.median(light[:, full[0]:full[0] + near]) - np.median(light[:, max(0, dark[-1] - near):dark[-1] + 1])
    return (dark[-1] + 1) / len(lit) if step > .1 * white else 0


def picture_area(images):
    """[left, top, right, bottom] of the part that holds the picture in most of a film, or None when that is all of it."""
    light = np.percentile([cv2.cvtColor(i, cv2.COLOR_BGR2GRAY) for i in images], 75, axis=0)
    edges = [bar(side) for side in (light, light.T, light[:, ::-1], light[::-1].T)]
    if max(edges) < .015:
        return None
    left, top, right, bottom = (e + .005 if e else 0 for e in edges)      # a hair inside the edge, which is soft
    return [round(float(v), 3) for v in (left, top, 1 - right, 1 - bottom)]


def tile(image, words):
    h, w = image.shape[:2]
    if h > 240:
        image = cv2.resize(image, (int(240 * w / h), 240), interpolation=cv2.INTER_AREA)
    out = np.zeros((262, TILE, 3), np.uint8)
    out[:image.shape[0], :image.shape[1]] = image
    return strip(words, TILE, 22, 13, out)


def strip(words, width, height, size, under=None):
    """A line of small type, on its own or along the foot of a picture."""
    canvas = Image.fromarray(under[:, :, ::-1] if under is not None else np.full((height, width, 3), 34, np.uint8))
    face = fonts.load(fonts.resolve(None, None, "."), size)
    while len(words) > 4 and face.getlength(words) > width - 10:
        words = words[:-2].rstrip("…") + "…"
    ImageDraw.Draw(canvas).text((5, canvas.height - height + (height - size) // 2 - 1), words, font=face, fill=(235, 235, 225))
    return np.array(canvas)[:, :, ::-1]


def rows_of(tiles):
    blank = np.zeros_like(tiles[0])
    tiles = tiles + [blank] * (-len(tiles) % ACROSS)
    return [np.hstack(tiles[i:i + ACROSS]) for i in range(0, len(tiles), ACROSS)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("keys", nargs="*")
    ap.add_argument("--ledger", default="footage/ledger.json")
    ap.add_argument("--out", default="selects", help="folder for the sheets")
    ap.add_argument("--from", dest="start", type=float, default=0)
    ap.add_argument("--span", type=float, help="seconds to look at closely; without it, the whole reel")
    ap.add_argument("--per-source", type=int, default=8)
    ap.add_argument("--match", help="ledger-key@seconds, e.g. ia-AboutBan1935@45.2")
    ap.add_argument("--seed", type=int)
    a = ap.parse_args()
    if a.start < 0 or (a.span is not None and a.span <= 0) or not 1 <= a.per_source <= 32:
        ap.error("Use a nonnegative start, positive span and 1–32 samples per source.")
    if Path(a.out).suffix.lower() in (".jpg", ".jpeg", ".png", ".json"):
        ap.error(f"--out is a folder for the sheets, not a file: try --out {Path(a.out).with_suffix('')}")
    ledger = Path(a.ledger).resolve()
    everything = {e["key"]: e for e in json.loads(ledger.read_text(encoding="utf-8"))}
    records = {k: e for k, e in everything.items() if e["kind"] != "audio"}
    if set(a.keys) - set(records):
        ap.error("Choose image or video keys from the ledger.")
    seed = a.seed if a.seed is not None else random.randrange(1000)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    def path(key):
        return str(ledger.parent.parent / records[key]["file"])

    target = None
    if a.match:
        anchor, _, when = a.match.rpartition("@")
        if anchor not in records:
            ap.error("Use --match key@seconds")
        frame = frame_at(path(anchor), float(when), TILE)
        if frame is None:
            sys.exit(f"Cannot read {anchor} at {when}s.")
        target = descriptor(frame)

    chosen = a.keys or list(records)[:12]
    found, notes = [], {}
    for key in chosen:
        if target is not None and key == anchor:
            continue
        info = probe(path(key))

        def grab(t, p=path(key)):
            return frame_at(p, t, TILE)
        if info["kind"] == "image":
            seen = [(0.0, grab(0.0))]
        else:
            end = info["duration"] if a.span is None else min(info["duration"], a.start + a.span)
            if end <= a.start:
                continue
            if a.span is None:
                seen = wander(grab, a.start, max(a.start + .1, end - .5), a.per_source, random.Random(f"{seed} {key}"))
            else:
                seen = [(t, grab(t)) for t in close_look(path(key), a.start, end, a.per_source)]
        seen = [(t, image) for t, image in seen if image is not None]
        if not seen:
            sys.exit(f"Cannot read {key}.")
        area = picture_area([image for _, image in seen])
        notes[key] = (info.get("duration", 0), area)
        found += [(float(np.mean(np.abs(descriptor(image) - target))) if target is not None else 0, key, t, image)
                  for t, image in seen]
    if not found:
        sys.exit("No samples in that time range. Select other keys or a different start.")

    bands = []      # (header or None, row of tiles, the samples in it)
    if target is not None:
        found.sort(key=lambda f: f[0])
        tiles = [tile(image, f"{t:.1f} s   {key}") for _, key, t, image in found]
        bands = [(None, row, found[i * ACROSS:(i + 1) * ACROSS]) for i, row in enumerate(rows_of(tiles))]
    else:
        films = [k for k in dict.fromkeys(f[1] for f in found) if records[k]["kind"] != "image"]
        stills = [f for f in found if records[f[1]]["kind"] == "image"]
        groups = [(f"{records[k]['title']}    {k}    {int(notes[k][0]) // 60}:{int(notes[k][0]) % 60:02d}",
                   [f for f in found if f[1] == k], "{t:.1f} s") for k in films]
        if stills:
            groups.append(("Pictures", stills, "{key}"))
        for head, group, words in groups:
            for i, row in enumerate(rows_of([tile(image, words.format(t=t, key=key)) for _, key, t, image in group])):
                bands.append((head if i == 0 else None, row, group[i * ACROSS:(i + 1) * ACROSS]))

    index, sheets = [], []
    for start in range(0, len(bands), ROWS):
        file = out / f"sheet-{start // ROWS + 1:02d}.jpg"
        parts = []
        for head, row, group in bands[start:start + ROWS]:
            if head:
                parts.append(strip(head, row.shape[1], 30, 16))
            parts.append(row)
            for dist, key, t, _ in group:
                index.append(dict(n=len(index) + 1, sheet=file.name, key=key, seconds=round(t, 3), title=records[key]["title"],
                                  page=records[key]["page"], distance=round(dist, 2) if target is not None else None))
        if not cv2.imwrite(str(file), np.vstack(parts), [cv2.IMWRITE_JPEG_QUALITY, 88]):
            sys.exit(f"Could not write {file}")
        sheets.append(file.as_posix())
    (out / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")

    for key in dict.fromkeys(i["key"] for i in index):
        times = [i for i in index if i["key"] == key]
        if records[key]["kind"] == "image":
            print(f"{key}  {records[key]['title']}  (picture)")
        else:
            print(f"{key}  {records[key]['title']}  ({notes[key][0]:.0f} s)  " + "  ".join(f"{i['seconds']:.1f}" for i in times))
        if notes[key][1]:
            print(f"    black edges: \"crop\": {notes[key][1]} on its source leaves them out, if they aren't part of the picture")
    if any(area for _, area in notes.values()):
        print("What's left after a crop fills the screen, which can trim a title card. \"frame\": \"whole\" shows all of it.")
    more = [k for k in records if k not in chosen]
    if more and not a.keys:
        print(f"Not shown, {len(more)} more: {', '.join(more)}. Name keys to see them.")
    sound = [k for k, e in everything.items() if e["kind"] == "audio"]
    if sound and not a.keys:
        print(f"Sound, so not shown: {'; '.join(k + '  ' + everything[k]['title'] for k in sound)}")
    print(f"{len(index)} samples. Open {', '.join(sheets)}. The numbers are seconds into each film"
          + (", nearest match first." if target is not None else "." if a.span else f"; run it again for other moments (this was --seed {seed})."))


if __name__ == "__main__":
    main()
