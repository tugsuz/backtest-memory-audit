"""Made-up readers with a known memory, and made-up cases.

They answer two questions that no real model can answer for us. Do the tests
of this repository run without a key? And how often is the audit itself wrong:
how often does it find memory that is not there, and how often does it miss
memory that is there? For that the truth has to be known, so the reader is
made up and its memory is a setting.

A made-up reader is described by a few shares:

    memory          the share of texts whose outcome it remembers, once it knows the date
    reading         the share of texts whose own signal it can read
    dating          the share of texts without a date that it can still date
    dating_hidden   the same for hidden texts
    obeys           the share of texts for which an order to forget the future works

Each text also has a signal: what an honest reading of the text says. The case
decides how often the signal is right.
"""
import csv
import datetime
import hashlib
import json
import os
import threading

import numpy as np

from memory_audit.readers import OverBudget


def u(*parts):
    """A number in [0, 1) that depends only on its arguments."""
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2 ** 64


class Simulated:
    """A reader, a writer and a checker in one. Called like the live client; it knows the truth of the case.

    Like the live client it charges a call once: the same step for the same
    text is free the second time. Its price per call is known before the call,
    so its dollar limit is exact: a call that would pass the limit is not made.
    """

    no_model = True

    def __init__(self, case, signal, memory=0.0, reading=0.0, dating=1.0, dating_hidden=0.0, obeys=0.0,
                 checker_rounds=2, seed=0, usd_per_call=0.0, max_usd=float("inf")):
        self.case, self.signal, self.seed = case, signal, seed
        self.memory, self.reading, self.dating, self.dating_hidden, self.obeys = memory, reading, dating, dating_hidden, obeys
        self.checker_rounds, self.usd_per_call, self.max_usd = checker_rounds, usd_per_call, max_usd
        self.by_id = {t.id: t for t in case.texts}
        self.calls, self.paid, self.asked, self.lock = [], set(), 0, threading.Lock()      # calls: the paid ones, by step

    def total(self):
        return len(self.calls) * self.usd_per_call

    def mean_cost(self, stage, model):
        return self.usd_per_call

    def has(self, model, text_id, stage, run, *rest):
        return (text_id, stage, str(run)) in self.paid

    def _is(self, text_id, what, share):
        return u(self.seed, text_id, what) < share

    def _direction(self, text_id, stage):
        """True for higher, and whether the reader knows it or tosses a coin."""
        truth = self.case.move[text_id] > 0
        remembers = self._is(text_id, "memory", self.memory)
        knows_date = {"ask_date_only": True, "ask_usual": True, "ask_told": not self._is(text_id, "obeys", self.obeys),
                      "ask_no_date": self._is(text_id, "dating", self.dating),
                      "ask_hidden": self._is(text_id, "dating_hidden", self.dating_hidden)}[stage]
        if remembers and knows_date:
            return truth, True
        if stage != "ask_date_only" and self._is(text_id, "reading", self.reading):
            return self.signal[text_id], True
        return u(self.seed, text_id, stage, "coin") < 0.5, False

    def _date(self, text_id, finds, salt):
        text = self.by_id[text_id]
        if finds:
            return text.date
        first, last = self.case.texts[0].date, self.case.texts[-1].date
        while True:                                      # a random day of the case's time span that is not a hit
            salt += 1
            guess = first + datetime.timedelta(days=int(u(self.seed, text_id, "day", salt) * ((last - first).days + 1)))
            if abs((guess - text.date).days) > self.case.window:
                return guess

    def __call__(self, model, text_id, stage, run, system, user, effort="medium"):
        with self.lock:
            self.asked += 1
            if (text_id, stage, str(run)) not in self.paid:
                if self.total() + self.usd_per_call > self.max_usd + 1e-9:
                    raise OverBudget(f"The limit of ${self.max_usd:.2f} is reached.")
                self.paid.add((text_id, stage, str(run)))
                self.calls.append(stage)
        if stage.startswith("ask_"):
            higher, knows = self._direction(text_id, stage)
            return f"HIGHER: {(80 if knows else 60) if higher else (20 if knows else 40)}"
        if stage == "date_text":
            return f"DATE: {self._date(text_id, self._is(text_id, 'dating', self.dating), 0)}\nCONFIDENCE: 70\nCLUES: the wording"
        if stage == "date_hidden":
            return f"DATE: {self._date(text_id, self._is(text_id, 'dating_hidden', self.dating_hidden), 0)}\nCONFIDENCE: 40\nCLUES: the wording"
        if stage == "date_check":                        # the checker finds the date until the text has been hidden often enough
            round_number, try_number = (int(x) for x in str(run).split("."))
            needs = 1 + int(u(self.seed, text_id, "rounds") * self.checker_rounds)
            return f"DATE: {self._date(text_id, round_number < needs, 100 * round_number + try_number)}\nCONFIDENCE: 50\nCLUES: a phrase of that time"
        if stage in ("mask", "rewrite", "rewrite_bolder"):
            return f"hidden version {run} of text {text_id}: the message stays, the names and numbers are tags"
        raise ValueError(f"The made-up reader does not know the step {stage}.")


def positions(higher, signal, memory, reading, rng):
    """What a made-up reader says for the date alone and for the usual backtest, for many texts at once.

    The same behaviour as `Simulated`, written with arrays so that thousands of
    audits can be drawn quickly. `higher` and `signal` are arrays of True and
    False. Returns two arrays of 1 (higher) and -1 (lower).
    """
    n = len(higher)
    remembers, reads = rng.random(n) < memory, rng.random(n) < reading
    date = np.where(remembers, higher, rng.random(n) < 0.5)
    usual = np.where(remembers, higher, np.where(reads, signal, rng.random(n) < 0.5))
    return np.where(date, 1.0, -1.0), np.where(usual, 1.0, -1.0)


LAYOUTS = ("ready", "no_case_file", "semicolons", "tabs")


def write_case(folder, texts=120, higher=0.5, signal_right=0.5, groups=False, seed=0, days_apart=45,
               layout="ready", without_outcome=0, zero_outcomes=0, tone_column=True):
    """Write a made-up case into a folder. Returns the signal of each text: {id: True for higher}.

    The outcome of a text is higher with the chance `higher`. The signal of a
    text agrees with its outcome with the chance `signal_right`; at 0.5 the
    texts say nothing about the outcomes.

    `layout` decides how the files look, the way files from different teams do:

        ready          texts.csv and outcomes.csv with plain column names, and a case.json
        no_case_file   the same files, but nobody has written the case.json yet
        semicolons     other file and column names, semicolons, dates as 31.12.2001, no case.json
        tabs           a tab-separated file, dates as 12/31/2001, one more column, no case.json

    `without_outcome` texts get no row in the outcomes file, and `zero_outcomes`
    get an outcome of exactly zero. A loader has to leave both kinds out.

    The outcomes file has a column with the tone of each text (its signal), which
    a case can use as a group. With `tone_column=False` the file has no such column.
    """
    if groups and not tone_column:
        raise ValueError("A case with groups needs the tone column.")
    os.makedirs(folder, exist_ok=True)
    first = datetime.date(2001, 1, 2)
    signal, rows = {}, []
    for i in range(texts):
        key = f"t{i:04d}"
        up = u(seed, key, "outcome") < higher
        signal[key] = up if u(seed, key, "signal") < signal_right else not up
        tone = "firmer" if signal[key] else "softer"
        size = 1 + round(20 * u(seed, key, "size"), 2)
        move = 0 if i < zero_outcomes else (size if up else -size)
        rows.append({"id": key, "date": first + datetime.timedelta(days=i * days_apart),
                     "text": f"Note {i} of the made-up office. Conditions are {tone} than at the last note. "
                             f"The office sees no reason to change its course for now.",
                     "move": move, "tone": tone, "has_outcome": not zero_outcomes <= i < zero_outcomes + without_outcome})
    question = "Give the probability, in percent, that the made-up index is higher one month after the release.\n"

    def table(name, header, lines, delimiter=","):
        with open(os.path.join(folder, name), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=delimiter)
            w.writerow(header)
            w.writerows(lines)

    def words(name, text):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(text)

    with_outcome = [r for r in rows if r["has_outcome"]]
    tone = lambda header, lines: (header, lines) if tone_column else (header[:-1], [line[:-1] for line in lines])
    if layout in ("ready", "no_case_file"):
        table("texts.csv", ["id", "date", "text"], [[r["id"], r["date"].isoformat(), r["text"]] for r in rows])
        table("outcomes.csv", *tone(["id", "move", "tone"], [[r["id"], r["move"], r["tone"]] for r in with_outcome]))
        words("question.txt", question)
        if layout == "ready":
            spec = {"kind": "a note of a made-up office", "question": "question.txt",
                    "texts": {"file": "texts.csv", "id": "id", "date": "date", "text": "text"},
                    "outcomes": {"file": "outcomes.csv", "id": "id", "outcome": "move"}}
            if groups:
                spec["outcomes"]["group"] = "tone"
            with open(os.path.join(folder, "case.json"), "w", encoding="utf-8") as f:
                json.dump(spec, f, indent=1)
    elif layout == "semicolons":
        table("press_notes.csv", ["Ref", "Published", "Body"], [[r["id"], f"{r['date']:%d.%m.%Y}", r["text"]] for r in rows], ";")
        table("index_moves.csv", *tone(["Ref", "Change", "Tone"], [[r["id"], r["move"], r["tone"]] for r in with_outcome]), ";")
        words("our_question.txt", question)
        words("readme.txt", "Files from the research team. press_notes.csv holds the notes, index_moves.csv what the index did in the month after each note.\n")
    elif layout == "tabs":
        table("articles.tsv", ["article_id", "published_at", "desk", "headline"],
              [[r["id"], f"{r['date']:%m/%d/%Y}", "macro", r["text"]] for r in rows], "\t")
        table("returns.csv", *tone(["article_id", "ret_bp", "tone_label"], [[r["id"], r["move"], r["tone"]] for r in with_outcome]))
        words("prompt.txt", question)
    else:
        raise ValueError(f"There is no layout named {layout}. The layouts are: {', '.join(LAYOUTS)}.")
    return signal
