# Flight deal alert

A Telegram message when a flight anywhere becomes very cheap, error fares included. Runs on GitHub Actions every 3 hours, so no computer has to stay on.

## Two ways it finds deals

1. **Deal sites** (no key needed): reads the RSS feeds of [Fly4free](https://www.fly4free.com/) and [Urlaubspiraten](https://www.urlaubspiraten.de/), where people find error fares and big price drops by hand. Alerts when the price is under the destination region's cap in `config.toml` (round trip: Far East €450, Oceania €650, South America €450, North America €300, Africa/India/Indian Ocean €250, North Africa/Middle East/Gulf/Central Asia €80, Europe/Turkey €40), or always when the post says "error fare".
2. **Own price tracking** (free [Travelpayouts](https://www.travelpayouts.com/) token), in two directions, for each of the next 6 months:
   - **out:** round trips from 15 airports within reach of Regensburg (Munich, Memmingen, Nuremberg, Frankfurt, Berlin, Vienna, Salzburg, Prague, Budapest, Zurich) or in Turkey (Istanbul IST/SAW, Ankara, Izmir, Antalya) **to everywhere**;
   - **home:** one-way flights **from everywhere** to Istanbul (IST/SAW) and the airports a few hours from Regensburg (Munich, Memmingen, Nuremberg, Prague, Vienna, Salzburg, Frankfurt), e.g. Tokyo → Istanbul; caps are half the round-trip caps.

   One request per airport and month covers every route Aviasales users searched in the last 48 hours: about 20,000 routes per run. Domestic routes are skipped. A route is alerted when its fare is
   - **40% or more below its usual (median) price** and at most 1.5x the region's cap (so "less expensive than usual" is not enough), or
   - **under 0.6x the region's cap** (e.g. €270 round trip to the Far East), even before the route has a history.

   One message per far-away city and direction, with other cheap airports and months listed in it. Routes need about 1.5 days of history before the relative rule applies. The history lives in the GitHub Actions cache, not in the repository.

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
- GitHub pauses scheduled workflows in repositories with no activity for 60 days; a commit is made whenever an alert is sent, but check the Actions tab once in a while.
