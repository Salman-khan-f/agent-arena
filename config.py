START_CASH = 100.0
SPAWN_MARGIN = 1.10
SPAWN_SHARE = 0.20
SPAWN_DAYS = 10
MAX_AGENTS = 20
CLOSE_BUFFER_MINUTES = 30  # wait this long after the close for final prices

COLONIES = {
    "US": {"symbols": ["AAPL", "MSFT", "NVDA"], "fx": None,
           "tz": "America/New_York", "close": "16:00"},
    "IN": {"symbols": ["RELIANCE.NS", "TCS.NS", "INFY.NS"], "fx": "USDINR=X",
           "tz": "Asia/Kolkata", "close": "15:30"},
}
