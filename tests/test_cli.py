import json
import re
import runpy
from pathlib import Path

import pytest

from batterybid.cli import main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = str(ROOT / "examples/made-up-prices.csv")


def test_plan_command_gives_a_day_that_adds_up(capsys):
    assert main(["plan", EXAMPLE, "--json", "--wear", "0"]) == 0
    got = json.loads(capsys.readouterr().out)
    hours = got["hours"]
    assert len(hours) == 24
    bought, sold = sum(h["buy_mwh"] for h in hours), sum(h["sell_mwh"] for h in hours)
    assert sold == pytest.approx(bought * 0.85, abs=0.1)
    assert got["expected_profit"] == pytest.approx(
        sum(h["forecast"] * (h["sell_mwh"] - h["buy_mwh"]) for h in hours), abs=5)


def test_high_wear_says_stay_idle(capsys):
    assert main(["plan", EXAMPLE, "--wear", "5000"]) == 0
    assert "Stay idle" in capsys.readouterr().out


@pytest.mark.parametrize("extra", [["--hub", "NOPE"], ["--day", "2001-01-01"], ["--efficiency", "2"], ["--half-life", "0"]])
def test_bad_input_is_an_error(extra, capsys):
    assert main(["plan", EXAMPLE, *extra]) == 2
    assert capsys.readouterr().err.startswith("error:")


def test_demo_page_is_self_contained_and_matches_the_study(tmp_path, capsys):
    page = tmp_path / "index.html"
    assert main(["demo", "--out", str(page)]) == 0
    text = page.read_text()
    assert not re.search(r"(src|href)=|https?://", text)
    data = json.loads(re.search(r"const D=(\{.*\});", text).group(1))
    study = json.loads((ROOT / "study/results.json").read_text())
    assert data["main"] == study["cases"]["main"]
    assert len(data["week"]) == 7
    for d in data["week"]:
        got = d["plans"]
        assert max(got["planner"]["profit"], got["fixed"]["profit"]) <= got["perfect"]["profit"] + 1
        # Profit on the page can be worked out again from what the page shows.
        for p in got.values():
            again = sum(a * (s - b) - 20 * s for a, b, s in zip(d["actual"], p["buy"], p["sell"]))
            assert again == pytest.approx(p["profit"], abs=20)


def test_example_prices_come_from_the_script(tmp_path):
    """The shipped prices are made up: the seeded script rebuilds them exactly."""
    script = runpy.run_path(str(ROOT / "scripts/make_prices.py"))
    script["main"].__globals__["OUT"] = tmp_path / "again.csv"
    script["main"]()
    assert (tmp_path / "again.csv").read_text() == Path(EXAMPLE).read_text()


def test_settings_were_chosen_before_the_scored_days():
    study = json.loads((ROOT / "study/results.json").read_text())
    for case in study["cases"].values():
        for hub in case.values():
            assert hub["first"] > study["tune_end"]
