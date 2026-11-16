# -*- coding: utf-8 -*-
"""
Универсальный экстрактор товаров и цен из HTML-каталогов конкурентов.

Не требует знания разметки конкретного сайта: последовательно пробует
schema.org/Product (микроразметка), data-атрибуты карточек, JSON-LD и
эвристику «цена рядом со ссылкой на товар внутри общего контейнера».

Модуль не делает сетевых запросов — на вход подаётся загруженный HTML.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag, NavigableString

# --------------------------------------------------------------------------
# Справочники
# --------------------------------------------------------------------------
CATS = [
    "Подъездные двери для МКД",
    "Технические двери",
    "Люки и лазы",
    "Металлоконструкции",
    "Противопожарные (второстеп.)",
]

REGIONS_SZFO = [
    "СПб",
    "Ленинградская обл.",
    "Калининград",
    "Мурманск",
    "Архангельск",
    "Карелия",
    "Коми",
    "Вологодская обл.",
    "Новгородская обл.",
    "Псковская обл.",
    "НАО",
]

REGION_PATTERNS = [
    ("Ленинградская обл.", r"ленинградск|ленобласт|выборг|гатчин|всеволожск|мурино|кудрово|соснов\w+ бор"),
    ("СПб", r"санкт-петербург|спб|петербург|петроградск|приморск\w+ район"),
    ("Калининград", r"калининград|советск\b|черняховск|гусев"),
    ("Мурманск", r"мурманск|апатит|кировск|североморск|мончегорск"),
    ("Архангельск", r"архангельск|северодвинск|новодвинск|ко­тлас|котлас"),
    ("Карелия", r"карели|петрозаводск|сегежа|кондопог|сортавал"),
    ("Коми", r"республик\w+ коми|сыктывкар|ухта|воркута|печор"),
    ("Вологодская обл.", r"вологод|череповец"),
    ("Новгородская обл.", r"новгородск|великий новгород|борович|стар\w+ русс"),
    ("Псковская обл.", r"псков|великие луки"),
    ("НАО", r"ненецк|нарьян-мар|нарьянмар"),
]

B2B_PATTERNS = [
    ("УК", r"\bуправляющ\w+ компан|\bук\b|\bу\.\s?к\."),
    ("ТСЖ", r"\bтсж\b"),
    ("ЖКС", r"\bжкс\b"),
    ("ЖСК", r"\bжск\b"),
    ("МКД", r"\bмкд\b|многоквартирн"),
    ("ЖК", r"\bжк\b|жилой комплекс"),
    ("оптом", r"оптом|опт\b|оптов"),
    ("тендер", r"тендер|котировочн|\bзакупк"),
    ("44-ФЗ", r"44-фз|44 фз"),
    ("223-ФЗ", r"223-фз|223 фз"),
    ("застройщик", r"застройщик|девелопер"),
    ("домофон", r"домофон"),
    ("СКУД", r"\bскуд\b|контрол\w+ доступа"),
    ("капремонт", r"капремонт|капитальн\w+ ремонт"),
]

DOOR_WORDS = re.compile(
    r"двер|люк|лаз\b|ворота|калитк|огражден|решетк|решётк|металлоконструкц|тамбур|парадн|"
    r"противопожарн|огнестойк|\bei\s?[36]0\b|\bei\s?[39]0\b",
    re.I,
)
JUNK_WORDS = re.compile(
    r"доставк|монтаж|установк[аи]\b|замер|демонтаж|утилизац|фурнитур|\bзамок\b|ручк|петл|доводчик|"
    r"глазок|цилиндр|наличник|\bпорог|скидк|акци[яию]|сертификат|оплат|кредит|рассрочк|бонус|подарок|"
    r"консультац|звонок|\bобразец|видео|отзыв|статья|калькулятор|сравнени",
    re.I,
)

PRICE_TEXT_RE = re.compile(
    r"(?:от\s*)?(\d{1,3}(?:[ \u00a0\u202f\u2009]\d{3})+|\d{4,9})(?:[.,](\d{1,2}))?"
    r"\s*(?:₽|руб(?:\.|лей|ля)?|р\.?(?=\s|$|,)|rub|rur)",
    re.I,
)
NUM_RE = re.compile(r"\d[\d \u00a0\u202f\u2009]*(?:[.,]\d{1,2})?")
SIZE_IN_NAME_RE = re.compile(r"(\d{3,4})\s*[хx×*]\s*(\d{3,4})", re.I)


# --------------------------------------------------------------------------
# Модель
# --------------------------------------------------------------------------
@dataclass
class Item:
    name: str
    price: float
    url: str = ""
    price_old: float | None = None
    image: str = ""
    sku: str = ""
    size: str = ""
    cat: int = -1
    b2b: list = field(default_factory=list)
    availability: str = ""
    method: str = ""
    confidence: float = 0.5

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------
# Вспомогательные функции
# --------------------------------------------------------------------------
_WS = re.compile(r"[\s\u00a0\u202f\u2009]+")


def norm_space(s: str) -> str:
    return _WS.sub(" ", (s or "").replace("\r", " ").replace("\n", " ")).strip()


def parse_price(text: str) -> float | None:
    """Достаёт цену из строки. 'от 58 900 руб.' -> 58900.0"""
    if not text:
        return None
    t = norm_space(str(text))
    m = PRICE_TEXT_RE.search(t)
    if m:
        digits = re.sub(r"\D", "", m.group(1))
        frac = m.group(2)
    else:
        # строка целиком из числа (например, attr data-price="40000")
        if not re.fullmatch(r"\d[\d\s]*(?:[.,]\d{1,2})?", t):
            return None
        digits = re.sub(r"\D", "", t.split(",")[0].split(".")[0])
        frac = None
        if re.search(r"[.,]\d{2}$", t):
            frac = re.search(r"([.,]\d{2})$", t).group(1)[1:]
    if not digits:
        return None
    val = float(digits)
    if frac:
        val += float("0." + frac)
    return val


def plausible_price(v: float | None) -> bool:
    """Правдоподобная цена двери/люка: 1 000 – 3 000 000 ₽.

    Нижняя граница отсекает фурнитуру и услуги, верхняя — опечатки на сайтах.
    """
    return v is not None and 1_000 <= v <= 3_000_000


def plain_price(text: str) -> float | None:
    """Цена без валюты: '165 000' -> 165000.0. Отсекает размеры и годы."""
    t = norm_space(str(text or ""))
    if not t or len(t) > 18:
        return None
    if re.search(r"[хx×*]|мм|см\b|м2|м²|кг|шт\.?\s*$", t, re.I):
        return None
    if not re.fullmatch(r"\d{1,3}(?:[ \u00a0\u202f\u2009]\d{3})+(?:[.,]\d{1,2})?|\d{4,7}(?:[.,]\d{1,2})?", t):
        return None
    m = re.fullmatch(r"(\d[\d \u00a0\u202f\u2009]*)(?:[.,](\d{1,2}))?", t)
    if not m:
        return None
    val = float(re.sub(r"\D", "", m.group(1)))
    if m.group(2):
        val += float("0." + m.group(2))
    if 1900 <= val <= 2100:
        return None  # год, а не цена
    if 1000 <= val <= 3_000_000:
        return val
    return None


_OLD_PRICE_CLASS = re.compile(r"old|strik|through|было|before|discount-old", re.I)
_JUNK_NAME_START = re.compile(
    r"^(?:установк|монтаж|демонтаж|доставк|ремонт|замена|изготовление на заказ|замер|"
    r"консультац|оплата|скидк|акция|услуг)", re.I
)


CLASS_NAME_RE = re.compile(r"(?:^|[-_ ])(?:name|title|model|nazvanie)(?:$|[-_ ])", re.I)
CLASS_BAD_RE = re.compile(r"param|label|attr|prop|spec|characterist|badge|option|filter|menu|brand", re.I)
CURRENCY_ONLY_RE = re.compile(
    r"^(?:от\s*)?\d[\d \u00a0\u202f\u2009]*(?:[.,]\d{1,2})?\s*(?:₽|руб\.?|р\.?|rub)$", re.I
)


def find_price(node: Tag) -> float | None:
    """Ищет актуальную цену внутри карточки товара (цена может быть разбита на узлы)."""
    el = node.select_one('[itemprop="price"]')
    if el is not None and el.name != "meta" or (el is not None and el.get("content")):
        v = parse_price(el.get("content") or _own_text(el))
        if plausible_price(v):
            return v

    for el in node.select("[data-product-price],[data-price],[data-price-value]"):
        if _OLD_PRICE_CLASS.search(" ".join(el.get("class") or [])):
            continue
        raw = el.get("data-price") or el.get("data-product-price") or el.get("data-price-value") or ""
        v = parse_price(str(raw)) or plain_price(str(raw))
        if plausible_price(v):
            return v

    for el in node.select('[class*="price"],[class*="cost"],[class*="cena"],[class*="current"],[class*="стоим"]'):
        cls = " ".join(el.get("class") or [])
        if _OLD_PRICE_CLASS.search(cls):
            continue
        if len(_own_text(el)) > 60:
            continue
        v = parse_price(_own_text(el)) or plain_price(_own_text(el))
        if plausible_price(v):
            return v

    # цена, разбитая на узлы: <div class="current">от <span>11 800</span> руб.</div>
    for el in node.find_all(True, limit=400):
        if not isinstance(el, Tag) or el.name in ("script", "style", "meta", "input", "option"):
            continue
        if _OLD_PRICE_CLASS.search(" ".join(el.get("class") or [])):
            continue
        txt = _own_text(el)
        if not (3 < len(txt) <= 40):
            continue
        if CURRENCY_ONLY_RE.match(txt):
            v = parse_price(txt)
            if plausible_price(v):
                return v
    return None


def find_old_price(node: Tag) -> float | None:
    for el in node.select('[class*="old"],[class*="strik"],[class*="through"],[itemprop="highPrice"]'):
        v = parse_price(_own_text(el)) or plain_price(_own_text(el))
        if plausible_price(v):
            return v
    return None


def find_name(node: Tag) -> str:
    """Ищет название товара внутри карточки. Возвращает '' если не нашёл."""
    cands = []
    for el in node.select('[itemprop="name"],[data-product-name],[data-name],[data-title]'):
        if el.name in ("meta", "script", "link"):
            t = el.get("content") or el.get("data-name") or el.get("data-title") or ""
        else:
            t = el.get("data-name") or el.get("data-title") or _own_text(el)
        t = clean_name(t)
        if _looks_like_name(t):
            cands.append((2, len(t), t))
    for el in node.find_all(["a", "h1", "h2", "h3", "h4", "span", "div", "p"], limit=600):
        if not el.get("href") and el.name != "a":
            cls = " ".join(el.get("class") or [])
            if not cls or not CLASS_NAME_RE.search(cls) or CLASS_BAD_RE.search(cls):
                continue
        t = clean_name(_own_text(el))
        if _looks_like_name(t):
            bonus = 3 if el.name == "a" else (2 if el.name.startswith("h") else 1)
            cands.append((bonus, len(t), t))
    for img in node.find_all("img"):
        t = clean_name(img.get("alt") or "")
        if _looks_like_name(t):
            cands.append((0, len(t), t))
    if not cands:
        return ""
    # приоритет — ссылка/заголовок, затем самое информативное название
    cands.sort(key=lambda c: (c[0], c[1]), reverse=True)
    return cands[0][2]


def clean_name(s: str) -> str:
    s = norm_space(s)
    s = re.sub(r"^(?:купить|заказать|в корзину|подробнее)\s+", "", s, flags=re.I)
    s = re.sub(r"\s+(?:в корзину|купить|подробнее|заказать)$", "", s, flags=re.I)
    s = re.sub(r"\s*\(\s*\d+\s*(?:фото|шт\.?)\s*\)\s*$", "", s, flags=re.I)
    return s[:220].strip()


def classify(name: str) -> int:
    n = name.lower()
    if re.search(r"\bлюк\b|\bлаз\b|лаза\b", n):
        return 2
    if re.search(r"техническ\w* двер|двер\w* техническ|щитов\w* двер|электрощит", n):
        return 1
    if re.search(r"ворота|калитк|огражден|решетк|решётк|металлоконструкц|навес|козырек|козырёк", n):
        return 3
    if re.search(r"подъезд|парадн|тамбур|входная двер|дверь в подъезд|двер\w* в подъезд|мкд|жилой дом|квартир", n):
        return 0
    if re.search(r"противопожарн|огнестойк|\bei\s?[369]0\b|дымов", n):
        return 4
    return -1


def detect_size(name: str, extra: str = "") -> str:
    t = name + " " + extra
    m = SIZE_IN_NAME_RE.search(t)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if a > b:
            a, b = b, a
        # приводим к формату 2100 × 900 (высота × ширина)
        if b >= 2000:
            a, b = b, a
        if 1500 <= a <= 2600 and 500 <= b <= 2000:
            return f"{a} × {b}"
    m2 = re.search(r"(\d{3,4})\s*(?:мм|см)?\s*(?:[хx×*])\s*(\d{3,4})", t)
    if m2:
        a, b = int(m2.group(1)), int(m2.group(2))
        if a < 100 and b < 100:  # в см
            a, b = a * 10, b * 10
        if a > b:
            a, b = b, a
        if b >= 2000:
            a, b = b, a
        if 1500 <= a <= 2600 and 500 <= b <= 2000:
            return f"{a} × {b}"
    return ""


def detect_b2b(*texts: str) -> list:
    blob = " ".join(t for t in texts if t)
    out = []
    for tag, pat in B2B_PATTERNS:
        if re.search(pat, blob, re.I) and tag not in out:
            out.append(tag)
    return out[:5]


def detect_region(*texts: str) -> str:
    blob = " ".join(t for t in texts if t)
    for region, pat in REGION_PATTERNS:
        if re.search(pat, blob, re.I):
            return region
    return ""


def _own_text(el: Tag) -> str:
    return norm_space(el.get_text(" ", strip=True))


# --------------------------------------------------------------------------
# Способ 1: микроразметка schema.org/Product
# --------------------------------------------------------------------------
def _card_extra(node: Tag) -> str:
    """Дополнительный текст карточки (для типоразмера и B2B)."""
    t = _own_text(node)
    return t[:400]


# --------------------------------------------------------------------------
# Способ 1: микроразметка schema.org/Product
# --------------------------------------------------------------------------
def _from_microdata(soup: BeautifulSoup, base: str) -> list:
    out = []
    nodes = soup.select('[itemtype*="schema.org/Product" i]')
    for node in nodes[:600]:
        name = find_name(node)
        if not name:
            continue
        price = find_price(node)
        old = find_old_price(node)
        a = node.select_one("a[href]")
        href = urljoin(base, a.get("href")) if a is not None and a.get("href") else ""
        img = node.select_one("img")
        image = ""
        if img is not None:
            image = urljoin(base, (img.get("src") or img.get("data-src") or ""))
        availability = ""
        av = node.select_one('[itemprop="availability"]')
        if av is not None:
            availability = (av.get("href") or _own_text(av)).rsplit("/", 1)[-1]
        sku = ""
        sk = node.select_one('[itemprop="sku"]')
        if sk is not None:
            sku = (sk.get("content") or _own_text(sk))[:40]
        out.append(
            Item(
                name=name,
                price=price or 0.0,
                url=href,
                price_old=old,
                image=image,
                sku=sku,
                availability=availability,
                method="microdata",
                confidence=0.9,
            )
        )
    return out


# --------------------------------------------------------------------------
# Способ 2: data-атрибуты (data-price / data-title)
# --------------------------------------------------------------------------
def _from_data_attrs(soup: BeautifulSoup, base: str) -> list:
    out = []
    for node in soup.select("[data-price], [data-cost], [data-price-value]")[:600]:
        raw = node.get("data-price") or node.get("data-cost") or node.get("data-price-value")
        price = parse_price(str(raw)) or plain_price(str(raw))
        if not plausible_price(price):
            continue
        name = find_name(node)
        if not name:
            continue
        a = node if node.name == "a" else node.select_one("a[href]")
        href = urljoin(base, a.get("href")) if a is not None and a.get("href") else ""
        out.append(
            Item(name=name, price=price, url=href, method="data-attr", confidence=0.85)
        )
    return out


# --------------------------------------------------------------------------
# Способ 3: JSON-LD
# --------------------------------------------------------------------------
def _iter_ld(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _iter_ld(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _iter_ld(v)


def _from_jsonld(soup: BeautifulSoup, base: str) -> list:
    out = []
    for script in soup.find_all("script", type="application/ld+json")[:20]:
        raw = (script.string or script.get_text() or "").strip().lstrip("\ufeff")
        if not raw:
            continue
        raw = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", raw)
        try:
            data = json.loads(raw)
        except Exception:
            try:
                data = json.loads(re.sub(r",\s*([}\]])", r"\1", raw))
            except Exception:
                continue
        for node in _iter_ld(data):
            if "Product" not in str(node.get("@type", "")):
                continue
            name = clean_name(str(node.get("name") or ""))
            if not _looks_like_name(name):
                continue
            price = None
            offers = node.get("offers")
            for off in (offers if isinstance(offers, list) else [offers]):
                if not isinstance(off, dict):
                    continue
                price = parse_price(str(off.get("price") or off.get("lowPrice") or ""))
                if plausible_price(price):
                    break
            if not plausible_price(price):
                price = parse_price(str(node.get("price") or ""))
            img = node.get("image")
            out.append(
                Item(
                    name=name,
                    price=price if plausible_price(price) else 0.0,
                    url=urljoin(base, str(node.get("url") or "")),
                    image=urljoin(base, img) if isinstance(img, str) else "",
                    sku=str(node.get("sku") or "")[:40],
                    method="json-ld",
                    confidence=0.8,
                )
            )
    return out


# --------------------------------------------------------------------------
# Способ 4: эвристика «цена + ссылка на товар»
# --------------------------------------------------------------------------
_PRICE_CLASS = re.compile(r"price|cost|cena|цен|amount|tovar__price|стоим", re.I)


def _looks_like_name(txt: str) -> bool:
    if not (6 <= len(txt) <= 200):
        return False
    if PRICE_TEXT_RE.search(txt):
        return False
    if _JUNK_NAME_START.search(txt):
        return False
    if JUNK_WORDS.search(txt) and not DOOR_WORDS.search(txt):
        return False
    return bool(DOOR_WORDS.search(txt))


def _from_heuristics(soup: BeautifulSoup, base: str) -> list:
    out = []
    price_nodes = []
    for el in soup.find_all(True, limit=25000):
        if not isinstance(el, Tag) or el.name in ("html", "body", "script", "style", "meta", "link"):
            continue
        if el.get("itemprop") == "price" or el.get("data-price") not in (None, ""):
            continue
        cls = " ".join(el.get("class") or [])
        if cls and _PRICE_CLASS.search(cls):
            txt = _own_text(el)
            if len(txt) < 60 and (PRICE_TEXT_RE.search(txt) or plain_price(txt)):
                price_nodes.append(el)
            continue
        if el.name in ("span", "div", "p", "b", "strong", "ins", "em", "td"):
            txt = _own_text(el)
            if len(txt) < 18 and PRICE_TEXT_RE.search(txt):
                price_nodes.append(el)

    used_cards = set()
    for pnode in price_nodes[:900]:
        raw = _own_text(pnode)
        cls = " ".join(pnode.get("class") or [])
        if _OLD_PRICE_CLASS.search(cls):
            continue
        price = parse_price(raw) or plain_price(raw)
        if not plausible_price(price):
            continue
        cur = pnode
        for _ in range(8):
            cur = cur.parent
            if not isinstance(cur, Tag) or cur.name in ("body", "html"):
                break
            if id(cur) in used_cards:
                break
            if len(_own_text(cur)) > 2500:
                break
            name = find_name(cur)
            if not name:
                continue
            if len(cur.find_all("a", href=True)) > 14:
                break
            a = cur.select_one("a[href]")
            href = urljoin(base, a.get("href")) if a is not None and a.get("href") else ""
            used_cards.add(id(cur))
            out.append(
                Item(
                    name=name,
                    price=price,
                    url=href,
                    price_old=find_old_price(cur),
                    method="heuristic",
                    confidence=0.6,
                )
            )
            break
    return out


# --------------------------------------------------------------------------
# Основная функция
# --------------------------------------------------------------------------
def page_category_hint(html: str, base_url: str) -> int:
    """Категория страницы каталога: по URL, h1 и хлебным крошкам.

    Нужна для позиций с «пустым» названием вроде «Металлическая дверь Т-2»,
    когда категория понятна только из контекста страницы.
    """
    hints = []
    if base_url:
        hints.append(base_url.replace("-", " ").replace("/", " ").replace("_", " "))
    m = re.search(r"<h1[^>]*>(.*?)</h1>", html or "", re.S | re.I)
    if m:
        hints.append(re.sub(r"<[^>]+>", " ", m.group(1)))
    for m in re.finditer(r'(?:breadcrumb|хлебн)[^>]*>(.{0,400}?)</(?:ol|ul|div|nav)>', html or "", re.S | re.I):
        hints.append(re.sub(r"<[^>]+>", " ", m.group(1)))
    title = re.search(r"<title[^>]*>(.*?)</title>", html or "", re.S | re.I)
    if title:
        hints.append(title.group(1))
    for h in hints:
        cat = classify(norm_space(h)[:300])
        if cat >= 0:
            return cat
    return -1


def _dedupe(batches, hint_cat: int = -1) -> dict:
    best: dict = {}
    by_url: dict = {}
    for batch in batches:
        for it in batch:
            it.name = clean_name(it.name)
            if not it.name or not _looks_like_name(it.name):
                continue
            it.cat = classify(it.name)
            if it.cat < 0:
                it.cat = hint_cat
            if it.cat < 0:
                continue
            key = re.sub(r"[^a-zа-я0-9]+", " ", it.name.lower()).strip()
            if len(key) < 4:
                continue
            it.size = it.size or detect_size(it.name)
            it.b2b = detect_b2b(it.name, it.url)
            url_key = it.url.split("?")[0].rstrip("/") if it.url else ""
            if url_key and url_key in by_url:
                continue
            prev = best.get(key)
            if prev is None:
                best[key] = it
                if url_key:
                    by_url[url_key] = key
                continue
            prev_score = (bool(prev.price), prev.confidence)
            new_score = (bool(it.price), it.confidence)
            if new_score > prev_score:
                it.url = it.url or prev.url
                it.image = it.image or prev.image
                best[key] = it
                if url_key:
                    by_url[url_key] = key
            else:
                prev.url = prev.url or it.url
                prev.image = prev.image or it.image
    return best


_IMG_URL_RE = re.compile(r"\.(?:jpe?g|png|webp|gif|svg|bmp|avif)(?:[?#]|$)", re.I)


def clean_product_url(url: str, base_url: str) -> str:
    """Ссылка на карточку товара, а не на картинку из галереи.

    На промо-блоках всплывающих ссылок на страницу товара нет — тогда ведём на каталог.
    """
    if not url or _IMG_URL_RE.search(url):
        return base_url
    return url


def extract_products(html: str, base_url: str, limit: int = 300) -> list:
    """Возвращает список Item, найденных на странице каталога."""
    if not html or len(html) < 200:
        return []
    soup = BeautifulSoup(html, "lxml")
    for bad in soup.select("script, style, noscript, header, footer, nav"):
        bad.decompose()

    batches = [
        _from_microdata(soup, base_url),
        _from_data_attrs(soup, base_url),
        _from_jsonld(soup, base_url),
        _from_heuristics(soup, base_url),
    ]
    hint = page_category_hint(html, base_url)
    best = _dedupe(batches, hint)
    items = [it for it in best.values() if plausible_price(it.price)]
    for it in items:
        it.url = clean_product_url(it.url, base_url)
    items.sort(key=lambda i: (-i.confidence, i.price))
    return items[:limit]


def page_region(html: str) -> str:
    """Определяет регион по тексту страницы."""
    if not html:
        return ""
    text = re.sub(r"<[^>]+>", " ", html[:90000])
    return detect_region(norm_space(text))


def page_text_signals(html: str) -> list:
    """B2B-маркеры по всему тексту страницы."""
    text = norm_space(re.sub(r"<[^>]+>", " ", html or ""))
    return detect_b2b(text[:150000])
