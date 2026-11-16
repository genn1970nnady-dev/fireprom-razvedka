# -*- coding: utf-8 -*-
"""Сопоставление позиций конкурентов с номенклатурой ФАЙЕРПРОМ."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

STOP = {
    "дверь", "двери", "дверной", "дверная", "металлическая", "металлический", "входная",
    "входной", "в", "для", "с", "и", "на", "из", "по", "от", "до", "шт", "руб", "цена",
    "купить", "заказать", "новый", "новая", "серия", "класс", "эконом", "стандарт",
    "подъезд", "подъездная", "подъездной", "тамбурная", "тамбурный", "уличная",
    "усиленная", "усиленный", "утеплённая", "утепленная", "оптом", "производство",
    "производителя", "мкд", "жк", "ук", "тсж", "жкс", "жск",
}

CODE_RE = re.compile(r"\b([а-яa-z]{1,3})[-‑ ]?(\d{1,4})\b", re.I)


def tokens(text: str) -> set:
    t = (text or "").lower().replace("ё", "е")
    words = re.findall(r"[a-zа-я0-9][a-zа-я0-9\-]*", t)
    return {w for w in words if len(w) >= 3 and w not in STOP and not w.isdigit()}


def codes(text: str) -> set:
    """Артикулы вида ТБ11, Д-882, ПН 10 — сильный признак модели."""
    t = (text or "").lower().replace("ё", "е")
    out = set()
    for m in CODE_RE.finditer(t):
        if m.group(2).isdigit():
            out.add((m.group(1) + "-" + m.group(2)).replace(" ", ""))
    return out


def dice(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return 2 * len(a & b) / (len(a) + len(b))


def similarity(name_a: str, name_b: str) -> float:
    ta, tb = tokens(name_a), tokens(name_b)
    base = dice(ta, tb)
    seq = SequenceMatcher(None, (name_a or "").lower(), (name_b or "").lower()).ratio()
    score = 0.7 * base + 0.3 * seq
    ca, cb = codes(name_a), codes(name_b)
    if ca and cb and ca & cb:
        score = max(score, 0.9)  # совпал артикул модели
    return round(min(score, 1.0), 4)


def best_match(product: dict, our_list: list, threshold: float = 0.42):
    """Возвращает (позиция номенклатуры, score) или (None, 0)."""
    best, best_score = None, 0.0
    for pos in our_list:
        s = similarity(product.get("name", ""), pos.get("name", ""))
        if pos.get("cat") is not None and product.get("cat") is not None:
            s += 0.12 if pos["cat"] == product["cat"] else -0.08
        size_p = (product.get("size") or "").replace(" ", "")
        size_o = (pos.get("size") or "").replace(" ", "")
        if size_p and size_o:
            s += 0.18 if size_p == size_o else -0.04
        s = round(min(s, 1.0), 4)
        if s > best_score:
            best, best_score = pos, s
    if best_score < threshold:
        return None, 0.0
    return best, best_score


# Сегментные референсы: (верхняя граница цены сегмента, артикул ФП).
# Используются, когда название конкурента слишком общее для точного сопоставления.
# Сравнивать 12 000 ₽ «эконом» с нашей дверью за 52 500 ₽ некорректно — поэтому
# референс выбирается по ценовому сегменту конкурента, а не единый на категорию.
SEGMENT_REFS = {
    0: [(32000, "ФП-ПД 06", "эконом"), (60000, "ФП-ПД 02", "стандарт"), (None, "ФП-ПД 01", "премиум")],
    1: [(22000, "ФП-ТХ 01", "базовый"), (None, "ФП-ТХ 02", "усиленный")],
    2: [(15650, "ФП-ЛК 01", "базовый"), (None, "ФП-ЛК 02", "утеплённый")],
    3: [(66000, "ФП-МК 01", "базовый"), (None, "ФП-МК 02", "усиленный")],
    4: [(79000, "ФП-ПП 01", "EI60"), (None, "ФП-ПП 02", "EI30 двустворч.")],
}


def segment_reference(cat: int, price: float | None, our_list: list):
    """Возвращает (артикул, сегмент) по цене конкурента внутри категории."""
    tiers = SEGMENT_REFS.get(cat)
    if not tiers:
        return None, ""
    # цена неизвестна — берём средний сегмент как наименее предвзятый
    default = tiers[min(1, len(tiers) - 1)]
    sku, seg = default[1], default[2]
    if price:
        for limit, ref_sku, seg_name in tiers:
            if limit is None or price <= limit:
                sku, seg = ref_sku, seg_name
                break
    pos = next((p for p in our_list if p.get("sku") == sku), None)
    return (pos, seg) if pos else (None, "")


def plausible_pair(price_a, price_b, lo: float = 0.5, hi: float = 2.0) -> bool:
    """Цены сопоставимы? Отсекает «точный аналог» при разнице классов в 2+ раза."""
    if not price_a or not price_b:
        return True
    ratio = price_a / price_b
    return lo <= ratio <= hi


def match_product(product: dict, our_list: list, threshold: float = 0.42) -> dict:
    """Возвращает лучший аналог: точный (kind='exact') или типовой (kind='typical')."""
    pos, score = best_match(product, our_list, threshold)
    if pos is not None and not plausible_pair(product.get("price"), pos.get("price")):
        # модель похожа по названию, но ценовой класс другой — считаем типовым
        pos, score = None, 0.0
    if pos is not None:
        return {
            "sku": pos["sku"],
            "name": pos["name"],
            "price": pos["price"],
            "score": score,
            "kind": "exact",
            "seg": pos.get("segment", ""),
        }
    ref, seg = segment_reference(product.get("cat"), product.get("price"), our_list)
    if ref is None:
        return {"sku": None, "name": None, "price": None, "score": 0.0, "kind": "none", "seg": ""}
    return {
        "sku": ref["sku"],
        "name": ref["name"],
        "price": ref["price"],
        "score": round(score, 2),
        "kind": "typical",
        "seg": seg,
    }
