"""Builds universe.json: the stocks every colony follows.

Takes the largest companies per country, then drops rarely traded stocks and
keeps only the most-traded listing of each company.
"""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import yfinance as yf

from config import COLONIES, COUNTRIES, INTRADAY_STOCKS, MIN_TURNOVER_USD

FILE = "universe.json"
MINOR = {"GBp": ("GBP", 100), "ZAc": ("ZAR", 100), "ILA": ("ILS", 100)}
FILLER = re.compile(
    r"\b(inc|incorporated|corp|corporation|co|company|plc|ag|se|sa|nv|ltd|limited|"
    r"holdings?|group|the|adr|ads|spa|ab|asa|oyj|class [a-z]|cdr|drc|brdr|"
    r"registered|shares?|unsponsored|sponsored|kgaa|aktiengesellschaft|"
    r"public|sab|de cv|and)\b")


def company_key(name):
    name = re.sub(r"\(.*?\)", " ", name.lower().replace(".", ""))
    return re.sub(r"[^a-z0-9]", "", FILLER.sub(" ", re.sub(r"[^a-z0-9 ]", " ", name)))


def largest(country, pages=2):
    exchanges = COUNTRIES[country][1]
    q = yf.EquityQuery("and", [yf.EquityQuery("eq", ["region", country]),
                               yf.EquityQuery("is-in", ["exchange"] + exchanges)])
    found = []
    for page in range(pages):
        got = yf.screen(q, sortField="intradaymarketcap", sortAsc=False,
                        size=250, offset=page * 250).get("quotes", [])
        found += got
        if len(got) < 250:
            break
    return [dict(x, country=country) for x in found]


def usd_rates(currencies):
    need = {MINOR.get(c, (c, 1))[0] for c in currencies} - {"USD"}
    data = yf.download([f"{c}USD=X" for c in need], period="5d", progress=False)["Close"]
    rates = {c: float(data[f"{c}USD=X"].dropna().iloc[-1]) for c in need
             if len(data[f"{c}USD=X"].dropna())}
    rates["USD"] = 1.0
    return rates


def build(keep=()):
    with ThreadPoolExecutor(4) as pool:
        quotes = [q for found in pool.map(largest, COUNTRIES) for q in found]
    rates = usd_rates({q.get("currency") for q in quotes if q.get("currency")})
    listings = {}
    for q in quotes:
        name = q.get("longName") or q.get("shortName")
        currency, scale = MINOR.get(q.get("currency"), (q.get("currency"), 1))
        if q.get("quoteType") != "EQUITY" or not name or currency not in rates:
            continue
        turnover = (q.get("averageDailyVolume3Month") or 0) \
            * (q.get("regularMarketPrice") or 0) / scale * rates[currency]
        if turnover < MIN_TURNOVER_USD and q["symbol"] not in keep:
            continue
        item = {"symbol": q["symbol"], "name": name, "country": q["country"],
                "currency": q["currency"], "turnover": round(turnover),
                "cap": (q.get("marketCap") or 0) / scale * rates[currency]}
        key = company_key(name) or q["symbol"]
        if key not in listings or turnover > listings[key]["turnover"]:
            listings[key] = item
    result = {}
    for country, spec in COUNTRIES.items():
        mine = sorted((x for x in listings.values() if x["country"] == country),
                      key=lambda x: -x["cap"])
        for x in mine[:spec[5]] + [y for y in mine[spec[5]:] if y["symbol"] in keep]:
            result[x.pop("symbol")] = {k: v for k, v in x.items() if k != "cap"}
    return {"built": date.today().isoformat(), "stocks": result}


def load(keep=()):
    """Read the list, refreshing it when a new month starts."""
    old = {}
    if os.path.exists(FILE):
        with open(FILE, encoding="utf-8") as f:
            old = json.load(f)
        if old["built"][:7] == date.today().isoformat()[:7]:
            return old["stocks"]
    try:
        new = build(keep)
        wanted = sum(spec[5] for spec in COUNTRIES.values())
        if len(new["stocks"]) < wanted * 0.7:
            raise ValueError(f"only {len(new['stocks'])} stocks found")
    except Exception as error:
        if not old:
            raise
        print("stock list not refreshed:", error)
        return old["stocks"]
    for s in keep:               # never lose track of a stock an agent owns
        if s not in new["stocks"] and s in old.get("stocks", {}):
            new["stocks"][s] = old["stocks"][s]
    with open(FILE, "w", encoding="utf-8", newline="\n") as f:
        json.dump(new, f, indent=0, ensure_ascii=False)
    return new["stocks"]


def colony_stocks(stocks, market):
    countries = COLONIES[market]["countries"]
    return {s: x for s, x in stocks.items() if x["country"] in countries}


def intraday_stocks(stocks):
    """Most-traded stocks, with no country taking more than twice its fair share."""
    countries = {x["country"] for x in stocks.values()}
    cap = max(1, 2 * INTRADAY_STOCKS // len(countries))
    taken, out = {}, []
    for s in sorted(stocks, key=lambda s: -stocks[s]["turnover"]):
        c = stocks[s]["country"]
        if taken.get(c, 0) < cap and len(out) < INTRADAY_STOCKS:
            out.append(s)
            taken[c] = taken.get(c, 0) + 1
    return out


if __name__ == "__main__":
    print(len(load()), "stocks")
