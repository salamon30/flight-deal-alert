"""Telegram messages. Without a bot token the message is printed instead (dry run)."""

import html
import json
import os
import urllib.parse
import urllib.request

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
    price = f"{deal.price_text} (≈ €{deal.price_eur:,.0f})" if deal.price_eur else "fiyat ilanda"
    return (f"{head} · {REGION_NAME.get(deal.region, '')}\n"
            f"{html.escape(deal.title)}\n"
            f"💶 {price}\n"
            f"🔗 {deal.link}\n"
            f"<i>Kaynak: {deal.source}</i>")


def fare_message(alert, cities: dict, also: list = ()) -> str:
    f = alert.fare

    def city(code: str) -> str:
        return f"{cities.get(code, {}).get('name', code)} ({code})"

    dates = f.departure_at[:10] + (f" → {f.return_at[:10]}" if f.return_at else "")
    stops = "aktarmasız" if f.transfers == 0 else f"{f.transfers} aktarma"
    if alert.usual:
        drop = 100 * (1 - f.price_eur / alert.usual)
        head = "⚠️ <b>FİYAT HATASI OLABİLİR</b>" if drop >= 60 else "📉 <b>Fiyat düştü</b>"
        compare = f"Bu rotanın normali: €{alert.usual:,.0f} (%{drop:.0f} ucuz)\n"
    else:
        head, compare = "⚠️ <b>Çok ucuz</b>", "Bu bölge için çok düşük bir fiyat\n"
    return (f"{head} · {REGION_NAME.get(alert.region, '')}\n"
            f"<b>{city(f.origin)} → {city(f.destination)}</b> {'tek yön' if f.one_way else 'gidiş-dönüş'} "
            f"<b>€{f.price_eur:,.0f}</b>\n"
            f"{compare}"
            f"📅 {dates} · {f.airline} · {stops}\n"
            f"{_also(also)}"
            f"🔗 {html.escape(f.link)}\n"
            f"<i>Önbellekteki fiyat: almadan önce sitede kontrol et.</i>")


def _also(others: list) -> str:
    """Other cheap fares for the same city: "Ayrıca: IST 2027-02 €140, SAW 2027-03 €150 (+3)"."""
    if not others:
        return ""
    def near(a) -> str:  # the home-side airport: destination of a flight home, origin of a round trip
        return a.fare.destination if a.fare.one_way else a.fare.origin

    shown = ", ".join(f"{near(a)} {a.fare.month} €{a.fare.price_eur:,.0f}" for a in others[:4])
    more = f" (+{len(others) - 4})" if len(others) > 4 else ""
    return f"➕ Ayrıca: {shown}{more}\n"


def send(text: str) -> bool:
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("[dry run]\n" + text + "\n")
        return True
    body = urllib.parse.urlencode({"chat_id": chat, "text": text, "parse_mode": "HTML"}).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", body, timeout=30) as r:
            return bool(json.loads(r.read()).get("ok"))
    except Exception as e:  # noqa: BLE001
        print(f"Telegram error: {type(e).__name__}")  # never print the token-bearing URL
        return False
