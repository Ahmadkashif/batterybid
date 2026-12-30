"""The best charge and discharge plan for one day of known or forecast prices.

The day is a flow network. Energy enters at the hour it is bought, waits in the
battery, and leaves at the hour it is sold. Each step finds the most profitable
extra trade, which may also undo part of an earlier one, and pushes as much
energy through it as the limits allow. This is the successive shortest path
method, so the result is the true optimum and not a rule of thumb.
"""

from dataclasses import dataclass, field

EPS = 1e-7


@dataclass(frozen=True)
class Battery:
    power_mw: float = 100.0       # limit at the grid connection, both ways
    energy_mwh: float = 400.0     # energy a full battery can deliver to the grid
    efficiency: float = 0.85      # delivered energy / energy bought
    wear: float = 20.0            # cost in dollars per MWh delivered
    cycles_per_day: float = 1.0   # full discharges allowed per day

    def __post_init__(self):
        if not self.power_mw > 0 or not self.energy_mwh > 0:
            raise ValueError("power and energy must be above zero")
        if not 0 < self.efficiency <= 1:
            raise ValueError("efficiency must be above 0 and at most 1")
        if not self.wear >= 0 or not self.cycles_per_day >= 0:
            raise ValueError("wear and cycles per day cannot be negative")


@dataclass
class Plan:
    buy: list[float]    # MWh taken from the grid, by hour
    sell: list[float]   # MWh delivered to the grid, by hour
    battery: Battery = field(repr=False)

    @property
    def stored(self) -> list[float]:
        """Deliverable energy in the battery at the end of each hour."""
        level, out = 0.0, []
        for b, s in zip(self.buy, self.sell):
            level += b * self.battery.efficiency - s
            out.append(level)
        return out

    @property
    def cycles(self) -> float:
        return sum(self.sell) / self.battery.energy_mwh

    def profit(self, prices: list[float]) -> float:
        """Dollars earned at these prices, after wear."""
        if len(prices) != len(self.buy):
            raise ValueError(f"plan has {len(self.buy)} hours but {len(prices)} prices were given")
        return sum(p * (s - b) - self.battery.wear * s for p, b, s in zip(prices, self.buy, self.sell))


def _flow(prices, battery, no_buy, no_sell):
    """Energy bought and sold per hour, both in deliverable MWh."""
    n = len(prices)
    source, sink = n, n + 1
    # Each arc and its reverse sit at positions i and i ^ 1.
    tail, head, room, cost = [], [], [], []

    def arc(a, b, limit, price):
        tail.extend((a, b)); head.extend((b, a)); room.extend((limit, 0.0)); cost.extend((price, -price))

    for h, p in enumerate(prices):
        arc(source, h, 0.0 if h in no_buy else battery.power_mw * battery.efficiency, p / battery.efficiency)
        arc(h, sink, 0.0 if h in no_sell else battery.power_mw, battery.wear - p)
        if h + 1 < n:
            arc(h, h + 1, battery.energy_mwh, 0.0)
    left = battery.cycles_per_day * battery.energy_mwh
    while left > EPS:
        best = [float("inf")] * (n + 2)
        via = [-1] * (n + 2)
        best[source] = 0.0
        changed = True
        while changed:
            changed = False
            for i, a in enumerate(tail):
                if room[i] > EPS and best[a] + cost[i] < best[head[i]] - EPS:
                    best[head[i]], via[head[i]], changed = best[a] + cost[i], i, True
        if best[sink] >= -EPS:
            break
        path, node = [], sink
        while node != source:
            path.append(via[node])
            node = tail[via[node]]
        amount = min(left, min(room[i] for i in path))
        for i in path:
            room[i] -= amount
            room[i ^ 1] += amount
        left -= amount
    buy, sell = [0.0] * n, [0.0] * n
    for i in range(0, len(tail), 2):
        if tail[i] == source:
            buy[head[i]] = room[i + 1]
        elif head[i] == sink:
            sell[tail[i]] = room[i + 1]
    return buy, sell


def best_plan(prices: list[float], battery: Battery) -> Plan:
    """Most profitable plan that starts and ends the day empty."""
    if any(p != p or abs(p) == float("inf") for p in prices):
        raise ValueError("prices must be finite numbers")

    def solve(no_buy, no_sell):
        buy, sell = _flow(prices, battery, no_buy, no_sell)
        plan = Plan([b / battery.efficiency for b in buy], sell, battery)
        for h in range(len(prices)):
            if buy[h] > EPS and sell[h] > EPS:
                # Very negative prices reward buying and selling at once, which
                # one battery cannot do. Try each direction and keep the better.
                options = solve(no_buy | {h}, no_sell), solve(no_buy, no_sell | {h})
                return max(options, key=lambda o: o.profit(prices))
        return plan

    return solve(frozenset(), frozenset())


def fixed_plan(hours: int, charge_from: int, sell_from: int, battery: Battery) -> Plan:
    """Same hours every day: fill from one hour, empty from a later one."""
    if not 0 <= charge_from < sell_from:
        raise ValueError("charging must start before selling")
    buy, sell = [0.0] * hours, [0.0] * hours
    level = 0.0
    goal = min(1.0, battery.cycles_per_day) * battery.energy_mwh
    for h in range(charge_from, min(sell_from, hours)):
        add = min(battery.power_mw * battery.efficiency, goal - level)
        buy[h], level = add / battery.efficiency, level + add
    for h in range(sell_from, hours):
        sell[h] = min(battery.power_mw, level)
        level -= sell[h]
    if level > EPS:  # not enough hours left to sell: buy less, latest hours first
        for h in reversed(range(charge_from, min(sell_from, hours))):
            cut = min(buy[h] * battery.efficiency, level)
            buy[h] -= cut / battery.efficiency
            level -= cut
    return Plan(buy, sell, battery)
