"""Play one made-up week with the published settings and write the page."""

import json
from pathlib import Path

from .planner import Battery, best_plan
from .prices import read_prices
from .study import fixed_for, plan_day, usable

ROOT = Path(__file__).resolve().parents[2]
REAL_HUB = "TH_SP15_GEN-APND"  # whose tuned settings the demo borrows


def week(prices: Path, study: dict) -> tuple[str, list[dict]]:
    (hub, days), = read_prices(prices).items()
    case = study["cases"]["main"][REAL_HUB]
    battery = Battery(**case["battery"])
    out = []
    for d in usable(days)[-7:]:
        actual = [p for _, p in days[d]]
        guess, plan = plan_day(days, d, battery, case["setting"])
        plans = {"planner": plan, "fixed": fixed_for(days[d], case["fixed_hours"], battery), "perfect": best_plan(actual, battery)}
        out.append({
            "day": f"{d:%a} {d.day} {d:%b}", "hours": [h for h, _ in days[d]],
            "actual": [round(p, 2) for p in actual], "forecast": [round(p, 2) for p in guess],
            "plans": {k: {"buy": [round(x, 1) for x in v.buy], "sell": [round(x, 1) for x in v.sell],
                          "stored": [round(abs(x), 1) for x in v.stored], "profit": round(v.profit(actual))}
                      for k, v in plans.items()}})
    return hub, out


def run_demo(out: Path) -> int:
    study = json.loads((ROOT / "study/results.json").read_text())
    hub, days = week(ROOT / "examples/made-up-prices.csv", study)
    print(f"One week of made-up prices ({hub}). Every plan is made from earlier days only.")
    print(f"{'day':<12} {'planner':>10} {'fixed hours':>12} {'perfect':>10}")
    total = {k: sum(d["plans"][k]["profit"] for d in days) for k in ("planner", "fixed", "perfect")}
    for d in days:
        got = d["plans"]
        print(f"{d['day']:<12} {got['planner']['profit']:>10,} {got['fixed']['profit']:>12,} {got['perfect']['profit']:>10,}")
    print(f"{'total $':<12} {total['planner']:>10,} {total['fixed']:>12,} {total['perfect']:>10,}")
    print("\nSaved backtest on real California prices, share of perfect-foresight profit on later months:")
    for name, case in study["cases"]["main"].items():
        c = case["capture"]
        print(f"  {name}: planner {c['planner']:.1%}, fixed hours {c['fixed']:.1%}, copy yesterday {c['yesterday']:.1%} ({case['days']} days)")
    template = Path(__file__).with_name("page.html").read_text()
    data = json.dumps({"hub": REAL_HUB, "week": days, "main": study["cases"]["main"]}, separators=(",", ":"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template.replace("/*DATA*/null", data.replace("</", "<\\/")))
    print(f"\nwrote {out}")
    return 0
