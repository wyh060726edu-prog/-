#!/usr/bin/env python3
"""credits.py - turn a clips.csv (from build.py, or hand-made with the same columns) into a credits text file.

  python3 credits.py film-clips.csv -o credits.txt            # attribution lines for every item that needs credit (CC BY etc.)
  python3 credits.py film-clips.csv -o credits.txt --all      # also list public-domain / CC0 sources as a courtesy

An item "needs credit" when its attribution column is filled, or its license looks like CC BY / BY-SA / "Attribution",
or its source is in REQUIRED_SOURCES (ESO, ESA/Webb, ESA/Hubble, Wellcome CC BY, ccMixter...). NC/ND licences are flagged.
Columns used: source, title, creator, page_url, license, license_url, attribution, order.
"""
import argparse, csv, re, sys
from collections import OrderedDict

REQUIRED_SOURCES = {"eso", "esawebb", "esahubble", "ccmixter", "harvard"}


def needs_credit(r):
    lic = (r.get("license") or "").lower()
    if (r.get("attribution") or "").strip(): return True
    if any(w in lic for w in ("public domain", "cc0", "pdm", "zero", "no known copyright")): return False
    return bool(re.search(r"\bby\b|attribution", lic)) or r.get("source", "") in REQUIRED_SOURCES


def line(r):
    if (r.get("attribution") or "").strip(): base = r["attribution"].strip()
    else:
        t = (r.get("title") or "untitled").strip()
        base = f'"{t}"' + (f" by {r['creator'].strip()}" if (r.get("creator") or "").strip() else "") + f" ({r.get('source', '')})"
        if r.get("license"): base += f", {r['license'].strip()}"
        if r.get("license_url"): base += f" {r['license_url'].strip()}"
    if r.get("page_url") and r["page_url"] not in base: base += f" - {r['page_url'].strip()}"
    return base


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clips"); ap.add_argument("-o", default="credits.txt"); ap.add_argument("--all", action="store_true"); ap.add_argument("--title", default="")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.clips, newline="", encoding="utf-8")))
    music = [r for r in rows if r.get("order") == "music"]
    shots = [r for r in rows if r.get("order") != "music"]
    req = OrderedDict(); pd = OrderedDict(); warn = []
    for r in shots + music:
        key = (r.get("source"), r.get("page_url") or r.get("title"))
        if re.search(r"\b(nc|nd)\b|noncommercial|noderiv", (r.get("license") or "").lower().replace("-", " ")):
            warn.append(f"WARNING: non-commercial/no-derivatives licence: {line(r)}")
        (req if needs_credit(r) else pd).setdefault(key, r)
    out = []
    if a.title: out += [a.title, ""]
    if music:
        out.append("Music")
        out += [f"  {line(r)}" for r in music]; out.append("")
    vis = [r for r in req.values() if r.get("order") != "music"]
    if vis:
        out.append("Images and footage (attribution required)")
        out += [f"  {line(r)}" for r in vis]; out.append("")
    if a.all and pd:
        out.append("Public domain / CC0 sources (courtesy)")
        srcs = OrderedDict()
        for r in pd.values():
            if r.get("order") == "music": continue
            srcs.setdefault(r.get("source") or "?", []).append(r)
        for s, rs in srcs.items():
            out.append(f"  {s}: {len(rs)} item(s) - " + "; ".join((x.get('page_url') or x.get('title') or '') for x in rs[:12]) + (" ..." if len(rs) > 12 else ""))
        out.append("")
    out += warn
    if not vis and not music and not (a.all and pd): out.append("No attribution required (all items public domain / CC0).")
    open(a.o, "w", encoding="utf-8").write("\n".join(out).rstrip() + "\n")
    print(f"{len(vis)} attribution line(s), {len(music)} music, {len(pd)} PD/CC0, {len(warn)} warning(s) -> {a.o}")


if __name__ == "__main__":
    main()
