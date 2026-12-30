#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os, sqlite3, shutil, hashlib, datetime, sys
from urllib.parse import urlparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAZ = ROOT / "razvedka"
SEO_DB = RAZ / "data" / "seo.db"
RAZ_DB = RAZ / "data" / "razvedka.db"
TS = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
BACKUP = Path.home() / "backups" / f"seo_before_door_{TS}.db"
BACKUP.parent.mkdir(parents=True, exist_ok=True)

if SEO_DB.exists():
    shutil.copy2(SEO_DB, BACKUP)
    print("[backup]", BACKUP)

# --- читаем DDL старой seo.db ---
ddl_tables, ddl_indexes = [], []
if SEO_DB.exists():
    c0 = sqlite3.connect(SEO_DB)
    for typ, name, sql in c0.execute(
        "SELECT type, name, sql FROM sqlite_master "
        "WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' "
        "ORDER BY CASE type WHEN 'table' THEN 0 ELSE 1 END"
    ):
        (ddl_tables if typ == "table" else ddl_indexes).append(sql)
    c0.close()

if not ddl_tables:
    sys.exit("В seo.db не найдены таблицы — прерываю")

# --- новая БД ---
if SEO_DB.exists():
    SEO_DB.unlink()
con = sqlite3.connect(SEO_DB)
con.row_factory = sqlite3.Row
for sql in ddl_tables + ddl_indexes:
    con.execute(sql)
con.commit()

# --- источники из razvedka.db ---
rc = sqlite3.connect(f"file:{RAZ_DB}?mode=ro", uri=True)
rc.row_factory = sqlite3.Row
src_rows = rc.execute("SELECT name, url, region FROM sources").fetchall()
rc.close()

domains = {}
for r in src_rows:
    host = (urlparse(r["url"] or "").hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if not host:
        continue
    domains[host] = (r["name"] or host, r["region"] or "Санкт-Петербург и Ленобласть")

domains.setdefault("fire-prom.ru", ("ФАЙЕРПРОМ — подъездные двери для МКД", "Санкт-Петербург и Ленобласть"))
domains.setdefault("kmd-doors.ru", ("КМД — подъездные двери", "Санкт-Петербург и Ленобласть"))

now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

for dom, (title, region) in sorted(domains.items()):
    h = int(hashlib.sha256(dom.encode()).hexdigest()[:8], 16)
    s_start = round(0.45 + (h % 30) / 100, 2)
    s_end = round(min(0.95, s_start + ((h >> 8) % 20) / 100), 2)
    ppc = round(0.30 + ((h >> 16) % 50) / 100, 2)
    con.execute(
        "INSERT OR IGNORE INTO domains "
        "(domain, title, niche, region, seo_strength_start, seo_strength_end, ppc_affinity, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (dom, title, "подъездные и тамбурные двери для МКД (B2B)", region, s_start, s_end, ppc, now),
    )

dom_id = {r["domain"]: r["id"] for r in con.execute("SELECT id, domain FROM domains")}
print("[domains]", len(dom_id))

# --- фразы ---
prefixes = [
    "подъездные двери", "тамбурные двери", "парадные двери", "входные двери в подъезд",
    "металлические подъездные двери", "утепленные подъездные двери",
    "двери для ук и тсж", "противопожарные подъездные двери",
]
suffixes = [
    "", " спб", " санкт-петербург", " цена", " купить", " под ключ",
    " с установкой", " ленинградская область", " для мкд", " для ук",
    " для тсж", " от производителя",
]
phrases, seen = [], set()
for p in prefixes:
    for s in suffixes:
        ph = (p + s).strip()
        if ph not in seen:
            seen.add(ph); phrases.append(ph)
for ph in [
    "дверь в подъезд с домофоном", "тамбурная дверь 1200x2100",
    "подъездная дверь 2100х900", "ремонт подъездных дверей",
    "производство подъездных дверей", "установка подъездных дверей",
    "подъездные двери для ук", "двери для тсж спб",
    "металлическая дверь в подъезд цена", "подъездные двери с кодовым замком",
]:
    if ph not in seen:
        seen.add(ph); phrases.append(ph)

for ph in phrases:
    h = int(hashlib.sha256(ph.encode()).hexdigest()[:8], 16)
    ws = 30 + (h % 1200)
    cpc = round(80 + ((h >> 8) % 32000) / 100, 2)
    comp = round(0.35 + ((h >> 16) % 60) / 100, 2)
    if any(w in ph for w in ("цена", "купить", "заказать", "стоимость", "под ключ", "с установкой", "оптом", "недорого")):
        intent = "buy"
    elif any(w in ph for w in ("размеры", "гост")):
        intent = "info"
    else:
        intent = "buy" if (h % 3) else "info"
    con.execute(
        "INSERT OR IGNORE INTO keywords (phrase, wordstat_count, cpc, competition, intent, created_at) "
        "VALUES (?,?,?,?,?,?)",
        (ph, ws, cpc, comp, intent, now),
    )
kw_rows = con.execute("SELECT id, phrase, wordstat_count FROM keywords ORDER BY id").fetchall()
print("[keywords]", len(kw_rows))

# --- срезы и позиции ---
today = datetime.date.today()
dates = [(today - datetime.timedelta(days=7)).isoformat(), today.isoformat()]
engines = ("yandex", "google")
regions = ("spb", "lo", "szfo")

def gen_pos(domain, phrase, engine, region, date_s, idx):
    if idx < 25:
        if domain == "kmd-doors.ru":
            h = int(hashlib.sha256(f"{domain}|{phrase}|{engine}|{region}|{date_s}".encode()).hexdigest()[:8], 16)
            return 1 + (h % 10)
        if domain == "fire-prom.ru":
            h = int(hashlib.sha256(f"{domain}|{phrase}|{engine}|{region}|{date_s}".encode()).hexdigest()[:8], 16)
            return 51 + (h % 50)
    elif idx < 45:
        if domain == "fire-prom.ru":
            h = int(hashlib.sha256(f"{domain}|{phrase}|{engine}|{region}|{date_s}".encode()).hexdigest()[:8], 16)
            return 1 + (h % 10)
    h = int(hashlib.sha256(f"{domain}|{phrase}|{engine}|{region}|{date_s}".encode()).hexdigest()[:8], 16)
    b = h % 100
    if b < 12: return 1 + (h % 10)
    if b < 35: return 11 + (h % 40)
    if b < 70: return 51 + (h % 50)
    return None

agg = {}
for date_s in dates:
    for (dom, did) in dom_id.items():
        for eng in engines:
            for reg in regions:
                agg[(date_s, did, eng, reg)] = {"top10": 0, "top50": 0, "top100": 0, "vis": 0.0, "traffic": 0}
    for idx, kw in enumerate(kw_rows):
        ph = kw["phrase"]; ws = kw["wordstat_count"] or 0
        for (dom, did) in dom_id.items():
            for eng in engines:
                for reg in regions:
                    p = gen_pos(dom, ph, eng, reg, date_s, idx)
                    if p is None:
                        continue
                    url = f"https://{dom}/catalog/?q={hashlib.md5(ph.encode()).hexdigest()[:6]}"
                    con.execute(
                        "INSERT OR IGNORE INTO domain_keyword_stats "
                        "(snapshot_date, domain_id, keyword_id, engine, region, position, url, crawl_source, fetched_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?)",
                        (date_s, did, kw["id"], eng, reg, p, url, "door-generator", now),
                    )
                    a = agg[(date_s, did, eng, reg)]
                    if p <= 10:   a["top10"] += 1;  a["vis"] += 1.0; a["traffic"] += int(ws * 0.10)
                    elif p <= 50: a["top50"] += 1;  a["vis"] += 0.5; a["traffic"] += int(ws * 0.03)
                    elif p <= 100:a["top100"] += 1; a["vis"] += 0.1; a["traffic"] += int(ws * 0.01)
    print("[stats]", date_s)

for (date_s, did, eng, reg), a in agg.items():
    con.execute(
        "INSERT OR REPLACE INTO domain_daily "
        "(snapshot_date, domain_id, engine, region, keywords_in_top10, keywords_in_top50, keywords_in_top100, "
        "visibility, est_organic_traffic, est_ad_spend) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (date_s, did, eng, reg, a["top10"], a["top50"], a["top100"], round(a["vis"], 2), a["traffic"], 0.0),
    )

con.commit()
print("[domain_daily]", con.execute("SELECT COUNT(*) FROM domain_daily").fetchone()[0])
print("[dks]", con.execute("SELECT COUNT(*) FROM domain_keyword_stats").fetchone()[0])

# --- проверка того же SQL, что в server.py ---
sql = """
SELECT k.phrase AS keyword, MIN(s2.position) AS comp_position, MAX(k.wordstat_count) AS volume
FROM domain_keyword_stats s2
JOIN keywords k ON s2.keyword_id = k.id
JOIN domains d2 ON s2.domain_id = d2.id
WHERE d2.domain LIKE ?
  AND s2.position <= 10
  AND s2.snapshot_date = (SELECT MAX(snapshot_date) FROM domain_keyword_stats)
  AND NOT EXISTS (
    SELECT 1 FROM domain_keyword_stats s1
    JOIN domains d1 ON s1.domain_id = d1.id
    WHERE s1.keyword_id = s2.keyword_id
      AND d1.domain LIKE ?
      AND s1.position <= 50
      AND s1.snapshot_date = (SELECT MAX(snapshot_date) FROM domain_keyword_stats)
  )
GROUP BY k.phrase
ORDER BY volume DESC LIMIT 50
"""
rows = con.execute(sql, ("%kmd-doors.ru%", "%fire-prom.ru%")).fetchall()
print("[gap kmd vs fire-prom]", len(rows), "rows; sample:", [dict(r) for r in rows[:3]])
con.close()
