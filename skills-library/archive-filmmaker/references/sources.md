# The libraries

What each is good for, how the adapter talks to it, and where its rights statement comes from.
If an API changes, fix the matching function in `scripts/afm_sources.py`.

## Where to look for what

- **Moving image, old:** Internet Archive (Prelinger, A/V Geeks, FedFlix, National Archives),
  Library of Congress (paper prints, Edison), Europeana (European newsreels).
- **Moving image, modern and sharp:** NASA SVS (4K visualisations of Earth, sun, space, oceans,
  climate; time-lapses), NASA Image Library, DVIDS (HD military footage: ships, aircraft,
  weather, landscapes, launches).
- **Space imagery at its best:** Commons for ESO, ESA/Hubble, ESA/Webb and NOIRLab (CC BY 4.0;
  search "ESO", "ESA/Hubble", "ESA/Webb"), plus NASA and SVS.
- **Painting, print, drawing, object:** The Met, NGA, Art Institute of Chicago, Cleveland, Rijksmuseum,
  Smithsonian, NYPL.
- **Science and medicine, drawn and photographed:** Wellcome (micrographs, anatomy, botany;
  much is CC BY), Commons (Haeckel and other plates), Smithsonian specimens.
- **Sound:** Library of Congress National Jukebox (pre-1926 records), Freesound (field
  recordings, ambience, effects; CC0 and CC BY), Openverse audio (Freesound, Jamendo, ccMixter,
  Wikimedia), NASA (mission audio), the soundtracks of the films themselves.
- **Searched by hand (no adapter):** Musopen (public-domain classical recordings; blocks
  scripts, download in a browser), Flickr Commons (also reached through Openverse), the National
  Archives catalogue (catalog.archives.gov; most of its films are mirrored on the Internet
  Archive under `gov.archives.*`), NLM Digital Collections (historical medical films).

## The adapters

| Library | Best for | Rights field the scripts trust | Key |
|---|---|---|---|
| Internet Archive (`ia`) | Moving image: Prelinger, A/V Geeks, FedFlix, NARA, educational and industrial films | `licenseurl` (PD mark / CC0), trusted collections | none |
| NASA (`nasa`) | Space, Earth, science video and stills, mission audio | NASA media policy (US gov work); flags third-party credits | none |
| Library of Congress (`loc`) | Early films (paper prints, Edison), photographs, sound recordings | item `rights` / `rights_advisory` text | none (slow) |
| Europeana (`europeana`) | European newsreels (Open Beelden, Polygoon), photographs, prints | `rights` URI (PD mark / CC0 only) | demo key; `EUROPEANA_API_KEY` |
| Wikimedia Commons (`commons`) | Everything, incl. scans of old plates; some video (WebM/Ogg) | licence template (`License`, `LicenseShortName`) | `AFM_USER_AGENT` with contact |
| Smithsonian (`si`) | Natural history specimens, science, design, aviation | `usage.access == "CC0"` | shared demo quota or `SI_API_KEY` (api.data.gov) |
| The Met (`met`) | Art and objects, very high resolution | `isPublicDomain` | none |
| Rijksmuseum (`rijks`) | Dutch art, prints, drawings, objects | rights label on the digital object ("Public Domain") | none |
| National Gallery of Art (`nga`) | Paintings, prints, drawings, photographs | `openaccess = 1` (CC0) | none (downloads two CSVs once, ~175 MB) |
| NYPL (`nypl`) | Photographs, maps, prints, ephemera of New York and beyond | `publicDomainOnly=true` search filter | `NYPL_API_TOKEN` (required) |
| NASA SVS (`svs`) | 4K data visualisations, time-lapses, Earth and space science | US gov work; item credits scanned for third parties | none |
| Art Institute of Chicago (`aic`) | Paintings, Japanese prints, photographs, design | `is_public_domain` (CC0) | none |
| Cleveland Museum of Art (`cma`) | Paintings, prints, textiles, objects | `share_license_status == "CC0"` | none |
| Wellcome Collection (`wellcome`) | Medicine, anatomy, micrographs, botany, alchemy | the image location's `license.id` (PDM, CC0, BY, BY-SA, BY-NC) | none |
| DVIDS (`dvids`) | Modern HD military footage, stills and audio | US gov work; description scanned for third parties | `DVIDS_API_KEY` (required) |
| Openverse (`openverse`) | Images and sound from many CC sources at once | provider's licence; claims from non-institutions | `OPENVERSE_CLIENT_ID`/`_SECRET` (practically required) |
| Freesound (`freesound`) | Field recordings, ambience, effects | the sound's licence URL | Openverse index or `FREESOUND_API_KEY` for direct access |

Licences the scripts read: CC0, the Public Domain Mark, and Creative Commons BY, BY-SA and NC
(any version, including IGO). ND and all-rights-reserved items are refused. See rights.md for
what each asks of the film.

## Internet Archive

- Search: `advancedsearch.php`, query `(<words>) AND mediatype:movies` plus, by default, a filter
  to public-domain statements or trusted collections (`--ia-loose` removes it).
- Item: `https://archive.org/metadata/<identifier>` gives files and metadata. The scripts pick the
  original upload (best quality), usually MPEG-2 or MPEG-4; derivatives (`.mp4` h.264, `.ogv`)
  are smaller.
- Trusted collections: `prelinger`, `fedflix`, `nasa`; identifiers starting `gov.archives.`
  (US National Archives). Elsewhere a PD licence is an uploader's claim (`PD?`). That includes
  A/V Geeks: it collects prints and marks its own uploads free, and some of those have a
  copyright line in their titles, so read them with `check titles` first.
- Good searches: film titles, "educational film", sponsors ("Bell System", "Encyclopaedia
  Britannica Films", "Coronet"), subjects plus decade.
- Film searches look only in the curated film collections (Prelinger, A/V Geeks, FedFlix,
  ephemera, NASA, National Archives, academic films). Everywhere else, self-published uploads
  marked public domain bury the films for any common word. `--ia-everywhere` searches it all.
- Search titles to stay on subject: `"title:(brain OR neuron OR memory)"`. A bare word also
  matches descriptions, and pulls in every film that mentions it once.
- Later Prelinger uploads (numeric ids like `1627NervousSystem`) often have no licence field.
  Items dated more than 95 years ago come back `PD?` with that reasoning (US publication before
  1931, as of 2026); later ones stay unclear and are refused.
- The same film is often there several times, and one copy may carry its owner's public domain
  mark. Search for it by title: `"title:(pharmacist)"` finds a 1946 film twice, once refused and
  once `PD`. [Prelinger Archives asks for this](https://www.panix.com/~footage/prelarch.html): not
  every film of theirs is free, and the marked copies are the ones to use.
- MPEG-2 files from the Archive often start at 0.4–0.6 s instead of 0. `look.py` now measures
  scene cuts from the seek point, so its times match the cut list's; sheets were always right.
- Old prints breathe: exposure jumps 10–20% from frame to frame. Add
  `"vf": "deflicker=size=7:mode=am"` to the shot's `grade_opts` (it works over time, so
  `cut.py frames` stills won't show it; check a rendered shot).


## NASA Image and Video Library

- Search: `https://images-api.nasa.gov/search?q=...&media_type=video|image|audio`.
- Files: each result's `collection.json` lists renditions (`~orig.mp4`, `~large.mp4`, `~orig.jpg`).
- NASA material is generally not copyrighted in the US, but videos often contain third-party
  photos, stock footage or interviews. Look at a sheet of the whole video; use the NASA-made parts.
- NASA's insignia, logotype and the names of missions can't be used to imply endorsement.

## Library of Congress

- Search: `https://www.loc.gov/search/?q=...&fo=json&fa=online-format:video` (or `image`, `audio`).
- Item: `<item url>?fo=json`: `item.rights` (HTML text) and `resources[].files` / `.video`.
- "No known restrictions on publication" and "public domain" in the rights text count as PD.
  Anything else stays unclear — LoC holds much that is not theirs to clear (oral histories,
  Veterans History Project).
- Good collections: early motion pictures (paper print films, Edison), the National Jukebox
  (78 rpm records; see rights.md for which are public domain), FSA/OWI photographs,
  Prokudin-Gorskii. For a score, search the Jukebox by instrument ("harp solo", "violin solo",
  "cello"): a solo instrument's held notes freeze cleanly; orchestras smear.
- Jukebox audio comes from a streaming service that sends no length, and a transfer can stop
  early without an error. `fetch.py` checks that the file plays to its full duration.
- The [Library’s request limits](https://www.loc.gov/apis/json-and-yaml/working-within-limits/) apply even without a key. The adapter asks for the results section only and spaces requests within each command. Avoid concurrent commands to this service. On refusal or throttling, use a different archive. If the item page is unavailable, its rights remain unverified.

## Europeana

- Search: `https://api.europeana.eu/record/v2/search.json?wskey=KEY&query=...&reusability=open&media=true&qf=TYPE:VIDEO`.
  The scripts ask for `reusability=open,restricted` (PD, CC0, BY, BY-SA, NC, ND) and sort the
  freest first; ND is refused at fetch.
- `edmIsShownBy` is usually the file itself; sometimes it is a web page (fetch refuses HTML).
- Search in the source country's language too.

## Wikimedia Commons

- Search: MediaWiki API, `generator=search` in the File namespace with `filetype:video`,
  `filetype:bitmap` or `filetype:audio`; `imageinfo` with `extmetadata` gives the licence.
- Public-domain templates are uploaders' judgements: `PD?`. Old scans (Haeckel's plates,
  19th-century engravings) are safe; recent photographs need care. CC licences (BY, BY-SA) are
  read from `LicenseUrl`/`LicenseShortName` and used as stated; `Attribution`, when the author
  set one, is kept for the credit.
- Commons holds the big observatories' releases under CC BY 4.0 (ESO, ESA/Hubble, ESA/Webb,
  NOIRLab): often the finest space imagery there is, at 4000+ px. ESA's own uploads are CC BY-SA
  3.0 IGO (share-alike).
- Originals get rate-limited (429) on shared machines; images wider than 3840 px come as
  3840-px renditions, which are not. If an original keeps failing, try later.
- Wikimedia rejects Python's default user agent (403) and rate-limits shared machines (429). Set
  `AFM_USER_AGENT` with a contact address.

## Smithsonian Open Access

- Search: `https://api.si.edu/openaccess/api/v1.0/search?q=<words> AND online_media_type:Images AND media_usage:CC0&api_key=KEY`.
- An open catalog entry may have no usable media. Each media item has `usage.access`; only `CC0` is used. The scripts ask the image service for up
  to 4000 px (`&max=4000`), since the default is a small web image. Many natural-history
  specimen photos are only 1024×768 at source; fine for a stillish shot at zoom 1, not for a push.
  They often carry a file label or scale bar in a corner (remove with `delogo`, see SKILL.md).

## The Met

- Search: `https://collectionapi.metmuseum.org/public/collection/v1.1/search?q=...&hasImages=true&limit=..&offset=..`
  (v1 search was retired on 2026-10-01). Objects: `/public/collection/v1/objects/<id>`.
- `isPublicDomain: true` objects are Open Access (CC0). `primaryImage` is the full image (often
  3000–4000 px, room for a slow push into a surface); a few are small — probe first.
- Objects are shot on grey gradients. To lose the background, push in until the object fills
  the frame, or frame a band across it inside a letterbox.

## Rijksmuseum

- Search: `https://data.rijksmuseum.nl/search/collection?description=...&imageAvailable=true`
  (also `title=`, `creator=`, `type=`). Results are Linked Art ids; each object
  (`https://id.rijksmuseum.nl/<id>`, `Accept: application/ld+json`) holds its name, date and the
  IIIF image under `subject_of → digitally_carried_by → access_point`, with its rights label.
- Dutch terms find more (`kristal`, `glas`, `bloem`).

## National Gallery of Art

- No search API: the open data is on GitHub (`objects.csv`, `published_images.csv`). The scripts
  cache them in `~/.cache/archive-filmmaker/nga/` and match words against title, artist, medium,
  classification and the image description.
- Images come from the IIIF server: `<iiifurl>/full/!4000,4000/0/default.jpg`.

## NYPL Digital Collections

- Search: `https://api.repo.nypl.org/api/v2/items/search?q=...&publicDomainOnly=true` with header
  `Authorization: Token token="<token>"`. Images: `https://images.nypl.org/index.php?id=<imageID>&t=v`.
- Untested without a token; if it fails, check the response shape against the adapter.

## NASA Scientific Visualization Studio

- Search: `https://svs.gsfc.nasa.gov/api/search/?search=<words>&limit=..` (the parameter is
  `search`; `query` is silently ignored and returns the newest pages). Item:
  `https://svs.gsfc.nasa.gov/api/<id>`: `media_groups[].items[].instance` gives each file's
  `url`, `media_type` (Movie, Image), `width`, `height`, `pixels`; `credits[]` lists the people.
- The adapter takes the largest H.264 file (often 4K); ProRes `.mov` masters run to tens of GB
  and are used only when there is nothing else (raise `--max-mb`).
- Treated as US government work, credited to "NASA's Scientific Visualization Studio" plus the
  named makers. Items whose credits or description mention copyright or "courtesy" come back
  unclear: read the page; often only part of it is someone else's.
- Many pages are narrated explainers with titles burned in; the visualisation-only versions
  ("_print", "_noText", "clean" in the filename) are usually on the same page. `extra.files`
  lists them; fetch a specific one by opening the page and using its URL.
- The server sometimes answers 503 for a minute; the scripts retry.

## Art Institute of Chicago

- Search: `https://api.artic.edu/api/v1/artworks/search?q=..&query[term][is_public_domain]=true`.
  With no real match it returns the whole collection in catalogue order, so the adapter keeps
  only works whose title, subjects or medium contain a search word.
- Images: IIIF, `https://www.artic.edu/iiif/2/<image_id>/full/3000,/0/default.jpg`. The server
  answers only some widths (843, 1686, 3000); 3000 is the largest, and smaller originals come back
  at their own size.

## Cleveland Museum of Art

- Search: `https://openaccess-api.clevelandart.org/api/artworks/?q=..&cc0=1&has_image=1`.
- `images.print` is a JPEG of about 3400 px: what the adapter takes. `images.full` is often a
  TIFF master of 300 MB or more, used only when no JPEG reaches 2000 px.

## Wellcome Collection

- Search: `https://api.wellcomecollection.org/catalogue/v2/images?query=..&locations.license=pdm,cc-0,cc-by,cc-by-sa,cc-by-nc,cc-by-nc-sa`.
  Each image's `locations[0]` has the IIIF `info.json`, the licence (id, label, URL) and a credit.
- Files: `<iiif base>/full/!4000,4000/0/default.jpg`.
- Much of the modern scientific photography (micrographs, crystals) is CC BY-NC: fine for art
  films, not for promotion. The historical prints and engravings are mostly Public Domain Mark.

## DVIDS

- Needs a free key (https://api.dvidshub.net, sign up). Search
  `https://api.dvidshub.net/search?api_key=..&q=..&type[]=video&max_results=..`; asset
  `https://api.dvidshub.net/asset?api_key=..&id=video:<n>`: `files[]` with `src`, `width`,
  `height`, `size`, `bitrate`. The adapter takes the largest file.
- US military work is public domain, but there is no rights field: descriptions mentioning
  copyright, "courtesy" or licensed material come back unclear. Contractor music sometimes rides
  on the soundtrack; use the picture and replace the sound.
- Untested without a key; if it fails, check the response against the fields above.

## Openverse

- `https://api.openverse.org/v1/images/` and `/v1/audio/` with `q` and
  `license=cc0,pdm,by,by-sa,by-nc,by-nc-sa`. Records carry `url` (the file),
  `foreign_landing_url` (the page), `license`, `license_version`, `license_url`, `creator`,
  `provider` and a ready-made `attribution`.
- Anonymous searches are throttled hard on shared machines (a six-hour lockout was seen).
  Register a free app (https://api.openverse.org/v1/#tag/auth: POST name, description and email
  to `/v1/auth_tokens/register/`, confirm the email), then set `OPENVERSE_CLIENT_ID` and
  `OPENVERSE_CLIENT_SECRET`; the adapter gets and renews the token itself.
- Licences from museums and libraries are used as stated. From Flickr and other photo sites they
  are claims (`BY?`, `PD?`): look before using. Sound platforms where uploaders are the authors
  (Freesound, Jamendo, ccMixter, Wikimedia) are used as stated.
- Untested here (the machine was throttled); written to the documented fields.

## Freesound

- Without a key, a request for `--sources freesound --kind audio` searches the subset indexed by Openverse. Results retain the Openverse ID, original Freesound link, licence and credit.
- Direct access uses a free key (https://freesound.org/apiv2/apply). Search
  `https://freesound.org/apiv2/search/text/?query=..&token=..&filter=license:("Creative Commons 0" OR "Attribution" OR "Attribution NonCommercial")`.
- The scripts download the high-quality preview (MP3, about 128 kbit/s): enough for beds,
  ambience and effects under a mix. For a hero sound, sign in on the page and download the
  original WAV/FLAC by hand, then use it as a `file` source and note its licence.
- Search like a sound recordist: "room tone", "field recording", "hydrophone", "contact mic",
  "wind in pines", "distant thunder", "tape hiss", "projector".
- Check each original recording page before use.

