"""Scores the AI analyst: what did each position do after its review?

reviews.csv keeps one line per review, with the position's gain at that moment.
Results are measured from there, so the analyst gets no credit for earlier moves.
"""
import os
from datetime import datetime

from config import TRADE_COST
from main import read_csv, write_csv

FILE = "reviews.csv"
FIELDS = ["reviewed", "agent", "symbol", "bought", "view", "headlines", "change_at_review"]
GROUPS = ["agree", "no_news", "caution", "disagree"]


def record(current, reviews, news, now, path=FILE):
    """Add reviews that are not in the file yet, and return the whole file."""
    rows = read_csv(path)
    seen = {(r["agent"], r["symbol"], r["bought"]) for r in rows}
    for key, r in reviews.items():
        agent, symbol, bought = key.split("|")
        if (agent, symbol, bought) not in seen:
            rows.append({
                "reviewed": now.isoformat(), "agent": agent, "symbol": symbol,
                "bought": bought, "view": r["view"],
                "headlines": len(news.get(symbol, {}).get("items", [])),
                "change_at_review": current[key]["change_since"]})
    if rows or not os.path.exists(path):
        write_csv(path, FIELDS, rows)
    return rows


def final_change(row, sells):
    """Price change from buying to selling, or None while the position is open."""
    bought = datetime.fromisoformat(row["bought"])
    for t in sells.get((row["agent"], row["symbol"]), []):
        if datetime.fromisoformat(t["time"]) > bought:
            amount, profit = float(t["amount_usd"]), float(t["profit_usd"])
            return amount / (amount - profit) / (1 - TRADE_COST) ** 2 - 1
    return None


def score(rows, trades, current):
    sells = {}
    for t in trades:             # oldest first
        if t["action"] == "sell":
            sells.setdefault((t["agent"], t["symbol"]), []).append(t)
    done, still = {g: [] for g in GROUPS}, {g: [] for g in GROUPS}
    for r in rows:
        group = "no_news" if r["view"] == "agree" and not int(r["headlines"]) else r["view"]
        start = 1 + float(r["change_at_review"])
        end = final_change(r, sells)
        position = current.get(f"{r['agent']}|{r['symbol']}|{r['bought']}")
        if end is not None:
            done[group].append((1 + end) / start - 1)
        elif position:
            still[group].append((1 + position["change_since"]) / start - 1)

    def average(values):
        return round(sum(values) / len(values), 4) if values else None

    return {g: {"open": len(still[g]), "open_avg": average(still[g]),
                "closed": len(done[g]), "closed_avg": average(done[g]),
                "rose": sum(x > 0 for x in done[g])} for g in GROUPS}
