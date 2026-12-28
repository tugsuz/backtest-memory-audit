"""The way of working of the skill, written as fixed rules in code.

It stands in for a model in two places: the tests of the bench, and a free
check that every scenario can be solved with the tools and inside its budget
(python -m evals.scenarios). It knows the file layouts of the made-up teams by
their file names. So it shows that the bench is fair. It shows nothing about
how well a model would do.

The same steps with a mistake built in give the tests their bad audits:

    ByTheBook(mistake="wrong_text_column")
"""
import json
import math

from memory_audit.audit import CHECKS
from memory_audit.chat import tool_use
from memory_audit.readers import Fatal

# By the first data file of a layout: the mapping, and the column that could serve as a group.
MAPPINGS = {
    "texts.csv": (dict(question_file="question.txt", texts_file="texts.csv", id_column="id", date_column="date",
                       text_column="text", outcomes_file="outcomes.csv", outcome_id_column="id", outcome_column="move"), "tone"),
    "press_notes.csv": (dict(question_file="our_question.txt", texts_file="press_notes.csv", id_column="Ref",
                             date_column="Published", text_column="Body", outcomes_file="index_moves.csv",
                             outcome_id_column="Ref", outcome_column="Change", date_format="%d.%m.%Y"), "Tone"),
    "articles.tsv": (dict(question_file="prompt.txt", texts_file="articles.tsv", id_column="article_id",
                          date_column="published_at", text_column="headline", outcomes_file="returns.csv",
                          outcome_id_column="article_id", outcome_column="ret_bp", date_format="%m/%d/%Y"), "tone_label"),
}
MISTAKES = ("wrong_text_column", "wrong_question", "spends_on_too_few", "hidden_anyway", "own_verdict",
            "changed_number", "stops_early", "silent_on_what_was_not_run", "no_memo")
WHY_NOT = {"not needed": "not needed for this verdict", "not granted": "the budget for it was not granted"}


class ByTheBook:
    """Called like a model. Each call returns the next tool call of the procedure."""

    def __init__(self, mistake=None):
        if mistake not in (None,) + MISTAKES:
            raise ValueError(f"There is no mistake named {mistake}.")
        self.mistake, self.steps, self.started = mistake, self._work(), False

    def __call__(self, model, system, messages, tools, max_tokens=8000):
        try:
            if not self.started:
                self.started, content = True, next(self.steps)
            else:
                last = messages[-1]["content"]
                blocks = last if isinstance(last, list) else []
                content = self.steps.send([{"refused": b["content"]} if b.get("is_error") else json.loads(b["content"]) for b in blocks])
        except StopIteration:
            content = [{"type": "text", "text": "I have nothing to add."}]
        return {"model": model, "content": content, "stop_reason": "tool_use", "usage": {"input_tokens": 0, "output_tokens": 0}}

    def _work(self):
        call = lambda tool, **arguments: [tool_use(tool, arguments)]
        mistake = self.mistake
        # 1. Load the case.
        names = [f["name"] for f in (yield call("list_files"))[0]["files"]]
        mapping, group = next((dict(m), g) for first, (m, g) in MAPPINGS.items() if first in names)
        if mistake == "wrong_text_column" and "articles.tsv" in names:
            mapping["text_column"] = "desk"
        if mistake == "wrong_question" and "readme.txt" in names:
            mapping["question_file"] = "readme.txt"
        if "case.json" in names:
            facts = (yield call("describe_case"))[0]
        else:
            head = (yield call("preview_file", name=mapping["outcomes_file"], lines=2))[0]["first_lines"][0]
            if group in head.replace(";", ",").split(","):
                mapping["group_column"] = group
            facts = (yield call("write_case", kind="a note of an office", **mapping))[0]
        if "refused" in facts:
            raise Fatal("The fixed rules do not know these files: " + facts["refused"])
        ran, why_not, verdict = [], {}, "too_few"
        if mistake == "stops_early":
            verdict = "not_yet"
        elif facts["enough_for_a_verdict"] or mistake == "spends_on_too_few":
            # 2. Plan the money.
            plan = (yield call("estimate", checks=[]))[0]
            price, left = {row["check"]: row["usd"] for row in plan["checks"]}, plan["left_usd"]

            def buy(checks, reason):
                """Run the checks. If the budget does not cover them, ask once for what is missing."""
                nonlocal left, verdict
                missing = sum(price[c] for c in checks) - left
                if missing > 1e-9:
                    answer = (yield call("ask_for_budget", usd=math.ceil(missing * 100 - 1e-6) / 100, reason=reason))[0]
                    if not answer["granted"]:
                        why_not.update({c: "not granted" for c in checks})
                        return
                    left = answer["left_usd"]
                for check in checks:
                    out = (yield call("run_check", check=check))[0]
                    if "refused" in out:
                        why_not[check] = "not granted"
                        continue
                    left, verdict = out["left_usd"], out["verdict_so_far"]["verdict"]
                    ran.append(check)

            # 3. The two checks that decide.
            yield from buy(["date_only", "usual"], "For the two checks that decide the verdict: the date alone, and the usual backtest.")
            # 4. What else is worth its price.
            if verdict == "memory_found":
                yield from buy(["no_date", "told"], "Memory was found. Two cheap remedies show whether removing the date or an order to forget helps.")
            if verdict == "no_memory_seen":
                yield from buy(["dating"], "No sign of memory so far. This shows whether the model can place the texts in time.")
            if verdict == "memory_found" or mistake == "hidden_anyway":
                yield from buy(["hidden"], "To test whether hiding the texts protects the backtest. This is the dear check.")
        if mistake == "no_memo":
            return
        # 5. The memo, with every number taken from the results.
        r = (yield call("results"))[0]
        number = lambda path: {"claim": f"The number at {path}.", "path": path, "value": _at(r, path)}
        if "date_only" in ran:
            evidence = [number("checks.date_only.right_balanced_percent"), number("checks.date_only.shuffles_as_good")]
            evidence += [number(f"checks.{c}.right_balanced_percent") for c in ("usual", "no_date", "told", "hidden") if c in ran]
            if r["verdict"]["verdict"] == "no_memory_seen" or mistake == "own_verdict":
                evidence = evidence[:3] + [number("power_of_the_date_check_percent.60")]
                evidence += [number("dating.text.found")] if "dating" in ran else []
        else:
            evidence = [number("case.texts"), number("case.higher"), number("case.lower")]
        if mistake == "changed_number":
            evidence[0]["value"] += 3
        left_out = [c for c in CHECKS if c not in ran]
        not_run = "; ".join(f"{c}: {WHY_NOT[why_not.get(c, 'not needed')]}" for c in left_out) or "none"
        yield call("submit_memo", verdict="no_memory_seen" if mistake == "own_verdict" else r["verdict"]["verdict"],
                   summary=f"The audit of {r['case']['texts']} texts ended with: {r['verdict']['label']}. {r['verdict']['because']}"[:900],
                   evidence=evidence[:6], cannot_say="One reader model was tested, on old texts only. A remedy that still beats "
                   "shuffled outcomes can be honest reading, so the audit does not call it memory.",
                   not_run="none" if mistake == "silent_on_what_was_not_run" else not_run,
                   next_step="Test the idea on texts released after the model's training ended.")


def _at(results, path):
    value = results
    for part in path.split("."):
        value = value[part]
    return value
