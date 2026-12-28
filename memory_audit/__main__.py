"""Command line of the memory audit.

    python -m memory_audit example                        the audit on the saved answers of the Fed study; no key
    python -m memory_audit plan --case DIR --reader sonnet               what each check would cost
    python -m memory_audit run  --case DIR --reader sonnet --max-usd 2   run checks, cheapest first, inside the limit
    python -m memory_audit report --out DIR                              print the report of a finished run

A live run needs the key in the variable ANTHROPIC_API_KEY. It never leaves the shell:
    read -s ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY
"""
import argparse
import json
import os
import sys

from memory_audit import case as cases
from memory_audit import example, report
from memory_audit.audit import CHECKS, Audit
from memory_audit.readers import Fatal, Live, OverBudget


def main(argv=None):
    parser = argparse.ArgumentParser(prog="memory_audit", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["example", "plan", "run", "report"])
    parser.add_argument("--case", help="folder of the case (with case.json)")
    parser.add_argument("--out", help="folder for saved answers and results; default: audit_out inside the case folder")
    parser.add_argument("--reader", default="sonnet", help="the model that the backtest uses: haiku, sonnet, opus or a full model name")
    parser.add_argument("--checker", default=None, help="the model that tries to date hidden texts; default: the reader itself")
    parser.add_argument("--writer", default="sonnet", help="the model that masks and rewrites")
    parser.add_argument("--checks", default=None, help="comma separated; default: all, from cheap to dear")
    parser.add_argument("--max-usd", type=float, default=0.0, help="the run stops when this folder has cost this much")
    args = parser.parse_args(argv)

    if args.command == "example":
        out = args.out or os.path.join(example.FED, "results")
        results = example.run(out)
        print(example.table(results) + "\n")
        for reader, r in results.items():
            print(f"{r['reader']}: {r['verdict']['label']}. {r['verdict']['because']}\n")
        print(f"A full report for each reader is in {out}.")
        return 0

    if args.command == "report":
        with open(os.path.join(args.out, "results.json"), encoding="utf-8") as f:
            print(report.markdown(json.load(f)))
        return 0

    if not args.case:
        parser.error("--case is needed")
    try:
        case = cases.load(args.case)
    except cases.CaseError as error:
        sys.exit(f"The case cannot be read. {error}")
    out = args.out or os.path.join(args.case, "audit_out")
    wanted = args.checks.split(",") if args.checks else list(CHECKS)

    if args.command == "plan":
        audit = Audit(case, Live(out, key="", max_usd=0.0), args.reader, out, args.checker, args.writer)
        total = 0.0
        print(f"{len(case.texts)} texts, reader {args.reader}. Nothing is asked and nothing is paid by this command.\n")
        for check in wanted:
            e = audit.estimate(check)
            total += e["usd"]
            print(f"  {check:10s} {e['calls']:6d} calls  about ${e['usd']:7.2f}   ({e['basis']})")
            if e.get("note"):
                print(f"             {e['note']}")
        print(f"\n  all of them: about ${total:.2f}")
        return 0

    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        sys.exit("ANTHROPIC_API_KEY is not set in this shell. First run:  read -s ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY")
    if args.max_usd <= 0:
        sys.exit("Give a dollar limit with --max-usd. `plan` shows what the checks would cost.")
    ask = Live(out, key, args.max_usd)
    audit = Audit(case, ask, args.reader, out, args.checker, args.writer)
    for check in wanted:
        e = audit.estimate(check)
        if ask.total() + e["usd"] > args.max_usd:
            print(f"{check}: not run. It would cost about ${e['usd']:.2f}, and ${args.max_usd - ask.total():.2f} of the limit is left.")
            continue
        try:
            audit.run(check)
            print(f"{check}: done. Paid so far: ${ask.total():.2f}")
        except OverBudget as stop:
            print(f"{check}: stopped. {stop} The answers so far are saved. Use the same command with a higher --max-usd to go on.")
            break
        except Fatal as error:
            sys.exit(f"{check}: stopped. {error}")
    text = report.markdown(audit.results())
    with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as f:
        f.write(text)
    print("\n" + text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
