from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from agents import Agent, mutate
from config import (AGENTS_PER_CONCEPT, BAR_DELAY_MINUTES, BAR_MINUTES,
                    CLOSE_BUFFER_MINUTES, COUNTRIES, GROUPS, MAX_AGENTS,
                    SPAWN_DAYS, SPAWN_MARGIN, START_CASH)
from strategies import CONCEPTS

MAX_TRADES_PER_DAY = 2   # new intraday positions per agent
MAX_TRIES = 3            # runs to wait for a country with no prices (a holiday?)


def session_end(country, day):
    _, _, tz, _, closes, _ = COUNTRIES[country]
    return datetime.combine(day, time.fromisoformat(closes), ZoneInfo(tz)) \
        .astimezone(timezone.utc)


def colony_end(cfg, day):
    """When the last exchange of this colony closes on `day` (UTC)."""
    return max(session_end(c, day) for c in cfg["countries"])


def last_finished_day(cfg, now):
    """Latest date on which every exchange of this colony has closed."""
    day = now.astimezone(timezone.utc).date() + timedelta(days=1)
    while colony_end(cfg, day) + timedelta(minutes=CLOSE_BUFFER_MINUTES) > now:
        day -= timedelta(days=1)
    return day


class Colony:
    def __init__(self, market, cfg, stocks, state=None):
        self.market, self.cfg, self.stocks = market, cfg, stocks
        self.names = {s: x["name"] for s, x in stocks.items()}
        self.trades = []     # new trades made during this run
        self.rows = []       # new per-group history rows
        self.events = []     # agents deleted, spawned or added during this run
        state = state or {}
        self.counter = state.get("counter", 0)
        self.log = state.get("log", [])
        self.last_date = state.get("last_date")
        self.last_bar = state.get("last_bar")
        self.waiting = state.get("waiting") or {"day": None, "tries": 0}
        self.money = state.get("money") or {
            g: {"invested": 0.0, "recovered": 0.0} for g in GROUPS}
        if "money" in state:
            self.agents = [Agent.from_dict(a) for a in state["agents"]]
        else:
            self.agents = []
            self.upgrade(state)

    # ---------- setup ----------
    def upgrade(self, old):
        """Start the groups. Agents from the first version join as dip buyers."""
        self.last_date = None
        self.money["short"]["invested"] += old.get("invested", 0.0)
        self.money["short"]["recovered"] += old.get("recovered", 0.0)
        for o in old.get("agents", []):
            cash = o["cash"] + o["shares"] * (o["buy_price"] or 0.0)
            a = Agent(o["name"], "dip", cash=cash)
            a.start_cash = o["start_cash"]
            self.agents.append(a)
        for concept in CONCEPTS:
            while self.count(concept) < AGENTS_PER_CONCEPT:
                self.recruit(concept, None)

    def count(self, concept):
        return sum(a.concept == concept for a in self.agents)

    def recruit(self, concept, born):
        self.counter += 1
        genes = dict(CONCEPTS[concept].genes)
        if self.count(concept):
            genes = mutate(genes)    # teammates get slightly different settings
        agent = Agent(f"{self.market}-{self.counter}", concept, genes, born=born)
        self.money[agent.group]["invested"] += START_CASH
        self.agents.append(agent)

    def tell(self, event):
        self.log.append(event)
        self.events.append(event)

    # ---------- trading ----------
    def team(self, group):
        return [a for a in self.agents if a.group == group]

    def record(self, agent, action, symbol, price, amount, when, reason, profit=None):
        self.trades.append({
            "time": when, "market": self.market, "agent": agent.name,
            "group": agent.group, "concept": agent.concept, "action": action,
            "symbol": symbol, "price": round(price, 2), "amount_usd": round(amount, 2),
            "profit_usd": "" if profit is None else round(profit, 2), "reason": reason})

    def close(self, agent, price, when, reason):
        symbol = agent.symbol
        profit = agent.sell(price)
        self.record(agent, "sell", symbol, price, agent.cash, when, reason, profit)

    def free(self, agent, rows):
        """Stocks that no teammate with the same concept owns."""
        taken = {a.symbol for a in self.agents if a.concept == agent.concept}
        return {s: r for s, r in rows.items() if s not in taken}

    def enter(self, agent, rows, when):
        """Buy the strongest signal that no teammate with this concept owns."""
        signals = {s: agent.rules.signal(r, agent.genes)
                   for s, r in self.free(agent, rows).items()}
        signals = {s: x for s, x in signals.items() if x is not None and x > 0}
        if signals and agent.cash > 0:
            s = max(signals, key=signals.get)
            cash = agent.cash
            if agent.group != "intraday":
                when = self.end_time(s, date.fromisoformat(when[:10])).isoformat()
            agent.buy(s, rows[s]["price"], when)
            self.record(agent, "buy", s, rows[s]["price"], cash, when,
                        agent.rules.title.lower() + " signal")

    def act(self, agent, rows, when, may_enter=True):
        if agent.symbol:
            row = rows.get(agent.symbol)
            if not row:
                return           # no price for this stock right now
            agent.mark = row["price"]
            reason = agent.rules.exit(row, agent.genes, agent)
            if reason:
                self.close(agent, row["price"], when, reason)
        elif may_enter:
            self.enter(agent, rows, when)

    def end_time(self, symbol, day):
        return session_end(self.stocks[symbol]["country"], day)

    def run_bars(self, day, bars, finished):
        """Intraday group. bars: [(start UTC, {symbol: row})] of one day, in order."""
        team = self.team("intraday")
        length = timedelta(minutes=BAR_MINUTES)
        rows = {}
        for a in team:
            if a.trade_day != day.isoformat():
                a.trade_day, a.trades_today = day.isoformat(), 0
        for start, rows in bars:
            if self.last_bar and start.isoformat() <= self.last_bar:
                continue
            when = (start + length).isoformat()
            fresh = {s: r for s, r in rows.items() if not r["late"]}
            for a in team:
                row = rows.get(a.symbol) if a.symbol else None
                if a.symbol and (row["closing"] if row else
                                 start >= self.end_time(a.symbol, day)):
                    a.mark = row["price"] if row else a.mark
                    self.close(a, a.mark, when, "end of day")
                elif a.symbol:
                    self.act(a, rows, when)
                elif a.trades_today < MAX_TRADES_PER_DAY:
                    self.enter(a, fresh, when)
                    if not a.symbol and fresh:
                        a.note = a.rules.watching(self.free(a, fresh), a.genes, self.names) or a.note
            self.last_bar = start.isoformat()
        for a in team:
            if finished and a.symbol:       # early closes and missing bars
                self.close(a, a.mark, self.end_time(a.symbol, day).isoformat(),
                           "end of day")
            if not a.symbol and (finished or a.trades_today >= MAX_TRADES_PER_DAY):
                a.note = "Done for the day. Waiting for the next session."

    def run_day(self, day, analysis):
        """Short- and long-term groups, then the bodyguard, once per finished day."""
        rows = analysis[day]
        when = colony_end(self.cfg, day).isoformat()
        for a in self.team("short") + self.team("long"):
            if a.symbol and a.mark_day:
                past = analysis.get(date.fromisoformat(a.mark_day), {}).get(a.symbol)
                if past and abs(past["price"] / a.mark - 1) > 1e-6:
                    a.rescale(past["price"] / a.mark)
            if a.symbol:
                a.days_held += 1
            at = self.end_time(a.symbol, day).isoformat() if a.symbol else when
            self.act(a, rows, at)
            if not a.symbol:
                a.note = a.rules.watching(self.free(a, rows), a.genes, self.names) or a.note
            if a.symbol and a.symbol in rows:
                a.mark_day = day.isoformat()
        self.guard(day, when)
        self.last_date = day.isoformat()
        for g in GROUPS:
            team, m = self.team(g), self.money[g]
            total = sum(a.value() for a in team)
            self.rows.append({
                "date": self.last_date, "market": self.market, "group": g,
                "agents": len(team), "total_usd": round(total, 2),
                "invested_usd": round(m["invested"], 2),
                "recovered_usd": round(m["recovered"], 2),
                "profit_usd": round(total + m["recovered"] - m["invested"], 2)})

    def guard(self, day, when):
        for a in list(self.agents):
            if a.broke_limit():
                if a.symbol:
                    self.close(a, a.mark, when, "deleted by bodyguard")
                self.agents.remove(a)
                self.money[a.group]["recovered"] += a.cash
                self.tell(f"{day} {a.name} ({a.rules.title}) deleted at "
                                f"${a.cash:.2f}")
        for a in list(self.agents):
            good = a.value() >= a.start_cash * SPAWN_MARGIN
            a.good_days = a.good_days + 1 if good else 0
            if a.good_days >= SPAWN_DAYS and not a.symbol \
                    and len(self.agents) < MAX_AGENTS:
                self.counter += 1
                child = a.spawn(f"{self.market}-{self.counter}", day.isoformat())
                self.agents.append(child)
                self.tell(f"{day} {a.name} ({a.rules.title}) spawned "
                                f"{child.name} with ${child.cash:.2f}")
        for concept, rules in CONCEPTS.items():
            if not self.count(concept):
                self.recruit(concept, day.isoformat())
                self.tell(f"{day} {self.agents[-1].name} ({rules.title}) "
                                f"joined to replace a deleted agent")

    def due(self, now):
        """The latest finished weekday, if it still has to be processed."""
        day = last_finished_day(self.cfg, now)
        while day.weekday() > 4:
            day -= timedelta(days=1)
        if self.last_date and day.isoformat() <= self.last_date:
            return None
        if self.waiting["day"] == day.isoformat() and self.waiting["tries"] >= MAX_TRIES:
            return None          # checked often enough: a market holiday
        return day

    def step(self, now, analysis, latest, sessions):
        """Catch up with every finished day, then with today's finished bars."""
        done = last_finished_day(self.cfg, now)
        cutoff = now - timedelta(minutes=BAR_MINUTES + BAR_DELAY_MINUTES)
        sessions = {d: [b for b in bars if b[0] <= cutoff]
                    for d, bars in sessions.items()}
        due, days = self.due(now), []
        if due and analysis:
            if self.waiting["day"] != due.isoformat():
                self.waiting = {"day": due.isoformat(), "tries": 0}
            self.waiting["tries"] += 1
            complete = all(latest.get(c, date.min) >= due for c in self.cfg["countries"])
            days = [d for d in sorted(analysis) if d <= done]
            if self.last_date:
                days = [d for d in days if d.isoformat() > self.last_date]
            else:
                days = days[-1:]    # a new colony starts at the latest finished day
            if not complete and self.waiting["tries"] < MAX_TRIES:
                days = [d for d in days if d < due]
        if not self.last_date and not days:
            return 0
        start = date.fromisoformat(self.last_date) if self.last_date \
            else days[0] - timedelta(days=1)
        for d in days:
            self.run_bars(d, sessions.get(d, []), finished=True)
            self.run_day(d, analysis)
        for d in sorted(sessions):
            if d > start and d not in days:
                self.run_bars(d, sessions[d], finished=d <= done)
        return len(days)

    def to_dict(self):
        return {"counter": self.counter, "last_date": self.last_date,
                "last_bar": self.last_bar, "waiting": self.waiting,
                "money": self.money,
                "log": self.log[-200:],
                "agents": [a.to_dict() for a in self.agents]}
