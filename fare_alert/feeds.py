"""Deal sites: people there find error fares and big price drops by hand; this reads their RSS feeds."""

import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from fare_alert.money import find_prices, to_eur
from fare_alert.regions import ERROR_FARE, destination_region

FEEDS = {
    "Fly4free": "https://www.fly4free.com/feed/",
    "Urlaubspiraten": "https://www.urlaubspiraten.de/feed",
}
USER_AGENT = "Mozilla/5.0 (compatible; fare-alert/1.0; personal deal notifier)"


@dataclass
class Deal:
    id: str
    source: str
    title: str
    link: str
    region: str
    price_eur: float | None
    price_text: str | None
    error_fare: bool


def _text(s: str | None) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


# Packages, cruises and hotels are not flight deals, even with a flight inside
NOT_FLIGHT = re.compile(r"\bp\.p\.|\bnights?\b|hotel|cruise|kreuzfahrt|nächte|all inclusive|gutschein|voucher", re.I)


def is_flight(source: str, link: str, title: str, categories: list[str]) -> bool:
    cats = {c.lower() for c in categories}
    if NOT_FLIGHT.search(title):
        return False
    if source == "Urlaubspiraten":
        return "/fluege/" in link
    if cats & {"hotel", "news", "travel news"}:
        return False
    return "/flight-deals/" in link or "flight" in title.lower()


def parse(source: str, xml_bytes: bytes, rates: dict) -> list[Deal]:
    deals = []
    for item in ET.fromstring(xml_bytes).iter("item"):
        title, link = _text(item.findtext("title")), (item.findtext("link") or "").strip()
        categories = [c.text or "" for c in item.findall("category")]
        if not is_flight(source, link, title, categories):
            continue
        description = _text(item.findtext("description"))
        # Price: from the title if it has one ("... for €437"), else the first one in the description
        prices = find_prices(title) or find_prices(description)
        price_eur = price_text = None
        if prices:
            # "from €137 one-way or €260 return": the caps are for round trips, so take the return price
            one_way_first = len(prices) > 1 and re.search(r"one[- ]way|oneway|one way", title, re.I)
            amount, cur = prices[-1] if one_way_first else prices[0]
            price_eur, price_text = to_eur(amount, cur, rates), f"{amount:,.0f} {cur}"
        # Destination: title first; Urlaubspiraten titles are short, so fall back to the link's last
        # part ("/fluege/taiwan-air-china"), not the whole link: "/flight-deals/europe/" names the origin
        slug = link.rstrip("/").rsplit("/", 1)[-1].replace("-", " ")
        region = destination_region(title) or destination_region(slug) or "elsewhere"
        deals.append(Deal(
            id=(item.findtext("guid") or link).strip(), source=source, title=title, link=link, region=region,
            price_eur=price_eur, price_text=price_text,
            error_fare=bool(ERROR_FARE.search(title + " " + description + " " + " ".join(categories))),
        ))
    return deals


def worth_alerting(deal: Deal, caps: dict[str, float]) -> bool:
    if deal.error_fare:
        return True
    cap = caps.get(deal.region)
    return cap is not None and deal.price_eur is not None and deal.price_eur <= cap


def fetch(url: str, timeout: float = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def check_feeds(rates: dict, caps: dict[str, float]) -> tuple[list[Deal], list[str]]:
    """Deals worth an alert, and the problems met (a feed that failed does not stop the others)."""
    hits, problems = [], []
    for source, url in FEEDS.items():
        try:
            deals = parse(source, fetch(url), rates)
        except Exception as e:  # noqa: BLE001 - one broken feed must not stop the run
            problems.append(f"{source}: {type(e).__name__}: {e}")
            continue
        hits += [d for d in deals if worth_alerting(d, caps)]
    return hits, problems
