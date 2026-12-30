"""Download hourly day-ahead prices from the California ISO's public OASIS service.

One request per month, one at a time, with a pause between requests. Months
already in data/raw are skipped, so an interrupted run can be started again.
The service keeps about 39 months, so old months stop being available.
The result is data/prices.csv with one row per hub and hour.
"""

import argparse
import csv
import io
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HUBS = ["TH_NP15_GEN-APND", "TH_SP15_GEN-APND"]
PACIFIC = ZoneInfo("America/Los_Angeles")
URL = "https://oasis.caiso.com/oasisapi/SingleZip"
DATA = Path(__file__).resolve().parents[1] / "data"


def months(first: str, last: str):
    y, m = map(int, first.split("-"))
    while f"{y}-{m:02d}" <= last:
        nxt = (y + m // 12, m % 12 + 1)
        yield date(y, m, 1), date(*nxt, 1)
        y, m = nxt


def gmt(day: date) -> str:
    local = datetime(day.year, day.month, day.day, tzinfo=PACIFIC)
    return local.astimezone(timezone.utc).strftime("%Y%m%dT%H:%M-0000")


def rows_in(blob: bytes) -> list[dict]:
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        name = z.namelist()[0]
        if not name.endswith(".csv"):
            raise ValueError(z.read(name)[:600].decode("utf-8", "replace"))
        return [r for r in csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8")) if r["LMP_TYPE"] == "LMP"]


def fetch(start: date, end: date, pause: float) -> bytes:
    query = {
        "resultformat": 6, "queryname": "PRC_LMP", "version": 12, "market_run_id": "DAM",
        "node": ",".join(HUBS), "startdatetime": gmt(start), "enddatetime": gmt(end),
    }
    request = urllib.request.Request(
        f"{URL}?{urllib.parse.urlencode(query, safe=',:')}", headers={"User-Agent": "batterybid-fetch/0.1"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=120) as reply:
                blob = reply.read()
            rows_in(blob)
            return blob
        except Exception as error:  # busy server: wait longer, then give up
            print(f"  {start}: {error}", flush=True)
            if attempt == 3:
                raise
            time.sleep(pause * 4 * (attempt + 1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", default="2023-10")
    parser.add_argument("--last", default="2026-11")
    parser.add_argument("--pause", type=float, default=6.0, help="seconds between requests")
    args = parser.parse_args()
    raw = DATA / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    out = {}
    for start, end in months(args.first, args.last):
        path = raw / f"{start:%Y-%m}.zip"
        if not path.exists():
            path.write_bytes(fetch(start, end, args.pause))
            print(f"{start:%Y-%m} saved", flush=True)
            time.sleep(args.pause)
        for r in rows_in(path.read_bytes()):
            out[(r["NODE"], r["INTERVALSTARTTIME_GMT"])] = r["MW"]
    with (DATA / "prices.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["hub", "start_utc", "price"])
        writer.writerows((hub, start, price) for (hub, start), price in sorted(out.items()))
    print(f"{len(out)} hourly prices in {DATA / 'prices.csv'}")


if __name__ == "__main__":
    main()
