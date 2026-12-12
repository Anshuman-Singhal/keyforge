# keyforge

A keyboard layout optimizer. Score QWERTY, Dvorak, Colemak, Colemak-DH,
and Workman against text you actually type, then run simulated annealing
to forge a layout fitted to your corpus. Pure Python, zero dependencies,
no API keys, no network.

For the deep version (geometry, the effort model and its weights, delta
scoring, the annealing schedule, what the tests prove, and how to extend
it), read [ARCHITECTURE.md](ARCHITECTURE.md).

## Why this exists

I built my own keyboard, which raises an obvious question: if the hardware
is mine, why is the layout a 150-year-old compromise designed to keep
typewriter arms from jamming? The honest answer is that switching layouts
is expensive and the gains are argued about with more heat than data.
keyforge is the data part. It states an explicit effort model (row and
finger base costs, same-finger bigram penalty, row-jump penalty,
hand-alternation and inward-roll bonuses), scores real layouts against a
corpus, and searches the 26! space of letter assignments for something
better under that model. Every weight is a number in one file, so the
argument becomes "your same-finger penalty is too high" instead of "my
layout feels faster."

## Run it

Requirements: Python 3.10 or newer. Nothing else.

```bash
python3 server.py                 # web UI at http://127.0.0.1:8765
./demo.sh                         # tests, comparisons, one forge run
python3 -m keyforge compare       # score the named layouts (prose corpus)
python3 -m keyforge compare --corpus data/code.txt
python3 -m keyforge analyze colemak
python3 -m keyforge optimize --seed 7 --pin zxcv
python3 -m keyforge optimize --corpus ~/my-writing.txt --iterations 200000
python3 -m unittest discover -s tests
```

`--pin zxcv` keeps the shortcut keys where QWERTY put them, the same
compromise Colemak makes. Any letters can be pinned, and any text file can
be the corpus: your sent mail, your code, your chat logs. The web UI does
the same things with a frequency heatmap board, finger-load bars, and a
paste-your-own-text corpus box.

## What it finds

On the bundled prose corpus (about 3,000 board characters), effort per
keystroke, lower is better:

| layout     | effort | vs QWERTY | home row | same-finger bigrams |
|------------|--------|-----------|----------|---------------------|
| colemak    | 1.1313 | -31.5%    | 73.9%    | 1.4%                |
| colemak-dh | 1.1502 | -30.4%    | 69.3%    | 1.4%                |
| dvorak     | 1.1632 | -29.6%    | 70.0%    | 2.3%                |
| workman    | 1.2116 | -26.7%    | 66.8%    | 2.7%                |
| qwerty     | 1.6523 | baseline  | 33.4%    | 5.8%                |

Forging from QWERTY with zxcv pinned (seed 7, 60,000 iterations, about
2.5 seconds) finds `blfmwquopy/rnstdiaeh;/zxcvgjk,./` at 1.1035, which is
33.2% under QWERTY and 2.5% under Colemak. That last number deserves
honesty: the optimizer beats Colemak partly because it is optimizing this
exact model on this exact corpus, while Colemak was designed for English
in general and for learnability. The forged layout also puts `e` on the
right ring finger home key and `t` on the left index, choices no committee
would ship. Treat the forge as an upper bound on what the model allows,
and the comparison table as the decision-grade output.

The corpus matters, which is the point. On the bundled code corpus the
ranking holds but the gaps shift, and forging against code produces a
different layout (`yhufjqlwmb/arisdtneo;/zxcvkgp,./` at 120,000
iterations) that pulls `i`, `s`, and `d` onto the home row.

## How it works

- **Geometry.** The 30-key alphanumeric block, three rows of ten, touch
  typing finger assignment. Every layout is a permutation of the same 30
  characters, so layouts are directly comparable. Dvorak's apostrophe is
  written as `/` to keep one shared charset; every letter sits where
  Dvorak puts it.
- **Corpus stats.** Unigram and within-word bigram frequencies. The space
  bar is a thumb key whose cost does not depend on the letter layout, so
  letter-to-space transitions are dropped on purpose.
- **Effort model.** Base cost per position (row, finger strength, inner
  index stretch) weighted by unigram frequency, plus bigram adjustments:
  same-finger penalty, row-jump penalty, hand-alternation bonus, inward
  roll bonus, outward roll penalty. Weights live in `keyforge/effort.py`
  as one dataclass.
- **Search.** Simulated annealing over pairwise letter swaps with delta
  scoring: a swap only re-scores the terms mentioning the two letters,
  which turns each iteration from O(vocabulary) into O(letters). A greedy
  polish then applies the best improving swap until none exists, so the
  result is a certified local optimum. The tests prove delta scores equal
  full re-scores on random swaps and check the local-optimum certificate
  directly.

## Tech stack

Python 3 standard library only (`http.server` for the UI, `unittest` for
tests), vanilla HTML/CSS/JS frontend, no build step.

## What a recruiter should notice

This is an optimization problem treated with engineering discipline: an
explicit, arguable cost model instead of vibes, an exact scorer, a delta
evaluator that makes annealing fast in pure Python, and tests that prove
the fast path cannot drift from the model and that the output is a true
local optimum. It also shows product judgment: pinning, bring-your-own
corpus, and honest reporting of why the forged layout beating Colemak is
partly an artifact of optimizing the model itself.

## Limitations

- The effort weights are informed by published models (Carpalx, the
  Colemak Mod-DH analysis) but are still judgment calls. Different weights
  give different winners; that is a feature, and the weights are exposed.
- Effort is not speed, comfort, or learnability. Nothing here measures
  error rates, chord shortcuts beyond pinning, or the weeks of relearning.
- One board shape: no split, columnar, or thumb-cluster keyboards, and the
  number row and punctuation beyond `;,./` are out of scope.
- Bundled corpora are small samples. Bring your own text for a decision
  you would actually act on.
