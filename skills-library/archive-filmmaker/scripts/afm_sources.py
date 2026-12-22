"""Search the open libraries and normalise what they return.

Every record looks like this:
  {"source": "ia", "id": "Crystals1958", "kind": "video", "title": "...", "date": "1958",
   "page": "<human page>", "media": "<file URL or None until resolved>", "preview": "<thumb URL>",
   "rights": {"status": "...", "basis": "<the field it came from>", "licence": "CC BY 4.0",
              "licence_url": "https://...", "claimed": false},
   "credit": "<creator / institution>", "extra": {...}}

Rights statuses:
  pd          the institution says public domain (or no known restrictions)
  cc0         released under CC0
  pd-claimed  an uploader, not an institution, says public domain or CC0 (Internet Archive, Commons) - check it
  by          Creative Commons Attribution: use it, credit it
  by-sa       Attribution-ShareAlike: use it, credit it, and the finished film carries the same licence
  nc          NonCommercial (with or without BY/SA): fine for art films, not for promotion or paid work
  nd          NoDerivatives: can't be cut, graded or edited, so never used
  unclear     nothing says either way, or the statement is ambiguous
  restricted  all rights reserved, or a rights warning

`claimed` is true when a licence comes from an uploader who may not be its author (an Internet
Archive upload outside the curated collections, a Flickr photo via Openverse). Like pd-claimed,
such items are fetched only after a look and --accept-claimed.

Only the standard library is used, so this runs anywhere Python 3.9+ does.
"""
from __future__ import annotations

import csv
import io
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = os.environ.get(
    "AFM_USER_AGENT",
    "archive-filmmaker/1.1 (archive film research; set AFM_USER_AGENT to add your contact)",
)
CACHE = Path(os.environ.get("AFM_CACHE", Path.home() / ".cache" / "archive-filmmaker"))
KINDS = ("video", "image", "audio")
SOURCES = ("commons", "europeana", "ia", "loc", "si", "rijks", "met", "nypl", "nasa", "nga",
           "svs", "aic", "cma", "wellcome", "dvids", "openverse", "freesound")
NAMES = {
    "commons": "Wikimedia Commons", "europeana": "Europeana", "ia": "Internet Archive",
    "loc": "Library of Congress", "si": "Smithsonian Open Access", "rijks": "Rijksmuseum",
    "met": "The Met", "nypl": "New York Public Library", "nasa": "NASA Image Library",
    "nga": "National Gallery of Art", "svs": "NASA Scientific Visualization Studio",
    "aic": "Art Institute of Chicago", "cma": "Cleveland Museum of Art", "wellcome": "Wellcome Collection",
    "dvids": "DVIDS (U.S. Department of Defense)", "openverse": "Openverse", "freesound": "Freesound",
}
# What each library can give: used to skip pointless calls. The first is what "any" searches.
OFFERS = {
    "commons": KINDS, "europeana": KINDS, "ia": KINDS, "loc": KINDS, "si": ("image", "video"),
    "rijks": ("image",), "met": ("image",), "nypl": ("image",), "nasa": KINDS, "nga": ("image",),
    "svs": ("video", "image"), "aic": ("image",), "cma": ("image",), "wellcome": ("image",),
    "dvids": KINDS, "openverse": ("image", "audio"), "freesound": ("audio",),
}
# Free keys some libraries need. Without one, "all" skips those direct calls.
NEEDS_KEY = {"nypl": "NYPL_API_TOKEN", "dvids": "DVIDS_API_KEY", "freesound": "FREESOUND_API_KEY"}
# Statuses fetch.py takes without a switch; pd-claimed and claimed licences need --accept-claimed.
USABLE = ("pd", "cc0", "by", "by-sa", "nc")
# Sort order in result lists: the freest first.
RANK = {"pd": 0, "cc0": 0, "by": 1, "pd-claimed": 2, "by-sa": 2, "nc": 3, "unclear": 4, "nd": 5, "restricted": 5}


def missing_key(source):
    env = NEEDS_KEY.get(source)
    return env if env and not os.environ.get(env, "").strip() else None


class SourceError(Exception):
    pass


# ---------------------------------------------------------------- http

def _get(url: str, *, headers: dict | None = None, timeout: int = 60, tries: int = 4, raw: bool = False):
    h = {"User-Agent": UA, "Accept": "application/json"}
    h.update(headers or {})
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
                body = r.read()
                return body if raw else json.loads(body.decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 500, 502, 503, 504) and i < tries - 1:
                wait = float(e.headers.get("Retry-After") or 0) or 2.0 * (i + 1) ** 2
                time.sleep(min(wait, 30))
                continue
            raise SourceError(f"{e.code} {e.reason} for {urllib.parse.urlsplit(url).hostname}") from None
        except (urllib.error.URLError, TimeoutError, http.client.IncompleteRead, json.JSONDecodeError) as e:
            last = e
            if i < tries - 1:
                time.sleep(2.0 * (i + 1))
                continue
    raise SourceError(f"{type(last).__name__}: {last} for {urllib.parse.urlsplit(url).hostname}")


def _q(params: dict) -> str:
    return urllib.parse.urlencode(params, doseq=True)


def _first(x):
    if isinstance(x, list):
        return x[0] if x else None
    return x


def _text(x) -> str:
    if x is None:
        return ""
    if isinstance(x, list):
        return "; ".join(_text(i) for i in x if i)
    if isinstance(x, dict):
        return _text(x.get("value") or x.get("@value") or x.get("content") or "")
    return re.sub(r"<[^>]+>", " ", str(x)).strip()


def _rec(source, id_, kind, title, *, date="", page="", media=None, preview=None,
         status="unclear", basis="", credit="", licence=None, licence_url=None, claimed=False,
         attribution=None, **extra):
    rights = {"status": status, "basis": basis[:300]}
    if licence:
        rights["licence"] = licence
    if licence_url:
        rights["licence_url"] = licence_url
    if claimed:
        rights["claimed"] = True
    if attribution:
        rights["attribution"] = _text(attribution)[:400]  # a ready-made credit line from the library
    return {"source": source, "id": str(id_), "kind": kind, "title": _text(title)[:300],
            "date": _text(date)[:40], "page": page, "media": media, "preview": preview,
            "rights": rights, "credit": _text(credit)[:200], "extra": extra}


def needs_accept(rights):
    return rights.get("status") == "pd-claimed" or bool(rights.get("claimed"))


_CC_URL = re.compile(r"creativecommons\.org/licen[cs]es/([a-z-]+)/(\d(?:\.\d)?)(/igo)?", re.I)
_CC_SHORT = re.compile(r"\bcc[- ]?(by(?:[- ](?:nc|nd|sa))*)(?:[- ](\d(?:\.\d)?))?(?:[- ](igo))?", re.I)
_CC_WORDS = re.compile(r"attribution((?:[- ](?:non-?commercial|no-?derivatives|no-?derivs|share-?alike))*)"
                       r"(?:\s+(\d\.\d))?", re.I)


def _cc_status(terms):
    if "nd" in terms:
        return "nd"
    if "nc" in terms:
        return "nc"
    if "sa" in terms:
        return "by-sa"
    return "by"


def cc_licence(text):
    """Read a Creative Commons licence from a URL, a short name ("CC BY-SA 4.0", "cc-by-nc-3.0")
    or a label ("Attribution-NonCommercial 4.0 International"). Returns (status, name, url) or None.
    CC0 and the Public Domain Mark are handled too; GFDL counts as share-alike."""
    s = (text or "").strip()
    low = s.lower()
    if not low:
        return None
    if "publicdomain/zero" in low or re.search(r"\bcc[- ]?0\b|cc[- ]?zero", low):
        return "cc0", "CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/"
    if "publicdomain/mark" in low or re.fullmatch(r"pdm|public domain mark.*", low):
        return "pd", "Public Domain Mark", "https://creativecommons.org/publicdomain/mark/1.0/"
    if "gfdl" in low or "gnu free documentation" in low:
        return "by-sa", "GFDL", "https://www.gnu.org/licenses/fdl-1.3.html"
    terms, ver, igo = None, "", False
    m = _CC_URL.search(low)
    if m:
        terms, ver, igo = m.group(1).split("-"), m.group(2), bool(m.group(3))
    else:
        m = _CC_SHORT.search(low)
        if m:
            terms = re.split(r"[- ]", m.group(1))
            ver, igo = m.group(2) or "", bool(m.group(3))
        else:
            m = _CC_WORDS.search(low)
            if m and ("creative commons" in low or "(cc" in low or low.startswith("attribution")):
                mods = m.group(1)
                terms = ["by"] + [t for t, w in (("nc", "commercial"), ("nd", "deriv"), ("sa", "share")) if w in mods]
                ver = m.group(2) or ""
    if not terms or terms[0] != "by":
        return None
    terms = [t for t in terms if t in ("by", "nc", "nd", "sa")]
    name = "CC " + "-".join(t.upper() for t in terms) + (f" {ver}" if ver else "") + (" IGO" if igo else "")
    url = f"https://creativecommons.org/licenses/{'-'.join(terms)}/{ver or '4.0'}/" + ("igo/" if igo else "")
    if m and m.re is _CC_URL:
        url = "https://" + low[m.start():m.end()].rstrip("/") + "/"
    return _cc_status(terms), name, url


def _rights_from_text(t: str, pd_status: str = "pd"):
    """Read a free-text rights statement conservatively."""
    s = (t or "").lower()
    if not s:
        return "unclear", ""
    if any(w in s for w in ("not evaluated", "may be protected", "permission", "copyrighted",
                            "rights reserved", "restricted", "contact the", "licen")):
        if "public domain" not in s and "no known restrictions" not in s:
            return "unclear", t
    if "cc0" in s or "creative commons zero" in s:
        return "cc0", t
    if "public domain" in s or "no known restrictions" in s or "no known copyright" in s:
        return pd_status, t
    return "unclear", t


def _rights_from_uri(u: str):
    """(status, basis, licence fields) from a rights URI."""
    s = (u or "").lower()
    if "publicdomain/zero" in s:
        return "cc0", u, {"licence": "CC0 1.0", "licence_url": u}
    if "publicdomain/mark" in s or "licenses/publicdomain" in s or "rightsstatements.org/vocab/nkc" in s:
        return "pd", u, {}
    if "noc-us" in s:  # rightsstatements.org No Copyright - United States
        return "pd", u + " (no copyright in the United States only)", {}
    if not s:
        return "unclear", "", {}
    cc = cc_licence(u)
    if cc:
        return cc[0], u, {"licence": cc[1], "licence_url": cc[2]}
    return "restricted", u, {}


# ---------------------------------------------------------------- Wikimedia Commons

_COMMONS_FILETYPE = {"video": "filetype:video", "image": "filetype:bitmap", "audio": "filetype:audio", "any": ""}


def _commons_rights(em: dict):
    """(status, basis, licence fields). A public-domain template is the uploader's legal judgement,
    so it stays PD?. A CC licence is normally the author's own grant ("own work") or a reviewed
    import from Flickr, checked by Commons volunteers: used as stated."""
    lic = _text(em.get("License")).lower()
    short = _text(em.get("LicenseShortName"))
    url = _text(em.get("LicenseUrl"))
    cr = _text(em.get("Copyrighted")).lower()
    basis = f"Commons licence: {short or lic or 'none given'}"
    if lic in ("pd", "cc0") or short.lower().startswith(("public domain", "pd", "cc0")) or cr == "false":
        return "pd-claimed", basis, {}
    cc = cc_licence(url) or cc_licence(short) or cc_licence(lic)
    if cc:
        status = "pd-claimed" if cc[0] in ("pd", "cc0") else cc[0]
        return status, basis, {"licence": cc[1], "licence_url": url or cc[2],
                               "attribution": _text(em.get("Attribution")) or None}
    return "unclear", basis, {}


def _commons_kind(mime: str):
    m = (mime or "").split("/")[0]
    return {"video": "video", "image": "image", "audio": "audio", "application": "video"}.get(m, "image")


# Wikimedia only serves standard thumbnail widths to tools (20 … 1280, 1920, 3840 px) and rate-limits
# downloads of originals; a 3840-px rendition is plenty for 4K frames and is what we ask for.
COMMONS_STEP = 3840


def commons_media(ii, kind):
    if kind == "image" and ii.get("thumburl") and (ii.get("width") or 0) > COMMONS_STEP:
        return ii["thumburl"]
    return ii.get("url")


COMMONS_META = ("LicenseShortName|License|LicenseUrl|Copyrighted|UsageTerms|Attribution|AttributionRequired|"
                "Artist|DateTimeOriginal|Credit|ImageDescription")


def search_commons(query, kind="any", limit=10):
    q = f"{query} {_COMMONS_FILETYPE.get(kind, '')}".strip()
    d = _get("https://commons.wikimedia.org/w/api.php?" + _q({
        "action": "query", "format": "json", "generator": "search", "gsrsearch": q, "gsrnamespace": 6,
        "gsrlimit": min(limit, 50), "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata",
        "iiurlwidth": COMMONS_STEP,
        "iiextmetadatafilter": COMMONS_META}))
    pages = sorted((d.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    out = []
    for p in pages:
        ii = _first(p.get("imageinfo")) or {}
        em = ii.get("extmetadata") or {}
        mime = ii.get("mime", "")
        k = _commons_kind(mime)
        if kind != "any" and k != kind:
            continue
        status, basis, lic = _commons_rights(em)
        out.append(_rec("commons", p.get("title", "").removeprefix("File:"), k, p.get("title", "").removeprefix("File:"),
                        date=_text(em.get("DateTimeOriginal")), page=ii.get("descriptionurl", ""),
                        media=commons_media(ii, k), preview=ii.get("thumburl"), status=status, basis=basis, **lic,
                        credit=_text(em.get("Artist")) or _text(em.get("Credit")),
                        mime=mime, width=ii.get("width"), height=ii.get("height"),
                        duration=ii.get("duration"), bytes=ii.get("size"),
                        description=_text(em.get("ImageDescription"))[:300]))
    return out[:limit]


# ---------------------------------------------------------------- Europeana

def search_europeana(query, kind="any", limit=10):
    key = os.environ.get("EUROPEANA_API_KEY", "api2demo")
    qf = {"video": "TYPE:VIDEO", "image": "TYPE:IMAGE", "audio": "TYPE:SOUND"}.get(kind)
    # open = PD, CC0, BY, BY-SA; restricted adds the NC and ND licences (ND is refused at fetch)
    params = {"wskey": key, "query": query, "rows": min(limit * 2, 100), "reusability": "open,restricted",
              "media": "true", "profile": "rich"}
    if qf:
        params["qf"] = qf
    d = _get("https://api.europeana.eu/record/v2/search.json?" + _q(params))
    out = []
    for it in d.get("items", []):
        status, basis, lic = _rights_from_uri(_first(it.get("rights")) or "")
        k = {"VIDEO": "video", "IMAGE": "image", "SOUND": "audio"}.get(it.get("type", ""), "image")
        out.append(_rec("europeana", it.get("id", "").strip("/"), k, _first(it.get("title")) or "",
                        date=_first(it.get("year")) or "", page=it.get("guid", "").split("?")[0],
                        media=_first(it.get("edmIsShownBy")), preview=_first(it.get("edmPreview")),
                        status=status, basis=f"Europeana rights: {basis}" if basis else "", **lic,
                        credit="; ".join(filter(None, [_text(it.get("dcCreator")), _text(it.get("dataProvider"))])),
                        provider=_text(it.get("dataProvider"))))
    out.sort(key=lambda r: RANK.get(r["rights"]["status"], 9))  # the freest first
    return out[:limit]


# ---------------------------------------------------------------- Internet Archive

# Collections whose public-domain statements come from the archivist, not a casual uploader.
# A/V Geeks collects prints and marks its own uploads free, and some of those have a copyright
# line in their titles, so its marks are a claim to check. Its dates still count for age (below).
IA_TRUSTED = {"prelinger", "fedflix", "nasa"}
IA_DATED = IA_TRUSTED | {"avgeeks"}
_IA_MEDIATYPE = {"video": "movies", "audio": "audio", "image": "image"}


def _ia_rights(meta: dict):
    lic = _text(meta.get("licenseurl"))
    rights = _text(meta.get("rights"))
    cols = {c.lower() for c in (meta.get("collection") if isinstance(meta.get("collection"), list)
                                 else [meta.get("collection") or ""])}
    ident = str(meta.get("identifier", ""))
    trusted = bool(cols & IA_TRUSTED) or ident.startswith("gov.archives.")
    dated = trusted or bool(cols & IA_DATED)
    licfields = {}
    if lic:
        status, basis, licfields = _rights_from_uri(lic)
    else:
        status, basis = _rights_from_text(rights)
    if status in ("pd", "cc0") and not trusted:
        status = "pd-claimed"  # uploaders set these fields; a CC0 tag on a 1971 feature film was seen
    if status in ("by", "by-sa", "nc") and not trusted:
        licfields["claimed"] = True  # likewise: the uploader may not be the author
    if not lic and status == "unclear" and ident.startswith("gov.archives."):
        status, basis = "pd", "US National Archives upload (US federal government work)"
    real = sorted(c for c in cols if c and not c.startswith("fav-"))  # fav-* are visitors' favourites lists
    where = f"collections: {', '.join(real)[:80]}"
    if status == "unclear" and dated:
        # Many later Prelinger uploads carry no licence field. Age decides those: US works published
        # more than 95 years ago are public domain (1930 works entered it on 1 January 2026).
        yr = re.search(r"\b(1[89]\d\d)\b", _text(meta.get("date") or meta.get("year") or ""))
        cutoff = time.gmtime().tm_year - 95
        if yr and int(yr.group(1)) < cutoff:
            return "pd-claimed", (f"dated {yr.group(1)}, no licence field: US works published before {cutoff} are "
                                  f"public domain; check the date and that it was published in the US; " + where), {}
    return status, (f"IA licenseurl: {lic}; " if lic else (f"IA rights: {rights[:120]}; " if rights else "")) + where, licfields


# Where old educational, industrial and government films live on the Internet Archive. Anyone can
# upload and mark a file public domain, and for words like "memory" or "brain" those uploads bury
# the films, so film searches look only here unless asked to look everywhere.
IA_FILM_COLLECTIONS = ("prelinger", "avgeeks", "fedflix", "ephemera", "nasa", "usnationalarchives",
                       "academic_films", "educationalfilms")


def search_ia(query, kind="video", limit=10, strict=True, scope="auto", *, obscure=False):
    """scope: "films" = the curated film collections (default for video); "marked" = anything with
    a public-domain mark or in a trusted collection; strict=False = no rights pre-filter at all."""
    mt = _IA_MEDIATYPE.get(kind, "movies")
    q = f"({query}) AND mediatype:{mt}"
    if scope == "auto":
        scope = "films" if mt == "movies" else "marked"
    if strict and scope == "films":
        extra = ""
        if obscure:
            # Keep the same rights checks for family collections outside the usual film shelves.
            extra = (' OR identifier:ALCF* OR title:"home movie" OR title:"home movies"'
                     ' OR title:outtakes OR title:"sales training" OR title:"educational film"')
        q += f" AND (collection:({' OR '.join(IA_FILM_COLLECTIONS)}) OR identifier:gov.archives*{extra})"
    elif strict:
        q += (" AND (licenseurl:*publicdomain* OR licenseurl:*licenses/by* "
              "OR collection:(prelinger OR fedflix OR avgeeks) OR identifier:gov.archives*)")
    fields = ["downloads", "description", "subject"] if obscure else []
    d = _get("https://archive.org/advancedsearch.php?" + _q({
        "q": q, "fl[]": ["identifier", "title", "year", "date", "licenseurl", "collection", "rights", "creator", "mediatype"] + fields,
        "rows": min(limit, 100), "output": "json"}))
    out = []
    if d.get("error"):
        raise SourceError("Internet Archive search failed")
    for doc in d.get("response", {}).get("docs", []):
        status, basis, lic = _ia_rights(doc)
        metadata = {}
        if obscure:
            if "stream_only" in (_text(doc.get("collection")) or "").split("; "):
                continue
            metadata["catalogue_description"] = _text(doc.get("description"))[:30000]
            metadata["catalogue_subject"] = _text(doc.get("subject"))[:500]
            count = str(doc.get("downloads", ""))
            if re.fullmatch(r"[0-9]{1,18}", count):
                metadata["downloads"] = int(count)
        ident = doc["identifier"]
        out.append(_rec("ia", ident, kind if kind != "any" else {"movies": "video"}.get(doc.get("mediatype"), doc.get("mediatype", "video")),
                        doc.get("title", ident), date=doc.get("year") or doc.get("date", ""),
                        page=f"https://archive.org/details/{ident}", media=None,
                        preview=f"https://archive.org/services/img/{ident}", status=status, basis=basis, **lic,
                        credit=_text(doc.get("creator")), **metadata))
    return out


_IA_VIDEO_FORMATS = ("MPEG2", "MPEG4", "h.264", "h.264 IA", "512Kb MPEG4", "Ogg Video", "Cinepack", "QuickTime",
                     "Matroska", "WebM", "MPEG1")


def resolve_ia(rec):
    m = _get(f"https://archive.org/metadata/{urllib.parse.quote(rec['id'])}")
    meta = m.get("metadata", {})
    status, basis, lic = _ia_rights(meta)
    rec["rights"] = {"status": status, "basis": basis, **{k: v for k, v in lic.items() if v}}
    files = m.get("files", [])
    base = f"https://archive.org/download/{urllib.parse.quote(rec['id'])}/"

    def size(f):
        try:
            return int(f.get("size", 0))
        except ValueError:
            return 0
    want = rec["kind"]
    if want == "video":
        cands = [f for f in files if f.get("format") in _IA_VIDEO_FORMATS or f["name"].lower().endswith(
            (".mp4", ".m4v", ".mpeg", ".mpg", ".mov", ".ogv", ".webm", ".mkv", ".avi"))]
        # the original scan is best; among originals, the largest
        orig = [f for f in cands if f.get("source") == "original"]
        pick = max(orig or cands, key=size, default=None)
    elif want == "audio":
        cands = [f for f in files if f["name"].lower().endswith((".flac", ".wav", ".mp3", ".ogg"))]
        pick = max(cands, key=lambda f: (f["name"].lower().endswith((".flac", ".wav")), size(f)), default=None)
    else:
        cands = [f for f in files if f["name"].lower().endswith((".jpg", ".jpeg", ".png", ".tif", ".tiff"))]
        pick = max(cands, key=size, default=None)
    rec["media"] = base + urllib.parse.quote(pick["name"]) if pick else None
    rec["extra"].update({"file": pick and pick["name"], "bytes": pick and size(pick),
                         "files": [f["name"] for f in cands][:20],
                         "description": _text(meta.get("description"))[:400]})
    rec["title"] = _text(meta.get("title")) or rec["title"]
    rec["date"] = _text(meta.get("year") or meta.get("date")) or rec["date"]
    return rec


# ---------------------------------------------------------------- Library of Congress

_LOC_FORMAT = {"video": "online-format:video", "image": "online-format:image", "audio": "online-format:audio"}


# Search, resolve and fetch share one budget within each command. A denial is
# terminal for this library in this run. Do not hammer it for each remaining item.
_loc_next = 0.0
_loc_paused = None


def _loc_json(url, field, timeout):
    global _loc_next, _loc_paused
    if _loc_paused:
        raise SourceError(_loc_paused)
    delay = _loc_next - time.monotonic()
    if delay > 0:
        time.sleep(delay)
    _loc_next = time.monotonic() + 3.1
    try:
        data = _get(url, timeout=timeout, tries=1)
    except SourceError as e:
        code = str(e).split(" ", 1)[0]
        if code in ("403", "429"):
            why = "declined this request" if code == "403" else "rate limited requests"
            _loc_paused = f"Library of Congress {why} (HTTP {code}). Paused for this run. No API key required."
            raise SourceError(_loc_paused) from None
        if code.startswith(("JSONDecodeError", "IncompleteRead", "TimeoutError")):
            _loc_paused = "Library of Congress did not send complete JSON. Paused for this run."
            raise SourceError(_loc_paused) from None
        raise
    if not isinstance(data, dict) or field not in data:
        raise SourceError("Library of Congress returned an unexpected response.")
    return data


def search_loc(query, kind="any", limit=10):
    params = {"q": query, "fo": "json", "c": min(limit * 2, 100), "at": "results"}
    if kind in _LOC_FORMAT:
        params["fa"] = _LOC_FORMAT[kind]
    d = _loc_json("https://www.loc.gov/search/?" + _q(params), "results", timeout=30)
    out = []
    for r in d.get("results", []):
        url = r.get("url") or str(r.get("id", "")).replace("http://", "https://")
        if "/item/" not in url and "/resource/" not in url:
            continue  # collections, web pages, articles
        fmts = r.get("online_format") or []
        k = kind if kind != "any" else ("video" if "video" in fmts else "audio" if "audio" in fmts else "image")
        out.append(_rec("loc", url.rstrip("/").split("/")[-1], k, r.get("title", ""), date=r.get("date", ""),
                        page=url, media=None, preview=(r.get("image_url") or [None])[-1],
                        status="unclear", basis="LoC: rights not read yet (resolve)",
                        credit="; ".join((r.get("contributor") or [])[:2]), original_format=r.get("original_format")))
        if len(out) >= limit:
            break
    return out


def resolve_loc(rec):
    j = _loc_json(rec["page"].rstrip("/") + "/?fo=json", "item", timeout=60)
    item = j.get("item", {})
    rights = _text(item.get("rights_advisory") or item.get("rights") or item.get("rights_information"))
    status, basis = _rights_from_text(rights)
    if status not in ("pd", "cc0") and "jukebox" in rec["page"]:
        # The National Jukebox's "courtesy of Sony/EMI" line is a credit, not a claim. What decides a
        # recording is its date: US sound recordings published more than 100 years ago are public domain
        # (Music Modernization Act; a 1925 record entered it on 1 January 2026), and so are tunes that old.
        # The date here is the recording date, so keep a year's margin for late release.
        yr = re.search(r"\b(1[89]\d\d)\b", _text(item.get("date") or rec.get("date") or ""))
        cutoff = time.gmtime().tm_year - 101
        if yr and int(yr.group(1)) < cutoff:
            status = "pd-claimed"
            basis = (f"recorded {yr.group(1)}: US recordings published before {cutoff + 1} are public domain "
                     f"(Music Modernization Act); the Jukebox's Sony/EMI line is a courtesy credit. "
                     f"Check the date, then --accept-claimed")
    files = []
    for res in j.get("resources", []):
        if res.get("download_restricted"):
            continue
        if res.get("video"):
            files.append(("video/mp4", 10 ** 9, res["video"]))
        if res.get("audio"):
            files.append(("audio/mpeg", 10 ** 9, res["audio"]))
        for group in res.get("files", []):
            for f in group:
                try:
                    px = int(f.get("width") or 0) * int(f.get("height") or 0)
                except ValueError:
                    px = 0
                files.append((f.get("mimetype", ""), px, f.get("url", "")))
    want = {"video": "video/", "audio": "audio/", "image": "image/jpeg"}[rec["kind"]]
    pick = max((f for f in files if f[0].startswith(want)), key=lambda f: f[1], default=None)
    if rec["kind"] == "image":
        # prints and photographs often top out at a 1024-px JPEG, with the full scan only as a TIFF master
        tif = [f for f in files if f[0] == "image/tiff"]
        if tif and (not pick or pick[1] < 2000 * 1500):
            pick = max(tif, key=lambda f: f[1])
        if not pick:
            pick = max((f for f in files if f[0].startswith("image/")), key=lambda f: f[1], default=None)
    rec["media"] = pick[2] if pick else None
    rec["rights"] = {"status": status, "basis": f"LoC rights: {basis[:220]}" if basis else "LoC: no rights statement"}
    rec["extra"]["iiif_manifest"] = item.get("iiif_manifest_url")
    # an item fetched by id alone arrives without its catalogue details
    if not rec.get("title") or rec["title"] == rec["id"]:
        rec["title"] = _text(item.get("title")) or rec["title"]
    if not rec.get("date"):
        rec["date"] = _text(item.get("date"))
    if not rec.get("credit"):
        names = item.get("contributor_names") or item.get("contributors") or []
        rec["credit"] = "; ".join(_text(n) for n in names[:2])
    return rec


# ---------------------------------------------------------------- Smithsonian

def search_si(query, kind="image", limit=10, *, cc0_only=True):
    key = os.environ.get("SI_API_KEY") or os.environ.get("DATA_GOV_API_KEY") or "DEMO_KEY"
    typ = {"image": "Images", "video": "Videos"}.get(kind, "Images")
    # Open metadata does not guarantee that the corresponding media are open.
    q = f"({query}) AND online_media_type:{typ}"
    if cc0_only:
        q += " AND media_usage:CC0"
    d = _get("https://api.si.edu/openaccess/api/v1.0/search?" + _q({
        "q": q, "rows": min(limit * 2, 100), "api_key": key}), timeout=20, tries=1)
    response = d.get("response") or {}
    if not isinstance(response.get("rows"), list):
        raise SourceError("Smithsonian returned an unexpected response.")
    out = []
    for r in response["rows"]:
        c = r.get("content") or {}
        dnr = c.get("descriptiveNonRepeating") or {}
        for m in (dnr.get("online_media") or {}).get("media") or []:
            usage = (m.get("usage") or {}).get("access", "")
            if m.get("type") != typ or (cc0_only and usage != "CC0"):
                continue
            status = "cc0" if usage == "CC0" else "restricted"
            best = next((res.get("url") for res in (m.get("resources") or [])
                         if typ == "Images" and "high-resolution jpeg" in (res.get("label") or "").lower()), None)
            url = best or m.get("content") or ""
            if not url:
                continue
            if "ids.si.edu/ids/deliveryService" in url and "max=" not in url:
                url += "&max=4000"
            out.append(_rec("si", m.get("idsId") or r.get("id"), kind,
                            r.get("title", ""), date=_text((c.get("indexedStructured") or {}).get("date")),
                            page=dnr.get("record_link", ""), media=url,
                            preview=m.get("thumbnail"), status=status,
                            basis=f"Smithsonian usage: {usage or 'not stated'}",
                            credit=f"{dnr.get('data_source', '')}", record=r.get("id")))
            break
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------- Rijksmuseum (Linked Art)

def search_rijks(query, kind="image", limit=10):
    d = _get("https://data.rijksmuseum.nl/search/collection?" + _q({"description": query, "imageAvailable": "true"}))
    out = []
    for it in d.get("orderedItems", [])[:limit]:
        try:
            out.append(resolve_rijks(_rec("rijks", it["id"].rsplit("/", 1)[-1], "image", "", page=it["id"])))
        except SourceError:
            continue
    if not out:  # titles are a separate field; try them too
        d = _get("https://data.rijksmuseum.nl/search/collection?" + _q({"title": query, "imageAvailable": "true"}))
        for it in d.get("orderedItems", [])[:limit]:
            try:
                out.append(resolve_rijks(_rec("rijks", it["id"].rsplit("/", 1)[-1], "image", "", page=it["id"])))
            except SourceError:
                continue
    return out


def resolve_rijks(rec):
    j = _get(f"https://id.rijksmuseum.nl/{rec['id']}", headers={"Accept": "application/ld+json"})
    names, number = [], ""
    for ident in j.get("identified_by", []):
        if ident.get("type") == "Name" and ident.get("content"):
            english = any("300388277" in (l.get("id") or "") for l in ident.get("language", []))
            names.append((not english, ident["content"]))
        if ident.get("type") == "Identifier" and not number:
            number = ident.get("content", "")
    title = sorted(names)[0][1] if names else ""
    media, rights = None, ""
    for so in j.get("subject_of", []):
        for dc in so.get("digitally_carried_by", []):
            for ap in dc.get("access_point", []):
                media = media or ap.get("id")
            for rb in dc.get("referred_to_by", []):
                rights = rights or rb.get("_label", "")
    date = ""
    pb = j.get("produced_by") or {}
    ts = pb.get("timespan") or {}
    for ident in ts.get("identified_by", []):
        date = date or ident.get("content", "")
    status = "pd" if "public domain" in rights.lower() else ("cc0" if "cc0" in rights.lower() else "unclear")
    rr = {"status": status, "basis": f"Rijksmuseum: {rights or 'no rights label'}"}
    cc = cc_licence(rights) if status == "unclear" else None
    if cc:
        rr.update(status=cc[0], licence=cc[1], licence_url=cc[2])
    rec.update(title=title or number, date=date, media=media,
               page=f"https://www.rijksmuseum.nl/en/collection/{number}" if number else rec["page"],
               rights=rr,
               credit="Rijksmuseum, Amsterdam")
    rec["extra"]["object_number"] = number
    return rec


# ---------------------------------------------------------------- The Met

def search_met(query, kind="image", limit=10):
    d = _get("https://collectionapi.metmuseum.org/public/collection/v1.1/search?" + _q({
        "q": query, "hasImages": "true", "limit": min(limit * 3, 60), "offset": 0}))
    out = []
    for oid in (d.get("objectIDs") or []):
        try:
            o = _get(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}")
        except SourceError:
            continue
        if not o.get("isPublicDomain") or not o.get("primaryImage"):
            continue
        out.append(_rec("met", oid, "image", o.get("title", ""), date=o.get("objectDate", ""),
                        page=o.get("objectURL", ""), media=o.get("primaryImage"), preview=o.get("primaryImageSmall"),
                        status="cc0", basis="The Met Open Access (isPublicDomain: true)",
                        credit="; ".join(filter(None, [o.get("artistDisplayName"), "The Metropolitan Museum of Art"])),
                        medium=o.get("medium")))
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------- NYPL

def search_nypl(query, kind="image", limit=10):
    tok = os.environ.get("NYPL_API_TOKEN")
    if not tok:
        raise SourceError("NYPL needs a free API token: sign up at https://api.repo.nypl.org/sign_up, then set NYPL_API_TOKEN")
    d = _get("https://api.repo.nypl.org/api/v2/items/search?" + _q({"q": query, "publicDomainOnly": "true", "per_page": min(limit, 100)}),
             headers={"Authorization": f'Token token="{tok}"'})
    res = (d.get("nyplAPI", {}).get("response", {}) or {}).get("result", []) or []
    if isinstance(res, dict):
        res = [res]
    out = []
    for r in res[:limit]:
        img = r.get("imageID")
        out.append(_rec("nypl", r.get("uuid", img), "image", r.get("title", ""), page=r.get("itemLink", ""),
                        media=f"https://images.nypl.org/index.php?id={img}&t=v" if img else None,
                        preview=f"https://images.nypl.org/index.php?id={img}&t=r" if img else None,
                        status="pd", basis="NYPL Digital Collections, public-domain filter",
                        credit="The New York Public Library"))
    return out


# ---------------------------------------------------------------- NASA

_NASA_FLAGS = re.compile(r"©|copyright|courtesy of|getty|associated press|\bap photo|reuters|used with permission", re.I)


def search_nasa(query, kind="video", limit=10):
    d = _get("https://images-api.nasa.gov/search?" + _q({"q": query, "media_type": kind if kind in KINDS else "image,video"}))
    out = []
    for it in d.get("collection", {}).get("items", [])[:limit]:
        dd = (it.get("data") or [{}])[0]
        text = " ".join(_text(dd.get(k)) for k in ("description", "photographer", "secondary_creator", "keywords"))
        flagged = bool(_NASA_FLAGS.search(text))
        prev = next((l.get("href") for l in it.get("links", []) if l.get("rel") == "preview"), None)
        out.append(_rec("nasa", dd.get("nasa_id", ""), dd.get("media_type", kind), dd.get("title", ""),
                        date=(dd.get("date_created") or "")[:10],
                        page=f"https://images.nasa.gov/details/{urllib.parse.quote(dd.get('nasa_id', ''))}",
                        media=None, preview=prev, status="unclear" if flagged else "pd",
                        basis=("NASA media: the description names a non-NASA rights holder; check it"
                               if flagged else "NASA media (US government work; not copyrighted in the US)"),
                        credit=f"NASA {dd.get('center', '')}".strip(), collection=it.get("href"),
                        description=_text(dd.get("description"))[:300]))
    return out


def resolve_nasa(rec):
    urls = _get(rec["extra"]["collection"])
    urls = [u.replace("http://", "https://") for u in urls]
    order = {"video": ["~orig.mp4", "~large.mp4", "~medium.mp4", "~mobile.mp4", "~orig.mov"],
             "image": ["~orig.jpg", "~orig.png", "~orig.tif", "~large.jpg", "~medium.jpg"],
             "audio": ["~orig.wav", "~orig.mp3", "~128k.mp3"]}.get(rec["kind"], [])
    for suf in order:
        hit = next((u for u in urls if u.endswith(suf)), None)
        if hit:
            rec["media"] = hit
            break
    rec["extra"]["all_files"] = urls[:12]
    return rec


# ---------------------------------------------------------------- National Gallery of Art

_NGA_RAW = "https://raw.githubusercontent.com/NationalGalleryOfArt/opendata/main/data/"


def _nga_csv(name):
    p = CACHE / "nga" / name
    if not p.exists() or time.time() - p.stat().st_mtime > 30 * 86400:
        p.parent.mkdir(parents=True, exist_ok=True)
        print(f"[nga] downloading {name} once (about 90 MB)…", file=sys.stderr)
        body = _get(_NGA_RAW + name, raw=True, timeout=600, headers={"Accept": "*/*"})
        p.write_bytes(body)
    return p


def search_nga(query, kind="image", limit=10):
    terms = [t for t in re.findall(r"\w+", query.lower()) if len(t) > 1]
    objects = {}
    with open(_nga_csv("objects.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            objects[row["objectid"]] = row
    out = []
    with open(_nga_csv("published_images.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("openaccess") != "1" or row.get("viewtype") != "primary":
                continue
            o = objects.get(row.get("depictstmsobjectid", ""), {})
            hay = " ".join([o.get("title", ""), o.get("attribution", ""), o.get("medium", ""),
                            o.get("classification", ""), row.get("assistivetext", "")]).lower()
            if all(t in hay for t in terms):
                oid = row["depictstmsobjectid"]
                out.append(_rec("nga", oid, "image", o.get("title", ""), date=o.get("displaydate", ""),
                                page=f"https://www.nga.gov/collection/art-object-page.{oid}.html",
                                media=row["iiifurl"] + "/full/!4000,4000/0/default.jpg",
                                preview=row.get("iiifthumburl"), status="cc0",
                                basis="National Gallery of Art Open Access (openaccess=1, CC0)",
                                credit="; ".join(filter(None, [o.get("attribution"), "National Gallery of Art, Washington"])),
                                width=row.get("width"), height=row.get("height"), medium=o.get("medium")))
                if len(out) >= limit:
                    break
    return out


# ---------------------------------------------------------------- NASA Scientific Visualization Studio

# Third-party rights holders that turn up in SVS credits and descriptions.
_SVS_FLAGS = re.compile(r"©|copyright|courtesy of|used with permission|getty|shutterstock|reuters|\bap photo", re.I)


def search_svs(query, kind="video", limit=10):
    d = _get("https://svs.gsfc.nasa.gov/api/search/?" + _q({"search": query, "limit": min(limit * 2, 100)}))
    out = []
    for r in d.get("results", []):
        rid = r.get("id")
        if rid is None:
            continue
        img = r.get("main_image") or {}
        out.append(_rec("svs", rid, kind, r.get("title", ""), date=(r.get("release_date") or "")[:10],
                        page=f"https://svs.gsfc.nasa.gov/{rid}/", media=None,
                        preview=(img.get("url") if isinstance(img, dict) else None),
                        status="pd", basis="NASA SVS: US government work (read the item's credits)",
                        credit="NASA's Scientific Visualization Studio", result_type=r.get("result_type"),
                        description=_text(r.get("description"))[:300]))
        if len(out) >= limit:
            break
    return out


def resolve_svs(rec):
    d = _get(f"https://svs.gsfc.nasa.gov/api/{rec['id']}")
    files = []
    for g in d.get("media_groups") or []:
        for it in g.get("items") or []:
            inst = it.get("instance") or {}
            url = (inst.get("url") or "").replace("http://", "https://")
            mt = (inst.get("media_type") or "").lower()
            if not url:
                continue
            files.append((mt, int(inst.get("pixels") or 0), url, inst.get("filename") or ""))
    want = "movie" if rec["kind"] == "video" else "image"
    cands = [f for f in files if f[0] == want]
    if rec["kind"] == "video":
        # 4K H.264 if there is one; ProRes masters run to tens of GB and look the same once graded.
        mp4 = [f for f in cands if f[2].lower().endswith((".mp4", ".m4v", ".webm"))]
        cands = mp4 or cands
        if not mp4:
            rec["extra"]["note"] = "only ProRes/.mov masters: large; raise --max-mb if you want one"
    else:
        cands = [f for f in cands if f[2].lower().endswith((".jpg", ".jpeg", ".png", ".tif", ".tiff"))] or cands
    pick = max(cands, key=lambda f: f[1], default=None)
    rec["media"] = pick[2] if pick else None
    people = []
    for c in d.get("credits") or []:
        for p in c.get("people") or []:
            if p.get("name") and p["name"] not in people:
                people.append(p["name"])
    text = " ".join([_text(d.get("description")), json.dumps(d.get("credits") or []), json.dumps(d.get("sources") or [])])
    flagged = _SVS_FLAGS.search(text)
    rec["rights"] = ({"status": "unclear", "basis": f"NASA SVS: credits or description name a rights holder "
                                                    f"('{flagged.group(0)}'); read the page"} if flagged else
                     {"status": "pd", "basis": "NASA SVS: US government work; SVS asks for credit"})
    rec["credit"] = "; ".join(["NASA's Scientific Visualization Studio"] + people[:3])
    rec["title"] = _text(d.get("title")) or rec["title"]
    rec["date"] = (d.get("release_date") or rec["date"] or "")[:10]
    rec["extra"]["files"] = [f[3] for f in files][:20]
    return rec


# ---------------------------------------------------------------- Art Institute of Chicago

def search_aic(query, kind="image", limit=10):
    d = _get("https://api.artic.edu/api/v1/artworks/search?" + _q({
        "q": query, "limit": min(limit * 2, 100), "query[term][is_public_domain]": "true",
        "fields": "id,title,image_id,artist_display,date_display,thumbnail,is_public_domain,medium_display,"
                  "term_titles,subject_titles,classification_titles,alt_titles"}),
        headers={"AIC-User-Agent": UA}, timeout=90)
    # With no real match the API returns the whole collection in catalogue order; keep only works
    # that mention a search word somewhere.
    words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 2]
    out = []
    for r in d.get("data", []):
        if not r.get("image_id") or not r.get("is_public_domain"):
            continue
        hay = " ".join(_text(r.get(k)) for k in ("title", "artist_display", "medium_display", "term_titles",
                                                  "subject_titles", "classification_titles", "alt_titles")).lower()
        if words and not any(w in hay for w in words):
            continue
        w = int((r.get("thumbnail") or {}).get("width") or 0)
        base = f"https://www.artic.edu/iiif/2/{r['image_id']}"
        # The image server answers only some widths (843, 1686, 3000; 2000 and 4000 are refused).
        # 3000 is the largest, and a smaller original comes back at its own size.
        out.append(_rec("aic", r["id"], "image", r.get("title", ""), date=r.get("date_display", ""),
                        page=f"https://www.artic.edu/artworks/{r['id']}", media=f"{base}/full/3000,/0/default.jpg",
                        preview=f"{base}/full/400,/0/default.jpg", status="cc0",
                        basis="Art Institute of Chicago Open Access (is_public_domain: true, CC0)",
                        credit="; ".join(filter(None, [(r.get("artist_display") or "").split("\n")[0],
                                                       "Art Institute of Chicago"])),
                        width=w, medium=r.get("medium_display")))
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------- Cleveland Museum of Art

def search_cma(query, kind="image", limit=10):
    d = _get("https://openaccess-api.clevelandart.org/api/artworks/?" + _q({
        "q": query, "cc0": 1, "has_image": 1, "limit": min(limit, 100)}), timeout=90)
    out = []
    for r in d.get("data", []):
        imgs = r.get("images") or {}
        # "print" is a JPEG of about 3400 px; "full" is often a TIFF master of 300 MB or more.
        jpgs = [v for v in imgs.values() if isinstance(v, dict) and (v.get("url") or "").lower().endswith(".jpg")]
        best = max(jpgs, key=lambda v: int(v.get("width") or 0), default=None)
        full = imgs.get("full") if isinstance(imgs.get("full"), dict) else None
        if full and full.get("url") and (not best or int(best.get("width") or 0) < 2000):
            best = full
        if not best:
            continue
        who = "; ".join(_text(c.get("description")) for c in (r.get("creators") or [])[:2])
        out.append(_rec("cma", r.get("id"), "image", r.get("title", ""), date=r.get("creation_date", ""),
                        page=r.get("url", ""), media=best["url"], preview=(imgs.get("web") or {}).get("url"),
                        status="cc0" if r.get("share_license_status") == "CC0" else "unclear",
                        basis=f"Cleveland Museum of Art Open Access ({r.get('share_license_status')})",
                        credit="; ".join(filter(None, [who, "Cleveland Museum of Art"])),
                        width=best.get("width"), medium=r.get("technique")))
    return out[:limit]


# ---------------------------------------------------------------- Wellcome Collection

_WELLCOME_LIC = "pdm,cc-0,cc-by,cc-by-sa,cc-by-nc,cc-by-nc-sa"  # never the -nd ones


def search_wellcome(query, kind="image", limit=10):
    d = _get("https://api.wellcomecollection.org/catalogue/v2/images?" + _q({
        "query": query, "pageSize": min(limit * 2, 100), "locations.license": _WELLCOME_LIC}))
    out = []
    for r in d.get("results", []):
        loc = next((l for l in r.get("locations", []) if l.get("url")), None)
        if not loc:
            continue
        lid = ((loc.get("license") or {}).get("id") or "").lower()
        lab = (loc.get("license") or {}).get("label", "")
        lurl = (loc.get("license") or {}).get("url", "")
        status, name = {"pdm": ("pd", None), "cc-0": ("cc0", "CC0 1.0")}.get(lid, (None, None))
        if status is None:
            cc = cc_licence(lurl) or cc_licence(lid)
            status, name = (cc[0], cc[1]) if cc else ("unclear", None)
        info = loc["url"]
        src = r.get("source") or {}
        out.append(_rec("wellcome", r["id"], "image", src.get("title", ""),
                        page=f"https://wellcomecollection.org/works/{src.get('id', '')}" if src.get("id") else "",
                        media=info.replace("/info.json", "/full/!4000,4000/0/default.jpg"),
                        preview=info.replace("/info.json", "/full/!400,400/0/default.jpg"),
                        status=status, basis=f"Wellcome Collection licence: {lab or lid}",
                        licence=name if status not in ("pd", "cc0") or name else None, licence_url=lurl or None,
                        credit=(loc.get("credit") if "wellcome" in (loc.get("credit") or "").lower()
                                else "; ".join(filter(None, [loc.get("credit"), "Wellcome Collection"])))))
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------- DVIDS

_DVIDS_FLAGS = re.compile(r"©|copyright|courtesy of|used with permission|licensed|getty|reuters|\bap photo", re.I)


def _dvids_key():
    k = os.environ.get("DVIDS_API_KEY")
    if not k:
        raise SourceError("DVIDS needs a free API key: sign up at https://api.dvidshub.net, then set DVIDS_API_KEY")
    return k


def search_dvids(query, kind="video", limit=10):
    d = _get("https://api.dvidshub.net/search?" + _q({
        "api_key": _dvids_key(), "q": query, "type[]": {"image": "image", "audio": "audio"}.get(kind, "video"),
        "max_results": min(limit, 50), "sort": "score"}))
    out = []
    for r in d.get("results", []):
        cr = r.get("credit")
        cr = "; ".join(c.get("name", "") for c in cr if isinstance(c, dict)) if isinstance(cr, list) else _text(cr)
        out.append(_rec("dvids", r.get("id", ""), kind, r.get("title", ""), date=(r.get("date") or "")[:10],
                        page=r.get("url", ""), media=None, preview=r.get("thumbnail"),
                        status="pd", basis="DVIDS: US military work (public domain unless marked); read the description",
                        credit="; ".join(filter(None, [cr, r.get("unit_name")])),
                        description=_text(r.get("short_description"))[:300]))
    return out


def resolve_dvids(rec):
    d = _get("https://api.dvidshub.net/asset?" + _q({"api_key": _dvids_key(), "id": rec["id"]}))
    a = d.get("results") or {}
    files = []
    for f in a.get("files") or []:
        try:
            px = int(f.get("width") or 0) * int(f.get("height") or 0)
        except ValueError:
            px = 0
        files.append((px, f.get("src", ""), f.get("type", "")))
    if a.get("image") and rec["kind"] == "image":
        files.append((10 ** 9, a["image"] if isinstance(a["image"], str) else (a["image"] or {}).get("url", ""), "image/jpeg"))
    pick = max((f for f in files if f[1]), key=lambda f: f[0], default=None)
    rec["media"] = pick[1] if pick else None
    text = _text(a.get("description"))
    flag = _DVIDS_FLAGS.search(text)
    if flag:
        rec["rights"] = {"status": "unclear", "basis": f"DVIDS: the description says '{flag.group(0)}'; read it"}
    cr = a.get("credit")
    if isinstance(cr, list):
        rec["credit"] = "; ".join(filter(None, [c.get("name") for c in cr] + [a.get("unit_name")]))
    rec["title"] = _text(a.get("title")) or rec["title"]
    rec["page"] = a.get("url") or rec["page"]
    rec["date"] = (a.get("date") or rec.get("date") or "")[:10]
    rec["extra"]["description"] = text[:400]
    return rec


# ---------------------------------------------------------------- Openverse (images and sound)

# Providers whose licence statements come from the institution itself.
_OV_INSTITUTIONS = re.compile(r"smithsonian|^met$|museum|brooklyn|rijks|cleveland|nasa|europeana|library|"
                              r"biodiversity|nypl|getty|stocksnap|wellcome|science_museum|national", re.I)
# Platforms where the uploader is normally the author granting the licence.
_OV_AUTHORS = {"freesound", "jamendo", "ccmixter", "wikimedia", "wikimedia_audio"}
_ov_token = {}


def _openverse_headers():
    cid, sec = os.environ.get("OPENVERSE_CLIENT_ID"), os.environ.get("OPENVERSE_CLIENT_SECRET")
    if not (cid and sec):
        return {}
    if not _ov_token or _ov_token.get("until", 0) < time.time():
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": cid,
                                       "client_secret": sec}).encode()
        req = urllib.request.Request("https://api.openverse.org/v1/auth_tokens/token/", data=body,
                                     headers={"User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=30) as r:
            t = json.loads(r.read())
        _ov_token.update(token=t["access_token"], until=time.time() + int(t.get("expires_in", 3600)) - 60)
    return {"Authorization": f"Bearer {_ov_token['token']}"}


def search_openverse(query, kind="image", limit=10, *, provider_filter=None):
    kind = "audio" if kind == "audio" else "image"
    ep = "audio" if kind == "audio" else "images"
    params = {"q": query, "license": "cc0,pdm,by,by-sa,by-nc,by-nc-sa", "page_size": min(limit * 2, 50)}
    if provider_filter:
        params["source"] = provider_filter
    try:
        d = _get(f"https://api.openverse.org/v1/{ep}/?" + _q(params),
            headers=_openverse_headers(), tries=2)
    except SourceError as e:
        if "429" in str(e):
            raise SourceError("Openverse is rate-limiting anonymous searches from this machine; register a free "
                              "app (https://api.openverse.org/v1/#tag/auth) and set OPENVERSE_CLIENT_ID and "
                              "OPENVERSE_CLIENT_SECRET") from None
        raise
    out = []
    for r in d.get("results", []):
        lic = (r.get("license") or "").lower()
        provider = (r.get("provider") or r.get("source") or "").lower()
        if provider_filter and provider != provider_filter:
            continue
        institution = bool(_OV_INSTITUTIONS.search(provider))
        if lic in ("cc0", "pdm"):
            status = ("cc0" if lic == "cc0" else "pd") if institution else "pd-claimed"
            name = "CC0 1.0" if lic == "cc0" else None
            claimed = False
        else:
            cc = cc_licence(r.get("license_url") or "") or cc_licence(f"cc {lic} {r.get('license_version') or ''}")
            if not cc:
                continue
            status, name = cc[0], cc[1]
            claimed = not institution and provider not in _OV_AUTHORS  # e.g. Flickr, where re-uploads happen
        dur = r.get("duration")
        out.append(_rec("openverse", r.get("id", ""), kind, r.get("title") or "untitled",
                        page=r.get("foreign_landing_url", ""), media=r.get("url"), preview=r.get("thumbnail"),
                        status=status, basis=f"Openverse ({provider}): {lic} {r.get('license_version') or ''}".strip(),
                        licence=name, licence_url=r.get("license_url"), claimed=claimed,
                        attribution=r.get("attribution"),
                        credit="; ".join(filter(None, [r.get("creator"), provider])),
                        provider=provider, width=r.get("width"), height=r.get("height"),
                        duration=(dur / 1000 if dur else None), filetype=r.get("filetype")))
        if len(out) >= limit:
            break
    out.sort(key=lambda x: (RANK.get(x["rights"]["status"], 9), needs_accept(x["rights"])))
    return out


# ---------------------------------------------------------------- Freesound

def search_freesound(query, kind="audio", limit=10):
    key = os.environ.get("FREESOUND_API_KEY", "").strip()
    if not key:
        return search_openverse(query, kind="audio", limit=limit, provider_filter="freesound")
    d = _get("https://freesound.org/apiv2/search/text/?" + _q({
        "query": query, "token": key, "page_size": min(limit * 2, 150),
        "filter": 'license:("Creative Commons 0" OR "Attribution" OR "Attribution NonCommercial")',
        "fields": "id,name,username,license,previews,url,duration,created,description"}))
    out = []
    for r in d.get("results", []):
        cc = cc_licence(r.get("license") or "")
        if not cc or cc[0] == "nd":
            continue
        pv = r.get("previews") or {}
        # Originals need OAuth sign-in; the high-quality preview (MP3 ~128 kbit/s) is enough for beds
        # and effects. For a hero sound, download the original from the page while signed in.
        out.append(_rec("freesound", r["id"], "audio", r.get("name", ""), date=(r.get("created") or "")[:10],
                        page=r.get("url", ""), media=pv.get("preview-hq-mp3") or pv.get("preview-hq-ogg"),
                        status=cc[0], basis=f"Freesound licence: {r.get('license')}",
                        licence=cc[1] if cc[0] != "cc0" else "CC0 1.0", licence_url=r.get("license"),
                        credit=r.get("username", ""), duration=r.get("duration"),
                        description=_text(r.get("description"))[:300]))
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------- dispatch

SEARCH = {"commons": search_commons, "europeana": search_europeana, "ia": search_ia, "loc": search_loc,
          "si": search_si, "rijks": search_rijks, "met": search_met, "nypl": search_nypl,
          "nasa": search_nasa, "nga": search_nga, "svs": search_svs, "aic": search_aic, "cma": search_cma,
          "wellcome": search_wellcome, "dvids": search_dvids, "openverse": search_openverse,
          "freesound": search_freesound}
RESOLVE = {"ia": resolve_ia, "loc": resolve_loc, "nasa": resolve_nasa, "rijks": resolve_rijks,
           "svs": resolve_svs, "dvids": resolve_dvids}
ALWAYS_RESOLVE = ("ia", "loc", "svs", "dvids")  # item-level rights live on the item page


def available_sources(names, kind, explicit=False):
    """Keep explicit source selections scoped and skip unavailable direct APIs."""
    selected = []
    for name in dict.fromkeys(names):
        if kind != "any" and kind not in OFFERS[name]:
            if explicit:
                print(f"{NAMES[name]} does not search {kind}.", file=sys.stderr)
            continue
        key = missing_key(name)
        if key:
            if name == "freesound" and explicit:
                print("Using Freesound recordings indexed by Openverse.", file=sys.stderr)
            else:
                if explicit:
                    alt = "met,aic,si" if name == "nypl" else {"audio": "openverse,ia", "image": "nasa,si"}.get(kind, "ia,nasa")
                    print(f"{NAMES[name]} is optional. Direct search needs {key}. "
                          f"For a key-free search try --sources {alt}.", file=sys.stderr)
                continue
        if name == "nga" and not explicit and not (CACHE / "nga" / "objects.csv").exists():
            print("National Gallery of Art skipped: its first search downloads a catalogue of about 170 MB. "
                  "Add --sources nga to search it.", file=sys.stderr)
            continue
        selected.append(name)
    return selected


def search(source, query, kind="any", limit=10):
    if kind != "any" and kind not in OFFERS[source]:
        return []
    if kind == "any" and source not in ("commons", "europeana", "loc"):
        kind = OFFERS[source][0]  # these search one kind at a time; video first where offered
    return SEARCH[source](query, kind=kind, limit=limit)


def resolve(rec):
    """Fill in media URL and the item-level rights where the search result didn't have them."""
    fn = RESOLVE.get(rec["source"])
    return fn(rec) if fn and (rec.get("media") is None or rec["source"] in ALWAYS_RESOLVE) else rec
