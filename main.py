import json, os, csv
from datetime import date
from config import COLONIES
from colony import Colony

STATE = "state.json"
HISTORY = "history.csv"

def main():
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    colonies = {m: Colony(m, c, state.get(m)) for m, c in COLONIES.items()}
    totals = {}
    for m, col in colonies.items():
        totals[m] = col.step()
    if any(v is not None for v in totals.values()):
        new = not os.path.exists(HISTORY)
        with open(HISTORY, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["date", "market", "agents", "total_usd",
                            "invested_usd", "recovered_usd", "profit_usd"])
            for m, v in totals.items():
                if v is not None:
                    c = colonies[m]
                    w.writerow([date.today(), m, len(c.agents), round(v, 2),
                                round(c.invested, 2), round(c.recovered, 2),
                                round(v + c.recovered - c.invested, 2)])
    json.dump({m: c.to_dict() for m, c in colonies.items()},
              open(STATE, "w"), indent=2)
    for m, v in totals.items():
        c = colonies[m]
        print(m, "no new data" if v is None else
              f"{v:.2f} USD, profit {v + c.recovered - c.invested:+.2f}",
              len(c.agents), "agents")

if __name__ == "__main__":
    main()
