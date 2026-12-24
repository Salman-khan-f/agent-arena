import random
from config import GROUPS, SPAWN_SHARE, START_CASH, TRADE_COST
from strategies import CONCEPTS


def mutate(genes):
    return {k: v * random.uniform(0.8, 1.2) for k, v in genes.items()}


class Agent:
    """Trades one concept and owns at most one stock at a time.

    Money is counted in virtual dollars. Prices stay in the local currency, so
    results show how the stock moved and ignore exchange-rate changes.
    """

    def __init__(self, name, concept, genes=None, cash=START_CASH, born=None):
        self.name = name
        self.concept = concept
        self.genes = genes or dict(CONCEPTS[concept].genes)
        self.cash = cash
        self.start_cash = cash
        self.born = born
        self.symbol = None
        self.shares = 0.0
        self.entry = None        # buy price
        self.entry_time = None
        self.cost = 0.0          # dollars spent on the open position
        self.mark = None         # latest price seen
        self.mark_day = None
        self.days_held = 0
        self.good_days = 0
        self.closed = 0
        self.wins = 0
        self.trades_today = 0
        self.trade_day = None
        self.note = "Just joined. Waiting for the next market day."

    @property
    def rules(self):
        return CONCEPTS[self.concept]

    @property
    def group(self):
        return self.rules.group

    def value(self):
        return self.cash + (self.shares * self.mark if self.shares else 0.0)

    def buy(self, symbol, price, when):
        self.symbol, self.entry, self.mark = symbol, price, price
        self.entry_time, self.cost = when, self.cash
        self.shares = self.cash * (1 - TRADE_COST) / price
        self.cash, self.days_held = 0.0, 0
        self.trades_today += 1

    def sell(self, price):
        """Close the position and return its profit in dollars."""
        self.cash = self.shares * price * (1 - TRADE_COST)
        profit = self.cash - self.cost
        self.closed += 1
        self.wins += profit > 0
        self.symbol = self.entry = self.entry_time = self.mark = self.mark_day = None
        self.shares = self.cost = 0.0
        self.days_held = 0
        return profit

    def rescale(self, factor):
        """Adjust an open position after a split or dividend restates old prices."""
        self.shares /= factor
        self.entry *= factor
        self.mark *= factor

    def broke_limit(self):
        limit = GROUPS[self.group]["loss_limit"]
        return self.value() < self.start_cash * (1 - limit)

    def spawn(self, name, born):
        share = self.cash * SPAWN_SHARE
        self.cash -= share
        self.start_cash -= share
        self.good_days = 0
        return Agent(name, self.concept, mutate(self.genes), share, born)

    def to_dict(self):
        return dict(self.__dict__)

    @staticmethod
    def from_dict(d):
        a = Agent(d["name"], d["concept"])
        a.__dict__.update(d)
        return a
