# batterybid

A grid battery earns money by charging when power is cheap and selling when it is dear, but its day-ahead plan is due before the prices are known. batterybid forecasts tomorrow's hourly prices from past days, finds the exact best plan for that forecast within the battery's limits, and shows how much of the possible profit that plan really earned.

![Demo page: a made-up day's forecast, price, trades and stored energy, then the backtest on real prices](demo/screenshot.png)

## Quick start

```sh
uv run batterybid demo          # offline, writes demo/index.html
```

The week shown in the demo uses **synthetic data**: prices written by `scripts/make_prices.py`. It shows how the tool works and proves nothing about its quality. The results below come from real prices.

Plan a day from your own prices (a CSV with `hub`, `start_utc` and `price`):

```sh
uv run batterybid plan examples/made-up-prices.csv --power 100 --energy 400 --efficiency 0.85 --wear 20 --cycles 1
```

Add `--json` for machine output. Days run on California local time.

## How it works

1. **Forecast.** Each hour's price is a weighted average of the same clock hour over the last 28 days, with recent days counting more. Only earlier days are read. In California, bids close at 10:00 a.m. the day before, and prices for that day before are already out by then ([ISO tariff section 30](https://www.caiso.com/documents/section-30-bid-and-self-schedule-submission-in-california-iso-markets-as-of-aug-1-2024.pdf), read 2026-12-30).
2. **Plan.** The day is a flow network: energy enters at the hour it is bought, waits, and leaves at the hour it is sold. The planner keeps adding the most profitable trade, undoing earlier ones where that helps, until nothing pays or a limit is hit. This gives the true optimum. Tests compare it with a separate linear programming solver on 60 random cases.
3. **Stay idle when it should.** Losses and wear are costs. If the forecast gap does not cover them, the plan is to do nothing.

No machine learning library or language model is used.

## Measured results

Real hourly day-ahead prices at two California hubs. Settings were chosen on 369 days up to 31 October 2024, then scored on the next 760 days, 1 November 2024 to 30 November 2026.

The battery is our example, not a real one: 100 MW, 400 MWh, 85% efficient, one cycle a day, and an **assumed** wear cost of $20 per MWh sold. Profit is after wear, as a share of what perfect knowledge of each day's prices would have earned with the same battery.

| Method | Southern California (SP15) | Northern California (NP15) |
|---|---|---|
| **batterybid** | **89.7%** | **75.3%** |
| Same planner, fed yesterday's prices | 88.2% | 74.7% |
| Fixed hours, skipped if they lost money yesterday | 83.7% | 63.3% |
| Fixed hours every day (charge from 10:00, sell from 18:00) | 81.2% | 7.9% |
| Perfect foresight, in dollars | $4,765,823 | $2,233,365 |

- **The planner beats fixed hours.** Its lead over the version that can skip is 4 to 8 points in the south and 8 to 16 in the north (95% intervals, resampling whole weeks).
- **The forecast adds little.** The lead over reusing yesterday's prices is 1.4 points in the south (interval -0.2 to 3.2) and 0.6 in the north (-1.7 to 3.2). Neither is clear of zero. Most of the gain comes from exact planning and from sitting out bad days.
- **It still loses money on some days:** 95 of 760 in the south and 118 in the north.

The wear cost matters more than any other input:

| Case, SP15 / NP15 | batterybid | Yesterday's prices | Fixed, can skip | Fixed hours |
|---|---|---|---|---|
| No wear cost | 98.1% / 94.2% | 97.3% / 92.1% | 95.9% / 88.5% | 96.0% / 89.6% |
| $20 per MWh (main) | 89.7% / 75.3% | 88.2% / 74.7% | 83.7% / 63.3% | 81.2% / 7.9% |
| $40 per MWh | 61.8% / 37.3% | 61.4% / 38.2% | 53.4% / 1.0% | loses money |

With wear at zero, fixed hours are nearly as good and a planner is hardly needed. Two-cycle and two-hour batteries are in `study/results.json`.

To run it again:

```sh
uv run python scripts/fetch_prices.py   # one request a month, about 8 minutes
uv run batterybid study                 # about 15 seconds
```

The price service keeps about 39 months, so the earliest months will stop being available.

## Limits

- **A fixed schedule, not a bid curve.** The plan is a set of quantities per hour. A real bid can also name a price, and the California market takes storage bids that include the state of charge. That can recover some of the profit lost here to forecast errors.
- **Day-ahead energy only.** Real-time prices and ancillary services are left out, and they can be a large part of a battery's income.
- **Hub prices.** A real battery is paid at its own network point, which can differ a lot. Outages, fees, taxes and the battery's own effect on prices are ignored.
- **Each day stands alone.** The battery starts and ends every day empty, so it cannot hold energy overnight. Perfect foresight here has the same limit.
- **Wear is one number.** Real wear depends on depth, temperature and age. Put in your own figure.
- One market and 25 months of scoring. This is not trading or investment advice.

## Data

The backtest uses prices from the California ISO's public OASIS service, with credit to the California ISO. None of those prices are in this repo; `scripts/fetch_prices.py` downloads them. The prices in `examples/` are made up. See [DATA_LICENSES.md](DATA_LICENSES.md).

## Licence

MIT, for the code.
