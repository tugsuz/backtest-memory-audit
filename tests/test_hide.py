"""The hiding loop with a scripted writer and checker."""
from memory_audit import hide


class Script:
    """A writer that removes one give-away word per round, and a checker that finds the date while a give-away is left."""

    def __init__(self, giveaways, copies=False):
        self.giveaways, self.copies, self.calls = list(giveaways), copies, []

    def __call__(self, model, text_id, stage, run, system, user, effort="medium"):
        self.calls.append((model, stage, str(run), system))
        if stage == "mask":
            for word in self.giveaways:
                if word in user:
                    return user.replace(word, "event_1")
            return user
        if stage == "rewrite":
            return user if self.copies else " and ".join(reversed(user.split()))        # leaves no run of five words
        if stage == "rewrite_bolder":
            return " and ".join(reversed(user.split()))
        if stage == "date_check":
            left = [word for word in self.giveaways if word in user]
            return f"DATE: 2001-05-17\nCONFIDENCE: 90\nCLUES: the word {left[0]}" if left else "DATE: 2015-01-01\nCONFIDENCE: 10\nCLUES: none"
        raise AssertionError(stage)


def test_runs_of_five_words():
    assert hide.copied("a b c d e f", "x a b c d e y") == 1 / 3
    assert hide.copied("a b c d e f", "a b c d e f") == 1.0 and hide.copied("a b c d e f", "f e d c b a") == 0.0
    assert hide.copied("a b c", "a b") == 0.0


def test_the_loop_goes_on_until_three_guesses_miss(made_up):
    case, _ = made_up(texts=40)
    text = case.texts[3]                                   # released on 17 May 2001
    script = Script(["Note", "office", "Conditions"])        # one give-away goes per round, so the third round is clean
    row = hide.hide_one(case, script, text, "the-writer", "the-checker")
    assert row["rounds"] == 3 and row["passed"] and row["id"] == text.id and row["wording_left"] == 0.0
    assert not any(word in row["text"] for word in ("Note", "office", "Conditions")) and "event_1" in row["text"]
    stages = [(stage, run) for _, stage, run, _ in script.calls]
    assert stages == [("mask", "1"), ("rewrite", "1"), ("date_check", "1.1"),
                      ("mask", "2"), ("rewrite", "2"), ("date_check", "2.1"),
                      ("mask", "3"), ("rewrite", "3"), ("date_check", "3.1"), ("date_check", "3.2"), ("date_check", "3.3")]
    models = {stage: model for model, stage, _, _ in script.calls}
    assert models == {"mask": "the-writer", "rewrite": "the-writer", "date_check": "the-checker"}
    first_mask, second_mask = script.calls[0][3], script.calls[3][3]
    assert "17 May 2001" in first_mask and "a note of a made-up office" in first_mask and case.keep in first_mask
    assert second_mask.startswith("You have already tried to hide this text") and "the word office" in second_mask


def test_too_much_of_the_old_wording_asks_for_a_bolder_rewrite(made_up):
    case, _ = made_up(texts=40)
    script = Script([], copies=True)
    row = hide.hide_one(case, script, case.texts[0], "w", "c")
    assert [stage for _, stage, _, _ in script.calls][:3] == ["mask", "rewrite", "rewrite_bolder"] and row["rounds"] == 1
    assert script.calls[2][3].startswith(hide.BOLDER) and row["wording_left"] == 0.0


def test_a_text_that_cannot_be_hidden_stops_at_the_cap(made_up, monkeypatch):
    case, _ = made_up(texts=40)
    monkeypatch.setattr(hide, "ROUNDS", 4)

    def stubborn(model, text_id, stage, run, system, user, effort="medium"):
        return "DATE: 2001-01-02\nCONFIDENCE: 99\nCLUES: everything" if stage == "date_check" else user + " and more"
    row = hide.hide_one(case, stubborn, case.texts[0], "w", "c")
    assert row["rounds"] == 4 and row["passed"] is False


def test_hide_all_gives_one_row_per_text(made_up):
    case, _ = made_up(texts=35)
    rows = hide.hide_all(case, Script([]), "w", "c", workers=4)
    assert set(rows) == {t.id for t in case.texts} and all(r["passed"] and r["rounds"] == 1 for r in rows.values())
