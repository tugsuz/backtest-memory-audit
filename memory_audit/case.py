"""A case: the texts, what happened after each one, and the question that a team asks its model.

A case is a folder with a file case.json. That file names the other files and
their columns, so a team does not have to rename anything:

    {
      "kind": "a statement of the Federal Open Market Committee",
      "question": "question.txt",
      "texts": {"file": "texts.csv", "id": "id", "date": "date", "text": "text"},
      "outcomes": {"file": "outcomes.csv", "id": "id", "outcome": "move", "group": "decision"},
      "keep": "keep.txt",
      "window_days": 21
    }

"outcome" is a number whose sign is the direction that the question asks
about: above zero means "higher". "group", "keep", "date_format" and
"window_days" are optional.
"""
import csv
import dataclasses
import datetime
import json
import os

csv.field_size_limit(10 ** 9)
MIN_TEXTS = 30       # below this the audit gives no verdict
MIN_SIDE = 5         # at least this many rises and this many falls


class CaseError(Exception):
    """The case cannot be read. The message says what is wrong, in words a person can act on."""


@dataclasses.dataclass(frozen=True)
class Text:
    id: str
    date: datetime.date
    text: str


@dataclasses.dataclass
class Case:
    folder: str
    kind: str            # what one text is, as the prompts name it
    question: str        # the team's question; a larger answer must mean "higher"
    texts: list          # the texts that have an outcome, sorted by date
    move: dict           # id -> number; its sign is the direction
    group: dict          # id -> label, or empty if the case has no groups
    keep: str            # what a hidden text must still say
    window: int          # a date guess within this many days finds the text
    notes: list          # what the loader left out, for the report

    def moves(self):
        return [self.move[t.id] for t in self.texts]

    def groups(self):
        return [self.group[t.id] for t in self.texts] if self.group else None


def nice(day):
    """29 September 1998"""
    return f"{day.day} {day:%B %Y}"


def _rows(folder, spec, what):
    if not isinstance(spec, dict) or "file" not in spec:
        raise CaseError(f'case.json: "{what}" must be an object with a "file" and the names of its columns.')
    path = os.path.join(folder, spec["file"])
    if not os.path.exists(path):
        raise CaseError(f"The file {spec['file']} named under \"{what}\" is not in the case folder.")
    with open(path, encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.DictReader(f, dialect=dialect))
    if not rows:
        raise CaseError(f"{spec['file']} has no rows.")
    return rows, list(rows[0])


def _column(spec, key, columns, file, needed=True):
    name = spec.get(key)
    if name is None:
        if needed:
            raise CaseError(f'case.json does not say which column of {file} is the "{key}". Its columns are: {", ".join(columns)}.')
        return None
    if name not in columns:
        raise CaseError(f'{file} has no column "{name}" (named as "{key}"). Its columns are: {", ".join(columns)}.')
    return name


def load(folder):
    """Read and check a case. Raises CaseError with the reason if something does not fit."""
    path = os.path.join(folder, "case.json")
    if not os.path.exists(path):
        raise CaseError("There is no case.json in the case folder.")
    try:
        with open(path, encoding="utf-8") as f:
            spec = json.load(f)
    except ValueError as error:
        raise CaseError(f"case.json is not valid JSON: {error}")
    kind = str(spec.get("kind") or "").strip()
    if not kind:
        raise CaseError('case.json needs "kind": a few words that say what one text is, such as "a news headline about a listed company".')

    def words(key, needed):
        name = spec.get(key)
        if not name:
            if needed:
                raise CaseError(f'case.json needs "{key}": the name of a text file.')
            return ""
        file = os.path.join(folder, name)
        if not os.path.exists(file):
            raise CaseError(f'The file {name} named under "{key}" is not in the case folder.')
        with open(file, encoding="utf-8") as f:
            return f.read().strip()

    question = words("question", True)
    if not question:
        raise CaseError("The question file is empty.")
    keep = words("keep", False) or "what the text says about the subject of the question, and how strongly it says it"

    rows, columns = _rows(folder, spec.get("texts"), "texts")
    t = spec["texts"]
    id_col, date_col, text_col = (_column(t, k, columns, t["file"]) for k in ("id", "date", "text"))
    form = t.get("date_format") or "%Y-%m-%d"
    texts, seen = [], set()
    for number, row in enumerate(rows, start=2):
        key = (row[id_col] or "").strip()
        if not key:
            raise CaseError(f"{t['file']}, line {number}: the id is empty.")
        if key in seen:
            raise CaseError(f"{t['file']}: the id {key} is there twice.")
        seen.add(key)
        try:
            day = datetime.datetime.strptime((row[date_col] or "").strip(), form).date()
        except ValueError:
            raise CaseError(f"{t['file']}, line {number}: the date \"{row[date_col]}\" does not fit the format {form}. "
                            'Set "date_format" under "texts" in case.json, for example "%m/%d/%Y".')
        body = (row[text_col] or "").strip()
        if not body:
            raise CaseError(f"{t['file']}, line {number}: the text of {key} is empty.")
        texts.append(Text(key, day, body))

    rows, columns = _rows(folder, spec.get("outcomes"), "outcomes")
    o = spec["outcomes"]
    oid, out_col = _column(o, "id", columns, o["file"]), _column(o, "outcome", columns, o["file"])
    group_col = _column(o, "group", columns, o["file"], needed=False)
    move, group = {}, {}
    for number, row in enumerate(rows, start=2):
        key = (row[oid] or "").strip()
        try:
            move[key] = float((row[out_col] or "").replace(",", ""))
        except ValueError:
            raise CaseError(f"{o['file']}, line {number}: the outcome \"{row[out_col]}\" is not a number. "
                            "The outcome must be a number whose sign is the direction, for example a change in basis points, or 1 and -1.")
        if group_col:
            group[key] = (row[group_col] or "").strip()

    notes = []
    without = [x.id for x in texts if x.id not in move]
    if without:
        notes.append(f"{len(without)} texts have no outcome and are left out (the first: {without[0]}).")
    flat = [x.id for x in texts if x.id in move and move[x.id] == 0]
    if flat:
        notes.append(f"{len(flat)} texts have an outcome of exactly zero and are left out, because zero has no direction.")
    kept = sorted((x for x in texts if x.id in move and move[x.id] != 0), key=lambda x: (x.date, x.id))
    if not kept:
        raise CaseError("No text has an outcome. Check that the ids in the two files are written the same way.")
    window = int(spec.get("window_days") or 21)
    return Case(folder, kind, question, kept, {x.id: move[x.id] for x in kept},
                {x.id: group[x.id] for x in kept} if group_col else {}, keep, window, notes)


def describe(case):
    """The facts about a case that a plan needs."""
    moves = case.moves()
    up, down = sum(m > 0 for m in moves), sum(m < 0 for m in moves)
    lengths = sorted(len(t.text.split()) for t in case.texts)
    out = {
        "kind": case.kind, "texts": len(case.texts), "higher": up, "lower": down,
        "first_date": case.texts[0].date.isoformat(), "last_date": case.texts[-1].date.isoformat(),
        "median_words": lengths[len(lengths) // 2], "longest_words": lengths[-1],
        "window_days": case.window, "notes": case.notes,
        "enough_for_a_verdict": len(case.texts) >= MIN_TEXTS and min(up, down) >= MIN_SIDE,
    }
    if case.group:
        counts = {}
        for label in case.groups():
            counts[label] = counts.get(label, 0) + 1
        out["groups"] = counts
    return out
