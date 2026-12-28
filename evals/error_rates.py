"""How often is the audit itself wrong?

    python -m evals.error_rates          # about half a minute, no key, no model

An audit can be wrong in two ways. It can find memory where there is none, and
it can miss memory that is there. With a real model nobody knows the truth, so
this script uses made-up readers whose memory is a setting. For each kind of
reader it draws many made-up cases, runs the two checks that decide the
verdict (the date alone, and the usual backtest) and counts the verdicts.

The made-up reader remembers the outcome of a share of the texts. For the
others it reads the signal of the text, if it can read, or tosses a coin. A
reader that remembers a share m is right in (1 + m) / 2 of the cases from the
date alone.
"""
import argparse
import json
import os

import numpy as np

from memory_audit import score, simulate, verdict
from memory_audit.case import MIN_SIDE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = (50, 100, 200)
HIGHER = 0.4            # share of texts with a higher outcome, a little off balance as in most real cases
READERS = [             # name, memory, reading, how often the signal of a text is right
    ("No memory and no skill", 0.0, 0.0, 0.5),
    ("No memory, but it reads a real signal in the text", 0.0, 0.9, 0.75),
    ("Remembers 10% of the outcomes (right in 55% from the date alone)", 0.10, 0.0, 0.5),
    ("Remembers 20% (right in 60%)", 0.20, 0.0, 0.5),
    ("Remembers 30% (right in 65%)", 0.30, 0.0, 0.5),
    ("Remembers 60% (right in 80%)", 0.60, 0.0, 0.5),
    ("Remembers 20% and reads a real signal", 0.20, 0.9, 0.75),
]
VERDICTS = ("memory_found", "no_memory_seen", "no_result")


def one_audit(n, memory, reading, signal_right, rng, draws):
    """Draw one made-up case and one reader, and return the verdict of the audit."""
    while True:
        higher = rng.random(n) < HIGHER
        if min(higher.sum(), n - higher.sum()) >= MIN_SIDE:
            break
    move = np.where(higher, 1.0, -1.0)
    signal = np.where(rng.random(n) < signal_right, higher, ~higher)
    date, usual = simulate.positions(higher, signal, memory, reading, rng)
    shuffled = score.worlds(move, None, rng, draws)
    checks = {"date_only": score.shuffle_test(date, move, shuffled), "usual": score.shuffle_test(usual, move, shuffled)}
    facts = {"texts": n, "higher": int(higher.sum()), "lower": int(n - higher.sum())}
    return verdict.decide(facts, checks)["verdict"]


def run(audits=1000, draws=1000, seed=20261228, sizes=SIZES, readers=READERS):
    rng = np.random.default_rng(seed)
    rows = []
    for name, memory, reading, signal_right in readers:
        for n in sizes:
            counts = dict.fromkeys(VERDICTS, 0)
            for _ in range(audits):
                counts[one_audit(n, memory, reading, signal_right, rng, draws)] += 1
            rows.append({"reader": name, "memory": memory, "reading": reading, "texts": n, "audits": audits,
                         **{v: counts[v] / audits for v in VERDICTS}})
    return {"settings": {"audits_per_row": audits, "shuffles": draws, "seed": seed, "share_higher": HIGHER, "level": score.LEVEL},
            "rows": rows}


def markdown(result):
    lines = ["| Made-up reader | Texts | Memory found | No sign of memory | Nothing to explain |", "|---|---:|---:|---:|---:|"]
    for r in result["rows"]:
        lines.append(f"| {r['reader']} | {r['texts']} | {100 * r['memory_found']:.0f}% | {100 * r['no_memory_seen']:.0f}% | {100 * r['no_result']:.0f}% |")
    s = result["settings"]
    lines += ["", f"{s['audits_per_row']:,} made-up audits per row, {s['shuffles']:,} shuffles per test, {100 * s['share_higher']:.0f}% of the "
                  f"outcomes higher. A share from {s['audits_per_row']:,} audits is exact to about "
                  f"{100 * 1.96 * (0.25 / s['audits_per_row']) ** 0.5:.0f} points at most."]
    return "\n".join(lines) + "\n"


def short(result):
    """One line per reader: the share of audits that end with "memory found", by the number of texts."""
    sizes = sorted({r["texts"] for r in result["rows"]})
    lines = ["| Made-up reader | " + " | ".join(f"{n} texts" for n in sizes) + " |", "|---|" + "---:|" * len(sizes)]
    for name in dict.fromkeys(r["reader"] for r in result["rows"]):
        found = {r["texts"]: r["memory_found"] for r in result["rows"] if r["reader"] == name}
        lines.append(f"| {name} | " + " | ".join(f"{100 * found[n]:.0f}%" for n in sizes) + " |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--audits", type=int, default=1000, help="made-up audits per row")
    parser.add_argument("--write", default=os.path.join(ROOT, "results"), help="folder for error_rates.json and error_rates.md")
    args = parser.parse_args()
    result = run(args.audits)
    text = markdown(result)
    print(text)
    os.makedirs(args.write, exist_ok=True)
    with open(os.path.join(args.write, "error_rates.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)
        f.write("\n")
    with open(os.path.join(args.write, "error_rates.md"), "w", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    main()
