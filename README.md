# Agent Arena

Paper trading colonies, US vs India. Each agent starts with 100 virtual dollars. A rule-based bodyguard deletes any agent that drops below its starting money. Agents that stay 10% up for 10 trading days spawn a child with 20% of their cash. Not financial advice, simulation only.

## Run

    pip install -r requirements.txt
    python main.py

To compare markets, use `profit_usd` in `history.csv`: current value plus money recovered from deleted agents, minus all money put in. `date` is the trading day the prices belong to. Unfinished trading days are ignored, so it is safe to run at any time.

The GitHub workflow runs on weekdays and commits `state.json` and `history.csv`. It needs Actions read and write permission.
