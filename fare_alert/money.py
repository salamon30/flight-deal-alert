"""Finding prices in text and converting them to EUR."""

import re
import urllib.request
import xml.etree.ElementTree as ET

ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
# Used only if the ECB file cannot be fetched (units of currency per 1 EUR, December 2026)
FALLBACK_RATES = {"EUR": 1.0, "USD": 1.09, "GBP": 0.83, "TRY": 55.5, "PLN": 4.46, "CZK": 24.5, "HUF": 368, "CHF": 0.93}

SYMBOLS = {"€": "EUR", "eur": "EUR", "euro": "EUR", "£": "GBP", "gbp": "GBP", "$": "USD", "usd": "USD",
           "tl": "TRY", "try": "TRY", "₺": "TRY", "zł": "PLN", "pln": "PLN", "czk": "CZK", "kč": "CZK",
           "chf": "CHF", "huf": "HUF", "ft": "HUF"}
_CUR = r"(€|£|\$|₺|eur(?:o)?|gbp|usd|tl|try|zł|pln|czk|kč|chf|huf|ft)"
_NUM = r"(\d{1,3}(?:[.,\s]\d{3})+|\d+)(?:[.,]\d{1,2})?"
PRICE_BEFORE = re.compile(_CUR + r"\s?" + _NUM, re.I)  # €499, £ 380
PRICE_AFTER = re.compile(r"(?<![\w.,])" + _NUM + r"\s?" + _CUR + r"(?!\w)", re.I)  # 499€, 7.450 TL


def _number(s: str) -> float:
    return float(re.sub(r"[.,\s]", "", s))


def find_prices(text: str) -> list[tuple[float, str]]:
    """All (amount, currency) pairs in the text, in order of appearance."""
    found = []
    for m in PRICE_BEFORE.finditer(text):
        found.append((m.start(), _number(m.group(2)), SYMBOLS[m.group(1).lower()]))
    for m in PRICE_AFTER.finditer(text):
        found.append((m.start(), _number(m.group(1)), SYMBOLS[m.group(2).lower()]))
    return [(amount, cur) for _, amount, cur in sorted(found)]


def fetch_rates(timeout: float = 20) -> dict[str, float]:
    try:
        with urllib.request.urlopen(ECB_URL, timeout=timeout) as r:
            root = ET.fromstring(r.read())
        rates = {"EUR": 1.0}
        for el in root.iter():
            if el.get("currency") and el.get("rate"):
                rates[el.get("currency")] = float(el.get("rate"))
        return rates if len(rates) > 5 else FALLBACK_RATES
    except Exception:
        return FALLBACK_RATES


def to_eur(amount: float, currency: str, rates: dict[str, float]) -> float | None:
    rate = rates.get(currency)
    return round(amount / rate, 2) if rate else None
