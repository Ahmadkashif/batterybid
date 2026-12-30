import random

import pytest
from scipy.optimize import linprog

from batterybid.planner import Battery, best_plan, fixed_plan


def check_limits(plan, b):
    for buy, sell, level in zip(plan.buy, plan.sell, plan.stored):
        assert -1e-6 <= buy <= b.power_mw + 1e-6
        assert -1e-6 <= sell <= b.power_mw + 1e-6
        assert not (buy > 1e-6 and sell > 1e-6)
        assert -1e-6 <= level <= b.energy_mwh + 1e-6
    assert plan.stored[-1] == pytest.approx(0, abs=1e-6)
    assert plan.cycles <= b.cycles_per_day + 1e-6


def solver_profit(prices, b):
    """The same problem given to an independent linear programming solver."""
    n = len(prices)
    cost = list(prices) + [b.wear - p for p in prices]
    rows, limits = [], []
    for h in range(n):
        level = [b.efficiency * (i <= h) for i in range(n)] + [-1.0 * (i <= h) for i in range(n)]
        rows += [level, [-x for x in level]]
        limits += [b.energy_mwh, 0]
    rows.append([0] * n + [1] * n)
    limits.append(b.energy_mwh * b.cycles_per_day)
    end = [b.efficiency] * n + [-1.0] * n
    got = linprog(cost, rows, limits, [end], [0], bounds=[(0, b.power_mw)] * (2 * n), method="highs")
    assert got.status == 0
    return -got.fun


@pytest.mark.parametrize("seed", range(60))
def test_plan_matches_an_independent_solver(seed):
    rng = random.Random(seed)
    b = Battery(rng.choice([50, 100, 130]), rng.choice([90, 200, 400]), rng.uniform(0.7, 1),
                rng.choice([0, 7.5, 20]), rng.choice([0.5, 1, 1.7, 3]))
    # Above zero, so buying and selling in one hour never pays.
    prices = [rng.uniform(1, 150) for _ in range(rng.choice([23, 24, 25]))]
    plan = best_plan(prices, b)
    check_limits(plan, b)
    assert plan.profit(prices) == pytest.approx(solver_profit(prices, b), abs=1e-3)


@pytest.mark.parametrize("seed", range(15))
def test_deeply_negative_prices_never_buy_and_sell_together(seed):
    rng = random.Random(seed)
    b = Battery(100, 200, 0.8, 0, 2)
    prices = [rng.uniform(-200, 60) for _ in range(8)]
    plan = best_plan(prices, b)
    check_limits(plan, b)
    # Dropping that rule can only raise the profit.
    assert plan.profit(prices) <= solver_profit(prices, b) + 1e-3
    assert plan.profit(prices) >= 0


def test_two_hour_burning_case_worked_by_hand():
    # Buying in both hours cannot be stored past the day, so buy once and sell once.
    b = Battery(100, 100, 0.8, 0, 5)
    prices = [-100.0, -10.0]
    plan = best_plan(prices, b)
    # Buy 100 at -100 (+10000), sell 80 at -10 (-800).
    assert plan.buy == pytest.approx([100, 0])
    assert plan.sell == pytest.approx([0, 80])
    assert plan.profit(prices) == pytest.approx(9200)


def test_stays_idle_when_the_spread_does_not_cover_losses_and_wear():
    b = Battery(100, 100, 0.85, 20, 1)
    # Buying at 40 costs 47.06 per MWh delivered, plus 20 wear: break-even 67.06.
    assert best_plan([40, 67], b).profit([40, 67]) == 0
    assert best_plan([40, 68], b).profit([40, 68]) > 0


def test_flat_prices_and_zero_cycles_mean_no_trade():
    assert sum(best_plan([50] * 24, Battery(wear=0)).buy) == 0
    assert sum(best_plan([0, 500], Battery(cycles_per_day=0)).buy) == 0


def test_cannot_sell_before_buying():
    assert sum(best_plan([500, 10], Battery()).sell) == 0


def test_fixed_plan_respects_limits():
    for a in range(23):
        for s in range(a + 1, 24):
            check_limits(fixed_plan(24, a, s, Battery()), Battery())


@pytest.mark.parametrize("bad", [{"efficiency": 0}, {"efficiency": 1.1}, {"power_mw": 0}, {"wear": -1},
                                 {"efficiency": float("nan")}, {"wear": float("nan")}])
def test_bad_battery_is_an_error(bad):
    with pytest.raises(ValueError):
        Battery(**bad)


def test_missing_price_is_an_error():
    with pytest.raises(ValueError):
        best_plan([1.0, float("nan")], Battery())
