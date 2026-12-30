from datetime import date, datetime, timedelta, timezone

import pytest

from batterybid.planner import Battery
from batterybid.prices import clock_hours, forecast, read_prices
from batterybid.study import _score, capture, choose_fixed, fixed_for, fixed_with_skip, interval, plan_day, usable


def made_up(first, count, price=lambda d, h: float(h)):
    out = {}
    for i in range(count):
        d = first + timedelta(days=i)
        out[d] = [(h, price(d, h)) for h in clock_hours(d)]
    return out


SETTING = {"half_life": 4, "weekend": 0.5, "margin": 0.0}


def test_forecast_and_plan_ignore_the_target_day_and_later():
    target = date(2025, 6, 20)
    days = made_up(date(2025, 5, 1), 80, lambda d, h: h * 3 + d.day)
    before = plan_day(days, target, Battery(), SETTING)
    for d in days:
        if d >= target:
            days[d] = [(h, 9999.0 - 100 * h) for h, _ in days[d]]
    after = plan_day(days, target, Battery(), SETTING)
    assert before[0] == after[0]
    assert before[1].buy == after[1].buy and before[1].sell == after[1].sell
    days[target - timedelta(days=1)] = [(h, 0.0) for h in range(24)]
    assert plan_day(days, target, Battery(), SETTING)[0] != before[0]


@pytest.mark.parametrize("day, hours", [(date(2025, 3, 9), 23), (date(2025, 11, 2), 25), (date(2025, 7, 1), 24)])
def test_clock_change_days(day, hours):
    days = made_up(day - timedelta(days=30), 40)
    assert len(days[day]) == hours
    guess = forecast(days, day, 4)
    # The forecast lines up with the clock, not the position in the list.
    assert guess == pytest.approx([h for h, _ in days[day]])
    # A change day in the look-back window does no harm either.
    assert forecast(days, day + timedelta(days=1), 4) == pytest.approx(list(range(24)))
    plan = fixed_for(days[day], (10, 18), Battery())
    first = next(i for i, b in enumerate(plan.buy) if b)
    assert days[day][first][0] == 10
    assert plan.stored[-1] == pytest.approx(0, abs=1e-6)


def test_weekend_weight_and_half_life():
    saturday = date(2025, 6, 21)
    days = made_up(date(2025, 5, 1), 60, lambda d, h: 100.0 if d.weekday() >= 5 else 0.0)
    flat, split = forecast(days, saturday, 1000)[0], forecast(days, saturday, 1000, 0.25)[0]
    assert flat == pytest.approx(100 * 8 / 28, abs=1) and split > 50
    assert forecast(days, saturday, 0.001)[0] == pytest.approx(0)


def test_reader_drops_incomplete_days_and_uses_local_days(tmp_path):
    start = datetime(2025, 1, 1, 8, tzinfo=timezone.utc)  # midnight in California
    rows = [f"X,{(start + timedelta(hours=i)).isoformat()},{i}" for i in range(48) if i != 30]
    path = tmp_path / "p.csv"
    path.write_text("hub,start_utc,price\n" + "\n".join(rows))
    days = read_prices(path)["X"]
    assert list(days) == [date(2025, 1, 1)]
    assert days[date(2025, 1, 1)][0] == (0, 0.0)
    assert usable(days) == []


def test_no_history_is_an_error():
    with pytest.raises(ValueError):
        forecast({}, date(2025, 1, 1), 4)


def test_no_method_beats_perfect_foresight_on_any_day():
    import random
    rng = random.Random(3)
    days = made_up(date(2025, 1, 1), 60, lambda d, h: rng.uniform(-30, 120))
    targets = usable(days)
    pair = choose_fixed(days, targets, Battery())
    rows = _score((days, targets, Battery(), SETTING, pair))
    assert len(rows) == 32
    for r in rows:
        for m in ("planner", "yesterday", "fixed_skip", "fixed"):
            assert r[m] <= r["perfect"] + 1e-6
    # Random prices cannot be forecast, so the score must show it.
    assert capture(rows, "planner") < 0.6
    low, high = interval(rows, lambda s: capture(s, "planner"))
    assert low <= capture(rows, "planner") <= high


def test_same_prices_every_day_give_full_capture():
    days = made_up(date(2025, 4, 1), 50, lambda d, h: 10.0 if 9 <= h < 15 else 90.0 if 18 <= h < 22 else 45.0)
    rows = _score((days, usable(days), Battery(), SETTING, (9, 18)))
    assert capture(rows, "planner") == pytest.approx(1)


def test_skip_rule_looks_only_at_the_day_before():
    days = made_up(date(2025, 6, 1), 3, lambda d, h: (90.0 if h >= 18 else 10.0) if d.day == 1 else 40.0)
    assert fixed_with_skip(days, date(2025, 6, 2), (9, 18), Battery()).cycles == pytest.approx(1)
    assert fixed_with_skip(days, date(2025, 6, 3), (9, 18), Battery()).cycles == 0
