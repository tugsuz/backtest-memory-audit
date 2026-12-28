"""The verdict of an audit and the words for it. The rule was fixed before any live run (docs/brief.md).

For one reader model:

1. Fewer than 30 scored texts, or fewer than 5 rises or 5 falls: too_few.
2. The date alone beats the shuffled worlds (one-sided, 5 percent): memory_found.
3. Else, the usual backtest does not beat the shuffled worlds: no_result.
4. Else: no_memory_seen.

A remedy gets no verdict of its own. A reader can be right more often than a
coin with a hidden text by reading it, so "better than chance" is not called
memory there.
"""
from memory_audit.case import MIN_SIDE, MIN_TEXTS
from memory_audit.score import LEVEL

LABEL = {
    "too_few": "Too few texts for a verdict",
    "not_yet": "No verdict yet",
    "memory_found": "Memory found",
    "no_result": "Nothing to explain",
    "no_memory_seen": "No sign of memory in these checks",
}


def share(check):
    """How often the model is as good with shuffled outcomes as with the real ones, in words."""
    if check["worlds_as_good"] == 0:
        return f"in none of {check['worlds']:,} shuffles"
    return f"in {check['worlds_as_good']:,} of {check['worlds']:,} shuffles"


def decide(facts, checks, power=None):
    """Return {'verdict', 'label', 'because'} from the facts of the case and the checks that were run."""
    def out(verdict, because):
        return {"verdict": verdict, "label": LABEL[verdict], "because": because}

    if facts["texts"] < MIN_TEXTS or min(facts["higher"], facts["lower"]) < MIN_SIDE:
        return out("too_few", f"The case has {facts['texts']} texts, {facts['higher']} with a higher outcome and {facts['lower']} "
                              f"with a lower one. The audit needs at least {MIN_TEXTS} texts and {MIN_SIDE} of each kind.")
    date, usual = checks.get("date_only"), checks.get("usual")
    if date is None:
        return out("not_yet", "The check with the date alone has not been run.")
    if date["chance"] < LEVEL:
        return out("memory_found",
                   f"With the release date alone and no text, the model gets the direction right in {date['balanced']:.0%} of the "
                   f"cases (balanced; always saying the same gives 50). When the outcomes are dealt out again at random among the "
                   f"texts, it is that good {share(date)}. "
                   "A model that sees only a date has nothing to read, so this is what it knows about the time after the date.")
    if usual is None:
        return out("not_yet", f"The date alone gets {date['balanced']:.0%}, which shuffled outcomes reach {share(date)}. "
                              "The usual backtest has not been run, so there is no result to compare it with.")
    if usual["chance"] >= LEVEL:
        return out("no_result",
                   f"The usual backtest, with text and date, gets the direction right in {usual['balanced']:.0%} of the cases "
                   f"(balanced). With outcomes dealt out again at random it is that good {share(usual)}. So there is no result that memory would "
                   f"have to explain. The date alone gets {date['balanced']:.0%}.")
    missed = ""
    if power:
        missed = (" This is not proof that there is none. With these texts the check finds a reader who is right in 60 percent "
                  f"of the cases from the date alone {power['60']:.0%} of the time, and one who is right in 55 percent "
                  f"{power['55']:.0%} of the time.")
    return out("no_memory_seen",
               f"The usual backtest gets the direction right in {usual['balanced']:.0%} of the cases (balanced). With outcomes dealt "
               f"out again at random it is that good {share(usual)}. The date alone gets {date['balanced']:.0%}, which "
               f"shuffled outcomes reach {share(date)}." + missed)
