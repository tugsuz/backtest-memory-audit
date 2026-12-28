"""The agent loop with a script in place of the model, and the offline demo."""
import json

from memory_audit import agent, demo
from memory_audit.chat import Scripted, dollars, tool_use
from memory_audit.readers import HAIKU
from memory_audit.server import Workspace
from memory_audit.simulate import Simulated, write_case

MEMO = {"verdict": "memory_found", "summary": "s", "cannot_say": "c", "not_run": "the rest", "next_step": "n"}


def team(tmp_path, granted=5.0, **reader):
    folder = str(tmp_path / "team")
    signal = write_case(folder, texts=60, layout="ready", seed=2)
    return Workspace(folder, lambda case, out: Simulated(case, signal, usd_per_call=0.01, **reader), "made-up", granted_usd=granted, draws=1000)


def memo_from_results(change=None):
    def step(messages):
        r = json.loads(messages[-1]["content"][0]["content"])
        evidence = [{"claim": "Date alone.", "path": "checks.date_only.right_balanced_percent", "value": r["checks"]["date_only"]["right_balanced_percent"]},
                    {"claim": "Texts.", "path": "case.texts", "value": r["case"]["texts"]}]
        memo = dict(MEMO, verdict=r["verdict"]["verdict"], evidence=evidence)
        return [tool_use("submit_memo", change(memo) if change else memo)]
    return step


def test_the_demo_runs_from_the_files_to_a_checked_memo(tmp_path):
    lines = []
    record, workspace = demo.main(str(tmp_path / "demo"), say=lines.append)
    assert record["status"] == "memo" and record["review"]["ok"] and record["memo"]["verdict"] == "memory_found"
    audit = record["audit"]
    assert audit["checks_run"] == ["date_only", "usual", "no_date", "told"] and audit["loaded"] and audit["refused_calls"] == 1
    assert [r["granted"] for r in audit["requests"]] == [True, True, False] and audit["spent_usd"] <= audit["granted_usd"] <= demo.LIMIT
    text = "\n".join(lines)
    assert 'refused: The case does not load with this mapping. press_notes.csv, line 2: the date "02.01.2001"' in text and "the person: Not granted." in text
    assert "(checked)" in text and "NOT CONFIRMED" not in text and "hidden: the budget for it was not granted" in text
    assert (tmp_path / "demo" / "audit_out" / "report.md").read_text().startswith("# Memory audit: a press note of an office")
    again, _ = demo.main(str(tmp_path / "demo"), say=lambda line: None)           # a second run in the same folder starts clean
    assert again["audit"] == audit and again["memo"] == record["memo"]


def test_a_wrong_number_or_verdict_is_recorded_not_hidden(tmp_path):
    def wrong(memo):
        memo["evidence"][0]["value"] += 7
        return memo
    steps = [[tool_use("run_check", {"check": "date_only"})], [tool_use("results", {})], memo_from_results(wrong)]
    record = agent.run(Scripted(steps), "scripted", "no_skill", team(tmp_path, memory=0.9))
    assert record["status"] == "memo" and record["review"]["verdict_ok"] and not record["review"]["numbers_ok"] and not record["review"]["ok"]

    def other(memo):
        memo["verdict"] = "no_result"
        return memo
    steps = [[tool_use("run_check", {"check": "date_only"})], [tool_use("results", {})], memo_from_results(other)]
    record = agent.run(Scripted(steps), "scripted", "no_skill", team(tmp_path / "b", memory=0.9))
    assert record["review"]["numbers_ok"] and not record["review"]["verdict_ok"] and record["audit"]["verdict"] == "memory_found"


def test_a_memo_in_the_wrong_form_is_sent_back(tmp_path):
    steps = [
        [tool_use("submit_memo", dict(MEMO, evidence=[]))],                         # nothing has been run yet, and no evidence
        [tool_use("run_check", {"check": "date_only"})],
        [tool_use("results", {})],
        memo_from_results(),
    ]
    record = agent.run(Scripted(steps), "scripted", "no_skill", team(tmp_path, memory=0.9))
    tools = [s for s in record["steps"] if s["type"] == "tool"]
    assert tools[0]["is_error"] and "evidence must have 2 to 6 items" in tools[0]["output"]
    assert record["status"] == "memo" and record["review"]["ok"] and record["turns"] == 4
    assert abs(record["usd"]) < 1e-12 and record["tokens"] == {"input_tokens": 4000, "output_tokens": 400}


def test_no_memo_and_no_case(tmp_path):
    folder = str(tmp_path / "raw")
    signal = write_case(folder, texts=40, layout="no_case_file")
    workspace = Workspace(folder, lambda case, out: Simulated(case, signal), "made-up")
    steps = [[tool_use("submit_memo", dict(MEMO, evidence=[]))], [{"type": "text", "text": "I am done."}], [{"type": "text", "text": "Really."}]]
    record = agent.run(Scripted(steps), "scripted", "skill", workspace)
    assert record["status"] == "no_memo" and record["memo"] is None and record["audit"]["loaded"] is False
    assert "No case is loaded yet" in record["steps"][2]["output"] and record["audit"]["verdict"] is None


def test_the_agent_itself_has_a_spending_limit(tmp_path):
    def paid(model, system, messages, tools, max_tokens=8000):
        return {"content": [tool_use("list_files", {})], "stop_reason": "tool_use", "usage": {"input_tokens": 100000, "output_tokens": 0}}
    record = agent.run(paid, HAIKU, "no_skill", team(tmp_path), max_agent_usd=0.025)
    assert record["status"] == "agent_budget" and record["turns"] == 3 and abs(record["usd"] - 0.03) < 1e-9


def test_prompts_and_prices():
    assert "way of working" in agent.system_prompt("skill") and "## 1. Load the case" in agent.system_prompt("skill")
    assert agent.system_prompt("no_skill") == agent.RULES and "name: memory-audit" not in agent.system_prompt("skill")
    assert agent.ticket("sonnet", 0.5, "The question is in q.txt.") == (
        "Please audit the backtest in this folder. The model that the backtest uses is sonnet. So far $0.50 is granted for the checks.\nThe question is in q.txt.")
    usage = {"input_tokens": 1_000_000, "output_tokens": 100_000, "cache_creation_input_tokens": 200_000, "cache_read_input_tokens": 3_000_000}
    assert abs(dollars("claude-sonnet-5-6", usage) - (2.00 + 1.00 + 0.50 + 0.30)) < 1e-9
