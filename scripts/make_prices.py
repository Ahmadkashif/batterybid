"""Write 36 days of made-up hourly prices, so the demo works offline.

The daily shape (cheap midday, dear evening) and its numbers are written by
hand. No market data is read or copied. The seed is fixed, so the file is
always the same.
"""

import csv
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "examples/made-up-prices.csv"
SHAPE = [44, 42, 41, 41, 43, 48, 54, 45, 28, 18, 14, 12, 12, 13, 17, 26, 41, 56, 66, 64, 59, 54, 49, 46]
START = datetime(2026, 1, 5, 8, tzinfo=timezone.utc)  # midnight in California


def main() -> None:
    rng = random.Random(39)
    level, sun = 0.0, 0.0
    rows = []
    for day in range(36):
        level = 0.7 * level + rng.gauss(0, 5)               # dear and cheap spells
        sun = 0.5 * sun + rng.gauss(0, 0.25)                # cloudy days flatten the midday dip
        dip = min(1.3, max(0.0, 1 + sun))
        noise = 0.0
        for hour, base in enumerate(SHAPE):
            noise = 0.6 * noise + rng.gauss(0, 2)
            price = 45 + (base - 45) * (dip if base < 40 else 1) + level + noise
            rows.append(["MADE_UP_HUB", (START + timedelta(days=day, hours=hour)).isoformat(), f"{price:.2f}"])
    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["hub", "start_utc", "price"])
        writer.writerows(rows)
    print(f"{len(rows)} made-up hours in {OUT}")


if __name__ == "__main__":
    main()
