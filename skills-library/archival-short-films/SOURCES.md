# SOURCES.md - per-source recipes

Detailed, copy-paste recipes for every source in `sources.json` (the machine-readable registry that `scripts/search_sources.py` reads). Everything works with plain `curl` + `python3`; no SDKs, no platform tools. All no-key sources were checked live on 2026-12-14 with a real search **and** a real download.

Conventions: send an honest User-Agent (`-A "my-agent/1.0"`); use `-L` and `--retry 2`; prefer https everywhere; download whole files (partial MP4s miss the moov atom); keep the page URL and licence of every file you download (it feeds clips.csv and credits.txt).

| id | source | media | key | attribution |
|---|---|---|---|---|
| pfa | publicfootagearchive.com (NARA films, shot-level) | video | none | not required (public domain / CC0) |
| ia | Internet Archive | video, audio, image | none | PD: none. Some items are CC BY - read licenseurl |
| ia_military_bands | US military band recordings (Internet Archive) | audio | none | credit the band as courtesy |
| musopen | Musopen Collection (Internet Archive) | audio | none | not required (public domain / CC0) |
| nasa | NASA Image and Video Library | video, audio, image | none | credit NASA as courtesy |
| svs | NASA Scientific Visualization Studio | video, image | none | credit 'NASA's Scientific Visualization Studio' requested |
| loc | Library of Congress | video, audio, image | none | per item |
| europeana | Europeana | video, audio, image | EUROPEANA_KEY (optional) | required for CC BY items |
| commons | Wikimedia Commons | video, audio, image | none | required for CC BY/BY-SA (author + license) |
| openverse_images | Openverse images (Flickr, Wikimedia, museums aggregated) | image | none | results[].attribution is a ready-made credit line for CC BY |
| openverse_audio | Openverse audio (Freesound, Jamendo, Wikimedia audio) | audio | none | results[].attribution |
| ccmixter | ccMixter | audio | none | required (CC BY): title, artist, license |
| smithsonian | Smithsonian Open Access (incl. Archives of American Art via SI_UNIT=AAA) | image | SI_API_KEY (optional) | not required (public domain / CC0) |
| met | The Metropolitan Museum of Art | image | none | not required (public domain / CC0) |
| rijks | Rijksmuseum | image | none | not required (public domain / CC0) |
| nga | National Gallery of Art | image | none | not required (public domain / CC0) |
| nypl | New York Public Library (PD items) | image | none | not required (public domain / CC0) |
| aic | Art Institute of Chicago | image | none | not required (public domain / CC0) |
| cma | Cleveland Museum of Art | image | none | not required (public domain / CC0) |
| wellcome | Wellcome Collection | image | none | required for cc-by ('Wellcome Collection, CC BY 4.0') |
| getty | J. Paul Getty Museum (Open Content) | image | none | not required (public domain / CC0) |
| mia | Minneapolis Institute of Art | image | none | not required (public domain / CC0) |
| eso | European Southern Observatory | image, video | none | REQUIRED: 'Credit: ESO' (or credit line on page), CC BY 4.0 |
| esawebb | ESA/Webb | image, video | none | REQUIRED: credit line from page (e.g. 'ESA/Webb, NASA & CSA, |
| esahubble | ESA/Hubble | image, video | none | REQUIRED: 'ESA/Hubble & NASA' + credit line, CC BY 4.0 |
| pexels | Pexels | video, image | PEXELS_API_KEY (required) | not required (appreciated) |
| pixabay | Pixabay (images + video) | video, image | PIXABAY_API_KEY (required) | not required |
| freesound | Freesound | audio | FREESOUND_API_KEY (required) | required for CC BY |
| dvids | DVIDS (US military media) | video, image, audio | DVIDS_API_KEY (required) | credit photographer/unit as courtesy |
| flickr_commons | Flickr Commons | image | FLICKR_API_KEY (required) | courtesy credit to the institution |
| harvard | Harvard Art Museums | image | HARVARD_API_KEY (required) | required: 'Harvard Art Museums' |
| dpla | Digital Public Library of America | image, video, audio | DPLA_API_KEY (required) | per item |
| trove | Trove (National Library of Australia) | image | TROVE_API_KEY (required) | per item |
| nara | US National Archives Catalog | video, image, audio | NARA_API_KEY (required) | not required (public domain / CC0) |
| smk | SMK - National Gallery of Denmark | image | none | not required (public domain / CC0) |

## Licence quick guide
- **Public domain / PDM / CC0 / US-government work / "no known copyright restrictions"**: use freely; credit as a courtesy. "US government" and "pre-1929/1923 publication" PD claims are US-only.
- **CC BY / CC BY-SA**: allowed; credit is required (title, creator, source, licence + link). BY-SA: the film inherits share-alike.
- **Pexels / Pixabay licences**: free use without attribution, but not CC; don't redistribute the raw files as stock.
- **Avoid**: NC (non-commercial) and ND (no derivatives) - an edit is a derivative.

## No-key sources (verified)
Set `Q=clock` (URL-encode spaces as %20 or +).

### publicfootagearchive.com (first-class source)
- Search JSON (all collections): `curl -s "https://publicfootagearchive.com/api/search?q=$Q"` . Restrict to a collection with `in=`: `spies`, `stock-shots`, `iron-curtain` (same as the site URLs `/search/?in=spies`). Returns an array of *shots*: `{id, caption, from, length, levels:[t,e], ...}`. `from`/`length` are seconds inside the film file; `levels` is a brightness/contrast hint (feed to build.py "levels").
- Media: `https://publicfootagearchive.com/media/<id>.mp4` (576x428 preview of that shot; `-L`). Human page: `https://publicfootagearchive.com/search/?shot=<id>` (use as the clip's source URL).
- Download: ```bash
curl -sL -o raw/pfa_<id>.mp4 "https://publicfootagearchive.com/media/<id>.mp4"
```
- Grade it (grain + levels + crop 4 px edges) and use short shots (1-4 s); the previews are small, so don't hold them long full-screen without grain.
- License: US-government films (NARA) = public domain in the US. Still run the safety pass: many shots are war, weapons, bodies, or smoking.

### Internet Archive
```bash
# video search (PD collections or explicit PD licenseurl); change mediatype to audio / image
curl -s "https://archive.org/advancedsearch.php?q=(clock)+AND+mediatype:movies+AND+(licenseurl:*publicdomain*+OR+licenseurl:*zero*+OR+collection:(prelinger+OR+nasa+OR+FedFlix))&fl[]=identifier&fl[]=title&fl[]=licenseurl&rows=10&output=json&sort[]=downloads+desc"
# files for an item, then download the smallest mp4 (derivative) - originals can be GBs
curl -s "https://archive.org/metadata/<identifier>" | python3 -c "import sys,json;[print(f['name'],f.get('size'),f.get('length')) for f in json.load(sys.stdin)['files'] if f['name'].endswith(('.mp4','.ogv','.mp3'))]"
curl -sL -o raw/ia.mp4 "https://archive.org/download/<identifier>/<file.mp4>"
```
Gotchas: `licenseurl` is frequently absent even for PD items - open `https://archive.org/details/<identifier>` and confirm. Image items are thumbnail quality. Music: Musopen collection is Public Domain Mark (section 4).

### NASA (no key)
```bash
curl -s "https://images-api.nasa.gov/search?q=moon&media_type=video&page_size=10"   # media_type: video|audio|image
curl -s "https://images-api.nasa.gov/asset/<nasa_id>"      # list of hrefs; pick ~medium.mp4 / ~small.mp4 / ~large.jpg / ~128k.mp3
curl -sL -o raw/nasa.mp4 "https://assets.nasa.gov/video/<id>/<id>~medium.mp4"   # replace http:// with https:// and %20 for spaces
```
Gotchas: `http://` links return "Empty reply"; some "audio" items are 80 MB podcasts. NASA content is generally PD but astronauts/logos carry non-endorsement rules - fine for art, don't imply endorsement.

### Library of Congress (no key)
```bash
curl -s "https://www.loc.gov/search/?q=clock&fa=online-format:video&fo=json&c=10"   # also online-format:audio|image
curl -s "https://www.loc.gov/item/<id>/?fo=json"     # item JSON: .resources[].files[][] has {mimetype,url,size}; .item.rights_advisory = rights
curl -sL -o raw/loc.mp4 "<url of the video/mp4 file>"
```
Item JSON can take 10-60 s: fetch in parallel with a long timeout. Rights vary item by item - read `rights_advisory`. Audio from the National Jukebox is 78rpm shellac: not usable as film music.

### Europeana (demo key `api2demo`)
```bash
curl -s "https://api.europeana.eu/record/v2/search.json?wskey=api2demo&query=clock&qf=TYPE:VIDEO&reusability=open&rows=10&profile=standard"   # TYPE: VIDEO|SOUND|IMAGE
# each item: .edmIsShownBy[0] = media URL, .rights[0] = license URI, .guid = page
curl -sL -o raw/eu.mp4 "<edmIsShownBy>"      # download the WHOLE file; a Range/partial mp4 has no moov atom and won't decode
```
Rights: prefer `publicdomain/mark` and `publicdomain/zero`; CC-BY needs credit; avoid `-nc`/`-nd`. Demo key is rate-limited: get a free key (pro.europeana.eu) for heavy use.

### Wikimedia Commons (no key)
```bash
curl -s -G "https://commons.wikimedia.org/w/api.php" --data-urlencode "gsrsearch=filetype:video clock" \
  -d action=query -d generator=search -d gsrnamespace=6 -d gsrlimit=20 -d prop=imageinfo \
  --data-urlencode "iiprop=url|mime|size|extmetadata" -d iiextmetadatafilter=LicenseShortName -d format=json
```
`filetype:` values: `video`, `audio`, `bitmap`. Gotcha: when busy it answers **HTTP 200** with `{"error":{"code":"cirrussearch-too-busy-error"}}` - sleep 2-10 s and retry up to 6 times. `.ogv`/`.ogg` report mime `application/ogg`. License in `extmetadata.LicenseShortName.value` (use "Public domain", "CC0"; CC-BY needs credit). Download `imageinfo[0].url` directly; ffmpeg reads ogv/webm fine.

### Smithsonian Open Access (stills; DEMO_KEY)
```bash
curl -s "https://api.si.edu/openaccess/api/v1.0/search?api_key=DEMO_KEY&q=clock+AND+online_media_type:Images+AND+media_usage:CC0&rows=10"
# image: .response.rows[].content.descriptiveNonRepeating.online_media.media[0].content  (ids.si.edu URL) + "&max=2400"
curl -sL -o raw/si.jpg "https://ids.si.edu/ids/deliveryService?id=<ID>&max=2400"
```
DEMO_KEY has a tiny hourly quota (HTTP 429): batch your searches or use a free api.data.gov key (`SI_API_KEY`). No video/audio.

### The Met (stills, no key)
```bash
curl -s "https://collectionapi.metmuseum.org/public/collection/v1.1/search?q=clock&hasImages=true&isPublicDomain=true&limit=20"   # v1 /search is gone (410)
curl -s "https://collectionapi.metmuseum.org/public/collection/v1/objects/<objectID>"   # .primaryImage (full), .objectURL, .title
```

### Rijksmuseum (stills, no key; Linked Art)
```bash
H='Accept: application/ld+json'
curl -s -H "$H" "https://data.rijksmuseum.nl/search/collection?title=clock&imageAvailable=true"      # .orderedItems[].id
curl -s -H "$H" "<object id>"                      # .shows[0].id   (VisualItem)
curl -s -H "$H" "<VisualItem id>"                  # .digitally_shown_by[0].id (DigitalObject)
curl -s -H "$H" "<DigitalObject id>"               # .access_point[0].id = IIIF image URL
curl -sL -o raw/rijks.jpg "<IIIF base>/full/2400,/0/default.jpg"                          # request a width; full is enormous
```

### National Gallery of Art (stills; CSV open data)
```bash
curl -sL -o nga_images.csv "https://raw.githubusercontent.com/NationalGalleryOfArt/opendata/main/data/published_images.csv"   # ~100 MB, cache it
# filter in python: openaccess==1 and viewtype=="primary" and keywords in assistivetext; image = iiifurl + "/full/!2400,2400/0/default.jpg"
```
Page: `https://www.nga.gov/collection/art-object-page.<depictstmsobjectid>.html`. No live search API; the CSV is the key-free route.

### NYPL (stills; PD CSV mirror)
```bash
curl -sL -o nypl_pd.csv "https://raw.githubusercontent.com/NYPL-publicdomain/data-and-utilities/master/items/pd_items_1.csv"
# filter: Resource Type == "still image" and keywords in Title/Subject Topical/Description; image id is in the "First Image" column (id=...)
curl -sL -o raw/nypl.jpg "https://images.nypl.org/index.php?id=<imageID>&t=g"      # t=g full res (can be 9000 px); t=w ~760 px. https only
```
The official API (api.repo.nypl.org) needs a free token and the site search is bot-walled, hence the CSV route.

### Openverse (images + audio; no key)
```bash
curl -s -A "my-agent/1.0" "https://api.openverse.org/v1/images/?q=clock&license=cc0,pdm&page_size=20"     # add ,by,by-sa if you will credit
curl -s -A "my-agent/1.0" "https://api.openverse.org/v1/audio/?q=piano&license=cc0,pdm,by&page_size=20"
# results[]: url (file), foreign_landing_url (page), creator, license, license_version, license_url, attribution (ready-made credit), width/height, duration (ms), source
```
Aggregates Flickr (incl. Flickr Commons -> license pdm), Wikimedia, many museums, Freesound, Jamendo, Wikimedia audio. Anonymous limit is small per IP (HTTP 429 "throttled ... available in N seconds"): batch keywords, wait, or register an app (oauth2 client credentials) for higher limits.

### NASA Scientific Visualization Studio (no key)
```bash
curl -s "https://svs.gsfc.nasa.gov/api/search/?search=moon&limit=10"         # results[]: id, title, result_type
curl -s "https://svs.gsfc.nasa.gov/api/5692"                                  # main_video.url (1080p mp4), main_image.url, media_groups[].items[].instance {url, media_type Movie|Image, width, height}
curl -sL -o raw/svs.mp4 "https://svs.gsfc.nasa.gov/vis/a000000/a005600/a005692/phases_2027_fancy_s_1080p30.mp4"   # http->https
```
Public domain; credit "NASA's Scientific Visualization Studio" requested. Files are big (100+ MB for 1080p): pick the 720p/360p instance for scouting.

### ccMixter (CC music; no key)
```bash
curl -s "https://ccmixter.org/api/query?search=piano&search_type=any&f=json&limit=20"
# [].upload_name, user_real_name, file_page_url, license_name, license_url, files[].download_url
curl -sL -e "https://ccmixter.org/" -o music/cc.mp3 "<download_url>"      # needs a same-site Referer, else 403
```
Mostly CC BY (credit required); skip anything whose license_url contains `-nc`. Run noise_check (quality varies).

### US military bands and Musopen (Internet Archive presets; no key)
```bash
curl -s "https://archive.org/advancedsearch.php?q=(march)+AND+mediatype:audio+AND+creator:(%22united+states+navy+band%22+OR+%22us+army+band%22+OR+%22united+states+marine+band%22+OR+%22air+force+band%22)+AND+-identifier:78_*+AND+-collection:78rpm&fl[]=identifier&fl[]=title&fl[]=licenseurl&rows=20&output=json"
curl -s "https://archive.org/advancedsearch.php?q=collection:musopen+AND+mediatype:audio&fl[]=identifier&fl[]=title&rows=40&output=json"   # ~34 PD-Mark albums
```
Then `/metadata/<id>` -> mp3 file -> `/download/<id>/<file>` (same as Internet Archive). The band search also returns 78rpm transfers (identifiers starting `78_`): exclude them, they are shellac noise.

### Art Institute of Chicago (CC0 stills; no key)
```bash
curl -s -H "AIC-User-Agent: my-agent (me@example.com)" "https://api.artic.edu/api/v1/artworks/search?q=clock&query[term][is_public_domain]=true&fields=id,title,image_id,artist_title&limit=20"
curl -sL -o raw/aic.jpg "https://www.artic.edu/iiif/2/<image_id>/full/1686,/0/default.jpg"     # 843 or 1686 wide are the cached sizes
```
Page: `https://www.artic.edu/artworks/<id>`.

### Cleveland Museum of Art (CC0 stills; no key)
```bash
curl -s "https://openaccess-api.clevelandart.org/api/artworks/?q=clock&cc0=1&has_image=1&limit=20"
# data[]: title, url (page), creators[0].description, images.web.url | images.print.url | images.full.url (very large tif/jpg)
```

### Wellcome Collection (PDM / CC0 / CC BY stills; no key)
```bash
curl -s "https://api.wellcomecollection.org/catalogue/v2/images?query=clock&locations.license=pdm,cc-0,cc-by&pageSize=20"
# results[].locations[0].url = IIIF info.json ; .license {id,label,url} ; .source {id,title}
curl -sL -o raw/wellcome.jpg "https://iiif.wellcomecollection.org/image/<ID>/full/!2048,2048/0/default.jpg"   # 'full/max' also works
```
Page: `https://wellcomecollection.org/works/<source.id>`. CC BY needs "Wellcome Collection, CC BY 4.0". Gotcha: a bare browser User-Agent gets 403; curl's default UA or an honest tool UA works. Medical imagery: check kid-safety.

### J. Paul Getty Museum (Open Content stills; no key; SPARQL)
```bash
curl -s -H "Accept: application/sparql-results+json" --data-urlencode 'query=PREFIX crm: <http://www.cidoc-crm.org/cidoc-crm/> SELECT DISTINCT ?o WHERE { ?o a crm:E22_Human-Made_Object ; rdfs:label ?name . FILTER(CONTAINS(LCASE(STR(?name)),"clock")) } LIMIT 20' https://data.getty.edu/museum/collection/sparql
curl -s -H "Accept: application/json" "<object uri>"      # representation[0].id = IIIF image (…/full/full/0/default.jpg); subject_of[] has the getty.edu/art/collection page
curl -sL -o raw/getty.jpg "https://media.getty.edu/iiif/image/<uuid>/full/!2400,2400/0/default.jpg"
```
Objects with a representation image are Open Content (free, no restrictions). The CONTAINS query is slow (5-40 s).

### Minneapolis Institute of Art (PD stills; no key)
```bash
curl -s "https://search.artsmia.org/clock%20public_access:1%20image:valid%20rights_type:%22Public%20Domain%22?size=20"     # Elasticsearch hits[]._source {id,title,artist,image_width,image_height}
curl -sL -o raw/mia.jpg "https://1.api.artsmia.org/<id>.jpg"     # ~800 px only; page https://collections.artsmia.org/art/<id>
```

### ESO, ESA/Webb, ESA/Hubble (CC BY 4.0 space imagery + video; no key; HTML)
All three run the same CMS. Search pages embed JS objects; parse them (send a browser User-Agent).
```bash
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
curl -s -A "$UA" "https://www.eso.org/public/images/?search=nebula" | grep -oE "id: '[a-z0-9-]+',\s*title: '[^']*'"     # also https://esawebb.org/images/?search=  https://esahubble.org/images/?search=
curl -sL -o raw/eso.jpg "https://cdn.eso.org/images/large/<id>.jpg"                     # webb: https://cdn.esawebb.org/archives/images/large/<id>.jpg ; hubble: https://cdn.esahubble.org/archives/images/large/<id>.jpg
# videos: list page has only links -> open the detail page and take the 1080p file
curl -s -A "$UA" "https://esawebb.org/videos/?search=galaxy" | grep -oE 'href="/videos/[a-z0-9-]*[0-9][a-z0-9-]*/"' | sort -u
curl -s -A "$UA" "https://esawebb.org/videos/weic2215a/" | grep -oE 'https://cdn\.esawebb\.org/[^"]+\.(mp4|m4v)'   # e.g. .../hd_1080p25_screen/weic2215a.mp4 ; ESO: https://cdn.eso.org/videos/medium_podcast/<id>.mp4
# credit line: <div class="credit"><p>…</p> on the detail page
```
**Attribution required** (CC BY 4.0): e.g. "Credit: ESO/…", "ESA/Webb, NASA & CSA, …", "ESA/Hubble & NASA". Large originals (7000+ px) are great for Ken Burns. ESA/Hubble sits behind Cloudflare and may challenge non-browser clients; NASA's library carries most Hubble/Webb imagery as PD.

## Keyed sources (free keys; skipped automatically when the env var is unset)
Each recipe below follows the provider's official docs. Without the key every one was checked to refuse cleanly (401/400/403); the with-key path was not exercised on the test box.

### Pexels - `PEXELS_API_KEY` (video + photos; Pexels License, no attribution needed)
```bash
curl -s -H "Authorization: $PEXELS_API_KEY" "https://api.pexels.com/videos/search?query=clock&per_page=15"   # videos[].video_files[] {link,width,height,file_type}; url; user.name; duration
curl -s -H "Authorization: $PEXELS_API_KEY" "https://api.pexels.com/v1/search?query=clock&per_page=15"       # photos[].src.original
```
Modern stock (not archival) - useful for texture/bridging shots. 200 req/hr.

### Pixabay - `PIXABAY_API_KEY` (video + images; Pixabay Content License)
```bash
curl -s "https://pixabay.com/api/videos/?key=$PIXABAY_API_KEY&q=clock&per_page=20&safesearch=true"   # hits[].videos.{large,medium,small}.url, pageURL, user, duration
curl -s "https://pixabay.com/api/?key=$PIXABAY_API_KEY&q=clock&image_type=photo&per_page=20&safesearch=true"   # hits[].largeImageURL
```
Pixabay Music has no API (download by hand from pixabay.com/music if wanted). 100 req/min; cache 24 h.

### Freesound - `FREESOUND_API_KEY` (sounds/music; CC0 or CC BY)
```bash
curl -s -G "https://freesound.org/apiv2/search/text/" --data-urlencode "query=piano" --data-urlencode "token=$FREESOUND_API_KEY" \
  --data-urlencode 'filter=license:("Creative Commons 0" OR "Attribution")' --data-urlencode "fields=id,name,url,license,username,duration,previews"
# previews["preview-hq-mp3"] downloads with the token; original files need OAuth2. No key? use Openverse audio (indexes Freesound).
```

### DVIDS - `DVIDS_API_KEY` (US military video/photo/audio; public domain)
```bash
curl -s "https://api.dvidshub.net/search?api_key=$DVIDS_API_KEY&q=sunrise&type[]=video&max_results=20"   # results[] {id: "video:123", title, url}
curl -s "https://api.dvidshub.net/asset?api_key=$DVIDS_API_KEY&id=video:123"                           # results.files[].src (mp4 by height); images: results.image
```
Lots of combat footage: apply the kid-safety pass strictly.

### Flickr Commons - `FLICKR_API_KEY` (no known copyright restrictions)
```bash
curl -s "https://api.flickr.com/services/rest/?method=flickr.photos.search&api_key=$FLICKR_API_KEY&text=clock&is_commons=true&extras=url_l,url_o,owner_name,license&per_page=30&format=json&nojsoncallback=1"
```
Includes Biodiversity Heritage Library, NOAA, LoC, many museums. No-key route: Openverse images (filter license=pdm). The public feed `photos_public.gne` is not licence-filtered: don't use it.

### Harvard Art Museums - `HARVARD_API_KEY`
```bash
curl -s "https://api.harvardartmuseums.org/object?apikey=$HARVARD_API_KEY&q=clock&hasimage=1&size=20&fields=id,title,url,primaryimageurl,imagepermissionlevel"
```
Use only imagepermissionlevel=0. Terms are restrictive (often non-commercial): credit "Harvard Art Museums" and check the page.

### DPLA - `DPLA_API_KEY` (US libraries aggregator)
```bash
curl -s -X POST "https://api.dp.la/v2/api_key/you@example.com"      # emails you a key
curl -s -G "https://api.dp.la/v2/items" --data-urlencode "api_key=$DPLA_API_KEY" --data-urlencode "q=clock" --data-urlencode "rights=http://rightsstatements.org/vocab/NoC-US/1.0/" --data-urlencode "page_size=20"
# docs[].object = thumbnail; isShownAt = provider page with the full file; rights = license URI
```

### Trove (National Library of Australia) - `TROVE_API_KEY`
```bash
curl -s "https://api.trove.nla.gov.au/v3/result?key=$TROVE_API_KEY&category=image&q=clock&l-availability=y/f&include=links&encoding=json&n=20"
# category[].records.work[].identifier[] (linktype thumbnail / viewcopy), troveUrl. Check rights per item.
```

### US National Archives Catalog - `NARA_API_KEY`
```bash
curl -s -H "x-api-key: $NARA_API_KEY" "https://catalog.archives.gov/api/v2/records/search?q=clock&typeOfMaterials=Moving%20Images&availableOnline=true&rows=20"
# body.hits.hits[]._source.record {naId, title, useRestriction, digitalObjects[].objectUrl}; page https://catalog.archives.gov/id/<naId>
```
Key by email request (Catalog_API@nara.gov). Without a key the same URL returns the web app (HTML), not JSON. No-key route to NARA films: publicfootagearchive.com (shot-level) and Internet Archive FedFlix.

### SMK - National Gallery of Denmark (no key; disabled by default)
```bash
curl -s "https://api.smk.dk/api/v1/art/search/?keys=clock&filters=%5Bpublic_domain:true%5D,%5Bhas_image:true%5D&rows=20"   # items[].image_native, titles[0].title, object_number
```
Timed out from the test box on 2026-12-14, so it ships disabled; run it with `--sources smk`.


## Dropped or not included (checked 2026-12-14)
| Candidate | Why |
|---|---|
| British Pathé | Commercial licensing (paid); site behind a bot wall. Not free to reuse. |
| Free Music Archive API | API retired (404). FMA music still reachable through Openverse audio/Jamendo or by hand. |
| Pixabay Music | No API for music (Pixabay key covers images/video only). |
| NOAA Photo Library | Site redirects to noaa.gov and returns 403 to scripts; no API. NOAA images are on Flickr Commons / Commons / Openverse. |
| USGS multimedia | No public search API. USGS imagery is on Commons/Openverse ("USGS"). |
| ESA (esa.int multimedia) | No API and mixed licences (CC BY-SA 3.0 IGO). ESA/Webb and ESA/Hubble included instead. |
| Paris Musées | Requires a registered token and GraphQL; couldn't verify. |
| Yale LUX / YCBA | LUX search returned HTTP 202 (no data) every time from scripts. |
| Biodiversity Heritage Library API | Key required and it returns book pages, not images; BHL illustrations are in Flickr Commons (`flickr_commons`) and on Openverse/Commons. |
| Smithsonian Archives of American Art | Not separate: use `smithsonian` with `SI_UNIT=AAA`. |
| Finna (Finland), Museums Victoria, Science Museum Group | Cloudflare/CloudFront bot challenge from scripts (403). |
| Brooklyn Museum, Cooper Hewitt | Key/token required and low archival-video value; not added (easy to add via the steps in SKILL.md). |
| National Archives catalog "proxy" endpoint | Undocumented internal endpoint of the website; the official v2 API (keyed) is used instead. |
