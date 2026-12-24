START_CASH = 100.0
AGENTS_PER_CONCEPT = 2
MAX_AGENTS = 24            # per colony
SPAWN_MARGIN = 1.10
SPAWN_SHARE = 0.20
SPAWN_DAYS = 10
TRADE_COST = 0.0005        # 0.05% per buy or sell
CLOSE_BUFFER_MINUTES = 30  # wait this long after the close for final prices
BAR_MINUTES = 15
BAR_DELAY_MINUTES = 25     # some Yahoo prices are about 20 minutes late
INTRADAY_STOCKS = 40       # most-traded stocks per colony used for intraday
MIN_TURNOVER_USD = 5e6     # skip stocks that trade less than this per day

# loss_limit: the bodyguard deletes an agent that loses more than this share
# of its starting money.
GROUPS = {
    "intraday": {"title": "Intraday", "loss_limit": 0.05,
                 "about": "Buys and sells within one day. Never holds overnight."},
    "short": {"title": "Short term", "loss_limit": 0.05,
              "about": "Holds for days to a few weeks."},
    "long": {"title": "Long term", "loss_limit": 0.15,
             "about": "Holds for weeks to months while the trend lasts."},
}

# country: name, Yahoo exchange codes, time zone, open, close, stocks to follow
COUNTRIES = {
    "us": ("United States", ["NMS", "NYQ"], "America/New_York", "09:30", "16:00", 250),
    "in": ("India", ["NSI"], "Asia/Kolkata", "09:15", "15:30", 150),
    "gb": ("United Kingdom", ["LSE"], "Europe/London", "08:00", "16:30", 50),
    "de": ("Germany", ["GER"], "Europe/Berlin", "09:00", "17:30", 45),
    "fr": ("France", ["PAR"], "Europe/Paris", "09:00", "17:30", 45),
    "nl": ("Netherlands", ["AMS"], "Europe/Amsterdam", "09:00", "17:30", 20),
    "ch": ("Switzerland", ["EBS"], "Europe/Zurich", "09:00", "17:30", 40),
    "jp": ("Japan", ["JPX"], "Asia/Tokyo", "09:00", "15:30", 70),
    "cn": ("China", ["SHH", "SHZ"], "Asia/Shanghai", "09:30", "15:00", 50),
    "hk": ("Hong Kong", ["HKG"], "Asia/Hong_Kong", "09:30", "16:00", 40),
    "kr": ("South Korea", ["KSC"], "Asia/Seoul", "09:00", "15:30", 25),
    "tw": ("Taiwan", ["TAI"], "Asia/Taipei", "09:00", "13:30", 25),
    "au": ("Australia", ["ASX"], "Australia/Sydney", "10:00", "16:00", 30),
    "sg": ("Singapore", ["SES"], "Asia/Singapore", "09:00", "17:00", 10),
    "ca": ("Canada", ["TOR"], "America/Toronto", "09:30", "16:00", 45),
    "br": ("Brazil", ["SAO"], "America/Sao_Paulo", "10:00", "17:00", 20),
    "sa": ("Saudi Arabia", ["SAU"], "Asia/Riyadh", "10:00", "15:00", 20),
    "za": ("South Africa", ["JNB"], "Africa/Johannesburg", "09:00", "17:00", 15),
}

COLONIES = {
    "US": {"title": "US", "countries": ["us"]},
    "IN": {"title": "India", "countries": ["in"]},
    "EU": {"title": "Europe", "countries": ["gb", "de", "fr", "nl", "ch"]},
    "AP": {"title": "Asia-Pacific",
           "countries": ["jp", "cn", "hk", "kr", "tw", "au", "sg"]},
    "RW": {"title": "Rest of world", "countries": ["ca", "br", "sa", "za"]},
}
