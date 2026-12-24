"""Writes the files the dashboard reads: public/live.json and public/stocks.json."""
import json
import math
import os

from config import COLONIES, COUNTRIES, GROUPS, START_CASH
from strategies import CONCEPTS, known, trend_label

FOLDER = "public"


def num(x, digits=2):
    return None if x is None or math.isnan(x) else round(x, digits)


def agent_view(a, prices, stocks):
    last = prices.get(a.symbol, a.mark) if a.symbol else None
    value = a.cash + (a.shares * last if a.symbol else 0.0)
    view = {"name": a.name, "group": a.group, "concept": a.concept,
            "value": num(value), "start": num(a.start_cash),
            "profit": num(value - a.start_cash), "closed": a.closed, "wins": a.wins,
            "symbol": a.symbol, "note": a.note}
    if a.symbol:
        x = stocks.get(a.symbol, {})
        view.update(brand=x.get("name", a.symbol), country=x.get("country"),
                    currency=x.get("currency"), entry=num(a.entry), price=num(last),
                    since=a.entry_time, change=num(last / a.entry - 1, 4))
        view["note"] = a.rules.about
    return view


def shortlists(rows):
    out = {}
    for key, rules in CONCEPTS.items():
        if rules.group == "intraday":
            continue
        scores = {s: rules.signal(r, rules.genes) for s, r in rows.items()}
        scores = {s: x for s, x in scores.items() if x is not None and x > 0}
        out[key] = sorted(scores, key=lambda s: -scores[s])[:10]
    return out


def stock_views(days, stocks):
    """Latest analysis per stock. Countries can have different latest days."""
    newest = {}
    for day in sorted(days):
        for s, row in days[day].items():
            newest[s] = (day, row)
    return {s: [stocks[s]["name"], stocks[s]["country"], stocks[s]["currency"],
                num(r["price"]), num(r["change"], 4), num(r["rsi14"], 0),
                num(r["gain6m"], 3), trend_label(r), day.isoformat()]
            for s, (day, r) in newest.items() if known(r, "price")}


def write_json(name, data):
    os.makedirs(FOLDER, exist_ok=True)
    with open(os.path.join(FOLDER, name), "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))


def write(now, colonies, stocks, prices, analysis, trades, history):
    concepts = {k: {"title": c.title, "group": c.group, "about": c.about}
                for k, c in CONCEPTS.items()}
    live = {
        "updated": now.isoformat(), "start_cash": START_CASH,
        "groups": GROUPS, "concepts": concepts,
        "countries": {k: {"name": v[0], "tz": v[2], "open": v[3], "close": v[4]}
                      for k, v in COUNTRIES.items()},
        "colonies": {m: {
            "title": COLONIES[m]["title"], "countries": COLONIES[m]["countries"],
            "stocks": len(c.stocks), "last_day": c.last_date, "money": c.money,
            "log": c.log[-30:],
            "agents": [agent_view(a, prices, stocks) for a in c.agents]}
            for m, c in colonies.items()},
        "trades": [dict(t, brand=stocks.get(t["symbol"], {}).get("name", t["symbol"]),
                        currency=stocks.get(t["symbol"], {}).get("currency", ""))
                   for t in trades[-400:]],
        "history": history,
    }
    write_json("live.json", live)

    path = os.path.join(FOLDER, "stocks.json")
    saved = {"stocks": {}, "shortlists": {}}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
    for m, days in analysis.items():
        views = stock_views(days, stocks)
        if views:
            mine = COLONIES[m]["countries"]
            saved["stocks"] = {s: v for s, v in saved["stocks"].items()
                               if v[1] not in mine}
            saved["stocks"].update(views)
            newest = {}
            for day in sorted(days)[-4:]:
                newest.update(days[day])
            saved["shortlists"][m] = shortlists(newest)
    write_json("stocks.json", saved)
