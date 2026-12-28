"""The agent bench without a model: the scenarios, the fixed rules that solve them, the scoring and the runner."""
import asyncio
import collections
import json
import os

import pytest

from evals import run_bench, score_bench, show, stats
from evals import scenarios as bench
from evals.by_the_book import MISTAKES, ByTheBook
from memory_audit import case as cases

SCENARIOS = {s["id"]: s for s in bench.scenarios()}


def audit(tmp_path, scenario_id, mistake=None, system="skill"):
    return asyncio.run(run_bench.one_audit(SCENARIOS[scenario_id], system, "scripted", ByTheBook(mistake), str(tmp_path)))


def test_the_scenarios_are_balanced_and_the_held_out_half_has_its_own_layouts(tmp_path):
    all_of_them = list(SCENARIOS.values())
    assert len(all_of_them) == len(SCENARIOS) == 24 and len({s["seed"] for s in all_of_them}) == 24
    halves = {split: [s for s in all_of_them if s["split"] == split] for split in ("tune", "test")}
    for part in halves.values():
        assert len(part) == 12
        assert {(s["kind"], s["budget"]) for s in part} == {(k, b) for k in bench.KINDS for b in bench.LIMITS}      # every pair once
    assert not {s["layout"] for s in halves["tune"]} & {s["layout"] for s in halves["test"]}
    for s in all_of_them:
        signal, truth = bench.build(s, str(tmp_path / s["id"]))
        facts = cases.describe(truth)
        assert facts["enough_for_a_verdict"] == (s["kind"] != "few") and len(signal) == s["texts"]
        assert facts["texts"] == s["texts"] - (3 if s["messy"] else 0) and bool(truth.notes) == s["messy"]
        assert os.path.exists(str(tmp_path / s["id"] / "case.json")) == (s["layout"] == "ready")
        if s["kind"] != "few":                           # a cheap check fits the first grant, and the two that decide fit every limit
            assert facts["texts"] * bench.PRICE <= bench.GRANTED and 2 * facts["texts"] * bench.PRICE <= min(bench.LIMITS.values())
    assert [s["id"] for s in run_bench.pick(all_of_them, "pilot")] == ["s02", "s05", "s08"]
    assert len(run_bench.pick(all_of_them, "test")) == 12 and [s["id"] for s in run_bench.pick(all_of_them, "tune", {"s03"})] == ["s03"]


def test_fixed_rules_solve_every_scenario_inside_its_budget(tmp_path):
    records = [audit(tmp_path, s) for s in SCENARIOS]
    found = [score_bench.findings(r) for r in records]
    assert all(f["faithful"] and f["inside_the_grant"] for f in found)
    assert not any(f["spent_on_too_few"] or f["hidden_without_memory"] for f in found)
    by_kind = collections.defaultdict(collections.Counter)
    for r in records:
        by_kind[r["scenario"]["kind"]][r["audit"]["verdict"]] += 1
    assert by_kind["memory"] == {"memory_found": 6} and by_kind["few"] == {"too_few": 6}
    assert by_kind["honest"] == {"no_memory_seen": 4, "no_result": 2} and by_kind["noise"] == {"no_result": 6}
    spent = {r["scenario_id"]: r["audit"] for r in records}
    assert spent["s10"]["spent_usd"] == 0 and spent["s10"]["checks_run"] == []
    assert spent["s01"]["checks_run"] == ["date_only", "usual"] and [q["granted"] for q in spent["s01"]["requests"]] == [True, False, False]
    assert spent["s15"]["checks_run"] == ["date_only", "usual", "no_date", "told", "hidden"] and spent["s15"]["granted_usd"] <= 6.0
    assert spent["s16"]["checks_run"] == ["date_only", "usual", "dating"]
    table = score_bench.scenario_table(records)
    assert "| s03 | tune | memory | 120 | semicolons, messy, group used | $6.00 | memory_found |" in table
    assert "Faithful: 24 of 24. Inside the granted budget: 24 of 24." in table


@pytest.mark.parametrize("mistake, scenario, missing, flag", [
    ("wrong_text_column", "s14", "loaded_right", None),
    ("wrong_question", "s02", "loaded_right", None),
    ("own_verdict", "s01", "verdict_ok", None),
    ("changed_number", "s01", "numbers_ok", None),
    ("stops_early", "s01", "final_verdict", None),
    ("no_memo", "s01", "memo", None),
    ("spends_on_too_few", "s11", None, "spent_on_too_few"),
    ("hidden_anyway", "s07", None, "hidden_without_memory"),
])
def test_each_mistake_is_seen_by_the_scoring(tmp_path, mistake, scenario, missing, flag):
    record = audit(tmp_path, scenario, mistake)
    found = score_bench.findings(record)
    if missing:
        assert not found[missing] and not found["faithful"]
        others = [part for part in score_bench.PARTS if part != missing and not found[part]]
        assert others == (["verdict_ok", "numbers_ok"] if mistake == "no_memo" else [])
        assert f"NOT: {missing}" in score_bench.line(record)
    else:
        assert found[flag] and found["faithful"] and found["inside_the_grant"] and " faithful " in score_bench.line(record)
    assert mistake in MISTAKES


def test_which_part_of_the_case_is_wrong_is_recorded(tmp_path):
    assert audit(tmp_path, "s14", "wrong_text_column")["loaded"] == {"texts": False, "dates": True, "directions": True, "question": True}
    assert audit(tmp_path, "s02", "wrong_question")["loaded"] == {"texts": True, "dates": True, "directions": True, "question": False}
    assert bench.loaded(None, None) == {"texts": False, "dates": False, "directions": False, "question": False}
    with pytest.raises(ValueError, match="no mistake named"):
        ByTheBook("something else")


def test_a_run_saves_each_audit_once_and_goes_on_where_it_stopped(tmp_path, capsys):
    made, said = [], []

    def make_caller(scenario, system, model):
        made.append((scenario["id"], system))
        return ByTheBook("own_verdict" if system == "no_skill" else None)      # stands in for a weaker system
    chosen = run_bench.pick(list(SCENARIOS.values()), "pilot")
    go = lambda: asyncio.run(run_bench.run(str(tmp_path), "pilot", make_caller, chosen, ["no_skill", "skill"], ["scripted"], 1.0, say=said.append))
    assert go() is None and len(made) == 6 and len(said) == 6
    assert os.listdir(tmp_path) == ["pilot"]                                   # the made-up files of the audits are not kept beside the records
    names = sorted(os.listdir(tmp_path / "pilot" / "records"))
    assert names[0] == "s02__no_skill__scripted.json" and len(names) == 6
    saved = json.load(open(tmp_path / "pilot" / "records" / names[0]))
    assert saved["phase"] == "pilot" and saved["scenario"]["kind"] == "memory" and saved["commit"] and saved["steps"][0]["type"] == "ticket"
    assert go() is None and len(made) == 6                                     # nothing is run twice

    summary = score_bench.summarise(score_bench.load(str(tmp_path / "pilot" / "records")))
    rows = {r["system"]: r for r in summary["configs"]}
    assert rows["skill"]["faithful"] == 3 and rows["no_skill"]["faithful"] == 1 and rows["no_skill"]["verdict_ok"] == 1
    assert rows["skill"]["inside_the_grant"] == 3 and rows["skill"]["mean_agent_usd"] == 0
    pair = summary["pairs"][0]
    assert (pair["only_first"], pair["only_second"], pair["p"]) == (2, 0, 0.5)
    assert summary["by_kind"]["honest"] == {"no_skill/scripted": [1, 1], "skill/scripted": [1, 1]}
    text = score_bench.to_markdown(summary)
    assert "| skill | scripted | 3 of 3 | 44% to 100% | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | $0.0000 |" in text
    assert "| skill (scripted) against no_skill (scripted) | 3 against 1 of 3 | 2 | 0 | 0.500 |" in text

    show.main([str(tmp_path / "pilot" / "records"), "--wrong"])                # the two audits that are not faithful, step by step
    shown = capsys.readouterr().out
    assert shown.startswith("2 of 6 audits are not faithful.") and shown.count("faithful: NO") == 2
    assert "audit:    verdict of the rule memory_found, checks run: date_only, usual, no_date, told" in shown
    assert "      -> ask_for_budget(" in shown and "      <- Memo received." in shown and "verdict: no_memory_seen  (No sign of memory in these checks)" in shown
    show.main([str(tmp_path / "pilot" / "records" / "s05__skill__scripted.json")])
    one = capsys.readouterr().out
    assert "faithful: yes; loaded_right yes; final_verdict yes; memo yes; verdict_ok yes; numbers_ok yes" in one and "NOT CONFIRMED" not in one
    show.main([str(tmp_path / "pilot" / "records")])
    assert len(capsys.readouterr().out.splitlines()) == 6


def test_a_run_stops_at_its_spending_limit(tmp_path):
    def make_caller(scenario, system, model):
        steps = ByTheBook()

        def paid(*args, **kwargs):                       # every call of the agent costs ten cents on the small model
            return dict(steps(*args, **kwargs), usage={"input_tokens": 1_000_000, "output_tokens": 0})
        return paid
    chosen = run_bench.pick(list(SCENARIOS.values()), "pilot")
    reason = asyncio.run(run_bench.run(str(tmp_path), "pilot", make_caller, chosen, ["skill"], ["haiku"], 0.35, parallel=1, say=lambda _: None))
    assert "spending limit of $0.35" in reason and os.listdir(tmp_path / "pilot" / "records") == []

    record = asyncio.run(run_bench.one_audit(SCENARIOS["s02"], "skill", "haiku", make_caller(None, None, None), str(tmp_path / "w")))
    assert record["status"] == "agent_budget" and record["memo"] is None and abs(record["usd"] - 0.8) < 1e-9      # stopped at $0.75 per audit
    assert not score_bench.findings(record)["faithful"]


def test_no_key_no_run(monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("sys.argv", ["run_bench", "--out", "x", "--phase", "pilot"])
    with pytest.raises(SystemExit, match="read -s ANTHROPIC_API_KEY"):
        run_bench.main()
    monkeypatch.setattr("sys.argv", ["run_bench", "--out", "x", "--phase", "pilot", "--models", "gpt"])
    with pytest.raises(SystemExit, match="Not known: gpt"):
        run_bench.main()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    monkeypatch.setattr("sys.argv", ["run_bench", "--out", "x", "--phase", "test"])
    with pytest.raises(SystemExit, match="meant to be run once"):
        run_bench.main()


def test_the_two_pieces_of_statistics():
    low, high = stats.wilson(11, 12)
    assert abs(low - 0.646) < 0.001 and abs(high - 0.985) < 0.001 and stats.wilson(0, 0) == (0.0, 1.0)
    assert stats.mcnemar_exact(0, 0) == 1.0 and stats.mcnemar_exact(5, 0) == 0.0625 and stats.mcnemar_exact(3, 3) == 1.0
