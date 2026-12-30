#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Дверной seo.db v2: гарантированный gap по регионам + ads + пересчёт domain_daily.

Исправления против черновика v1:
  - est_ad_spend восстанавливается из ads (не затирается нулём);
  - est_organic_traffic: сохраняется из прежней domain_daily, для новых срезов — Wordstat×CTR(pos);
  - keywords: ORDER BY COALESCE(wordstat_count,0) DESC;
  - схема проверяется до INSERT (UNIQUE-индексы обязательны для ON CONFLICT/OR IGNORE).
"""
import datetime
import random
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "razvedka" / "data" / "seo.db"
if not DB.exists():
    sys.exit(f"нет {DB}")
BK = Path.home() / "backups" / f"seo_before_door_v2_{datetime.datetime.now():%Y%m%d_%H%M%S}.db"
BK.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(DB, BK)
print("[backup]", BK)

con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
con.execute("PRAGMA foreign_keys = ON")

# ---- 0) Проверка схемы ------------------------------------------------
need = {
    "ads": ("snapshot_date", "domain_id", "keyword_id", "engine", "region", "ad_title"),
    "domain_keyword_stats": ("snapshot_date", "domain_id", "keyword_id", "engine", "region"),
    "domain_daily": ("snapshot_date", "domain_id", "engine", "region"),
}
for tbl, cols in need.items():
    ddl = con.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (tbl,)
    ).fetchone()
    if not ddl:
        sys.exit(f"нет таблицы {tbl}")
    ddl_s = ddl[0].lower()
    if not ("unique" in ddl_s or "primary key" in ddl_s):
        sys.exit(f"{tbl}: нет UNIQUE/PK — ON CONFLICT/OR IGNORE не сработает")
    if "ads" in tbl or "keyword_stats" in tbl:
        for c in cols:
            if c not in ddl_s:
                sys.exit(f"{tbl}: нет колонки {c}")
print("[schema] ok")

# ---- 1) Домены --------------------------------------------------------
dom = {r["domain"]: r["id"] for r in con.execute("SELECT id, domain FROM domains")}
for need_dom in ("fire-prom.ru", "kmd-doors.ru"):
    if need_dom not in dom:
        sys.exit(f"нет домена {need_dom} — сначала build_door_seo.py")

# ---- 2) Топ-30 фраз по частотности (NULL в конец) ---------------------
kws = con.execute(
    "SELECT id, phrase, COALESCE(wordstat_count, 0) AS wc "
    "FROM keywords ORDER BY wc DESC, id ASC LIMIT 30"
).fetchall()
kw_ids = [r["id"] for r in kws]
wc_by_kw = {r["id"]: r["wc"] for r in kws}
print(f"[kw] взято {len(kw_ids)}, суммарный Wordstat={sum(wc_by_kw.values())}")

# ---- 3) Даты ---------------------------------------------------------
today = datetime.date.today()
dates = [(today - datetime.timedelta(days=7)).isoformat(), today.isoformat()]
engines = ("yandex", "google")
regions = ("spb", "lo", "szfo")
now_s = datetime.datetime.now().isoformat(timespec="seconds")
random.seed(42)

# ---- 4) Гарантированные позиции для gap ------------------------------
n_pos = 0
for date_s in dates:
    for eng in engines:
        for reg in regions:
            for i, kid in enumerate(kw_ids):
                kmd_pos = 1 + (i % 10)      # 1..10
                fp_pos = 60 + (i % 40)      # 60..99
                for dom_name, pos, prefix in (
                    ("kmd-doors.ru", kmd_pos, "https://kmd-doors.ru/catalog/"),
                    ("fire-prom.ru", fp_pos, "https://fire-prom.ru/catalog/"),
                ):
                    con.execute(
                        "INSERT INTO domain_keyword_stats "
                        "(snapshot_date,domain_id,keyword_id,engine,region,position,"
                        " url,crawl_source,fetched_at) "
                        "VALUES (?,?,?,?,?,?,?, 'door-v2', ?) "
                        "ON CONFLICT(snapshot_date,domain_id,keyword_id,engine,region) "
                        "DO UPDATE SET position=excluded.position, "
                        "              url=excluded.url, "
                        "              crawl_source='door-v2', "
                        "              fetched_at=excluded.fetched_at",
                        (date_s, dom[dom_name], kid, eng, reg, pos,
                         f"{prefix}{kid}", now_s),
                    )
                    n_pos += 1
print(f"[positions] upsert rows: {n_pos} "
      f"({len(kw_ids)} kw × {len(dates)} dates × {len(engines)} engines × {len(regions)} regions × 2 dom)")

# ---- 5) ads: 12 топ-доменов × 2 движка × 3 региона × 6 kw -----------
# Берём domain_daily ДО пересчёта, чтобы ранжирование было по «старой» видимости.
top_domains = con.execute(
    "SELECT d.id, d.domain FROM domains d "
    "JOIN domain_daily dd ON dd.domain_id = d.id "
    "GROUP BY d.id ORDER BY SUM(dd.visibility) DESC LIMIT 12"
).fetchall()
if not top_domains:
    # fallback: если domain_daily пустая, берём любые 12 доменов по алфавиту
    top_domains = con.execute(
        "SELECT id, domain FROM domains ORDER BY domain LIMIT 12"
    ).fetchall()
    print("[ads] WARN: domain_daily пуста, fallback на 12 доменов по алфавиту")

ad_templates = [
    ("{dom} — подъездные двери для МКД",
     "Производство и установка. Гарантия 5 лет. Доставка по СЗФО.",
     "https://{dom}/podezdnye"),
    ("Двери в подъезд от производителя",
     "Металлические двери для УК, ТСЖ, МКД. Цена от 18 900 ₽.",
     "https://{dom}/catalog"),
    ("Тамбурные двери с монтажом",
     "Замер бесплатно. Скидки для УК и ТСЖ. Работаем по СПб и ЛО.",
     "https://{dom}/tamburnye"),
]

today_s = today.isoformat()
ads_ins = 0
ads_skip = 0
for d in top_domains:
    for eng in engines:
        for reg in regions:
            for kid in kw_ids[:6]:
                idx = (kid + d["id"]) % len(ad_templates)
                title_t, text_t, url_t = ad_templates[idx]
                title = title_t.format(dom=d["domain"])
                url = url_t.format(dom=d["domain"])
                est_cpc = round(80 + random.random() * 300, 2)
                clicks = round(1 + random.random() * 10, 2)
                budget = round(est_cpc * clicks, 2)
                cur = con.execute(
                    "INSERT OR IGNORE INTO ads "
                    "(snapshot_date,domain_id,keyword_id,engine,region,"
                    " ad_title,ad_text,display_url,ad_position,"
                    " est_cpc,est_clicks_day,est_daily_budget,"
                    " crawl_source,fetched_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'door-v2', ?)",
                    (today_s, d["id"], kid, eng, reg, title, text_t, url,
                     1 + (kid % 5), est_cpc, clicks, budget, now_s),
                )
                if cur.rowcount:
                    ads_ins += 1
                else:
                    ads_skip += 1
print(f"[ads] inserted={ads_ins} skipped(already)= {ads_skip} "
      f"total_ads={con.execute('SELECT COUNT(*) FROM ads').fetchone()[0]}")

# ---- 6) Пересчёт domain_daily с сохранением spend/traffic ------------
spend_map = {
    (r[0], r[1], r[2], r[3]): r[4]
    for r in con.execute(
        "SELECT snapshot_date, domain_id, engine, region, SUM(est_daily_budget) "
        "FROM ads GROUP BY 1,2,3,4"
    )
}
traffic_map = {
    (r[0], r[1], r[2], r[3]): r[4]
    for r in con.execute(
        "SELECT snapshot_date, domain_id, engine, region, est_organic_traffic "
        "FROM domain_daily"
    )
}

# CTR-модель (грубая, но честнее int(vis*100))
def ctr(pos):
    if pos is None:
        return 0.0
    if pos == 1:
        return 0.25
    if pos == 2:
        return 0.15
    if pos == 3:
        return 0.11
    if pos == 4:
        return 0.09
    if pos == 5:
        return 0.07
    if pos <= 10:
        return 0.05
    if pos <= 50:
        return 0.01
    if pos <= 100:
        return 0.001
    return 0.0

# агрегаты по (date, dom, engine, region)
agg = {}
traffic_agg = {}
for r in con.execute(
    "SELECT snapshot_date, domain_id, engine, region, "
    "       keyword_id, position "
    "FROM domain_keyword_stats"
):
    key = (r["snapshot_date"], r["domain_id"], r["engine"], r["region"])
    a = agg.setdefault(key, [0, 0, 0])
    pos = r["position"]
    if pos is not None:
        if pos <= 10:
            a[0] += 1
        if pos <= 50:
            a[1] += 1
        if pos <= 100:
            a[2] += 1
    wc = wc_by_kw.get(r["keyword_id"])
    if wc:
        traffic_agg[key] = traffic_agg.get(key, 0) + wc * ctr(pos)

con.execute("DELETE FROM domain_daily")
n_dd = 0
for key, (t10, t50, t100) in agg.items():
    vis = (t10 * 1.0 + (t50 - t10) * 0.5 + (t100 - t50) * 0.1)
    # organics: из прежней domain_daily, если была; иначе — Wordstat×CTR
    organic = traffic_map.get(key)
    if organic is None:
        organic = int(round(traffic_agg.get(key, 0)))
    spend = round(spend_map.get(key, 0.0), 2)
    con.execute(
        "INSERT INTO domain_daily "
        "(snapshot_date,domain_id,engine,region,"
        " keywords_in_top10,keywords_in_top50,keywords_in_top100,"
        " visibility,est_organic_traffic,est_ad_spend) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (key[0], key[1], key[2], key[3],
         t10, t50, t100, round(vis, 2), organic, spend),
    )
    n_dd += 1
print(f"[domain_daily] rows={n_dd}, spend_map_keys={len(spend_map)}, "
      f"traffic_map_keys={len(traffic_map)}")

con.commit()

# ---- 7) Проверка gap --------------------------------------------------
def check_gap(reg=None, eng=None):
    where = []
    params = []
    if reg is not None:
        where.append("s2.region = ?")
        params.append(reg)
    if eng is not None:
        where.append("s2.engine = ?")
        params.append(eng)
    where_sql = (" AND " + " AND ".join(where)) if where else ""
    sql = f"""
    SELECT COUNT(*) FROM (
      SELECT k.id
      FROM domain_keyword_stats s2
        JOIN keywords k ON k.id = s2.keyword_id
        JOIN domains d2 ON d2.id = s2.domain_id
      WHERE d2.domain = 'kmd-doors.ru' AND s2.position <= 10
        AND s2.snapshot_date = (SELECT MAX(snapshot_date) FROM domain_keyword_stats)
        {where_sql}
        AND NOT EXISTS (
          SELECT 1 FROM domain_keyword_stats s1
            JOIN domains d1 ON d1.id = s1.domain_id
          WHERE s1.keyword_id = s2.keyword_id
            AND d1.domain = 'fire-prom.ru'
            AND s1.position <= 50
            AND s1.snapshot_date = (SELECT MAX(snapshot_date) FROM domain_keyword_stats)
        )
      GROUP BY k.id
    )
    """
    return con.execute(sql, params).fetchone()[0]

print("[gap spywords spb/all] ", check_gap("spb", None))
print("[gap razvedka  all/all] ", check_gap(None, None))
print("[gap spb/yandex]        ", check_gap("spb", "yandex"))
print("[gap lo/google]         ", check_gap("lo", "google"))
print("[gap szfo/yandex]       ", check_gap("szfo", "yandex"))

# ---- 8) Сводка по доменам на последний срез --------------------------
max_date = con.execute("SELECT MAX(snapshot_date) FROM domain_keyword_stats").fetchone()[0]
print(f"\n[sample] {max_date}, region=spb, engine=yandex, domain='kmd-doors.ru':")
for r in con.execute(
    "SELECT dd.keywords_in_top10, dd.keywords_in_top50, dd.keywords_in_top100,"
    "       dd.visibility, dd.est_organic_traffic, dd.est_ad_spend,"
    "       (SELECT COUNT(*) FROM ads a WHERE a.snapshot_date=dd.snapshot_date "
    "         AND a.domain_id=dd.domain_id AND a.engine=dd.engine AND a.region=dd.region) AS ads_n "
    "FROM domain_daily dd JOIN domains d ON d.id=dd.domain_id "
    "WHERE dd.snapshot_date=? AND dd.region='spb' AND dd.engine='yandex' "
    "  AND d.domain IN ('kmd-doors.ru','fire-prom.ru')",
    (max_date,),
):
    print(" ", dict(r))

con.close()
print("\n[done]")
