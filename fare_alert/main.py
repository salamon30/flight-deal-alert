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
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fare_alert import feeds, notify, prices
from fare_alert.money import FALLBACK_RATES, fetch_rates

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "state"
SEEN_DAYS = 21
PRICE_CHECK_GAP = 45 * 60  # seconds: prices are tracked at most about once an hour, deal sites on every run
DIGEST_MAX_WAIT = 26 * 3600  # if no run happened in the evening, the next one sends the digest
BERLIN = ZoneInfo("Europe/Berlin")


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


def prices_due(path: Path, now: float) -> bool:
    """The workflow is scheduled several times an hour because GitHub skips most runs. If two do start
    close together, the second must not record the same cached prices again: that would shorten the
    period "usual price" is learned from. The Actions cache keeps the file's modification time."""
    return not path.exists() or now - path.stat().st_mtime >= PRICE_CHECK_GAP


def urgent(a, cfg: dict) -> bool:
    """Short-haul fares wait for the daily digest, unless they dropped enough to look like an error fare."""
    return a.region not in cfg["digest_regions"] or notify.drop_percent(a) >= notify.ERROR_FARE_DROP


def deal_summary(a, cities: dict, now: int) -> dict:
    """The newest long-haul fare sent, for the live row on my GitHub profile (github.com/salamon30)."""
    f = a.fare
    return {"from": cities.get(f.origin, {}).get("name", f.origin),
            "to": cities.get(f.destination, {}).get("name", f.destination),
            "price_eur": round(f.price_eur), "one_way": f.one_way,
            "found": datetime.fromtimestamp(now, BERLIN).date().isoformat()}


def digest_due(last: int, now: int, hour: int) -> bool:
    if now - last >= DIGEST_MAX_WAIT:
        return True
    local, before = datetime.fromtimestamp(now, BERLIN), datetime.fromtimestamp(last, BERLIN)
    return local.hour >= hour and local.date() != before.date()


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
    digest = state.get("digest", {"last": 0, "waiting": {}})  # short-haul fares not yet sent
    history_file = STATE / "price_history.json"
    history = prices.prune(load_json(history_file, {}))
    tracked = False
    last_deal = None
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
    if token and not prices_due(history_file, now):
        print("price tracking: checked less than 45 minutes ago, skipped")
    elif token:
        tracked = True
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
        for name, group in groups.items():
            if not any(urgent(a, cfg["prices"]) for a in group):
                digest["waiting"][name] = notify.digest_line(group[0], cities)
                record_alerts(fares, group, cities, now)
            elif notify.send(notify.fare_message(group[0], cities, also=group[1:])):
                sent += 1
                record_alerts(fares, group, cities, now)
                if last_deal is None and group[0].region not in cfg["prices"]["digest_regions"]:
                    last_deal = deal_summary(group[0], cities, now)
    else:
        problems.append("TRAVELPAYOUTS_TOKEN not set: own price tracking skipped")

    if digest["waiting"] and digest_due(digest["last"], now, cfg["prices"]["digest_hour"]):
        if notify.send(notify.digest_message(list(digest["waiting"].values())), silent=True):
            digest, sent = {"last": now, "waiting": {}}, sent + 1

    print(f"{len(digest['waiting'])} short-haul fare(s) waiting for the digest")
    print(f"{len(deals)} deal(s) matched, {sent} alert(s) sent")
    for p in problems:
        print("note:", p)
    if not dry:
        save_json(STATE / "seen.json", {"deals": seen, "fares": fares, "digest": digest})
        if last_deal:
            save_json(STATE / "last_deal.json", last_deal)
        if tracked:
            save_json(history_file, history)


if __name__ == "__main__":
    main()
