# batterybid: spec

**User.** Someone who runs or studies a grid battery and must choose its day-ahead schedule before the prices are known.

**Core idea.** Forecast tomorrow's hourly prices from past days, find the exact best schedule for that forecast under the battery's limits, then score it at the prices that really came.

## Acceptance criteria

1. Every plan respects the power, energy, efficiency and daily cycle limits, starts and ends the day empty, and never buys and sells in the same hour.
2. For given prices the plan is optimal. It matches an independent linear programming solver.
3. The battery stays idle when no trade covers losses and wear.
4. A plan for a day never changes when prices for that day or later change.
5. Days with 23 or 25 hours are planned by clock hour.
6. On real California prices, settings are chosen on an early period and scored on later months, against perfect foresight, a tuned fixed-hours rule and copying yesterday's prices.
7. The demo runs offline on made-up prices, says so, and shows the forecast, the trades, the stored energy and the earnings.

## Out of scope

- Real-time prices, ancillary services and price-dependent bid curves.
- The battery's effect on the price, network location, taxes, fees and outages.
- Sending bids to a market.
