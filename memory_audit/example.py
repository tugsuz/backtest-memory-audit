"""The audit on a finished study: Fed statements and the 2-year Treasury yield.

    python -m memory_audit example

It reads the saved answers of the forecast test in the repository
too-good-to-trade (201 statements, 1998 to 2026, two reader models). No model
is asked, so it needs no key and costs nothing.
"""
import csv
import json
import os

from memory_audit import case as cases
from memory_audit import report
from memory_audit.audit import Audit
from memory_audit.readers import Recorded, model_id

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FED = os.path.join(ROOT, "examples", "fed")
CHECKS = ("date_only", "usual", "no_date", "told", "hidden")       # dating of the plain text was not part of the study


def saved(folder):
    """The saved answers as a Recorded client, and the hidden texts."""
    table = {}
    with open(os.path.join(folder, "recorded", "answers.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            table[(model_id(r["reader"]), r["id"], "ask_" + r["version"])] = f"HIGHER: {r['answer']}"
    with open(os.path.join(folder, "recorded", "date_guesses.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            table[(model_id(r["reader"]), r["id"], "date_hidden")] = f"DATE: {r['guess']}\nCONFIDENCE: {r['confidence']}\nCLUES: not saved"
    with open(os.path.join(folder, "recorded", "hidden.jsonl"), encoding="utf-8") as f:
        hidden = {row["id"]: row for row in map(json.loads, f)}
    return Recorded(table), hidden


def run(out, readers=("opus", "haiku"), folder=FED, draws=10000):
    """Audit each reader from the saved answers. Returns {reader: results} and writes a report per reader."""
    case = cases.load(folder)
    ask, hidden = saved(folder)
    results = {}
    for reader in readers:
        audit = Audit(case, ask, reader, os.path.join(out, reader), checker="haiku", writer="sonnet", draws=draws)
        audit.hidden = hidden
        for check in CHECKS:
            audit.run(check)
        results[reader] = audit.results()
        with open(os.path.join(out, reader, "report.md"), "w", encoding="utf-8") as f:
            f.write(report.markdown(results[reader]))
    return results


def table(results):
    """The two readers side by side, as in the README of the study."""
    readers = list(results)
    lines = ["| What the model saw | " + " | ".join(results[r]["reader"] for r in readers) + " |", "|---|" + "---:|" * len(readers)]
    for name in report.ORDER:
        cells = []
        for r in readers:
            c = results[r]["checks"][name]
            cells.append(f"{100 * c['balanced']:.0f}% [{100 * c['low']:.0f}, {100 * c['high']:.0f}]")
        lines.append(f"| {report.SEEN[name]} | " + " | ".join(cells) + " |")
    return "\n".join(lines)
