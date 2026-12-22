#!/usr/bin/env python3
"""search_sources.py - search many free/open media archives for one keyword and write a normalized candidate pool.

  python3 search_sources.py --list                                   # every source: media types, key status, notes
  python3 search_sources.py "clock" --type video -n 6 -o pool.json   # all enabled sources that offer that type
  python3 search_sources.py "jazz" --sources openverse_audio,ccmixter,ia_military_bands --type audio
  python3 search_sources.py "moon" --pd-only                         # keep public domain / CC0 only (drop CC BY)
  python3 search_sources.py download URL -o raw/clip.mp4

The registry is ../sources.json (one entry per source). Keys are read ONLY from the env var named in the
registry ("key_env"); sources whose key is required and missing are skipped cleanly (see their "fallback").
Python stdlib only. Every result is normalized to:
  source, id, title, page_url, media_url, media_type, license, license_url, attribution, creator,
  width, height, duration, pd (True | "likely" | False)
"""
import argparse, concurrent.futures as cf, csv, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTRY = os.environ.get("SOURCES_JSON", os.path.join(HERE, "..", "sources.json"))
UA = "archival-film-skill/2.0 (open-archive research)"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
CACHE = os.path.expanduser(os.environ.get("CACHE_DIR", "~/.cache/archival-film-skill"))

# ------------------------------------------------------------------ helpers
def http(url, params=None, headers=None, timeout=45, raw=False, retries=2, data=None):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params, doseq=True)
    url = urllib.parse.quote(url, safe=":/?&=%+,@!~*'()[]#$;|")
    h = {"User-Agent": UA, "Accept": "application/json"}
    h.update(headers or {})
    for a in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=h, data=data)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
                return b if raw else json.loads(b.decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503) and a < retries:
                time.sleep(2 + 3 * a); continue
            raise
        except Exception:
            if a < retries: time.sleep(1.5); continue
            raise


def text(url, **kw):
    return http(url, raw=True, headers={"Accept": "text/html", "User-Agent": BROWSER_UA}, **kw).decode("utf-8", "replace")


CC = {"cc0": "https://creativecommons.org/publicdomain/zero/1.0/", "pdm": "https://creativecommons.org/publicdomain/mark/1.0/"}


def lic_url(lic):
    l = (lic or "").lower().replace("_", "-")
    if "cc0" in l or "zero" in l: return CC["cc0"]
    if "pdm" in l or "public domain mark" in l: return CC["pdm"]
    m = re.search(r"\bcc[ -]?(by(?:-sa|-nd|-nc|-nc-sa|-nc-nd)?)[ -]?(\d\.\d)?", l)
    if m: return f"https://creativecommons.org/licenses/{m.group(1)}/{m.group(2) or '4.0'}/"
    return ""


PD_WORDS = ("public domain", "publicdomain", "cc0", "pdm", "zero", "no known copyright", "not in copyright", "us government", "nasa media", "noc-us")
LIKELY_WORDS = ("mostly pd", "not aware of any", "no restrictions", "open access", "open content")


def item(source, id, title, typ, media_url, page_url, license, license_url="", attribution="", creator="", width=None, height=None, duration=None, **kw):
    lic = license or "check page"
    d = dict(source=source, id=str(id), title=re.sub(r"\s+", " ", html.unescape(str(title or "")))[:160], media_type=typ, media_url=media_url,
             page_url=page_url, license=lic, license_url=license_url or lic_url(lic), attribution="", creator=creator or "",
             width=width, height=height, duration=duration)
    low = lic.lower()
    d["pd"] = True if any(w in low for w in PD_WORDS) else ("likely" if any(w in low for w in LIKELY_WORDS) else False)
    needs = attribution or (not d["pd"] and re.search(r"\bby\b|attribution", low))
    if needs:
        d["attribution"] = attribution or f'"{d["title"]}"' + (f" by {creator}" if creator else "") + f", {source}, {lic}" + (f" ({d['license_url']})" if d["license_url"] else "")
    d.update({k: v for k, v in kw.items() if v not in (None, "")})
    return d


def words_ok(q, txt):
    t = txt.lower()
    return all(w in t for w in re.findall(r"\w+", q.lower()))


def cached(url, name):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, name)
    if not os.path.exists(p) or os.path.getsize(p) < 1000:
        sys.stderr.write(f"[cache] downloading {name} (one time)...\n")
        open(p, "wb").write(http(url, raw=True, timeout=900))
    return p


def pmap(fn, xs, workers=4):
    with cf.ThreadPoolExecutor(workers) as ex:
        return [x for x in ex.map(fn, xs) if x]

# ------------------------------------------------------------------ publicfootagearchive.com
def s_pfa(q, typ, n, key, cfg):
    d = http("https://publicfootagearchive.com/api/search", {"in": os.environ.get("PFA_IN", ""), "q": q})
    return [item("pfa", s["id"], s["caption"], "video", f"https://publicfootagearchive.com/media/{s['id']}.mp4",
                 f"https://publicfootagearchive.com/search/?shot={s['id']}", "US government film (NARA) - public domain",
                 width=576, height=428, duration=s.get("length"), start=s.get("from"), levels=s.get("levels")) for s in d[:n]]

# ------------------------------------------------------------------ Internet Archive (+ presets)
def s_ia(q, typ, n, key, cfg, extra=None, label="ia"):
    mt = {"video": "movies", "audio": "audio", "image": "image"}.get(typ, "(movies OR audio OR image)")
    flt = extra or "(licenseurl:*publicdomain* OR licenseurl:*zero* OR collection:(prelinger OR nasa OR FedFlix))"
    d = http("https://archive.org/advancedsearch.php", {"q": f"({q}) AND mediatype:{mt} AND {flt} AND -identifier:78_* AND -collection:78rpm",
             "fl[]": ["identifier", "title", "licenseurl", "mediatype", "creator"], "rows": n, "output": "json", "sort[]": "downloads desc"})
    def one(doc):
        try: m = http(f"https://archive.org/metadata/{doc['identifier']}")
        except Exception: return None
        fs = [f for f in m.get("files", []) if f.get("source") in ("original", "derivative")]
        size = lambda f: int(f.get("size") or 0)
        kind = doc.get("mediatype")
        if kind == "movies":
            c = sorted([f for f in fs if f["name"].lower().endswith(".mp4")], key=size) or [f for f in fs if f["name"].lower().endswith(".ogv")]
            small = [f for f in c if size(f) < 150e6]; f = small[-1] if small else (c[0] if c else None); t = "video"
        elif kind == "audio":
            c = sorted([f for f in fs if f["name"].lower().endswith(".mp3")], key=size); f = c[-1] if c else None; t = "audio"
        else:
            c = sorted([f for f in fs if f["name"].lower().endswith((".jpg", ".jpeg"))], key=size); f = c[-1] if c else None; t = "image"
        if not f: return None
        lic = doc.get("licenseurl") or "no license field - PD collection (US gov / Prelinger / Musopen); verify on item page"
        cr = doc.get("creator"); cr = cr[0] if isinstance(cr, list) else cr
        return item(label, doc["identifier"], doc.get("title"), t, f"https://archive.org/download/{doc['identifier']}/{urllib.parse.quote(f['name'])}",
                    f"https://archive.org/details/{doc['identifier']}", lic, license_url=doc.get("licenseurl", ""), creator=cr,
                    width=f.get("width"), height=f.get("height"), duration=f.get("length"), size=size(f))
    return pmap(one, d["response"]["docs"])


def s_ia_military_bands(q, typ, n, key, cfg):
    if typ not in ("audio", "any"): return []
    flt = ('(creator:("united states navy band" OR "u.s. navy band" OR "us army band" OR "united states army band" OR "united states marine band" '
           'OR "air force band" OR "coast guard band" OR "army field band") OR subject:("military band"))')
    return [dict(x, license=x["license"] if x["license_url"] else "US military band recording (US government work, public domain in the US); verify on item page")
            for x in s_ia(q if q.strip() else "*", "audio", n, key, cfg, flt, "ia_military_bands")]


def s_musopen(q, typ, n, key, cfg):
    # ~34 albums (Beethoven, Brahms, Mozart, Grieg...). If the keyword matches nothing, return the most-downloaded albums.
    if typ not in ("audio", "any"): return []
    return s_ia(q, "audio", n, key, cfg, "collection:(musopen)", "musopen") or s_ia("*", "audio", n, key, cfg, "collection:(musopen)", "musopen")


# ------------------------------------------------------------------ NASA images + SVS
def s_nasa(q, typ, n, key, cfg):
    mts = {"video": "video", "audio": "audio", "image": "image"}.get(typ, "video,audio,image")
    d = http("https://images-api.nasa.gov/search", {"q": q, "media_type": mts, "page_size": n})
    def one(it):
        dd = it["data"][0]
        try: hrefs = [i["href"].replace("http://", "https://") for i in http("https://images-api.nasa.gov/asset/" + urllib.parse.quote(dd["nasa_id"]))["collection"]["items"]]
        except Exception: return None
        pref = {"video": ["~medium.mp4", "~small.mp4", "~large.mp4", "~orig.mp4"], "audio": ["~128k.mp3", "~orig.mp3"], "image": ["~large.jpg", "~orig.jpg", "~medium.jpg"]}[dd["media_type"]]
        url = next((h for p in pref for h in hrefs if h.endswith(p)), None)
        if url:
            return item("nasa", dd["nasa_id"], dd.get("title"), dd["media_type"], url, "https://images.nasa.gov/details/" + urllib.parse.quote(dd["nasa_id"]),
                        "NASA media - generally public domain (no endorsement/likeness use)", creator=dd.get("center"))
    return pmap(one, d["collection"]["items"][:n])


def s_svs(q, typ, n, key, cfg):
    if typ == "audio": return []
    d = http("https://svs.gsfc.nasa.gov/api/search/", {"search": q, "limit": n * 2})
    def one(r):
        try: p = http(f"https://svs.gsfc.nasa.gov/api/{r['id']}")
        except Exception: return None
        want = "image" if typ == "image" else "video"
        m = p.get("main_video") if want == "video" else p.get("main_image")
        if not m and typ == "any": m, want = p.get("main_image"), "image"
        if not m or not m.get("url"): return None
        return item("svs", r["id"], p.get("title"), want, m["url"].replace("http://", "https://"), f"https://svs.gsfc.nasa.gov/{r['id']}/",
                    "NASA SVS - public domain (credit NASA's Scientific Visualization Studio requested)", width=m.get("width"), height=m.get("height"))
    return pmap(one, d.get("results", []))[:n]

# ------------------------------------------------------------------ Library of Congress
def s_loc(q, typ, n, key, cfg):
    fmt = {"video": "video", "audio": "audio", "image": "image"}.get(typ)
    p = {"q": q, "fo": "json", "c": n}
    if fmt: p["fa"] = f"online-format:{fmt}"
    d = http("https://www.loc.gov/search/", p)
    def one(r):
        iid = r["id"].replace("http://", "https://").rstrip("/")
        kinds = r.get("online_format") or []
        want = fmt or ("video" if "video" in kinds else "audio" if "audio" in kinds else "image")
        media, lic = None, "see item page rights advisory"
        if want == "image":
            imgs = r.get("image_url") or []; media = imgs[-1].split("#")[0] if imgs else None
        else:
            try: j = http(iid + "/?fo=json", timeout=60)
            except Exception: return None
            it = j.get("item", {}); ra = it.get("rights_advisory") or it.get("rights") or ""
            lic = re.sub(r"<[^>]+>", "", " ".join(ra) if isinstance(ra, list) else str(ra))[:160] or lic
            cands = [f for res in j.get("resources", []) for fl in res.get("files", []) for f in (fl if isinstance(fl, list) else [fl])
                     if (f.get("mimetype") or "").startswith(want + "/") and f.get("url")]
            cands.sort(key=lambda f: (f["mimetype"] not in ("video/mp4", "audio/mpeg"), f.get("size") or 0))
            media = cands[0]["url"] if cands else None
        if media:
            return item("loc", iid.split("/item/")[-1], r.get("title"), want, media, iid + "/", lic,
                        note="National Jukebox = 78rpm shellac, never use as film music" if "jukebox" in iid else "")
    return pmap(one, d.get("results", [])[:n], 3)

# ------------------------------------------------------------------ Europeana
def s_europeana(q, typ, n, key, cfg):
    tt = {"video": "VIDEO", "audio": "SOUND", "image": "IMAGE"}.get(typ)
    p = {"wskey": key or "api2demo", "query": q, "reusability": "open", "rows": n, "profile": "standard"}
    if tt: p["qf"] = f"TYPE:{tt}"
    out = []
    for r in http("https://api.europeana.eu/record/v2/search.json", p).get("items", []):
        shown = (r.get("edmIsShownBy") or [None])[0]
        if not shown: continue
        rights = (r.get("rights") or ["?"])[0]
        out.append(item("europeana", r["id"], (r.get("title") or [""])[0], (r.get("type") or "").lower().replace("sound", "audio"), shown,
                        (r.get("guid") or "").split("?")[0], rights, license_url=rights, creator=(r.get("dataProvider") or [""])[0]))
    return out

# ------------------------------------------------------------------ Wikimedia Commons
def s_commons(q, typ, n, key, cfg):
    ft = {"video": "video", "audio": "audio", "image": "bitmap"}.get(typ, "video")
    params = {"action": "query", "generator": "search", "gsrsearch": f"filetype:{ft} {q}", "gsrnamespace": 6, "gsrlimit": min(50, n * 4),
              "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata", "iiextmetadatafilter": "LicenseShortName|LicenseUrl|Artist", "format": "json"}
    for attempt in range(6):  # HTTP 200 + 'cirrussearch-too-busy-error' is common: retry
        d = http("https://commons.wikimedia.org/w/api.php", params)
        if "error" not in d: break
        time.sleep(2 + attempt * 2)
    if "error" in d: raise RuntimeError(d["error"].get("code"))
    out = []
    for p in sorted(d.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        ii = p["imageinfo"][0]; em = ii.get("extmetadata", {})
        t = ii["mime"].split("/")[0]
        if t == "application": t = "video" if ii["url"].lower().endswith((".ogv", ".webm")) else "audio"
        artist = re.sub(r"<[^>]+>", "", em.get("Artist", {}).get("value", ""))[:80]
        out.append(item("commons", p["title"], p["title"][5:], t, ii["url"], "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(p["title"].replace(" ", "_")),
                        em.get("LicenseShortName", {}).get("value", "?"), license_url=em.get("LicenseUrl", {}).get("value", ""), creator=artist,
                        width=ii.get("width"), height=ii.get("height"), duration=ii.get("duration")))
    out.sort(key=lambda x: x["pd"] is not True)
    return out[:n]

# ------------------------------------------------------------------ Openverse (images + audio; aggregates Flickr, Wikimedia, museums, Freesound, Jamendo)
def _openverse(kind, q, n):
    d = http(f"https://api.openverse.org/v1/{kind}/", {"q": q, "license": "cc0,pdm,by,by-sa", "page_size": min(n, 20)})
    out = []
    for r in d.get("results", []):
        lic = f"{'CC ' if r['license'] not in ('cc0', 'pdm') else ''}{r['license'].upper()} {r.get('license_version') or ''}".strip()
        dur = (r.get("duration") or 0) / 1000 or None
        out.append(item("openverse_" + ("audio" if kind == "audio" else "images"), r["id"], r.get("title"), "audio" if kind == "audio" else "image", r["url"],
                        r.get("foreign_landing_url"), lic, license_url=r.get("license_url", ""), attribution=r.get("attribution", "") if r["license"] not in ("cc0", "pdm") else "",
                        creator=r.get("creator", ""), width=r.get("width"), height=r.get("height"), duration=dur, provider=r.get("source")))
    return out


def s_openverse_images(q, typ, n, key, cfg): return _openverse("images", q, n) if typ in ("image", "any") else []
def s_openverse_audio(q, typ, n, key, cfg): return _openverse("audio", q, n) if typ in ("audio", "any") else []

# ------------------------------------------------------------------ ccMixter (CC music)
def s_ccmixter(q, typ, n, key, cfg):
    if typ not in ("audio", "any"): return []
    d = http("https://ccmixter.org/api/query", {"search": q, "search_type": "any", "f": "json", "limit": n * 3, "sort": "rank"})
    out = []
    for r in d:
        ln = r.get("license_name", ""); lu = r.get("license_url", "")
        if "nc" in lu.lower() or "noncommercial" in ln.lower().replace("-", ""): continue  # drop NonCommercial
        f = next((f for f in r.get("files", []) if f.get("download_url", "").endswith(".mp3")), None)
        if not f: continue
        ps = (f.get("file_format_info") or {}).get("ps", "")
        dur = sum(int(x) * 60 ** i for i, x in enumerate(reversed(ps.split(":")))) if re.fullmatch(r"\d+(:\d+)+", ps or "") else None
        out.append(item("ccmixter", r["upload_id"], r["upload_name"], "audio", f["download_url"], r["file_page_url"], ln, license_url=lu,
                        creator=r.get("user_real_name") or r.get("user_name"), duration=dur))
    return out[:n]

# ------------------------------------------------------------------ museums (stills)
def s_smithsonian(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    unit = os.environ.get("SI_UNIT")  # e.g. AAA = Archives of American Art
    d = http("https://api.si.edu/openaccess/api/v1.0/search", {"api_key": key or "DEMO_KEY",
             "q": f"{q} AND online_media_type:Images AND media_usage:CC0" + (f" AND unit_code:{unit}" if unit else ""), "rows": n})
    out = []
    for r in d["response"]["rows"]:
        dn = r["content"].get("descriptiveNonRepeating", {})
        m = (dn.get("online_media", {}).get("media") or [None])[0]
        if m and m.get("content"):
            out.append(item("smithsonian", r["id"], r["title"], "image", m["content"] + ("&" if "?" in m["content"] else "?") + "max=2400", dn.get("record_link", ""), "CC0"))
    return out


def s_met(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    d = http("https://collectionapi.metmuseum.org/public/collection/v1.1/search", {"q": q, "hasImages": "true", "isPublicDomain": "true", "limit": n * 4, "offset": 0})
    def one(oid):
        try: o = http(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}")
        except Exception: return None
        if o.get("primaryImage") and o.get("isPublicDomain"):  # v1.1 search does not fully honour isPublicDomain: re-check
            return item("met", oid, o["title"], "image", o["primaryImage"], o["objectURL"], "CC0 (Met Open Access)", creator=o.get("artistDisplayName") or o.get("culture"))
    return pmap(one, (d.get("objectIDs") or [])[:n * 4])[:n]


def s_rijks(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    H = {"Accept": "application/ld+json"}
    d = http("https://data.rijksmuseum.nl/search/collection", {"title": q, "imageAvailable": "true"}, headers=H)
    def one(it):
        try:
            o = http(it["id"], headers=H)
            names = [x.get("content", "") for x in o.get("identified_by", []) if x.get("content")]
            title = next((x for x in names if " " in x), names[0] if names else it["id"])
            vi = http(o["shows"][0]["id"], headers=H); do = http(vi["digitally_shown_by"][0]["id"], headers=H)
            base = do["access_point"][0]["id"].split("/full/")[0]
        except Exception: return None
        return item("rijks", it["id"].rsplit("/", 1)[-1], title, "image", base + "/full/2400,/0/default.jpg",
                    "https://www.rijksmuseum.nl/en/collection/" + names[0], "CC0 / public domain (Rijksmuseum open data)")
    return pmap(one, d.get("orderedItems", [])[:n])


def s_nga(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    p = cached("https://raw.githubusercontent.com/NationalGalleryOfArt/opendata/main/data/published_images.csv", "nga_published_images.csv")
    csv.field_size_limit(10 ** 9); out = []
    with open(p, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["openaccess"] == "1" and r["viewtype"] == "primary" and words_ok(q, r["assistivetext"]):
                out.append(item("nga", r["uuid"], r["assistivetext"][:110], "image", r["iiifurl"] + "/full/!2400,2400/0/default.jpg",
                                f"https://www.nga.gov/collection/art-object-page.{r['depictstmsobjectid']}.html", "CC0 (NGA Open Access)",
                                width=r.get("width"), height=r.get("height")))
                if len(out) >= n: break
    return out


def s_nypl(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    p = cached("https://raw.githubusercontent.com/NYPL-publicdomain/data-and-utilities/master/items/pd_items_1.csv", "nypl_pd_items_1.csv")
    csv.field_size_limit(10 ** 9); out = []
    with open(p, newline="", encoding="utf-8", errors="ignore") as f:
        for r in csv.DictReader(f):
            if r["Resource Type"] == "still image" and words_ok(q, r["Title"] + " " + r["Subject Topical"] + " " + r["Description"]):
                m = re.search(r"id=([^&]+)", r["First Image"])
                if not m: continue
                out.append(item("nypl", r["UUID"], r["Title"], "image", f"https://images.nypl.org/index.php?id={m.group(1)}&t=g",
                                r["Digital Collections URL"].replace("http://", "https://"), "Public domain (NYPL, no known restrictions)"))
                if len(out) >= n: break
    return out


def s_aic(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    d = http("https://api.artic.edu/api/v1/artworks/search", {"q": q, "query[term][is_public_domain]": "true", "limit": n,
             "fields": "id,title,image_id,artist_title,thumbnail"}, headers={"AIC-User-Agent": UA})
    iiif = d.get("config", {}).get("iiif_url", "https://www.artic.edu/iiif/2")
    return [item("aic", r["id"], r["title"], "image", f"{iiif}/{r['image_id']}/full/1686,/0/default.jpg", f"https://www.artic.edu/artworks/{r['id']}",
                 "CC0 (Art Institute of Chicago public domain)", creator=r.get("artist_title"),
                 width=(r.get("thumbnail") or {}).get("width"), height=(r.get("thumbnail") or {}).get("height")) for r in d["data"] if r.get("image_id")]


def s_cma(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    d = http("https://openaccess-api.clevelandart.org/api/artworks/", {"q": q, "cc0": 1, "has_image": 1, "limit": n})
    out = []
    for r in d["data"]:
        im = (r.get("images") or {}).get("print") or (r.get("images") or {}).get("web")
        if im:
            out.append(item("cma", r["id"], r["title"], "image", im["url"], r["url"], "CC0", creator=((r.get("creators") or [{}])[0]).get("description"),
                            width=im.get("width"), height=im.get("height")))
    return out


def s_wellcome(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    d = http("https://api.wellcomecollection.org/catalogue/v2/images", {"query": q, "locations.license": "pdm,cc-0,cc-by", "pageSize": n})
    out = []
    for r in d["results"]:
        loc = r["locations"][0]; L = loc.get("license", {})
        out.append(item("wellcome", r["id"], r["source"]["title"], "image", loc["url"].replace("info.json", "full/!2048,2048/0/default.jpg"),
                        f"https://wellcomecollection.org/works/{r['source']['id']}", L.get("label", L.get("id", "")), license_url=L.get("url", ""),
                        creator="Wellcome Collection"))
    return out


def s_getty(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    term = re.sub(r"[^\w ]", "", q.lower())
    sparql = ("PREFIX crm: <http://www.cidoc-crm.org/cidoc-crm/> SELECT DISTINCT ?o WHERE { ?o a crm:E22_Human-Made_Object ; rdfs:label ?name . "
              f'FILTER(CONTAINS(LCASE(STR(?name)),"{term}")) }} LIMIT {n * 3}')
    d = http("https://data.getty.edu/museum/collection/sparql", headers={"Accept": "application/sparql-results+json", "Content-Type": "application/x-www-form-urlencoded"},
             data=urllib.parse.urlencode({"query": sparql}).encode(), timeout=90)
    def one(b):
        try: o = http(b["o"]["value"])
        except Exception: return None
        rep = (o.get("representation") or [{}])[0].get("id")
        if not rep: return None
        page = next((s["id"] for s in o.get("subject_of", []) if "getty.edu/art/collection" in s.get("id", "")), b["o"]["value"])
        return item("getty", b["o"]["value"].rsplit("/", 1)[-1], o.get("_label"), "image", rep.replace("/full/full/", "/full/!2400,2400/"), page,
                    "Getty Open Content (free to use, no restrictions)")
    return pmap(one, d["results"]["bindings"])[:n]


def s_mia(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    d = http("https://search.artsmia.org/" + urllib.parse.quote(f'{q} public_access:1 image:valid rights_type:"Public Domain"'), {"size": n})
    out = []
    for h in d["hits"]["hits"]:
        s = h["_source"]
        out.append(item("mia", s["id"], s.get("title"), "image", f"https://1.api.artsmia.org/{s['id']}.jpg", f"https://collections.artsmia.org/art/{s['id']}",
                        "Public domain (Minneapolis Institute of Art)", creator=s.get("artist"), note="api image is ~800px; full-res via collections page"))
    return out

# ------------------------------------------------------------------ ESO / ESA-Webb / ESA-Hubble (same CMS; CC BY 4.0, credit required)
DJ = {"eso": ("https://www.eso.org/public", "https://cdn.eso.org/images/large/{id}.jpg", "https://cdn.eso.org/videos/medium_podcast/{id}.mp4", "ESO"),
      "esawebb": ("https://esawebb.org", "https://cdn.esawebb.org/archives/images/large/{id}.jpg", "https://cdn.esawebb.org/archives/videos/medium_podcast/{id}.mp4", "ESA/Webb"),
      "esahubble": ("https://esahubble.org", "https://cdn.esahubble.org/archives/images/large/{id}.jpg", "https://cdn.esahubble.org/archives/videos/medium_podcast/{id}.mp4", "ESA/Hubble")}


def _dj(name, q, typ, n):
    base, img, vid, who = DJ[name]
    kinds = ["images", "videos"] if typ == "any" else (["videos"] if typ == "video" else ["images"] if typ == "image" else [])
    out = []
    for kind in kinds:
        page = text(f"{base}/{kind}/?search={urllib.parse.quote(q)}")
        if kind == "images":
            ids = re.findall(r"id: '([a-z0-9-]+)',\s*title: '((?:[^'\\]|\\.)*)'", page)[:n]
        else:  # video list pages only carry links; title comes from the detail page
            path = urllib.parse.urlparse(base).path
            ids = [(i, "") for i in dict.fromkeys(re.findall(r'href="' + re.escape(path) + r'/videos/([a-z0-9-]*\d[a-z0-9-]*)/"', page))][:n]
        def one(t):
            i, title = t
            try:
                pg = text(f"{base}/{kind}/{i}/"); credit = re.search(r'<div class="credit"><p>(.*?)</p>', pg, re.S)
                if not title: title = (re.search(r"<h1[^>]*>(.*?)</h1>", pg, re.S) or re.search(r"<title>(.*?)</title>", pg, re.S)).group(1)
            except Exception: credit = None
            title = re.sub(r"<[^>]+>", "", title or i).strip()
            media = (img if kind == "images" else vid).format(id=i)
            if kind == "videos" and credit is not None:  # real file names vary per site: take the 1080p mp4, else any mp4/m4v
                cdn = re.escape(urllib.parse.urlparse(vid).netloc)
                fl = re.findall(r'https://' + cdn + r'/[^"\s]+/' + re.escape(i) + r'\.(?:mp4|m4v)', pg)
                media = next((f for k in ("1080p", "hd_and_apple", "medium_podcast", "") for f in fl if k in f), media)
            cr = re.sub(r"<[^>]+>|\s+", " ", credit.group(1)).strip() if credit else who
            return item(name, i, title.replace("\\'", "'"), "image" if kind == "images" else "video", media,
                        f"{base}/{kind}/{i}/", "CC BY 4.0", license_url="https://creativecommons.org/licenses/by/4.0/", creator=cr,
                        attribution=f"Credit: {cr} (CC BY 4.0)")
        out += pmap(one, ids)
    return out


def s_eso(q, typ, n, key, cfg): return _dj("eso", q, typ, n)
def s_esawebb(q, typ, n, key, cfg): return _dj("esawebb", q, typ, n)
def s_esahubble(q, typ, n, key, cfg): return _dj("esahubble", q, typ, n)

# ------------------------------------------------------------------ keyed sources (skipped unless the env var is set)
def s_pexels(q, typ, n, key, cfg):
    H = {"Authorization": key}; out = []
    if typ in ("video", "any"):
        for v in http("https://api.pexels.com/videos/search", {"query": q, "per_page": n}, headers=H).get("videos", []):
            fs = sorted([f for f in v["video_files"] if f.get("file_type") == "video/mp4" and (f.get("height") or 0) <= 1080], key=lambda f: f.get("height") or 0)
            if fs: out.append(item("pexels", v["id"], v["url"].rstrip("/").rsplit("/", 1)[-1], "video", fs[-1]["link"], v["url"], "Pexels License (free, no attribution required)",
                                   license_url="https://www.pexels.com/license/", creator=v["user"]["name"], width=fs[-1].get("width"), height=fs[-1].get("height"), duration=v.get("duration")))
    if typ in ("image", "any"):
        for p in http("https://api.pexels.com/v1/search", {"query": q, "per_page": n}, headers=H).get("photos", []):
            out.append(item("pexels", p["id"], p.get("alt") or p["url"], "image", p["src"]["original"], p["url"], "Pexels License (free, no attribution required)",
                            license_url="https://www.pexels.com/license/", creator=p["photographer"], width=p["width"], height=p["height"]))
    return out


def s_pixabay(q, typ, n, key, cfg):
    out = []; n = max(3, n)
    if typ in ("video", "any"):
        for h in http("https://pixabay.com/api/videos/", {"key": key, "q": q, "per_page": n, "safesearch": "true"}).get("hits", []):
            v = h["videos"].get("large") if h["videos"].get("large", {}).get("url") else h["videos"]["medium"]
            out.append(item("pixabay", h["id"], h.get("tags"), "video", v["url"], h["pageURL"], "Pixabay Content License (free, no attribution required)",
                            license_url="https://pixabay.com/service/license-summary/", creator=h.get("user"), width=v.get("width"), height=v.get("height"), duration=h.get("duration")))
    if typ in ("image", "any"):
        for h in http("https://pixabay.com/api/", {"key": key, "q": q, "per_page": n, "safesearch": "true", "image_type": "photo"}).get("hits", []):
            out.append(item("pixabay", h["id"], h.get("tags"), "image", h["largeImageURL"], h["pageURL"], "Pixabay Content License (free, no attribution required)",
                            license_url="https://pixabay.com/service/license-summary/", creator=h.get("user"), width=h.get("imageWidth"), height=h.get("imageHeight")))
    return out


def s_freesound(q, typ, n, key, cfg):
    if typ not in ("audio", "any"): return []
    d = http("https://freesound.org/apiv2/search/text/", {"query": q, "token": key, "page_size": n, "filter": 'license:("Creative Commons 0" OR "Attribution")',
             "fields": "id,name,url,license,username,duration,previews"})
    return [item("freesound", r["id"], r["name"], "audio", r["previews"]["preview-hq-mp3"], r["url"], "CC0" if "zero" in r["license"] else "CC BY " + (re.search(r"/(\d\.\d)/", r["license"]) or [None, "4.0"])[1],
                 license_url=r["license"], creator=r["username"], duration=r.get("duration"), note="preview mp3 (128k); originals need OAuth") for r in d.get("results", [])]


def s_dvids(q, typ, n, key, cfg):
    t = {"video": "video", "image": "image", "audio": "audio"}.get(typ)
    p = {"api_key": key, "q": q, "max_results": n}
    if t: p["type[]"] = t
    def one(r):
        try: a = http("https://api.dvidshub.net/asset", {"api_key": key, "id": r["id"]})["results"]
        except Exception: return None
        if r.get("type") == "video":
            fs = sorted([f for f in a.get("files", []) if f.get("type", "").startswith("video/mp4")], key=lambda f: f.get("height") or 0)
            url = fs[-1]["src"] if fs else None
        elif r.get("type") == "audio":
            url = (a.get("files") or [{}])[0].get("src")
        else:
            url = a.get("image")
        if url:
            return item("dvids", r["id"], r.get("title"), r.get("type"), url, r.get("url"), "US military (DVIDS) - public domain; credit the photographer/unit", creator=a.get("credit"))
    return pmap(one, http("https://api.dvidshub.net/search", p).get("results", []))


def s_flickr_commons(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    d = http("https://api.flickr.com/services/rest/", {"method": "flickr.photos.search", "api_key": key, "text": q, "is_commons": "true", "per_page": n,
             "extras": "url_l,url_o,owner_name,license,o_dims", "format": "json", "nojsoncallback": 1})
    return [item("flickr_commons", p["id"], p["title"], "image", p.get("url_o") or p.get("url_l"), f"https://www.flickr.com/photos/{p['owner']}/{p['id']}",
                 "No known copyright restrictions (Flickr Commons)", creator=p.get("ownername"), width=p.get("width_o") or p.get("width_l"), height=p.get("height_o") or p.get("height_l"))
            for p in d.get("photos", {}).get("photo", []) if p.get("url_o") or p.get("url_l")]


def s_harvard(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    d = http("https://api.harvardartmuseums.org/object", {"apikey": key, "q": q, "hasimage": 1, "size": n, "fields": "id,title,url,primaryimageurl,people,imagepermissionlevel"})
    return [item("harvard", r["id"], r.get("title"), "image", r["primaryimageurl"], r["url"], "Harvard Art Museums terms - check page (often non-commercial)",
                 creator=((r.get("people") or [{}])[0]).get("name")) for r in d.get("records", []) if r.get("primaryimageurl") and r.get("imagepermissionlevel") == 0]


def s_dpla(q, typ, n, key, cfg):
    t = {"image": "image", "video": "moving image", "audio": "sound"}.get(typ)
    p = {"api_key": key, "q": q, "page_size": n, "rights": "http://rightsstatements.org/vocab/NoC-US/1.0/ OR http://creativecommons.org/publicdomain/*"}
    if t: p["sourceResource.type"] = t
    out = []
    for r in http("https://api.dp.la/v2/items", p).get("docs", []):
        sr = r.get("sourceResource", {}); ti = sr.get("title"); ti = ti[0] if isinstance(ti, list) else ti
        out.append(item("dpla", r["id"], ti, typ if typ != "any" else "image", r.get("object"), r.get("isShownAt"), r.get("rights", "check page"),
                        license_url=r.get("rights", ""), creator=(r.get("provider") or {}).get("name"), note="media_url is a thumbnail; full file on page_url"))
    return out


def s_trove(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    d = http("https://api.trove.nla.gov.au/v3/result", {"key": key, "q": q, "category": "image", "n": n, "encoding": "json", "l-availability": "y/f", "include": "links"})
    out = []
    for c in d.get("category", []):
        for w in c.get("records", {}).get("work", []):
            th = next((i.get("value") for i in w.get("identifier", []) if i.get("linktype") == "thumbnail"), None)
            fu = next((i.get("value") for i in w.get("identifier", []) if i.get("linktype") in ("fulltext", "viewcopy")), None)
            out.append(item("trove", w["id"], w.get("title"), "image", th, fu or w.get("troveUrl"), "freely available online - check rights on page",
                            note="media_url is a thumbnail; full image on page_url"))
    return out


def s_nara(q, typ, n, key, cfg):
    tm = {"video": "Moving Images", "image": "Photographs and other Graphic Materials", "audio": "Sound Recordings"}.get(typ)
    p = {"q": q, "availableOnline": "true", "rows": n}
    if tm: p["typeOfMaterials"] = tm
    d = http("https://catalog.archives.gov/api/v2/records/search", p, headers={"x-api-key": key})
    out = []
    for h in d.get("body", {}).get("hits", {}).get("hits", []):
        r = h["_source"]["record"]
        for o in r.get("digitalObjects", [])[:1]:
            ext = o.get("objectUrl", "").lower()
            mt = "video" if ext.endswith((".mp4", ".mov", ".m4v")) else "audio" if ext.endswith((".mp3", ".wav")) else "image"
            out.append(item("nara", r["naId"], r.get("title"), mt, o["objectUrl"], f"https://catalog.archives.gov/id/{r['naId']}",
                            (r.get("useRestriction") or {}).get("status", "check page") + " (US gov records are usually PD; read the use restriction)"))
    return out


def s_smk(q, typ, n, key, cfg):
    if typ in ("video", "audio"): return []
    d = http("https://api.smk.dk/api/v1/art/search/", {"keys": q, "filters": "[public_domain:true],[has_image:true]", "offset": 0, "rows": n}, timeout=60)
    return [item("smk", r["object_number"], ((r.get("titles") or [{}])[0]).get("title"), "image", r.get("image_native"),
                 f"https://open.smk.dk/artwork/image/{r['object_number']}", "Public domain (SMK open)") for r in d.get("items", []) if r.get("image_native")]

# ------------------------------------------------------------------ registry + CLI
def load_registry():
    return json.load(open(REGISTRY))["sources"]


def key_status(s):
    env = s.get("key_env")
    if not env: return "none", None
    v = os.environ.get(env, "").strip()
    if v: return "set", v
    return ("missing" if s.get("key_required") else "optional"), None


def cmd_list(reg):
    print(f"{'id':19s} {'types':18s} {'key':30s} {'enabled':7s} name")
    for s in reg:
        st, _ = key_status(s)
        k = "-" if st == "none" else f"{s['key_env']} ({'required' if s.get('key_required') else 'optional'}, {'set' if st == 'set' else 'missing' if st == 'missing' else 'unset->' + s.get('fallback', 'default')})"
        print(f"{s['id']:19s} {','.join(s['media_types']):18s} {k:30s} {'yes' if s.get('enabled', True) else 'NO':7s} {s['name']}")
    print(f"\n{len(reg)} sources; {sum(1 for s in reg if s.get('enabled', True))} enabled. Registry: {os.path.abspath(REGISTRY)}")


def download(url, out):
    url = url.replace("http://", "https://") if any(h in url for h in ("nasa.gov", "nypl.org")) else url
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    u = urllib.parse.urlparse(url)
    # honest tool UA + same-site Referer works almost everywhere (ccMixter needs the Referer; Wellcome 403s a bare browser UA);
    # ESO-family pages want a browser UA, so retry with it on 403.
    try:
        data = http(url, raw=True, timeout=900, retries=1, headers={"Accept": "*/*", "Referer": f"{u.scheme}://{u.netloc}/"})
    except urllib.error.HTTPError as e:
        if e.code != 403: raise
        data = http(url, raw=True, timeout=900, retries=1, headers={"Accept": "*/*", "User-Agent": BROWSER_UA, "Referer": f"{u.scheme}://{u.netloc}/"})
    open(out, "wb").write(data)
    print(f"saved {out} ({len(data)/1e6:.1f} MB)")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "download":
        ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("url"); ap.add_argument("-o", required=True)
        a = ap.parse_args(); return download(a.url, a.o)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("query", nargs="?"); ap.add_argument("--list", action="store_true", help="list sources and key status, then exit")
    ap.add_argument("--sources", help="comma list of source ids (default: all enabled)"); ap.add_argument("--type", default="any", choices=["any", "video", "audio", "image"])
    ap.add_argument("-n", type=int, default=6, help="results per source"); ap.add_argument("-o", default="pool.json")
    ap.add_argument("--pd-only", action="store_true", help="keep public domain / CC0 only"); ap.add_argument("--fresh", action="store_true", help="overwrite pool instead of merging")
    a = ap.parse_args()
    reg = load_registry()
    if a.list: return cmd_list(reg)
    if not a.query: ap.error("query required (or --list)")
    byid = {s["id"]: s for s in reg}
    if a.sources:
        bad = [x for x in a.sources.split(",") if x.strip() not in byid]
        if bad: ap.error(f"unknown source(s) {bad}; see --list")
        chosen = [byid[x.strip()] for x in a.sources.split(",") if x.strip()]
    else:
        chosen = [s for s in reg if s.get("enabled", True)]
    if a.type != "any": chosen = [s for s in chosen if a.type in s["media_types"]]
    pool, report = [], {}
    def run(s):
        st, key = key_status(s)
        if st == "missing": return s["id"], [], f"skipped: set {s['key_env']} (free key: {s.get('key_url', 'see SOURCES.md')}). Fallback: {s.get('fallback', '-')}", 0
        fn = globals().get("s_" + s.get("handler", s["id"]))
        if not fn: return s["id"], [], "no handler", 0
        t0 = time.time()
        try: return s["id"], fn(a.query, a.type, a.n, key, s), None, time.time() - t0
        except Exception as e: return s["id"], [], f"ERROR {type(e).__name__}: {str(e)[:120]}", time.time() - t0
    with cf.ThreadPoolExecutor(8) as ex:
        for sid, res, err, dt in ex.map(run, chosen):
            res = [r for r in res if r.get("media_url")]
            report[sid] = (len(res), err, dt); pool += res
    if os.path.exists(a.o) and not a.fresh:
        try:
            old = json.load(open(a.o)); seen = {(x["source"], x["id"]) for x in pool}
            pool += [x for x in old if (x["source"], x["id"]) not in seen]
        except Exception: pass
    if a.pd_only: pool = [x for x in pool if x["pd"]]
    json.dump(pool, open(a.o, "w"), indent=1)
    for sid, (c, err, dt) in report.items():
        print(f"{sid:19s} {c:3d} results {dt:5.1f}s  {err or ''}")
    for x in pool[:80]:
        tag = "PD " if x["pd"] is True else "PD?" if x["pd"] else "BY " if x["attribution"] else "lic"
        print(f"  [{x['source']:17s}] {x['media_type']:5s} {tag} {x['title'][:55]:55s} {x['media_url'][:80]}")
    print(f"wrote {len(pool)} candidates -> {a.o}")


if __name__ == "__main__":
    main()
