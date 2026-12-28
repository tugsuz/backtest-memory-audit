"""The audit on the saved answers of the Fed study gives the numbers that the study published."""
import pytest

from memory_audit import example, report

PUBLISHED = {     # balanced hit rate in percent, from forecast/results.txt of too-good-to-trade
    "opus": {"usual": 94.2, "date_only": 93.9, "no_date": 92.6, "hidden": 89.0, "told": 82.9},
    "haiku": {"usual": 71.9, "date_only": 72.6, "no_date": 63.8, "hidden": 47.6, "told": 64.4},
}


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    return example.run(str(tmp_path_factory.mktemp("fed")), draws=2000)


def test_hit_rates_match_the_study(results):
    for reader, rows in PUBLISHED.items():
        for version, value in rows.items():
            assert round(100 * results[reader]["checks"][version]["balanced"], 1) == value, (reader, version)
    large = results["opus"]
    assert large["case"]["texts"] == 201 and large["case"]["higher"] == 87 and large["case"]["lower"] == 114
    assert large["case"]["groups"] == {"cut": 24, "hold": 136, "raise": 41}
    assert large["differences"]["usual_minus_date_only"]["other_direction"] == 6


def test_both_readers_have_memory_and_hiding_stops_only_the_small_one(results):
    large, small = results["opus"], results["haiku"]
    assert large["verdict"]["verdict"] == "memory_found" and small["verdict"]["verdict"] == "memory_found"
    assert large["dating"]["hidden"]["found"] == 185 and large["dating"]["hidden"]["right_year"] == 197
    assert small["dating"]["hidden"]["found"] == 0
    assert large["hide"] == {"texts": 201, "passed_the_checker": 201, "one_round": 119, "most_rounds": 19,
                             "mean_rounds": 2.11, "mean_length": 0.843, "mean_wording_left": 0.0019}
    assert large["checks"]["hidden"]["chance"] < 0.05 and small["checks"]["hidden"]["chance"] > 0.05
    text = report.markdown(large)
    assert "Hiding does not protect the backtest from this reader. It still dates 185 of 201" in text
    assert "no model was asked" in text and "which shuffled outcomes reach too" in report.markdown(small)
    table = example.table(results)
    assert "| Only the date, no text | 94% [" in table and "73% [" in table
