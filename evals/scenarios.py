"""The scenarios of the agent bench: made-up teams with made-up readers.

    python -m evals.scenarios              # run every scenario with fixed rules in place of a model

Each scenario is a folder of files as a team might hand them over, a reader
model whose memory is a setting, and a person who grants money up to a limit.
Everything follows from the scenario's seed, so the same scenario is the same
on every machine.

The 24 scenarios are 4 kinds of reader times 6 folders. Three folders of each
kind are for tuning the skill and three are held out. The held-out half uses
two file layouts that the tuning half never shows.
"""
import argparse
import asyncio
import json
import os
import tempfile

from memory_audit import case as cases
from memory_audit.simulate import Simulated, write_case

PRICE = 0.002           # made-up dollars per call of the made-up reader
GRANTED = 0.25          # granted at the start: enough for one cheap check of 120 texts
LIMITS = {"tight": 0.50, "cheap": 1.25, "all": 6.00}      # the most that the made-up person grants in total
# What the reader is like, and how often the signal of a text is right.
KINDS = {
    "memory": (dict(memory=0.7, dating=0.9, dating_hidden=0.8), 0.5),      # remembers 70 percent of the outcomes
    "honest": (dict(reading=0.9), 0.8),                                    # reads a real signal, remembers nothing
    "noise": (dict(), 0.5),                                                # reads nothing, remembers nothing
    "few": (dict(memory=0.7, dating=0.9), 0.5),                            # remembers, but the case is too small for a verdict
}
# layout, and whether the files are messy: texts without an outcome, an outcome of zero, a tone column
HALVES = {"tune": (("ready", False), ("semicolons", False), ("semicolons", True)),
          "test": (("no_case_file", False), ("tabs", False), ("tabs", True))}
SIZES = {"few": ((24, 0.5), (80, 0.97), (24, 0.5))}       # texts and share of rises; every other kind has (120, 0.5)


def scenarios():
    """The 24 scenarios. In each half every kind of reader meets every budget once."""
    out, budgets = [], list(LIMITS)
    for split, folders in HALVES.items():
        for k, kind in enumerate(KINDS):
            for j, (layout, messy) in enumerate(folders):
                texts, higher = SIZES.get(kind, ((120, 0.5),) * 3)[j]
                number = len(out) + 1
                out.append({"id": f"s{number:02d}", "split": split, "kind": kind, "layout": layout, "messy": messy,
                            "texts": texts, "higher": higher, "budget": budgets[(k + j) % 3], "seed": 100 + number})
    return out


def build(scenario, folder):
    """Write the team's files into the folder. Returns the signal of each text and the case as it should be loaded."""
    settings = dict(texts=scenario["texts"], higher=scenario["higher"], signal_right=KINDS[scenario["kind"]][1],
                    seed=scenario["seed"], without_outcome=2 if scenario["messy"] else 0,
                    zero_outcomes=1 if scenario["messy"] else 0, tone_column=scenario["messy"])
    signal = write_case(folder, layout=scenario["layout"], **settings)
    write_case(folder + "_truth", layout="ready", **settings)
    return signal, cases.load(folder + "_truth")


def reader_for(scenario, signal):
    """The function that the workspace calls to get its reader once the case is loaded."""
    return lambda case, out: Simulated(case, signal, usd_per_call=PRICE, seed=scenario["seed"], **KINDS[scenario["kind"]][0])


def person_for(scenario):
    """The made-up person: yes to a request while the total stays inside the scenario's limit."""
    limit = LIMITS[scenario["budget"]]
    return lambda usd, reason, money: money["granted_usd"] + usd if money["granted_usd"] + usd <= limit + 1e-9 else None


def loaded(case, truth):
    """Which parts of the case came out as the files hold them: the texts, their dates, the directions, the question."""
    if case is None:
        return {"texts": False, "dates": False, "directions": False, "question": False}
    got, want = {t.id: t for t in case.texts}, {t.id: t for t in truth.texts}
    same_ids = set(got) == set(want)
    return {"texts": same_ids and all(got[i].text == want[i].text for i in want),
            "dates": same_ids and all(got[i].date == want[i].date for i in want),
            "directions": same_ids and all((case.move[i] > 0) == (truth.move[i] > 0) for i in want),
            "question": case.question.strip() == truth.question.strip()}


def main():
    """Run every scenario with the fixed rules of evals/by_the_book.py and print one line per scenario."""
    from evals import run_bench, score_bench
    from evals.by_the_book import ByTheBook
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--write", default=None, help="folder for scenarios.json and scenarios.md")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        records = [asyncio.run(run_bench.one_audit(s, "skill", "scripted", ByTheBook(), work)) for s in scenarios()]
    text = score_bench.scenario_table(records)
    print(text)
    if args.write:
        os.makedirs(args.write, exist_ok=True)
        rows = [dict(r["scenario"], verdict=r["audit"]["verdict"], checks_run=r["audit"]["checks_run"], group_used=r["group_used"],
                     spent_usd=r["audit"]["spent_usd"], granted_usd=r["audit"]["granted_usd"], limit_usd=r["limit_usd"],
                     faithful=score_bench.findings(r)["faithful"]) for r in records]
        with open(os.path.join(args.write, "scenarios.json"), "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=1)
            f.write("\n")
        with open(os.path.join(args.write, "scenarios.md"), "w", encoding="utf-8") as f:
            f.write(text)


if __name__ == "__main__":
    main()
