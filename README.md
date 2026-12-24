# Agent Arena

70 paper-trading agents in five colonies (US, India, Europe, Asia-Pacific, rest of world) follow about 950 of the world's largest stocks. Each agent starts with 100 virtual dollars. Not financial advice, simulation only.

## Groups and concepts

| Group | Concepts | Deleted after losing |
|---|---|---|
| Intraday | Opening breakout, average-price pullback | 5% |
| Short term | Dip buyer, breakout, rebound | 5% |
| Long term | Trend follower, market leader | 15% |

- Two agents start on each concept, with slightly different settings. Each holds one stock at a time and pays 0.05% per trade.
- An agent that stays 10% up for 10 trading days, and holds no stock, spawns a child with 20% of its cash.
- If a concept loses all its agents, a new one joins with 100 fresh dollars.
- Short- and long-term agents trade at the closing price. Intraday agents trade at 15-minute prices.
- Results ignore exchange-rate changes.

## Optional extras

Add these under Settings > Secrets and variables > Actions. Without them, the features stay off.

- `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`: a message for each run that had trades.
- `GEMINI_API_KEY`: an AI analyst (Google Gemini, free tier) that reads the headlines behind new short- and long-term positions once a day. It only comments and never trades. Headlines are shown without a key too.

## Files

- `history.csv`, `group_history.csv`: results per trading day. `profit_usd` is current value plus money recovered from deleted agents, minus all money put in.
- `trades.csv`: every buy and sell, with the reason.
- `reviews.csv`: every AI review, used to score the analyst from the moment of the review.
- `universe.json`: the stocks followed, refreshed monthly.
- `docs/`: the live page. Its data is on the `live-data` branch.

## Run

    pip install -r requirements.txt
    python main.py
    python -m unittest
    python backtest.py US daily

The GitHub workflow runs every 30 minutes on weekdays. GitHub can start it late, but each run replays every 15-minute price since the last one, so the trades stay the same.

Past-price tests use today's largest companies, so they look better than real results would have been.
