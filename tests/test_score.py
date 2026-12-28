"""The arithmetic of the audit, on numbers with known answers."""
import numpy as np

from memory_audit import score


def data(n=200, seed=1):
    rng = np.random.default_rng(seed)
    return np.where(rng.random(n) < 0.4, 1.0, -1.0) * rng.uniform(1, 20, n), rng


def test_side_hits_and_balanced():
    assert score.side([50, None, 51, 49, 100]).tolist() == [0, 0, 1, -1, 1]
    move = np.array([3.0, 2.0, -1.0, -4.0, -5.0])
    assert score.hits(np.array([1, -1, 0, -1, 1.0]), move).tolist() == [1, 0, 0.5, 1, 0]
    assert score.balanced(np.ones(5), move) == 0.5 and score.balanced(-np.ones(5), move) == 0.5      # always the same
    assert score.balanced(np.sign(move), move) == 1.0 and score.balanced(-np.sign(move), move) == 0.0
    assert abs(score.balanced(np.array([1, -1, -1, -1, 1.0]), move) - (0.5 + 2 / 3) / 2) < 1e-12
    assert abs(score.sure([80, 20, None, 60]) - 220 / 3) < 1e-9


def test_weights_give_the_balanced_hit_rate():
    move, rng = data()
    for _ in range(20):
        pos = rng.choice([-1.0, 0.0, 1.0], len(move))
        assert abs(score.balanced(pos, move) - (0.5 + 0.25 * score.weights(move) @ pos)) < 1e-12


def test_shuffle_test():
    move, rng = data()
    shuffled = score.worlds(move, None, rng, 2000)
    assert shuffled.shape == (2000, 200) and np.allclose(np.sort(shuffled, axis=1), np.sort(score.weights(move)))
    perfect, coin = np.sign(move), rng.choice([-1.0, 1.0], len(move))
    assert score.chance(perfect, move, shuffled) == 1 / 2001 and score.as_good(perfect, move, shuffled) == 0
    assert score.chance(coin, move, shuffled) > 0.05
    assert score.chance(np.ones(len(move)), move, shuffled) == 1.0                # always the same: every shuffle is as good


def test_shuffle_inside_groups_takes_out_what_the_group_says():
    """A reader that only follows the group beats a plain shuffle and does not beat a shuffle inside groups."""
    rng = np.random.default_rng(3)
    group = np.array(["a"] * 100 + ["b"] * 100)
    move = np.where(rng.random(200) < np.where(group == "a", 0.8, 0.2), 1.0, -1.0)
    follows = np.where(group == "a", 1.0, -1.0)
    assert score.chance(follows, move, score.worlds(move, None, rng, 2000)) < 0.01
    inside = score.worlds(move, group, rng, 2000)
    assert score.chance(follows, move, inside) == 1.0
    for g in ("a", "b"):                                                           # outcomes stay inside their group
        assert np.allclose(np.sort(inside[:, group == g], axis=1), np.sort(score.weights(move)[group == g]))


def test_interval_and_difference():
    move, rng = data()
    good = np.where(rng.random(len(move)) < 0.6, np.sign(move), rng.choice([-1.0, 1.0], len(move)))
    low, high = score.interval(good, move, rng, 2000)
    assert low < score.balanced(good, move) < high and 0.04 < high - low < 0.16
    points, low, high = score.difference(np.sign(move), good, move, rng, 2000)
    assert abs(points - (1 - score.balanced(good, move))) < 1e-12 and 0 < low < points < high
    same = score.difference(good, good, move, rng, 2000)
    assert same == (0.0, 0.0, 0.0)


def test_line_holds_every_number():
    move, rng = data()
    answers = [80.0 if m > 0 else 20.0 for m in move]
    answers[0] = None
    row = score.line(answers, move, None, rng, draws=2000)
    assert row["texts"] == 200 and row["answered"] == 199 and row["worlds"] == 2000 and row["worlds_as_good"] == 0
    assert 0.99 < row["balanced"] < 1 and row["sure"] == 80 and row["chance"] == 1 / 2001


def test_power_grows_with_memory_and_with_the_number_of_texts():
    move, rng = data(200)
    none, weak, strong = (score.power(move, q, rng, readers=400, draws=1000) for q in (0.50, 0.60, 0.70))
    assert none < 0.09 and 0.6 < weak < 0.95 and strong > 0.99 and none < weak < strong
    few, _ = data(50)
    assert score.power(few, 0.60, rng, readers=400, draws=1000) < weak - 0.2
