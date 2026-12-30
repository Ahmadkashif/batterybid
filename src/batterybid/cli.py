"""Command line entry point."""

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from .planner import Battery
from .prices import clock_hours, read_prices
from .study import plan_day, run, save

DEFAULT = {"half_life": 1, "weekend": 1.0, "margin": 0.0}


def add_battery(parser):
    b = Battery()
    parser.add_argument("--power", type=float, default=b.power_mw, help="MW at the grid (default %(default)s)")
    parser.add_argument("--energy", type=float, default=b.energy_mwh, help="deliverable MWh when full (default %(default)s)")
    parser.add_argument("--efficiency", type=float, default=b.efficiency, help="delivered / bought (default %(default)s)")
    parser.add_argument("--wear", type=float, default=b.wear, help="dollars per MWh delivered (default %(default)s)")
    parser.add_argument("--cycles", type=float, default=b.cycles_per_day, help="full discharges a day (default %(default)s)")


def do_plan(args) -> int:
    hubs = read_prices(args.prices)
    if not hubs:
        raise ValueError(f"no prices in {args.prices}")
    hub = args.hub or sorted(hubs)[0]
    if hub not in hubs:
        raise ValueError(f"hub {hub} not found; the file has {', '.join(sorted(hubs))}")
    if not hubs[hub]:
        raise ValueError(f"{hub} has no complete day of prices")
    target = args.day or max(hubs[hub]) + timedelta(days=1)
    battery = Battery(args.power, args.energy, args.efficiency, args.wear, args.cycles)
    setting = {"half_life": args.half_life, "weekend": args.weekend, "margin": args.margin}
    guess, plan = plan_day(hubs[hub], target, battery, setting)
    hours = [{"hour": h, "forecast": round(p, 2), "buy_mwh": round(b, 3), "sell_mwh": round(s, 3), "stored_mwh": round(e, 3)}
             for h, p, b, s, e in zip(clock_hours(target), guess, plan.buy, plan.sell, plan.stored)]
    expected = plan.profit(guess)
    if args.json:
        print(json.dumps({"hub": hub, "day": str(target), "expected_profit": round(expected, 2), "hours": hours}, indent=1))
        return 0
    print(f"{hub}, {target}. Forecast uses earlier days only.")
    print(f"{'hour':>5} {'forecast $':>11} {'buy MWh':>9} {'sell MWh':>9} {'stored':>8}")
    for r in hours:
        print(f"{r['hour']:02d}:00 {r['forecast']:>11.2f} {r['buy_mwh']:>9.1f} {r['sell_mwh']:>9.1f} {r['stored_mwh']:>8.1f}")
    if plan.cycles < 1e-6:
        print("Stay idle: no trade covers the losses and wear.")
    print(f"Expected profit after wear: ${expected:,.0f}. The real result depends on the real prices.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="batterybid", description="Plan a battery's day-ahead charge and discharge.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("plan", help="plan one day from a price file")
    p.add_argument("prices", type=Path, help="CSV with hub, start_utc and price columns")
    p.add_argument("--hub")
    p.add_argument("--day", type=date.fromisoformat, help="day to plan, YYYY-MM-DD (default: the day after the file ends)")
    p.add_argument("--half-life", type=float, default=DEFAULT["half_life"], help="days for a past price to lose half its weight")
    p.add_argument("--weekend", type=float, default=DEFAULT["weekend"], help="weight of the other kind of day, 0 to 1")
    p.add_argument("--margin", type=float, default=DEFAULT["margin"], help="extra dollars per MWh a trade must promise")
    p.add_argument("--json", action="store_true")
    add_battery(p)

    s = sub.add_parser("study", help="run the backtest on the downloaded prices")
    s.add_argument("--prices", type=Path, default=Path("data/prices.csv"))
    s.add_argument("--out", type=Path, default=Path("study/results.json"))

    d = sub.add_parser("demo", help="play one made-up week and write demo/index.html")
    d.add_argument("--out", type=Path, default=Path("demo/index.html"))

    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            return do_plan(args)
        if args.command == "study":
            save(run(args.prices), args.out)
            print(f"wrote {args.out}")
            return 0
        from .demo import run_demo
        return run_demo(args.out)
    except (ValueError, OSError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
