import random
from config import START_CASH, SPAWN_SHARE

class Agent:
    def __init__(self, name, symbol, dip=0.01, stop_loss=0.03,
                 take_profit=0.02, cash=START_CASH):
        self.name = name
        self.symbol = symbol
        self.dip = dip
        self.stop_loss = stop_loss
        self.take_profit = take_profit
        self.cash = cash
        self.shares = 0.0
        self.buy_price = None
        self.start_cash = cash
        self.good_days = 0

    def value(self, price):
        return self.cash + self.shares * price

    def decide(self, price, prev):
        if self.shares == 0 and price < prev * (1 - self.dip):
            return "buy"
        if self.shares > 0:
            if price < self.buy_price * (1 - self.stop_loss):
                return "sell"
            if price > self.buy_price * (1 + self.take_profit):
                return "sell"
        return "hold"

    def trade(self, action, price):
        if action == "buy" and self.cash > 0:
            self.shares = self.cash / price
            self.cash = 0.0
            self.buy_price = price
        elif action == "sell" and self.shares > 0:
            self.cash = self.shares * price
            self.shares = 0.0
            self.buy_price = None

    def spawn(self, name):
        child_cash = self.cash * SPAWN_SHARE
        self.cash -= child_cash
        self.start_cash -= child_cash
        mutate = lambda x: x * random.uniform(0.8, 1.2)
        return Agent(name, self.symbol, mutate(self.dip),
                     mutate(self.stop_loss), mutate(self.take_profit),
                     child_cash)

    def to_dict(self):
        return dict(self.__dict__)

    @staticmethod
    def from_dict(d):
        a = Agent(d["name"], d["symbol"])
        a.__dict__.update(d)
        return a


class Bodyguard:
    ALLOWED = {"buy", "sell", "hold"}

    def check(self, agent, action, price):
        if action not in self.ALLOWED:
            return "kill"
        if agent.cash < 0 or agent.shares < 0:
            return "kill"
        if agent.value(price) < agent.start_cash - 1e-9:  # ignore float rounding
            return "kill"
        return "ok"
