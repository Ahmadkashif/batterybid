"""Backtest: choose settings on the first year, score them on later months."""

import json
import math
import random
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from .planner import Battery, Plan, best_plan, fixed_plan
from .prices import LOOKBACK, forecast, read_prices

TUNE_END = date(2024, 10, 31)          # last day used to choose settings
HALF_LIVES = [0.25, 1, 2, 4, 7, 14, 1000]
WEEKENDS = [1.0, 0.5, 0.25]
MARGINS = [0.0, 5.0, 10.0]             # extra dollars per MWh a trade must promise
METHODS = ["planner", "yesterday", "fixed_skip", "fixed", "perfect"]


def plan_day(days, target, battery, setting):
    """Plan from the forecast. The margin is only a hurdle; it is not a cost."""
    guess = forecast(days, target, setting["half_life"], setting["weekend"])
    cautious = Battery(battery.power_mw, battery.energy_mwh, battery.efficiency,
                       battery.wear + setting["margin"], battery.cycles_per_day)
    plan = best_plan(guess, cautious)
    plan.battery = battery
    return guess, plan


def usable(days):
    """Days with a complete price record and a complete look-back window."""
    return [d for d in sorted(days) if all(d - timedelta(days=b) in days for b in range(1, LOOKBACK + 1))]


def choose_fixed(days, targets, battery):
    """The pair of start hours that earned most over the tuning days."""
    normal = [[p for _, p in days[d]] for d in targets if len(days[d]) == 24]
    scores = {}
    for a in range(23):
        for b in range(a + 1, 24):
            plan = fixed_plan(24, a, b, battery)
            scores[a, b] = sum(plan.profit(p) for p in normal)
    return max(scores, key=scores.get)


def fixed_for(day, pair, battery):
    """The fixed rule by clock hour, so it survives 23 and 25 hour days."""
    clock = [h for h, _ in day]
    a = next(i for i, h in enumerate(clock) if h >= pair[0])
    b = next(i for i, h in enumerate(clock) if h >= pair[1])
    return fixed_plan(len(clock), a, max(b, a + 1), battery)


def fixed_with_skip(days, target, pair, battery):
    """The fixed rule, but only when the same hours made money the day before."""
    before = days[target - timedelta(days=1)]
    if fixed_for(before, pair, battery).profit([p for _, p in before]) > 0:
        return fixed_for(days[target], pair, battery)
    idle = [0.0] * len(days[target])
    return Plan(idle, idle, battery)


def _tune(job):
    days, targets, battery, setting = job
    return sum(plan_day(days, d, battery, setting)[1].profit([p for _, p in days[d]]) for d in targets)


def choose_setting(days, targets, battery, pool):
    """Two short searches: the forecast first, then the margin."""
    grid = [{"half_life": h, "weekend": w, "margin": 0.0} for h in HALF_LIVES for w in WEEKENDS]
    totals = list(pool.map(_tune, [(days, targets, battery, s) for s in grid]))
    best = grid[totals.index(max(totals))]
    grid = [{**best, "margin": m} for m in MARGINS]
    totals = list(pool.map(_tune, [(days, targets, battery, s) for s in grid]))
    return grid[totals.index(max(totals))]


def _score(job):
    """Daily dollars for each method."""
    days, targets, battery, setting, pair = job
    copy_yesterday = {"half_life": 0.001, "weekend": 1.0, "margin": 0.0}
    out = []
    for d in targets:
        actual = [p for _, p in days[d]]
        guess, plan = plan_day(days, d, battery, setting)
        plans = {"planner": plan, "yesterday": plan_day(days, d, battery, copy_yesterday)[1],
                 "fixed_skip": fixed_with_skip(days, d, pair, battery),
                 "fixed": fixed_for(days[d], pair, battery), "perfect": best_plan(actual, battery)}
        row = {m: plans[m].profit(actual) for m in METHODS}
        row |= {"day": d, "cycles": {m: plans[m].cycles for m in METHODS},
                "abs_error": sum(abs(g - a) for g, a in zip(guess, actual)) / len(actual)}
        out.append(row)
    return out


def score(days, targets, battery, setting, pair, pool):
    chunks = [targets[i:i + 40] for i in range(0, len(targets), 40)]
    return [r for part in pool.map(_score, [(days, c, battery, setting, pair) for c in chunks]) for r in part]


def capture(rows, method):
    return sum(r[method] for r in rows) / sum(r["perfect"] for r in rows)


def interval(rows, value, draws=2000, seed=7):
    """95% interval that resamples whole weeks, because nearby days are alike."""
    weeks = defaultdict(list)
    for r in rows:
        weeks[r["day"].isocalendar()[:2]].append(r)
    weeks, rng = list(weeks.values()), random.Random(seed)
    # Sum each week once so that a draw is cheap.
    sums = [{m: sum(r[m] for r in w) for m in METHODS} for w in weeks]
    got = sorted(value(rng.choices(sums, k=len(sums))) for _ in range(draws))
    return [got[math.floor(0.025 * draws)], got[math.ceil(0.975 * draws) - 1]]


def summarise(rows):
    months = defaultdict(list)
    for r in rows:
        months[r["day"].strftime("%Y-%m")].append(r)
    return {
        "days": len(rows), "first": str(rows[0]["day"]), "last": str(rows[-1]["day"]),
        "dollars": {m: round(sum(r[m] for r in rows)) for m in METHODS},
        "capture": {m: round(capture(rows, m), 4) for m in METHODS},
        "capture_interval": {m: [round(x, 4) for x in interval(rows, lambda s, m=m: capture(s, m))]
                             for m in METHODS[:-1]},
        "planner_lead_interval": {m: [round(x, 4) for x in interval(
            rows, lambda s, m=m: capture(s, "planner") - capture(s, m))] for m in METHODS[1:-1]},
        "losing_days": {m: sum(r[m] < -0.5 for r in rows) for m in METHODS},
        "idle_days": {m: sum(r["cycles"][m] < 1e-6 for r in rows) for m in METHODS},
        "cycles_per_day": {m: round(sum(r["cycles"][m] for r in rows) / len(rows), 3) for m in METHODS},
        "forecast_mean_abs_error": round(sum(r["abs_error"] for r in rows) / len(rows), 2),
        "monthly_dollars": {k: {m: round(sum(r[m] for r in v)) for m in METHODS} for k, v in sorted(months.items())},
    }


CASES = {
    "main": Battery(),
    "no wear cost": Battery(wear=0),
    "double wear cost": Battery(wear=40),
    "two cycles a day": Battery(cycles_per_day=2),
    "two hour battery": Battery(energy_mwh=200),
}


def run(prices: Path, workers: int = 6) -> dict:
    result = {"tune_end": str(TUNE_END), "cases": {}}
    with ProcessPoolExecutor(workers) as pool:
        for hub, days in read_prices(prices).items():
            ready = usable(days)
            tune = [d for d in ready if d <= TUNE_END]
            test = [d for d in ready if d > TUNE_END]
            if not tune or not test:
                raise ValueError(f"{hub}: need days on both sides of {TUNE_END}")
            for name, battery in CASES.items():
                setting = choose_setting(days, tune, battery, pool)
                pair = choose_fixed(days, tune, battery)
                rows = score(days, test, battery, setting, pair, pool)
                result["cases"].setdefault(name, {})[hub] = {
                    "battery": vars(battery), "setting": setting, "fixed_hours": list(pair),
                    "tuning_days": len(tune), "skipped_days": (test[-1] - TUNE_END).days - len(test),
                    **summarise(rows)}
                print(name, hub, setting, pair, result["cases"][name][hub]["capture"], flush=True)
    return result


def save(result: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=1) + "\n")
