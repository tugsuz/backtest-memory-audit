"""The live client with a stand-in for the API: saved answers, the dollar limit, a stopped run."""
import json
import os

import pytest

from memory_audit import readers


def sender(log):
    def send(model, system, user, effort, key):
        log.append((model, user))
        return f"HIGHER: {60 + len(log) % 30}", 1000, 200
    return send


def test_an_answer_is_paid_once(tmp_path):
    log = []
    live = readers.Live(str(tmp_path), "the-key", 1.0, sender(log))
    a = live("haiku", "t1", "ask_usual", 0, "system", "text one")
    assert live("haiku", "t1", "ask_usual", 0, "system", "text one") == a and len(log) == 1
    live("haiku", "t1", "ask_usual", 0, "system", "another text")                  # another prompt is another question
    live("sonnet", "t1", "ask_usual", 0, "system", "text one")                     # and another model too
    assert len(log) == 3 and log[0][0] == readers.HAIKU
    assert abs(live.total() - (2 * (1000 * 0.10 + 200 * 0.50) + 1000 * 2.0 + 200 * 10.0) / 1e6) < 1e-12
    assert live.has("haiku", "t1", "ask_usual", 0, "system", "text one") and not live.has("haiku", "t2", "ask_usual", 0, "system", "text one")

    saved = open(os.path.join(str(tmp_path), "cache.jsonl")).read()
    assert "the-key" not in saved and len(saved.splitlines()) == 3 and json.loads(saved.splitlines()[0])["stage"] == "ask_usual"

    again = readers.Live(str(tmp_path), "the-key", 1.0, sender(log))                # a new start reads the file
    assert again("haiku", "t1", "ask_usual", 0, "system", "text one") == a and len(log) == 3 and again.total() == live.total()


def test_a_cut_last_line_does_not_break_the_next_start(tmp_path):
    log = []
    live = readers.Live(str(tmp_path), "k", 1.0, sender(log))
    live("haiku", "t1", "ask_usual", 0, "s", "u")
    with open(os.path.join(str(tmp_path), "cache.jsonl"), "a") as f:
        f.write('{"key": "cut in the mid')
    again = readers.Live(str(tmp_path), "k", 1.0, sender(log))
    again("haiku", "t2", "ask_usual", 0, "s", "u")
    lines = open(os.path.join(str(tmp_path), "cache.jsonl")).read().splitlines()
    assert len(lines) == 3 and json.loads(lines[2])["id"] == "t2" and len(readers.Live(str(tmp_path), "k", 1.0).saved) == 2


def test_the_limit_stops_new_calls_and_keeps_old_answers(tmp_path):
    log = []
    live = readers.Live(str(tmp_path), "k", 0.0005, sender(log))
    for i in range(3):                                                             # 0.0002 dollars each on the small model
        live("haiku", f"t{i}", "ask_usual", 0, "s", "u")
    with pytest.raises(readers.OverBudget, match="limit"):
        live("haiku", "t9", "ask_usual", 0, "s", "u")
    assert live("haiku", "t0", "ask_usual", 0, "s", "u") and len(log) == 3


def test_cost_per_call_comes_from_what_was_paid(tmp_path):
    live = readers.Live(str(tmp_path), "k", 1.0, sender([]))
    assert live.mean_cost("ask_usual", readers.HAIKU) is None
    for i in range(10):
        live("haiku", f"t{i}", "ask_date_only", 0, "s", "u")
    assert abs(live.mean_cost("ask_usual", readers.HAIKU) - 0.0002) < 1e-12        # the same kind of step
    assert live.mean_cost("date_text", readers.HAIKU) is None and live.mean_cost("ask_usual", readers.OPUS) is None
    assert readers.model_id("opus") == "claude-opus-5-6" and readers.model_id("my-model") == "my-model"
