"""Own price tracking with the Travelpayouts (Aviasales) Data API: from each origin to everywhere.

One request per origin and month returns the cheapest round trip to every destination that
Aviasales users searched in the last 48 hours (about 170 destinations from Munich). These are
cached prices, not live airline quotes: enough to notice that a route became unusually cheap;
the price is confirmed on the booking site before buying anyway.

A fare is alerted when it is far below that route's usual price AND cheap in absolute terms for
its region, so a route that is merely "less expensive than usual" does not send a message.
"""

import json
import statistics
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date

from fare_alert.regions import region_of_country

API = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
CITIES = "https://api.travelpayouts.com/data/en/cities.json"
KEEP = 60  # price observations kept per route: about a week at 8 runs a day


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


@dataclass
class Alert:
    fare: Fare
    usual: float | None  # None: alerted on the absolute rule, before the route has a history
    region: str


def months(n: int, today: date | None = None) -> list[str]:
    today = today or date.today()
    out, y, m = [], today.year, today.month
    for _ in range(n):
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _get(url: str, token: str | None = None, timeout: float = 60):
    headers = {"X-Access-Token": token} if token else {}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
        return json.loads(r.read())


def load_cities() -> dict[str, dict]:
    """City code -> {"name", "country"}; empty if the file cannot be fetched (codes are shown instead)."""
    try:
        return {c["code"]: {"name": c.get("name") or c["code"], "country": c.get("country_code", "")}
                for c in _get(CITIES)}
    except Exception:  # noqa: BLE001
        return {}


def cheapest_everywhere(origin: str, month: str, token: str) -> list[Fare]:
    params = {"origin": origin, "departure_at": month, "one_way": "false", "unique": "true",
              "sorting": "price", "currency": "eur", "limit": 1000}
    data = _get(f"{API}?{urllib.parse.urlencode(params)}", token)
    if not data.get("success"):
        raise RuntimeError(f"Travelpayouts error for {origin} {month}: {str(data)[:200]}")
    return [Fare(origin=origin, destination=d["destination"], month=month, price_eur=float(d["price"]),
                 departure_at=d.get("departure_at", ""), return_at=d.get("return_at"),
                 airline=d.get("airline", ""), transfers=int(d.get("transfers") or 0),
                 link="https://www.aviasales.com" + d.get("link", ""))
            for d in data.get("data", []) if d.get("price")]


def route_key(origin: str, destination: str, month: str) -> str:
    return f"{origin}-{destination}-{month}"


def judge(price: float, history: list[float], cap: float | None, cfg: dict) -> tuple[bool, float | None]:
    """(alert?, usual price). Two ways to alert:
    - relative: at least `drop_vs_usual` below the route's median, and at most `cap_factor` x the region's cap;
    - absolute: under `error_fare_factor` x the region's cap, even before the route has a history.
    The median, not the mean, so one earlier odd price does not move "usual"."""
    if cap is None:
        return False, None
    usual = statistics.median(history) if len(history) >= cfg["min_history"] else None
    if price <= cfg["error_fare_factor"] * cap:
        return True, usual
    if usual is None:
        return False, None
    return price <= (1 - cfg["drop_vs_usual"]) * usual and price <= cfg["cap_factor"] * cap, usual


def check(origins: list[str], token: str, history: dict, cfg: dict, caps: dict, cities: dict,
          pause: float = 0.5) -> tuple[list[Alert], list[str]]:
    """Alerts, and problems met. Records every price in `history` (route key -> recent prices)."""
    alerts, problems = [], []
    for origin in origins:
        for month in months(cfg["months_ahead"]):
            try:
                fares = cheapest_everywhere(origin, month, token)
            except Exception as e:  # noqa: BLE001 - one failed request must not stop the run
                problems.append(f"{origin} {month}: {type(e).__name__}: {e}")
                continue
            finally:
                time.sleep(pause)
            for fare in fares:
                region = region_of_country(cities.get(fare.destination, {}).get("country", ""))
                key = route_key(fare.origin, fare.destination, month)
                past = history.get(key, [])
                ok, usual = judge(fare.price_eur, past, caps.get(region), cfg)
                history[key] = (past + [fare.price_eur])[-KEEP:]
                if ok:
                    alerts.append(Alert(fare, usual, region))
    return alerts, problems
