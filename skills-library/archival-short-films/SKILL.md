---
name: archival-short-films
description: Make wordless, music-driven archival short films (60-120 s) from 35 free video, image and music archives (NASA, Internet Archive, Library of Congress, Europeana, Wikimedia Commons, Openverse, museums like the Met, Rijksmuseum, Art Institute of Chicago, ESO/ESA space imagery, publicfootagearchive.com and more). Use when asked to scour open archives and cut an abstract short film from a theme.
---

# Archival short films (wordless, music-driven, from open archives)

Make a 60-120 second wordless film from public-domain archival video, stills and clean music. The fun is surprise: scour many archives for a theme, find images that rhyme, and cut them into an abstract narrative that the viewer *feels* without any text. It ships with 35 free sources (25 need no key) for video, stills and music, a registry (sources.json) and helper scripts, and works with any agent that has a shell, curl, python3 and ffmpeg.

## 0. Principles
- No text overlays, titles or captions by default. The picture + music carry the idea. (Credits go in the deliverable message and clips.csv, not on screen, unless asked.)
- Surprise over literalism: map the theme to 4-6 *motifs* (e.g. "time" -> clocks, hourglass, tides, trains, aging hands, moon phases) and let unrelated archives rhyme through shape, motion or gesture.
- Every film gets a deliberately different look (grade, frame treatment, pacing, music genre) from the last one. Do not recycle the previous film's look.
- Clean audio is non-negotiable (section 4). Crackly 78rpm/shellac "static" music ruins a film.
- Prefer the bundled scripts (scripts/search_sources.py, contact_sheet.sh, beats.py, noise_check.sh, build.py, credits.py). Everything they do is also spelled out below so this skill works standalone.

## 1. Intake (ask once, in one message, then proceed; use defaults for anything unanswered)
- Theme / feeling (required). Length: default 60-120 s (aim ~100 s). Mood: default reflective, warm, a touch of wonder. Audience: default **kid-safe** if a child might watch or if unknown; only ask "kid-safe?" when it's genuinely unknown. Music taste: default clean jazz/classical/ambient that fits the mood.
- Defaults: 16:9, 1920x1080, 24 fps, no text overlays, one soundtrack, one clear ending.
- Make a work folder: `project/{raw,seg,sheets,music}`. Keep `pool.json` (candidates) and `clips.csv` (final provenance).

## 2. Sources (35 in `sources.json`; full recipes in [SOURCES.md](SOURCES.md))
| Media | No key needed (verified live) | Free key (set env var; skipped cleanly if unset) |
|---|---|---|
| Video | pfa, ia, nasa, svs, loc, europeana, commons, eso, esawebb, esahubble | pexels, pixabay, dvids, dpla, nara |
| Stills | ia, nasa, svs, loc, europeana, commons, openverse_images, smithsonian, met, rijks, nga, nypl, aic, cma, wellcome, getty, mia, eso, esawebb, esahubble | pexels, pixabay, dvids, flickr_commons, harvard, dpla, trove, nara |
| Audio / music | ia, ia_military_bands, musopen, nasa, loc, europeana, commons, openverse_audio, ccmixter | freesound, dvids, dpla, nara |
Notes: europeana and smithsonian use public demo keys unless `EUROPEANA_KEY` / `SI_API_KEY` is set. `smk` ships disabled (unreachable when tested). CC BY sources needing credit: eso, esawebb, esahubble, ccmixter, and CC BY items from commons, openverse, wellcome, europeana. Stills get a Ken Burns move (section 6).

Quick start (any agent with a shell):
```bash
python3 scripts/search_sources.py --list                                    # sources, media types, key status
python3 scripts/search_sources.py "clock" --type video -n 6 -o pool.json    # every enabled source with video
python3 scripts/search_sources.py "clock" --type image --sources aic,met,nga,eso -o pool.json   # merges into the same pool
python3 scripts/search_sources.py download "<media_url>" -o raw/clock1.mp4
```
Each pool entry: source, id, title, page_url, media_url, media_type, license, license_url, attribution, creator, width, height, duration, pd. Copy the entry into the shot's `meta` in plan.json so clips.csv and credits carry it. No scripts? Use the curl recipes in SOURCES.md directly.

## 3. Adding a new source (5 steps)
1. **Probe** with curl: find a JSON search endpoint (look for "API", "open access", "developers", IIIF, or a bulk CSV on GitHub). Confirm a licence filter exists (CC0/PD/"open access") and that a full-size media URL can be built from a result.
2. **Prove it**: one real search and one real download (`ffprobe` the file). Note the key (env var name), rate limits, gotchas (https only, Referer needed, bot walls).
3. **Register** it in `sources.json`: `id, name, media_types, base_url, search_url, license_filter, media_url, key_env, key_required, key_url, rate_limit, fallback, attribution, verified` (+ `enabled: false` if unverified).
4. **Handler**: add `def s_<id>(q, typ, n, key, cfg)` to `scripts/search_sources.py` returning `item(source, id, title, media_type, media_url, page_url, license, license_url=..., creator=..., width=..., height=..., duration=...)`; return `[]` for media types it lacks. Keys arrive only via the registry's env var.
5. **Document** a recipe in SOURCES.md (search, licence filter, media URL, key, gotchas) and run `search_sources.py "test" --sources <id>` plus one download.

## 4. Music (the part that makes or breaks it)
- **Clean recordings only.** Hard rule: no crackly 78rpm / shellac / early-acoustic transfers (LoC National Jukebox, most pre-1930 jazz). A user rejected one such film as "all static noise".
- Good sources: `ia_military_bands` and `musopen` (no key), Openverse audio and ccMixter (CC BY: credit), Freesound (key). US-government military bands on Internet Archive (e.g. US Navy/Army/Air Force band recordings), the Musopen Collection on IA (Public Domain Mark; modern performances of classical works), CC0 libraries (Pixabay Music, Free Music Archive CC0, Wikimedia Commons `Category:Music` CC0/PD), and modern recordings released as CC0 (including AI-generated CC0 tracks: clean, but flag them as AI-made in the credit).
- **Verify the license on the item page** (not just a search flag). Record: title, artist, URL, license. The pre-1923-recording-is-public-domain rule is a **US-only** statement; mention that for non-US release. CC-BY needs on-screen/description credit.
- **Noise-floor check** before building: `scripts/noise_check.sh track.mp3`, or by hand:
```bash
ffmpeg -y -i track.mp3 -lavfi "showspectrumpic=s=1200x360:legend=0:scale=log" spec.png    # look at it
ffmpeg -i track.mp3 -af astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level -f null - 2>&1 | grep RMS | sort -t= -k2 -n | head   # quietest windows
```
 Method: in the quietest ~2% of frames compare 6-10 kHz to 100-1000 Hz energy. Reference: noisy 1922 78rpm transfer **+1.4 dB (reject)**; clean band recording **-13 to -22 dB (accept)**. Spectrogram of noise = a bright flat haze across all frequencies between the notes. When in doubt, listen to a 10 s quiet passage.
- Pick music **first** if the film is rhythm-driven; picture is cut to it.

## 5. Creative process
1. **Motifs per beat.** Write a 5-8 beat outline (setup, build, turn, release, end) and 3-6 search keywords per beat plus visual rhymes (circles, hands, doors, crowds, water, light).
2. **Search wide.** Run every keyword against all sources (mix museums, space agencies and film archives; that's where the surprise comes from): `python3 scripts/search_sources.py "clock" --type video -n 8 -o pool.json` (video), then again with `--type image`. Aim for a 60-150 candidate pool. Download candidates with `search_sources.py download URL -o raw/x.mp4` or the curl recipes. Keep `pool.json` metadata (source, page URL, license) - it feeds clips.csv.
3. **Look before you choose.** Contact sheets, never blind picks:
```bash
scripts/contact_sheet.sh sheets raw/*.mp4 raw/*.jpg     # sheets/S00.png ... 8 files/sheet, 4 frames each, labelled
# manual: ffmpeg -i clip.mp4 -vf "fps=4/DUR,scale=240:180,tile=4x1" -frames:v 1 strip.png
```
 View every sheet. Reject anything blurry, with burned-in text/logos, unsafe, or off-theme. For long clips scrub for the best 2-4 s window (extra sheets at `ffmpeg -ss T`).
4. **Match cuts.** Prefer cuts where shape/motion/direction rhymes: clock face -> moon -> wheel; hand reaching -> hand reaching; falling -> rising. Alternate scale (wide/close), direction (left/right), still/moving.
5. **A look per film** (change it every film): pick one of `bw_punch` (high-contrast silver B&W), `sepia` (warm + vignette), `warm` (colour, gentle), or invent: tint, duotone, heavy grain, letterbox, 4:3 pillarbox, slow-mo only, flash frames. Apply the SAME grade to every shot so mixed sources feel like one film.
6. **Pacing.** Cut on beats of the music: 2-4 beats per shot on the build, 1 beat for flurries, 8+ beats on a held image at the turn/release. Slow-mo (see 6) to stretch a short clip across a beat.
7. **Ending.** End on a *musical* ending (the track's real final chord/cadence), with a held final image and a slow fade to black, not a fade-out mid-phrase.

## 6. Edit recipes (ffmpeg; all tested)
Per shot, render a normalized segment (same size/fps/codec) then concat. `W=1920 H=1080 FPS=24`.
```bash
# fit 16:9 by CROP (fills frame; y anchor 0.0 top .. 1.0 bottom keeps heads in frame)
-vf "crop=w='min(iw,ih*16/9)':h='min(ih,iw*9/16)':x='(iw-ow)/2':y='(ih-oh)*0.5',scale=1920:1080:flags=lanczos"
# or PAD (pillarbox/letterbox in black; best for 4:3 you want to keep whole)
-vf "scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black"
# strip junk film edges first: crop=iw-8:ih-8     # PFA levels hint [t,e]: lutyuv=y='clip(((val/255*B-0.5)*C+0.5)*255,16,235)' with C=1+2*e*t, B=e/C
# looks:
bw_punch: hue=s=0,curves=master='0/0 0.18/0.10 0.5/0.5 0.82/0.92 1/1',format=rgb24,colorchannelmixer=rr=0.96:gg=0.99:bb=1.04,unsharp=5:5:0.6
sepia:    hue=s=0,format=rgb24,colorchannelmixer=rr=1.0:gg=0.93:bb=0.80,vignette=PI/5,unsharp=5:5:0.4
# slow-mo to fill a beat when the usable clip is shorter than the cut (factor S>1; interpolates, no stutter):
-vf "...,minterpolate=fps=$((24*S)):mi_mode=mci:mc_mode=aobmc:me_mode=bidir,setpts=S*PTS,fps=24"
# still image -> Ken Burns (zoompan on a 2x canvas; N = frames = dur*FPS; y = vertical focus 0..1)
-vf "scale=3840:2160:force_original_aspect_ratio=increase,crop=3840:2160:(iw-ow)/2:(ih-oh)*0.5,zoompan=z='1+0.22*on/N':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)*0.5':d=N:s=1920x1080:fps=24"
# segment encode (visually lossless, per-shot):  -an -c:v libx264 -crf 14 -preset fast -pix_fmt yuv420p -r 24 -frames:v N seg/003.mp4
```
Use exact frame counts (round(end_time*FPS) differences) so segments concatenate without drift. Join and finish in one pass (grain + fade + mux):
```bash
printf "file '%s'\n" $PWD/seg/*.mp4 > list.txt
ffmpeg -y -f concat -safe 0 -i list.txt -i music.wav \
  -vf "fade=t=out:st=T_END-1.6:d=1.6,tpad=stop_mode=add:stop_duration=6:color=black,noise=alls=7:allf=t+u,format=yuv420p" \
  -map 0:v -map 1:a -c:v libx264 -crf 21 -preset slow -profile:v high -c:a aac -b:a 192k -shortest -movflags +faststart film.mp4
```
**Audio edit.**
- Beat tracking: `python3 scripts/beats.py beats track.mp3 -o beats.json` (onset envelope -> tempo autocorrelation -> DP beat tracker -> +-3-beat smoothing). Cut picture on those beat times (live bands drift +-50 ms; the smoothed grid fixes it).
- Shorten/extend a track by a **splice at the beat**: jump from beat i1 to beat i2 where (i2 - i1) is a multiple of 16 (4 bars), chosen by spectral similarity: `python3 scripts/beats.py splice track.mp3 beats.json --a 60 85 --b 128 152 --end 178.6 --len 100 116`. Join with a short crossfade:
```bash
ffmpeg -y -i track.mp3 -filter_complex "[0:a]atrim=0:T1,asetpts=PTS-STARTPTS[a];[0:a]atrim=T2:END,asetpts=PTS-STARTPTS[b];[a][b]acrossfade=d=0.08:c1=tri:c2=tri[m]" -map "[m]" spliced.wav
```
 (add half the fade to each side). **Listen to the join.**
- Loudness: target about **-16 LUFS integrated, true peak <= -1 dBFS**. Measure `ffmpeg -i x.wav -af loudnorm=I=-16:TP=-1.5:print_format=json -f null -`, then apply one linear `volume=<gain>dB` (keeps dynamics) + `alimiter=limit=0.89`. Don't use single-pass loudnorm on short music (it pumps).
- End on a real musical ending: choose `--end` at the track's final cadence; fade only the last 1-1.5 s of tail.

## 7. Safety and licensing pass (before you call it done)
1. **Frame per cut**: extract the mid-frame of every shot into a sheet (`ffmpeg -ss <mid> -i seg/NNN.mp4 -frames:v 1` then `contact_sheet.sh`) and look at each one at full size.
2. **No text/watermarks**: no burned-in captions, logos, URLs, channel bugs, slates, or credits visible at any frame (check first and last 5 frames of each shot; crop/trim them out or drop the shot).
3. **Kid-safety checklist** (default on): no violence, weapons being used, war/combat, blood, injuries, bodies, nudity, smoking/drinking as the focus, or disturbing/frightening imagery; no humiliation; death/loss only gentle and symbolic (candles, autumn leaves, sunsets, waves). Gov/military archives are full of hazards: the clip must be safe on its own, not just "usually".
4. **Licensing**: run `python3 scripts/credits.py film-clips.csv -o credits.txt --all` for the credit lines. Every clip has a source, page URL, license (PD / CC0 / CC-BY...) in `clips.csv`; CC-BY needs credit in the deliverable; no NC/ND; recognisable private individuals in stills are fine for art, but avoid commercial implication. Music license verified (section 4). Note US-only PD claims.
5. `clips.csv` columns: order, beat, source, shot_id, page_url, media_url, license, title, source_in_s, source_out_s, slow_factor, timeline_in_s, timeline_out_s (build.py writes it from plan.json `meta`).

## 8. Build with build.py (optional shortcut)
`python3 scripts/build.py plan.json` renders segments (video + Ken Burns stills + look + levels + slow-mo), concat, grain, fade, music splice + loudnorm, mux and `clips.csv`. Plan format is at the top of build.py (shots with `src, in, dur|beats, y, levels, slow, motion, meta`; `music.file/end/splice/length/fade_out_*`; `beats` list from beats.py). Segments are cached in `work/seg` and re-rendered when their parameters change; `--force` rebuilds all.

## 9. Verification (do all, report results)
```bash
ffprobe -v error -show_entries format=duration:stream=codec_name,width,height,r_frame_rate -of compact film.mp4   # 1920x1080, 24 fps, h264+aac, duration in range
ffmpeg -hide_banner -i film.mp4 -af ebur128=peak=true -f null - 2>&1 | grep -E "I:|Peak"                 # about -16 LUFS (short films with fades read slightly lower), peak <= -1 dBFS
ffmpeg -y -i film.mp4 -vf "fps=1/4,scale=480:270,tile=4x4" -frames:v 1 final_sheet.png                    # look at it end to end
```
Check: duration within target; audio/video lengths equal; no black gaps; last frame is the intended end; no text in any frame; **flag the splice points** (timestamp in the result where the music was spliced, so a human can listen) and any slow-mo shots.

## 10. Deliverable (final message)
- Path to the MP4 (and `clips.csv`, plan.json). Duration, resolution.
- Music credit and license (title, artist, URL, license, any AI-generated/US-only caveat, CC-BY credit line).
- Beat outline: one line per beat with timestamps and what the viewer sees.
- Gaps and caveats: sources that failed or rate-limited, low-res clips (PFA previews), splice time(s), clips that needed manual attention.
- Offer 2-3 alternate looks/themes for the next film, since the fun is in the surprise.

## Bundled helpers (scripts/)
Run from the skill folder. Need ffmpeg + python3; `beats.py`/`noise_check.sh` need numpy (`pip install -r requirements.txt`). Optional keys: copy `.env.example` to `.env`, fill what you have, then `set -a; . ./.env; set +a`.
- `search_sources.py` - registry-driven search across all sources -> pool.json (`--list`, `--sources`, `--type`, `--pd-only`, `download`).
- `contact_sheet.sh OUT files...` - labelled contact sheets.  `noise_check.sh track.mp3` - CLEAN/BORDERLINE/NOISY + spectrogram.
- `beats.py beats|splice` - beat grid + beat-aligned splice.  `build.py plan.json` - render film + clips.csv.
- `credits.py clips.csv -o credits.txt [--all]` - attribution text for CC BY items (+ music), flags NC/ND.
