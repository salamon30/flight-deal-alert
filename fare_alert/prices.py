"""Own price tracking with the Travelpayouts (Aviasales) Data API.

The API returns the cheapest fares that Aviasales users found in the last 48 hours: cached
prices, not live airline quotes. That is enough to notice that a route has become unusually
cheap; the price is confirmed on the booking site before buying anyway.
"""

import json
import statistics
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date

API = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"


@dataclass
class Fare:
    origin: str
    destination: str
    month: str
    price_eur: float
    departure_at: str
    return_at: str | None
    airline: str
    transfers: int
    link: str


def months(n: int, today: date | None = None) -> list[str]:
    today = today or date.today()
    out, y, m = [], today.year, today.month
    for _ in range(n):
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def cheapest(origin: str, destination: str, month: str, token: str, timeout: float = 30) -> Fare | None:
    params = {"origin": origin, "destination": destination, "departure_at": month, "return_at": month,
              "one_way": "false", "sorting": "price", "currency": "eur", "limit": 1, "unique": "false"}
    req = urllib.request.Request(f"{API}?{urllib.parse.urlencode(params)}", headers={"X-Access-Token": token})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read())
    if not data.get("success") or not data.get("data"):
        return None
    d = data["data"][0]
    return Fare(origin=origin, destination=destination, month=month, price_eur=float(d["price"]),
                departure_at=d.get("departure_at", ""), return_at=d.get("return_at"),
                airline=d.get("airline", ""), transfers=int(d.get("transfers", 0)),
                link="https://www.aviasales.com" + d.get("link", ""))


def route_key(origin: str, destination: str, month: str) -> str:
    return f"{origin}-{destination}-{month}"


def is_unusually_cheap(price: float, history: list[float], drop: float, min_history: int) -> tuple[bool, float | None]:
    """True if the price is at least `drop` below the route's usual (median) price.
    The median, not the mean, so one earlier odd price does not move "usual"."""
    if len(history) < min_history:
        return False, None
    usual = statistics.median(history)
    return price <= (1 - drop) * usual, usual


def check_routes(routes: list[dict], token: str, history: dict, cfg: dict, pause: float = 0.4):
    """Yields (fare, usual_price, region) for unusually cheap fares; records every price in `history`."""
    now = int(time.time())
    for group in routes:
        for o in group["origins"]:
            for d in group["destinations"]:
                if o == d:
                    continue
                for month in months(cfg["months_ahead"]):
                    try:
                        fare = cheapest(o, d, month, token)
                    except Exception:  # noqa: BLE001 - one failed request must not stop the run
                        fare = None
                    time.sleep(pause)
                    if fare is None:
                        continue
                    key = route_key(o, d, month)
                    past = [p for _, p in history.get(key, [])]
                    cheap, usual = is_unusually_cheap(fare.price_eur, past, cfg["drop_vs_usual"], cfg["min_history"])
                    history.setdefault(key, []).append([now, fare.price_eur])
                    if cheap:
                        yield fare, usual, group["region"]
