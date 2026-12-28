"""The memo: its form, and the check of its verdict and numbers against the results."""
from memory_audit import memo

RESULTS = {
    "verdict": {"verdict": "memory_found", "label": "Memory found", "because": "..."},
    "case": {"texts": 201, "higher": 87, "lower": 114, "first_date": "1998-09-29", "last_date": "2026-09-16"},
    "reader": "claude-opus-5-6", "checks_run": ["date_only", "usual"],
    "checks": {"date_only": {"right_balanced_percent": 93.9, "interval_percent": [90.8, 96.6], "shuffles_as_good": 0, "shuffles": 10000},
               "usual": {"right_balanced_percent": 94.2, "interval_percent": [91.3, 96.9], "shuffles_as_good": 0, "shuffles": 10000}},
    "differences": {"usual_minus_date_only": {"points": 0.3, "interval_points": [-1.9, 2.4], "texts_with_another_direction": 6}},
    "dating": {}, "cost": {"usd": 1.55, "limit_usd": 3.0},
    "power_of_the_date_check_percent": {"55": 34.3, "60": 83.4, "65": 99.3},
}


def good(**changes):
    out = {"verdict": "memory_found", "summary": "The date alone is enough.", "cannot_say": "One model.", "not_run": "hidden: not granted.",
           "next_step": "Use newer texts.",
           "evidence": [{"claim": "Date alone.", "path": "checks.date_only.right_balanced_percent", "value": 93.9},
                        {"claim": "Usual.", "path": "checks.usual.right_balanced_percent", "value": 94}]}
    out.update(changes)
    return out


def test_every_number_has_a_path():
    known = memo.numbers(RESULTS)
    assert known["checks.date_only.right_balanced_percent"] == 93.9 and known["checks.usual.interval_percent.1"] == 96.9
    assert known["differences.usual_minus_date_only.texts_with_another_direction"] == 6 and known["case.texts"] == 201
    assert known["power_of_the_date_check_percent.60"] == 83.4 and "reader" not in known and "verdict.verdict" not in known


def test_form_of_the_memo():
    assert memo.problems(good(), RESULTS) == []
    said = lambda **changes: " ".join(memo.problems(good(**changes), RESULTS))
    assert "verdict must be one of" in said(verdict="guilty") and "cannot_say is missing" in said(cannot_say=" ")
    assert "2 to 6 items" in said(evidence=good()["evidence"][:1])
    two = good()["evidence"]
    assert "value must be a number" in said(evidence=[two[0], dict(two[1], value="94")])
    wrong_path = said(evidence=[two[0], dict(two[1], path="checks.usual.hit_rate")])
    assert 'no number at "checks.usual.hit_rate"' in wrong_path and "checks.usual.right_balanced_percent" in wrong_path
    assert "decides the verdict: checks.date_only.right_balanced_percent" in said(evidence=[two[1], dict(two[1], path="case.texts", value=201)])
    weak = said(verdict="no_memory_seen")
    assert "power_of_the_date_check_percent" in weak
    assert memo.problems(good(verdict="no_memory_seen", evidence=two + [{"claim": "Power.", "path": "power_of_the_date_check_percent.60", "value": 83.4}]), RESULTS) == []
    assert memo.problems("text", RESULTS) == ["The memo must be an object."]
    assert set(memo.tool_schema()["input_schema"]["required"]) == {"verdict", "summary", "evidence", "cannot_say", "not_run", "next_step"}


def test_numbers_may_be_rounded_the_way_a_person_writes_them():
    assert memo.same(93.9, 93.9) and memo.same(94, 93.9) and memo.same(94.0, 93.9)
    assert not memo.same(93, 93.9) and not memo.same(93.8, 93.9) and not memo.same(95, 93.9)
    assert memo.same(0, 0) and memo.same(6, 6) and not memo.same(7, 6) and memo.same(1.55, 1.55) and memo.same(2, 1.55) and not memo.same(1.4, 1.55)


def test_the_check_finds_a_wrong_number_and_a_wrong_verdict():
    fine = memo.review(good(), RESULTS)
    assert fine["ok"] and fine["verdict_ok"] and fine["numbers_ok"] and [c["ok"] for c in fine["checks"]] == [True, True]
    two = good()["evidence"]
    off = memo.review(good(evidence=[two[0], dict(two[1], value=96)]), RESULTS)
    assert not off["ok"] and off["verdict_ok"] and not off["numbers_ok"] and off["checks"][1] == {
        "number": 2, "path": "checks.usual.right_balanced_percent", "said": 96, "found": 94.2, "ok": False}
    other = memo.review(good(verdict="no_result"), RESULTS)
    assert not other["ok"] and not other["verdict_ok"] and other["numbers_ok"] and other["verdict_of_the_rule"] == "memory_found"
    text = memo.to_markdown(good(evidence=[two[0], dict(two[1], value=96)]), RESULTS, off)
    assert "# Memory audit memo: Memory found" in text and "(checked)" in text and "NOT CONFIRMED: the results say 94.2" in text
    assert "is not the verdict of the rule, which is memory_found" in memo.to_markdown(good(verdict="no_result"), RESULTS, other)
