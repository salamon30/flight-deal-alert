"""Deal sites: people there find error fares and big price drops by hand; this reads their RSS feeds."""

import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from fare_alert.money import find_prices_at, to_eur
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
    one_way: bool = False


def _text(s: str | None) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


# Packages, cruises and hotels are not flight deals, even with a flight inside
NOT_FLIGHT = re.compile(r"\bp\.p\.|\bnights?\b|hotel|cruise|kreuzfahrt|nächte|all inclusive|gutschein|voucher", re.I)


# Not "single" ("single-stop") or a bare "einfach" ("einfach genial" = simply great)
_ONE_WAY = r"one[- ]?way|oneway|einfache strecke|nur hinflug"
_RETURN = r"return|round[- ]?trip|r/t|hin und zurück|hin- und rückflug|retour"
ONE_WAY = re.compile(r"[\s(\[]*(?:" + _ONE_WAY + r")\b", re.I)  # right after a price, "(one-way)" too
RETURN = re.compile(r"[\s(\[]*(?:" + _RETURN + r")\b", re.I)
ONE_WAY_ANYWHERE = re.compile(r"\b(?:" + _ONE_WAY + r")", re.I)
RETURN_ANYWHERE = re.compile(r"\b(?:" + _RETURN + r")\b", re.I)


def choose_price(text: str) -> tuple[float, str, bool] | None:
    """(amount, currency, one_way) for the price to compare with the caps, which are for round trips.
    A price followed by "return" wins; then an unlabelled one; a price followed by "one-way" is used
    only if there is nothing else, and is then marked one-way so its cap can be halved.
    "€490 return or €250 one-way" -> 490; "Frankfurt to New York for €199 one-way" -> 199, one way."""
    labelled = []
    for _, end, amount, cur in find_prices_at(text):
        after = text[end:end + 25]
        rank = 0 if RETURN.match(after) else 2 if ONE_WAY.match(after) else 1
        labelled.append((rank, amount, cur))
    if not labelled:
        return None
    rank, amount, cur = min(labelled, key=lambda x: x[0])  # stable: first price of the best rank
    if rank == 1 and ONE_WAY_ANYWHERE.search(text) and not RETURN_ANYWHERE.search(text):
        return amount, cur, True  # "One-way flights from Frankfurt to New York for €199"
    return amount, cur, rank == 2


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
        # Price: from the title if it has one ("... for €437"), else from the description
        chosen = choose_price(title) or choose_price(description)
        price_eur = price_text = None
        one_way = False
        if chosen:
            amount, cur, one_way = chosen
            price_eur, price_text = to_eur(amount, cur, rates), f"{amount:,.0f} {cur}"
        # Destination: title first; Urlaubspiraten titles are short, so fall back to the link's last
        # part ("/fluege/taiwan-air-china"), not the whole link: "/flight-deals/europe/" names the origin
        slug = link.rstrip("/").rsplit("/", 1)[-1].replace("-", " ")
        region = destination_region(title) or destination_region(slug) or "elsewhere"
        deals.append(Deal(
            id=(item.findtext("guid") or link).strip(), source=source, title=title, link=link, region=region,
            price_eur=price_eur, price_text=price_text, one_way=one_way,
            error_fare=bool(ERROR_FARE.search(title + " " + description + " " + " ".join(categories))),
        ))
    return deals


def worth_alerting(deal: Deal, caps: dict[str, float]) -> bool:
    if deal.error_fare:
        return True
    cap = caps.get(deal.region)
    if cap is None or deal.price_eur is None:
        return False
    return deal.price_eur <= (cap / 2 if deal.one_way else cap)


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
