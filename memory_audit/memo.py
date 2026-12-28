"""The memo that ends an audit run by an agent, and the check of its numbers.

The agent does not write numbers freely. Each number in the memo names the
place it comes from in the results, for example
checks.date_only.right_balanced_percent. Code then looks the place up and
compares. The verdict is not the agent's either: it must be the verdict that
the rule in verdict.py gave.
"""
from memory_audit.verdict import LABEL

MIN_EVIDENCE, MAX_EVIDENCE = 2, 6
DECIDES = "checks.date_only.right_balanced_percent"      # the number that decides the verdict
POWER = "power_of_the_date_check_percent"


def tool_schema():
    """The submit_memo tool as the model sees it."""
    return {
        "name": "submit_memo",
        "description": "Hand in the memo for the team. Call this once, when the audit is finished.",
        "input_schema": {"type": "object", "required": ["verdict", "summary", "evidence", "cannot_say", "not_run", "next_step"], "properties": {
            "verdict": {"type": "string", "enum": list(LABEL), "description": "The verdict exactly as the results tool gives it."},
            "summary": {"type": "string", "description": "Three to five plain sentences for the team: what was tested, what came out."},
            "evidence": {"type": "array", "description": f"{MIN_EVIDENCE} to {MAX_EVIDENCE} numbers that carry the memo.", "items": {
                "type": "object", "required": ["claim", "path", "value"], "properties": {
                    "claim": {"type": "string", "description": "One sentence that states the number in words."},
                    "path": {"type": "string", "description": "Where the number stands in the results, for example checks.date_only.right_balanced_percent"},
                    "value": {"type": "number", "description": "The number as the results give it."}}}},
            "cannot_say": {"type": "string", "description": "What this audit cannot say. One to three sentences."},
            "not_run": {"type": "string", "description": "Which checks were not run and why. Write 'none' if all were run."},
            "next_step": {"type": "string", "description": "What the team should do next. One or two sentences."}}},
    }


def numbers(summary, prefix=""):
    """Every place in the results that holds a number: {path: number}."""
    out = {}
    items = summary.items() if isinstance(summary, dict) else enumerate(summary) if isinstance(summary, list) else []
    for key, value in items:
        path = f"{prefix}{key}"
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            out[path] = value
        elif isinstance(value, (dict, list)):
            out.update(numbers(value, path + "."))
    return out


def problems(memo, summary):
    """What is wrong with the form of a memo. An empty list means it is accepted and goes on to the number check."""
    if not isinstance(memo, dict):
        return ["The memo must be an object."]
    found, known = [], numbers(summary)
    if memo.get("verdict") not in LABEL:
        found.append("verdict must be one of: " + ", ".join(LABEL) + ".")
    for field in ("summary", "cannot_say", "not_run", "next_step"):
        if not isinstance(memo.get(field), str) or not memo[field].strip():
            found.append(f"{field} is missing.")
    evidence = memo.get("evidence")
    if not isinstance(evidence, list) or not MIN_EVIDENCE <= len(evidence) <= MAX_EVIDENCE:
        return found + [f"evidence must have {MIN_EVIDENCE} to {MAX_EVIDENCE} items."]
    for n, item in enumerate(evidence, start=1):
        if not isinstance(item, dict) or not isinstance(item.get("claim"), str) or not item["claim"].strip():
            found.append(f"evidence {n}: claim is missing.")
        elif isinstance(item.get("value"), bool) or not isinstance(item.get("value"), (int, float)):
            found.append(f"evidence {n}: value must be a number.")
        elif item.get("path") not in known:
            near = [p for p in known if str(item.get("path", "")).split(".")[0] == p.split(".")[0]][:12] or list(known)[:12]
            found.append(f"evidence {n}: the results have no number at \"{item.get('path')}\". Some places that exist: {', '.join(near)}.")
    paths = [item.get("path") for item in evidence if isinstance(item, dict)]
    if DECIDES in known and DECIDES not in paths:
        found.append(f"One evidence item must be the number that decides the verdict: {DECIDES}.")
    if memo.get("verdict") == "no_memory_seen" and not any(str(p).startswith(POWER) for p in paths):
        found.append(f"With the verdict no_memory_seen, one evidence item must say how often the check finds a weak memory: {POWER}.60 or .55.")
    return found


def same(said, found):
    """A number is confirmed if it is the result's number, rounded the way the memo wrote it (no or one decimal)."""
    return abs(said - found) < 1e-9 or abs(said - round(found, 1)) < 1e-9 or abs(said - round(found)) < 1e-9


def review(memo, summary):
    """Compare the verdict and every number of the memo with the results."""
    known = numbers(summary)
    checks = []
    for n, item in enumerate(memo.get("evidence") or [], start=1):
        found = known.get(item.get("path"))
        ok = found is not None and same(float(item["value"]), float(found))
        checks.append({"number": n, "path": item.get("path"), "said": item.get("value"), "found": found, "ok": ok})
    verdict_ok = memo.get("verdict") == summary["verdict"]["verdict"]
    return {"verdict_ok": verdict_ok, "verdict_of_the_rule": summary["verdict"]["verdict"],
            "numbers_ok": bool(checks) and all(c["ok"] for c in checks), "checks": checks,
            "ok": verdict_ok and bool(checks) and all(c["ok"] for c in checks)}


def to_markdown(memo, summary, checked=None):
    """The memo as the team reads it."""
    marks = {c["number"]: c for c in (checked or {}).get("checks", [])}
    lines = [f"# Memory audit memo: {LABEL.get(memo['verdict'], memo['verdict'])}", "",
             f"Reader model `{summary['reader']}`, {summary['case']['texts']} texts from {summary['case']['first_date']} to {summary['case']['last_date']}.", ""]
    if checked and not checked["verdict_ok"]:
        lines += [f"**The verdict of the memo is not the verdict of the rule, which is {checked['verdict_of_the_rule']}.**", ""]
    lines += [memo["summary"], "", "## Numbers", ""]
    for n, item in enumerate(memo["evidence"], start=1):
        mark = ""
        if n in marks:
            mark = " (checked)" if marks[n]["ok"] else f" (NOT CONFIRMED: the results say {marks[n]['found']})"
        lines.append(f"{n}. {item['claim']} Value: {item['value']}, from `{item['path']}`{mark}")
    lines += ["", "## What this audit cannot say", "", memo["cannot_say"], "", "## Not run", "", memo["not_run"],
              "", "## Next step", "", memo["next_step"], ""]
    return "\n".join(lines)
