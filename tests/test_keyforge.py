import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from keyforge.cli import load_stats, resolve_layout
from keyforge.corpus import CorpusStats
from keyforge.effort import breakdown, score
from keyforge.layouts import CHARSET, LETTERS, NAMED_LAYOUTS, Layout
from keyforge.optimize import _DeltaScorer, optimize

DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def prose_stats():
    with open(os.path.join(DATA, "prose.txt"), encoding="utf-8") as handle:
        return CorpusStats(handle.read())


class LayoutTests(unittest.TestCase):
    def test_named_layouts_are_permutations(self):
        for layout in NAMED_LAYOUTS.values():
            self.assertEqual(sorted(layout.chars), sorted(CHARSET))

    def test_invalid_layout_rejected(self):
        with self.assertRaises(ValueError):
            Layout("bad", ("qwertyuiop", "asdfghjkl;", "zxcvbnm,.q"))
        with self.assertRaises(ValueError):
            Layout("bad", ("qwertyuiop", "asdfghjkl;"))

    def test_swap_exchanges_positions(self):
        qwerty = NAMED_LAYOUTS["qwerty"]
        swapped = qwerty.swapped("e", "j")
        self.assertEqual(swapped.char_at(qwerty.position_of["e"]), "j")
        self.assertEqual(swapped.char_at(qwerty.position_of["j"]), "e")
        self.assertEqual(swapped.swapped("e", "j"), qwerty)


class CorpusTests(unittest.TestCase):
    def test_frequencies_normalized(self):
        stats = prose_stats()
        self.assertAlmostEqual(sum(stats.unigrams.values()), 1.0)
        self.assertAlmostEqual(sum(stats.bigrams.values()), 1.0)

    def test_e_is_most_common_in_prose(self):
        stats = prose_stats()
        self.assertEqual(stats.most_common(1)[0][0], "e")

    def test_bigrams_stay_within_words(self):
        stats = CorpusStats("ab cd")
        self.assertIn(("a", "b"), stats.bigrams)
        self.assertNotIn(("b", "c"), stats.bigrams)

    def test_empty_corpus_rejected(self):
        with self.assertRaises(ValueError):
            CorpusStats("12345 !!!")


class EffortTests(unittest.TestCase):
    def setUp(self):
        self.stats = prose_stats()

    def test_components_sum_to_total(self):
        for layout in NAMED_LAYOUTS.values():
            result = breakdown(layout, self.stats)
            self.assertAlmostEqual(
                sum(result["components"].values()), result["total"]
            )

    def test_alternatives_beat_qwerty(self):
        qwerty = score(NAMED_LAYOUTS["qwerty"], self.stats)
        for name in ("colemak", "dvorak", "workman"):
            self.assertLess(score(NAMED_LAYOUTS[name], self.stats), qwerty)

    def test_dvorak_home_row_beats_qwerty(self):
        dvorak = breakdown(NAMED_LAYOUTS["dvorak"], self.stats)
        qwerty = breakdown(NAMED_LAYOUTS["qwerty"], self.stats)
        self.assertGreater(
            dvorak["home_row_share"], qwerty["home_row_share"] + 0.2
        )

    def test_finger_load_and_hands_sum_to_one(self):
        result = breakdown(NAMED_LAYOUTS["colemak"], self.stats)
        self.assertAlmostEqual(sum(result["finger_load"].values()), 1.0)
        self.assertAlmostEqual(sum(result["hand_share"].values()), 1.0)
        row_total = (
            result["home_row_share"]
            + result["top_row_share"]
            + result["bottom_row_share"]
        )
        self.assertAlmostEqual(row_total, 1.0)


class DeltaScorerTests(unittest.TestCase):
    def test_delta_matches_full_rescore(self):
        """The optimizer's speedup must not drift from the model."""
        stats = prose_stats()
        rng = random.Random(1234)
        layout = NAMED_LAYOUTS["qwerty"]
        for _ in range(200):
            char_a, char_b = rng.sample(LETTERS, 2)
            scorer = _DeltaScorer(layout, stats)
            delta = scorer.swap_delta(char_a, char_b)
            expected = score(layout.swapped(char_a, char_b), stats) - score(
                layout, stats
            )
            self.assertAlmostEqual(delta, expected, places=9)
            layout = layout.swapped(char_a, char_b)


class OptimizeTests(unittest.TestCase):
    def setUp(self):
        self.stats = prose_stats()

    def test_deterministic_for_seed(self):
        first = optimize(NAMED_LAYOUTS["qwerty"], self.stats,
                         seed=3, iterations=4000)
        second = optimize(NAMED_LAYOUTS["qwerty"], self.stats,
                          seed=3, iterations=4000)
        self.assertEqual(first.layout, second.layout)
        self.assertEqual(first.score, second.score)

    def test_improves_on_start_and_beats_colemak(self):
        result = optimize(NAMED_LAYOUTS["qwerty"], self.stats,
                          seed=7, iterations=30000, pinned="zxcv")
        self.assertLess(result.score, result.start_score)
        self.assertLess(
            result.score, score(NAMED_LAYOUTS["colemak"], self.stats)
        )

    def test_pinned_letters_do_not_move(self):
        result = optimize(NAMED_LAYOUTS["qwerty"], self.stats,
                          seed=5, iterations=8000, pinned="zxcv")
        qwerty = NAMED_LAYOUTS["qwerty"]
        for char in "zxcv":
            self.assertEqual(
                result.layout.position_of[char], qwerty.position_of[char]
            )

    def test_result_is_certified_local_optimum(self):
        result = optimize(NAMED_LAYOUTS["qwerty"], self.stats,
                          seed=11, iterations=8000, pinned="zxcv")
        movable = [c for c in LETTERS if c not in "zxcv"]
        for i, char_a in enumerate(movable):
            for char_b in movable[i + 1:]:
                swapped = result.layout.swapped(char_a, char_b)
                self.assertGreaterEqual(
                    score(swapped, self.stats), result.score - 1e-9,
                    "swap %s/%s improves on the polished layout"
                    % (char_a, char_b),
                )

    def test_punctuation_stays_put(self):
        result = optimize(NAMED_LAYOUTS["qwerty"], self.stats,
                          seed=2, iterations=4000)
        for char in ";,./":
            self.assertEqual(
                result.layout.position_of[char],
                NAMED_LAYOUTS["qwerty"].position_of[char],
            )

    def test_bad_pin_rejected(self):
        with self.assertRaises(ValueError):
            optimize(NAMED_LAYOUTS["qwerty"], self.stats, pinned="z1")

    def test_negative_iterations_rejected(self):
        with self.assertRaises(ValueError):
            optimize(NAMED_LAYOUTS["qwerty"], self.stats, iterations=-5)


class CliTests(unittest.TestCase):
    def test_invalid_custom_layout_is_a_clean_error(self):
        with self.assertRaises(SystemExit):
            resolve_layout("qwertyuiop/asdfghjkl/zxcvbnm")

    def test_missing_corpus_is_a_clean_error(self):
        with self.assertRaises(SystemExit):
            load_stats(os.path.join(DATA, "no-such-corpus.txt"))


if __name__ == "__main__":
    unittest.main()
