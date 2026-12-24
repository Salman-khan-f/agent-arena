"""Sends one Telegram message per run that had trades or colony events.
Runs started by hand always send one, which is an easy way to test the alerts.

Needs the secrets TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID. Without them it does
nothing. A failed message never stops the simulation.
"""
import json
import os
import urllib.parse
import urllib.request

NEW = os.path.join("public", "new.json")
PAGE = "https://salman-khan-f.github.io/agent-arena/"
MAX_LINES = 20


def message(new, manual=False):
    lines = [f"Event: {e}" for e in new["events"]]
    # Sells first: they show a result.
    for t in sorted(new["trades"], key=lambda t: t["action"] != "sell"):
        if t["action"] == "sell":
            lines.append(f"{t['agent']} sold {t['brand']}: {t['profit_usd']:+.2f} USD "
                         f"({t['reason']})")
        else:
            lines.append(f"{t['agent']} bought {t['brand']} ({t['concept']})")
    if not lines:
        if not manual:
            return None
        lines = ["Manual run finished. No new trades."]
    more = len(lines) - MAX_LINES
    text = "Agent Arena (virtual money)\n" + "\n".join(lines[:MAX_LINES])
    return text + (f"\n...and {more} more" if more > 0 else "") + "\n" + PAGE


def send(text, token, chat):
    data = urllib.parse.urlencode({"chat_id": chat, "text": text,
                                   "disable_web_page_preview": "true"}).encode()
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    with urllib.request.urlopen(url, data, timeout=20) as reply:
        return reply.status


def main():
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("alerts are off: no Telegram secrets")
        return
    with open(NEW, encoding="utf-8") as f:
        text = message(json.load(f),
                       os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch")
    if not text:
        print("nothing to report")
        return
    try:
        send(text, token, chat)
        print("alert sent")
    except Exception as error:   # the type only: the address contains the token
        print("alert not sent:", type(error).__name__, getattr(error, "code", ""))


if __name__ == "__main__":
    main()
