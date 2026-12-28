"""The study of the audit's own error rates, on a small run, and two checks of what it rests on."""
from math import comb

import numpy as np

from evals import error_rates
from memory_audit import ask, score, simulate


def test_small_run_has_the_expected_shape():
    readers = [error_rates.READERS[0], error_rates.READERS[1], error_rates.READERS[5]]
    result = error_rates.run(audits=150, draws=500, sizes=(60, 200), readers=readers)
    rows = {(r["reader"], r["texts"]): r for r in result["rows"]}
    assert len(rows) == 6 and all(abs(r["memory_found"] + r["no_memory_seen"] + r["no_result"] - 1) < 1e-9 for r in rows.values())
    nothing, honest, strong = (name for name, *_ in readers)
    assert rows[(nothing, 200)]["memory_found"] < 0.12 and rows[(nothing, 200)]["no_result"] > 0.8        # few false alarms
    assert rows[(honest, 200)]["memory_found"] < 0.12 and rows[(honest, 200)]["no_memory_seen"] > 0.85     # reading is not called memory
    assert rows[(strong, 60)]["memory_found"] > 0.95 and rows[(strong, 200)]["memory_found"] == 1.0       # strong memory is found
    text = error_rates.markdown(result)
    assert text.count("\n| ") == 6 and "150 made-up audits per row" in text


def test_shuffle_test_agrees_with_the_exact_formula():
    """With answers that are all higher or lower, the shuffle test is a hypergeometric test. Its chance can be written down."""
    rng = np.random.default_rng(5)
    move = np.where(rng.random(120) < 0.4, 1.0, -1.0)
    n, ups = len(move), int((move > 0).sum())
    for right_on_rises, wrong_on_falls in ((0.60, 0.42), (0.70, 0.40)):          # a reader near a coin, and a better one
        pos = np.where(rng.random(n) < np.where(move > 0, right_on_rises, wrong_on_falls), 1.0, -1.0)
        calls = int((pos > 0).sum())
        hit = int(((pos > 0) & (move > 0)).sum())                                # higher calls that fall on a rise
        exact = sum(comb(ups, x) * comb(n - ups, calls - x) for x in range(hit, min(ups, calls) + 1)) / comb(n, calls)
        by_shuffling = score.chance(pos, move, score.worlds(move, None, rng, 40000))
        assert 0 < exact < 1 and abs(by_shuffling - exact) < 4 * (exact * (1 - exact) / 40000) ** 0.5 + 1e-4


def test_the_quick_reader_behaves_like_the_slow_one(made_up):
    """`positions` (arrays) and `Simulated` (one call per text) must describe the same reader."""
    case, signal = made_up(texts=3000, signal_right=0.75, days_apart=3)
    higher = np.array([m > 0 for m in case.moves()])
    sig = np.array([signal[t.id] for t in case.texts])
    slow = simulate.Simulated(case, signal, memory=0.3, reading=0.6)
    said = {stage: np.array([ask.percent(slow("m", t.id, stage, 0, "", "")) > 50 for t in case.texts]) for stage in ("ask_date_only", "ask_usual")}
    date, usual = simulate.positions(higher, sig, 0.3, 0.6, np.random.default_rng(1))
    for stage, quick, expected in (("ask_date_only", date > 0, 0.65), ("ask_usual", usual > 0, 0.3 + 0.7 * (0.6 * 0.75 + 0.4 * 0.5))):
        assert abs((said[stage] == higher).mean() - expected) < 0.03 and abs((quick == higher).mean() - expected) < 0.03
