# keyforge architecture

The deep version: what each part does, the exact formulas, why the search
is fast, what the tests do and do not prove, and how to extend it. Read
this and you can rebuild the system without looking at the code.

## Component map

| File | Responsibility |
|------|----------------|
| `keyforge/layouts.py` | Board geometry (30 positions, fingers, hands), the `Layout` type, the five named layouts |
| `keyforge/corpus.py` | Text to normalized unigram and bigram frequencies, plus the bigram adjacency index |
| `keyforge/effort.py` | Position costs, bigram penalties, `score()` and the full `breakdown()` |
| `keyforge/optimize.py` | Delta scorer, simulated annealing, greedy polish to a local optimum |
| `keyforge/cli.py` | `compare`, `analyze`, `optimize`, `heatmap` subcommands |
| `server.py` | Standard-library HTTP server: static UI plus `/api/analyze`, `/api/optimize`, `/api/corpora` |
| `web/` | Vanilla HTML/CSS/JS single page: corpus picker, comparison bars, heatmap board, finger load, forge controls |
| `data/prose.txt`, `data/code.txt` | Bundled sample corpora (original text written for this project) |
| `tests/test_keyforge.py` | 18 unit tests, see the test section below |

Data flows one way: text becomes `CorpusStats`, a `Layout` plus stats
become a score or breakdown, and the optimizer consumes both and returns a
new `Layout`. The CLI and the server are thin shells over the same four
core modules; neither contains scoring logic.

## Geometry

The board is the 30-key alphanumeric block: three rows of ten, positions
0 to 29, top row first. Columns map to fingers by touch typing: pinky,
ring, middle, index, index (inner reach) on the left, mirrored on the
right. Columns 4 and 5 are the inner index reaches (G and H on QWERTY).

Every layout is a permutation of one charset, the 26 letters plus `;,./`.
That single invariant does a lot of work: layouts are comparable, a swap is
always a valid layout, and validation is one sorted-string comparison.
Dvorak places an apostrophe where this board keeps `/`, so the apostrophe
is written as `/`; every Dvorak letter is in its true position. The four
punctuation characters never move during optimization, matching how real
alternative layouts behave.

## Corpus statistics

Text is lowercased, split on whitespace, and filtered to the charset.
Unigrams are normalized over all kept characters. Bigrams are counted
within words only and normalized over all within-word pairs. The space bar
is excluded deliberately: it is a thumb key, its cost is layout-invariant,
and including letter-to-space transitions would add a constant that dilutes
the signal the model can act on.

`CorpusStats` also builds `bigrams_by_char`, an adjacency index mapping
each character to every bigram that mentions it. That index exists solely
for delta scoring.

## The effort model

Score is expected effort per keystroke, lower is better, in units where
1.0 is roughly one home-row index-finger press.

**Base effort.** Each position has a cost: row base (top 1.55, home 1.0,
bottom 1.85) times a finger factor (index 1.0, middle 1.05, ring 1.16,
pinky 1.38), plus 0.28 for the inner index columns. The bottom row costs
more than the top because curling under is slower than reaching up; this
ordering matches published analyses. Weighted by unigram frequency.

**Bigram effort.** For consecutive keys a then b, weighted by bigram
frequency:

- Same key: 0. A repeated letter is one finger bouncing.
- Same finger, different key: +2.4, plus +1.3 more if it is also a
  top-to-bottom row jump. This is the most expensive pattern in touch
  typing and the main thing alternative layouts exist to eliminate.
- Different hands: -0.35. The idle hand prepares while the other types.
- Same hand, different fingers: -0.28 for an inward roll (fingers landing
  toward the center columns), +0.16 for outward, plus +1.3 for a row jump.

The weights are in the spirit of Carpalx and the Colemak Mod-DH effort
analysis, simplified and exposed as the `EffortModel` dataclass. They are
judgment calls, and the design treats them that way: one place to change,
everything downstream recomputes. `breakdown()` attributes each bigram's
full penalty to exactly one named component (same-finger bigrams absorb
their row-jump surcharge into the same-finger component), so components
always sum to the total. That identity is tested.

`breakdown()` also reports home/top/bottom row share, same-finger bigram
share, hand alternation share, per-finger load, and hand balance, all as
frequency-weighted shares that sum to 1. Those identities are tested too.

## Search: annealing with delta scoring

The space is 26! letter assignments (fewer with pins). Simulated
annealing over pairwise swaps: propose swapping two movable letters,
accept if the score improves or with probability exp(-delta / T), cool T
geometrically from 0.012 to 0.00005 across the run. The schedule is scaled
to the problem: a typical swap delta is on the order of 0.005, so the start
accepts worse swaps often and the end behaves like hill climbing. The best
layout seen is kept, not the last one. A run is deterministic for a given
seed, corpus, and start layout (`random.Random(seed)`), which the tests
check.

The performance-critical piece is delta scoring. A full score touches
every unigram and bigram. A swap of letters a and b can only change terms
mentioning a or b, so `_DeltaScorer` re-scores two unigram terms plus the
bigrams in the adjacency index for a and b, deduplicated. Each iteration
is O(letters) table lookups against precomputed position-effort and
30x30 bigram-penalty tables, instead of O(vocabulary). In practice 60,000
iterations take about 2.5 seconds in pure Python on the bundled prose
corpus, and 200,000 (the web UI cap) stays interactive.

After annealing, a greedy polish repeatedly applies the single best
improving swap among movable letters until none improves. The output is
therefore a certified local optimum under single swaps. The certificate is
not a comment; a test enumerates every movable pair on the polished layout
and asserts none scores better. The reported final score is recomputed
from scratch rather than trusting accumulated deltas, so floating point
drift never leaks into the headline number.

Pinning removes letters from the movable set. Pinning `zxcv` reproduces
Colemak's shortcut-preservation compromise and is the default in the web
UI. Pinning is also the honest way to model constraints the effort model
cannot see, like keeping `q` away from the home row because you type it
twice a day.

## Server and UI

`server.py` is `ThreadingHTTPServer` from the standard library, bound to
127.0.0.1, port from `PORT` (default 8765). `/api/analyze` scores every
named layout (plus an optional custom layout string) against a posted
corpus and returns rows, effort, components, shares, finger load, and
unigram frequencies for the heatmap. `/api/optimize` runs the annealer
with iterations clamped to 1,000..200,000 and corpus text truncated at
200,000 characters, so a pasted novel cannot hang the page. Errors return
JSON with a 400.

The frontend is one page of vanilla JS. It renders comparison bars sorted
by effort, a keyboard board shaded by letter frequency with staggered
rows, stat tiles, and finger-load bars. Clicking a comparison row selects
that layout for the board. Forging adds the result as a `keyforge` row in
the same comparison, scored by the same endpoint, so the forged layout
competes on equal footing instead of getting its own flattering display.

## What the tests prove

18 tests, about 3 seconds, all offline:

- Named layouts are permutations of the charset; invalid layouts are
  rejected; swaps are involutions.
- Corpus frequencies normalize; bigrams stay within words; empty corpora
  are rejected; `e` is the most common letter in the prose sample.
- Breakdown components sum to the total; finger load, hand share, and row
  shares sum to 1.
- On the prose corpus, Colemak, Dvorak, and Workman all beat QWERTY, and
  Dvorak's home-row share beats QWERTY's by over 20 points. These are
  sanity anchors against the real world: if a weight change breaks them,
  the model has drifted somewhere implausible.
- Delta scoring equals full re-scoring on 200 random sequential swaps.
  This is the load-bearing test: the optimizer's speed is worthless if
  its deltas drift from the model.
- Optimization is deterministic per seed, improves on the start, beats
  Colemak on the prose corpus at 30,000 iterations with zxcv pinned,
  respects pins, never moves punctuation, rejects bad pins, and returns a
  certified local optimum (every movable pair checked).

What the tests do not prove: that the effort weights match human typing,
that annealing finds the global optimum (it does not claim to), or that
anyone should switch layouts. The model is an argument made executable,
not a measurement of hands.

## Extending it

- **Different weights:** edit `EffortModel` or pass a custom one to
  `score()` / `breakdown()`. Note the optimizer uses the precomputed
  default penalty table; wiring a custom model through annealing means
  rebuilding that table in `_DeltaScorer`, a small change.
- **New named layout:** add one entry to `NAMED_LAYOUTS`; CLI, server, and
  UI pick it up automatically.
- **Trigram terms:** the corpus and delta scorer generalize, but the
  adjacency index and contribution function need trigram support, and
  trigram frequencies need a bigger corpus to be meaningful.
- **Other board shapes:** geometry is concentrated in `layouts.py`
  (rows, columns, finger map) and the position-cost table in
  `effort.py`. A columnar split board is a new finger map and new row
  bases, not a rewrite.
- **Learnability penalty:** charge for distance from QWERTY to model
  relearning cost. This is the most interesting missing term; it would
  pull forged layouts toward Colemak-like compromises.
