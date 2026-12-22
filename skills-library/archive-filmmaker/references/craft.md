# Notes on craft

Optional. For when you're stuck, or want to know what a choice is likely to do before you make it. None of this is a rule, or the style of this skill, which doesn't have one. Most of it can be turned round and still work.

## Films made this way

They agree on almost nothing, which is why they're here.

| Film | Made from | What it does |
|---|---|---|
| *The Fall of the Romanov Dynasty*, Esfir Shub, 1927 | Newsreels and the Tsar's home movies | Turns a family's own flattering pictures against them |
| *Rose Hobart*, Joseph Cornell, 1936 | One Hollywood jungle picture | Throws out the plot and keeps the lead actress, shown slow, through blue glass, with records playing |
| *A Movie*, Bruce Conner, 1958 | Newsreels, a Western, a novelty short | Twelve minutes of chases and disasters cut to Respighi |
| *Very Nice, Very Nice*, Arthur Lipsett, 1961 | Scraps of sound other editors threw out, then photographs | Starts from the sound and finds the pictures afterwards |
| *La Jetée*, Chris Marker, 1962 | Still photographs, taken for the film | A time-travel story in stills, until a woman opens her eyes |
| *Now!*, Santiago Álvarez, 1965 | News photographs and newsreel | Five furious minutes cut to one Lena Horne song |
| *Tom, Tom, the Piper's Son*, Ken Jacobs, 1969 | One ten-minute film from 1905 | Refilms it, closer and closer, for well over an hour |
| *The Atomic Cafe*, Jayne Loader, Kevin Rafferty and Pierce Rafferty, 1982 | Newsreels and army training films | No narrator. The sources are left to speak, and it's funny until it isn't |
| *Dead Men Don't Wear Plaid*, Carl Reiner, 1982 | Scenes from old thrillers | A detective holds conversations with people in other films |
| *Pièce touchée*, Martin Arnold, 1989 | Eighteen seconds of a 1954 thriller | A man comes in and kisses a woman. It takes sixteen minutes |
| *The Civil War*, Ken Burns, 1990 | Thousands of photographs, and people's letters | Slow moves over stills, the letters read aloud, a narrator |
| *Tribulation 99*, Craig Baldwin, 1991 | Mostly found footage | A breathless voice "proves" an alien conspiracy. It's a satire about the CIA |
| *Telephones*, Christian Marclay, 1995 | About 130 Hollywood films | Strangers from all of them share one phone call |
| *Decasia*, Bill Morrison, 2002 | Rotting nitrate prints | The damage is the subject |
| *Dawson City: Frozen Time*, Bill Morrison, 2016 | Reels dug up from under an old swimming pool | Tells a town's history in titles instead of a voice-over |
| *Apollo 11*, Todd Douglas Miller, 2019 | Mission footage and recordings | No narrator and no interviews, so it happens now |

Some were cut from studio films you couldn't clear here. Borrow the idea, not the source.

## Finding it

- A film can start anywhere: a feeling, a sentence somebody said in 1953, a shot you can't stop looking at, a sound, a question, a form borrowed from elsewhere (a lesson, a letter, a weather report, a list).
- The literal picture of an idea explains it. A picture that behaves like the idea makes it felt. The literal one is usually funnier.
- One idea taken all the way is easy to hold on to. Many at once can be a flood, an argument or a dream. Drifting between the two by accident is what makes a short film feel long.
- What does the cutting make happen that nobody filmed? If the answer is nothing, the clips just share a subject, there may be a better film in the same material.

## Choosing shots

- Movement, changing light, something growing or breaking will hold an eye by itself. A shot where almost nothing happens asks people to look harder, and they will if they have a reason to.
- Shapes and directions that rhyme make unrelated footage feel like one place. A clash makes the join itself the subject.
- A shot brings its old meaning with it: a known face, a brand, a famous day. Use that, fight it, or pick something more anonymous.
- Look past the part you came for. Slates, flubbed lines and the seconds after the action stops are often the most alive thing on a reel.
- Filling the screen crops an old frame. Showing it whole keeps what the person behind the camera chose, and lets it look like a document.

## Cutting

- A cut in the middle of a movement hides. A cut on stillness is felt.
- Shots of the same length make a pulse, and whatever breaks it is an accent. Long takes let people wander about inside the frame. Very short ones put the meaning in the collision.
- A dissolve says "becomes", "meanwhile" or "later". Held long enough it's a double exposure. Nothing but hard cuts feels quicker and more factual.
- Black, or silence, is a full stop. Once, it lands hard. Every few seconds, it's breathing.
- Slow motion gives weight to anything, which is a reason to use it and a reason to distrust it. Fast leans towards comedy or machinery. A freeze asks to be studied. Backwards undoes. Repetition can be a joke, a stutter or an obsession.
- A picture that changes shape partway is noticed, so it reads as something having changed.

## Photographs

Held still, a photograph lets people search it at their own speed. A slow move tells them where to look, and in what order. Cutting between its details makes it behave like a scene, and many photographs in quick succession behave like film.

## Mixing sources

- Left as they came, sources show where they're from, and the seams are part of the story. One grade over everything, with a little shared grain or weave, makes 1904 and 2018 one world. Inside that, a single exception pulls the eye hard.
- Sepia and scratches say "long ago" before the picture has said anything. Old footage with nothing added can feel startlingly present.
- `levels: "auto"` evens out mixed exposures. A little grain hides the steps in smooth skies and glows.
- Microscope footage lit from behind (bubbles, cells, crystals) becomes light on black as a `negative`. If that comes out pale, set `levels` by hand, such as `[0.5, 0.97, 1.0]`.
- Soft or blocky old transfers hold up better small, dark, or with `"vf": "gblur=sigma=1.1"` in `grade_opts`.

## Words on screen

- There can be none, or a film can be made of them.
- People read a short line in about 1.2 seconds plus 0.3 for each word. Under that, words are felt as a beat instead of read. `plan` mentions it in case you didn't mean to.
- Light type on a light or busy picture disappears. Empty picture, a shadow, a heavier weight, a bigger size and a black card all solve it, each in a different voice.
- A typeface says who is talking and when: a typewriter, a schoolbook, a fairground poster, a subtitle.
- For a product, its own plain sentences usually carry better than new slogans.

## Sound

- It can come first, with the picture cut to it.
- A sentence lifted out of an old film means something new in a new place. Read the whole transcript, because the best line is often one nobody would search for.
- A voice can carry a film, argue with the pictures, or not be there. If there is one, the gaps do as much as the lines: a second or two keeps it moving, longer lets the picture answer.
- The next shot's sound arriving early pulls people through a cut. The last shot's sound staying late holds them back.
- Music tells people how to feel, quickly and well. Without it they have to decide. Rooms, machines and weather can do a score's job, and `freeze` turns a moment of any recording into a held note.
- The tools can cut to digital silence. After sound, that's loud. For a long quiet passage, the hiss of a real room is easier to sit in than nothing.

## Before you hand it over

- It's easy to add a second ending by accident: a title, then a line, then a thank-you. See what happens if it stops at the first.
- Watch it small, and once with the sound off. Feeds start muted.
- Look at the file you're sending, not the project: a stray title from the source, a watermark at the edge, a word cut in half.
