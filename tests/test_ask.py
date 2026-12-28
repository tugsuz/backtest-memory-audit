"""Prompts, versions and the reading of answers."""
import datetime

from memory_audit import ask


def test_reading_answers():
    assert ask.percent("HIGHER: 72%") == 72 and ask.percent("**HIGHER:** 7.5") == 7.5
    assert ask.percent("HIGHER: 720") is None and ask.percent("50") is None and ask.percent("HIGHER: \u2212") is None
    assert ask.day("DATE: 2013-07-31") == datetime.date(2013, 7, 31) and ask.day("DATE: 2013-06-31") == datetime.date(2013, 6, 30)
    assert ask.day("none") is None and ask.confidence("DATE: x\nCONFIDENCE: 85") == 85 and ask.confidence("") is None
    assert ask.clues("DATE: 2001-01-01\nCLUES: the rate\nand the year") == "the rate\nand the year" and ask.clues("") == "not given"
    assert ask.found(datetime.date(2001, 1, 20), datetime.date(2001, 1, 1), 21) and not ask.found(datetime.date(2001, 2, 20), datetime.date(2001, 1, 1), 21)
    assert not ask.found(None, datetime.date(2001, 1, 1), 21)


def test_versions(made_up):
    case, _ = made_up(texts=40)
    text = case.texts[3]
    assert ask.shown(text, "usual") == ask.shown(text, "told") and ask.shown(text, "usual").startswith("Release date: 17 May 2001\n\nNote 3")
    assert ask.shown(text, "date_only") == "Release date: 17 May 2001\n\nThe text is not given."
    assert ask.shown(text, "no_date") == text.text and "2001" not in ask.shown(text, "no_date")
    assert ask.shown(text, "hidden", "a hidden text") == "a hidden text"
    plain, told = ask.system(case, "usual"), ask.system(case, "told")
    assert ask.GUARD in told and ask.GUARD not in plain and told.replace(ask.GUARD, "") == plain
    assert "a note of a made-up office" in plain and case.question in plain and plain.endswith("HIGHER: x")
    assert all(ask.system(case, v) == plain for v in ("date_only", "no_date", "hidden"))


def test_an_answer_that_cannot_be_read_is_asked_once_more(made_up):
    case, _ = made_up(texts=30)
    seen = []

    def reader(model, text_id, stage, run, system, user, effort="medium"):
        seen.append((text_id, run))
        if text_id == "t0001":
            return "I cannot say" if run == 0 else "HIGHER: 61"
        return "no number" if text_id == "t0002" else "HIGHER: 30"
    got = ask.ask_version(case, reader, "any", "usual", workers=1)
    assert got["t0000"] == 30 and got["t0001"] == 61 and got["t0002"] is None
    assert ("t0001", "0.again") in seen and ("t0000", "0.again") not in seen and len(seen) == 32
