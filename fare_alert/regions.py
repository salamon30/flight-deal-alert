"""Words that place a deal in a watched region, in English (Fly4free) and German (Urlaubspiraten)."""

import re

FAR_EAST = [
    "japan", "tokyo", "osaka", "kyoto", "sapporo", "okinawa", "korea", "südkorea", "seoul", "busan", "jeju",
    "china", "beijing", "peking", "shanghai", "guangzhou", "shenzhen", "chengdu", "chongqing", "hainan", "sanya",
    "hong kong", "hongkong", "macau", "taiwan", "taipei", "thailand", "bangkok", "phuket", "krabi", "koh samui",
    "chiang mai", "vietnam", "hanoi", "ho chi minh", "saigon", "da nang", "phu quoc", "cambodia", "kambodscha",
    "laos", "malaysia", "kuala lumpur", "langkawi", "penang", "borneo", "singapore", "singapur", "indonesia",
    "indonesien", "bali", "jakarta", "lombok", "philippines", "philippinen", "manila", "cebu", "boracay",
    "asia", "asian", "asien",
]

EUROPE = [
    "turkey", "türkei", "türkiye", "istanbul", "antalya", "izmir", "ankara", "bodrum", "dalaman", "trabzon",
    "germany", "deutschland", "munich", "münchen", "nuremberg", "nürnberg", "berlin", "frankfurt", "hamburg",
    "austria", "österreich", "vienna", "wien", "switzerland", "schweiz", "zurich", "zürich", "italy", "italien",
    "rome", "rom", "milan", "mailand", "venice", "venedig", "naples", "neapel", "sicily", "sizilien", "spain",
    "spanien", "barcelona", "madrid", "malaga", "mallorca", "majorca", "valencia", "canary", "kanaren",
    "tenerife", "teneriffa", "portugal", "lisbon", "lissabon", "porto", "madeira", "france", "frankreich",
    "paris", "nizza", "greece", "griechenland", "athens", "athen", "crete", "kreta", "rhodes", "rhodos",
    "santorini", "croatia", "kroatien", "split", "dubrovnik", "netherlands", "amsterdam", "belgium", "brussels",
    "uk", "london", "edinburgh", "dublin", "ireland", "irland", "prague", "prag", "budapest", "poland", "polen",
    "warsaw", "warschau", "krakow", "krakau", "copenhagen", "kopenhagen", "stockholm", "oslo", "helsinki",
    "iceland", "reykjavik", "norway", "norwegen", "sweden", "schweden", "finland", "finnland",
    "malta", "cyprus", "zypern", "bucharest", "bukarest", "sofia", "belgrade", "belgrad", "albania", "albanien",
    "tirana", "montenegro", "europe", "europa",
]

_PATTERNS = {
    name: re.compile(r"\b(" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + r")\b", re.I)
    for name, words in {"far_east": FAR_EAST, "europe": EUROPE}.items()
}

ERROR_FARE = re.compile(r"error fare|mistake fare|price error|fehlerfare|preisfehler|error-fare", re.I)


def destination_part(text: str) -> str:
    """The words that name the destination: after the last " to " / " nach ", or else
    everything before the first "from" ("Namibia from €625! Flights from Vienna" -> "Namibia").
    Without this, the origin city would decide the region: "from Poland to Mexico" is not Europe."""
    parts = re.split(r"\b(?:to|nach)\b", text, flags=re.I)
    if len(parts) > 1:
        return parts[-1]
    return re.split(r"\b(?:from|ab|von)\b", text, maxsplit=1, flags=re.I)[0]


def destination_region(text: str) -> str | None:
    target = destination_part(text)
    for name in ("far_east", "europe"):  # Far East first: "from Europe to Japan" is a Far East deal
        if _PATTERNS[name].search(target):
            return name
    return None
