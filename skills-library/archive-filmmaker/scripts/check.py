#!/usr/bin/env python3
"""Check a finished film, its rights, and write its credits.

  python3 check.py film "Glass that grows.mp4" --sheet check.jpg --every 4
  python3 check.py rights cut.json        every source used is in the ledger with usable rights
  python3 check.py credits cut.json --out CREDITS.md
  python3 check.py titles KEY             a film's own title cards, to read (a ledger key or a file)

`film` prints length, size, frame rate, loudness (integrated, true peak, range), any black or
silent stretches, and saves a contact sheet of the finished film to look at.
`rights` exits non-zero if a source is a bare file (unless declared "made" for this film), its ledger entry is unusable (no-derivatives,
all rights reserved, unclear, an unaccepted claim), or the cut is marked `"commercial": true` and
uses a non-commercial item. Archive items listed in the "uses" of something made for the film are
checked and credited like any other. It also says what the licences ask of the finished film: which
items need credit, and the licence the film must carry if any item is share-alike.
`credits` lists only the footage the cut actually uses, with each library's page and licence,
the lines for the film's end credits, and a one-line version for a post's caption.
`titles` saves a picture a second from a film's first two minutes and its last one, on sheets in titles/, large
enough to read. Nothing reads them for you: open them and look for a copyright line.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cut as C  # noqa: E402
from look import frame_at, grid, label, probe  # noqa: E402


def used_sources(cut):
    names = {s.get("src") for s in cut.get("shots", []) if s.get("src")}
    snd = cut.get("sound", {})
    names |= {x.get("src") for x in snd.get("clips", []) + snd.get("beds", [])}
    return [n for n in cut.get("sources", {}) if n in names]


def archive_items(cut, sources):
    """Every ledger entry behind the cut, once each: what was fetched, and what is inside anything built by hand."""
    found = {}
    for n in used_sources(cut):
        for e in [sources[n].ledger] if sources[n].ledger else sources[n].uses:
            found.setdefault(e["key"], e)
    return list(found.values())


def cmd_film(path, sheet, every):
    if every <= 0:
        sys.exit("Sheet intervals must be positive.")
    if not os.path.isfile(path):
        sys.exit(f"No film at {path}.")
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                                  capture_output=True, text=True).stdout)
    dur = float(j["format"]["duration"])
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    print(f"{path}: {dur:.2f}s, {os.path.getsize(path) / 2**20:.1f} MB, {v['width']}x{v['height']} {v.get('r_frame_rate')} "
          f"{v.get('codec_name')} {v.get('pix_fmt')}" + (f", audio {a.get('codec_name')} {a.get('sample_rate')} Hz" if a else ", NO AUDIO"))
    e = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vf", "blackdetect=d=0.4:pix_th=0.06",
                        "-af", "ebur128=peak=true,silencedetect=n=-60dB:d=0.4", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    if a:
        tail = e[e.rfind("Summary:"):]
        for k, pat in (("integrated", r"I:\s*(-?[\d.]+) LUFS"), ("range", r"LRA:\s*(-?[\d.]+) LU"),
                       ("true peak", r"Peak:\s*(-?[\d.]+) dBFS")):
            m = re.search(pat, tail)
            print(f"  {k}: {m.group(1) if m else '?'}")
    else:
        print("  No audio stream. Skipping loudness measurements.")
    for s, en in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", e):
        print(f"  black {float(s):.2f}–{float(en):.2f} (fine, if you meant it; small words on black still count as black)")
    for s, en in re.findall(r"silence_start: (-?[\d.]+)(?:.*?silence_end: ([\d.]+))?", e, re.S):
        print(f"  silence {max(0, float(s)):.2f}–{float(en or dur):.2f} (fine, if you meant it)")
    if sheet:
        tiles, t = [], 0.0
        while t < dur:
            fr = frame_at(path, t, 320)
            if fr is not None:
                tiles.append(label(fr, t))
            t += every
        if not tiles or not cv2.imwrite(sheet, grid(tiles, 6), [cv2.IMWRITE_JPEG_QUALITY, 85]):
            sys.exit("Could not write review sheet.")
        print(f"  sheet: {sheet} ({len(tiles)} frames, every {every}s)")


TITLES = "titles"       # the folder title sheets go in, beside footage


def cmd_titles(what):
    path, name = what, os.path.splitext(os.path.basename(what))[0]
    if not os.path.isfile(what):
        ledger = C.read_json("footage/ledger.json") if os.path.exists("footage/ledger.json") else []
        path, name = next((e["file"] for e in ledger if e["key"] == what), None), what
        if path is None:
            sys.exit(f"{what} is neither a film here nor a key in footage/ledger.json. Run this from the project folder.")
        if not os.path.isfile(path):
            sys.exit(f"No film at {path}.")
    info = probe(path)
    if info["kind"] != "video":
        sys.exit(f"{what} isn't a film, so it has no title cards. Look at its page instead.")
    dur = info["duration"]
    opening = [float(t) for t in range(math.ceil(min(dur, 120)))]
    ending = [dur - t for t in range(60, 0, -1) if dur - t >= len(opening)]
    os.makedirs(TITLES, exist_ok=True)
    made = 0
    for part, times in (("opening", opening), ("end", ending)):
        tiles = [(t, label(fr, t)) for t in times if (fr := frame_at(path, t, 512)) is not None]
        if times and not tiles:
            print(f"  Couldn't read the {part}. Look at it another way before relying on these sheets.")
        for i in range(0, len(tiles), 12):      # three across: whoever opens a sheet sees it at about this size
            made += 1
            out = f"{TITLES}/{name}-{made:02d}.jpg"
            if not cv2.imwrite(out, grid([fr for _, fr in tiles[i:i + 12]], 3), [cv2.IMWRITE_JPEG_QUALITY, 90]):
                sys.exit(f"Could not write {out}")
            print(f"{out}  {part}, {tiles[i][0]:.0f}–{tiles[min(i + 11, len(tiles) - 1)][0]:.0f} s")
    if not made:
        sys.exit(f"No pictures could be read from {path}.")
    print("Open them and look for a copyright line: ©, \"Copyright\" or \"Copr.\", often small, usually in the first minute "
          "or the last few seconds. references/rights.md says what one means, and what it means when there isn't one.")


LICENSED = ("by", "by-sa", "nc")


def _ver(name):
    m = re.search(r"(\d(?:\.\d)?)", name or "")
    return float(m.group(1)) if m else 0.0


def film_licence(entries):
    """(licence the finished film must carry or None, conflict message or None).
    Share-alike (BY-SA) obliges the film to carry BY-SA, which allows commercial reuse; NC material
    forbids it. The two can't share a cut, unless every share-alike item is itself NC-SA."""
    def is_sa(e):
        return e["rights"]["status"] == "by-sa" or (e["rights"]["status"] == "nc" and "SA" in (e["rights"].get("licence") or ""))
    sa = [e for e in entries if is_sa(e)]
    if not sa:
        return None, None
    nc = [e for e in entries if e["rights"]["status"] == "nc"]
    pure_sa = [e for e in sa if e["rights"]["status"] == "by-sa"]
    if pure_sa and nc:
        return None, (f"share-alike ({', '.join(e['key'] for e in pure_sa)}) and non-commercial "
                      f"({', '.join(e['key'] for e in nc)}) material can't share a cut: BY-SA requires the film to "
                      f"allow commercial reuse and NC forbids it. Drop one side.")
    best = max((_ver(e["rights"].get("licence")) for e in sa), default=4.0) or 4.0
    v = "4.0" if best >= 4 else f"{best:.1f}"
    return (f"CC BY-NC-SA {v}" if nc else f"CC BY-SA {v}"), None


def _claim(e):
    return e["rights"]["status"] == "pd-claimed" or e["rights"].get("claimed")


def _someone_elses_word(e):
    """Claims, and anything marked free by A/V Geeks, who collect prints: some of those have a copyright line in their titles."""
    return _claim(e) or "avgeeks" in (e["rights"].get("basis") or "")


def cmd_rights(cut_path):
    cut, fps, sources, shots, base = C.load(cut_path)
    commercial = bool(cut.get("commercial"))
    bad, used, items = 0, [], []
    for n in used_sources(cut):
        s = sources[n]
        made = cut["sources"][n].get("made")
        if s.ledger:
            items.append((n, s.ledger))
        elif made:          # made for this film: a narrator, the person's own recording, a shot built from others
            print(f"✓ {n}: made for this film — {made}" + ("" if s.uses else
                  " (if anything from an archive is inside it, list the ledger keys in \"uses\")"))
            items += [(f"{n} uses {e['key']}", e) for e in s.uses]
        else:
            print(f"✗ {n}: {s.path} is not in the ledger: fetch it with fetch.py so its rights are recorded "
                  f"(or, if it was made for this film, say what it is with \"made\" in its source entry)")
            bad += 1
    for n, e in items:
        r = e["rights"]
        st = r["status"]
        claim = _claim(e)
        ok = (st in ("pd", "cc0", "pd-claimed") + LICENSED) and (not claim or e.get("accepted_claim"))
        why = ""
        if ok and st == "nc" and commercial:
            ok, why = False, " — non-commercial licence, and this cut is marked commercial"
        mark = ("~" if claim else "✓") if ok else "✗"
        lic = f" {r['licence']}" if r.get("licence") and st in LICENSED else ""
        print(f"{mark} {n}: {e['library']} — {e['title'][:60]} [{st}{lic}] {r['basis'][:90]}{why}")
        if not ok:
            bad += 1
        elif e not in used:
            used.append(e)
    if any(_claim(e) for e in used):
        print("~ was accepted at fetch on an uploader's word. If nobody opened its page then, do it before the film goes "
              "anywhere, or say that it still needs doing.")
    unread = [e["key"] for e in used if e.get("kind") == "video" and _someone_elses_word(e)
              and not os.path.exists(os.path.join(base, TITLES, f"{e['key']}-01.jpg"))]
    if unread:
        print(f"• no title sheets yet for {', '.join(unread)}: `check titles KEY` shows whether a film carries a copyright line")
    unused = [n for n in cut.get("sources", {}) if n not in used_sources(cut)]
    if unused:
        print(f"(declared but unused: {', '.join(unused)})")
    fl, conflict = film_licence(used)
    if conflict:
        print(f"✗ {conflict}")
        bad += 1
    if bad:
        sys.exit(f"{bad} problem(s) need attention")
    credit = [e for e in used if e["rights"]["status"] in LICENSED]
    nc = [e for e in used if e["rights"]["status"] == "nc"]
    print("Source records passed the automated checks. Review attribution and embedded third-party material separately.")
    if credit:
        print(f"• {len(credit)} item(s) need credit in the film: `check credits` writes the lines")
    if fl:
        print(f"• share-alike material is in the cut: release the finished film under {fl} and say so in the credits")
    if nc:
        print(f"• {len(nc)} non-commercial item(s): fine for an art film; keep this cut out of ads, sponsored posts "
              f"and paid work (set \"commercial\": true in cut.json to make that an error)")


def _person(name):
    """Library catalogues write 'haeckel, ernst' or 'Haeckel, Ernst, 1834-1919'; credits read 'Ernst Haeckel'.
    A name that already carries a bracket ('Aristide Maillol (French, 1861–1944)') is left as it is."""
    if "(" in name:
        return name.strip()
    name = re.sub(r",?\s*\d{3,4}\s*-\s*(\d{3,4})?\.?(,\s*[a-z][a-z ]*)?$", "", name.strip()).strip(" ,.")
    if name.count(",") == 1:
        last, first = [x.strip() for x in name.split(",")]
        name = f"{first} {last}"
    if name.islower():  # catalogue lower case: capitalise, but leave particles alone
        name = " ".join(w if w in ("de", "da", "van", "von", "der", "la", "le", "of") else w[:1].upper() + w[1:]
                        for w in name.split())
    return name


def _date(d):
    d = re.sub(r"\s*date QS:.*$", "", (d or "").strip())   # Commons appends a Wikidata statement
    return d[:4] if re.fullmatch(r"\d{4}-01-01", d) else d   # a year-only date stored as 1 January


def _home(e):
    """Where an item lives. Openverse finds things on other people's sites, and the thanks belong to those."""
    found = re.match(r"Openverse \(([^)]+)\)", e["rights"].get("basis") or "") if e["source"] == "openverse" else None
    if not found:
        return e["library"]
    return {"wikimedia": "Wikimedia Commons", "ccmixter": "ccMixter", "wikimedia_audio": "Wikimedia Commons"}.get(
        found.group(1), found.group(1).replace("_", " ").title())


def _people(e):
    """Who made it. A library's catalogue entry is tidied up; a name somebody chose for themselves online is not."""
    people = [p.strip() for p in (e.get("credit") or "").split(";") if p.strip()]
    if e["source"] in ("openverse", "freesound"):
        return [p for p in people if p.lower() != _home(e).lower()]
    return [_person(p) for p in people]


def _lic_text(e):
    r = e["rights"]
    st = r["status"]
    if st == "cc0" or (r.get("licence") or "").startswith("CC0"):
        return "CC0"
    if st in ("pd", "pd-claimed"):
        return "public domain"
    name = r.get("licence") or st.upper()
    return f"{name} ({r['licence_url']})" if r.get("licence_url") else name


def cmd_credits(cut_path, out):
    cut, fps, sources, shots, base = C.load(cut_path)
    entries = archive_items(cut, sources)
    made, named, built = [], [], []
    for n in used_sources(cut):
        raw = cut["sources"][n]
        if sources[n].ledger or not raw.get("made"):
            continue
        if sources[n].uses:     # its archive items carry the credits; it needs a line of its own only if it names one
            built.append(f"{raw['made']} ({', '.join(e['title'] for e in sources[n].uses)})")
        else:
            named.append(raw["made"])
        line = raw.get("credit", "" if sources[n].uses else raw["made"])    # "credit": "" keeps it off the card
        if line and line not in made:
            made.append(line)
    licensed = [e for e in entries if e["rights"]["status"] in LICENSED]
    lines = [f"# {cut.get('title', 'Untitled')}: sources", "",
             "Source records for this edit. See each item for its credit and terms.", ""]
    libs, kinds, card = [], set(), []
    for e in entries:
        home = _home(e)
        libs.append(home)
        kinds.add("sound" if e.get("kind") == "audio" else "picture")
        who_l = _people(e)
        who = f" — {'; '.join(who_l)}" if who_l else ""
        date = f" ({_date(e['date'])})" if e.get("date") else ""
        title = e["title"]
        if e["source"] == "commons":
            title = os.path.splitext(title)[0].replace("_", " ")
        via = "" if home == e["library"] else f", found through {e['library']}"
        lines.append(f"- **{title}**{date}{who}. {home}{via}: {e['page']} ({_lic_text(e)})")
        if e["rights"]["status"] in LICENSED:
            # title, author, source and licence: what Creative Commons asks a credit to give
            attribution = e["rights"].get("attribution")
            if attribution:
                lines.append(f"  Requested attribution — {attribution}")
            author = "; ".join(who_l) if who_l else home
            card.append(attribution or f"“{title}” — {author} — {home} — {e['rights'].get('licence') or e['rights']['status'].upper()}")
    seen = []
    for l in libs:
        if l not in seen:
            seen.append(l)
    pd_libs = [l for l in seen if any(_home(e) == l and e["rights"]["status"] not in LICENSED for e in entries)]
    fl, conflict = film_licence(entries)
    what = "Footage and sound" if kinds == {"picture", "sound"} else ("Sound" if kinds == {"sound"} else "Footage")
    lines += ["", "## End credits", "",
              "Show the lines that licences ask for in the film, long enough to read. Courtesy lines for public-domain "
              "libraries may stay in this document.", "", "```"]
    if pd_libs:
        lines.append(f"{what} from {', '.join(pd_libs)}")
    lines += card
    lines += made
    if fl:
        lines += ["", f"This film is licensed under {fl}"]
    lines += ["```", ""]
    if conflict:
        lines += [f"**Problem:** {conflict}", ""]
    if fl:
        lines += [f"Share-alike material is in this cut, so the finished film itself must be released under {fl}: "
                  f"say so in the film and in the post, and don't add terms that stop others reusing it.", ""]
    if any(e["rights"]["status"] == "nc" for e in entries):
        lines += ["Non-commercial material is in this cut: don't use it in ads, sponsored posts or paid work.", ""]
    if named:
        lines += ["Made for this film, not from an archive: " + "; ".join(named) + ". Say so in the film wherever "
                  "someone could take it for the real thing, and always for a synthetic voice.", ""]
    if built:
        lines += ["Built for this film out of the archive items above: " + "; ".join(built) + ".", ""]
    if seen:
        lines += ["Archive details and checksums are in the project ledger.", "",
                  "Suggested caption when including the full credits", "",
                  f"{what} from " + ", ".join(seen) + ". See the accompanying credits for sources and terms."]
    text = "\n".join(lines) + "\n"
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"→ {out}")
    print(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("film", "rights", "credits", "titles"))
    ap.add_argument("path")
    ap.add_argument("--sheet")
    ap.add_argument("--every", type=float, default=4.0)
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "film":
        cmd_film(a.path, a.sheet, a.every)
    elif a.cmd == "rights":
        cmd_rights(a.path)
    elif a.cmd == "titles":
        cmd_titles(a.path)
    else:
        cmd_credits(a.path, a.out)


if __name__ == "__main__":
    main()
