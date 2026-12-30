"""Read hourly prices and forecast the next day from past days only.

A day is a list of (clock hour, price). Days have 23 or 25 hours when the
clocks change, so forecasts work by clock hour and not by position.
"""

import csv
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
Day = list[tuple[int, float]]
LOOKBACK = 28


def read_prices(path: Path) -> dict[str, dict[date, Day]]:
    """Prices per hub and local day from a CSV with hub, start_utc and price."""
    hubs = defaultdict(dict)
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            start = datetime.fromisoformat(r["start_utc"])
            if start.tzinfo is None:
                raise ValueError(f"start_utc needs a time zone: {r['start_utc']}")
            hubs[r["hub"]][start] = float(r["price"])
    out = {}
    for hub, hourly in hubs.items():
        days = defaultdict(list)
        for start in sorted(hourly):
            local = start.astimezone(PACIFIC)
            days[local.date()].append((local.hour, hourly[start]))
        out[hub] = {d: rows for d, rows in days.items() if len(rows) == hours_in(d)}
    return out


def clock_hours(day: date) -> list[int]:
    """Clock hours of a local day: 24 normally, 23 or 25 when clocks change."""
    start = datetime(day.year, day.month, day.day, tzinfo=PACIFIC).timestamp()
    nxt = day + timedelta(days=1)
    end = datetime(nxt.year, nxt.month, nxt.day, tzinfo=PACIFIC).timestamp()
    return [datetime.fromtimestamp(start + 3600 * i, PACIFIC).hour for i in range(round((end - start) / 3600))]


def hours_in(day: date) -> int:
    return len(clock_hours(day))


def forecast(days: dict[date, Day], target: date, half_life: float, weekend: float = 1.0) -> list[float]:
    """Weighted average price per clock hour over the 28 days before `target`.

    Weights halve every `half_life` days. `weekend` scales the weight of days of
    the other kind (weekday or weekend), so 1 ignores the day of the week.
    Only days before `target` are read: day-ahead prices for the day before
    are already public when bids for `target` are due.
    """
    if not half_life > 0 or not 0 <= weekend <= 1:
        raise ValueError("half life must be above 0, and the weekend weight between 0 and 1")
    total, weight = defaultdict(float), defaultdict(float)
    for back in range(1, LOOKBACK + 1):
        past = target - timedelta(days=back)
        if past not in days:
            continue
        w = 0.5 ** ((back - 1) / half_life)
        if (past.weekday() >= 5) != (target.weekday() >= 5):
            w *= weekend
        for hour, price in days[past]:
            total[hour] += w * price
            weight[hour] += w
    hours = clock_hours(target)
    if any(weight[h] == 0 for h in set(hours)):
        raise ValueError(f"no price history in the {LOOKBACK} days before {target}")
    return [total[h] / weight[h] for h in hours]
