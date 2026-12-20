"""Telegram messages. Without a bot token the message is printed instead (dry run)."""

import html
import json
import os
import urllib.error
import urllib.parse
import urllib.request

ERROR_FARE_DROP = 60  # % below the usual price: probably a mistake
DIGEST_LINES = 10

REGION_NAME = {
    "far_east": "Uzakdoğu",
    "oceania": "Avustralya / Okyanusya",
    "south_america": "Güney Amerika",
    "north_america": "Kuzey Amerika / Karayipler",
    "middle_east_africa_india": "Afrika / Hindistan / Hint Okyanusu",
    "near_east": "Kuzey Afrika / Orta Doğu / Orta Asya",
    "europe": "Avrupa / Türkiye",
    "elsewhere": "Diğer",
}


def deal_message(deal) -> str:
    head = "⚠️ <b>FİYAT HATASI OLABİLİR</b>" if deal.error_fare else "✈️ <b>Ucuz bilet</b>"
    if deal.price_eur is not None:
        price = f"{deal.price_text} (≈ €{deal.price_eur:,.0f}){' tek yön' if deal.one_way else ''}"
    else:
        price = "fiyat ilanda"
    return (f"{head} · {REGION_NAME.get(deal.region, '')}\n"
            f"{html.escape(deal.title)}\n"
            f"💶 {html.escape(price)}\n"
            f"🔗 {html.escape(deal.link)}\n"
            f"<i>Kaynak: {html.escape(deal.source)}</i>")


def drop_percent(alert) -> float:
    return 100 * (1 - alert.fare.price_eur / alert.usual) if alert.usual else 0


def google_flights(f) -> str:
    """A live search for the same airports and dates: the alert's own price is a cached one."""
    q = f"Flights from {f.origin_airport or f.origin} to {f.destination_airport or f.destination}"
    q += f" on {f.departure_at[:10]}" + (f" through {f.return_at[:10]}" if f.return_at else " one way")
    return "https://www.google.com/travel/flights?" + urllib.parse.urlencode({"q": q})


def digest_line(alert, cities: dict) -> dict:
    f = alert.fare
    names = [html.escape(cities.get(c, {}).get("name", c)) for c in (f.origin, f.destination)]
    drop = drop_percent(alert)
    text = (f"<b>€{f.price_eur:,.0f}</b> {names[0]} → {names[1]} {'tek yön' if f.one_way else 'gidiş-dönüş'}"
            f"{f' (%{drop:.0f} ucuz)' if drop > 0 else ''}, {f.departure_at[:10]}"
            f"{f' → {f.return_at[:10]}' if f.return_at else ''}"
            f" · <a href=\"{html.escape(google_flights(f))}\">kontrol et</a>")
    return {"drop": round(drop), "text": text}


def digest_message(lines: list[dict]) -> str:
    """Short-haul fares of the day in one message, biggest drops first."""
    best = sorted(lines, key=lambda x: -x["drop"])
    more = f"\n(+{len(best) - DIGEST_LINES} tane daha)" if len(best) > DIGEST_LINES else ""
    return ("🗓 <b>Günün kısa mesafe fırsatları</b>\n\n"
            + "\n".join("• " + x["text"] for x in best[:DIGEST_LINES]) + more)


def fare_message(alert, cities: dict, also: list = ()) -> str:
    f = alert.fare

    def city(code: str, airport: str) -> str:
        return f"{html.escape(cities.get(code, {}).get('name', code))} ({airport or code})"

    dates = f.departure_at[:10] + (f" → {f.return_at[:10]}" if f.return_at else "")
    stops = "aktarmasız" if f.transfers == 0 else f"{f.transfers} aktarma"
    drop = drop_percent(alert)
    if drop > 0:
        head = "⚠️ <b>FİYAT HATASI OLABİLİR</b>" if drop >= ERROR_FARE_DROP else "📉 <b>Fiyat düştü</b>"
        compare = f"Bu rotanın normali: €{alert.usual:,.0f} (%{drop:.0f} ucuz)\n"
    else:
        head, compare = "⚠️ <b>Çok ucuz</b>", "Bu bölge için çok düşük bir fiyat\n"
    return (f"{head} · {REGION_NAME.get(alert.region, '')}\n"
            f"<b>{city(f.origin, f.origin_airport)} → {city(f.destination, f.destination_airport)}</b> "
            f"{'tek yön' if f.one_way else 'gidiş-dönüş'} "
            f"<b>€{f.price_eur:,.0f}</b>\n"
            f"{compare}"
            f"📅 {dates} · {html.escape(f.airline)} · {stops}\n"
            f"{_also(also)}"
            f"🔎 <a href=\"{html.escape(google_flights(f))}\">Google Flights'ta güncel fiyata bak</a>\n"
            f"🔗 {html.escape(f.link)}\n"
            f"<i>Önbellekteki fiyat: almadan önce sitede kontrol et.</i>")


def _also(others: list) -> str:
    """Other cheap fares for the same city: "Ayrıca: IST 2027-02 €140, SAW 2027-03 €150 (+3)"."""
    if not others:
        return ""
    def near(a) -> str:  # the home-side airport: destination of a flight home, origin of a round trip
        f = a.fare
        return (f.destination_airport or f.destination) if f.one_way else (f.origin_airport or f.origin)

    shown = ", ".join(f"{near(a)} {a.fare.month} €{a.fare.price_eur:,.0f}" for a in others[:4])
    more = f" (+{len(others) - 4})" if len(others) > 4 else ""
    return f"➕ Ayrıca: {shown}{more}\n"


def send(text: str, silent: bool = False) -> bool:
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("[dry run]\n" + text + "\n")
        return True
    body = urllib.parse.urlencode({"chat_id": chat, "text": text, "parse_mode": "HTML",
                                   "disable_notification": "true" if silent else "false"}).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", body, timeout=30) as r:
            return bool(json.loads(r.read()).get("ok"))
    except urllib.error.HTTPError as e:
        # Telegram's own error text ("can't parse entities ...") helps; the URL holds the token: never print it
        print(f"Telegram error: HTTP {e.code}: {e.read()[:300].decode(errors='replace')}")
        return False
    except Exception as e:  # noqa: BLE001
        print(f"Telegram error: {type(e).__name__}")
        return False
