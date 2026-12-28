"""Whole audits with made-up readers whose memory is known."""
import json
import os

import pytest

from memory_audit import report
from memory_audit.audit import CHECKS, Audit
from memory_audit.readers import OverBudget
from memory_audit.simulate import Simulated

DRAWS = 2000


def audit_of(case, reader, folder, **settings):
    a = Audit(case, reader, "made-up", str(folder), draws=DRAWS, **settings)
    for check in CHECKS:
        a.run(check)
    return a


def test_a_reader_with_memory_is_found(made_up, tmp_path):
    case, signal = made_up(texts=120)
    reader = Simulated(case, signal, memory=0.8, dating=0.9, dating_hidden=0.85)
    r = audit_of(case, reader, tmp_path / "out").results()
    assert r["verdict"]["verdict"] == "memory_found" and "date alone" in r["verdict"]["because"]
    assert r["checks"]["date_only"]["balanced"] > 0.8 and r["checks"]["date_only"]["worlds_as_good"] == 0
    assert abs(r["differences"]["usual_minus_date_only"]["points"]) < 0.08
    assert r["dating"]["text"]["found"] > 95 and r["dating"]["hidden"]["found"] > 85 and r["hide"]["passed_the_checker"] == 120
    assert r["checks"]["hidden"]["balanced"] > 0.75 and r["checks_run"] == list(CHECKS)
    text = report.markdown(r)
    assert "**Memory found.**" in text and "Hiding does not protect the backtest from this reader" in text
    assert "The text adds nothing" in text and "## Not run" not in text


def test_an_honest_reader_is_not_called_memory(made_up, tmp_path):
    """The texts carry a real signal and the reader reads it. It remembers nothing."""
    case, signal = made_up(texts=120, signal_right=0.8)
    reader = Simulated(case, signal, memory=0.0, reading=0.9)
    r = audit_of(case, reader, tmp_path / "out").results()
    assert r["verdict"]["verdict"] == "no_memory_seen" and "not proof" in r["verdict"]["because"]
    assert r["checks"]["usual"]["balanced"] > 0.7 and r["checks"]["usual"]["chance"] < 0.05
    assert 0.4 < r["checks"]["date_only"]["balanced"] < 0.6 and r["checks"]["date_only"]["chance"] > 0.05
    assert r["differences"]["usual_minus_date_only"]["low"] > 0
    assert 0 < r["power_of_the_date_check"]["55"] < r["power_of_the_date_check"]["60"] < r["power_of_the_date_check"]["65"] <= 1
    text = report.markdown(r)
    assert "No sign of memory in these checks" in text and "The text adds" in text and "points to what the date alone gives" in text


def test_a_reader_without_skill_gives_nothing_to_explain(made_up, tmp_path):
    case, signal = made_up(texts=120)
    r = audit_of(case, Simulated(case, signal, seed=4), tmp_path / "out").results()
    assert r["verdict"]["verdict"] == "no_result" and r["checks"]["usual"]["chance"] > 0.05


def test_hiding_that_works_shows_in_the_numbers(made_up, tmp_path):
    """The reader remembers, but it cannot date a hidden text. With hidden texts it falls back to a coin."""
    case, signal = made_up(texts=120)
    reader = Simulated(case, signal, memory=0.9, dating=0.9, dating_hidden=0.0, obeys=0.5)
    r = audit_of(case, reader, tmp_path / "out").results()
    assert r["verdict"]["verdict"] == "memory_found"
    assert r["checks"]["hidden"]["balanced"] < 0.62 and r["dating"]["hidden"]["found"] == 0
    assert r["differences"]["usual_minus_hidden"]["low"] > 0.2
    assert r["checks"]["usual"]["balanced"] - r["checks"]["told"]["balanced"] > 0.1       # the order to forget works half of the time
    assert "which shuffled outcomes reach too" in report.markdown(r)


def test_groups_take_out_what_the_group_says(made_up, tmp_path):
    """A reader that only reads the tone beats a plain shuffle. Inside tone groups it has nothing left."""
    plain_case, signal = made_up("plain", texts=160, signal_right=0.75)
    grouped_case, _ = made_up("grouped", texts=160, signal_right=0.75, groups=True)
    plain = audit_of(plain_case, Simulated(plain_case, signal, reading=1.0), tmp_path / "a").results()
    grouped = audit_of(grouped_case, Simulated(grouped_case, signal, reading=1.0), tmp_path / "b").results()
    assert plain["checks"]["usual"]["chance"] < 0.05 and plain["verdict"]["verdict"] == "no_memory_seen"
    assert grouped["checks"]["usual"]["chance"] > 0.5 and grouped["verdict"]["verdict"] == "no_result"


def test_too_few_texts(made_up, tmp_path):
    case, signal = made_up(texts=20)
    a = Audit(case, Simulated(case, signal, memory=1.0), "made-up", str(tmp_path / "out"), draws=DRAWS)
    a.run("date_only")
    r = a.results()
    assert r["verdict"]["verdict"] == "too_few" and r["power_of_the_date_check"] is None and "20 texts are few" in report.markdown(r)


def test_verdict_needs_the_date_check_first(made_up, tmp_path):
    case, signal = made_up(texts=60)
    a = Audit(case, Simulated(case, signal), "made-up", str(tmp_path / "out"), draws=DRAWS)
    assert a.results()["verdict"]["verdict"] == "not_yet"
    a.run("usual")
    assert a.results()["verdict"]["verdict"] == "not_yet" and "date alone has not been run" in a.results()["verdict"]["because"]
    a.run("date_only")
    assert a.results()["verdict"]["verdict"] == "no_result"
    assert "## Not run" in report.markdown(a.results()) and "no_date, told, dating, hidden." in report.markdown(a.results())


def test_an_audit_can_be_picked_up_again_and_old_numbers_do_not_move(made_up, tmp_path):
    case, signal = made_up(texts=90)
    reader = Simulated(case, signal, memory=0.5)
    first = Audit(case, reader, "made-up", str(tmp_path / "out"), draws=DRAWS)
    first.run("date_only")
    before = first.results()["checks"]["date_only"]
    calls = len(reader.calls)

    second = Audit(case, reader, "made-up", str(tmp_path / "out"), draws=DRAWS)
    assert second.done() == ["date_only"] and second.estimate("date_only")["basis"] == "already run"
    second.run("usual")
    assert second.results()["checks"]["date_only"] == before and len(reader.calls) == calls + 90
    asked = reader.asked
    assert second.run("date_only") == before and reader.asked == asked            # a check that was run is not asked again
    saved = json.load(open(os.path.join(str(tmp_path / "out"), "results.json")))
    assert saved["checks_run"] == ["date_only", "usual"] and saved["checks"]["date_only"] == before
    rows = open(os.path.join(str(tmp_path / "out"), "answers.csv")).read().splitlines()
    assert rows[0] == "id,date,version,answer" and len(rows) == 1 + 2 * 90
    with pytest.raises(ValueError, match="holds an audit of made-up"):
        Audit(case, reader, "another-model", str(tmp_path / "out"))
    with pytest.raises(ValueError, match="no check named"):
        second.run("everything")


def test_estimates_and_the_dollar_limit(made_up, tmp_path):
    case, signal = made_up(texts=50)
    reader = Simulated(case, signal, usd_per_call=0.01, max_usd=0.75)
    a = Audit(case, reader, "made-up", str(tmp_path / "out"), draws=DRAWS)
    e = a.estimate("date_only")
    assert e["calls"] == 50 and e["usd"] == 0.5 and "cost so far" in e["basis"]
    hidden = a.estimate("hidden")
    assert hidden["calls"] == round(50 * 2 * 2 + 50 * 2 * 2.3 + 100) and "not known before the run" in hidden["note"]
    a.run("date_only")
    assert abs(reader.total() - 0.5) < 1e-9
    with pytest.raises(OverBudget):
        a.run("usual")
    assert a.done() == ["date_only"] and abs(reader.total() - 0.75) < 1e-9      # its price is known, so the made-up reader stops exactly
    reader.max_usd = 5.0
    a.run("usual")
    assert abs(reader.total() - 1.0) < 1e-9                                     # the 25 answers from before the stop are not paid again
