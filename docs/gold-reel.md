# Daily gold reel (بديل كارت الذهب)

Short vertical video that carries the same gold numbers as the daily card.
Built because Page Insights for بتوقيت المحلة (6–20 Dec 2026, 69 posts) showed the
static gold cards at a median of 8 views per post while reels on the same page
had a median of 1,313 views.

## Files

- `gold_reel.py` — does the two-source check, renders the frames, encodes the mp4.
- Output: `/downloads/gold_<page>_<date>.mp4` (1080x1920, 30 fps, H.264 + AAC).

## Numbers

The script runs the same check as `scripts/gold.py` in the mirsad repo:

- source A: `goldbullioneg.com/wp-json/gbs/prices` — `askValue` (sell price)
- source B: `dahabalyoum.com/prices/gold/eg/` — the `سعر البيع` column

A number is used only when both agree within 1 EGP. If 24 / 21 / 18 / the gold
pound disagree between the two sources the script exits without rendering.
14 is single-source at الذهب اليوم, so it is used from Gold Billion alone — same
as the cards.

## Daily run

```
python3 gold_reel.py --page mahalla --deltas "24:6,21:5,18:4,14:3,pound:40" \
        --time "وقت الرصد 9:10 ص"
```

- `--page` : `mahalla` / `mirsad` / `btw` (changes the name on the asset)
- `--deltas` : optional. Omit it and the delta chips are left out; nothing is invented.
- `--time` : the reading time, same line the cards carry.
- `--gold-json PATH` : read the numbers from the repo's `data/gold.json` instead of fetching (see below).
- `--check-only` : run the number check, print it, stop before rendering. Use this in the job's log step.
- `--allow-stale` : with `--gold-json`, accept a file that is not from today. Replays only, never in the daily job.
- `--allow-unconfirmed` : bypass the double-confirmation guard. Manual testing only.
- `--voice file.m4a` : replaces the silent track with a voice recording.
- `--arabic-digits` : renders ٦٦١٧ instead of 6617.
- `--frames-dir DIR` : also writes sample frames as PNG for a quick look.

Rendering takes about 50 seconds.

## Running it from the morning job (data/gold.json)

The morning job already writes `data/gold.json` in the mirsad repo, and the site
reads its numbers from there. The video must read the same document, otherwise
two independent fetches can disagree and the site and the reel carry different
numbers on the same morning.

```
python3 gold_reel.py --page mahalla --gold-json /path/to/mirsad/data/gold.json \
        --deltas "24:6,21:5,18:4,14:3,pound:40" --time "وقت الرصد 9:10 ص"
```

The live two-source fetch stays the default when `--gold-json` is not given.

What it reads from the file: `gold24`, `gold21`, `gold18`, `gold14`,
`goldPound`, `confirmed`, `updatedAt`, `details.<karat>.confirmed`,
`pound.confirmed`, `mismatches`, `errors`.

It refuses to render, with the reason on stderr and exit code 1, when any of
these is true:

- the file is missing or is not valid JSON
- `updatedAt` is not today's date (Cairo)
- `mismatches` or `errors` is non-empty
- top-level `confirmed` is not `true`
- 24, 21 or 18 is missing, or its own `details.<karat>.confirmed` is false

The pound and 14 are allowed single-source, exactly as the site shows them, and
the run prints a note naming them. This matches the existing rule: 14 has only
ever been single-source, and `gold.py` marks the pound single-source whenever
الذهب اليوم does not publish it.

Exit codes: `0` rendered, `1` refused (nothing written), `2` ffmpeg failed.

## How we measure it

Baseline: the 12 gold card posts of 6–20 Dec 2026 on بتوقيت المحلة — 111 views
in total, median 8 views per post, mean 9.25.

Test: the same daily slot (publish 9:30–9:40), same page, one asset per post,
for 7 days (21–27 Dec). Read each post's `post_media_view` 48 hours after it
goes up, the same metric the page agent pulled for the 6–20 Dec window.

What counts as working, after 7 days:

- median views per post ≥ 300 (about 37x the card median), and
- at least 5 of the 7 days above 100 views.

Secondary reads: interactions per post (reactions + comments + shares) against
the card baseline, and whether the reel median gets anywhere near the page's
reel median of 1,313.

If the first three days all come in under 100 views, stop the test early and
change the hook rather than spending four more days proving a known result.
If the median stays under 100 views after 7 days, the format is not the fix and
the next test is the hook and the audio, not more design.

Caveat that travels with the number: the API does not return unique reach per
post, so this is views, not people.
