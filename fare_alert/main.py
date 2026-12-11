"""One check: read the deal sites, track own routes, send Telegram alerts for what is new.

  python -m fare_alert.main             # real run (sends if Telegram secrets are set)
  python -m fare_alert.main --dry-run   # print messages, change no state
"""

import json
import os
import sys
import time
import tomllib
from pathlib import Path

from fare_alert import feeds, notify, prices
from fare_alert.money import fetch_rates

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "state"
SEEN_DAYS, HISTORY_DAYS = 21, 60


def load_json(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, indent=0, sort_keys=True) + "\n")


def main() -> None:
    dry = "--dry-run" in sys.argv
    if dry:
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    cfg = tomllib.loads((ROOT / "config.toml").read_text())
    now = int(time.time())
    state = load_json(STATE / "seen.json", {"deals": {}, "fares": {}})
    fresh = now - SEEN_DAYS * 86400
    seen = {k: t for k, t in state["deals"].items() if t >= fresh}  # deal id -> time alerted
    fares = {k: v for k, v in state["fares"].items() if v["t"] >= fresh}  # route-month -> last alert
    history = load_json(STATE / "price_history.json", {})
    rates = fetch_rates()
    sent = 0

    caps = {"far_east": cfg["deals"]["far_east_max_eur"], "europe": cfg["deals"]["europe_max_eur"]}
    deals, problems = feeds.check_feeds(rates, caps)
    for deal in deals:
        if deal.id in seen:
            continue
        if notify.send(notify.deal_message(deal)):
            seen[deal.id], sent = now, sent + 1

    token = os.getenv("TRAVELPAYOUTS_TOKEN")
    if token:
        for fare, usual, region in prices.check_routes(cfg["prices"]["routes"], token, history, cfg["prices"]):
            # Same route and month: alert again only if the price fell by another 5%
            key = prices.route_key(fare.origin, fare.destination, fare.month)
            if key in fares and fare.price_eur > 0.95 * fares[key]["price"]:
                continue
            if notify.send(notify.fare_message(fare, usual, region)):
                fares[key], sent = {"t": now, "price": fare.price_eur}, sent + 1
        cutoff = now - HISTORY_DAYS * 86400
        history = {k: [x for x in v if x[0] >= cutoff] for k, v in history.items()}
    else:
        problems.append("TRAVELPAYOUTS_TOKEN not set: own price tracking skipped")

    print(f"{len(deals)} deal(s) matched, {sent} alert(s) sent")
    for p in problems:
        print("note:", p)
    if not dry:
        save_json(STATE / "seen.json", {"deals": seen, "fares": fares})
        save_json(STATE / "price_history.json", history)


if __name__ == "__main__":
    main()
