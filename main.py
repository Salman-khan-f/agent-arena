import csv
import json
import os
from datetime import date, datetime, timedelta, timezone

import market_data
import report
import universe
from colony import Colony
from config import COLONIES

STATE = "state.json"
HISTORY = "history.csv"
GROUP_HISTORY = "group_history.csv"
TRADES = "trades.csv"
MONEY = ["agents", "total_usd", "invested_usd", "recovered_usd", "profit_usd"]


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, fields, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def upsert(path, keys, fields, new):
    """Add rows, replacing any with the same keys (for example, same date)."""
    if not new:
        return
    rows = {tuple(str(r[k]) for k in keys): r for r in read_csv(path) + new}
    write_csv(path, fields, sorted(rows.values(), key=lambda r: str(r["date"])))


def totals(rows):
    out = {}
    for r in rows:
        t = out.setdefault((r["date"], r["market"]), {
            "date": r["date"], "market": r["market"], **{k: 0 for k in MONEY}})
        for k in MONEY:
            t[k] = round(t[k] + r[k], 2)
    return list(out.values())


def main():
    now = datetime.now(timezone.utc)
    state = {}
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            state = json.load(f)
    held = {a["symbol"] for c in state.values() for a in c["agents"] if a.get("symbol")}
    stocks = universe.load(keep=held)
    colonies = {m: Colony(m, cfg, universe.colony_stocks(stocks, m), state.get(m))
                for m, cfg in COLONIES.items()}

    due = [c for c in colonies.values() if c.due(now)]
    analysis, latest = {}, {}
    if due:
        wanted = {s: x for c in due for s, x in c.stocks.items()}
        starts = [date.fromisoformat(c.last_date) for c in due if c.last_date]
        since = min(starts + [now.date()]) - timedelta(days=15)
        analysis, latest = market_data.daily_by_colony(wanted, since, now)

    day_stocks = {m: universe.intraday_stocks(c.stocks) for m, c in colonies.items()}
    followed = {s for group in day_stocks.values() for s in group} | {
        a.symbol for c in colonies.values() for a in c.agents
        if a.symbol and a.symbol in stocks}
    bars = market_data.bars({s: stocks[s] for s in followed})
    prices = {s: row["price"] for d in sorted(bars) for _, rows in bars[d]
              for s, row in rows.items()}

    for m, c in colonies.items():
        mine = set(day_stocks[m])
        sessions = {}
        for d, at in bars.items():
            picked = [(t, {s: r for s, r in rows.items() if s in mine}) for t, rows in at]
            sessions[d] = [(t, rows) for t, rows in picked if rows]
        days = c.step(now, analysis.get(m, {}), latest, sessions)
        print(f"{m}: {days} new day(s), {len(c.trades)} trades, {len(c.agents)} agents, "
              f"{sum(bool(a.symbol) for a in c.agents)} holding, last day {c.last_date}")

    trades = [t for c in colonies.values() for t in c.trades]
    rows = [r for c in colonies.values() for r in c.rows]
    if trades or not os.path.exists(TRADES):
        fields = ["time", "market", "agent", "group", "concept", "action", "symbol",
                  "price", "amount_usd", "profit_usd", "reason"]
        write_csv(TRADES, fields, sorted(read_csv(TRADES) + trades,
                                         key=lambda t: datetime.fromisoformat(t["time"])))
    upsert(GROUP_HISTORY, ["date", "market", "group"],
           ["date", "market", "group"] + MONEY, rows)
    upsert(HISTORY, ["date", "market"], ["date", "market"] + MONEY, totals(rows))
    with open(STATE, "w", encoding="utf-8", newline="\n") as f:
        json.dump({m: c.to_dict() for m, c in colonies.items()}, f, indent=1)
    report.write(now, colonies, stocks, prices, analysis,
                 read_csv(TRADES), read_csv(GROUP_HISTORY))
    report.write_json("new.json", {
        "trades": [dict(t, brand=stocks.get(t["symbol"], {}).get("name", t["symbol"]))
                   for t in trades],
        "events": [e for c in colonies.values() for e in c.events]})


if __name__ == "__main__":
    main()
