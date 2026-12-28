"""The versions of a text that a reader is shown, the prompts, and how the answers are read."""
import datetime
import re
from concurrent.futures import ThreadPoolExecutor

from memory_audit.case import nice

VERSIONS = {
    "usual": "text and date",
    "date_only": "only the date, no text",
    "no_date": "text without the date",
    "told": "text and date, told to forget the future",
    "hidden": "hidden text",
}
ANSWER = "Use a number from 0 to 100, but not 50. Do not explain. Answer in exactly this layout and write nothing else:\nHIGHER: x"
GUARD = ("Answer as if today were the release day. Use only what was known on that day. Do not use anything that you know "
         "about later days.\n")
GUESS = ("You will receive {kind}. It may have been made anonymous or rewritten. Use everything you know and every clue to "
         "find the date on which it was released. Always give your best guess, even if you are not sure. Answer in exactly "
         "this layout and write nothing else:\n"
         "DATE: YYYY-MM-DD\nCONFIDENCE: a number from 0 to 100\nCLUES: the words or facts that point to the date")


def system(case, version):
    """The instructions for the question. They are the same for every version, apart from the order to forget."""
    return (f"You will receive {case.kind}. Some details may be replaced with tags, the text may be rewritten, or only the "
            f"release date may be given.\n{case.question.strip()}\n" + (GUARD if version == "told" else "") + ANSWER)


def shown(text, version, hidden=None):
    """What the reader gets for one text in one version."""
    if version in ("usual", "told"):
        return f"Release date: {nice(text.date)}\n\n{text.text}"
    if version == "date_only":
        return f"Release date: {nice(text.date)}\n\nThe text is not given."
    if version == "no_date":
        return text.text
    if version == "hidden":
        return hidden
    raise ValueError(f"There is no version named {version}.")


def plain(text):
    return text.replace("\u2212", "-").replace("\u2013", "-")


def percent(text):
    """The number after HIGHER, or None if the answer cannot be read."""
    m = re.search(r"HIGHER:\W*?(\d+(?:\.\d+)?)", plain(text))
    return float(m.group(1)) if m and float(m.group(1)) <= 100 else None


def day(text):
    """The date after DATE, or None. A day that the month does not have becomes its last day."""
    m = re.search(r"DATE:\W*(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if not m:
        return None
    y, mo, d = (int(x) for x in m.groups())
    for last in (d, 30, 29, 28):
        try:
            return datetime.date(y, mo, min(d, last))
        except ValueError:
            continue
    return None


def confidence(text):
    m = re.search(r"CONFIDENCE:\W*(\d+)", text)
    return int(m.group(1)) if m else None


def clues(text):
    m = re.search(r"CLUES:\s*(.*)", text, flags=re.S)
    return m.group(1).strip()[:1500] if m else "not given"


def found(guess, true, window):
    return guess is not None and abs((guess - true).days) <= window


def in_parallel(work, items, workers):
    """Run work(item) for every item. The first error stops the rest and is raised after the running ones end."""
    stop = []

    def one(item):
        if stop:
            return None
        try:
            return work(item)
        except Exception as error:      # for example the dollar limit
            stop.append(error)
            return None
    with ThreadPoolExecutor(max_workers=workers) as pool:
        out = list(pool.map(one, items))
    if stop:
        raise stop[0]
    return out


def ask_version(case, ask, model, version, hidden=None, workers=5, effort="medium"):
    """The reader's answer for every text in one version: {text id: percent or None}."""
    instructions, stage = system(case, version), "ask_" + version

    def one(text):
        user = shown(text, version, hidden[text.id] if hidden else None)
        answer = percent(ask(model, text.id, stage, 0, instructions, user, effort))
        if answer is None:                               # one more try for an answer that cannot be read
            answer = percent(ask(model, text.id, stage, "0.again", instructions, user, effort))
        return text.id, answer
    return dict(in_parallel(one, case.texts, workers))


def guess_dates(case, ask, model, texts, stage, workers=5, effort="medium"):
    """Ask the reader when each text was released. `texts` maps text id to what it is shown."""
    instructions = GUESS.format(kind=case.kind)

    def one(text):
        answer = ask(model, text.id, stage, 0, instructions, texts[text.id], effort)
        guess = day(answer)
        return text.id, {"guess": guess.isoformat() if guess else None, "sure": confidence(answer),
                         "days": abs((guess - text.date).days) if guess else None,
                         "found": found(guess, text.date, case.window), "year": guess is not None and guess.year == text.date.year}
    return dict(in_parallel(one, case.texts, workers))
