"""Run with: python -m unittest"""
import copy
import io
import json
import os
import random
import tempfile
import unittest
import urllib.error
from datetime import date, datetime, timedelta, timezone

import alerts
import analyst
import scorecard
from agents import Agent
from colony import Colony, last_finished_day, session_end
from config import COLONIES, GROUPS
from main import totals


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


STOCKS = {f"S{i}": {"name": f"Stock {i}", "country": "in", "currency": "INR",
                    "turnover": 1e9} for i in range(12)}
D1, D2 = date(2026, 12, 23), date(2026, 12, 24)


def session(day, seed):
    """One day of made-up 15-minute bars that move enough to cause trades."""
    rnd, close = random.Random(seed), session_end("in", day)
    start = close - timedelta(minutes=375)
    prices, out = {s: 100.0 for s in STOCKS}, []
    for i in range(25):
        rows = {}
        for s in STOCKS:
            prices[s] *= 1 + rnd.gauss(0, 0.006)
            rows[s] = {"bar": i + 1, "price": prices[s], "vwap": 100.0,
                       "open_high": 100.5, "closing": i == 24, "late": i > 20}
        out.append((start + timedelta(minutes=15 * i), rows))
    return out


def day_rows(seed, base=100.0):
    rnd = random.Random(seed)
    out = {}
    for i, s in enumerate(STOCKS):
        change = rnd.uniform(-0.05, 0.05)
        out[s] = {"price": base * (1 + change), "change": change, "avg10": base,
                  "avg50": base * 0.95, "avg200": base * 0.9, "rsi14": 50.0,
                  "rsi2": rnd.uniform(0, 100), "high20": base * 1.02,
                  "gain6m": 0.1 + i / 100, "rank6m": 12 - i}
    return out


class ClockTest(unittest.TestCase):
    def test_finished_day(self):
        india, us = COLONIES["IN"], COLONIES["US"]
        self.assertEqual(last_finished_day(india, utc(2026, 12, 24, 10, 29)), D1)
        self.assertEqual(last_finished_day(india, utc(2026, 12, 24, 10, 30)), D2)
        self.assertEqual(last_finished_day(us, utc(2026, 12, 24, 21, 29)), D1)
        self.assertEqual(last_finished_day(us, utc(2026, 12, 25, 2, 50)), D2)
        self.assertEqual(last_finished_day(us, utc(2026, 7, 1, 20, 30)), date(2026, 7, 1))

    def test_colony_waits_for_its_last_exchange(self):
        self.assertEqual(last_finished_day(COLONIES["RW"], utc(2026, 12, 24, 21, 0)), D1)


class ColonyTest(unittest.TestCase):
    def new(self, state=None):
        random.seed(1)
        return Colony("IN", COLONIES["IN"], STOCKS, state)

    def test_upgrade_keeps_first_agents_and_money(self):
        old = {"counter": 1, "last_date": "2026-12-24", "invested": 100.0,
               "recovered": 0.0, "agents": [{
                   "name": "IN-1", "cash": 90.0, "shares": 0.0, "buy_price": None,
                   "start_cash": 100.0}]}
        c = self.new(old)
        self.assertEqual((c.agents[0].name, c.agents[0].concept, c.agents[0].cash),
                         ("IN-1", "dip", 90.0))
        self.assertEqual(len(c.agents), 14)
        self.assertEqual(len({a.name for a in c.agents}), 14)
        self.assertEqual(sum(m["invested"] for m in c.money.values()), 1400.0)

    def test_late_run_makes_the_same_trades(self):
        first = self.new()
        first.step(utc(2026, 12, 23, 12, 0), {D1: day_rows(1)}, {"in": D1}, {})
        state = json.dumps(first.to_dict())
        analysis = {D1: day_rows(1), D2: day_rows(2)}
        bars = {D2: session(D2, 5)}
        late = self.new(json.loads(state))
        late.step(utc(2026, 12, 24, 20, 0), analysis, {"in": D2}, copy.deepcopy(bars))
        trades, saved = [], json.loads(state)
        now = utc(2026, 12, 24, 4, 0)
        while now <= utc(2026, 12, 24, 20, 0):
            c = self.new(json.loads(json.dumps(saved)))
            done = now >= utc(2026, 12, 24, 10, 30)
            c.step(now, analysis if done else {}, {"in": D2}, copy.deepcopy(bars))
            trades += c.trades
            saved = c.to_dict()
            now += timedelta(minutes=30)
        key = lambda t: json.dumps(t, sort_keys=True)
        self.assertGreater(sum(t["group"] == "intraday" for t in trades), 2)
        self.assertEqual(sorted(trades, key=key), sorted(late.trades, key=key))

    def test_intraday_never_holds_overnight(self):
        for seed in range(20):
            c = self.new()
            c.last_date = D1.isoformat()
            c.run_bars(D2, session(D2, seed), finished=False)
            self.assertFalse([a for a in c.team("intraday") if a.symbol])

    def test_early_close_is_flattened(self):
        c = self.new()
        for seed in range(20):
            c.last_bar = None
            c.run_bars(D2, session(D2, seed)[:14], finished=True)
            self.assertFalse([a for a in c.team("intraday") if a.symbol])

    def test_split_does_not_look_like_a_loss(self):
        c = self.new()
        a = next(a for a in c.agents if a.concept == "trend")
        a.buy("S1", 1000.0, "x")
        a.mark_day = D1.isoformat()
        before = a.value()
        rows = day_rows(2)
        rows["S1"].update(price=100.0)
        c.run_day(D2, {D1: {"S1": {"price": 100.0}}, D2: rows})
        self.assertAlmostEqual(a.value(), before, places=6)
        self.assertEqual(a.symbol, "S1")

    def test_bodyguard_and_money_add_up(self):
        c = self.new()
        a = next(a for a in c.agents if a.concept == "dip")
        a.cash = 94.0
        c.run_day(D2, {D2: day_rows(3)})
        self.assertNotIn(a, c.agents)
        short = [r for r in c.rows if r["group"] == "short"][0]
        self.assertAlmostEqual(short["recovered_usd"], 94.0, delta=0.1)  # minus fees
        total = totals(c.rows)[0]
        self.assertAlmostEqual(
            total["profit_usd"],
            total["total_usd"] + total["recovered_usd"] - total["invested_usd"], places=2)

    def test_teammates_do_not_buy_the_same_stock(self):
        c = self.new()
        c.run_day(D2, {D2: day_rows(3)})
        for concept in {a.concept for a in c.agents}:
            held = [a.symbol for a in c.agents if a.concept == concept and a.symbol]
            self.assertEqual(len(held), len(set(held)))

    def test_holiday_is_skipped_after_three_checks(self):
        c = self.new()
        c.last_date = D1.isoformat()
        now = utc(2026, 12, 24, 12, 0)
        for _ in range(3):
            self.assertEqual(c.due(now), D2)
            c.step(now, {D1: day_rows(1)}, {"in": D1}, {})
        self.assertIsNone(c.due(now))
        self.assertEqual(c.last_date, D1.isoformat())

    def test_spawn_shares_cash(self):
        a = Agent("A", "dip", cash=120.0)
        child = a.spawn("B", "x")
        self.assertAlmostEqual(a.cash + child.cash, 120.0)



class ExtrasTest(unittest.TestCase):
    live = {"concepts": {"dip": {"title": "Dip buyer"}, "opening": {"title": "Opening"}},
            "colonies": {"IN": {"agents": [
                {"name": "IN-1", "symbol": "S1", "group": "short", "concept": "dip",
                 "brand": "Stock 1", "since": "t", "change": 0.01},
                {"name": "IN-2", "symbol": "S2", "group": "intraday", "concept": "opening",
                 "brand": "Stock 2", "since": "t", "change": 0.01},
                {"name": "IN-3", "symbol": None, "group": "short", "concept": "dip"}]}}}

    def test_analyst_reviews_once_a_day(self):
        now, sent = utc(2026, 12, 24, 22, 0), []
        good = {"id": "IN-1|S1|t", "view": "caution", "reason": "Weak results."}

        def send(body, key):
            sent.append(body)
            if len(sent) == 1:       # the first model is busy, so the backup answers
                raise urllib.error.HTTPError("u", 429, "busy", {}, io.BytesIO(b"busy"))
            text = json.dumps({"reviews": [good, dict(good, id="made up")]})
            return {"status": "completed", "steps": [{"type": "thought"}, {
                "type": "model_output", "content": [{"type": "text", "text": text}]}]}

        current = analyst.positions(self.live)
        self.assertEqual(list(current), ["IN-1|S1|t"])
        reviews, following, model = analyst.review(current, {}, {}, now, "k", send)
        self.assertEqual((list(reviews), model), (["IN-1|S1|t"], analyst.MODELS[1]))
        later = now + timedelta(hours=2)
        self.assertEqual(analyst.review(current, {"next": following}, {}, later, "k", send)[0], {})
        self.assertEqual(analyst.review(current, {}, {}, now, None, send)[0], {})
        self.assertEqual(len(sent), 2)

    def test_analyst_error_is_retried_later(self):
        now = utc(2026, 12, 24, 22, 0)
        reviews, following, _ = analyst.review(
            analyst.positions(self.live), {}, {}, now, "k", lambda *_: {"status": "failed"})
        self.assertEqual(reviews, {})
        self.assertEqual(following, (now + timedelta(hours=3)).isoformat())

    def test_news_is_refreshed_and_pruned(self):
        now = utc(2026, 12, 24, 22, 0)
        saved = {"news": {"A": {"time": now.isoformat(), "items": ["kept"]},
                          "B": {"time": "2026-12-20", "items": ["old"]},
                          "C": {"time": now.isoformat(), "items": ["sold"]}}}
        news = analyst.collect_news(["A", "B"], saved, now, lambda s, n: ["new " + s])
        self.assertEqual({s: x["items"] for s, x in news.items()},
                         {"A": ["kept"], "B": ["new B"]})

    def test_scorecard_measures_from_the_review(self):
        bought = "2026-12-21T10:00:00+00:00"
        keys = [f"IN-{i}|S{i}|{bought}" for i in (1, 2, 3)]
        current = {k: {"change_since": 0.10} for k in keys}
        views = dict(zip(keys, ["caution", "agree", "agree"]))
        reviews = {k: {"view": v, "reason": ""} for k, v in views.items()}
        news = {"S2": {"items": ["headline"]}}
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "reviews.csv")
            for _ in range(2):       # a second run must not add the reviews again
                rows = scorecard.record(current, reviews, news, utc(2026, 12, 22), path)
        self.assertEqual(len(rows), 3)

        # IN-1 bought at 100, was reviewed at 110 and sold at 99.
        a = Agent("IN-1", "dip")
        a.buy("S1", 100.0, bought)
        profit = a.sell(99.0)
        sell = {"action": "sell", "agent": "IN-1", "symbol": "S1", "amount_usd": a.cash,
                "profit_usd": profit, "time": "2026-12-23T10:00:00+00:00"}
        earlier = dict(sell, time="2026-12-20T10:00:00+00:00", profit_usd=50.0)
        now = {keys[1]: {"change_since": 0.21}, keys[2]: {"change_since": 0.10}}
        result = scorecard.score(rows, [earlier, sell], now)
        self.assertEqual((result["caution"]["closed"], result["caution"]["rose"]), (1, 0))
        self.assertAlmostEqual(result["caution"]["closed_avg"], -0.10, places=4)
        self.assertAlmostEqual(result["agree"]["open_avg"], 0.10, places=4)
        self.assertEqual((result["no_news"]["open"], result["no_news"]["open_avg"]), (1, 0.0))

    def test_alert_text(self):
        nothing = {"trades": [], "events": []}
        self.assertIsNone(alerts.message(nothing))
        self.assertIn("No new trades", alerts.message(nothing, manual=True))
        buy = {"action": "buy", "agent": "IN-1", "brand": "Stock 1", "concept": "dip"}
        sell = {"action": "sell", "agent": "IN-2", "brand": "Stock 2", "profit_usd": -0.5,
                "reason": "stop loss"}
        text = alerts.message({"trades": [buy] * 30 + [sell], "events": []})
        self.assertIn("IN-2 sold Stock 2: -0.50 USD (stop loss)", text.splitlines()[1])
        self.assertIn("...and 11 more", text)


if __name__ == "__main__":
    unittest.main()
