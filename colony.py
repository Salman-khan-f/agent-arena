from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import yfinance as yf
from agents import Agent, Bodyguard
from config import (START_CASH, SPAWN_MARGIN, SPAWN_DAYS, MAX_AGENTS,
                    CLOSE_BUFFER_MINUTES)

def last_finished_day(cfg, now=None):
    """Latest date whose regular trading session is over in this market."""
    tz = ZoneInfo(cfg["tz"])
    now = now.astimezone(tz) if now else datetime.now(tz)
    ready = datetime.combine(now.date(), time.fromisoformat(cfg["close"]), tz) \
        + timedelta(minutes=CLOSE_BUFFER_MINUTES)
    return now.date() if now >= ready else now.date() - timedelta(days=1)

def last_two_closes(ticker, last_day=None):
    """Latest two closes and the latest date, ignoring days after last_day."""
    h = yf.Ticker(ticker).history(period="7d")["Close"].dropna()
    if last_day:
        h = h[[d.date() <= last_day for d in h.index]]
    if len(h) < 2:
        return None
    return float(h.iloc[-1]), float(h.iloc[-2]), str(h.index[-1].date())

class Colony:
    def __init__(self, market, cfg, state=None):
        self.market, self.cfg = market, cfg
        self.guard = Bodyguard()
        state = state or {}
        self.counter = state.get("counter", 0)
        self.last_date = state.get("last_date")
        self.log = state.get("log", [])
        saved = state.get("agents")
        # invested: fresh money put in; recovered: what deleted agents still held
        self.invested = state.get("invested", START_CASH if saved else 0.0)
        self.recovered = state.get("recovered", 0.0)
        if saved:
            self.agents = [Agent.from_dict(a) for a in saved]
        else:
            self.agents = [self.new_agent()]

    def new_agent(self):
        sym = self.cfg["symbols"][self.counter % len(self.cfg["symbols"])]
        self.counter += 1
        self.invested += START_CASH
        return Agent(f"{self.market}-{self.counter}", sym)

    def fetch(self):
        """Return (rate, quotes, date), or None if any price is missing or stale."""
        rate = 1.0
        if self.cfg["fx"]:
            r = last_two_closes(self.cfg["fx"])
            if not r:
                return None  # never treat rupees as dollars
            rate = r[0]
        last_day = last_finished_day(self.cfg)
        quotes = {s: last_two_closes(s, last_day)
                  for s in {a.symbol for a in self.agents}}
        if not quotes or not all(quotes.values()):
            return None
        dates = {q[2] for q in quotes.values()}
        if len(dates) != 1:
            return None
        date = dates.pop()
        if self.last_date and date <= self.last_date:
            return None
        return rate, quotes, date

    def step(self):
        data = self.fetch()
        if not data:
            return None
        rate, quotes, date = data
        survivors = []
        for a in self.agents:
            q = quotes[a.symbol]
            price, prev = q[0] / rate, q[1] / rate
            action = a.decide(price, prev)
            a.trade(action, price)
            if self.guard.check(a, action, price) == "kill":
                self.recovered += a.value(price)
                self.log.append(f"{date} {a.name} deleted at {a.value(price):.2f}")
                continue
            if a.value(price) >= a.start_cash * SPAWN_MARGIN:
                a.good_days += 1
            else:
                a.good_days = 0
            survivors.append(a)
        # spawn after all deletions, so the colony never exceeds MAX_AGENTS
        for a in list(survivors):
            if a.good_days >= SPAWN_DAYS and a.shares == 0 \
                    and len(survivors) < MAX_AGENTS:
                self.counter += 1
                child = a.spawn(f"{self.market}-{self.counter}")
                survivors.append(child)
                a.good_days = 0
                self.log.append(f"{date} {a.name} spawned {child.name}")
        self.agents = survivors
        self.last_date = date
        return self.total(quotes, rate)

    def total(self, quotes, rate):
        t = 0.0
        for a in self.agents:
            q = quotes.get(a.symbol)
            t += a.value(q[0] / rate) if q else a.cash
        return t

    def to_dict(self):
        return {"invested": self.invested, "recovered": self.recovered,
                "counter": self.counter, "last_date": self.last_date,
                "log": self.log[-200:],
                "agents": [a.to_dict() for a in self.agents]}
