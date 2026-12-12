"""The typing effort model.

A layout is scored by the expected effort of typing the corpus on it.
The score has two parts, both computed exactly (no sampling):

1. Base effort. Each position has a cost from its row and finger:
   home row is cheapest, the top row costs more (reach up), the bottom
   row costs most (curl under), weaker fingers cost more than strong
   ones, and the inner index columns pay a lateral-stretch surcharge.
   Weighted by unigram frequency.

2. Bigram effort. Consecutive keystrokes interact:
   - same finger, different key: the finger must lift, move, and land
     again, the single most expensive pattern in touch typing.
   - row jump: same hand travelling between top and bottom row.
   - hand alternation: a bonus, because the other hand can prepare
     while one hand types.
   - inward roll: same hand, fingers landing in sequence toward the
     center of the board, feels fast and gets a bonus; the outward
     direction pays a small penalty.
   Weighted by bigram frequency.

The weights are in the spirit of published effort models (Carpalx,
the Colemak Mod-DH analysis) but are deliberately simple and exposed
as one dataclass so anyone can argue with them and re-run. Lower is
better. A score near 1.0 means the average keystroke costs about one
home-row index-finger press.
"""

from dataclasses import dataclass

from .layouts import (
    COLS,
    FINGERS,
    col_of,
    finger_of,
    hand_of,
    row_of,
)

ROW_BASE = (1.55, 1.0, 1.85)  # top, home, bottom
FINGER_FACTOR = {
    "index": 1.0,
    "middle": 1.05,
    "ring": 1.16,
    "pinky": 1.38,
}
INNER_STRETCH = 0.28  # columns 4 and 5, the G/H reaches


def position_effort(position):
    row, col = row_of(position), col_of(position)
    finger = finger_of(position).split()[1]
    effort = ROW_BASE[row] * FINGER_FACTOR[finger]
    if col in (4, 5):
        effort += INNER_STRETCH
    return effort


POSITION_EFFORT = tuple(position_effort(p) for p in range(30))


@dataclass(frozen=True)
class EffortModel:
    same_finger: float = 2.4
    row_jump: float = 1.3
    hand_alternation: float = -0.35
    inward_roll: float = -0.28
    outward_roll: float = 0.16


DEFAULT_MODEL = EffortModel()


def bigram_penalty(pos_a, pos_b, model=DEFAULT_MODEL):
    """Effort adjustment for typing the key at pos_b right after pos_a."""
    if pos_a == pos_b:
        return 0.0  # a repeated key is one finger bouncing, nearly free
    if finger_of(pos_a) == finger_of(pos_b):
        penalty = model.same_finger
        if abs(row_of(pos_a) - row_of(pos_b)) == 2:
            penalty += model.row_jump
        return penalty
    if hand_of(pos_a) != hand_of(pos_b):
        return model.hand_alternation
    penalty = 0.0
    if abs(row_of(pos_a) - row_of(pos_b)) == 2:
        penalty += model.row_jump
    # Inward means toward the center columns: left hand moves right,
    # right hand moves left.
    if hand_of(pos_a) == "left":
        inward = col_of(pos_b) > col_of(pos_a)
    else:
        inward = col_of(pos_b) < col_of(pos_a)
    penalty += model.inward_roll if inward else model.outward_roll
    return penalty


# Precomputed 30x30 table: the optimizer's inner loop is table lookups.
BIGRAM_PENALTY = tuple(
    tuple(bigram_penalty(a, b) for b in range(30)) for a in range(30)
)


def score(layout, stats, model=DEFAULT_MODEL):
    """Total expected effort per keystroke. Lower is better."""
    return breakdown(layout, stats, model)["total"]


def breakdown(layout, stats, model=DEFAULT_MODEL):
    """Score split into its named components, plus usage metrics."""
    pos = layout.position_of
    base = sum(
        freq * POSITION_EFFORT[pos[char]]
        for char, freq in stats.unigrams.items()
    )
    components = {
        "base": base,
        "same_finger": 0.0,
        "row_jump": 0.0,
        "hand_alternation": 0.0,
        "rolls": 0.0,
    }
    if model is DEFAULT_MODEL:
        penalty_table = BIGRAM_PENALTY
    else:
        penalty_table = tuple(
            tuple(bigram_penalty(a, b, model) for b in range(30))
            for a in range(30)
        )
    same_finger_share = 0.0
    alternation_share = 0.0
    for (a, b), freq in stats.bigrams.items():
        pa, pb = pos[a], pos[b]
        components[_component_of(pa, pb)] += freq * penalty_table[pa][pb]
        if pa != pb and finger_of(pa) == finger_of(pb):
            same_finger_share += freq
        if hand_of(pa) != hand_of(pb):
            alternation_share += freq
    total = sum(components.values())

    row_share = [0.0, 0.0, 0.0]
    finger_load = {f: 0.0 for f in FINGERS}
    hand_share = {"left": 0.0, "right": 0.0}
    for char, freq in stats.unigrams.items():
        p = pos[char]
        row_share[row_of(p)] += freq
        finger_load[finger_of(p)] += freq
        hand_share[hand_of(p)] += freq

    return {
        "total": total,
        "components": components,
        "home_row_share": row_share[1],
        "top_row_share": row_share[0],
        "bottom_row_share": row_share[2],
        "same_finger_bigram_share": same_finger_share,
        "hand_alternation_share": alternation_share,
        "finger_load": finger_load,
        "hand_share": hand_share,
    }


def _component_of(pos_a, pos_b):
    if pos_a == pos_b:
        return "rolls"  # zero penalty, bucket is irrelevant
    if finger_of(pos_a) == finger_of(pos_b):
        return "same_finger"
    if hand_of(pos_a) != hand_of(pos_b):
        return "hand_alternation"
    if abs(row_of(pos_a) - row_of(pos_b)) == 2:
        return "row_jump"
    return "rolls"
