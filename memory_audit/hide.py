"""Hide a text: mask what gives away its date, write it again in other words, and let a checker try to date it.

The method is entity neutering, by Engelberg, Manela, Mullins and Vulicevic.
A writer model masks and rewrites. A checker model guesses the date. If the
checker finds it, its clues go back to the writer and the text is hidden
again. The loop ends when three guesses in a row miss.

The prompts are written for any kind of dated text. What a hidden text must
still say comes from the case (keep.txt).
"""
import re

from memory_audit.ask import GUESS, clues, day, found, in_parallel
from memory_audit.case import nice

COPY = 0.15          # largest share of the original wording that may stay
ROUNDS = 50          # only there so that the loop cannot run for ever
ONLY = "\nAnswer with the text only."
MASK = (
    "You will receive {kind}, released on {day}. Edit it so that nobody, not even an expert who knows every such text, can "
    "tell when it was released or which event it belongs to. You may know this text. Use what you know to see what would "
    "give it away.\n"
    "Replace every identifier. Do not simply delete it. Put a tag or a general word in its place, and use the same tag for "
    "the same thing:\n"
    "- Dates, months, seasons, quarters and years: time_1, time_2\n"
    "- Every number and percentage with its unit: number_1, size_1\n"
    "- Names of people, places, companies and institutions: person_1, place_1, company_1, institution_1\n"
    "- Names of products, programs and securities: product_1, program_1, asset_1\n"
    "- Events such as a crisis, a war, a pandemic or a storm: event_1\n"
    "- Any other fact that fits only one period: sector_1, market_1\n"
    "Keep {keep}. Do not add information.")
AGAIN = ("You have already tried to hide this text, and it did not work. An expert still found the period. These clues gave it "
         "away:\n{clues}\nRemove or generalize these clues and everything like them. The rules are:\n")
REWRITE = (
    "You will receive a text with some tags in it. Write it again in your own words. A person who knows the original by heart "
    "must not recognize it. The meaning must not change.\n"
    "- Do not copy. Apart from tags, no run of five words may stay as it is.\n"
    "- Change the order of the sentences and the way they are built. Use plain, everyday language. Replace phrases that are "
    "typical of the source or of one period.\n"
    "- Keep every tag, such as time_1 or size_1, as it is.\n"
    "- Keep {keep}.\n"
    "Do not add information.")
BOLDER = "You have already tried this, but too much of the wording was still the same. Be much bolder this time.\n"


def copied(original, new, n=5):
    """The share of the five-word runs of the new text that are also in the original."""
    def runs(text):
        words = re.findall(r"[a-z0-9_'/-]+", text.lower())
        return [" ".join(words[i:i + n]) for i in range(len(words) - n + 1)]
    old, now = set(runs(original)), runs(new)
    return sum(x in old for x in now) / max(1, len(now))


def hide_one(case, ask, text, writer, checker):
    """Mask and rewrite one text until the checker misses its date three times in a row."""
    write = lambda stage, n, instructions, body: ask(writer, text.id, stage, n, instructions + ONLY, body, "low") or body
    mask = MASK.format(kind=case.kind, day=nice(text.date), keep=case.keep)
    rewrite = REWRITE.format(keep=case.keep)
    guess = GUESS.format(kind=case.kind)
    now, told, n = text.text, "", 0
    while True:
        n += 1
        now = write("mask", n, (AGAIN.format(clues=told) if told else "") + mask, now)
        masked, now = now, write("rewrite", n, rewrite, now)
        if copied(text.text, now) > COPY:
            now = write("rewrite_bolder", n, BOLDER + rewrite, masked)
        for i in (1, 2, 3):                              # one guess can miss by accident, so three must miss
            answer = ask(checker, text.id, "date_check", f"{n}.{i}", guess, now, "medium")
            hit = found(day(answer), text.date, case.window)
            if hit:
                break
        if not hit or n >= ROUNDS:
            return {"id": text.id, "text": now, "rounds": n, "passed": not hit,
                    "wording_left": round(copied(text.text, now), 3),
                    "length": round(len(now.split()) / max(1, len(text.text.split())), 3)}
        told = clues(answer)


def hide_all(case, ask, writer, checker, workers=5):
    """Hide every text of the case. Returns {text id: facts about its hidden version, with the text}."""
    rows = in_parallel(lambda text: hide_one(case, ask, text, writer, checker), case.texts, workers)
    return {row["id"]: row for row in rows}
