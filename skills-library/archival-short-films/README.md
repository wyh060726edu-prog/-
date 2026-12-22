# archival-short-films

An agent skill for making wordless, music-driven **archival short films** (60-120 s) from free media archives. Give it a theme. It searches the archives, builds a pool of candidates, picks shots from contact sheets, cuts them to the beat of a clean track, checks safety and licences, and hands back an MP4 with a clips.csv and a credits file.

**35 sources** are in a single registry (`sources.json`). **25 work with no key**, and 9 more turn on when you add a free key.
| | No key | With free key | Total |
|---|---|---|---|
| Video | 10 | 5 | 15 |
| Stills | 20 | 8 | 29 |
| Audio / music | 9 | 4 | 13 |
(Several sources carry more than one media type. One more, SMK, ships disabled.) The sources include publicfootagearchive.com, Internet Archive (plus US military band and Musopen presets), NASA, NASA SVS, Library of Congress, Europeana, Wikimedia Commons, Openverse, ccMixter, Smithsonian, the Met, Rijksmuseum, National Gallery of Art, NYPL, Art Institute of Chicago, Cleveland Museum of Art, Wellcome Collection, Getty, Minneapolis Institute of Art, ESO, ESA/Webb and ESA/Hubble. Keyed: Pexels, Pixabay, Freesound, DVIDS, Flickr Commons, Harvard Art Museums, DPLA, Trove and the US National Archives. Run `python3 scripts/search_sources.py --list` for the live table, and see [SOURCES.md](SOURCES.md) for the curl recipes.

It works with any agent: Claude Code, Cursor, Codex, Gemini CLI, or a person at a terminal. It needs only shell, curl, python3 and ffmpeg.

## Install
```bash
git clone https://github.com/nicholaspatten/archival-short-films
# Claude Code (personal):    cp -r archival-short-films ~/.claude/skills/archival-short-films
# Claude Code (project):     cp -r archival-short-films .claude/skills/archival-short-films
# Cursor:                    cp -r archival-short-films .cursor/skills/archival-short-films
# Codex / other agents:      put the folder in the repo and tell the agent "read archival-short-films/SKILL.md and follow it"
pip install -r archival-short-films/requirements.txt       # numpy (beat tracking + noise check)
```
Requirements: ffmpeg/ffprobe (any normal build with libx264), python3 3.9+, internet, and a few GB of scratch space.

## API keys (all optional)
Copy `.env.example` to `.env` and fill in the keys you have. Load them with `set -a; . ./.env; set +a` before running the scripts. Keys are read only from these environment variables and are never written to disk by the scripts. `.env` is git-ignored.
| Source | Env var | Needed? | Get one |
|---|---|---|---|
| Europeana | `EUROPEANA_KEY` | optional (falls back to api2demo demo key) | https://pro.europeana.eu/page/get-api |
| Smithsonian Open Access (incl. Archives of American Art via SI_UNIT=AAA) | `SI_API_KEY` | optional (falls back to DEMO_KEY) | https://api.data.gov/signup/ |
| Pexels | `PEXELS_API_KEY` | required (source skipped without it) | https://www.pexels.com/api/ |
| Pixabay (images + video) | `PIXABAY_API_KEY` | required (source skipped without it) | https://pixabay.com/api/docs/ |
| Freesound | `FREESOUND_API_KEY` | required (source skipped without it) | https://freesound.org/apiv2/apply/ |
| DVIDS (US military media) | `DVIDS_API_KEY` | required (source skipped without it) | https://api.dvidshub.net/ (register) |
| Flickr Commons | `FLICKR_API_KEY` | required (source skipped without it) | https://www.flickr.com/services/apps/create/ |
| Harvard Art Museums | `HARVARD_API_KEY` | required (source skipped without it) | https://harvardartmuseums.org/collections/api |
| Digital Public Library of America | `DPLA_API_KEY` | required (source skipped without it) | https://pro.dp.la/developers/api-codex (POST /v2/api_key/{email}) |
| Trove (National Library of Australia) | `TROVE_API_KEY` | required (source skipped without it) | https://trove.nla.gov.au/about/create-something/using-api |
| US National Archives Catalog | `NARA_API_KEY` | required (source skipped without it) | email Catalog_API@nara.gov for a key |
Other optional settings: `PFA_IN` (spies | stock-shots | iron-curtain), `SI_UNIT` (e.g. AAA for the Archives of American Art), `CACHE_DIR`, and `SOURCES_JSON` (an alternate registry).

## What's inside
| File | Purpose |
|---|---|
| `SKILL.md` | The workflow: intake, sources, creative process, music rules, edit, safety and licensing, verification, deliverable |
| `SOURCES.md` | Per-source curl recipes, licence filters, gotchas, and what was dropped and why |
| `sources.json` | Machine-readable registry (one entry per source) |
| `scripts/search_sources.py` | Registry-driven search and download across every source; results normalized to one schema |
| `scripts/contact_sheet.sh` | Labelled contact sheets for picking shots |
| `scripts/noise_check.sh` | Rejects crackly or noisy music and writes a spectrogram |
| `scripts/beats.py` | Beat grid and beat-aligned splice finder |
| `scripts/build.py` | plan.json in, graded and beat-cut MP4 out, plus clips.csv |
| `scripts/credits.py` | clips.csv in, credits.txt out (CC BY attribution and music credit) |

Quick check: `python3 scripts/search_sources.py "moon" --type video -n 3 --sources pfa,nasa,svs,eso`

## Adding a source
Follow "Adding a new source" in SKILL.md: probe the source with curl, prove one search and one download, add it to sources.json, write a short handler, and document it in SOURCES.md. Pull requests welcome.

## Example prompt
> Use the archival-short-films skill. Theme: "time keeps moving, and that's a gift". About 90 seconds, warm and reflective, kid-safe, no text on screen, clean jazz or piano. Search every archive (museums and space imagery too), show me contact sheets of your picks, then build it. Give me the MP4, clips.csv, credits.txt and the beat outline.

## Licensing notes
Archive content carries its own licences. The skill records the source, URL and licence of every clip, and credits.py writes the attribution lines. CC BY needs credit. Avoid NC and ND licences. Public-domain claims for US-government works and old recordings are **US-only**. Check each item page before publishing. The code in this repo is MIT-licensed (see LICENSE).
