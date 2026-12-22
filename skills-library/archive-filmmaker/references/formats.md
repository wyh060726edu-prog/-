# Formats and platforms

Limits as of late 2026. They change often: check the platform's own help page before relying on
a number, and tell the person which limit you assumed.

| Platform | Shapes | Max length | Max size | Notes |
|---|---|---|---|---|
| X | 16:9, 1:1 (both fine) | 2:20 on free accounts; longer with Premium | 512 MB | Autoplays muted |
| Instagram Reels | 9:16 (1080×1920) | 3 min | ~1 GB | Feed posts: 4:5 (1080×1350) or 1:1 |
| TikTok | 9:16 | 10 min upload | ~1 GB | |
| YouTube | 16:9; Shorts 9:16 ≤ 3 min | long | large | Normalises to about -14 LUFS |
| LinkedIn | 16:9, 1:1, 4:5 | 10 min | 5 GB | Autoplays muted |

Cut-list formats for these:

```json
"formats": {"wide": [1920, 1080], "square": [1080, 1080], "feed": [1080, 1350], "vertical": [1080, 1920]}
```

A film that isn't tied to a platform can be any shape. `[1440, 1080]` is the 4:3 most old film was
shot in, and `"frame": "whole"` shows a picture uncropped inside any of them.

## Encoding

The tools write H.264 High, yuv420p, BT.709 colour, CRF 17, peak 20 Mb/s at 1080p, `-preset veryfast`
(two to three times faster than slower presets for a small size cost). `deliver` adds AAC
320 kb/s at 48 kHz and `+faststart` so the file starts playing before it has downloaded.

Grain is expensive. A grainy 1080p film at CRF 17 sits near the 20 Mb/s peak: about 375 MB for
2:30. That is the master. For the copy that gets posted or sent to a phone, cap it:
`deliver --max-mb 200` re-encodes once at the bitrate that fits (about 10 Mb/s for 2:30,
plenty for 1080p; platforms re-encode lower anyway). Square needs less: `--max-mb 150`.
A film over a platform's length (2:30 on X's free tier, which stops at 2:20) is delivered with
`--platform none` and a size cap, and the person is told which accounts can post it.

## Loudness

-14 LUFS integrated for loud platforms (YouTube, most feeds), -16 for web and mobile, -23 for
broadcast. True peak -1.5 dBTP leaves room for the platform's own encoder.

## Muted autoplay

Feeds start muted. If a film needs its sound to make sense, something in the first seconds has to
make people want to turn it on: the picture, or a line of text.

## Several versions

One cut list, several formats: give each format its framing (`frame_square`, `frame_vertical`)
and its text breaks (`text_vertical`). For a platform that caps length below the film's, a
second cut list for the short version usually works better than trimming the end.
