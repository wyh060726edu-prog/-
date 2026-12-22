#!/usr/bin/env python3
"""Download chosen items and record where each came from.

  python3 fetch.py results.json 2 5 9 --dir footage
  python3 fetch.py --source ia --id Crystals1958 --kind video --dir footage
  python3 fetch.py --source nasa --id 323_SS101-ProteinCrystalGrowth --kind video --dir footage

Each file lands in <dir>/<key>/ and gets an entry in <dir>/ledger.json:
source, id, title, page, media URL, rights status and the field it came from, credit,
retrieval time, size and sha256. The cut list refers to footage by that key.

Rights policy: public domain, CC0 and the Creative Commons licences that can be cut (BY, BY-SA,
NC) are fetched, and the ledger keeps each licence and credit for the film's end credits.
pd-claimed and licences marked `claimed` (an uploader's statement, not an institution's or the
author's) are fetched only with --accept-claimed, after you have looked at the item and judged
the claim plausible (an old government or educational film with no copyright notice, say).
No-derivatives, all-rights-reserved and unclear items are refused; there is no switch for them.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
if os.name == "nt":
    import msvcrt
else:
    import fcntl

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import afm_sources as S  # noqa: E402

OK = set(S.USABLE)


def read_ledger(lp):
    return {e["key"]: e for e in json.load(open(lp))} if os.path.exists(lp) else {}


def add_to_ledger(lp, entry):
    """Lock, re-read and merge, so fetches running side by side never drop each other's entries."""
    with open(lp + ".lock", "a+b") as lk:
        if os.name == "nt":
            lk.seek(0)
            msvcrt.locking(lk.fileno(), msvcrt.LK_LOCK, 1)
        else:
            fcntl.flock(lk, fcntl.LOCK_EX)
        have = read_ledger(lp)
        have[entry["key"]] = entry
        tmp = lp + ".tmp"
        with open(tmp, "w") as f:
            json.dump(list(have.values()), f, indent=1)
        os.replace(tmp, lp)
        # Closing the descriptor releases the lock on both platforms.
    return have


def key_for(rec):
    k = re.sub(r"[^A-Za-z0-9]+", "-", f"{rec['source']}-{rec['id']}").strip("-")
    return k[:80]


def direct_record(source, ident, kind):
    if source == "ia":
        return S._rec("ia", ident, kind, ident, page=f"https://archive.org/details/{ident}")
    if source == "loc":
        return S._rec("loc", ident, kind, ident, page=f"https://www.loc.gov/item/{ident}/")
    if source == "nasa":
        r = S._rec("nasa", ident, kind, ident, page=f"https://images.nasa.gov/details/{ident}",
                   status="pd", basis="NASA media (US government work; not copyrighted in the US)", credit="NASA")
        r["extra"]["collection"] = f"https://images-assets.nasa.gov/{kind}/{urllib.parse.quote(ident)}/collection.json"
        return r
    if source in ("svs", "dvids"):
        return S._rec(source, ident, kind, ident, page=f"https://svs.gsfc.nasa.gov/{ident}/" if source == "svs" else "",
                      status="pd", basis="resolved from the item")
    if source == "rijks":
        return S._rec("rijks", ident, "image", ident, page=f"https://id.rijksmuseum.nl/{ident}")
    if source == "met":
        o = S._get(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{ident}")
        return S._rec("met", ident, "image", o.get("title", ""), date=o.get("objectDate", ""),
                      page=o.get("objectURL", ""), media=o.get("primaryImage") or None,
                      status="cc0" if o.get("isPublicDomain") else "restricted",
                      basis=f"The Met Open Access (isPublicDomain: {o.get('isPublicDomain')})",
                      credit="; ".join(filter(None, [o.get("artistDisplayName"), "The Metropolitan Museum of Art"])))
    if source == "commons":
        t = ident if ident.startswith("File:") else "File:" + ident
        d = S._get("https://commons.wikimedia.org/w/api.php?" + S._q({
            "action": "query", "format": "json", "titles": t, "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata",
            "iiurlwidth": S.COMMONS_STEP, "iiextmetadatafilter": S.COMMONS_META}))
        p = next(iter(d["query"]["pages"].values()))
        ii = (p.get("imageinfo") or [{}])[0]
        st, basis, lic = S._commons_rights(ii.get("extmetadata") or {})
        kind_c = S._commons_kind(ii.get("mime", ""))
        return S._rec("commons", t[5:], kind_c, t[5:], page=ii.get("descriptionurl", ""),
                      media=S.commons_media(ii, kind_c), status=st, basis=basis, **lic,
                      credit=S._text((ii.get("extmetadata") or {}).get("Artist")))
    sys.exit(f"--id lookups support ia, loc, nasa, svs, dvids, rijks, met and commons; for {source}, "
             f"search first and fetch by number")


_last_host = {}


def download(url, dest, max_mb, tries=5):
    host = urllib.parse.urlparse(url).netloc
    for i in range(tries):
        wait = 2.0 - (time.time() - _last_host.get(host, 0))
        if wait > 0:
            time.sleep(wait)  # be gentle with one host
        try:
            out = _download(url, dest, max_mb)
            _last_host[host] = time.time()
            return out
        except Truncated as e:
            _last_host[host] = time.time()
            if i < tries - 1:
                print(f"   {e}; trying again", file=sys.stderr)
                time.sleep(5.0 * 2 ** i)
                continue
            raise
        except urllib.error.HTTPError as e:
            _last_host[host] = time.time()
            if e.code in (429, 500, 502, 503, 504) and i < tries - 1:
                delay = float(e.headers.get("Retry-After") or 0) or 5.0 * 2 ** i
                delay = min(delay, 120)
                print(f"   {e.code} from {host}; waiting {delay:.0f}s", file=sys.stderr)
                time.sleep(delay)
                continue
            raise


class Truncated(Exception):
    pass


def whole(path, kind):
    """None if a sound or video file plays to the end its header promises, else what is wrong.
    Streaming servers often send no length, so a cut-off file can arrive looking complete."""
    if kind not in ("audio", "video"):
        return None
    pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=bit_rate,codec_type",
                         "-of", "json", path], capture_output=True, text=True)
    try:
        info = json.loads(pr.stdout or "{}")
        dur = float(info.get("format", {}).get("duration") or 0)
    except ValueError:
        return "ffprobe could not read it"
    if not dur:
        return "no duration: not a playable file"
    size = os.path.getsize(path)
    if kind == "audio":  # cheap to decode: compare what plays with what the header claims
        sec = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "a:0",
                              "-show_entries", "stream=nb_read_packets,sample_rate", "-of", "csv=p=0", path],
                             capture_output=True, text=True).stdout.strip().split(",")
        try:
            rate, packets = float(sec[0]), float(sec[1])
            played = packets * (1152 if rate >= 32000 else 576) / rate  # samples per MP3 frame
        except (ValueError, IndexError):
            played = None
        if played is not None and path.lower().endswith(".mp3") and played < 0.8 * dur:
            return f"plays {played:.0f}s of the {dur:.0f}s its header promises"
    rates = [int(s_.get("bit_rate") or 0) for s_ in info.get("streams", [])]
    need = sum(rates) * dur / 8
    if need and size < 0.5 * need:
        return f"{size / 2**20:.1f} MB where {dur:.0f}s at its bitrate needs about {need / 2**20:.1f} MB"
    return None


def _download(url, dest, max_mb):
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise S.SourceError("Expected a web media URL")
    req = urllib.request.Request(url, headers={"User-Agent": S.UA, "Accept": "*/*"})
    h = hashlib.sha256()
    n = 0
    tmp = dest + ".part"
    with urllib.request.urlopen(req, timeout=120) as r:
        ctype = r.headers.get("Content-Type", "")
        if ctype.startswith("text/html"):
            raise S.SourceError(f"the link gave a web page, not a file ({url[:100]}); open the item page and pick the file")
        total = int(r.headers.get("Content-Length") or 0)
        if total and total > max_mb * 2 ** 20:
            raise S.SourceError(f"{total / 2**20:.0f} MB is over --max-mb {max_mb}; raise it if you mean it")
        with open(tmp, "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                if n + len(b) > max_mb * 2 ** 20:
                    f.close()
                    os.remove(tmp)
                    raise S.SourceError(f"Download exceeds {max_mb} MB")
                f.write(b)
                h.update(b)
                n += len(b)
                if total > (64 << 20) and n % (64 << 20) < (1 << 20):
                    print(f"   {n / 2**20:.0f}/{total / 2**20:.0f} MB", file=sys.stderr)
    if total and n < total:
        os.remove(tmp)
        raise Truncated(f"cut off at {n / 2**20:.1f} of {total / 2**20:.1f} MB")
    os.replace(tmp, dest)
    return n, h.hexdigest(), ctype


def ext_for(url, ctype, kind):
    path = urllib.parse.urlparse(url).path
    ext = os.path.splitext(path)[1].lower()
    if ext and len(ext) <= 5 and ext not in (".php",):
        return ext
    return {"image/jpeg": ".jpg", "image/png": ".png", "image/tiff": ".tif", "video/mp4": ".mp4",
            "audio/mpeg": ".mp3", "video/webm": ".webm"}.get(ctype.split(";")[0], {"image": ".jpg", "video": ".mp4", "audio": ".mp3"}[kind])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results", nargs="?", help="results.json from search.py")
    ap.add_argument("numbers", nargs="*", type=int)
    ap.add_argument("--source")
    ap.add_argument("--id")
    ap.add_argument("--kind", default="video", choices=("video", "image", "audio"))
    ap.add_argument("--dir", default="footage")
    ap.add_argument("--accept-claimed", action="store_true", help="fetch pd-claimed items you have checked")
    ap.add_argument("--max-mb", type=float, default=3000)
    ap.add_argument("--refresh", action="store_true", help="download again even if the ledger has it")
    a = ap.parse_args()

    missing = []
    if a.source and a.id:
        recs = [direct_record(a.source, a.id, a.kind)]
    elif a.results and a.numbers:
        allr = {r["n"]: r for r in json.load(open(a.results))}
        recs = [allr[n] for n in a.numbers if n in allr]
        missing = [n for n in a.numbers if n not in allr]
        if missing:
            print(f"no such numbers in {a.results}: {missing}", file=sys.stderr)
    else:
        sys.exit("give results.json and numbers, or --source and --id")

    os.makedirs(a.dir, exist_ok=True)
    lp = os.path.join(a.dir, "ledger.json")
    have = read_ledger(lp)
    succeeded = 0
    for rec in recs:
        try:
            if rec.get("media") is None or rec["source"] in S.ALWAYS_RESOLVE:
                rec = S.resolve(rec)
        except S.SourceError as e:
            print(f"✗ {rec['source']} {rec['id']}: could not read the item: {e}")
            continue
        st = rec["rights"]["status"]
        claimed = S.needs_accept(rec["rights"])
        if (st not in OK and st != "pd-claimed") or (claimed and not a.accept_claimed):
            why = ("an uploader's claim, not the institution's or the author's; look at the item, then rerun with "
                   "--accept-claimed") if claimed and st in OK | {"pd-claimed"} else {
                "nd": "no-derivatives licence: it can't be cut or graded",
                "unclear": "no clear public-domain statement or open licence",
                "restricted": "all rights reserved, or a rights warning"}.get(st, st)
            print(f"✗ {rec['source']} {rec['id']} refused ({st}: {why}). Basis: {rec['rights']['basis']}")
            continue
        if not rec.get("media"):
            print(f"✗ {rec['source']} {rec['id']}: no downloadable file found; open {rec['page']}")
            continue
        key = key_for(rec)
        folder = os.path.join(a.dir, key)
        os.makedirs(folder, exist_ok=True)
        if key in have and os.path.exists(have[key]["file"]) and not a.refresh:
            succeeded += 1
            print(f"= {key} already here: {have[key]['file']}")
            continue
        url = rec["media"]
        print(f"↓ {key}  {rec['title'][:60]}")
        try:
            tmpname = os.path.join(folder, "download")
            n, sha, ctype = download(url, tmpname, a.max_mb)
        except Exception as e:  # noqa: BLE001
            print(f"✗ {key}: {e}")
            continue
        final = os.path.join(folder, key + ext_for(url, ctype, rec["kind"]))
        staging = tmpname + ".pending" + os.path.splitext(final)[1]
        os.replace(tmpname, staging)
        bad = whole(staging, rec["kind"])
        if bad:
            os.remove(staging)
            print(f"✗ {key}: the download is incomplete ({bad}); try again later, or fetch it from its page")
            continue
        os.replace(staging, final)
        entry = {"key": key, "file": final, "kind": rec["kind"], "source": rec["source"],
                 "library": S.NAMES[rec["source"]], "id": rec["id"], "title": rec["title"], "date": rec["date"],
                 "page": rec["page"], "media": url, "rights": rec["rights"], "credit": rec["credit"],
                 "accepted_claim": claimed, "retrieved": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                 "bytes": n, "sha256": sha}
        have = add_to_ledger(lp, entry)
        succeeded += 1
        lic = rec["rights"].get("licence")
        need = {"by": "credit it", "by-sa": "credit it; the film takes the same licence",
                "nc": "credit it; not for promotion or paid work"}.get(st)
        print(f"✓ {key}: {n / 2**20:.1f} MB → {final}  [{st}{' ' + lic if lic else ''}: "
              f"{need or rec['rights']['basis'][:90]}]")
    print(f"ledger: {lp} ({len(read_ledger(lp))} items)")
    if succeeded != len(recs) or not recs or (a.numbers and missing):
        sys.exit("One or more selections failed. Check the ledger before cutting.")


if __name__ == "__main__":
    main()
