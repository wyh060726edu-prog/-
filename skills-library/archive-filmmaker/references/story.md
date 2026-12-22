# Finding the story

Questions and ways of looking, for when you want them. None of it is a formula, and the examples are only there to show the kind of thing meant.

## Making an original story

Shots from films that never met can share a world. Some questions that open things up:

- What could happen between these shots that happened in none of them?
- Whose side are we on, and does that change?
- What is the film pretending to be? A lesson, a newsreel, an advert, a letter, a test card, a confession?
- What if the voice and the picture disagree?
- Would one reel be enough, if its meaning really changed?
- Could you tell someone the idea without mentioning an archive or a decade?

Other people's answers: cast the other half of a conversation from a different film (*Dead Men Don't Wear Plaid*). Give one action to a hundred strangers (*Telephones*). Narrate real footage as if it proved something absurd (*Tribulation 99*). Invent a forgotten person, archive and all, and tell the audience at the end (*The Watermelon Woman*).

Search for what people do as well as what things are about: a pause before answering, a hand leaving a switch, a crowd looking up. Catalogues describe subjects and rarely mention what happens in the corner of the frame, so open things whose titles sound dull.

Genres have habits you can keep or break. Comedy often lives in the reaction, so leave it room. Unease often comes from a sound that arrives before its cause. If the words explain the whole premise, try giving one decision to a picture.

Then the part that isn't a matter of taste. Let the film or its presentation say it's fiction, and keep your own writing separate from found dialogue in your notes. Staged performances, objects and anonymous figures are the safest cast. Real people's private moments shouldn't be used to suggest something about them: an illness, a crime, an opinion they never gave. Sources, rights checks and credits work the same in every genre.

## Following a real story

Start with one thing that can be seen or heard, and come at it from several directions. For a village moved to make way for a reservoir, that might be the church being numbered stone by stone, the water company's own film about progress, the last school photograph, and the fishing guide to the lake. A lead like that is a guess to search with. It isn't evidence.

Then follow the records sideways. A frame shows a place name. An entry names the photographer, the next reel, the date scratched on a cylinder, a letter in another collection. Look for a second source through that detail. Keep what the record establishes apart from what you think it means, keep conflicting dates visible until one is settled, and don't let two pictures that look alike stand in for a connection nobody has shown.

For a factual film, keep a short private note for every claim and quotation that matters: the exact words, the link, the page or tape time, and anything uncertain. Listen to what was said before and after a quote before you cut it. If something is reconstructed or a metaphor, let it look like one. If a claim can't be established, change it or lose it.

Look at your candidates as small stories. Which shot holds attention with no explanation? What only makes sense after the second image, or the sound? Try the strongest moment in two places and see what moving it does.

When you're offering ideas, let them differ in premise, point of view or how time works, not only in mood. Give each a working title, one real item it would use, and what's different by the end.

When you're given a note, turn it into something you can see or hear. "Lonelier" might be a longer shot, one voice fewer, or the music gone. "Too sentimental" might be the same cut without its last line. If it could go two ways, cut both and let them choose. Their taste is theirs, so carry it into another project only if they ask.

## Looking beyond familiar clips

Search for the thing that happens on screen. A family reel can catalogue a hammock at 01:02 under the title *Jim as a Baby*. For the future as people used to sell it, try a sales convention, a model kitchen or a dealer demonstration. Home movies, school discussion films, screen tests and unused takes are all there, and a familiar event often has an unfamiliar vantage point.

```sh
python3 "$AFM" scout hammock "backyard swing" --kind video --obscure --out backyard.json
python3 "$AFM" scout dishwasher "sales training" --sources ia --obscure --commercial --out dealers.json
```

`--obscure` widens the pool and ranks within each library and search phrase. On the Internet Archive it adds home movies, outtakes and instructional films from outside the default collections, so look harder at the uploader, licence, original credits and shot list before fetching. An upload isn't proof of ownership, and the consent, licence and credit checks are the same as always.

Each result gives its reasons under `extra.discovery`. A download count is only that archive's count for that copy. It can't show how many people have seen something, a missing count earns no bonus, and a new upload of a famous film can have a tiny one. So look for other copies, look at the frames, and go for the moment that surprises you. If nothing fits, say so and try a different action or collection.

Use `--obscure` for one search, or set `AFM_OBSCURE=1` for a session if asked. `--no-obscure` turns it off again. There's no need to change anyone's shell profile.
