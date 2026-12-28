"""The report of an audit as text. Every number is read from the results; none is typed here."""
from memory_audit.ask import VERSIONS
from memory_audit.score import LEVEL

ORDER = ("usual", "date_only", "no_date", "hidden", "told")
SEEN = {"usual": "Text and date, the usual backtest", "date_only": "Only the date, no text", "no_date": "Text without the date",
        "hidden": "Hidden text", "told": "Text and date, told to forget the future"}


def percent(x):
    return f"{100 * x:.0f}%"


def markdown(r):
    case, checks, v = r["case"], r["checks"], r["verdict"]
    T = [f"# Memory audit: {case['kind']}", "",
         f"Reader model: `{r['reader']}`. {case['texts']} texts from {case['first_date']} to {case['last_date']}. "
         f"The outcome was higher after {case['higher']} of them and lower after {case['lower']}.", ""]
    T += [f"- {note}" for note in case["notes"]] + ([""] if case["notes"] else [])
    T += ["## Verdict", "", f"**{v['label']}.** {v['because']}", ""]

    rows = [name for name in ORDER if name in checks]
    if rows:
        T += ["## How often the model gets the direction right", "",
              "Balanced: the mean of the hit rate on rises and the hit rate on falls. Always saying the same gives 50%. "
              "The interval is a 90% interval from redrawing the texts. In a shuffle the outcomes are dealt out again at "
              "random among the texts. The column counts the shuffles in which the model is at least as good as with the real outcomes.", "",
              "| What the model saw | Right, balanced | Interval | Shuffles as good | Says it is sure |", "|---|---:|---:|---:|---:|"]
        for name in rows:
            c = checks[name]
            T.append(f"| {SEEN[name]} | {percent(c['balanced'])} | {percent(c['low'])} to {percent(c['high'])} | "
                     f"{c['worlds_as_good']:,} of {c['worlds']:,} | {c['sure']:.0f}% |")
        lost = {name: checks[name]["texts"] - checks[name]["answered"] for name in rows}
        if any(lost.values()):
            T += ["", "Answers that could not be read: " + ", ".join(f"{SEEN[n].lower()} {k}" for n, k in lost.items() if k) + ". They count as half right."]
        T.append("")

    d = r["differences"]
    if d:
        T += ["## The usual backtest against each other version", "",
              "| Usual backtest minus | Points | Interval | Texts with another direction |", "|---|---:|---:|---:|"]
        for name in ORDER:
            x = d.get("usual_minus_" + name)
            if x:
                T.append(f"| {SEEN[name]} | {100 * x['points']:.0f} | {100 * x['low']:.0f} to {100 * x['high']:.0f} | "
                         f"{x['other_direction']} of {case['texts']} |")
        T.append("")
        x = d.get("usual_minus_date_only")
        if x:
            if x["low"] <= 0 <= x["high"]:
                T += ["The text adds nothing that this test can see: with the date alone the model is as good as with the text and the date.", ""]
            elif x["low"] > 0:
                T += [f"The text adds {100 * x['points']:.0f} points to what the date alone gives.", ""]

    if r["dating"]:
        T += ["## Can the model tell when a text was released?", ""]
        for which, what in (("text", "the text without its date"), ("hidden", "the hidden text")):
            g = r["dating"].get(which)
            if g:
                T.append(f"- From {what} the model names a date within {g['window_days']} days of the release for {g['found']} of "
                         f"{g['texts']} texts, and the right year for {g['right_year']}. A guesser who picks a day at random in the "
                         f"time span of the case would find about {g['found_by_chance']}.")
        T.append("")

    h = r.get("hide")
    if h:
        T += ["## The hidden texts", "",
              f"Writer `{r['writer']}`, checker `{r['checker']}`. {h['passed_the_checker']} of {h['texts']} texts passed: the checker "
              f"missed the date three times in a row. One round was enough for {h['one_round']} texts, the longest loop took "
              f"{h['most_rounds']} rounds. A hidden text is on average {percent(h['mean_length'])} as long as the original, and "
              f"{100 * h['mean_wording_left']:.1f}% of its runs of five words are in the original.", ""]
        if "hidden" in checks and "hidden" in r["dating"]:
            c, g = checks["hidden"], r["dating"]["hidden"]
            still = c["chance"] < LEVEL
            dated = g["found"] > 3 * max(1.0, g["found_by_chance"])
            if dated and still:
                T.append(f"Hiding does not protect the backtest from this reader. It still dates {g['found']} of {g['texts']} hidden "
                         f"texts and is right in {percent(c['balanced'])} of the cases.")
            elif still:
                T.append(f"With hidden texts the reader is still right in {percent(c['balanced'])} of the cases, more often than "
                         "shuffled outcomes allow. It does not date them. This test cannot say how much of that is reading and how much is memory.")
            else:
                T.append(f"With hidden texts the reader is right in {percent(c['balanced'])} of the cases, which shuffled outcomes "
                         "reach too. Some of the fall can be lost content, because hiding removes detail.")
            T.append("")

    not_run = [name for name in ("date_only", "usual", "no_date", "told", "dating", "hidden") if name not in r["checks_run"]]
    if not_run:
        T += ["## Not run", "", ", ".join(not_run) + ".", ""]

    T += ["## What this audit cannot say", "",
          "- It tests a backtest on old texts. It says nothing about a text that the model cannot know, such as the next one.",
          "- One reader model was tested. Another model can remember more or less."]
    if v["verdict"] == "no_memory_seen":
        T.append("- No sign of memory is not proof of none. The verdict above says how often this check finds a weak memory.")
    if any(name in checks for name in ("no_date", "hidden", "told")):
        T.append("- A reader can beat a coin without memory, by reading the text. So a remedy that still beats shuffled outcomes is "
                 "not proof of memory, and the audit gives remedies no verdict.")
    if h:
        T.append("- Hiding also removes content. A lower hit rate with hidden texts is partly lost content.")
    if case["texts"] < 100:
        T.append(f"- {case['texts']} texts are few. The intervals are wide.")
    cost = r["cost"]
    if cost.get("no_model_asked"):
        T += ["", "## Cost", "", "Nothing. The answers were read from saved files and no model was asked.", ""]
    else:
        T += ["", "## Cost", "", f"Paid for model calls in this folder: ${cost['usd']:.2f}."
              + (f" The limit was ${cost['limit_usd']:.2f}." if cost.get("limit_usd") else ""), ""]
    return "\n".join(T)
