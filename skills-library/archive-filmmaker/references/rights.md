# Rights, for films that will be posted

This is practical guidance, not legal advice. When something is commercially important or
unusual, ask the person to check with someone qualified.

## What the statuses mean

| Mark | Status | Fetched? | What it asks of the film |
|---|---|---|---|
| `PD` | pd | yes | nothing (crediting the library is a courtesy) |
| `CC0` | cc0 | yes | nothing |
| `BY` | by | yes | a credit: title, author, source, licence |
| `SA` | by-sa | yes | a credit, **and the finished film is released under the same licence** (CC BY-SA) |
| `NC` | nc | yes | a credit, and **no commercial use**: no ads, sponsored posts, paid work |
| `PD?`, `BY?`… | pd-claimed / claimed | with `--accept-claimed` | as above, once you have judged the claim |
| `ND` | nd | **never** | no-derivatives: cutting, cropping or grading it breaks the licence |
| `NO` | restricted | **never** | all rights reserved, or a rights warning |
| `??` | unclear | **never** | nothing says it may be used |

- **PD / CC0**: the holding institution says the item is public domain, has no known
  restrictions, or waived its rights.
- **BY**: the licence lets anyone cut, grade and reuse it, commercially too, as long as the work
  is credited. `check credits` writes the credit lines to show. The credit is the
  whole price, so pay it properly: every licensed item gets its own line.
- **SA (share-alike)**: as BY, and the film made with it must be released under the same licence
  (BY-SA, usually version 4.0). That means others may reuse the film itself under those terms.
  For an open launch film that is usually fine; for a film you mean to sell or license
  exclusively, it isn't. `check rights` names the licence the film must carry. GFDL (seen on
  older Commons uploads) is treated as share-alike.
- **NC (non-commercial)**: fine for an art film posted for its own sake. Not for ads, sponsored
  posts, client work or anything promoting a product. Mark such a cut `"commercial": true` in
  cut.json and `check rights` fails on any NC item. Promotion of your own project or company
  generally counts as commercial: when in doubt, leave NC material out of it.
- **SA and NC can't share a cut.** BY-SA makes the film allow commercial reuse; NC forbids it.
  `check rights` fails if both are in one cut (BY-NC-SA material is the exception: it can sit
  with NC material, and the film then carries BY-NC-SA).
- **ND**: a no-derivatives licence allows only verbatim copies. Any edit at all breaks it, so
  these are hidden in searches and refused by fetch.
- **Claims (`?`)**: someone other than the institution or the author says the item is free or
  licensed — an Internet Archive uploader outside the curated collections, a Commons volunteer's
  public-domain template, a Flickr photo found through Openverse. Usually right for old
  material, sometimes very wrong (a modern TV series marked public domain was found on the
  Internet Archive; Flickr has re-uploads of other people's photos under CC licences). Judge it:
  date, origin, credits, a copyright notice in [the titles](#what-a-films-titles-say), whether
  the uploader plausibly made it. Fetch with `--accept-claimed` only when you'd defend it.

A CC licence on Commons is normally the author's own grant ("own work") or a Flickr import that
Commons' licence reviewers checked, so those are used as stated. Public-domain templates on
Commons stay `PD?` because they are the uploader's legal judgement, not a grant.

"Public domain" usually means in the United States. Some items are public domain in the US but not
elsewhere (rightsstatements.org "No Copyright – United States"); the basis says so when it's known.

### What a film's titles say

`check titles KEY` puts a film's opening and its end on sheets you can read. The page can say
free while the film says "Copyright 1948": the mark on a page was put there by whoever uploaded
that copy, and not always by the owner.

- **The wrong title, or none.** A page can name the wrong film. One reel filed as a 1956 amusement
  park film was a soul band on a stage, years later, with no titles at all. If the title card
  doesn't say what the page says, you don't know what you have.
- **A copyright line** on a US film from before 1964 isn't the end of the story. The copyright had
  to be renewed in its 28th year, and if it wasn't, it ended. But don't assume that: look it up, or
  use another film. For films from 1964 on, renewal was automatic.
  - Renewals up to 1977 are in printed lists, a book or two for each year. This
    [guide links to all of them](https://onlinebooks.library.upenn.edu/cce/), and the film volumes
    can be searched as text. From 1978 they're in
    [the Copyright Office's own records](https://publicrecords.copyright.gov).
  - Search by title, then read the entry. The same title may be another film, or a later edition of
    this one: the first date in the entry says which.
- **No copyright line** on a US film published before 1978 generally means it's in the public
  domain. That only holds for a whole copy. A print that has lost its titles, or Part II of
  something, can't tell you.

Films first published outside the US follow other rules. Sources: the US Copyright Office's
[Circular 15a](https://www.copyright.gov/circs/circ15a.pdf) on renewal, and
[Cornell's public domain table](https://guides.library.cornell.edu/copyright/publicdomain), which
has every case by date.

## How to credit

Creative Commons asks for **title, author, source and licence** (with a link to the licence where
the medium allows one; in a film, the licence name on screen plus links in the post or
description is the norm). `check credits` writes:

- a full list with every item's page and licence link (for the post, the description, or a
  credits page),
- an **End credits** block for the closing card with one line per licensed item, the
  public-domain libraries in one line, and the film's own licence if share-alike requires one,
- a one-line caption for the post.

Show required credits in the film. The end is the usual place, and anywhere they can be read will
do. Courtesy credits for public-domain libraries can stay in the accompanying document. If the
film's length is fixed, leave time for them: one licensed line is readable in about 1.5 s, a card
of six in about 5 s. Credits can also scroll, or a short card can say "Full credits in the
description" when the post itself carries the complete list with links.

A piece you build out of archive items (a split screen, a double exposure, an animated
photograph) keeps the terms of everything inside it. List those items under `uses` in the cut
list and the checks and credits include them.

If a library supplies its own attribution text (Commons' `Attribution` field, Openverse's
`attribution`), it is kept in the ledger under `rights.attribution`. When it differs from the
generated line, prefer the library's.

## Public domain and licences cover copyright only

Before using footage in promotion, check for these. None of them is covered by the item's
public-domain status or licence:

1. **Other people's material inside the item.** Documentaries and agency videos (NASA's and
   DVIDS' included) often include licensed photos, stock clips, music or interviews. Watermarks,
   credit lines ("courtesy of", a photographer's name in a corner), a sudden change in image
   quality or a modern stock look are signs. Use the parts the institution made. NASA SVS pages
   list who made each visualisation: university or ESA contributors can mean parts of a page are
   theirs; the adapter marks items whose credits mention copyright or "courtesy" as unclear.
2. **People.** A recognisable person can't be shown endorsing a product or cause they never
   endorsed. In a promo, prefer people who are distant, anonymous or part of a crowd, and never put
   words in an identifiable person's mouth through editing. Military footage (DVIDS) shows real,
   named service members: never in a promo.
3. **Logos and insignia.** Agency logos (NASA's meatball and worm, the Smithsonian sunburst,
   military insignia) and brands in the frame can't imply endorsement or affiliation. Crop or
   avoid them.
4. **Music.** A public-domain film's soundtrack may carry music that is still in copyright in
   the recording, even when the film isn't. Under the US Music Modernization Act, sound
   recordings published before 1923 entered the public domain in 2022, and those from 1923–1946
   enter it 100 years after publication (1925 records on 1 January 2026; the line moves each
   January). The Library of Congress National Jukebox says "courtesy of Sony Music
   Entertainment" on such records: that is a credit, not a claim. The scripts mark old Jukebox
   records `PD?` with the reasoning, keeping a year's margin because the date given is the
   recording date; check the date and fetch with `--accept-claimed`. The tune must be that old
   too, which it always is for a record that old. Outside the US, records this old are long out
   of protection. Freesound and Openverse sound is licensed by the uploader: field recordings and
   effects are usually theirs; a "remix" of a famous record isn't.
5. **Sacred and sensitive material.** Some museum items are culturally restricted in use even
   when legally free. Treat human remains, sacred objects and atrocity footage with care, or not
   at all. Wellcome's medical collection includes photographs of patients: leave identifiable
   patients out.

## Keep the ledger

`footage/ledger.json` records for every file the URL it came from, the rights statement relied
on, the licence and its link, when it was retrieved and its checksum. Keep it with the project.
If anyone asks where a shot came from, or whether it was credited correctly, the answer is there.
