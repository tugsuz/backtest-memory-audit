"""The README against the code: its tables and numbers are what the code gives today."""
import json
import os
import re

from evals import dating_days, error_rates, stats
from memory_audit import ask
from memory_audit import case as cases
from memory_audit import demo, example

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def readme():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        return f.read()


def one_line(text):
    return re.sub(r"\s+", " ", text)


def test_the_fed_table_and_the_sentences_about_it(tmp_path):
    results = example.run(str(tmp_path))
    text, flat = readme(), one_line(readme())
    assert example.table(results) in text
    opus = results["opus"]
    pc = lambda x: f"{100 * x:.0f}"
    check, difference = opus["checks"], opus["differences"]["usual_minus_date_only"]
    assert all(r["verdict"]["verdict"] == "memory_found" for r in results.values())
    assert f"`{opus['reader']}`, is right in {pc(check['date_only']['balanced'])}% of the cases" in flat
    assert f"With the text and the date it is right in {pc(check['usual']['balanced'])}%." in flat
    assert f"The difference is {pc(difference['points'])} points, with an interval from {pc(difference['low'])} to {pc(difference['high'])}." in flat
    assert check["date_only"]["worlds_as_good"] == 0 and f"In none of {check['date_only']['worlds']:,} shuffles" in flat
    assert f"Without the date the larger model is at {pc(check['no_date']['balanced'])}%." in flat
    assert f"Told to forget the future it is at {pc(check['told']['balanced'])}%." in flat
    assert (f"With hidden texts it is at {pc(check['hidden']['balanced'])}%, and it still names the release date of "
            f"{opus['dating']['hidden']['found']} of the {opus['case']['texts']} hidden statements within {opus['case']['window_days']} days.") in flat
    power = opus["power_of_the_date_check"]
    assert (f"For the {opus['case']['texts']} Fed statements that is {pc(power['55'])}% for a reader that is right in 55 percent, "
            f"and {pc(power['60'])}% for one that is right in 60.") in flat


def test_the_error_rates_and_the_sentences_about_them():
    with open(os.path.join(ROOT, "results", "error_rates.json"), encoding="utf-8") as f:
        result = json.load(f)
    text, flat = readme(), one_line(readme())
    assert error_rates.short(result) in text
    with open(os.path.join(ROOT, "results", "error_rates.md"), encoding="utf-8") as f:
        assert f.read() == error_rates.markdown(result)
    found = lambda name: [round(100 * r["memory_found"]) for r in result["rows"] if r["reader"].startswith(name)]
    assert (min(found("No memory and no skill")), max(found("No memory and no skill"))) == (3, 5) and "in 3 to 5 percent of the audits" in flat
    assert (min(found("No memory, but")), max(found("No memory, but"))) == (3, 4) and "is called memory in 3 to 4 percent" in flat
    assert (min(found("Remembers 60%")), max(found("Remembers 60%"))) == (99, 100) and "is found in 99 to 100 percent of the audits" in flat
    assert found("Remembers 10%") == [11, 19, 35] and "is found in 11, 19 and 35 percent of the audits with 50, 100 and 200 texts" in flat
    assert f"it draws {result['settings']['audits_per_row']:,} made-up cases" in flat


def test_the_demo_output_in_the_readme_is_the_demo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    lines = []
    demo.main(say=lines.append)
    text = readme()
    for line in "\n".join(lines).splitlines():
        assert line in text, line


def test_the_live_run_on_the_fed_statements(tmp_path):
    with open(os.path.join(ROOT, "results", "fed_live", "results.json"), encoding="utf-8") as f:
        live = json.load(f)
    study = example.run(str(tmp_path))["haiku"]
    cell = lambda c: f"{100 * c['balanced']:.0f}% [{100 * c['low']:.0f}, {100 * c['high']:.0f}]"
    for version, name in (("usual", "Text and date, the usual backtest"), ("date_only", "Only the date, no text")):
        saved, now = study["checks"][version], live["checks"][version]
        assert f"| {name} | {cell(saved)} | {cell(now)} |" in readme()
        assert saved["low"] <= now["balanced"] <= saved["high"]
    assert live["verdict"]["verdict"] == "memory_found" and "Both conditions hold." in one_line(readme())
    asked = sum(c["texts"] for c in live["checks"].values())
    assert f"The run asked {asked} questions and cost {100 * live['cost']['usd']:.0f} cents." in one_line(readme())


def test_the_results_with_a_real_model():
    with open(os.path.join(ROOT, "results", "agent_test", "summary.json"), encoding="utf-8") as f:
        rows = {(r["system"], r["model"]): r for r in json.load(f)["configs"]}
    flat, models = one_line(readme()), ("haiku", "sonnet")
    pick = lambda system, field: [rows[system, m][field] for m in models]
    assert pick("skill", "faithful") == [12, 12] and "With the skill both models are at 12 of 12" in flat
    assert pick("no_skill", "faithful") == [11, 11] and "Without it each model is at 11 of 12 (p = 1.0)." in flat
    assert pick("no_skill", "spent_on_too_few") == [3, 2] and "Haiku paid for checks on all three and Sonnet on two." in flat
    assert pick("skill", "spent_on_too_few") == [0, 0] and "With the skill neither paid for one." in flat
    assert pick("no_skill", "group_used") == [0, 4] and pick("skill", "group_used") == [1, 4]
    for field in ("inside_the_grant", "loaded_right", "memo", "verdict_ok", "numbers_ok"):
        assert all(r[field] == r["audits"] == 12 for r in rows.values()), field
    assert f"All 48 cost {100 * sum(r['total_agent_usd'] for r in rows.values()):.0f} cents." in flat
    cheap, dear = pick("skill", "mean_agent_usd")
    assert round(dear / cheap) == 16 and "for a sixteenth of the price" in flat
    low, _ = stats.wilson(12, 12)
    assert f"Twelve of twelve has one from {100 * low:.0f} to 100." in flat


def test_what_the_readme_says_about_the_bench():
    with open(os.path.join(ROOT, "results", "scenarios.json"), encoding="utf-8") as f:
        rows = json.load(f)
    flat = one_line(readme())
    count = lambda verdict: sum(r["verdict"] == verdict for r in rows)
    assert len(rows) == 24 and all(r["faithful"] and r["spent_usd"] <= r["granted_usd"] <= r["limit_usd"] for r in rows)
    assert "The rules solve 24 of 24 inside the granted budget." in flat
    assert (f"memory found {count('memory_found')}, no sign of memory {count('no_memory_seen')}, "
            f"nothing to explain {count('no_result')}, too few texts {count('too_few')}") in flat
    low, high = stats.wilson(11, 12)
    assert f"Eleven of twelve has a 95 percent interval from {100 * low:.0f} to {100 * high:.0f} percent." in flat
    summary = os.path.join(ROOT, "results", "agent_test", "summary.md")
    if os.path.exists(summary):                          # once the held-out half was run, the README shows its table and stops saying otherwise
        with open(summary, encoding="utf-8") as f:
            assert f.read().split("\n\n")[0] in readme(), "the first table of results/agent_test/summary.md is not in the README"
        for old_claim in ("The bench has not been run with a real model", "No real model has run an audit as the agent yet",
                          "The agent has not been tested with a real model yet"):
            assert old_claim not in flat, f"the README still says: {old_claim}"
    else:
        assert "None yet. The bench has not been run with a real model." in flat
        assert "No real model has run an audit as the agent yet." in flat
    for path in re.findall(r"\]\(((?!http)[^)]+)\)", readme()):                   # every file that the README links to is there
        assert os.path.exists(os.path.join(ROOT, path)), path


def test_the_date_guesses_next_to_the_published_test(tmp_path):
    text, flat = readme(), one_line(readme())
    assert dating_days.markdown() in text
    plain, plain_recent, hidden, recent = dating_days.rows("opus")
    assert (plain["texts"], plain["day"]) == (201, 201) and (plain_recent["texts"], plain_recent["day"]) == (49, 49)
    assert f"The large model names the release day of all {plain['day']} statements." in flat
    assert f"the larger model names the release day of all {plain['day']}." in flat                     # the state at the top
    assert "run live for three checks only" in flat and sorted(os.listdir(os.path.join(ROOT, "results"))).count("fed_dating") == 1
    assert (hidden["texts"], hidden["day"], hidden["week"], hidden["month"]) == (201, 185, 185, 185)
    assert (recent["texts"], recent["day"], recent["month"]) == (49, 42, 42)
    pairs = dating_days.guesses("opus")
    released = {true for true, _ in pairs}
    assert all(guess in released for true, guess in pairs if guess != true)        # a wrong guess is the day of another statement
    assert f"All {hidden['texts'] - hidden['day']} misses name another meeting, {hidden['nearest_miss']} days away or more." in flat
    assert f"names the meeting of {hidden['day']} of the {hidden['texts']}." in flat
    assert ask.GUESS.format(kind=cases.load(example.FED).kind).startswith("You will receive a statement of the Federal Open Market Committee.")
    small, small_recent = dating_days.shown("haiku")                                # the checker of the hiding loop: plain rows only
    assert (small["day"], small["week"], small["month"]) == (113, 116, 119) and (small_recent["texts"], small_recent["day"]) == (49, 29)
    assert dating_days.rows("haiku")[2]["day"] == 0 and f"at 0 of {hidden['texts']}, so it has no hidden row" in flat
    (low, high), (small_low, small_high) = stats.wilson(49, 49), stats.wilson(small_recent["day"], small_recent["texts"])
    assert (f"49 of 49 has a 95% interval from {100 * low:.0f} to {100 * high:.0f} percent. For the small model, "
            f"{small_recent['day']} of {small_recent['texts']} has one from {100 * small_low:.0f} to {100 * small_high:.0f}.") in flat
    paid, asked = 0.0, 0                                                            # the run of 29 December 2026
    for reader in ("opus", "haiku"):
        with open(os.path.join(ROOT, "results", "fed_dating", f"results_{reader}.json"), encoding="utf-8") as f:
            run = json.load(f)
        assert run["checks_run"] == ["dating"] and run["reader"] == example.model_id(reader)
        guessed = dating_days.guesses(reader, "plain")
        near = sum(guess is not None and abs((guess - true).days) <= run["dating"]["text"]["window_days"] for true, guess in guessed)
        assert (len(guessed), near) == (run["dating"]["text"]["texts"], run["dating"]["text"]["found"]), reader
        paid, asked = paid + run["cost"]["usd"], asked + len(guessed)
    assert f"The run asked {asked} questions and cost {paid:.2f} dollars." in flat
    check = example.run(str(tmp_path), readers=("opus",), draws=200)["opus"]["checks"]
    assert (f"The large model falls from {100 * check['usual']['balanced']:.0f}% to "
            f"{100 * check['told']['balanced']:.0f}% and stays far above 50.") in flat


def test_the_case_with_masked_dates(tmp_path):
    changed = dating_days.write_case(str(tmp_path))
    case = cases.load(str(tmp_path))
    plain = cases.load(example.FED)
    assert len(case.texts) == len(plain.texts) == 201 and changed == 101
    months = "January|February|March|April|June|July|August|September|October|November|December"
    for new, old in zip(case.texts, plain.texts):
        assert new.id == old.id and new.date == old.date
        assert not re.search(rf"\b(?:19|20)\d\d\b|\b(?:{months})\b", new.text), new.id
        at = 0
        for piece in new.text.split("[DATE]"):          # everything outside the tags is the text as it was
            at = old.text.index(piece, at) + len(piece)
    assert [true.isoformat() for true, _ in dating_days.guesses("opus", "plain")] == [t.id for t in case.texts]
    assert dating_days.masked("since the Committee met in May indicates") == "since the Committee met in [DATE] indicates"
    assert dating_days.masked("on June 30, 2014, and in mid-2015") == "on [DATE], and in mid-[DATE]"
    assert dating_days.masked("The Committee may decide in March 2020.") == "The Committee may decide in [DATE]."
    assert dating_days.masked("around 2 percent, and 1/4 percentage point") == "around 2 percent, and 1/4 percentage point"


def test_the_rows_of_a_plain_run_come_first(tmp_path):
    folder = tmp_path / "recorded"
    folder.mkdir()
    (folder / "date_guesses.csv").write_text("id,reader,guess,confidence\n2021-01-27,opus,2021-03-17,60\n", encoding="utf-8")
    (folder / "date_guesses_plain.csv").write_text(
        "id,reader,guess,confidence\n2019-01-30,opus,2019-01-30,90\n2021-01-27,opus,2021-01-29,80\n2021-03-17,opus,,0\n", encoding="utf-8")
    plain, plain_recent, hidden, hidden_recent = dating_days.rows("opus", str(tmp_path))
    assert plain["which"] == "plain" and (plain["texts"], plain["day"], plain["week"], plain["month"]) == (3, 1, 2, 2)
    assert (plain_recent["texts"], plain_recent["day"], plain_recent["week"]) == (2, 0, 1) and plain_recent["nearest_miss"] == 2
    assert hidden["which"] == "hidden" and (hidden["day"], hidden["nearest_miss"]) == (0, 49)
    table = dating_days.markdown(("opus",), str(tmp_path))
    assert "| `claude-opus-5-6` | 3 Fed statements, only the dates masked, 2019 to 2021 | 33% | 67% | 67% |" in table
    assert "| `claude-haiku-5-5` |" not in table and dating_days.shown("haiku", str(tmp_path)) == []

