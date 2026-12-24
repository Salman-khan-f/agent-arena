"""Stock analysis and the seven trading concepts.

Each concept has three functions:
  signal(row, genes) -> strength (> 0 means "buy") or None
  exit(row, genes, agent) -> reason to sell, or None
  watching(rows, genes, names) -> plain-English note for an agent with no position
`row` holds the analysis of one stock at one moment.
"""
import math


def analyse_daily(close, since=None):
    """Daily closes (dates x symbols) -> {date: {symbol: row}} from `since` on."""
    def rsi(n):
        d = close.diff()
        up = d.clip(lower=0).ewm(alpha=1 / n, min_periods=n).mean()
        down = (-d.clip(upper=0)).ewm(alpha=1 / n, min_periods=n).mean()
        return 100 * up / (up + down)

    parts = {
        "price": close,
        "change": close.pct_change(fill_method=None),
        "avg10": close.rolling(10).mean(),
        "avg50": close.rolling(50).mean(),
        "avg200": close.rolling(200).mean(),
        "rsi14": rsi(14),
        "rsi2": rsi(2),
        "high20": close.rolling(20).max().shift(1),
        "gain6m": close.pct_change(126, fill_method=None),
    }
    arrays = {k: v.to_numpy() for k, v in parts.items()}
    out = {}
    for i, day in enumerate(close.index):
        if since and day.date() < since:
            continue
        rows = {}
        for j, sym in enumerate(close.columns):
            row = {k: float(a[i, j]) for k, a in arrays.items()}
            if not math.isnan(row["price"]):
                rows[sym] = row
        out[day.date()] = rows
    return out


def rank_leaders(rows):
    """Rank a whole colony's stocks by 6-month gain, 1 = strongest."""
    ranked = sorted((s for s in rows if known(rows[s], "gain6m")),
                    key=lambda s: -rows[s]["gain6m"])
    for s in rows:
        rows[s]["rank6m"] = None
    for i, s in enumerate(ranked):
        rows[s]["rank6m"] = i + 1


def known(row, *keys):
    return all(row.get(k) is not None and not math.isnan(row[k]) for k in keys)


def trend_label(row):
    if not known(row, "avg50", "avg200"):
        return "Not enough data"
    if row["price"] > row["avg50"] > row["avg200"]:
        return "Uptrend"
    if row["price"] < row["avg50"] < row["avg200"]:
        return "Downtrend"
    return "Mixed"


def pct(x):
    return f"{x * 100:+.1f}%"


def gain(row, agent):
    return row["price"] / agent.entry - 1


def best(rows, key, highest=True):
    rows = {s: r for s, r in rows.items() if known(r, key)}
    if not rows:
        return None
    pick = max if highest else min
    return pick(rows, key=lambda s: rows[s][key])


# ---------- short term ----------
class Dip:
    group, title = "short", "Dip buyer"
    about = ("Buys the stock that fell most today, then sells on a small bounce. "
             "Skips crashes of more than 10%, which usually follow bad news.")
    genes = {"dip": 0.01, "stop": 0.03, "target": 0.02}

    @staticmethod
    def signal(r, g):
        if known(r, "change") and -0.10 < r["change"] < -g["dip"]:
            return -r["change"]

    @staticmethod
    def exit(r, g, a):
        if gain(r, a) < -g["stop"]:
            return "stop loss"
        if gain(r, a) > g["target"]:
            return "profit target"

    @staticmethod
    def watching(rows, g, names):
        s = best(rows, "change", highest=False)
        return s and (f"Waiting for a one-day fall of more than {g['dip'] * 100:.1f}%. "
                      f"Closest: {names[s]} {pct(rows[s]['change'])}.")


class Breakout:
    group, title = "short", "Breakout"
    about = "Buys a stock that closes above its 20-day high and rides the move."
    genes = {"stop": 0.04}

    @staticmethod
    def signal(r, g):
        if known(r, "high20", "change") and r["price"] > r["high20"] \
                and r["change"] < 0.4:   # larger jumps are usually bad data
            return r["price"] / r["high20"] - 1

    @staticmethod
    def exit(r, g, a):
        if gain(r, a) < -g["stop"]:
            return "stop loss"
        if known(r, "avg10") and r["price"] < r["avg10"]:
            return "fell below 10-day average"

    @staticmethod
    def watching(rows, g, names):
        rows = {s: {"x": r["price"] / r["high20"] - 1}
                for s, r in rows.items() if known(r, "high20")}
        s = best(rows, "x")
        return s and (f"Waiting for a new 20-day high. Closest: {names[s]}, "
                      f"{abs(rows[s]['x']) * 100:.1f}% away.")


class Rebound:
    group, title = "short", "Rebound"
    about = "Buys a strong stock after a few sharp down days."
    genes = {"oversold": 10.0, "stop": 0.05}

    @staticmethod
    def signal(r, g):
        if known(r, "rsi2", "avg200") and r["rsi2"] < g["oversold"] \
                and r["price"] > r["avg200"]:
            return 100 - r["rsi2"]

    @staticmethod
    def exit(r, g, a):
        if gain(r, a) < -g["stop"]:
            return "stop loss"
        if known(r, "rsi2") and r["rsi2"] > 65:
            return "bounced back"
        if a.days_held >= 7:
            return "no bounce in 7 days"

    @staticmethod
    def watching(rows, g, names):
        rows = {s: r for s, r in rows.items()
                if known(r, "avg200") and r["price"] > r["avg200"]}
        s = best(rows, "rsi2", highest=False)
        return s and (f"Waiting for a strong stock to become oversold (2-day RSI under "
                      f"{g['oversold']:.0f}). Closest: {names[s]} at {rows[s]['rsi2']:.0f}.")


# ---------- long term ----------
class Trend:
    group, title = "long", "Trend follower"
    about = "Owns a stock in a steady uptrend until it falls below its 200-day average."
    genes = {"room": 0.02}

    @staticmethod
    def signal(r, g):
        if known(r, "avg50", "avg200") and r["price"] > r["avg50"] > r["avg200"]:
            return r["avg50"] / r["avg200"] - 1

    @staticmethod
    def exit(r, g, a):
        if known(r, "avg200") and r["price"] < r["avg200"] * (1 - g["room"]):
            return "uptrend ended"

    @staticmethod
    def watching(rows, g, names):
        return "Waiting for a stock in a clear uptrend that no teammate owns."


class Leaders:
    group, title = "long", "Market leader"
    about = "Owns one of the strongest stocks of the past 6 months."
    genes = {"keep_rank": 25.0}

    @staticmethod
    def signal(r, g):
        if known(r, "gain6m") and r["gain6m"] > 0 and r["rank6m"] <= 10:
            return r["gain6m"]

    @staticmethod
    def exit(r, g, a):
        if known(r, "gain6m") and (r["gain6m"] < 0 or r["rank6m"] > g["keep_rank"]):
            return "no longer a leader"

    @staticmethod
    def watching(rows, g, names):
        return "Waiting for a top-10 stock with a 6-month gain that no teammate owns."


# ---------- intraday (rows come from 15-minute bars) ----------
class OpeningBreakout:
    group, title = "intraday", "Opening breakout"
    about = "Buys when a stock climbs above its first-hour high."
    genes = {"stop": 0.007, "target": 0.015}

    @staticmethod
    def signal(r, g):
        if r["bar"] > 4 and r["price"] > r["open_high"] and r["price"] > r["vwap"]:
            return r["price"] / r["open_high"] - 1

    @staticmethod
    def exit(r, g, a):
        if gain(r, a) < -g["stop"]:
            return "stop loss"
        if gain(r, a) > g["target"]:
            return "profit target"

    @staticmethod
    def watching(rows, g, names):
        rows = {s: {"x": r["price"] / r["open_high"] - 1} for s, r in rows.items()}
        s = best(rows, "x")
        return s and (f"Waiting for a move above the first-hour high. "
                      f"Strongest: {names[s]} {pct(rows[s]['x'])} from it.")


class Pullback:
    group, title = "intraday", "Average-price pullback"
    about = "Buys when a stock drops well under its average price of the day (VWAP)."
    genes = {"gap": 0.008, "stop": 0.01}

    @staticmethod
    def signal(r, g):
        if r["bar"] > 4 and r["price"] < r["vwap"] * (1 - g["gap"]):
            return 1 - r["price"] / r["vwap"]

    @staticmethod
    def exit(r, g, a):
        if gain(r, a) < -g["stop"]:
            return "stop loss"
        if r["price"] >= r["vwap"]:
            return "back to average price"

    @staticmethod
    def watching(rows, g, names):
        rows = {s: {"x": r["price"] / r["vwap"] - 1} for s, r in rows.items()}
        s = best(rows, "x", highest=False)
        return s and (f"Waiting for a price {g['gap'] * 100:.1f}% under the day's average. "
                      f"Closest: {names[s]} {pct(rows[s]['x'])}.")


CONCEPTS = {"opening": OpeningBreakout, "pullback": Pullback,
            "dip": Dip, "breakout": Breakout, "rebound": Rebound,
            "trend": Trend, "leaders": Leaders}
