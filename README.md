# Flight deal alert

[![tests](https://github.com/salamon30/flight-deal-alert/actions/workflows/tests.yml/badge.svg)](https://github.com/salamon30/flight-deal-alert/actions/workflows/tests.yml)
[![check fares](https://github.com/salamon30/flight-deal-alert/actions/workflows/check.yml/badge.svg)](https://github.com/salamon30/flight-deal-alert/actions/workflows/check.yml)

A Telegram message when a flight anywhere becomes very cheap, error fares included. Runs on GitHub Actions, scheduled three times an hour (GitHub skips most scheduled runs), so no computer has to stay on.

> **At a glance**
>
> - **What:** prices ~20,000 routes per check, several times a day (round trips from 15 airports to everywhere, one-way flights home from everywhere) plus two deal sites, and sends a Telegram message only when a fare is unusually cheap.
> - **How "unusually cheap" is decided:** each route's own median price, learned from its history, combined with an absolute cap per region, so a 2,000 € route falling to 1,200 € does not count as a deal.
> - **Tuned on live data, not guessed:** a first dry run flagged 60 fares; most were ordinary short-haul prices and the same city repeated across months. An absolute cap per region and grouping by city cut that to 3, all genuinely cheap; after adding more airports, moving the Gulf and Central Asia to the short-haul caps cut first-run messages from 9 to 4.
> - **Stack:** Python standard library only (no dependencies), GitHub Actions (cron + cache), Telegram Bot API, Travelpayouts Data API, ECB exchange rates. 67 tests.

<picture>
  <source media="(max-width: 600px)" srcset="docs/how-it-works-mobile.svg">
  <img src="docs/how-it-works.svg" width="100%" alt="How it works, with example prices: check about 20,000 routes, compare each fare with the route's usual price, send long-haul deals at once and short-haul ones in one daily message">
</picture>

<p align="center"><img src="docs/alert.png" alt="Telegram alert: Istanbul to South Korea, 260 EUR return, from Fly4free" width="360"></p>

## Two ways it finds deals

1. **Deal sites** (no key needed): reads the RSS feeds of [Fly4free](https://www.fly4free.com/) and [Urlaubspiraten](https://www.urlaubspiraten.de/), where people find error fares and big price drops by hand. Alerts when the price is under the destination region's cap in `config.toml` (round trip: Far East €450, Oceania €650, South America €450, North America €300, Africa/India/Indian Ocean €250, North Africa/Middle East/Gulf/Central Asia €80, Europe/Turkey €40), or always when the post says "error fare".
2. **Own price tracking** (free [Travelpayouts](https://www.travelpayouts.com/) token), in two directions, for each of the next 6 months:
   - **out:** round trips from 14 cities within reach of Regensburg (Munich, Memmingen, Nuremberg, Frankfurt, Berlin, Vienna, Salzburg, Prague, Budapest, Zurich) or in Turkey (Istanbul, both airports, Ankara, Izmir, Antalya) **to everywhere**; queries use city codes, since the API reports Sabiha Gökçen under Istanbul's code anyway and asking for both airports counted every route twice;
   - **home:** one-way flights **from everywhere** to Istanbul (both airports) and the airports a few hours from Regensburg (Munich, Memmingen, Nuremberg, Prague, Vienna, Salzburg, Frankfurt), e.g. Tokyo → Istanbul; caps are half the round-trip caps.

   One request per airport and month covers every route Aviasales users searched in the last 48 hours: about 20,000 routes per run. Domestic routes are skipped. A route is alerted when its fare is
   - **40% or more below its usual (median) price** and at most 1.5x the region's cap (so "less expensive than usual" is not enough), or
   - **under 0.6x the region's cap** (e.g. €270 round trip to the Far East), even before the route has a history.

   One message per far-away city and direction, with other cheap airports and months listed in it. Routes need 12 earlier checks before the relative rule applies. The history lives in the GitHub Actions cache, not in the repository.

Prices are converted to EUR with the European Central Bank's daily rates. Long-haul fares, deal-site posts and drops of 60% or more are sent at once; other short-haul fares (Europe, North Africa, Middle East, Central Asia) are collected into one silent message each evening. Each fare message links to a live Google Flights search. Each deal is sent once; a route is alerted again only if its price falls by another 5%.

## Design decisions

- **Data sources were checked, not assumed.** Skyscanner's API is limited to approved large partners, Google Flights has no public API, Kiwi.com takes new partners by invitation only, and Amadeus closed its free tier in July 2026. Travelpayouts (Aviasales) is the open option, and one request per airport returns prices to every destination, which makes "everywhere" affordable: about 130 requests per run.
- **Median, not mean.** One odd cached price should not move a route's "usual" price.
- **Relative and absolute together.** Relative drops alone flood the channel with routes that are merely less expensive than usual; absolute caps alone miss a 300 € route falling to 150 €. A fare needs both, or must be cheap enough on its own (under 0.6x the region's cap) to be a likely error fare.
- **Regions by distance, not by map.** Gulf, Iraq and Central Asia started in the long-haul region with India and Africa; a live check then flagged ordinary 60-75 € one-way fares from Erbil and Kuwait. They now share the short/medium-haul caps with North Africa.
- **Destination parsing reads the end of the title.** "Flights from Poland to Mexico" is a Mexico deal; matching any place name sent it to Europe. The text after the last "to"/"nach" decides.
- **State split by size.** What was already sent (small, must not be lost) is committed to the repository; the price history (~400 KB, changes every run) lives in the Actions cache, and a lost cache only means relearning 12 checks per route.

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
