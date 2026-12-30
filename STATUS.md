# Status: done

- **Tests:** `uv run pytest` gives `106 passed`, run from a clean copy without the downloaded prices.
- **Demo:** `uv run batterybid demo`, offline, about a second after install.
- **Checked:** 2026-12-30.

| # | Acceptance criterion | Evidence |
|---|---|---|
| 1 | Limits always hold | `check_limits` in `tests/test_planner.py`, on every random case |
| 2 | Plans are optimal | `test_plan_matches_an_independent_solver`, 60 random batteries and days |
| 3 | Idle when nothing pays | `test_stays_idle_when_the_spread_does_not_cover_losses_and_wear`, checked at the break-even price |
| 4 | No look-ahead | `test_forecast_and_plan_ignore_the_target_day_and_later` |
| 5 | Clock-change days | `test_clock_change_days` |
| 6 | Scored on later months against three baselines | `study/results.json`: 89.7% and 75.3% of perfect foresight, against 81.2% and 7.9% for fixed hours |
| 7 | Offline demo, labelled as made-up prices | `test_demo_page_is_self_contained_and_matches_the_study`, `test_example_prices_come_from_the_script` |

## Known gaps

- The demo week is synthetic, because the price terms limit republishing. The backtest is real.
- The lead over feeding yesterday's prices to the same planner is small and not clear of zero.
- The $20 wear cost is an assumption, and results depend strongly on it.
- Fixed quantities only: no price-dependent bids, real-time market or ancillary services.
