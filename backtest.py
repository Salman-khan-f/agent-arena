"""Replays the real colony code on past prices.

    python backtest.py US          daily concepts, about 3 years
    python backtest.py US bars     intraday concepts, about 60 days
Writes backtest/<colony>-<kind>.json.
"""
import json
import os
import random
import sys
from datetime import timedelta

import market_data
import universe
from colony import Colony
from config import COLONIES, START_CASH
from strategies import CONCEPTS

SEEDS = 5


def hold(rows_by_day, days):
    """Average result of buying every stock once and holding it."""
    first, last = {}, {}
    for d in days:
        for s, r in rows_by_day[d].items():
            first.setdefault(s, (d, r["price"]))
            last[s] = r["price"]
    early = days[min(10, len(days) - 1)]
    gains = [last[s] / p - 1 for s, (d, p) in first.items() if d <= early]
    return sum(gains) / len(gains)


def run(market, kind):
    stocks = universe.colony_stocks(universe.load(), market)
    if kind == "bars":
        stocks = {s: stocks[s] for s in universe.intraday_stocks(stocks)}
        sessions = market_data.bars(stocks, "60d")
        days = sorted(sessions)
        held = hold({d: {s: r for _, rows in sessions[d] for s, r in rows.items()}
                     for d in days}, days)
    else:
        close = market_data.download_daily(stocks, "5y")
        since = (close.index[-1] - timedelta(days=3 * 365)).date()
        analysis, _ = market_data.analyse(close, stocks, since)
        days = sorted(analysis)
        held = hold(analysis, days)
    group_ok = (lambda g: g == "intraday") if kind == "bars" else (lambda g: g != "intraday")
    result = {k: {"profit": [], "trades": 0, "closed": 0, "wins": 0, "deleted": 0}
              for k, c in CONCEPTS.items() if group_ok(c.group)}
    for seed in range(SEEDS):
        random.seed(seed)
        c = Colony(market, COLONIES[market], stocks)
        c.agents = [a for a in c.agents if group_ok(a.group)]
        money_in = {k: 2 * START_CASH for k in result}
        money_out = {k: 0.0 for k in result}
        for d in days:
            before = {a.name: a for a in c.agents}
            if kind == "bars":
                c.run_bars(d, sessions[d], finished=True)
                c.guard(d, d.isoformat())
            else:
                c.run_day(d, analysis)
            c.agents = [a for a in c.agents if group_ok(a.group)]
            now = {a.name for a in c.agents}
            for name, a in before.items():
                if name not in now:
                    money_out[a.concept] += a.cash
                    result[a.concept]["deleted"] += 1
            for a in c.agents:
                if a.name not in before and a.start_cash == START_CASH \
                        and a.genes == CONCEPTS[a.concept].genes:
                    money_in[a.concept] += START_CASH
        for k, r in result.items():
            total = sum(a.value() for a in c.agents if a.concept == k)
            r["profit"].append(total + money_out[k] - money_in[k])
        for t in c.trades:
            r = result[t["concept"]]
            r["trades"] += 1
            if t["action"] == "sell":
                r["closed"] += 1
                r["wins"] += t["profit_usd"] > 0
    out = {"market": market, "kind": kind, "from": str(days[0]), "to": str(days[-1]),
           "days": len(days), "stocks": len(stocks), "runs": SEEDS,
           "hold_pct": round(held * 100, 1), "concepts": {}}
    for k, r in result.items():
        pct = [p / (2 * START_CASH) * 100 for p in r["profit"]]
        out["concepts"][k] = {
            "return_pct": round(sum(pct) / SEEDS, 1),
            "low_pct": round(min(pct), 1), "high_pct": round(max(pct), 1),
            "trades": round(r["trades"] / SEEDS), "deleted": round(r["deleted"] / SEEDS, 1),
            "win_rate": round(100 * r["wins"] / r["closed"]) if r["closed"] else None}
    os.makedirs("backtest", exist_ok=True)
    with open(f"backtest/{market}-{kind}.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=1)
    return out


if __name__ == "__main__":
    chosen = [m for m in COLONIES if m in sys.argv[1:]]
    if not chosen:
        sys.exit("Choose a colony: " + ", ".join(COLONIES))
    for m in chosen:
        print(json.dumps(run(m, "bars" if "bars" in sys.argv[1:] else "daily")))
