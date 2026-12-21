"""Layout optimization by simulated annealing with delta scoring.

The search space is 26! assignments of letters to positions (the four
punctuation keys stay put, as they do in every real alternative
layout). Simulated annealing over pairwise letter swaps explores it
well, but only if each proposed swap is cheap to evaluate.

A full score touches every unigram and bigram. A swap of two letters
can only change terms that mention one of those letters, so the delta
scorer re-scores just those: two unigram terms plus the bigrams in
the adjacency index for the two letters. That turns each iteration
from O(corpus vocabulary) into O(letters), which is what makes
hundreds of thousands of iterations run in seconds in pure Python.
The test suite proves delta scores equal full re-scores on random
swaps, so the speedup cannot silently drift from the model.

After annealing, a greedy polish applies the best improving swap
until none exists. The returned layout is therefore a certified
local optimum: no single swap of two unpinned letters improves it.
The tests check that certificate directly.
"""

import math
import random
from dataclasses import dataclass

from .effort import BIGRAM_PENALTY, POSITION_EFFORT, score
from .layouts import LETTERS, layout_from_chars


@dataclass
class OptimizeResult:
    layout: object
    score: float
    start_score: float
    iterations: int
    accepted: int
    seed: int
    pinned: tuple


class _DeltaScorer:
    """Mutable assignment with O(letters) swap deltas."""

    def __init__(self, layout, stats):
        self.stats = stats
        self.chars = list(layout.chars)
        self.position_of = dict(layout.position_of)
        self.current = score(layout, stats)

    def _contribution(self, char_a, char_b):
        """Score terms mentioning char_a or char_b, at current positions.

        Bigrams mentioning both letters are counted once. Call this
        before and after a tentative swap; the difference is the delta.
        """
        stats = self.stats
        pos = self.position_of
        total = (
            stats.unigrams[char_a] * POSITION_EFFORT[pos[char_a]]
            + stats.unigrams[char_b] * POSITION_EFFORT[pos[char_b]]
        )
        seen = set()
        for char in (char_a, char_b):
            for a, b, freq in stats.bigrams_by_char[char]:
                if (a, b) in seen:
                    continue
                seen.add((a, b))
                total += freq * BIGRAM_PENALTY[pos[a]][pos[b]]
        return total

    def swap_delta(self, char_a, char_b):
        before = self._contribution(char_a, char_b)
        self._apply(char_a, char_b)
        after = self._contribution(char_a, char_b)
        self._apply(char_a, char_b)  # swap back
        return after - before

    def _apply(self, char_a, char_b):
        pa, pb = self.position_of[char_a], self.position_of[char_b]
        self.chars[pa], self.chars[pb] = self.chars[pb], self.chars[pa]
        self.position_of[char_a], self.position_of[char_b] = pb, pa

    def commit(self, char_a, char_b, delta):
        self._apply(char_a, char_b)
        self.current += delta

    def layout(self, name):
        return layout_from_chars(name, "".join(self.chars))


def optimize(start_layout, stats, seed=7, iterations=60000, pinned=(),
             name="keyforge"):
    """Anneal from start_layout, then polish to a local optimum.

    pinned letters never move (pin "zxcv" to keep the shortcut keys
    where QWERTY put them, the same compromise Colemak makes).
    Deterministic for a given seed, corpus, and start layout.
    """
    if iterations < 0:
        raise ValueError("iterations must be 0 or more, got %r" % (iterations,))
    pinned = tuple(sorted(set(pinned)))
    unknown = [c for c in pinned if c not in LETTERS]
    if unknown:
        raise ValueError("only letters can be pinned, got %r" % (unknown,))
    movable = [c for c in LETTERS if c not in pinned]
    if len(movable) < 2:
        raise ValueError("at least two letters must be free to move")

    rng = random.Random(seed)
    scorer = _DeltaScorer(start_layout, stats)
    start_score = scorer.current
    best_chars = "".join(scorer.chars)
    best_score = scorer.current
    accepted = 0

    # Geometric cooling. A typical swap delta is on the order of 0.005,
    # so the schedule starts hot enough to accept worse swaps often
    # and ends cold enough to behave like hill climbing.
    t_start, t_end = 0.012, 0.00005
    for i in range(iterations):
        frac = i / max(1, iterations - 1)
        temperature = t_start * (t_end / t_start) ** frac
        char_a, char_b = rng.sample(movable, 2)
        delta = scorer.swap_delta(char_a, char_b)
        if delta <= 0 or rng.random() < math.exp(-delta / temperature):
            scorer.commit(char_a, char_b, delta)
            accepted += 1
            if scorer.current < best_score:
                best_score = scorer.current
                best_chars = "".join(scorer.chars)

    # Restart the polish from the best layout seen, not the last one.
    scorer = _DeltaScorer(layout_from_chars(name, best_chars), stats)
    _polish(scorer, movable)

    final_layout = scorer.layout(name)
    return OptimizeResult(
        layout=final_layout,
        # Re-score from scratch so the reported number never carries
        # accumulated floating point drift from delta additions.
        score=score(final_layout, stats),
        start_score=start_score,
        iterations=iterations,
        accepted=accepted,
        seed=seed,
        pinned=pinned,
    )


def _polish(scorer, movable):
    """Greedy best-swap descent until no single swap improves."""
    while True:
        best_delta = -1e-12
        best_pair = None
        for i, char_a in enumerate(movable):
            for char_b in movable[i + 1:]:
                delta = scorer.swap_delta(char_a, char_b)
                if delta < best_delta:
                    best_delta = delta
                    best_pair = (char_a, char_b)
        if best_pair is None:
            return
        scorer.commit(best_pair[0], best_pair[1], best_delta)
