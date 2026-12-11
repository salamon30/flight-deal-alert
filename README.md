# Flight deal alert

A Telegram message when a flight to the Far East or within Europe / Turkey becomes very cheap, error fares included. Runs on GitHub Actions every 3 hours, so no computer has to stay on.

## Two ways it finds deals

1. **Deal sites** (no key needed): reads the RSS feeds of [Fly4free](https://www.fly4free.com/) and [Urlaubspiraten](https://www.urlaubspiraten.de/), where people find error fares and big price drops by hand. Alerts when the destination is in a watched region and the price is under that region's cap (default: €450 round trip to the Far East, €40 within Europe), or always when the post says "error fare".
2. **Own price tracking** (free [Travelpayouts](https://www.travelpayouts.com/) token): the cheapest fare for each route and month in `config.toml` (Istanbul and Munich/Nuremberg to 13 Far East cities, Germany ↔ Turkey, Istanbul ↔ Europe) is recorded every run. Alerts when a fare is **40% or more below that route's usual (median) price**; 60% or more is flagged as a possible error fare. It needs about 1.5 days of history per route before it alerts.

Prices are converted to EUR with the European Central Bank's daily rates. Each deal is sent once; a route is alerted again only if its price falls by another 5%.

## Setup

1. **Telegram bot:** in Telegram, message `@BotFather`, send `/newbot`, copy the token. Send any message to your new bot. Then:
   ```bash
   TELEGRAM_BOT_TOKEN=... python -m fare_alert.telegram_setup   # prints your chat id, sends a test message
   ```
2. **Travelpayouts (optional):** sign up at travelpayouts.com, open *Tools → API*, copy the token.
3. **GitHub secrets:** repository → *Settings → Secrets and variables → Actions*: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TRAVELPAYOUTS_TOKEN`.
4. *Actions → check fares → Run workflow* for a first check.

Local test without sending anything: `python -m fare_alert.main --dry-run`.

## Notes

- Error fares are sometimes cancelled by the airline. Book the flight quickly, but nothing non-refundable (hotels) until the ticket is confirmed.
- Travelpayouts prices are cached from recent searches, not live quotes: check the price on the booking site.
- GitHub pauses scheduled workflows in repositories with no activity for 60 days; the state commits count as activity only when something changes, so check the Actions tab once in a while.
