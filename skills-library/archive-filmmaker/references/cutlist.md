# The cut list (`cut.json`)

One JSON file describes the film: where things come from, the shots in order, and the sound. This page is the whole format, with what you get when you leave something out. Paths are relative to the file's folder. The values in the examples are only there to show the shape of things.

Contents: [smallest cut list](#the-smallest-one-that-works) · [sources](#sources) · [look](#look) · [shots](#shots) · [words](#words) · [sound](#sound) · [things the cut list can't do](#things-the-cut-list-cant-do)

## The smallest one that works

```json
{
  "title": "Untitled",
  "formats": {"wide": [1920, 1080]},
  "sources": {"a": {"key": "ia-AboutBan1935"}},
  "shots": [
    {"src": "a", "in": 41.5, "dur": 3},
    {"src": "a", "in": 112, "dur": 6.2}
  ],
  "sound": {"clips": [{"src": "a", "in": 41.5, "dur": 9.2, "at": 0}]}
}
```

Two shots, a hard cut between them, the film's own sound running under both. Nothing is added: no grade, grain, dark corners, movement or fades. Everything below is there if you want it.

| At the top level | What it does | Left out |
|---|---|---|
| `sources`, `shots` | The material, and the film | Needed |
| `sound` | The soundtrack | Needed, unless you build with `--silent` |
| `title` | Names the film in its credits | "Untitled" |
| `formats` | Every shape the film comes in: `{"wide": [1920, 1080], "square": [1080, 1080], "vertical": [1080, 1920]}`. Build others with `--format square` | 1920×1080 |
| `fps` | Frames a second. Everything is retimed to it | 24 |
| `look` | Settings for the whole film | Nothing added |
| `length` | A target in seconds. `plan` says when the cut drifts from it | No target |
| `commercial` | `true` for ads, promotion and paid work: non-commercial material is then refused | `false` |
| `footage` | Where the ledger is | `footage/ledger.json` |

## Sources

```json
"sources": {
  "reel":   {"key": "ia-AboutBan1935", "prep": "ivtc"},
  "split":  {"file": "made/split.mp4", "made": "two reels side by side", "uses": ["ia-AboutBan1935", "ia-TripDown1905"]},
  "reader": {"file": "made/reading.wav", "made": "narration", "credit": "Read by a synthetic voice"}
}
```

| Key | What it does |
|---|---|
| `key` | A ledger key, as printed by `fetch`. This is how anything from an archive comes in |
| `file` | Something that isn't from an archive: the person's own recording, or a piece you built. It needs `made` |
| `made` | What it is, in a few words. Never a way round a missing archive receipt |
| `uses` | The ledger keys of archive items inside something you built. Their rights are checked and their credits written like any others |
| `credit` | Its line in the credits. Left out, the line is the `made` text, or nothing if it has `uses`. `""` keeps it off the card, which suits a title you drew |
| `crop` | The part of the picture to keep: `[left, top, right, bottom]`, from 0 to 1. For black edges printed into an old film. `selects` spots them and gives the numbers. What's left still fills the screen, which can trim a title card; `"frame": "whole"` shows all of it |
| `prep` | For old video: `ivtc` (film transferred at 29.97 back to 24), `deinterlace`, `decimate`. `look probe` suggests one |
| `denoise` | 0 to 3. One or two calms heavy grain. More turns faces to plastic |

Pictures, video and sound files all work. A sound file can only be used in the sound section.

## Look

Settings for the whole film. Every one of them is off until you set it.

| Key | What it does | Left out |
|---|---|---|
| `grade`, `grade_opts`, `levels` | The same as on a [shot](#shots), for shots that don't set their own | The footage's own colour |
| `frame` | Framing for shots that don't set their own. `"whole"` shows every picture uncropped | Fills the screen |
| `font`, `weight` | Typeface for all the words | Inter, Regular |
| `text_shadow` | 0 to 1, a soft dark halo behind the words | 0 |
| `grain` | 0 to 1, moving, in brightness only | 0 |
| `vignette` | 0 to 1, darker corners | 0 |
| `glow` | 0 to 1, warm bloom round the highlights | 0 |
| `weave` | Pixels of slow drift, like film in a worn gate | 0 |
| `flicker` | Wobble in the brightness. 0.01 is already plenty | 0 |
| `still_push` | How far a still with no `to` drifts in: 1.05 is 5% | 1, so it holds still |
| `levels_out` | Where `levels` puts black and white. `[0.02, 0.965]` is softer, like a print | `[0, 1]` |
| `bars` | Letterbox shape for the film | None |
| `preset` | The x264 preset. `slow` makes a smaller file, slowly | `veryfast` |

## Shots

They play in order. A dissolve overlaps the next shot, so the film is as long as its shots added up, minus the dissolves.

```json
{"name": "door", "src": "reel", "in": 61.5, "dur": 4, "speed": 0.5,
 "frame": [0.3, 0.4, 2], "to": "whole", "frame_square": [0.35, 0.4, 1.6]}
```

Black is `{"black": 1.5}`, where the number is seconds. It can have a `name` and `text` too.

| Key | What it does | Left out |
|---|---|---|
| `src`, `dur` | Which source, and seconds on screen | Needed |
| `in` | Where in the source it starts, in seconds | 0 |
| `name` | So sound can be hung on this shot. Keep names unique | No name |
| `speed` | Source seconds per screen second: 0.5 is half speed, 2 is double, 0 freezes on `in` | 1 |
| `blend` | Slow shots mix neighbouring frames. `false` repeats frames instead, for a stutter | On when slowed |
| `reverse` | Plays the same stretch backwards | `false` |
| `frame` | `[x, y, zoom]` or `"whole"` | `[0.5, 0.5, 1]` |
| `to` | A second framing to move to over the shot | No move |
| `ease` | How the move runs: `inout`, `in`, `out`, `linear` | `inout` |
| `grade`, `grade_opts`, `levels` | See below | The film's `look` |
| `fade_in`, `fade_out` | Seconds from or to black | 0 |
| `dissolve` | Seconds mixing into the next shot. Keep it shorter than both | 0, a hard cut |
| `bars`, `bars_to`, `bars_when` | See below | The film's `look` |
| `text` | A list of [words](#words) | None |

**Different shapes.** `frame`, `to`, `ease`, `bars`, `bars_to` and `text` can each be set for one format by adding its name: `frame_square`, `text_vertical`.

**Framing.** `x` and `y` are the point of the picture that sits mid-screen, as fractions of its width and height. Zoom 1 fills the screen and crops what doesn't fit. `"whole"` shows all of the picture, with black around it. Zooms below 1 go smaller still: a 4:3 film is whole on a 16:9 screen at 0.75, and at 0.4 it's a small picture in the dark.

**Grades.** `none`; `natural` (slightly more contrast, slightly less colour); `silver` (black and white with dark skies and bright skin and leaves); `dye` (faded colour stock); `sepia`; `cyanotype`. `grade_opts` takes `mix` for the black-and-white ones (`ir`, `luma`, `red`, `green`, `blue`, or your own `mix_rgb: [r, g, b]`), `sat`, `gamma`, `contrast`, `brightness`, `negative`, and `vf`, any ffmpeg filter, applied last. With `vf` you can build a grade of your own.

**Levels.** `"auto"` stretches a shot to its own black and white, measured once so it doesn't pump. `[low, high]` or `[low, high, gamma]`, from 0 to 1, sets it by hand.

**Bars.** `bars` is the shape you see through: 2.39, 1.85, 1.33, or 1 for a square. `bars_to` changes it during the shot (`null` opens to the full screen), between the two points in `bars_when`, such as `[0.2, 0.9]`. Bars cover the picture without reframing it, so check with `cut frames`.

## Words

```json
"text": [{"say": "Two lines,\nif you like", "at": 0.5, "dur": 3, "font": "NAME OF A FAMILY", "weight": "NAME OF A STYLE"}]
```

| Key | What it does | Left out |
|---|---|---|
| `say` | The words. `\n` starts a new line | Needed |
| `at`, `dur` | Seconds after the shot starts, and seconds on screen | 0 and 3 |
| `fade` | Seconds to fade in and out. 0 makes them pop | 0.5 |
| `font` | A family on this machine (`afm.py fonts` lists them), or a font file in the project: `"fonts/Mine.ttf"` | The film's, or Inter |
| `weight` | A style by its own name: `Light`, `Bold Italic`, `Condensed Black` | The family's ordinary one |
| `size` | A fraction of the screen's height, or pixels if it's over 1. The default is about a subtitle. A phone wants more, and under 0.03 is lost on one | 0.045 |
| `pos` | `top`, `upper`, `center`, `lower`, `bottom`, or `[x, y]` | `lower` |
| `align` | `left`, `center` or `right`. With `[x, y]`, `x` is where that edge of the words sits | `center` |
| `leading` | Line spacing | 1.22 |
| `tracking` | Space between letters, in ems. Capitals often want 0.05 or more | 0 |
| `color` | `[red, green, blue]` | `[232, 232, 228]`, just off white |
| `shadow` | 0 to 1, over the film's `text_shadow` | The film's |

If a typeface, a style or a letter isn't there, the build stops and says so. It never swaps in another face or leaves an empty box. Arabic, Hebrew and Indic scripts need joining that this can't do, so make those words as a picture and bring it in as a source. A font on one machine may be missing on the next, so a film that will travel is safer with the file in its project. Fonts have licences too: check one before paid work.

## Sound

```json
"sound": {
  "beds":  [{"type": "freeze", "src": "harp", "in": 80.87, "dur": 0.35, "at": 0, "until": {"shot": "door"}, "gain": -20},
            {"type": "plain", "src": "rain", "in": 12, "at": {"shot": "door"}, "len": 30, "gain": -14}],
  "clips": [{"src": "reel", "in": 62, "dur": 1.4, "at": {"shot": "door", "sync": true}},
            {"src": "reader", "in": 0, "dur": 5, "at": {"shot": "door", "offset": -1.5}}],
  "silence": [[{"shot": "door", "offset": 3}, "end"]]
}
```

**When things happen.** Any `at`, `until`, or end of a `silence` can be seconds of film time, `"end"`, or a named shot:

- `{"shot": "door"}` is the start of that shot. Add `"offset"` in seconds, negative to come in early.
- `{"shot": "door", "sync": true}`, for a clip from the same source as the shot, is the moment that sound belongs to in the picture, with the speed taken into account.

Named shots are worth it: retime one, and everything hung on it moves too.

**Clips** play a piece of a source. They need `src`, `in`, `at`, and either `dur` or `until`.

**Beds** lie underneath. `plain` plays `len` seconds of a source. `freeze` holds the tone of a moment (`dur` seconds from `in`) for as long as you like: a breath of an old soundtrack, or one note of a record, becomes a chord or a drone. For `freeze`, `evolve` is how much it turns (1 is static, 5 moves slowly), `seed` gives another texture, and `clean` (0 to 1.5) takes out surface hiss. `listen notes` finds the held notes in a record. Both kinds take `until` in place of `len`: `"until": "end"` runs it to the end of the film.

| Key | Clips, left out | Beds, left out |
|---|---|---|
| `gain` (dB) | 0 | −18 |
| `fade_in`, `fade_out` (seconds) | 0.02 and 0.05 | 3 and 4. 0.02 makes the end a cut |
| `af`, any ffmpeg audio filter | None | None. `pre_af` filters the source before a freeze |

| For the whole mix | What it does | Left out |
|---|---|---|
| `duck` | Beds dip under clips: `{"db": -6, "attack": 0.25, "release": 0.6}`. `null` turns it off, and `"duck": false` on a clip leaves the beds up for that one | Those values |
| `silence` | Stretches of complete digital silence, cut after mastering | None |
| `master` | `{"lufs": -16, "true_peak": -1.5}`. −14 suits loud platforms, −23 broadcast | Those values |
| `rate` | Samples a second | 48000 |

## Things the cut list can't do

Split screens, double exposures, cut-outs, animated stills, hand lettering, anything you can think of: make it with any tool you like, and bring it in as a source with `made`, and `uses` for the archive items inside it. Render it at the film's size and frame rate, with high quality (`-crf 12` or so), because it will be encoded once more. Keep the script that made it, so it can be changed.

## Films started on an earlier version

Before 1.1 beta 6 the tools added a grade, grain, dark corners, a slow push on stills and softened levels without being asked. They add nothing now. If a project has builds from before, `plan` says so and gives the settings that bring the old look back:

```json
"look": {"grade": "natural", "grain": 0.35, "vignette": 0.25, "still_push": 1.05, "levels_out": [0.02, 0.965]}
```
