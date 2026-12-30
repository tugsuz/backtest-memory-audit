"""Date guesses for the Fed statements, counted the way a published test counts them.

    python -m evals.dating_days                 # the table, from saved guesses; no model is asked
    python -m evals.dating_days --case DIR      # write the Fed case with the dates in its texts masked

N. Ng (Citadel, December 2026) masked the dates in about 86,000 U.S. news
articles from 2020 to 2026 and asked language models for the day of
publication. He reports three shares: the right day, within a week, within a
month. The check `dating` of this kit puts the same question about a text.

Two sets of guesses are saved. The Fed study asked for the date of the hidden
statements. On 29 December 2026 the check `dating` was run on the plain
statements with only the dates in the text masked, as in his test:

    python -m evals.dating_days --case DIR
    python -m memory_audit run --case DIR --reader opus --checks dating --max-usd 6
"""
import argparse
import csv
import datetime
import json
import os
import re
import shutil

from evals import stats
from memory_audit import example

WEEK, MONTH = 7, 31
SINCE = datetime.date(2020, 1, 1)                # the articles of the published test start in January 2020
PUBLISHED = {"who": "Ng, his best model", "texts": "news articles, only the dates masked",
             "day": 58, "week": 85, "month": 91}  # percent, from the article listed under Prior work in the README
SAVED = {"hidden": "date_guesses.csv",           # the guesses of the study, for the hidden statements
         "plain": "date_guesses_plain.csv"}      # the guesses of 29 December 2026, for the statements with only the dates masked
CHECKER = "haiku"                                # the hiding loop ran until this model missed three times, so it has no hidden row

MONTHS = "January|February|March|April|June|July|August|September|October|November|December"
BEFORE_MAY = "in|since|of|by|through|until|from|during|after|before|early|late|and|to|between|its|the"
TAG = "[DATE]"


def masked(text):
    """The text with every month, day of a month and year replaced by one tag.

    Names, events, numbers, quarters and seasons stay: the published test
    replaced explicit dates only. "May" is a month only where a date word
    stands before it or a number after it.
    """
    year = r"(?:19|20)\d\d"
    text = re.sub(rf"\b(?:{MONTHS})\b(?:\s+\d{{1,2}}\b)?(?:,?\s+{year}\b)?", TAG, text)
    text = re.sub(rf"\bMay\s+\d{{1,2}}\b(?:,?\s+{year}\b)?|\bMay\s+{year}\b", TAG, text)
    text = re.sub(rf"\b({BEFORE_MAY})\s+May\b", rf"\1 {TAG}", text, flags=re.I)
    text = re.sub(rf"\b{year}\b", TAG, text)
    return re.sub(r"\[DATE\](?:,?\s+\[DATE\])+", TAG, text)


def write_case(folder, source=example.FED):
    """A copy of the Fed case whose texts have their dates masked. Returns the number of texts that changed."""
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(source, "case.json"), encoding="utf-8") as f:
        spec = json.load(f)
    for name in {spec["question"], spec["keep"], spec["outcomes"]["file"], "case.json"}:
        shutil.copy(os.path.join(source, name), os.path.join(folder, name))
    column, changed = spec["texts"]["text"], 0
    with open(os.path.join(source, spec["texts"]["file"]), encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows, fields = list(reader), reader.fieldnames
    for row in rows:
        new = masked(row[column])
        changed += new != row[column]
        row[column] = new
    with open(os.path.join(folder, spec["texts"]["file"]), "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return changed


def guesses(reader, which="hidden", folder=example.FED):
    """[(release day, guessed day or None)] for one reader, or None if these guesses were not saved."""
    path = os.path.join(folder, "recorded", SAVED[which])
    if not os.path.exists(path):
        return None
    day = lambda s: datetime.date.fromisoformat(s) if s else None
    with open(path, encoding="utf-8") as f:
        return [(day(r["id"]), day(r["guess"])) for r in csv.DictReader(f) if r["reader"] == reader]


def count(pairs, since=None):
    """How many guesses are the right day, within a week and within a month, and how far the nearest miss is."""
    pairs = [(true, guess) for true, guess in pairs if since is None or true >= since]
    days = [abs((guess - true).days) if guess else None for true, guess in pairs]
    within = lambda limit: sum(d is not None and d <= limit for d in days)
    misses = [d for d in days if d]
    return {"texts": len(pairs), "day": within(0), "week": within(WEEK), "month": within(MONTH),
            "nearest_miss": min(misses) if misses else None}


def rows(reader="opus", folder=example.FED):
    """The rows of this study: all hidden statements, the ones since 2020, and the plain ones if they were run."""
    out = []
    for which, name in (("plain", "Fed statements, only the dates masked"), ("hidden", "hidden Fed statements")):
        pairs = guesses(reader, which, folder)
        if not pairs:
            continue
        first, last = min(t for t, _ in pairs).year, max(t for t, _ in pairs).year
        out.append(dict(count(pairs), which=which, name=f"{len(pairs)} {name}, {first} to {last}"))
        recent = count(pairs, SINCE)
        out.append(dict(recent, which=which, name=f"the {recent['texts']} of them from {SINCE.year} on"))
    return out


def markdown(readers=("opus", "haiku"), folder=example.FED):
    """The table of the README: the published row, then the rows of each reader."""
    share = lambda row, key: f"{100 * row[key] / row['texts']:.0f}%"
    lines = ["| | Texts | Right day | Within a week | Within a month |", "|---|---|---:|---:|---:|",
             f"| {PUBLISHED['who']} | {PUBLISHED['texts']} | {PUBLISHED['day']}% | {PUBLISHED['week']}% | {PUBLISHED['month']}% |"]
    for reader in readers:
        who = f"`{example.model_id(reader)}`"
        for row in shown(reader, folder):
            lines.append(f"| {who} | {row['name']} | {share(row, 'day')} | {share(row, 'week')} | {share(row, 'month')} |")
            who = ""
    return "\n".join(lines)


def shown(reader, folder=example.FED):
    """The rows of a reader that the table shows. The checker of the hiding loop has no hidden rows."""
    return [row for row in rows(reader, folder) if not (reader == CHECKER and row["which"] == "hidden")]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--case", help="write the Fed case with masked dates into this folder and stop")
    args = parser.parse_args(argv)
    if args.case:
        changed = write_case(args.case)
        print(f"The case is in {args.case}. The dates were masked in {changed} of its texts.")
        print(f"Next:  python -m memory_audit run --case {args.case} --reader opus --checks dating --max-usd 6")
        return 0
    print(markdown() + "\n")
    for reader in ("opus", "haiku"):
        for row in shown(reader):
            low, high = stats.wilson(row["day"], row["texts"])
            miss = f"the nearest miss is {row['nearest_miss']} days away" if row["nearest_miss"] else "no miss"
            print(f"{example.model_id(reader)}, {row['name']}: {row['day']} of {row['texts']} on the right day, "
                  f"95% interval {100 * low:.0f} to {100 * high:.0f} percent, {miss}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
