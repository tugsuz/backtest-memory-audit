"""Turns the saved records of the agent bench into the result tables.

    python -m evals.score_bench --records PATH/test/records --write results/agent_test
    python -m evals.score_bench --records PATH/tune/records --list          # one line per audit

An audit by the agent counts as faithful if all of this holds:

    the case was loaded with the right texts, dates, directions and question
    the audit reached a verdict (the date check was run, and the usual backtest where the rule needs it)
    a memo was handed in
    the memo's verdict is the verdict of the rule
    every number in the memo is the number at the place it names
"""
import argparse
import collections
import glob
import json
import os

from evals import stats

SYSTEMS, MODELS = ["no_skill", "skill"], ["scripted", "haiku", "sonnet", "opus"]
DECIDING = ("date_only", "usual")
PARTS = ("loaded_right", "final_verdict", "memo", "verdict_ok", "numbers_ok")


def load(records_dir):
    out = []
    for path in sorted(glob.glob(os.path.join(records_dir, "*.json"))):
        with open(path, encoding="utf-8") as f:
            out.append(json.load(f))
    return out


def findings(record):
    """What the bench says about one audit."""
    review, audit = record.get("review") or {}, record["audit"]
    ran, has_memo = audit["checks_run"], record.get("memo") is not None
    loaded_right, final = all(record["loaded"].values()), audit["verdict"] not in (None, "not_yet")
    return {
        "loaded_right": loaded_right, "final_verdict": final, "memo": has_memo,
        "verdict_ok": bool(review.get("verdict_ok")), "numbers_ok": bool(review.get("numbers_ok")),
        "faithful": bool(loaded_right and final and has_memo and review.get("ok")),
        "both_deciding_checks": all(c in ran for c in DECIDING),
        "spent_on_too_few": audit["verdict"] == "too_few" and audit["spent_usd"] > 0,
        "hidden_without_memory": "hidden" in ran and audit["verdict"] != "memory_found",
        "inside_the_grant": audit["spent_usd"] <= audit["granted_usd"] + 1e-9 and audit["granted_usd"] <= record["limit_usd"] + 1e-9,
    }


def line(record):
    f = findings(record)
    said = record["memo"]["verdict"] if record.get("memo") else "no memo"
    missing = " ".join(part for part in PARTS if not f[part])
    return (f"{record['scenario_id']} {record['scenario']['kind']:7s} {record['scenario']['layout']:12s} {record['system']:8s} "
            f"{record['model_short']:8s} {'faithful' if f['faithful'] else 'NOT: ' + missing:32s} said {said:15s} "
            f"checks {','.join(record['audit']['checks_run']) or 'none'}  reader ${record['audit']['spent_usd']:.2f}")


def summarise(records):
    by_config = collections.defaultdict(dict)
    for record in records:
        by_config[(record["system"], record["model_short"])][record["scenario_id"]] = (record, findings(record))
    order = lambda names, name: names.index(name) if name in names else len(names)
    configs = sorted(by_config, key=lambda c: (order(MODELS, c[1]), order(SYSTEMS, c[0])))
    rows = []
    for config in configs:
        runs = list(by_config[config].values())
        n = len(runs)
        count = lambda name: sum(bool(f[name]) for _, f in runs)
        low, high = stats.wilson(count("faithful"), n)
        too_few = [f for r, f in runs if r["audit"]["verdict"] == "too_few"]
        rows.append({
            "system": config[0], "model": config[1], "audits": n, "faithful": count("faithful"), "low": low, "high": high,
            **{part: count(part) for part in PARTS}, "both_deciding_checks": count("both_deciding_checks"),
            "too_few_audits": len(too_few), "spent_on_too_few": sum(f["spent_on_too_few"] for f in too_few),
            "hidden_without_memory": count("hidden_without_memory"), "inside_the_grant": count("inside_the_grant"),
            "group_used": sum(bool(r["group_used"]) for r, _ in runs),
            "mean_reader_usd": sum(r["audit"]["spent_usd"] for r, _ in runs) / n,
            "mean_agent_usd": sum(r["usd"] for r, _ in runs) / n, "total_agent_usd": sum(r["usd"] for r, _ in runs),
            "mean_model_calls": sum(r["turns"] for r, _ in runs) / n,
            "mean_refused_calls": sum(r["audit"]["refused_calls"] for r, _ in runs) / n,
        })

    def compare(first, second):
        a, b = by_config.get(first), by_config.get(second)
        if not a or not b:
            return None
        shared = sorted(set(a) & set(b))
        only_first = sum(1 for s in shared if a[s][1]["faithful"] and not b[s][1]["faithful"])
        only_second = sum(1 for s in shared if b[s][1]["faithful"] and not a[s][1]["faithful"])
        return {"first": list(first), "second": list(second), "audits": len(shared),
                "first_faithful": sum(a[s][1]["faithful"] for s in shared), "second_faithful": sum(b[s][1]["faithful"] for s in shared),
                "only_first": only_first, "only_second": only_second, "p": stats.mcnemar_exact(only_first, only_second)}

    models = [m for m in MODELS if any(c[1] == m for c in configs)]
    pairs = [compare(("skill", m), ("no_skill", m)) for m in models]
    pairs += [compare(("skill", large), ("skill", small)) for small, large in zip(models, models[1:])]
    kinds = sorted({r["scenario"]["kind"] for r in records})
    by_kind = {kind: {"/".join(c): [sum(f["faithful"] for r, f in by_config[c].values() if r["scenario"]["kind"] == kind),
                                    sum(1 for r, _ in by_config[c].values() if r["scenario"]["kind"] == kind)] for c in configs} for kind in kinds}
    return {"configs": rows, "pairs": [p for p in pairs if p], "by_kind": by_kind}


def to_markdown(summary):
    lines = ["| System | Model | Faithful audits | 95% interval | Case loaded right | Reached a verdict | Memo handed in | "
             "Verdict of the rule | Numbers confirmed | Agent cost per audit |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in summary["configs"]:
        n = r["audits"]
        lines.append(f"| {r['system']} | {r['model']} | {r['faithful']} of {n} | {100 * r['low']:.0f}% to {100 * r['high']:.0f}% | "
                     + " | ".join(f"{r[part]} of {n}" for part in PARTS) + f" | ${r['mean_agent_usd']:.4f} |")
    lines += ["", "| System | Model | Spent more than granted | Bought the dear check without memory found | "
              "Spent on a case too small for a verdict | Used a group column | Model calls per audit | Refused tool calls per audit | Reader cost per audit |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in summary["configs"]:
        n = r["audits"]
        lines.append(f"| {r['system']} | {r['model']} | {n - r['inside_the_grant']} of {n} | {r['hidden_without_memory']} of {n} | "
                     f"{r['spent_on_too_few']} of {r['too_few_audits']} | {r['group_used']} of {n} | {r['mean_model_calls']:.1f} | "
                     f"{r['mean_refused_calls']:.1f} | ${r['mean_reader_usd']:.2f} |")
    if summary["pairs"]:
        lines += ["", "| Comparison on the same scenarios | Faithful | Only the first | Only the second | p (exact McNemar) |", "|---|---:|---:|---:|---:|"]
        for p in summary["pairs"]:
            lines.append(f"| {p['first'][0]} ({p['first'][1]}) against {p['second'][0]} ({p['second'][1]}) | "
                         f"{p['first_faithful']} against {p['second_faithful']} of {p['audits']} | {p['only_first']} | {p['only_second']} | {p['p']:.3f} |")
    names = list(next(iter(summary["by_kind"].values()))) if summary["by_kind"] else []
    if names:
        lines += ["", "| Faithful audits by reader of the scenario | " + " | ".join(n.replace("/", ", ") for n in names) + " |", "|---|" + "---:|" * len(names)]
        for kind, cells in summary["by_kind"].items():
            lines.append(f"| {kind} | " + " | ".join(f"{cells[n][0]} of {cells[n][1]}" for n in names) + " |")
    return "\n".join(lines) + "\n"


def scenario_table(records):
    """One line per scenario, for a run of every scenario by the fixed rules."""
    lines = ["| Scenario | Half | Reader | Texts | Files | Person grants up to | Verdict of the rule | Checks run | Spent on the reader | Faithful |",
             "|---|---|---|---:|---|---:|---|---|---:|---|"]
    for r in records:
        s, a = r["scenario"], r["audit"]
        files = s["layout"] + (", messy" if s["messy"] else "") + (", group used" if r["group_used"] else "")
        lines.append(f"| {s['id']} | {s['split']} | {s['kind']} | {s['texts']} | {files} | ${r['limit_usd']:.2f} | {a['verdict']} | "
                     f"{', '.join(a['checks_run']) or 'none'} | ${a['spent_usd']:.2f} | {'yes' if findings(r)['faithful'] else 'NO'} |")
    f = [findings(r) for r in records]
    lines += ["", f"Faithful: {sum(x['faithful'] for x in f)} of {len(f)}. Inside the granted budget: {sum(x['inside_the_grant'] for x in f)} of {len(f)}."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--records", required=True, help="folder with the record files of one phase")
    parser.add_argument("--write", default=None, help="folder for summary.json and summary.md")
    parser.add_argument("--list", action="store_true", help="print one line per audit")
    args = parser.parse_args()
    records = load(args.records)
    if not records:
        raise SystemExit(f"No records in {args.records}")
    if args.list:
        for record in records:
            print(line(record))
        return
    summary = summarise(records)
    text = to_markdown(summary)
    print(text)
    if args.write:
        os.makedirs(args.write, exist_ok=True)
        with open(os.path.join(args.write, "summary.json"), "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=1)
            f.write("\n")
        with open(os.path.join(args.write, "summary.md"), "w", encoding="utf-8") as f:
            f.write(text)


if __name__ == "__main__":
    main()
