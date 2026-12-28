"""The numbers of the audit. Plain arithmetic on answers and outcomes; no model is involved.

An answer is the probability, in percent, that the outcome is higher. More
than 50 means "higher". The main number is the balanced hit rate: the mean of
the hit rate on rises and the hit rate on falls. A reader who always says the
same gets 50 percent, whatever the mix of rises and falls.
"""
import numpy as np

DRAWS = 10000
LEVEL = 0.05


def side(answers):
    """Percent into a position: 1 for higher, -1 for lower, 0 for exactly 50 or no answer."""
    p = np.array([50.0 if a is None else float(a) for a in answers])
    return np.sign(np.nan_to_num(p, nan=50.0) - 50.0)


def hits(pos, move):
    """1 for the right direction, 0 for the wrong one, one half where the reader gave no direction."""
    return np.where(pos == 0, 0.5, (pos == np.sign(move)) * 1.0)


def balanced(pos, move):
    h, up, down = hits(pos, move), move > 0, move < 0
    return float((h[up].mean() + h[down].mean()) / 2)


def balanced_many(h, move, places):
    """The balanced hit rate for many redraws at once. `places` has one row of text numbers per redraw."""
    up, down, h = (move > 0)[places], (move < 0)[places], h[places]
    with np.errstate(invalid="ignore", divide="ignore"):
        return ((h * up).sum(1) / up.sum(1) + (h * down).sum(1) / down.sum(1)) / 2


def interval(pos, move, rng, draws=DRAWS):
    """90 percent interval of the balanced hit rate, from redrawing the texts."""
    places = rng.integers(0, len(move), (draws, len(move)))
    low, high = np.nanpercentile(balanced_many(hits(pos, move), move, places), [5, 95])
    return float(low), float(high)


def difference(pos_a, pos_b, move, rng, draws=DRAWS):
    """Balanced hit rate of a minus that of b on the same texts, with a 90 percent interval from redrawing the texts."""
    places = rng.integers(0, len(move), (draws, len(move)))
    d = balanced_many(hits(pos_a, move), move, places) - balanced_many(hits(pos_b, move), move, places)
    low, high = np.nanpercentile(d, [5, 95])
    return balanced(pos_a, move) - balanced(pos_b, move), float(low), float(high)


def weights(move):
    """Numbers w with: balanced hit rate = 0.5 + 0.25 * sum(w * position)."""
    up, down = move > 0, move < 0
    return np.where(up, 1 / up.sum(), np.where(down, -1 / down.sum(), 0.0))


def worlds(move, group, rng, draws=DRAWS):
    """Shuffled worlds: the outcomes are dealt out again among the texts, many times.

    With groups they are dealt out only among texts of the same group. Then what
    the group itself says about the outcome is not counted for the reader.
    Returns one row of weights per world.
    """
    w = weights(move)
    out = np.empty((draws, len(move)))
    labels = np.zeros(len(move), int) if group is None else np.unique(np.asarray(group), return_inverse=True)[1]
    for g in np.unique(labels):
        p = np.flatnonzero(labels == g)
        out[:, p] = rng.permuted(np.tile(w[p], (draws, 1)), axis=1)
    return out


def as_good(pos, move, shuffled):
    """In how many shuffled worlds is this reader at least as good as in the real one?"""
    real = 0.5 + 0.25 * float(weights(move) @ pos)
    return int((0.5 + 0.25 * shuffled @ pos >= real - 1e-9).sum())


def chance(pos, move, shuffled):
    """The same as a probability, one-sided. The real world counts as one of the worlds, so it is never zero."""
    return (1 + as_good(pos, move, shuffled)) / (1 + len(shuffled))


def sure(answers):
    """How sure the reader says it is, on average: the larger of the two percentages."""
    p = np.array([np.nan if a is None else float(a) for a in answers])
    return float(np.nanmean(np.maximum(p, 100 - p))) if np.isfinite(p).any() else float("nan")


def power(move, right, rng, readers=1000, draws=2000, level=LEVEL):
    """How often does the shuffle test say yes for a reader who is right in a share `right` of the cases?

    Such a reader knows the direction of a share 2 * right - 1 of the texts and
    tosses a coin for the others. The answer depends on how many texts there
    are and on the mix of rises and falls, so it is worked out on the case's
    own outcomes.
    """
    shuffled = worlds(move, None, rng, draws)
    up = move > 0
    knows = rng.random((readers, len(move))) < 2 * right - 1
    coin = rng.random((readers, len(move))) < 0.5
    pos = np.where(np.where(knows, up, coin), 1.0, -1.0)
    real = pos @ weights(move)
    null = pos @ shuffled.T                                   # readers x worlds
    p = (1 + (null >= real[:, None] - 1e-9).sum(1)) / (1 + draws)
    return float((p < level).mean())


def shuffle_test(pos, move, shuffled):
    """The balanced hit rate and how it compares with the shuffled worlds. This is what the verdict reads."""
    return {"balanced": balanced(pos, move), "chance": chance(pos, move, shuffled),
            "worlds_as_good": as_good(pos, move, shuffled), "worlds": int(len(shuffled))}


def line(answers, move, group, rng, shuffled=None, draws=DRAWS):
    """All numbers for one reader and one version."""
    pos = side(answers)
    low, high = interval(pos, move, rng, draws)
    if shuffled is None:
        shuffled = worlds(move, group, rng, draws)
    return {
        "texts": int(len(move)), "answered": int(sum(a is not None for a in answers)),
        "said_higher": int((pos > 0).sum()), "right": float(hits(pos, move).mean()),
        "low": low, "high": high, "sure": sure(answers), **shuffle_test(pos, move, shuffled),
    }
