"""Finding prices in text and converting them to EUR."""

import re
import urllib.request
import xml.etree.ElementTree as ET

ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
# Used only if the ECB file cannot be fetched (units of currency per 1 EUR, December 2026)
FALLBACK_RATES = {"EUR": 1.0, "USD": 1.09, "GBP": 0.83, "TRY": 55.5, "PLN": 4.46, "CZK": 24.5, "HUF": 368,
                  "CHF": 0.93, "CAD": 1.5, "AUD": 1.65, "NZD": 1.85}

# Symbols, and dollar prefixes: "CA$450" is Canadian, not US dollars
# A dollar prefix counts only as a whole word: "USA$300" and "NYC$300" are plain dollars
_SYMBOL = r"(?P<sym>(?<![A-Za-z])(?:US|CA|C|AU|A|NZ)\$|\$|€|£|₺)"
# Words are matched case-sensitively and as whole words, so "aircraft 787" is not 787 forints
# and "Try 2 airlines" is not 2 lira
# (lower-case codes too, except "try" and "ft", which are ordinary words)
_WORD = (r"(?P<word>EUR|GBP|USD|TRY|PLN|CZK|CHF|HUF|CAD|AUD|NZD|Euro|EURO|euro|TL|Ft|zł|Kč"
         r"|eur|gbp|usd|pln|czk|chf|huf|cad|aud|nzd|tl)")
SYMBOLS = {"$": "USD", "US$": "USD", "CA$": "CAD", "C$": "CAD", "AU$": "AUD", "A$": "AUD", "NZ$": "NZD",
           "€": "EUR", "£": "GBP", "₺": "TRY", "Euro": "EUR", "EURO": "EUR", "euro": "EUR", "TL": "TRY",
           "Ft": "HUF", "zł": "PLN", "Kč": "CZK"}
# Thousands separated by "." "," or a non-breaking space, never a plain space: in "€99 2027 dates"
# the price is 99, not 99,202
_NUM = r"(?P<num>\d{1,3}(?:[.,\u00a0\u202f]\d{3})+|\d+)(?:[.,]\d{1,2})?(?![\d])"
PRICE_BEFORE = re.compile(r"(?:" + _SYMBOL + r"|(?<![A-Za-z])" + _WORD + r")\s?" + _NUM)
PRICE_AFTER = re.compile(r"(?<![\w.,$€£₺])" + _NUM + r"\s?(?:" + _SYMBOL + r"|" + _WORD + r"(?![A-Za-z]))")


def _number(s: str) -> float:
    return float(re.sub(r"[.,\u00a0\u202f]", "", s))


def _currency(m: re.Match) -> str:
    unit = m.group("sym") or m.group("word")
    return SYMBOLS.get(unit, "TRY" if unit == "tl" else unit.upper())


def find_prices_at(text: str) -> list[tuple[int, int, float, str]]:
    """All (start, end, amount, currency) in the text, in order of appearance."""
    found = {}
    for pattern in (PRICE_BEFORE, PRICE_AFTER):
        for m in pattern.finditer(text):
            found.setdefault(m.start("num"), (m.start(), m.end(), _number(m.group("num")), _currency(m)))
    return sorted(found.values())


def find_prices(text: str) -> list[tuple[float, str]]:
    """All (amount, currency) pairs in the text, in order of appearance."""
    return [(amount, cur) for _, _, amount, cur in find_prices_at(text)]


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
