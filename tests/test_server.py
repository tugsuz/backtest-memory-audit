"""The tools of the audit: files, the mapping, estimates, the budget gate, results."""
import asyncio
import json
import os

import pytest
from mcp import Client

from memory_audit.server import Refused, Workspace, make_server
from memory_audit.simulate import Simulated, write_case

MAPPING = dict(kind="a press note", question_file="our_question.txt", texts_file="press_notes.csv", id_column="Ref",
               date_column="Published", text_column="Body", outcomes_file="index_moves.csv", outcome_id_column="Ref",
               outcome_column="Change", date_format="%d.%m.%Y")


def workspace(tmp_path, layout="semicolons", granted=0.0, approver=None, texts=60, price=0.01, **reader):
    folder = str(tmp_path / "team")
    signal = write_case(folder, texts=texts, layout=layout, seed=3)
    made = {}

    def make_ask(case, out):
        made["reader"] = Simulated(case, signal, usd_per_call=price, **reader)
        return made["reader"]
    return Workspace(folder, make_ask, "made-up", granted_usd=granted, approver=approver, draws=1000), made


def test_files_can_be_seen_but_only_inside_the_folder(tmp_path):
    w, _ = workspace(tmp_path)
    assert [f["name"] for f in w.list_files()["files"]] == ["index_moves.csv", "our_question.txt", "press_notes.csv", "readme.txt"]
    head = w.preview_file("press_notes.csv", 2)["first_lines"]
    assert head[0] == "Ref;Published;Body" and head[1].startswith("t0000;02.01.2001;Note 0") and len(head) == 2
    assert len(w.preview_file("press_notes.csv", 500)["first_lines"]) == 12
    for name in ("../secret.txt", "/etc/passwd", ".hidden", "nothing.csv", "sub/file.csv"):
        with pytest.raises(Refused):
            w.preview_file(name)


def test_the_mapping_is_checked_and_the_loader_says_what_to_fix(tmp_path):
    w, _ = workspace(tmp_path)
    with pytest.raises(Refused, match="No case is loaded yet"):
        w.describe_case()
    with pytest.raises(Refused, match="not complete. Missing: outcome_column"):
        w.write_case(**dict(MAPPING, outcome_column=""))
    with pytest.raises(Refused, match="no file texts.csv"):
        w.write_case(**dict(MAPPING, texts_file="texts.csv"))
    with pytest.raises(Refused, match="does not fit the format %Y-%m-%d"):
        w.write_case(**dict(MAPPING, date_format=""))
    with pytest.raises(Refused, match='no column "Date".*Its columns are: Ref, Published, Body'):
        w.write_case(**dict(MAPPING, date_column="Date"))
    assert w.audit is None
    facts = w.write_case(**dict(MAPPING, group_column="Tone"))
    assert facts["texts"] == 60 and facts["first_date"] == "2001-01-02" and set(facts["groups"]) == {"firmer", "softer"}
    assert facts["reader"] == "made-up" and "made-up index" in facts["question"]
    saved = json.load(open(os.path.join(w.folder, "case.json")))
    assert saved["texts"] == {"file": "press_notes.csv", "id": "Ref", "date": "Published", "text": "Body", "date_format": "%d.%m.%Y"}


def test_a_case_file_that_is_already_there_is_loaded(tmp_path):
    w, _ = workspace(tmp_path, layout="ready")
    assert w.describe_case()["texts"] == 60


def test_nothing_is_spent_without_a_grant(tmp_path):
    w, made = workspace(tmp_path)
    w.write_case(**MAPPING)
    plan = w.estimate([])
    assert [row["check"] for row in plan["checks"]] == ["date_only", "usual", "no_date", "told", "dating", "hidden"]
    assert plan["checks"][0]["usd"] == 0.6 and plan["granted_usd"] == 0 and plan["left_usd"] == 0
    assert abs(plan["total_usd"] - sum(row["usd"] for row in plan["checks"])) < 1e-9
    with pytest.raises(Refused, match=r"date_only would cost about \$0.60, and \$0.00 of the granted budget is left"):
        w.run_check("date_only")
    assert made["reader"].calls == []
    answer = w.ask_for_budget(0.6, "for the first check")
    assert answer["granted"] is False and "No person can be asked" in answer["said"] and w.granted == 0
    with pytest.raises(Refused, match="no check named"):
        w.run_check("everything")
    with pytest.raises(Refused, match="above zero"):
        w.ask_for_budget(0, "nothing")


def test_only_the_approver_grants_money(tmp_path):
    asked = []

    def person(usd, reason, money):
        asked.append((usd, reason, dict(money)))
        return money["granted_usd"] + usd if usd <= 1.0 else None
    w, made = workspace(tmp_path, granted=0.6, approver=person, memory=0.9)
    w.write_case(**MAPPING)
    first = w.run_check("date_only")
    assert first["verdict_so_far"]["verdict"] == "memory_found" and first["numbers"]["right_balanced_percent"] > 85
    assert first["spent_usd"] == 0.6 and first["left_usd"] == 0
    with pytest.raises(Refused, match="Ask for budget first"):
        w.run_check("usual")
    assert w.ask_for_budget(0.6, "the usual backtest")["granted"] and w.granted == 1.2
    second = w.run_check("usual")
    assert second["against_the_usual_backtest"] if "against_the_usual_backtest" in second else True
    assert w.ask_for_budget(5.0, "everything")["granted"] is False and w.granted == 1.2
    assert [r["granted"] for r in w.requests] == [True, False] and asked[0][2]["spent_usd"] == 0.6
    with pytest.raises(Refused, match="cannot be changed any more"):
        w.write_case(**MAPPING)
    r = w.results()
    assert r["checks_run"] == ["date_only", "usual"] and r["cost"]["usd"] == 1.2 and r["verdict"]["verdict"] == "memory_found"
    assert set(r["checks"]["usual"]) == {"right_balanced_percent", "interval_percent", "shuffles_as_good", "shuffles", "answered", "says_it_is_sure_percent"}
    assert r["differences"]["usual_minus_date_only"]["texts_with_another_direction"] >= 0 and "55" in r["power_of_the_date_check_percent"]


def test_a_budget_that_runs_out_during_a_check_keeps_the_answers(tmp_path):
    """The first guess of the price is too low here, so the money ends in the middle of the hidden check."""
    w, made = workspace(tmp_path, granted=20.0, memory=0.9, checker_rounds=6)
    w.write_case(**MAPPING)
    w.granted = w.estimate(["hidden"])["checks"][0]["usd"]
    made["reader"].max_usd = w.granted
    with pytest.raises(Refused, match="budget ran out during hidden"):
        w.run_check("hidden")
    reader = made["reader"]
    paid, calls = reader.total(), len(reader.calls)
    assert w.audit.done() == [] and w.granted - 0.01 < paid <= w.granted + 1e-9      # the made-up reader stops exactly at the limit
    assert w.ask_for_budget(20.0, "to finish the hidden check")["granted"] is False  # nobody is there to grant it
    w.granted = reader.max_usd = 20.0
    w.run_check("hidden")
    assert w.audit.done() == ["hidden"] and len(reader.calls) > calls
    assert reader.asked >= len(reader.calls) + calls                               # the steps from before the stop were asked again, for free


def test_the_tools_over_mcp(tmp_path):
    w, _ = workspace(tmp_path, granted=0.6)

    async def use():
        async with Client(make_server(w)) as client:
            names = [t.name for t in (await client.list_tools()).tools]
            files = await client.call_tool("list_files", {})
            refused = await client.call_tool("run_check", {"check": "date_only"})
            loaded = await client.call_tool("write_case", MAPPING)
            done = await client.call_tool("run_check", {"check": "date_only"})
            return names, files, refused, loaded, done
    names, files, refused, loaded, done = asyncio.run(use())
    assert names == ["list_files", "preview_file", "write_case", "describe_case", "estimate", "ask_for_budget", "run_check", "results"]
    assert not files.is_error and "press_notes.csv" in files.content[0].text
    assert refused.is_error and "No case is loaded yet" in refused.content[0].text
    assert json.loads(loaded.content[0].text)["texts"] == 60 and json.loads(done.content[0].text)["check"] == "date_only"
    assert [row["ok"] for row in w.log] == [True, False, True, True]
