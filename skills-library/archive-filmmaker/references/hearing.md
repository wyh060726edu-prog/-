# Hearing, for a filmmaker who can't

You can't hear the film. You can see frames, read transcripts and measure levels, but whether a
piece of music feels "like 2001" or like a cheerful jingle is exactly what numbers miss. That is the
person's call. `hear` narrows the gap: it turns sound into words, numbers and pictures so
you can check your own choices before you ask them to listen. Treat it as a second opinion. When a
person has heard the film, their ears win.

## Setup

```
pip install onnxruntime tokenizers matplotlib        # faster-whisper too, for `words`
```

The first run downloads LAION's CLAP model (`larger_clap_music_and_speech`, Apache-2.0, through
Xenova's quantized ONNX export) into `~/.cache/afm-hear`: about 205 MB from Hugging Face, once.
It runs on CPU at about half a second per ten seconds of audio. `AFM_HEAR_CACHE` moves the cache.
No PyTorch is needed: the features are computed in numpy, matching CLAP's own extractor exactly.

## The five tools

```
python3 "$AFM" hear ask music.mp3 --from 96 --to 120 \
    "eerie, unsettling music like the score of 2001: A Space Odyssey" \
    "upbeat, happy music" "calm, relaxing background music"
python3 "$AFM" hear describe music.mp3 --from 96 --to 120
python3 "$AFM" hear timeline "Title.mp4" --win 10 --hop 10
python3 "$AFM" hear map old_mix.mp4 new_mix.mp4 --out compare.png
python3 "$AFM" hear words "Title.mp4" --expect narration.txt
```

- **ask** is the strongest. Put the brief's own words against three or four plain-language
  contrasts: what they asked for, what they warned against, and a neutral "calm, relaxing
  background music". It returns a share for each. A clear win is over 70%; gaps under about 15
  points are noise. Write each description as a full phrase of plain words. Every label is scored
  in four phrasings and averaged, because a single phrasing swings the verdict by tens of points.
  Shorthand still misleads it: "eerie, like 2001" alone scored a choir as upbeat, while "eerie,
  unsettling music like the score of 2001: A Space Odyssey" scored the same choir 98% eerie. When
  a verdict matters, ask again with a paraphrase and trust only what both agree on.
- **describe** gives mood, character (beat or no beat), style, what it sounds like, and an
  "upbeat share" (happy, cheerful, triumphant and hopeful added together).
- **timeline** gives the mood of each window across a whole film and marks upbeat stretches.
- **map** draws one picture per file on a single clock: a row of frames (for a video), loudness,
  spectrum, harmony (pitch classes), pulse, a mood strip, and a structure map showing where it
  repeats. Several files stack, so two mixes can be compared stretch by stretch. Look at it the
  way you look at a contact sheet.
- **words** has a speech model listen to the mix and reports which narration lines it understood.
  Under 80% is a line a viewer may miss: raise the voice or duck the bed further there.

## When to listen

1. **Choosing music.** Before cutting, `ask` each candidate passage with the brief's words and
   `describe` it. Use the passages that clearly win the description the person gave.
2. **After the mix.** `words --expect` with the narration script (every line at 80% or more), and
   `timeline` of the finished film (no stretch reading against the brief).
3. **When the person says something sounds wrong.** `map` the old and new mixes together, see
   where they differ, then `ask` that passage in their words.

Tell the person what the tools said in their terms ("it reads this passage as calm rather than
eerie"), and that it is a measurement, not hearing.

## Calibration: what it got right and wrong

On "Loss of Signal" (December 2026) the person judged a first score "upbeat and happy" and a
second one right, "mildly eerie, like 2001". Asked afterwards ("eerie, unsettling music like the
score of 2001: A Space Odyssey" / "upbeat, happy music" / "calm, relaxing background music"):

- The first score's montage track ("Readers! Do You Read?", its driving section): 98% upbeat,
  mood "hopeful, uplifting", a 94% upbeat share. It agreed with the person.
- The second score's choir ("Virtutes Vocis") and pad ("Bathed in the Light"): 98% and 99% eerie;
  moods "tense", "scary", "awe-inspiring, cosmic". It agreed with the person.
- It flagged the third piece in that score, Kevin MacLeod's "Soporific", as calm (71%) leaning
  hopeful (29% upbeat), not eerie. Key and tempo alone (minor, slow) had called it dark. Check a
  piece like that before using it for "eerie".
- **Blind spot:** a 1912 gramophone record of a cheerful song ("By the Light of the Silvery Moon")
  came out 74% "eerie". Surface noise and a thin, distant sound read as eerie to it whatever the
  tune. Don't trust its mood on records from before about 1930; describe the tune from what you
  know of it.
- **Under narration** the style axis is unreliable (speech over music reads as pop or rock). Trust
  mood, `ask` and `words` on a mixed film, not style.
- `words` on the six-minute cut understood all 25 narration lines (83–96%).
