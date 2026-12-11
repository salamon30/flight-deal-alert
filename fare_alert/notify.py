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
    "middle_east_africa_india": "Orta Doğu / Afrika / Hindistan",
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


def fare_message(fare, usual: float, region: str) -> str:
    drop = 100 * (1 - fare.price_eur / usual)
    dates = fare.departure_at[:10] + (f" → {fare.return_at[:10]}" if fare.return_at else "")
    stops = "aktarmasız" if fare.transfers == 0 else f"{fare.transfers} aktarma"
    error = "⚠️ <b>FİYAT HATASI OLABİLİR</b>" if drop >= 60 else "📉 <b>Fiyat düştü</b>"
    return (f"{error} · {REGION_NAME.get(region, '')}\n"
            f"<b>{fare.origin} → {fare.destination}</b> gidiş-dönüş <b>€{fare.price_eur:,.0f}</b>\n"
            f"Bu rotanın normali: €{usual:,.0f} (%{drop:.0f} ucuz)\n"
            f"📅 {dates} · {fare.airline} · {stops}\n"
            f"🔗 {fare.link}\n"
            f"<i>Önbellekteki fiyat: almadan önce sitede kontrol et.</i>")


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
