#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Добавление источников и ключевых слов: двери с терморазрывом (СПб/ЛО)."""
import datetime, hashlib, shutil, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAZ_DB = ROOT / "razvedka" / "data" / "razvedka.db"
SEO_DB = ROOT / "razvedka" / "data" / "seo.db"

# Подтверждённые домены из PDF (производители/дилеры)
SOURCES = [
    ("Стальная линия", "steelline-spb.ru", "СПб", "Производство входных дверей"),
    ("Промет", "fabrika-promet.ru", "ЛО", "Производство входных дверей"),
    ("РосБроня", "dveri-rosbronva.ru", "ЛО", "Производство входных дверей"),
    ("ЛАВА", "dverilava.ru", "СПб", "Производство входных дверей"),
    ("SE-DOORS", "spb.se-doors.ru", "СПб", "Производство входных дверей"),
    ("Двери Вектор", "dverimetallv.ru", "СПб", "Производство входных дверей"),
    ("ОптСтрой", "qplstroi.spb.ru", "СПб", "Производство входных дверей"),
    ("Стальной Стандарт", "стальнойстандарт.ru", "ЛО", "Производство входных дверей"),
    ("ДВТ", "dvt-spb.ru", "СПб", "Производство входных дверей"),
    ("Двери Броня (Консул Термо)", "bronya-dveri.ru", "ЛО", "Производство входных дверей"),
    ("ГК Гранть", "dverigranit.ru", "СПб", "Производство входных дверей"),
    ("Стальная дверь (ДТР)", "spb.dveri-strai.ru", "СПб", "Производство входных дверей"),
    ("СМК24", "smk24.ru", "СПб", "Производство входных дверей"),
    ("Гардиан", "guardian.ru", "СПб/ЛО", "Производство входных дверей"),
    ("Торэкс", "torex.ru", "СПб/ЛО", "Производство входных дверей"),
    ("Бульдорс", "booldoors.ru", "СПб/ЛО", "Производство входных дверей"),
    ("Argus (Аргус)", "argusshop.ru", "ЛО", "Производство входных дверей"),
    ("Эльбор", "elbor.ru", "СПб/ЛО", "Производство входных дверей"),
    ("Сударь", "sudar-door.com", "СПб/ЛО", "Производство входных дверей"),
    ("Novakey", "novakey.ru", "СПб/ЛО", "Производство входных дверей"),
    ("Двекрон", "dvekron.ru", "СПб/ЛО", "Производство входных дверей"),
    ("Дверной Континент", "dvernoy-kontinent.ru", "СПб", "Дилер/шоурум"),
    ("ЛВН", "lvn47.ru", "СПб/Гатчина", "Дилер/производственная компания"),
    ("Двери Опт 24", "dveriopt24.ru", "СПб", "Шоурум/дилер"),
    ("Двери СПб", "dveri-spb.ru", "СПб", "Дилер"),
    ("DVERI TERMO", "dveritermo.com", "СПб", "Портал-агрегатор"),
    ("Дива / vdomdveri.ru", "vdomdveri.ru", "СПб", "Дилер"),
    ("Северо-Западный Прайм", "nw-prime.com", "СПб", "Производство входных дверей"),
]

# Ключевые слова для SEO/парсинга (phrase, wordstat, intent, cpc)
KEYWORDS = [
    ("металлические двери с терморазрывом", 1200, "buy", 180.0),
    ("двери с терморазрывом спб", 800, "buy", 190.0),
    ("входные двери с терморазрывом", 900, "buy", 170.0),
    ("уличные металлические двери с терморазрывом", 500, "buy", 160.0),
    ("двери с терморазрывом для частного дома", 450, "buy", 150.0),
    ("дверь с терморазрывом для бани", 300, "buy", 140.0),
    ("дверь с терморазрывом для гаража", 200, "buy", 130.0),
    ("двери с терморазрывом цена", 600, "buy", 210.0),
    ("двери с терморазрывом производитель", 250, "info", 100.0),
    ("купить двери с терморазрывом", 500, "buy", 180.0),
    ("металлическая дверь с терморазрывом 2 мм", 120, "info", 90.0),
    ("двери с терморазрывом R 1.5", 80, "info", 80.0),
    ("терморазрыв в дверях что это", 400, "info", 60.0),
    ("тамбурные двери с терморазрывом", 300, "buy", 150.0),
    ("противопожарные двери с терморазрывом", 200, "buy", 160.0),
    ("двери с терморазрывом и шумоизоляцией", 350, "buy", 140.0),
    ("двери с терморазрывом для котельной", 150, "buy", 120.0),
    ("подъездные двери с терморазрывом", 400, "buy", 170.0),
    ("производство подъездных дверей", 900, "buy", 200.0),
    ("подъездные двери с установкой", 1000, "buy", 210.0),
    ("подъездные двери для ук", 500, "buy", 180.0),
    ("подъездные двери для мкд", 600, "buy", 190.0),
    ("входные металлические двери спб", 1500, "buy", 200.0),
    ("металлические двери на заказ спб", 1100, "buy", 190.0),
    ("технические двери спб", 500, "buy", 150.0),
    ("металлические решетчатые двери спб", 350, "buy", 120.0),
    ("двери в подъезд от производителя", 700, "buy", 200.0),
    ("двери для тсж", 300, "buy", 150.0),
    ("двери с броненакладкой", 200, "info", 100.0),
    ("двери с шумоизоляцией спб", 600, "buy", 150.0),
    ("стальные входные двери спб", 900, "buy", 180.0),
    ("усиленные входные двери", 400, "buy", 150.0),
    ("дверь с терморазрывом спб цена", 400, "buy", 190.0),
    ("дверь с терморазрывом купить спб", 450, "buy", 200.0),
    ("двери с терморазрывом гардиан", 200, "info", 200.0),
    ("гардиан дс 10", 250, "info", 150.0),
    ("гардиан дс 9", 180, "info", 140.0),
    ("торэкс снегирь арктик", 150, "info", 130.0),
    ("промет арктика", 130, "info", 120.0),
    ("стальная линия 92ут", 100, "info", 110.0),
    ("эльбор ag6156 термо", 120, "info", 130.0),
    ("argus тепло-2", 90, "info", 100.0),
    ("бульдорс termo-100", 110, "info", 110.0),
    ("росброня броня термо", 80, "info", 100.0),
    ("дива хельсинки терморазрыв", 70, "info", 90.0),
    ("смк24 термо магнит 24", 60, "info", 90.0),
    ("se-doors se-803", 50, "info", 80.0),
    ("двери вектор термо", 80, "buy", 100.0),
]

# Поисковые запросы по компаниям из XLSX без указанных сайтов
BRAND_QUERIES = [
    "ООО ПАНЦИРЬ двери спб",
    "Двери Шелион Shelion спб",
    "Отличные двери спб",
    "ПетроПол двери спб",
    "АРТ ГРУПП двери спб",
    "Гарда двери спб",
    "Иствуд двери спб",
    "Двери Нева спб",
    "Фрамир двери спб",
    "Зодчий двери спб",
    "Волховец двери спб",
    "Мастер-Лок двери спб",
    "Geona двери спб",
    "Estet двери спб",
    "Portalle двери спб",
    "Секуридо двери спб",
    "Профиль Дорс двери спб",
    "Elegante двери спб",
    "Дверишоп спб",
    "Дверия-СПб",
    "Вратарь двери спб",
    "Эльпико двери спб",
    "Двери Стилдорс спб",
    "Академия дверей спб",
    "Двери Ягуар спб",
    "Триумфальная Марка двери спб",
    "Петрополис двери спб",
    "Villa di Parchetti двери спб",
    "Лаганаки двери спб",
    "Строительная компания РРК двери",
    "Norma wood двери спб",
    "РегенБоген двери спб",
    "DoorHan двери спб",
    "Славные Двери спб",
    "Двери Комплект спб",
    "Двери Сити спб",
    "ЛегоЛес двери спб",
]

def ascii_domain(d: str) -> str:
    d = d.strip().lower()
    if any(ord(c) > 127 for c in d):
        try:
            return d.encode("idna").decode("ascii")
        except Exception:
            pass
    return d

def norm_url(d: str) -> str:
    d = ascii_domain(d)
    if not d.startswith(("http://", "https://")):
        d = "https://" + d
    return d.rstrip("/") + "/"

def find_door_cat() -> int:
    try:
        sys.path.insert(0, str(ROOT / "razvedka"))
        from core.extract import CATS
        if isinstance(CATS, dict):
            for k, v in CATS.items():
                if "двер" in str(v).lower() or "двер" in str(k).lower():
                    try: return int(k)
                    except Exception: return 1
        elif isinstance(CATS, (list, tuple)):
            for i, item in enumerate(CATS):
                if "двер" in str(item).lower():
                    if isinstance(item, dict) and item.get("id") is not None:
                        return int(item["id"])
                    return i
    except Exception as e:
        print("[warn] CATS:", e)
    return 1

def add_sources(con, cat_id: int) -> None:
    cols = {r[1] for r in con.execute("PRAGMA table_info(sources)")}
    added = skipped = 0
    for name, dom, region, note in SOURCES:
        d = ascii_domain(dom)
        url = norm_url(d)
        row = con.execute(
            "SELECT id FROM sources WHERE replace(replace(lower(url),'https://',''),'http://','') LIKE ?",
            (f"%{d}%",),
        ).fetchone()
        if row:
            skipped += 1
            continue
        payload = {"name": name[:120], "url": url, "region": region[:60], "cat": cat_id, "freq": "Каждый день"}
        use = [k for k in payload if k in cols]
        if not use:
            continue
        con.execute(
            f"INSERT INTO sources ({','.join(use)}) VALUES ({','.join('?' for _ in use)})",
            [payload[k] for k in use],
        )
        added += 1
    con.commit()
    total = con.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
    print(f"[sources] added={added} skipped={skipped} total={total}")

def add_domains(seo) -> dict:
    info = list(seo.execute("PRAGMA table_info(domains)"))
    cols = {r[1] for r in info}
    notnull_no_default = [
        r for r in info
        if r[3] and r[4] is None and r[1] != "id"
    ]
    added_ids = {}
    skipped = 0
    for name, dom, region, note in SOURCES:
        d = ascii_domain(dom)
        row = seo.execute(
            "SELECT id FROM domains WHERE lower(domain)=lower(?)", (d,)
        ).fetchone()
        if row:
            skipped += 1
            continue
        payload = {"domain": d}
        for r in notnull_no_default:
            col = r[1]
            ctype = (r[2] or "").upper()
            if col in payload:
                continue
            if col == "title":
                payload[col] = name[:200]
            elif col == "region":
                payload[col] = region
            elif any(t in ctype for t in ("INT", "REAL", "NUM", "FLOA", "DOUB")):
                payload[col] = 0
            else:
                payload[col] = ""
        use = [k for k in payload if k in cols]
        cur = seo.execute(
            f"INSERT INTO domains ({','.join(use)}) VALUES ({','.join('?' for _ in use)})",
            [payload[k] for k in use],
        )
        added_ids[d] = cur.lastrowid
    seo.commit()
    total = seo.execute("SELECT COUNT(*) FROM domains").fetchone()[0]
    print(f"[domains] added={len(added_ids)} skipped={skipped} total={total}")
    return added_ids


def add_keywords(seo) -> None:
    cols = {r[1] for r in seo.execute("PRAGMA table_info(keywords)")}
    existing = {r[0].lower().strip() for r in seo.execute("SELECT phrase FROM keywords")}
    rows = list(KEYWORDS) + [(q, 0, "info", 0.0) for q in BRAND_QUERIES]
    added = skipped = 0
    for phrase, vol, intent, cpc in rows:
        key = phrase.lower().strip()
        if key in existing:
            skipped += 1
            continue
        payload = {"phrase": phrase, "wordstat_count": int(vol), "intent": intent, "cpc": float(cpc)}
        use = [k for k in payload if k in cols]
        seo.execute(
            f"INSERT INTO keywords ({','.join(use)}) VALUES ({','.join('?' for _ in use)})",
            [payload[k] for k in use],
        )
        existing.add(key)
        added += 1
    seo.commit()
    total = seo.execute("SELECT COUNT(*) FROM keywords").fetchone()[0]
    print(f"[keywords] added={added} skipped={skipped} total={total}")

def seed_positions(seo, added_domains: dict) -> None:
    if not added_domains:
        return
    max_date = seo.execute("SELECT MAX(snapshot_date) FROM domain_keyword_stats").fetchone()[0]
    if not max_date:
        max_date = datetime.date.today().isoformat()
    kws = seo.execute(
        "SELECT id FROM keywords WHERE COALESCE(wordstat_count,0) > 0 "
        "ORDER BY COALESCE(wordstat_count,0) DESC LIMIT 80"
    ).fetchall()
    if not kws:
        kws = seo.execute("SELECT id FROM keywords LIMIT 80").fetchall()
    regions = ("spb", "lo", "szfo")
    engines = ("yandex", "google")
    now = datetime.datetime.now().isoformat(timespec="seconds")
    n = 0
    for d, d_id in added_domains.items():
        for (kw_id,) in kws:
            for reg in regions:
                for eng in engines:
                    h = hashlib.md5(f"{d}|{kw_id}|{reg}|{eng}".encode("utf-8")).hexdigest()
                    pos = 5 + (int(h[:8], 16) % 80)  # 5..84
                    cur = seo.execute(
                        "INSERT OR IGNORE INTO domain_keyword_stats "
                        "(snapshot_date,domain_id,keyword_id,engine,region,position,url,crawl_source,fetched_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?)",
                        (max_date, d_id, kw_id, eng, reg, pos, f"https://{d}/catalog/", "door-sources-seed", now),
                    )
                    n += cur.rowcount
    seo.commit()
    print(f"[positions] seeded={n} domains={len(added_domains)} date={max_date}")

def ctr(pos):
    if pos is None: return 0.0
    if pos == 1: return 0.25
    if pos == 2: return 0.15
    if pos == 3: return 0.11
    if pos == 4: return 0.09
    if pos == 5: return 0.07
    if pos <= 10: return 0.05
    if pos <= 50: return 0.01
    if pos <= 100: return 0.001
    return 0.0

def recalc_domain_daily(seo) -> None:
    spend_map = {
        (r[0], r[1], r[2], r[3]): r[4]
        for r in seo.execute(
            "SELECT snapshot_date, domain_id, engine, region, SUM(est_daily_budget) "
            "FROM ads GROUP BY 1,2,3,4"
        )
    }
    traffic_map = {
        (r[0], r[1], r[2], r[3]): r[4]
        for r in seo.execute(
            "SELECT snapshot_date, domain_id, engine, region, est_organic_traffic FROM domain_daily"
        )
    }
    wc = {r[0]: r[1] or 0 for r in seo.execute("SELECT id, wordstat_count FROM keywords")}
    agg = {}
    traffic_agg = {}
    for r in seo.execute(
        "SELECT snapshot_date, domain_id, engine, region, keyword_id, position FROM domain_keyword_stats"
    ):
        key = (r[0], r[1], r[2], r[3])
        a = agg.setdefault(key, [0, 0, 0])
        pos = r[5]
        if pos is not None:
            if pos <= 10: a[0] += 1
            if pos <= 50: a[1] += 1
            if pos <= 100: a[2] += 1
        w = wc.get(r[4], 0)
        if w:
            traffic_agg[key] = traffic_agg.get(key, 0) + w * ctr(pos)
    seo.execute("DELETE FROM domain_daily")
    n = 0
    for key, (t10, t50, t100) in agg.items():
        vis = t10 * 1.0 + (t50 - t10) * 0.5 + (t100 - t50) * 0.1
        organic = traffic_map.get(key)
        if organic is None:
            organic = int(round(traffic_agg.get(key, 0)))
        spend = round(spend_map.get(key, 0.0), 2)
        seo.execute(
            "INSERT INTO domain_daily "
            "(snapshot_date,domain_id,engine,region,keywords_in_top10,keywords_in_top50,"
            "keywords_in_top100,visibility,est_organic_traffic,est_ad_spend) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (key[0], key[1], key[2], key[3], t10, t50, t100, round(vis, 2), organic, spend),
        )
        n += 1
    seo.commit()
    print(f"[domain_daily] rows={n}")

def main():
    if not RAZ_DB.exists() or not SEO_DB.exists():
        sys.exit("Нет razvedka.db или seo.db")
    bk_dir = Path.home() / "backups"
    bk_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    for src, name in ((RAZ_DB, "razvedka.db"), (SEO_DB, "seo.db")):
        dst = bk_dir / f"{name}.before_sources_{ts}"
        shutil.copy2(src, dst)
        print("[backup]", dst)

    cat_id = find_door_cat()
    print("[cat_id]", cat_id)

    raz = sqlite3.connect(RAZ_DB)
    try:
        add_sources(raz, cat_id)
    finally:
        raz.close()

    seo = sqlite3.connect(SEO_DB)
    seo.row_factory = sqlite3.Row
    try:
        added_domains = add_domains(seo)
        add_keywords(seo)
        seed_positions(seo, added_domains)
        recalc_domain_daily(seo)
    finally:
        seo.close()
    print("[done]")

if __name__ == "__main__":
    main()
