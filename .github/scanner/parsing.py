"""Parsowanie kanałów RSS/Atom z okazjami do wspólnego formatu.

Kanały różnych serwisów wyglądają inaczej, więc parser jest ostrożny: szuka cen
w polach znanych z serwisów typu Pepper (znacznik merchant z atrybutami name i price)
oraz w tytule i opisie ("zamiast 299 zł", "było 299,00 zł").
"""
import html
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

MONEY = re.compile(
    r"(?<![\d.,])(\d{1,3}(?:[  .]\d{3})+|\d+)(?:[.,](\d{1,2}))?\s*(?:zł|zl|PLN)\b",
    re.IGNORECASE,
)
OLD_HINT = re.compile(
    r"(?:zamiast|było|bylo|regularnie|cena regularna|poprzednio|przed obniżką)[^\d]{0,25}"
    r"(\d{1,3}(?:[  .]\d{3})+|\d+)(?:[.,](\d{1,2}))?",
    re.IGNORECASE,
)
TAGS = re.compile(r"<[^>]+>")
IMG = re.compile(r"""<img[^>]+src=["']([^"']+)["']""", re.IGNORECASE)

CATEGORY_KEYWORDS = [
    ("Gry i konsole", ["konsol", "playstation", "ps5", "xbox", "nintendo", "steam", "gra na", "gry "]),
    ("RTV i AGD", ["telewizor", "lodówk", "pralk", "odkurzacz", "ekspres", "zmywark", "mikrofal", "suszark", "soundbar", "robot sprzątający"]),
    ("Elektronika", ["laptop", "smartfon", "telefon", "monitor", "słuchawk", "ssd", "dysk", "powerbank", "tablet", "smartwatch", "router", "kamera", "ładowark", "karta pamięci", "procesor", "gpu"]),
    ("Motoryzacja", ["opony", "opona", "olej silnikowy", "akumulator", "wycieraczk", "samochod", "motocykl", "kamera samochodowa"]),
    ("Zdrowie i uroda", ["krem", "szampon", "perfum", "witamin", "suplement", "kosmetyk", "maszynka", "golarka", "dezodorant"]),
    ("Spożywcze", ["kawa", "herbata", "czekolad", "makaron", "olej ", "mleko", "napój", "piwo", "wino", "biedronk", "lidl", "żabka", "kaufland"]),
    ("Zwierzęta", ["karma", "dla psa", "dla kota", "żwirek", "legowisko"]),
    ("Dzieci", ["klocki", "lego", "zabawk", "pieluch", "wózek", "fotelik", "lalka"]),
    ("Sport i turystyka", ["namiot", "rower", "plecak", "buty trekking", "kijki", "hulajnog", "karimata", "śpiwór", "siłownia", "decathlon"]),
    ("Ogród i narzędzia", ["wiertark", "szlifierk", "piła", "kosiarka", "grill", "narzędzi", "akumulatorow", "wkrętark", "bosch", "makita"]),
    ("Dom", ["pościel", "dywan", "garnek", "patelnia", "lampa", "meble", "krzesło", "biurko", "materac", "ręcznik"]),
    ("Moda", ["kurtka", "buty", "bluza", "spodnie", "sukienka", "koszul", "sneakers", "zegarek", "torebka", "adidas", "nike"]),
    ("Książki i multimedia", ["książk", "ebook", "audiobook", "film", "blu-ray", "płyta"]),
    ("Podróże i rozrywka", ["bilet", "hotel", "nocleg", "lot ", "loty", "wycieczk", "kino", "parking"]),
]


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def to_float(whole: str, frac: str | None) -> float:
    digits = re.sub(r"[  .]", "", whole)
    return float(f"{digits}.{frac}") if frac else float(digits)


def find_prices(text: str) -> list[float]:
    return [to_float(m.group(1), m.group(2)) for m in MONEY.finditer(text)]


def guess_category(text: str, hint: str | None = None) -> str:
    hay = f"{hint or ''} {text}".lower()
    for name, words in CATEGORY_KEYWORDS:
        if any(w in hay for w in words):
            return name
    return "Inne"


def parse_date(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    try:
        dt = parsedate_to_datetime(value)  # RSS
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))  # Atom
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def safe_http_url(u: str | None) -> str | None:
    return u if u and u.startswith(("http://", "https://")) else None


def parse_feed(xml_bytes: bytes, source: str) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    items = [e for e in root.iter() if local(e.tag) in ("item", "entry")]
    out: list[dict] = []
    for it in items:
        f: dict = {}
        merchant_name = merchant_price = None
        category_hint = None
        image = None
        for ch in it:
            name = local(ch.tag)
            text = (ch.text or "").strip()
            if name == "merchant":
                merchant_name = ch.attrib.get("name") or text or None
                merchant_price = ch.attrib.get("price")
            elif name == "link":
                f["link"] = ch.attrib.get("href") or text
            elif name in ("guid", "id"):
                f["guid"] = text
            elif name in ("description", "summary", "content", "encoded"):
                f.setdefault("desc", text)
                m = IMG.search(text)
                if m and not image:
                    image = safe_http_url(m.group(1))
            elif name in ("pubdate", "published", "updated"):
                f.setdefault("date", text)
            elif name == "title":
                f["title"] = text
            elif name == "category":
                category_hint = text or ch.attrib.get("term")
            elif name in ("thumbnail", "content") and ch.attrib.get("url"):
                image = image or safe_http_url(ch.attrib["url"])
            elif name == "enclosure" and ch.attrib.get("url"):
                image = image or safe_http_url(ch.attrib["url"])
            elif name in ("temperature", "votes", "score"):
                try:
                    f["votes"] = int(float(text))
                except ValueError:
                    pass
        title = html.unescape(f.get("title", "")).strip()
        link = f.get("link") or ""
        if not title or not safe_http_url(link):
            continue
        desc_text = html.unescape(TAGS.sub(" ", f.get("desc", "")))
        blob = f"{title} {desc_text}"

        price = old_price = None
        if merchant_price:
            p = find_prices(merchant_price if "zł" in merchant_price.lower() else merchant_price + " zł")
            price = p[0] if p else None
        m = OLD_HINT.search(blob)
        if m:
            old_price = to_float(m.group(1), m.group(2))
        prices = find_prices(blob)
        if price is None and prices:
            price = prices[0]
        if old_price is None and price is not None:
            bigger = [p for p in prices if p > price]
            old_price = max(bigger) if bigger else None

        discount = None
        if price and old_price and old_price > price > 0:
            discount = round((1 - price / old_price) * 100)

        out.append(
            {
                "source": source,
                "ext_id": f.get("guid") or link,
                "title": title[:300],
                "url": link,
                "merchant": (html.unescape(merchant_name)[:80] if merchant_name else None),
                "price": price,
                "old_price": old_price,
                "discount": discount,
                "category": guess_category(blob, category_hint),
                "image": image,
                "votes": f.get("votes", 0),
                "published": parse_date(f.get("date")),
            }
        )
    return out
