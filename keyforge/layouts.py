"""Keyboard geometry and named layouts.

The board is the 30-key alphanumeric block of a standard keyboard:
three rows of ten keys. Every layout is a permutation of the same 30
characters (26 letters plus ; , . /), so layouts are directly
comparable and the optimizer can treat a layout as an assignment of
characters to positions.

Positions are indexed 0..29, left to right, top row first:

    0  1  2  3  4  5  6  7  8  9     top row
    10 11 12 13 14 15 16 17 18 19    home row
    20 21 22 23 24 25 26 27 28 29    bottom row

Finger assignment follows touch typing. Columns 4 and 5 are the inner
index-finger reaches (G and H on QWERTY).
"""

ROWS = 3
COLS = 10
POSITIONS = ROWS * COLS

CHARSET = "abcdefghijklmnopqrstuvwxyz;,./"
LETTERS = "abcdefghijklmnopqrstuvwxyz"
PUNCTUATION = ";,./"

# Column -> (hand, finger). Fingers are named per hand so that, for
# example, the left index and right index are distinct fingers.
FINGER_BY_COL = (
    ("left", "left pinky"),
    ("left", "left ring"),
    ("left", "left middle"),
    ("left", "left index"),
    ("left", "left index"),
    ("right", "right index"),
    ("right", "right index"),
    ("right", "right middle"),
    ("right", "right ring"),
    ("right", "right pinky"),
)

FINGERS = (
    "left pinky",
    "left ring",
    "left middle",
    "left index",
    "right index",
    "right middle",
    "right ring",
    "right pinky",
)


def row_of(position):
    return position // COLS


def col_of(position):
    return position % COLS


def hand_of(position):
    return FINGER_BY_COL[col_of(position)][0]


def finger_of(position):
    return FINGER_BY_COL[col_of(position)][1]


class Layout:
    """An assignment of the 30 charset characters to board positions."""

    __slots__ = ("name", "chars", "position_of")

    def __init__(self, name, rows):
        if isinstance(rows, str):
            rows = rows.split("/")
        rows = tuple(rows)
        if len(rows) != ROWS or any(len(r) != COLS for r in rows):
            raise ValueError(
                "a layout is 3 rows of 10 characters, got %r" % (rows,)
            )
        chars = "".join(rows)
        if sorted(chars) != sorted(CHARSET):
            missing = sorted(set(CHARSET) - set(chars))
            extra = sorted(set(chars) - set(CHARSET))
            dupes = sorted({c for c in chars if chars.count(c) > 1})
            raise ValueError(
                "layout must be a permutation of %r (missing=%s extra=%s "
                "duplicated=%s)" % (CHARSET, missing, extra, dupes)
            )
        self.name = name
        self.chars = chars
        self.position_of = {c: i for i, c in enumerate(chars)}

    @property
    def rows(self):
        return tuple(
            self.chars[r * COLS:(r + 1) * COLS] for r in range(ROWS)
        )

    def char_at(self, position):
        return self.chars[position]

    def swapped(self, char_a, char_b, name=None):
        """Return a new layout with two characters exchanged."""
        chars = list(self.chars)
        pa, pb = self.position_of[char_a], self.position_of[char_b]
        chars[pa], chars[pb] = chars[pb], chars[pa]
        return Layout(name or self.name, _rows_of("".join(chars)))

    def grid(self):
        """Human readable three-row rendering, keys spaced apart."""
        return "\n".join(" ".join(row) for row in self.rows)

    def __eq__(self, other):
        return isinstance(other, Layout) and self.chars == other.chars

    def __hash__(self):
        return hash(self.chars)

    def __repr__(self):
        return "Layout(%r, %r)" % (self.name, "/".join(self.rows))


def _rows_of(chars):
    return tuple(chars[r * COLS:(r + 1) * COLS] for r in range(ROWS))


def layout_from_chars(name, chars):
    return Layout(name, _rows_of(chars))


# Named layouts. Dvorak puts an apostrophe where this board keeps the
# slash, so the apostrophe is written as / to keep one shared charset;
# every letter sits exactly where Dvorak puts it.
NAMED_LAYOUTS = {
    "qwerty": Layout("qwerty", ("qwertyuiop", "asdfghjkl;", "zxcvbnm,./")),
    "dvorak": Layout("dvorak", ("/,.pyfgcrl", "aoeuidhtns", ";qjkxbmwvz")),
    "colemak": Layout("colemak", ("qwfpgjluy;", "arstdhneio", "zxcvbkm,./")),
    "colemak-dh": Layout(
        "colemak-dh", ("qwfpbjluy;", "arstgmneio", "zxcdvkh,./")
    ),
    "workman": Layout("workman", ("qdrwbjfup;", "ashtgyneoi", "zxmcvkl,./")),
}
