"""Command line interface.

    python3 -m keyforge compare
    python3 -m keyforge analyze colemak
    python3 -m keyforge optimize --seed 7 --pin zxcv
    python3 -m keyforge heatmap qwerty

Every command accepts --corpus PATH to score against your own text
instead of the bundled prose sample.
"""

import argparse
import os
import sys

from .corpus import CorpusStats
from .effort import breakdown, score
from .layouts import NAMED_LAYOUTS, Layout
from .optimize import optimize

_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
DEFAULT_CORPUS = os.path.join(_DATA_DIR, "prose.txt")

HEAT_GLYPHS = " .:-=+*#%@"


def load_stats(corpus_path):
    try:
        with open(corpus_path, encoding="utf-8") as handle:
            return CorpusStats(handle.read())
    except OSError as exc:
        raise SystemExit(
            "cannot read corpus %r: %s" % (corpus_path, exc.strerror or exc)
        )
    except (UnicodeDecodeError, ValueError) as exc:
        raise SystemExit("invalid corpus %r: %s" % (corpus_path, exc))


def resolve_layout(spec):
    if spec in NAMED_LAYOUTS:
        return NAMED_LAYOUTS[spec]
    if "/" in spec:
        try:
            return Layout("custom", spec.lower())
        except ValueError as exc:
            raise SystemExit("invalid layout %r: %s" % (spec, exc))
    raise SystemExit(
        "unknown layout %r; use one of %s or rows like "
        "'qwertyuiop/asdfghjkl;/zxcvbnm,./'"
        % (spec, ", ".join(sorted(NAMED_LAYOUTS)))
    )


def heatmap(layout, stats):
    """ASCII keyboard where glyph density is letter frequency."""
    peak = max(stats.unigrams.values())
    lines = []
    for row in layout.rows:
        cells = []
        for char in row:
            level = int(stats.unigrams[char] / peak * (len(HEAT_GLYPHS) - 1))
            cells.append("%s%s" % (char, HEAT_GLYPHS[level]))
        lines.append(" ".join(cells))
    return "\n".join(lines)


def _pct(value):
    return "%5.1f%%" % (value * 100)


def cmd_compare(args):
    stats = load_stats(args.corpus)
    rows = []
    for name, layout in NAMED_LAYOUTS.items():
        result = breakdown(layout, stats)
        rows.append((result["total"], name, result))
    rows.sort()
    baseline = dict((name, total) for total, name, _ in rows)["qwerty"]
    print("corpus: %s (%d chars, %d bigrams)"
          % (args.corpus, stats.total_chars, stats.total_bigrams))
    print("%-12s %7s %9s %9s %9s %9s"
          % ("layout", "effort", "vs qwerty", "home row", "same fgr", "altern."))
    for total, name, result in rows:
        print("%-12s %7.4f %+8.1f%% %9s %9s %9s" % (
            name,
            total,
            (total / baseline - 1) * 100,
            _pct(result["home_row_share"]),
            _pct(result["same_finger_bigram_share"]),
            _pct(result["hand_alternation_share"]),
        ))
    return 0


def cmd_analyze(args):
    stats = load_stats(args.corpus)
    layout = resolve_layout(args.layout)
    result = breakdown(layout, stats)
    print(layout.name)
    print(layout.grid())
    print()
    print("total effort per keystroke: %.4f" % result["total"])
    for name, value in result["components"].items():
        print("  %-18s %+.4f" % (name.replace("_", " "), value))
    print("home row share:       %s" % _pct(result["home_row_share"]))
    print("same finger bigrams:  %s" % _pct(result["same_finger_bigram_share"]))
    print("hand alternation:     %s" % _pct(result["hand_alternation_share"]))
    print("hand balance:         left %s, right %s"
          % (_pct(result["hand_share"]["left"]),
             _pct(result["hand_share"]["right"])))
    print("finger load:")
    for finger, load in result["finger_load"].items():
        bar = "#" * int(load * 200)
        print("  %-13s %s %s" % (finger, _pct(load), bar))
    print()
    print("frequency heatmap:")
    print(heatmap(layout, stats))
    return 0


def cmd_optimize(args):
    stats = load_stats(args.corpus)
    start = resolve_layout(args.start)
    try:
        result = optimize(
            start, stats, seed=args.seed, iterations=args.iterations,
            pinned=args.pin,
        )
    except ValueError as exc:
        raise SystemExit(str(exc))
    print("start: %s (effort %.4f), seed %d, %d iterations, pinned: %s"
          % (start.name, result.start_score, args.seed, args.iterations,
             args.pin or "none"))
    print()
    print(result.layout.grid())
    print()
    print("optimized effort: %.4f (%+.1f%% vs %s)"
          % (result.score,
             (result.score / result.start_score - 1) * 100, start.name))
    for name in ("qwerty", "colemak", "dvorak"):
        other = score(NAMED_LAYOUTS[name], stats)
        print("  vs %-8s %.4f (%+.1f%%)"
              % (name, other, (result.score / other - 1) * 100))
    print()
    print("frequency heatmap:")
    print(heatmap(result.layout, stats))
    print()
    print("layout string: %s" % "/".join(result.layout.rows))
    return 0


def cmd_heatmap(args):
    stats = load_stats(args.corpus)
    layout = resolve_layout(args.layout)
    print(layout.name)
    print(heatmap(layout, stats))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="keyforge",
        description="Keyboard layout effort analysis and optimization.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_corpus(p):
        p.add_argument("--corpus", default=DEFAULT_CORPUS,
                       help="text file to score against (default: bundled prose)")

    p = sub.add_parser("compare", help="score every named layout")
    add_corpus(p)
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("analyze", help="full breakdown for one layout")
    p.add_argument("layout", help="named layout or rows separated by /")
    add_corpus(p)
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("optimize", help="search for a better layout")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--iterations", type=int, default=60000)
    p.add_argument("--pin", default="",
                   help="letters that must not move, e.g. zxcv")
    p.add_argument("--start", default="qwerty",
                   help="layout to start the search from")
    add_corpus(p)
    p.set_defaults(func=cmd_optimize)

    p = sub.add_parser("heatmap", help="letter frequency heatmap")
    p.add_argument("layout")
    add_corpus(p)
    p.set_defaults(func=cmd_heatmap)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
