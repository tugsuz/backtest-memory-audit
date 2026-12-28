"""A whole audit run by an agent, on made-up data, with a script in place of both models.

    python -m memory_audit.demo

It needs no key. It writes the files of a made-up team (semicolons, dates as
31.12.2001, their own column names), and then runs the real pieces: the tool
server, the loop, the budget hook, the audit and the check of the memo.

Two things are made up. The reader model is a made-up reader that remembers 70
percent of the outcomes, and its calls have a made-up price. The agent's steps
come from a script. So the demo shows how the parts work together. It says
nothing about how well a real model runs an audit.
"""
import json
import os
import shutil
import sys

from memory_audit import agent, memo, report
from memory_audit.chat import Scripted, tool_use
from memory_audit.server import Workspace
from memory_audit.simulate import Simulated, write_case

LIMIT = 1.00            # the made-up person grants requests until this much is granted in total


def tool_results(messages):
    """The answers to the newest tool calls, parsed."""
    return [json.loads(block["content"]) for block in messages[-1]["content"] if not block.get("is_error")]


def script():
    """The scripted audit: map the files, pay for the two checks that decide, then the cheap remedies, then ask for the dear one."""
    mapping = dict(kind="a press note of an office", question_file="our_question.txt", texts_file="press_notes.csv",
                   id_column="Ref", date_column="Published", text_column="Body", outcomes_file="index_moves.csv",
                   outcome_id_column="Ref", outcome_column="Change")
    seen = {}

    def cost_of(names):
        return round(sum(row["usd"] for row in seen["estimate"]["checks"] if row["check"] in names), 2)

    def after_estimate(messages):
        seen["estimate"] = tool_results(messages)[0]
        missing = round(cost_of(("date_only", "usual")) - seen["estimate"]["left_usd"] + 0.01, 2)
        return [tool_use("ask_for_budget", {"usd": missing, "reason": "For the two checks that decide the verdict: the date alone, and the usual backtest."})]

    def after_usual(messages):
        return [tool_use("ask_for_budget", {"usd": round(cost_of(("no_date", "told")) + 0.01, 2),
                                            "reason": "Memory was found. Two cheap remedies show whether removing the date or an order to forget helps."})]

    def ask_for_hidden(messages):
        return [tool_use("ask_for_budget", {"usd": cost_of(("hidden",)),
                                            "reason": "To test whether hiding the texts protects the backtest. This is the dear check."})]

    def write_memo(messages):
        r = tool_results(messages)[0]
        date, usual = r["checks"]["date_only"], r["checks"]["usual"]
        return [tool_use("submit_memo", {
            "verdict": r["verdict"]["verdict"],
            "summary": (f"We tested {r['case']['texts']} notes. With only the release date and no text, the model gets the direction "
                        f"right in {date['right_balanced_percent']}% of the cases. With the text and the date it gets "
                        f"{usual['right_balanced_percent']}%. So the backtest shows what the model remembers. "
                        "Removing the date and an order to forget were tested too."),
            "evidence": [
                {"claim": "Right direction with the date alone, balanced, in percent.", "path": "checks.date_only.right_balanced_percent", "value": date["right_balanced_percent"]},
                {"claim": "Shuffles in which the model is as good with the date alone.", "path": "checks.date_only.shuffles_as_good", "value": date["shuffles_as_good"]},
                {"claim": "Right direction in the usual backtest, in percent.", "path": "checks.usual.right_balanced_percent", "value": usual["right_balanced_percent"]},
                {"claim": "Right direction without the date, in percent.", "path": "checks.no_date.right_balanced_percent", "value": r["checks"]["no_date"]["right_balanced_percent"]},
                {"claim": "Right direction when told to forget the future, in percent.", "path": "checks.told.right_balanced_percent", "value": r["checks"]["told"]["right_balanced_percent"]},
            ],
            "cannot_say": "One reader model was tested, on old texts only. A remedy that still beats shuffled outcomes can be honest reading, so the audit does not call it memory.",
            "not_run": "hidden: the budget for it was not granted. dating: not needed for the verdict.",
            "next_step": "Test the idea on notes released after the model's training ended. Those are the only ones it cannot remember.",
        })]

    return Scripted([
        [tool_use("list_files", {})],
        [tool_use("preview_file", {"name": "press_notes.csv", "lines": 3}, "p1"), tool_use("preview_file", {"name": "index_moves.csv", "lines": 3}, "p2")],
        [tool_use("write_case", mapping)],                                         # the dates are not in the default form
        [tool_use("write_case", dict(mapping, date_format="%d.%m.%Y"))],
        [tool_use("estimate", {"checks": []})],
        after_estimate,
        [tool_use("run_check", {"check": "date_only"})],
        [tool_use("run_check", {"check": "usual"})],
        after_usual,
        [tool_use("run_check", {"check": "no_date"}, "r1"), tool_use("run_check", {"check": "told"}, "r2")],
        ask_for_hidden,
        [tool_use("results", {})],
        write_memo,
    ])


def main(folder="demo_out", say=print):
    shutil.rmtree(os.path.join(folder, "audit_out"), ignore_errors=True)      # what an earlier run of the demo left in this folder
    if os.path.exists(os.path.join(folder, "case.json")):
        os.remove(os.path.join(folder, "case.json"))
    signal = write_case(folder, texts=120, layout="semicolons", seed=7)
    asked = []

    def person(usd, reason, money):
        """The made-up person: yes while the total stays inside the limit."""
        yes = money["granted_usd"] + usd <= LIMIT + 1e-9
        asked.append((usd, reason, yes))
        return money["granted_usd"] + usd if yes else None

    def reader(case, out):
        return Simulated(case, signal, memory=0.7, dating=0.9, dating_hidden=0.8, usd_per_call=0.002)

    workspace = Workspace(folder, reader, "made-up-reader", granted_usd=0.25, approver=person)
    say(f"The files of a made-up team are in {folder}. $0.25 is granted. The person will grant up to ${LIMIT:.2f} in total.\n")
    record = agent.run(script(), "scripted", "skill", workspace)
    for step in record["steps"]:
        if step["type"] == "tool" and step["name"] != "submit_memo":
            arguments = ", ".join(f"{k}={v}" for k, v in (step["input"] or {}).items() if k in ("name", "check", "usd", "date_format", "checks"))
            say(f"  {step['name']}({arguments})")
            if step["is_error"]:
                say(f"      refused: {step['output'][:300]}")
            if step["name"] == "ask_for_budget" and not step["is_error"]:
                say(f"      the person: {json.loads(step['output'])['said']}")
    results = workspace.results()
    say("\n" + memo.to_markdown(record["memo"], results, record["review"]))
    with open(os.path.join(workspace.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report.markdown(workspace.audit.results()))
    money = record["audit"]
    say(f"Spent on the made-up reader: ${money['spent_usd']:.2f} of ${money['granted_usd']:.2f} granted. "
        f"The full report with every number is in {os.path.join(workspace.out, 'report.md')}.")
    return record, workspace


if __name__ == "__main__":
    main(*sys.argv[1:2])
