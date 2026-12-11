"""Words that place a deal's destination in a region, in English (Fly4free) and German (Urlaubspiraten).
Each region has its own price cap in config.toml; a destination in no list falls under "elsewhere"."""

import re

REGIONS = {
    "far_east": [
        "japan", "tokyo", "osaka", "kyoto", "sapporo", "okinawa", "korea", "südkorea", "seoul", "busan", "jeju",
        "china", "beijing", "peking", "shanghai", "guangzhou", "shenzhen", "chengdu", "chongqing", "hainan",
        "sanya", "hong kong", "hongkong", "macau", "taiwan", "taipei", "thailand", "bangkok", "phuket", "krabi",
        "koh samui", "chiang mai", "vietnam", "hanoi", "ho chi minh", "saigon", "da nang", "phu quoc", "cambodia",
        "kambodscha", "laos", "malaysia", "kuala lumpur", "langkawi", "penang", "borneo", "singapore", "singapur",
        "indonesia", "indonesien", "bali", "jakarta", "lombok", "philippines", "philippinen", "manila", "cebu",
        "boracay", "asia", "asian", "asien",
    ],
    "oceania": [
        "australia", "australien", "sydney", "melbourne", "brisbane", "perth", "adelaide", "cairns",
        "new zealand", "neuseeland", "auckland", "christchurch", "queenstown", "fiji", "tahiti", "polynesia",
        "polynesien",
    ],
    "south_america": [
        "south america", "südamerika", "latin america", "lateinamerika", "brazil", "brasilien", "rio de janeiro",
        "são paulo", "sao paulo", "salvador", "fortaleza", "argentina", "argentinien", "buenos aires", "chile",
        "santiago de chile", "peru", "lima", "colombia", "kolumbien", "bogota", "bogotá", "medellin", "medellín",
        "cartagena", "ecuador", "quito", "galapagos", "uruguay", "montevideo", "bolivia", "bolivien", "patagonia",
        "patagonien",
    ],
    "north_america": [
        "usa", "u.s.", "united states", "america", "amerika", "new york", "nyc", "los angeles", "san francisco",
        "california", "kalifornien", "chicago", "boston", "washington", "miami", "orlando", "florida", "seattle",
        "portland", "las vegas", "hawaii", "honolulu", "denver", "dallas", "houston", "atlanta", "canada",
        "kanada", "toronto", "vancouver", "montreal", "calgary", "mexico", "mexiko", "cancun", "cancún",
        "puerto vallarta", "caribbean", "karibik", "cuba", "kuba", "havana", "jamaica", "jamaika",
        "dominican", "dominikanische", "punta cana", "curaçao", "curacao", "aruba", "barbados", "bahamas",
        "costa rica", "panama", "guadeloupe", "martinique",
    ],
    "near_east": [
        "jordan", "jordanien", "amman", "israel", "tel aviv", "lebanon", "libanon", "beirut", "egypt",
        "ägypten", "cairo", "kairo", "hurghada", "sharm", "marsa alam", "morocco", "marokko", "marrakech",
        "marrakesch", "agadir", "fes", "tunisia", "tunesien", "djerba", "algeria", "algerien", "dubai",
        "abu dhabi", "emirates", "emirate", "oman", "muscat", "maskat", "qatar", "katar", "doha", "kuwait",
        "uzbekistan", "usbekistan", "kazakhstan", "kasachstan", "almaty",
        "saudi", "riyadh", "riad", "jeddah", "dschidda", "bahrain", "iraq", "irak", "erbil", "baghdad", "bagdad",
    ],
    "middle_east_africa_india": [
        "india", "indien", "mumbai", "delhi", "goa", "kerala", "sri lanka", "colombo", "maldives", "malediven",
        "nepal", "kathmandu", "south africa", "südafrika", "cape town", "kapstadt", "johannesburg",
        "kenya", "kenia", "nairobi", "zanzibar", "sansibar", "tanzania", "tansania", "mauritius", "seychelles",
        "seychellen", "namibia", "cape verde", "kap verde", "madagascar", "madagaskar", "africa",
        "réunion", "reunion", "indian ocean", "indischer ozean",
        "afrika",
    ],
    "europe": [
        "turkey", "türkei", "türkiye", "istanbul", "antalya", "izmir", "ankara", "bodrum", "dalaman", "trabzon",
        "germany", "deutschland", "munich", "münchen", "nuremberg", "nürnberg", "berlin", "frankfurt", "hamburg",
        "austria", "österreich", "vienna", "wien", "switzerland", "schweiz", "zurich", "zürich", "italy",
        "italien", "rome", "rom", "milan", "mailand", "venice", "venedig", "naples", "neapel", "sicily",
        "sizilien", "sardinia", "sardinien", "spain", "spanien", "barcelona", "madrid", "malaga", "seville",
        "sevilla", "mallorca", "majorca", "ibiza", "valencia", "canary", "kanaren", "tenerife", "teneriffa",
        "gran canaria", "lanzarote", "fuerteventura", "portugal", "lisbon", "lissabon", "porto", "madeira",
        "azores", "azoren", "france", "frankreich", "paris", "nizza", "greece", "griechenland", "athens", "athen",
        "crete", "kreta", "rhodes", "rhodos", "santorini", "croatia", "kroatien", "split", "dubrovnik",
        "netherlands", "amsterdam", "belgium", "brussels", "uk", "london", "edinburgh", "dublin", "ireland",
        "irland", "prague", "prag", "budapest", "poland", "polen", "warsaw", "warschau", "krakow", "krakau",
        "copenhagen", "kopenhagen", "stockholm", "oslo", "helsinki", "iceland", "reykjavik", "norway",
        "norwegen", "lapland", "lappland", "sweden", "schweden", "finland", "finnland", "malta", "cyprus",
        "zypern", "bucharest", "bukarest", "sofia", "belgrade", "belgrad", "albania", "albanien", "tirana",
        "montenegro", "tbilisi", "tiflis", "batumi", "baku", "yerevan", "jerewan", "europe", "europa",
    ],
}

# Most specific first; Europe last, because European origin cities appear in many titles
ORDER = ["far_east", "oceania", "south_america", "middle_east_africa_india", "north_america", "near_east", "europe"]

_PATTERNS = {
    name: re.compile(r"\b(" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + r")\b", re.I)
    for name, words in REGIONS.items()
}

ERROR_FARE = re.compile(r"error fare|mistake fare|price error|fehlerfare|preisfehler|error-fare", re.I)


def destination_parts(text: str) -> list[str]:
    """The pieces of a title that can name the destination, most likely first: what follows each
    " to " / " nach " (first one first), then everything before the first "from".
    Without this, the origin city would decide the region: "from Poland to Mexico" is not Europe.
    The first "to" wins over the last, so "Vienna to Bali (return to Munich)" is Bali and
    "Munich to Tokyo! Book up to May" is Tokyo; "up to" is not a direction at all."""
    text = re.sub(r"\bup to\b", " ", text, flags=re.I)
    parts = re.split(r"\b(?:to|nach)\b", text, flags=re.I)
    from_word = re.compile(r"\b(?:from|ab|von)\b", re.I)
    # Each piece ends where an origin starts: in "How to fly from Poland to Mexico" the piece after
    # the first "to" is "fly from Poland"; cut at "from", it names nothing, and "Mexico" wins.
    pieces = [from_word.split(p, maxsplit=1)[0] for p in parts[1:]]
    return pieces + [from_word.split(text, maxsplit=1)[0]]


def destination_region(text: str) -> str | None:
    for part in destination_parts(text):
        for name in ORDER:
            if _PATTERNS[name].search(part):
                return name
    return None


# ISO country codes, for destinations given as airport/city codes by the price API
COUNTRIES = {
    "far_east": "JP KR CN HK MO TW TH VN KH LA MY SG ID PH MM BN MN TL",
    "oceania": "AU NZ FJ PF NC VU WS TO CK PW",
    "south_america": "BR AR CL PE CO EC UY BO PY VE GY SR",
    "north_america": "US CA MX CU JM DO HT BS BB AW CW BQ SX CR PA PR GP MQ TT LC GD AG KN VC KY TC VG VI "
                     "GT BZ HN NI SV BM DM",
    # Short and medium haul from Europe and Turkey: North Africa, Middle East, Gulf, Central Asia
    "near_east": "MA TN DZ EG JO IL LB LY IQ IR SY KW AE OM QA BH SA UZ KZ KG TJ TM AF",
    # Long haul: South Asia, Africa south of the Sahara, Indian Ocean islands
    "middle_east_africa_india": "IN LK MV NP BD PK ZA KE TZ MU SC NA CV MG ET NG GH SN RW UG ZW ZM BW MZ RE YT "
                                "GM CI CM AO GN BF BJ ML BI SD TG GQ ER DJ TD SO NE SS SL ST MR",
    "europe": "AL AD AT BA BE BG BY CH CY CZ DE DK EE ES FI FO FR GB GI GR HR HU IE IS IT LI LT LU LV MC MD ME "
              "MK MT NL NO PL PT RO RS RU SE SI SK SM UA VA XK TR GE AM AZ SJ "
              "NY AB",  # NY: Northern Cyprus and AB: Abkhazia in Travelpayouts' city list
}
_COUNTRY_REGION = {code: region for region, codes in COUNTRIES.items() for code in codes.split()}


def region_of_country(country_code: str) -> str:
    return _COUNTRY_REGION.get(country_code.upper(), "elsewhere")
