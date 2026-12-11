"""One check: read the deal sites, track prices to everywhere, send Telegram alerts for what is new.

state/seen.json (what was already sent) is committed back to the repository; state/price_history.json
is large and changes every run, so the workflow keeps it in the GitHub Actions cache instead.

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
from fare_alert.money import FALLBACK_RATES, fetch_rates

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "state"
SEEN_DAYS = 21


def load_json(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, indent=0, sort_keys=True) + "\n")


def alert_key(a, cities: dict) -> str:
    """What one alert stands for: direction, far-away city, home-side country, month."""
    near = a.fare.destination if a.fare.one_way else a.fare.origin
    country = cities.get(near, {}).get("country", near)
    return f"{'from' if a.fare.one_way else 'to'}:{a.far_end}:{country}:{a.fare.month}"


def record_alerts(fares: dict, group: list, cities: dict, now: int) -> dict:
    """Remembers what was sent: the cheapest price per key. Two airports of one country can share a
    key (Memmingen 40 EUR, Nuremberg 47 EUR to Marrakech): keeping 47 would make 40 look like a new
    5% drop on the next run and send the same alert again."""
    sent_now: dict[str, float] = {}
    for a in group:
        key = alert_key(a, cities)
        if key not in sent_now or a.fare.price_eur < sent_now[key]:
            sent_now[key] = a.fare.price_eur
    for key, price in sent_now.items():
        fares[key] = {"t": now, "price": price}
    return fares


def main() -> None:
    dry = "--dry-run" in sys.argv
    if dry:
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    cfg = tomllib.loads((ROOT / "config.toml").read_text())
    now = int(time.time())
    state = load_json(STATE / "seen.json", {"deals": {}, "fares": {}})
    fresh = now - SEEN_DAYS * 86400
    seen = {k: t for k, t in state["deals"].items() if t >= fresh}  # deal id -> time alerted
    fares = {k: v for k, v in state["fares"].items() if v["t"] >= fresh}  # see alert_key()
    history = prices.prune(load_json(STATE / "price_history.json", {}))
    rates = fetch_rates()
    sent = 0
    problems: list[str] = []
    if rates is FALLBACK_RATES:
        problems.append("ECB exchange rates could not be fetched: using built-in fallback rates")

    caps = cfg["deals"]["max_eur"]
    deals, feed_problems = feeds.check_feeds(rates, caps)
    problems += feed_problems
    for deal in deals:
        if deal.id in seen:
            continue
        if notify.send(notify.deal_message(deal)):
            seen[deal.id], sent = now, sent + 1

    token = os.getenv("TRAVELPAYOUTS_TOKEN")
    if token:
        cities = prices.load_cities()
        alerts, more = prices.check(cfg["prices"], token, history, caps, cities)
        problems += more
        print(f"price tracking: {len(history)} routes known, {len(alerts)} cheap fare(s) found")
        # Sending: one message per far-away city and direction, so a first run does not flood the chat.
        # Remembering: per city, home country and month, so an alert for Istanbul -> Tokyo in March
        # does not silence Munich -> Tokyo, or another month, for 3 weeks. A fare is new if its key
        # was not alerted yet or its price fell by another 5%.
        groups: dict[str, list] = {}
        for a in sorted(alerts, key=lambda a: a.fare.price_eur):
            if alert_key(a, cities) in fares and a.fare.price_eur > 0.95 * fares[alert_key(a, cities)]["price"]:
                continue
            groups.setdefault(("from:" if a.fare.one_way else "to:") + a.far_end, []).append(a)
        for group in groups.values():
            if notify.send(notify.fare_message(group[0], cities, also=group[1:])):
                sent += 1
                record_alerts(fares, group, cities, now)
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
