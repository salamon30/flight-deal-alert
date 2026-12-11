"""Finds your Telegram chat id, once, during setup.

1. In Telegram, talk to @BotFather, send /newbot, and copy the token it gives you.
2. Send any message (e.g. "hi") to your new bot.
3. Run:  TELEGRAM_BOT_TOKEN=... python -m fare_alert.telegram_setup
   It prints your chat id and sends you a test message.
"""

import json
import os
import sys
import urllib.parse
import urllib.request


def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        sys.exit("Set TELEGRAM_BOT_TOKEN first (see the instructions at the top of this file).")
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=30) as r:
        updates = json.loads(r.read()).get("result", [])
    chats = {u["message"]["chat"]["id"]: u["message"]["chat"].get("first_name", "") for u in updates if "message" in u}
    if not chats:
        sys.exit("No messages yet: send any message to your bot in Telegram, then run this again.")
    for chat_id, name in chats.items():
        print(f"TELEGRAM_CHAT_ID={chat_id}   ({name})")
        text = "✅ Bilet alarmı bağlandı. Ucuz bilet olunca buraya yazacağım."
        body = urllib.parse.urlencode({"chat_id": chat_id, "text": text})
        urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", body.encode(), timeout=30)


if __name__ == "__main__":
    main()
