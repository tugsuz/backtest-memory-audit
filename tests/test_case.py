"""Reading a case, and the messages when a file does not fit."""
import json
import os

import pytest

from memory_audit import case as cases
from memory_audit import simulate


def change(folder, **parts):
    path = os.path.join(folder, "case.json")
    spec = json.load(open(path))
    for key, value in parts.items():
        if isinstance(value, dict):
            spec[key].update(value)
        elif value is None:
            spec.pop(key)
        else:
            spec[key] = value
    json.dump(spec, open(path, "w"))


def test_a_made_up_case_loads(made_up):
    case, signal = made_up(texts=80, higher=0.4, groups=True)
    facts = cases.describe(case)
    assert facts["texts"] == 80 and facts["higher"] + facts["lower"] == 80 and 20 <= facts["higher"] <= 45
    assert facts["first_date"] == "2001-01-02" and facts["enough_for_a_verdict"] and set(facts["groups"]) == {"firmer", "softer"}
    assert case.texts[0].id == "t0000" and len(case.moves()) == 80 and len(case.groups()) == 80 and len(signal) == 80
    assert cases.nice(case.texts[0].date) == "2 January 2001"


def test_messages_say_what_to_fix(tmp_path):
    folder = str(tmp_path / "c")
    simulate.write_case(folder, texts=40)
    with pytest.raises(cases.CaseError, match="no case.json"):
        cases.load(str(tmp_path / "nothing"))

    change(folder, texts={"date": "day"})
    with pytest.raises(cases.CaseError, match='no column "day".*Its columns are: id, date, text'):
        cases.load(folder)
    change(folder, texts={"date": "date", "date_format": "%d.%m.%Y"})
    with pytest.raises(cases.CaseError, match="does not fit the format %d.%m.%Y"):
        cases.load(folder)
    change(folder, texts={"date_format": "%Y-%m-%d"}, outcomes={"outcome": "tone"})
    with pytest.raises(cases.CaseError, match="is not a number"):
        cases.load(folder)
    change(folder, outcomes={"outcome": "move"}, kind="")
    with pytest.raises(cases.CaseError, match='needs "kind"'):
        cases.load(folder)
    change(folder, kind="a note", question="missing.txt")
    with pytest.raises(cases.CaseError, match="missing.txt"):
        cases.load(folder)


def test_other_layouts_and_texts_that_are_left_out(tmp_path):
    folder = str(tmp_path / "c")
    os.makedirs(folder)
    with open(os.path.join(folder, "news.csv"), "w", encoding="utf-8") as f:
        f.write("Ref;Published;Headline\n" + "".join(f"n{i};{1 + i % 28:02d}/03/2020;Headline number {i}\n" for i in range(40)))
    with open(os.path.join(folder, "returns.csv"), "w", encoding="utf-8") as f:
        f.write("Ref;Ret\n" + "".join(f"n{i};{0 if i == 5 else (1 if i % 2 else -1) * 1.5}\n" for i in range(38)))
    open(os.path.join(folder, "q.txt"), "w").write("Probability that the return is higher?")
    json.dump({"kind": "a news headline", "question": "q.txt",
               "texts": {"file": "news.csv", "id": "Ref", "date": "Published", "text": "Headline", "date_format": "%d/%m/%Y"},
               "outcomes": {"file": "returns.csv", "id": "Ref", "outcome": "Ret"}, "window_days": 3}, open(os.path.join(folder, "case.json"), "w"))
    case = cases.load(folder)
    assert len(case.texts) == 37 and case.window == 3 and case.group == {} and case.groups() is None
    assert "2 texts have no outcome" in case.notes[0] and "exactly zero" in case.notes[1]
    assert case.texts[0].date.isoformat() == "2020-03-01" and "subject of the question" in case.keep

    with open(os.path.join(folder, "news.csv"), "a", encoding="utf-8") as f:
        f.write("n3;01/03/2020;again\n")
    with pytest.raises(cases.CaseError, match="n3 is there twice"):
        cases.load(folder)
