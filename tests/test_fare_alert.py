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
    ("Xmas in Cape Verde from Warsaw to the island of Sal", None),  # "island" is not Iceland here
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


CFG = {"drop_vs_usual": 0.4, "min_history": 6, "cap_factor": 1.5, "error_fare_factor": 0.6}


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
