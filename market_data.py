"""Downloads prices from Yahoo and turns them into analysed rows."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

from colony import session_end
from config import BAR_MINUTES, CLOSE_BUFFER_MINUTES, COLONIES, COUNTRIES
from strategies import analyse_daily, rank_leaders
from universe import colony_stocks


def by_country(stocks):
    out = {}
    for s, x in stocks.items():
        out.setdefault(x["country"], []).append(s)
    return out


def download_daily(stocks, period="2y"):
    return yf.download(list(stocks), period=period, progress=False,
                       auto_adjust=True)["Close"]


def fill_late_closes(close, stocks, now):
    """Yahoo can publish daily closes many hours late, above all in Asia.

    Uses the last 15-minute price of a finished session instead. On a real
    holiday there are no 15-minute prices either, so nothing is filled.
    """
    missing = {}
    for country, symbols in by_country(stocks).items():
        day = now.date()
        while day.weekday() > 4 or session_end(country, day) \
                + timedelta(minutes=CLOSE_BUFFER_MINUTES) > now:
            day -= timedelta(days=1)
        symbols = [s for s in symbols if s in close.columns]
        at = pd.Timestamp(day)
        if at not in close.index or close.loc[at, symbols].notna().sum() * 2 < len(symbols):
            missing[country] = (day, symbols)
    if not missing:
        return close
    df = yf.download([s for _, symbols in missing.values() for s in symbols],
                     period="5d", interval="15m", progress=False, auto_adjust=True)
    if df.empty:
        return close
    for country, (day, symbols) in missing.items():
        dates = df.index.tz_convert(COUNTRIES[country][2]).date
        last = df["Close"][dates == day].reindex(columns=symbols).ffill().tail(1)
        if last.notna().sum().sum():
            for s in symbols:
                price = last[s].iloc[0]
                if pd.notna(price):
                    close.loc[pd.Timestamp(day), s] = price
            print(f"{country}: closes for {day} taken from 15-minute prices")
    return close.sort_index()


def analyse(close, stocks, since=None):
    """Return ({date: {symbol: row}}, {country: latest trading date})."""
    days, latest = {}, {}
    for country, symbols in by_country(stocks).items():
        c = close[[s for s in symbols if s in close.columns]]
        # A real trading day has prices for a good share of the stocks. Newly
        # listed companies have none for the early years.
        alive = c.ffill().notna().sum(axis=1)
        c = c[(c.notna().sum(axis=1) * 2 >= alive) & (alive > 0)]
        if c.empty:
            continue
        latest[country] = c.index[-1].date()
        for day, rows in analyse_daily(c, since).items():
            days.setdefault(day, {}).update(rows)
    for rows in days.values():
        rank_leaders(rows)
    return days, latest


def daily_by_colony(stocks, since, now):
    """Return ({colony: days}, {country: latest trading date})."""
    close, out, latest = fill_late_closes(download_daily(stocks), stocks, now), {}, {}
    for market in COLONIES:
        mine = colony_stocks(stocks, market)
        if mine:
            out[market], found = analyse(close, mine, since)
            latest.update(found)
    return out, latest


def bars(stocks, period="5d"):
    """15-minute bars -> {local date: [(start UTC, {symbol: row})]}.

    Each row knows where its own exchange is in its session.
    """
    df = yf.download(list(stocks), period=period, interval="15m",
                     progress=False, auto_adjust=True)
    if df.empty:
        return {}
    df.index = df.index.tz_convert("UTC")
    step, merged = timedelta(minutes=BAR_MINUTES), {}
    for country, symbols in by_country(stocks).items():
        _, _, tz, opens, closes, _ = COUNTRIES[country]
        tz = ZoneInfo(tz)
        local = df.index.tz_convert(tz)
        keep = (local.time >= time.fromisoformat(opens)) \
            & (local.time < time.fromisoformat(closes))
        part, dates = df[keep], local[keep].date
        symbols = [s for s in symbols if s in df["Close"].columns]
        for day in sorted(set(dates)):
            d = part[dates == day]
            end = datetime.combine(day, time.fromisoformat(closes), tz)
            for s in symbols:
                x = d.xs(s, axis=1, level=1)[["High", "Low", "Close", "Volume"]]
                x = x[x["Close"].notna()]
                if len(x) < 1:
                    continue
                typical = (x["High"] + x["Low"] + x["Close"]) / 3
                volume = x["Volume"].cumsum()
                vwap = ((typical * x["Volume"]).cumsum() / volume).where(
                    volume > 0, typical.expanding().mean())
                high = float(x["High"].iloc[:4].max())
                for n, (at, price, v) in enumerate(
                        zip(x.index, x["Close"].tolist(), vwap.tolist())):
                    start = at.to_pydatetime()
                    left = (end - start) / step
                    merged.setdefault(day, {}).setdefault(start, {})[s] = {
                        "bar": n + 1, "price": price, "vwap": v, "open_high": high,
                        "closing": left <= 1, "late": left < 5}
    return {day: sorted(at.items()) for day, at in merged.items()}
