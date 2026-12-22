# Production notes

The detail behind SKILL.md: how each tool behaves, and what has gone wrong on real films. Read the section you need. `python3 "$AFM" NAME` is the launcher from SKILL.md, run from the film's folder.

Contents: [one way through](#one-way-through) · [promotion](#if-its-promotion) · [keys](#keys) · [searching](#searching) · [looking and listening](#looking-and-listening) · [cutting](#cutting) · [pieces you build yourself](#pieces-you-build-yourself) · [sound](#sound) · [narration](#narration) · [delivering](#deliver-check-credit) · [what went wrong before](#what-went-wrong-before)

## One way through

1. Get an idea of what you're making, however loose. If it's going somewhere with limits, settle the length and shapes now ([formats.md](formats.md)).
2. Search several ways, fetch what can be used, and look at it properly.
3. Write `cut.json`, read what `cut plan` says, and look at stills from the busiest moments with `cut frames`. Then build a preview.
4. Build the sound.
5. Make the master, watch it, check rights, show the credits.

Plenty of films go round this in another order: sound first, or one shot and then everything it needs. Whatever the order, changing a cut list takes seconds and a long render takes minutes, so steer before the render.

## If it's promotion

Feeds scroll, and they start muted. People decide in two or three seconds whether to stay, and a logo rarely persuades them, so something worth looking at early is doing a job. A name is usually remembered from one good showing better than from five. Each shape a film is delivered in wants its own framing and its own line breaks. Mark the cut `"commercial": true`, and read [rights.md](rights.md) first: public domain covers copyright, and not faces, logos or other people's material inside an item.

## Keys

None is needed to start. All are free, and are set as environment variables:

- `AFM_USER_AGENT`: a name and a contact. Wikimedia asks for one, and Commons may refuse or slow you without it. Example: `my-studio-films/1.0 (you@example.com)`.
- `SI_API_KEY`: Smithsonian, from https://api.data.gov/signup. The built-in `DEMO_KEY` runs out quickly on shared machines.
- `NYPL_API_TOKEN`: needed for NYPL. https://api.repo.nypl.org/sign_up
- `DVIDS_API_KEY`: needed for DVIDS. https://api.dvidshub.net
- `FREESOUND_API_KEY`: direct Freesound access, https://freesound.org/apiv2/apply. Without it, `--kind audio --sources freesound` searches Freesound through Openverse.
- `OPENVERSE_CLIENT_ID`, `OPENVERSE_CLIENT_SECRET`: Openverse slows down anonymous searches on shared machines. [sources.md](sources.md) says how to register.
- `EUROPEANA_API_KEY`: the demo key is fine for light use.

`--sources all` quietly skips services that need a key and don't have one. It also leaves out the National Gallery of Art until you ask for it by name, because its first search downloads a catalogue of about 170 MB.

## Searching

`scout` runs several phrases at once and groups duplicates. `search` runs one, with more control:

```sh
python3 "$AFM" search "time-lapse" --kind video --sources all --limit 6
python3 "$AFM" search "circus poster" --kind image --sources commons,si,met,cma --out posters.json
python3 "$AFM" search "ocean currents" --kind video --sources svs,nasa --resolve
python3 "$AFM" search "distant thunder" --kind audio --sources freesound,openverse,loc
python3 "$AFM" fetch posters.json 2 5
python3 "$AFM" fetch --source ia --id AboutBan1935 --kind video
```

It helps to think like a cataloguer: the words of the time ("photomicrography", "newsreel", "educational film", "Bell Telephone"), the names of particular films and makers, and other languages for Europeana ("cirque", "Zirkus", "circo"). On the Internet Archive, `title:(...)` searches titles only, which helps with words that appear everywhere.

What the marks in the results mean, in short ([rights.md](rights.md) has all of it):

- `PD` and `CC0` are free to use. `BY` needs a credit. `SA` needs a credit, and the finished film has to carry the same licence. `NC` needs a credit and can't be in ads, sponsored posts or paid work. SA and NC can't share a film.
- A `?` (`PD?`, `BY?`) means an uploader says so, not the institution or the author. Look into it. An old government film or a 19th-century plate is usually fine. A modern TV series, a film with a copyright notice in its titles or a famous photo on a stranger's Flickr isn't. `--accept-claimed` is for after you've judged it.
- `ND`, `NO` and `??` are never fetched.

Between two equally good shots, the freer one costs less: every licensed item is a line that has to be read on screen. But licensed material is often the better shot, and a credit is all it asks.

`fetch` writes `footage/ledger.json`: library, title, page, file, licence, the statement it relied on, the time and a checksum. The cut list names footage by its key there.

## Looking and listening

```sh
python3 "$AFM" selects                                                 # every film, all the way through, new moments each run
python3 "$AFM" selects KEY --from 300 --span 60                        # one stretch of one film, shot by shot
python3 "$AFM" look probe footage/KEY/FILE                             # size, rate, interlacing, suggested prep
python3 "$AFM" look sheet FILE --from 60 --to 240 --every 2 --out sheet.jpg
python3 "$AFM" look scenes FILE --out shots.jpg                        # where the film's own cuts are
python3 "$AFM" look frames FILE 92.5 140 --out stills                  # full size
python3 "$AFM" check titles KEY                                        # the opening and the end, large enough to read
```

Open what they make and look. The times on a sheet are source times, so in and out points come straight off it. Watch for burned-in titles, credits, watermarks and logos, and for faces you can't use. Check the size against what you need: a 640×480 film will fill a screen softly, or sit smaller and sharper; a 300-pixel museum thumbnail won't do either.

`look probe` suggests a `prep` for old transfers. Film at 29.97 frames a second usually wants `ivtc`, which takes out the repeated fields and gets back to 24. Interlaced video wants `deinterlace`.

```sh
python3 "$AFM" listen transcribe KEY                                   # listen/KEY.json, with timed words
python3 "$AFM" listen find listen/KEY.json "the words you want" --src KEY
python3 "$AFM" listen notes KEY --to 120                               # a record's held notes, ready to freeze
```

Old films are full of talk that means something new somewhere else. `find` gives a clip's `in` and `dur`, and with `--src` it moves the edges to where the voice really starts and stops, since a transcript's times can be a tenth of a second out, enough to lose a consonant. Transcribing needs the optional speech model (`setup --speech`), so ask before downloading it.

## Cutting

[cutlist.md](cutlist.md) is the whole format. `make` runs all of this for you; these are for looking closer:

```sh
python3 "$AFM" cut plan cut.json                                       # the timeline, and anything worth checking
python3 "$AFM" cut frames cut.json --format wide --at 3 20.5 61        # finished stills, before any render
python3 "$AFM" cut render cut.json --format wide --only 7,8            # two shots again, rejoined
```

Each shot renders to its own file with its dissolve into the next, so changing one means rendering it, and the one before if that dissolves into it.

## Pieces you build yourself

Use ffmpeg, Python, or whatever you work best in. Pull the frames you need from the originals rather than from a preview, work at the film's size and frame rate, and save the result at high quality, because it will be encoded once more. Put it in the project, not in `.afm`, and list the archive items inside it under `uses`. Keep the script that made it. Scratch files and half-finished encodes can go in a temporary folder and be cleared once you've checked the finished piece.

## Sound

`sound cut.json` mixes the track described in the cut list and masters it. Clips are pieces of sources: voices, machines, rooms, records. Beds lie underneath. A `freeze` bed holds the tone of a moment, so one breath of an old soundtrack can run under a whole scene.

A score can be made out of a record this way: `listen notes` finds its held notes, and you freeze them one at a time. A note a semitone away from the chord is felt as something wrong before it's heard as one. `"clean": 1` takes the hiss out of a frozen note.

Beds dip under clips on their own unless you turn that off. Old narration often sits better with the rumble taken out (`"af": "highpass=f=100"`). A bed about 6 to 9 dB under a voice keeps every word clear, if clear is what you want. Measure rather than guess, since you can't hear it.

`hear` is an optional second opinion: it puts sound into words, numbers and pictures ([hearing.md](hearing.md)). With the person's own words for what they want, it can compare pieces of music before you cut to them, find lines a viewer may not catch, and show where a mix drifts from the brief. It has blind spots, and the person's ears win.

```sh
python3 "$AFM" hear ask music.mp3 --from 96 --to 120 "a nervous, ticking waltz" "upbeat, happy music" "calm, relaxing background music"
python3 "$AFM" hear words "Title.mp4" --expect narration.txt
python3 "$AFM" hear timeline "Title.mp4"
```

## Narration

Only when the person asks for a narrator, or brings a recording. Use a stock synthetic voice, never a copy of a real person's. In a factual film, every claim should trace to a page, a tape or a caption you can name; check dates and the order of events against the source, because memory gets them wrong. Bring each voice file in with `"made"` and a `"credit"` such as "Narrator: synthetic voice", so the film says so. Hang each line on a named shot.

## Deliver, check, credit

`make` does this part too. Separately:

```sh
python3 "$AFM" deliver --picture picture_wide.mp4 --sound mix.wav --out "Title.mp4" --platform x --poster 41
python3 "$AFM" check film "Title.mp4" --sheet final.jpg --every 4
python3 "$AFM" check rights cut.json
python3 "$AFM" check credits cut.json --out CREDITS.md
```

`deliver` copies the picture as it is and encodes it again only if a size limit demands it. It refuses a film that's longer than a platform allows, where others would trim it. Look at the sheet of the finished file and not only at the log: that's where a wrong frame or a stray title shows up.

`CREDITS.md` has an **End credits** block. The lines that licences ask for belong in the film, long enough to read: about 1.5 seconds a line. With a lot of them, let them scroll, or show a short card that points to the full list in the post. Courtesy credits for public-domain libraries can stay in the document. If any item is share-alike, the film and the post both need to name the film's licence.

### Show it to someone who's been told nothing

After enough passes you stop seeing your own film. A fresh agent hasn't seen it at all. Give it contact sheets at two pictures a second and a plain written account of the sound, and nothing about what you meant. Ask it to tell the story back, and to say where it got lost, where it sagged, and what looks like a mistake. What you do about it is still up to you.

```sh
python3 "$AFM" look sheet "Title.mp4" --from 0 --to 20 --every 0.5 --out cold-1.jpg    # then 20 to 40, and on
```

Check each sound against the picture it sits under, too.

## What went wrong before

- **Someone else's work inside a free film.** A NASA video, public domain as a whole, held a photographer's watermarked snowflakes, stock footage and an interview. Look at sheets of the whole item, not only the part you want.
- **An uploader's word.** A modern TV series was marked public domain on the Internet Archive. That's why claims carry a `?`.
- **A copyright line on the film itself.** Four of about 130 films in one project were free according to their pages and had a copyright notice on their own title cards. It came out on the last night, and all four had to be replaced. `check titles` shows it on the first.
- **Score by numbers.** Music picked for its key and tempo, minor and slow, came across as upbeat and happy because the track had a steady beat.
- **A date from memory.** A narrator said "on the second day" of a flight. The record showed it was launch day.
- **Words over a busy picture.** A caption over a fine lattice couldn't be read, and in the square version it sat on the subject. `cut frames` shows this before a render.
- **A museum label in the corner.** A black box over it shows. `"vf": "delogo=x=..:y=..:w=..:h=.."` in `grade_opts` fills it from what's around it. Check every shape, because a square crop can reveal what the wide one hid.
- **The next scene's first frame.** A shot that ends right at a cut in the source can pick up a frame of what follows. Leave a few frames, and look at the rendered shot.
- **A tiny original.** Some museum "originals" are small. `look probe` before planning a close move.
- **A slow library.** The Library of Congress can take 15 to 30 seconds to answer. It isn't broken. Commons answers 429 to busy shared machines; set `AFM_USER_AGENT` and come back later. Openverse once locked a shared machine out for six hours.
- **Two licences that can't mix.** Share-alike and non-commercial material in one film can't both be honoured. `check rights` stops it.
