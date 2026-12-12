"""Corpus statistics: unigram and bigram frequencies over the charset.

Text is lowercased and split into words. Only characters in the board
charset are counted. Bigrams are counted within words only: the space
bar is a thumb key whose cost does not depend on the letter layout,
so letter-to-space transitions carry no layout signal and are dropped
on purpose.
"""

import re
from collections import Counter

from .layouts import CHARSET

_CHARSET_SET = frozenset(CHARSET)
_WORD = re.compile(r"\S+")


class CorpusStats:
    """Normalized unigram and bigram frequencies for one corpus."""

    __slots__ = ("unigrams", "bigrams", "total_chars", "total_bigrams",
                 "bigrams_by_char")

    def __init__(self, text):
        unigram_counts = Counter()
        bigram_counts = Counter()
        for word in _WORD.findall(text.lower()):
            kept = [c for c in word if c in _CHARSET_SET]
            unigram_counts.update(kept)
            for a, b in zip(kept, kept[1:]):
                bigram_counts[(a, b)] += 1
        total_chars = sum(unigram_counts.values())
        total_bigrams = sum(bigram_counts.values())
        if total_chars == 0:
            raise ValueError("corpus contains no characters from the board charset")
        self.total_chars = total_chars
        self.total_bigrams = total_bigrams
        self.unigrams = {
            c: unigram_counts.get(c, 0) / total_chars for c in CHARSET
        }
        if total_bigrams:
            self.bigrams = {
                pair: count / total_bigrams
                for pair, count in bigram_counts.items()
            }
        else:
            self.bigrams = {}
        # Adjacency index for delta scoring: every bigram that touches a
        # given character, so a swap only re-scores what it can change.
        by_char = {c: [] for c in CHARSET}
        for (a, b), freq in self.bigrams.items():
            by_char[a].append((a, b, freq))
            if b != a:
                by_char[b].append((a, b, freq))
        self.bigrams_by_char = by_char

    def most_common(self, n=10):
        return sorted(
            self.unigrams.items(), key=lambda kv: -kv[1]
        )[:n]
