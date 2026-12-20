from datetime import date

import pytest

from fare_alert import feeds, prices
from fare_alert.money import FALLBACK_RATES, find_prices, to_eur
from fare_alert.regions import destination_region

RATES = FALLBACK_RATES


@pytest.mark.parametrize("text,expected", [
    ("Cheap flights from Frankfurt to Seoul, South Korea from €499", [(499, "EUR")]),
    ("from London to Philippines for £380", [(380, "GBP")]),
    ("Istanbul - Seul 7.450 TL", [(7450, "TRY")]),
    ("Flüge nach Taiwan ab 466€ hin und zurück", [(466, "EUR")]),
    ("Premium Economy to Japan from €1,298", [(1298, "EUR")]),
    ("Holiday for 4 people", []),
])
def test_find_prices(text, expected):
    assert find_prices(text) == expected


def test_to_eur():
    assert to_eur(7450, "TRY", {"TRY": 55.5}) == pytest.approx(134.23, abs=0.01)
    assert to_eur(10, "XYZ", RATES) is None


@pytest.mark.parametrize("text,region", [
    ("Cheap flights from Frankfurt to Seoul", "far_east"),
    ("Flights from Poland to Puerto Vallarta, Mexico", "north_america"),  # the origin must not decide
    ("Xmas in Cape Verde from Warsaw to the island of Sal", "middle_east_africa_india"),  # "island" is not Iceland here
    ("Flights from Munich to Buenos Aires for €480", "south_america"),
    ("Cheap flights from London to Melbourne & Sydney", "oceania"),
    ("Prague to New York for €304", "north_america"),
    ("Macau + Bangkok from London for only £500", "far_east"),
    ("Cheap flights from Berlin to Antalya for €39", "europe"),
    ("Günstige Flüge nach Taiwan", "far_east"),
    ("Namibia from €625! Flights from Vienna", "middle_east_africa_india"),
    ("Nice deal! Flights from Munich to Tokyo", "far_east"),
])
def test_destination_region(text, region):
    assert destination_region(text) == region


FEED = b"""<?xml version="1.0"?><rss><channel>
<item><title>Flights from Istanbul to Seoul for 7.450 TL</title><link>https://x/flight-deals/europe/a/</link>
  <guid>a</guid><category>Europe</category></item>
<item><title>Flights from Frankfurt to Seoul from &#8364;499</title><link>https://x/flight-deals/europe/b/</link>
  <guid>b</guid></item>
<item><title>ERROR FARE: Vienna to Bangkok</title><link>https://x/flight-deals/europe/c/</link><guid>c</guid></item>
<item><title>4* hotel in Rome for &#8364;29/double</title><link>https://x/hotel/d/</link><guid>d</guid>
  <category>Hotel</category></item>
<item><title>Flights from Munich to Rome for &#8364;19</title><link>https://x/flight-deals/europe/e/</link><guid>e</guid></item>
</channel></rss>"""


def test_feed_rules():
    deals = {d.id: d for d in feeds.parse("Fly4free", FEED, {"EUR": 1.0, "TRY": 55.5})}
    assert "d" not in deals  # hotels are skipped
    caps = {"far_east": 450, "europe": 40}  # regions without a cap are not watched
    alert = {i for i, d in deals.items() if feeds.worth_alerting(d, caps)}
    # 134 EUR to Seoul: yes; 499 EUR: over the cap; error fare without a price: yes; 19 EUR in Europe: yes
    assert alert == {"a", "c", "e"}
    assert deals["c"].error_fare and deals["c"].price_eur is None


def test_one_way_and_return_takes_the_return_price():
    xml = (b"<rss><channel><item><title>Flights from Istanbul to South Korea from &#8364;137 one-way or "
           b"&#8364;260 return</title><link>https://x/flight-deals/europe/k/</link><guid>k</guid></item></channel></rss>")
    (deal,) = feeds.parse("Fly4free", xml, {"EUR": 1.0})
    assert deal.price_eur == 260 and deal.region == "far_east"


CFG = {"drop_vs_usual": 0.4, "min_history": 6, "cap_factor": 1.5, "error_fare_factor": 0.6, "error_fare_min_drop": 0.2}


def test_relative_drop_needs_history_and_a_real_drop():
    history = [600, 620, 580, 610, 590, 605]
    assert prices.judge(350, history[:3], 450, CFG) == (False, None)  # not enough history yet
    assert prices.judge(350, history, 450, CFG) == (True, 602.5)
    assert not prices.judge(400, history, 450, CFG)[0]  # 34% below usual: not enough
    # One earlier odd price does not move "usual" much (median, not mean)
    assert prices.judge(350, history + [5000], 450, CFG)[1] == 605


def test_relative_drop_must_also_be_cheap_for_the_region():
    # 40% off a 2000 EUR route is still 1200 EUR: not "very cheap" for the Far East (cap 450 x 1.5)
    assert not prices.judge(1200, [2000] * 6, 450, CFG)[0]


def test_absolute_rule_works_without_history_and_unwatched_regions_never_alert():
    assert prices.judge(260, [], 450, CFG) == (True, None)  # under 0.6 x 450 = 270
    assert prices.judge(280, [], 450, CFG) == (False, None)
    assert prices.judge(10, [500] * 6, None, CFG) == (False, None)


def test_region_of_country():
    from fare_alert.regions import region_of_country
    assert [region_of_country(c) for c in ("KR", "us", "TR", "AU", "BR", "MV", "AQ")] == [
        "far_east", "north_america", "europe", "oceania", "south_america", "middle_east_africa_india", "elsewhere"]


def test_months_wrap_the_year():
    assert prices.months(3, date(2026, 11, 20)) == ["2026-11", "2026-12", "2027-01"]


def test_check_skips_domestic_and_halves_caps_for_flights_home(monkeypatch):
    def fake(code, month, token, home=False):
        f = prices.Fare
        if home:  # one-way to IST: Tokyo 90 EUR (under 0.6 x 450 x 0.5 = 135), Ankara 5 EUR (domestic)
            return [f("TYO", "IST", month, 90, "", None, "TK", 0, "", True),
                    f("ANK", "IST", month, 5, "", None, "TK", 0, "", True)]
        return [f("MUC", "SEL", month, 200, "", "", "OZ", 1, "")]  # 200 > 270? no: 200 < 270 -> alert

    monkeypatch.setattr(prices, "cheapest_everywhere", fake)
    cities = {"TYO": {"country": "JP"}, "IST": {"country": "TR"}, "ANK": {"country": "TR"},
              "MUC": {"country": "DE"}, "SEL": {"country": "KR"}}
    cfg = {**CFG, "out_from": ["MUC"], "home_to": ["IST"], "months_ahead": 1, "one_way_share": 0.5}
    history = {}
    alerts, problems = prices.check(cfg, "token", history, {"far_east": 450, "europe": 40}, cities, pause=0)
    assert problems == []
    assert sorted((a.far_end, a.fare.one_way) for a in alerts) == [("SEL", False), ("TYO", True)]
    assert not any(k.startswith("ANK") for k in history)  # domestic: not even recorded


# --- review fixes (2026-12-11) ---

from fare_alert.feeds import choose_price  # noqa: E402
from fare_alert.prices import Fare, cheapest_everywhere, judge, prune, region_of  # noqa: E402,F401

CFG2 = {"min_history": 12, "drop_vs_usual": 0.4, "cap_factor": 1.5, "error_fare_factor": 0.6,
        "error_fare_min_drop": 0.2}


@pytest.mark.parametrize("text, expected", [
    ("Boeing aircraft 787 flights from Munich to Tokyo", []),
    ("Only 5 seats left 10 days to book", []),
    ("Try 2 airlines to Japan", []),
    ("Only €99 2027 dates from Munich to Tokyo", [(99.0, "EUR")]),
    ("CA$450 or AU$600", [(450.0, "CAD"), (600.0, "AUD")]),
    ("Istanbul - Seul 7.450 TL", [(7450.0, "TRY")]),
])
def test_prices_ignore_words_and_years(text, expected):
    assert find_prices(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("€490 return or €250 one-way", (490.0, "EUR", False)),
    ("from €137 one-way or €260 return", (260.0, "EUR", False)),
    ("Frankfurt to New York for €199 one-way", (199.0, "EUR", True)),
    ("Tokyo for €450", (450.0, "EUR", False)),
])
def test_choose_price_prefers_return(text, expected):
    assert choose_price(text) == expected


@pytest.mark.parametrize("text, region", [
    ("Réunion from €493 return! Direct flights from Paris to the Indian Ocean", "middle_east_africa_india"),
    ("Munich to Tokyo! Book up to May 2027 for €350", "far_east"),
    ("Vienna to Bali (return to Munich) for €390", "far_east"),
    ("Cheap flights from Vienna to Riyadh", "near_east"),
])
def test_destination_review_cases(text, region):
    assert destination_region(text) == region


def test_absolute_rule_needs_a_real_drop_once_usual_is_known():
    history = [20.0] * 12
    assert judge(24, history, 40, CFG2) == (False, 20.0)  # above usual: never "price dropped"
    assert judge(20, history, 40, CFG2) == (False, 20.0)  # always this cheap: not news
    assert judge(15, history, 40, CFG2) == (True, 20.0)  # 25 % below usual and very cheap
    assert judge(20, [], 40, CFG2) == (True, None)  # no history yet: absolute rule alone


def test_region_by_longitude():
    assert region_of({"country": "CN", "lon": 87.6}) == "near_east"  # Urumqi
    assert region_of({"country": "CN", "lon": 121.5}) == "far_east"  # Shanghai
    assert region_of({"country": "RU", "lon": 131.9}) == "far_east"  # Vladivostok
    assert region_of({"country": "RU", "lon": 37.6}) == "europe"  # Moscow


def test_prune_drops_past_months():
    from datetime import date
    h = {"MUC-TYO-2026-11": [1], "MUC-TYO-2026-12": [1], "IST-HND-2027-01-ow": [1]}
    assert set(prune(h, date(2026, 12, 11))) == {"MUC-TYO-2026-12", "IST-HND-2027-01-ow"}


def test_duplicate_routes_keep_the_cheapest(monkeypatch):
    rows = [{"origin": "TYO", "destination": "IST", "price": p, "destination_airport": a}
            for p, a in ((300, "IST"), (210, "SAW"))]
    monkeypatch.setattr("fare_alert.prices._get", lambda *a, **k: {"success": True, "data": rows})
    fares = cheapest_everywhere("IST", "2027-02", "t", home=True)
    assert [(f.price_eur, f.destination_airport) for f in fares] == [(210.0, "SAW")]


def test_check_reports_missing_city_list():
    from fare_alert.prices import check
    alerts, problems = check({}, "t", {}, {}, cities={})
    assert alerts == [] and "city list" in problems[0]


# --- second review (2026-12-11) ---

@pytest.mark.parametrize("text, region", [
    ("How to fly from Poland to Mexico for €290", "north_america"),
    ("Ready to fly from Germany to Tokyo for €400", "far_east"),
    ("Time to escape from Vienna to New York for €290", "north_america"),
    ("Back to school! Flights from Frankfurt to Bangkok for €420", "far_east"),
    ("Vienna to Bali (return to Munich) for €390", "far_east"),
    ("Munich to Tokyo! Book up to May 2027 for €350", "far_east"),
])
def test_destination_ignores_to_before_the_route(text, region):
    assert destination_region(text) == region


@pytest.mark.parametrize("text, expected", [
    ("One-way flights from Frankfurt to New York for €199", (199.0, "EUR", True)),
    ("One-Way-Flüge nach New York ab 199€", (199.0, "EUR", True)),
    ("Flights to Tokyo from €137 (one-way) or €260 (return)", (260.0, "EUR", False)),
    ("Flüge nach New York ab 370€ einfach genial!", (370.0, "EUR", False)),
    ("Bangkok for €250 single-stop", (250.0, "EUR", False)),
])
def test_choose_price_reads_one_way_labels(text, expected):
    assert choose_price(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("USA$300", [(300.0, "USD")]),
    ("NYC$300", [(300.0, "USD")]),
    ("ab 399 eur", [(399.0, "EUR")]),
    ("for 450 usd", [(450.0, "USD")]),
    ("only 7450 tl", [(7450.0, "TRY")]),
])
def test_currency_prefixes_and_lowercase_codes(text, expected):
    assert find_prices(text) == expected


def test_one_alert_remembers_the_cheapest_price_per_key(monkeypatch, tmp_path):
    from fare_alert import main as m
    from fare_alert.prices import Alert
    cities = {"FMM": {"country": "DE"}, "NUE": {"country": "DE"}, "RAK": {"country": "MA"}}

    def fare(origin, price):
        return Fare(origin, "RAK", "2027-01", price, "2027-01-10", "2027-01-17", "FR", 0, "x",
                    origin_airport=origin, destination_airport="RAK")

    alerts = [Alert(fare("FMM", 40), None, "near_east", "RAK"), Alert(fare("NUE", 47), None, "near_east", "RAK")]
    fares = m.record_alerts({}, [a for a in alerts], cities, now=1)
    assert fares == {"to:RAK:DE:2027-01": {"t": 1, "price": 40}}


# --- digest and schedule (2026-12-20) ---

def _alert(region, price, usual, origin="MUC", dest="SEL", ret="2027-03-14"):
    from fare_alert.prices import Alert
    return Alert(Fare(origin, dest, "2027-03", price, "2027-03-04T10:00", ret, "OZ", 1, "https://x/?a=1&b=2",
                      one_way=ret is None), usual, region, dest)


def test_only_ordinary_short_haul_waits_for_the_digest():
    from fare_alert.main import urgent
    cfg = {"digest_regions": ["europe", "near_east"]}
    assert urgent(_alert("far_east", 400, 700), cfg)
    assert not urgent(_alert("europe", 28, 50), cfg)
    assert not urgent(_alert("europe", 20, None), cfg)
    assert urgent(_alert("europe", 20, 50), cfg)  # 60% below usual


def test_digest_is_sent_once_each_evening_or_when_overdue():
    from datetime import datetime

    from fare_alert.main import BERLIN, digest_due

    def t(day, hour):
        return int(datetime(2026, 12, day, hour, tzinfo=BERLIN).timestamp())

    assert not digest_due(t(19, 19), t(20, 12), 18)
    assert digest_due(t(19, 19), t(20, 18), 18)
    assert not digest_due(t(20, 18), t(20, 23), 18)
    assert digest_due(t(19, 18), t(20, 21), 18)
    assert digest_due(t(18, 22), t(20, 1), 18)  # no run yesterday evening


def test_prices_are_not_tracked_twice_within_45_minutes(tmp_path):
    import os

    from fare_alert.main import prices_due
    f = tmp_path / "h.json"
    assert prices_due(f, 10_000)
    f.write_text("{}")
    os.utime(f, (10_000, 10_000))
    assert not prices_due(f, 10_000 + 20 * 60)
    assert prices_due(f, 10_000 + 60 * 60)


def test_main_queues_short_haul_then_sends_one_digest(monkeypatch, tmp_path):
    import json

    from fare_alert import main as m
    found = [_alert("far_east", 400, 700), _alert("europe", 28, 50, dest="BUD"), _alert("europe", 20, 40, dest="SOF")]
    sent, due = [], [False]
    monkeypatch.setattr(m, "STATE", tmp_path)
    monkeypatch.setattr(m.sys, "argv", ["main"])
    monkeypatch.setenv("TRAVELPAYOUTS_TOKEN", "t")
    monkeypatch.setattr(m, "fetch_rates", lambda: {"EUR": 1.0})
    monkeypatch.setattr(m.feeds, "check_feeds", lambda *a: ([], []))
    monkeypatch.setattr(m.prices, "load_cities", lambda: {"MUC": {"name": "Munich", "country": "DE"}})
    monkeypatch.setattr(m.prices, "check", lambda *a: (found, []))
    monkeypatch.setattr(m.notify, "send", lambda text, silent=False: sent.append((text, silent)) or True)
    monkeypatch.setattr(m, "digest_due", lambda *a: due[0])
    m.main()
    assert len(sent) == 1 and "SEL" in sent[0][0] and not sent[0][1]
    assert len(json.loads((tmp_path / "seen.json").read_text())["digest"]["waiting"]) == 2
    deal = json.loads((tmp_path / "last_deal.json").read_text())
    assert (deal["from"], deal["to"], deal["price_eur"], deal["one_way"]) == ("Munich", "SEL", 400, False)
    due[0] = True
    m.main()  # prices were tracked seconds ago, but the digest still goes out
    assert len(sent) == 2 and sent[1][1] and "BUD" in sent[1][0] and "SOF" in sent[1][0]
    m.main()
    assert len(sent) == 2


def test_fare_message_links_to_a_live_search():
    from fare_alert.notify import fare_message, google_flights
    a = _alert("far_east", 400, 700)
    assert "from+MUC+to+SEL+on+2027-03-04+through+2027-03-14" in google_flights(a.fare)
    assert google_flights(_alert("europe", 20, 40, ret=None).fare).endswith("one+way")
    assert "google.com/travel/flights" in fare_message(a, {})
