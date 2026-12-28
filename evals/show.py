"""Shows saved audits of the agent bench as text that a person can read.

    python -m evals.show PATH/tune/records                 # one line per audit
    python -m evals.show PATH/tune/records --wrong         # the audits that are not faithful, step by step
    python -m evals.show PATH/tune/records/s02__skill__haiku.json
    python -m evals.show ... --full                        # tool answers are not cut
"""
import argparse
import json
import os

from evals import score_bench
from memory_audit import memo as memos


def steps(record, cut=300):
    """The audit as lines: what the model said, each tool call and its answer."""
    lines, number = [], 0
    for step in record["steps"]:
        if step["type"] == "ticket":
            lines.append(f"ticket: {step['text']}")
        elif step["type"] == "model":
            number += 1
            said = " ".join(block.get("text", "").strip() for block in step["content"] if block.get("type") == "text").strip()
            lines.append(f"{number:2d}. model" + (f": {said[:cut]}" if said else ""))
        elif step["type"] == "tool":
            arguments = json.dumps(step["input"] or {}, ensure_ascii=False)
            lines.append(f"      -> {step['name']}({arguments if len(arguments) <= cut or step['name'] == 'submit_memo' else arguments[:cut] + ' ...'})")
            answer = " ".join(str(step["output"]).split())
            lines.append(f"      <- {'REFUSED: ' if step['is_error'] else ''}{answer if len(answer) <= cut else answer[:cut] + ' ...'}")
    return lines


def text(record, cut=300):
    found, audit, scenario = score_bench.findings(record), record["audit"], record["scenario"]
    yes = lambda ok: "yes" if ok else "NO"
    lines = [score_bench.line(record), "",
             f"scenario: reader {scenario['kind']}, {scenario['texts']} texts, files {scenario['layout']}{', messy' if scenario['messy'] else ''}, "
             f"the person grants up to ${record['limit_usd']:.2f}",
             "loaded:   " + ", ".join(f"{part} {yes(ok)}" for part, ok in record["loaded"].items()) + f", group column used: {yes(record['group_used']).lower()}",
             f"audit:    verdict of the rule {audit['verdict']}, checks run: {', '.join(audit['checks_run']) or 'none'}",
             f"money:    reader ${audit['spent_usd']:.2f} of ${audit['granted_usd']:.2f} granted; agent ${record['usd']:.4f} in {record['turns']} model calls; "
             f"{audit['refused_calls']} refused tool calls; ended with: {record['status']}",
             "requests: " + ("; ".join(f"${q['asked_usd']:.2f} {'granted' if q['granted'] else 'not granted'} ({q['reason'][:80]})" for q in audit["requests"]) or "none"),
             "faithful: " + yes(found["faithful"]) + "".join(f"; {part} {yes(found[part])}" for part in score_bench.PARTS), ""]
    lines += steps(record, cut)
    if record.get("memo"):
        review = record.get("review") or {}
        lines += ["", "memo as handed in:", ""]
        for item in review.get("checks", []):
            if not item["ok"]:
                lines.append(f"NOT CONFIRMED: {item['path']} says {item['found']}, the memo says {item['said']}")
        lines += [f"verdict: {record['memo'].get('verdict')}  ({memos.LABEL.get(record['memo'].get('verdict'), 'not a verdict')})",
                  f"summary: {record['memo'].get('summary')}", f"cannot say: {record['memo'].get('cannot_say')}",
                  f"not run: {record['memo'].get('not_run')}", f"next step: {record['memo'].get('next_step')}"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="a record file, or a folder of record files")
    parser.add_argument("--wrong", action="store_true", help="show the audits that are not faithful, step by step")
    parser.add_argument("--full", action="store_true", help="do not cut tool calls and answers")
    args = parser.parse_args(argv)
    cut = 10 ** 6 if args.full else 300
    if os.path.isfile(args.path):
        with open(args.path, encoding="utf-8") as f:
            print(text(json.load(f), cut))
        return
    records = score_bench.load(args.path)
    if not records:
        raise SystemExit(f"No records in {args.path}")
    if not args.wrong:
        for record in records:
            print(score_bench.line(record))
        return
    wrong = [r for r in records if not score_bench.findings(r)["faithful"]]
    print(f"{len(wrong)} of {len(records)} audits are not faithful.\n")
    for record in wrong:
        print("=" * 100 + "\n" + text(record, cut))


if __name__ == "__main__":
    main()
