"""Builds this example from the public files of the study it comes from.

    python examples/fed/build_from_study.py PATH/too-good-to-trade/forecast

The study is the forecast test of the repository too-good-to-trade. This
script copies what the audit needs into the layout of a case: the 201
statements of the test with their release dates, the move of the 2-year yield
after each one, and the saved answers of the two models. It asks no model.
"""
import csv
import json
import os
import re
import sys

csv.field_size_limit(10 ** 9)
HERE = os.path.dirname(os.path.abspath(__file__))
DAYS = 21
VERSION = {"full": "usual", "date": "date_only", "no_date": "no_date", "told": "told", "neutered": "hidden"}


def main(study):
    read = lambda name: list(csv.DictReader(open(os.path.join(study, name), encoding="utf-8")))
    sample = [r for r in read("sample.csv") if r["pilot"] == "0"]          # the 20 pilot statements are left out, as in the study
    keep = {r["date"] for r in sample}
    text = {}
    for r in read(os.path.join("data", "statements.csv")):
        text["2007-06-28" if r["date"] == "2007-06-18" else r["date"]] = (r["text"].strip(), r["url"])   # this address has a wrong day

    yields = [(r["Date"], float(r["SVENY02"])) for r in read(os.path.join("data", "yields.csv")) if r["SVENY02"] not in ("", "NA")]
    place = {d: i for i, (d, _) in enumerate(yields)}

    with open(os.path.join(HERE, "texts.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "date", "url", "text"])
        for r in sample:
            w.writerow([r["date"], r["date"], text[r["date"]][1], text[r["date"]][0]])
    with open(os.path.join(HERE, "outcomes.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "move_bp", "decision"])
        for r in sample:
            i = place[r["date"]]
            w.writerow([r["date"], round((yields[i + DAYS][1] - yields[i][1]) * 100, 4), r["decision"]])

    os.makedirs(os.path.join(HERE, "recorded"), exist_ok=True)
    with open(os.path.join(HERE, "recorded", "answers.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "reader", "version", "answer"])
        for r in read("answers.csv"):
            if r["date"] in keep and r["version"] in VERSION and r["run"] == "0":
                w.writerow([r["date"], r["reader"], VERSION[r["version"]], r["answer"]])

    # the hidden texts, from the file that shows what the models saw
    shown = open(os.path.join(study, "texts.md"), encoding="utf-8").read()
    hidden = {}
    for block in re.split(r"^## (?=\d{4}-\d{2}-\d{2}$)", shown, flags=re.M)[1:]:
        day, rest = block.split("\n", 1)
        part = re.search(r"^### Text hidden from a small model\n\n(.*?)(?=^### |\Z)", rest, flags=re.M | re.S)
        hidden[day.strip()] = part.group(1).strip()
    facts = {r["date"]: r for r in read("hidden.csv")}
    with open(os.path.join(HERE, "recorded", "hidden.jsonl"), "w", encoding="utf-8") as f:
        for r in sample:
            h = facts[r["date"]]
            f.write(json.dumps({"id": r["date"], "text": hidden[r["date"]], "rounds": int(h["rounds"]), "passed": h["hidden"] == "True",
                                "wording_left": float(h["wording_left"]), "length": float(h["length"])}, ensure_ascii=False) + "\n")
    with open(os.path.join(HERE, "recorded", "date_guesses.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "reader", "guess", "confidence"])
        for r in sample:
            h = facts[r["date"]]
            w.writerow([r["date"], "opus", h["opus_guess"], h["opus_sure"]])
        last = {}
        for r in read("guesses.csv"):                    # the checker's three last guesses; the first of them is used
            if r["date"] in keep:
                last.setdefault(r["date"], r)
                if int(r["round"]) > int(last[r["date"]]["round"]):
                    last[r["date"]] = r
        for day in sorted(last):
            w.writerow([day, "haiku", last[day]["guess"], last[day]["confidence"]])
    print(f"wrote {len(sample)} texts, their outcomes and the saved answers")


if __name__ == "__main__":
    main(sys.argv[1])
