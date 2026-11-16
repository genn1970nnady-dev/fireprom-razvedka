# -*- coding: utf-8 -*-
"""SQLite-хранилище: схема, подключение, стартовые данные."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("RAZVEDKA_DB", os.path.join(BASE_DIR, "data", "razvedka.db"))

_init_lock = threading.Lock()
_initialized = False

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS sources (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    url           TEXT NOT NULL UNIQUE,
    region        TEXT DEFAULT '',
    cat           INTEGER DEFAULT 0,
    freq          TEXT DEFAULT 'Каждый день',
    status        TEXT DEFAULT 'pending',
    robots_state  TEXT DEFAULT '',
    b2b           TEXT DEFAULT '[]',
    http_status   INTEGER,
    elapsed_ms    INTEGER,
    products_count INTEGER DEFAULT 0,
    last_scan     TEXT,
    last_ok       TEXT,
    error         TEXT DEFAULT '',
    note          TEXT DEFAULT '',
    created_at    TEXT
);

CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id   INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    url         TEXT DEFAULT '',
    image       TEXT DEFAULT '',
    sku         TEXT DEFAULT '',
    cat         INTEGER DEFAULT 0,
    size        TEXT DEFAULT '',
    price       REAL DEFAULT 0,
    price_prev  REAL,
    price_old   REAL,
    our_price   REAL,
    our_sku     TEXT,
    our_name    TEXT,
    match_score REAL,
    match_kind  TEXT DEFAULT 'none',
    match_seg   TEXT DEFAULT '',
    b2b         TEXT DEFAULT '[]',
    first_seen  TEXT,
    last_seen   TEXT,
    updated_at  TEXT,
    watch       INTEGER DEFAULT 0,
    active      INTEGER DEFAULT 1,
    UNIQUE(source_id, name)
);
CREATE INDEX IF NOT EXISTS idx_products_source ON products(source_id);
CREATE INDEX IF NOT EXISTS idx_products_cat ON products(cat);

CREATE TABLE IF NOT EXISTS price_history (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    price      REAL NOT NULL,
    at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_product ON price_history(product_id, at);

CREATE TABLE IF NOT EXISTS scans (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at    TEXT,
    finished_at   TEXT,
    status        TEXT DEFAULT 'running',
    sources_total INTEGER DEFAULT 0,
    sources_done  INTEGER DEFAULT 0,
    products_found INTEGER DEFAULT 0,
    changed       INTEGER DEFAULT 0,
    error         TEXT DEFAULT '',
    log           TEXT DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS signals (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    type       TEXT DEFAULT 'info',
    title      TEXT NOT NULL,
    detail     TEXT DEFAULT '',
    comp       TEXT DEFAULT '',
    product_id INTEGER,
    delta      REAL,
    at         TEXT,
    read       INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_signals_at ON signals(at DESC);

CREATE TABLE IF NOT EXISTS reports (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kind       TEXT,
    title      TEXT,
    period     TEXT,
    fmt        TEXT,
    created_at TEXT,
    payload    TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

# Номенклатура ФАЙЕРПРОМ (сопоставление аналогов)
OUR_PRICES = [
    {"sku": "ФП-ПД 01", "segment": "премиум", "name": "Подъездная дверь ПД-1 двустворчатая, оцинк. сталь, домофон", "cat": 0, "price": 64500, "size": "2100 × 1280"},
    {"sku": "ФП-ПД 02", "segment": "стандарт", "name": "Подъездная дверь ПД-2 одностворчатая с фрамугой, домофон", "cat": 0, "price": 52500, "size": "2100 × 1000"},
    {"sku": "ФП-ПД 03", "segment": "стандарт", "name": "Тамбурная дверь ТД-3 утеплённая, порошковая окраска", "cat": 0, "price": 38900, "size": "2100 × 900"},
    {"sku": "ФП-ПД 04", "segment": "премиум", "name": "Подъездная дверь ПД-4 со стеклопакетом и видеодомофоном", "cat": 0, "price": 71900, "size": "2100 × 1300"},
    {"sku": "ФП-ПД 05", "segment": "премиум", "name": "Дверь в подъезд ПД-5 антивандальная, решётка, СКУД", "cat": 0, "price": 58600, "size": "2100 × 1200"},
    {"sku": "ФП-ПД 06", "segment": "эконом", "name": "Подъездная дверь ПД-6 эконом, окраска НЦ, замок", "cat": 0, "price": 24900, "size": "2050 × 900"},
    {"sku": "ФП-ПД 07", "segment": "стандарт", "name": "Дверь тамбурная ТД-7 двустворчатая с фрамугой, утеплённая", "cat": 0, "price": 47200, "size": "2100 × 1250"},
    {"sku": "ФП-ТХ 01", "segment": "базовый", "name": "Техническая дверь ТХ-1 щитовая, усиленная, 1,5 мм", "cat": 1, "price": 18400, "size": "2050 × 900"},
    {"sku": "ФП-ТХ 02", "segment": "усиленный", "name": "Дверь техническая ТХ-2 для электрощитовой, EI30", "cat": 1, "price": 26300, "size": "2050 × 1000"},
    {"sku": "ФП-ЛК 01", "segment": "базовый", "name": "Люк металлический ЛК-1 противопожарный 600×600", "cat": 2, "price": 9800, "size": "600 × 600"},
    {"sku": "ФП-ЛК 02", "segment": "утеплённый", "name": "Люк-лаз ЛК-2 утеплённый для кровли", "cat": 2, "price": 21500, "size": "800 × 800"},
    {"sku": "ФП-МК 01", "segment": "базовый", "name": "Металлоконструкция МК-1: ограждение входной группы", "cat": 3, "price": 45800, "size": ""},
    {"sku": "ФП-МК 02", "segment": "усиленный", "name": "Ворота распашные МК-2 с калиткой, оцинкованные", "cat": 3, "price": 87200, "size": ""},
    {"sku": "ФП-ПП 01", "segment": "EI60", "name": "Дверь противопожарная EI60, 2 контура уплотнения", "cat": 4, "price": 69400, "size": "2050 × 900"},
    {"sku": "ФП-ПП 02", "segment": "EI30", "name": "Дверь противопожарная EI30 двустворчатая", "cat": 4, "price": 88600, "size": "2050 × 1300"},
]

# Реальные каталоги конкурентов СЗФО (проверены: отдают цены, robots.txt не запрещает)
SOURCES = [
    # freq: «Каждые 6 часов» / «Каждый день» / «Раз в неделю» / «Вручную» — задаёт планировщик
    {"name": "Мосдвери · СПб", "url": "https://spb.mosdveri.ru/podezdnye_dveri/", "region": "СПб", "cat": 0, "freq": "Каждые 6 часов"},
    {"name": "Дозор-Двери", "url": "https://dozor-dveri.ru/catalog/vhodnye-dveri-v-podezd/", "region": "СПб", "cat": 0, "freq": "Каждый день"},
    {"name": "СМК-24", "url": "https://www.smk24.ru/shop/dveri-podezdnye-metallicheskie/", "region": "СПб", "cat": 0, "freq": "Каждый день"},
    {"name": "Двербург · СЗФО", "url": "https://www.dverburg.ru/vhodnye-dveri/podezd/", "region": "СПб", "cat": 0, "freq": "Раз в неделю"},
    {"name": "Двери-СПб", "url": "https://dveri-spb.ru/metallicheskie-dveri/v-podezd/", "region": "СПб", "cat": 0, "freq": "Каждые 6 часов"},
    {"name": "Мосдвери · Калининград", "url": "https://kaliningrad.mosdveri.ru/podezdnye_s_domofonom/", "region": "Калининград", "cat": 0, "freq": "Вручную"},
]

SEED_QUERIES = [
    {"q": "подъездные двери для УК СПб", "wave": 1, "region": "СПб"},
    {"q": "двери в парадную для ТСЖ СПб", "wave": 1, "region": "СПб"},
    {"q": "подъездные двери для ЖКС СПб", "wave": 1, "region": "СПб"},
    {"q": "подъездные двери Ленинградская область производство", "wave": 1, "region": "Ленинградская обл."},
    {"q": "тамбурные двери для МКД СПб", "wave": 1, "region": "СПб"},
    {"q": "подъездные двери для УК Калининград", "wave": 1, "region": "Калининград"},
    {"q": "подъездные двери для ТСЖ Архангельск", "wave": 1, "region": "Архангельск"},
    {"q": "подъездные двери для УК Мурманск", "wave": 1, "region": "Мурманск"},
    {"q": "подъездные двери для УК Череповец", "wave": 1, "region": "Вологодская обл."},
    {"q": "подъездные двери для ТСЖ Петрозаводск", "wave": 1, "region": "Карелия"},
    {"q": "подъездные двери для УК Сыктывкар", "wave": 1, "region": "Коми"},
    {"q": "подъездные двери для УК Великий Новгород", "wave": 1, "region": "Новгородская обл."},
    {"q": "подъездные двери для УК Псков", "wave": 1, "region": "Псковская обл."},
    {"q": "подъездные двери для ЖСК СПб", "wave": 1, "region": "СПб"},
    {"q": "двери для МКД от производителя СЗФО", "wave": 1, "region": "СЗФО"},
    {"q": "подъездные двери с домофоном для УК СПб", "wave": 2, "region": "СПб"},
    {"q": "двери в парадную оцинкованные СПб оптом", "wave": 2, "region": "СПб"},
    {"q": "тамбурные двери с СКУД для МКД Калининград", "wave": 2, "region": "Калининград"},
    {"q": "подъездные двери с домофоном для УК Мурманск", "wave": 2, "region": "Мурманск"},
    {"q": "подъездные двери оцинкованные для ТСЖ Архангельск", "wave": 2, "region": "Архангельск"},
    {"q": "двери в подъезд с видеодомофоном для ЖК СПб", "wave": 2, "region": "СПб"},
    {"q": "подъездные двери усиленные оптом СПб", "wave": 2, "region": "СПб"},
    {"q": "тамбурные двери утеплённые для МКД СЗФО", "wave": 2, "region": "СЗФО"},
    {"q": "подъездные двери с порошковой покраской для УК ЛО", "wave": 2, "region": "Ленинградская обл."},
    {"q": "двери в парадную с фрамугой и домофоном СПб", "wave": 2, "region": "СПб"},
    {"q": "подъездные двери капремонт МКД СЗФО", "wave": 3, "region": "СЗФО"},
    {"q": "подъездные двери 44-ФЗ Северо-Запад", "wave": 3, "region": "СЗФО"},
    {"q": "подъездные двери 223-ФЗ СПб", "wave": 3, "region": "СПб"},
    {"q": "поставщик подъездных дверей тендер СПб", "wave": 3, "region": "СПб"},
    {"q": "подъездные двери для регионального оператора капремонта", "wave": 3, "region": "СЗФО"},
    {"q": "подъездные двери для Фонда капремонта Ленинградской области", "wave": 3, "region": "Ленинградская обл."},
    {"q": "подъездные двери для Фонда капремонта Мурманской области", "wave": 3, "region": "Мурманск"},
    {"q": "подъездные двери для Фонда капремонта Калининградской области", "wave": 3, "region": "Калининград"},
    {"q": "подъездные двери для застройщика СПб оптом", "wave": 3, "region": "СПб"},
    {"q": "подъездные двери котировочная сессия СЗФО", "wave": 3, "region": "СЗФО"},
    {"q": "подъездные двери производство СЗФО", "wave": 4, "region": "СЗФО"},
    {"q": "завод подъездных дверей Северо-Запад", "wave": 4, "region": "СЗФО"},
    {"q": "изготовление подъездных дверей СПб", "wave": 4, "region": "СПб"},
    {"q": "производство тамбурных дверей Ленинградская область", "wave": 4, "region": "Ленинградская обл."},
    {"q": "подъездные двери от производителя СЗФО", "wave": 4, "region": "СЗФО"},
    {"q": "подъездные двери из оцинкованной стали производство СПб", "wave": 4, "region": "СПб"},
    {"q": "двери в парадную от производителя СПб", "wave": 4, "region": "СПб"},
    {"q": "изготовление дверей для МКД на заказ СЗФО", "wave": 4, "region": "СЗФО"},
]


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    global _initialized
    with _init_lock:
        if _initialized:
            return
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = connect()
        try:
            conn.executescript(SCHEMA)
            conn.commit()
            _migrate(conn)
            cur = conn.execute("SELECT COUNT(*) c FROM sources").fetchone()
            if cur["c"] == 0:
                ts = now_iso()
                for s in SOURCES:
                    conn.execute(
                        "INSERT OR IGNORE INTO sources (name,url,region,cat,freq,status,created_at,note)"
                        " VALUES (?,?,?,?,?,?,?,?)",
                        (s["name"], s["url"], s["region"], s["cat"],
                         s.get("freq") or "Каждый день", "pending", ts, ""),
                    )
                set_setting(conn, "our_prices", json.dumps(OUR_PRICES, ensure_ascii=False))
                conn.commit()
        finally:
            conn.close()
        _initialized = True


def _migrate(conn) -> None:
    """Мягкие миграции: добавляем недостающие колонки в существующую базу."""
    wanted = {
        "sources": {"b2b": "TEXT DEFAULT '[]'"},
        "products": {"match_seg": "TEXT DEFAULT ''", "match_kind": "TEXT DEFAULT 'none'"},
    }
    for table, cols in wanted.items():
        existing = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for col, decl in cols.items():
            if col not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
    conn.commit()


def get_setting(conn, key: str, default=None):
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    if not row:
        return default
    try:
        return json.loads(row["value"])
    except Exception:
        return row["value"]


def set_setting(conn, key: str, value) -> None:
    conn.execute(
        "INSERT INTO settings (key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)),
    )


def our_prices(conn) -> list:
    data = get_setting(conn, "our_prices", OUR_PRICES)
    return data if isinstance(data, list) else OUR_PRICES


def log_signal(conn, type_: str, title: str, detail: str = "", comp: str = "",
               product_id=None, delta=None) -> None:
    conn.execute(
        "INSERT INTO signals (type,title,detail,comp,product_id,delta,at,read)"
        " VALUES (?,?,?,?,?,?,?,0)",
        (type_, title[:300], detail[:400], comp[:120], product_id, delta, now_iso()),
    )


def recent_history(conn, days: int = 30) -> list:
    """Дневная агрегация средней цены для графика индекса."""
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    rows = conn.execute(
        "SELECT substr(ph.at,1,10) d, AVG(ph.price) avg_price, COUNT(*) n"
        " FROM price_history ph WHERE ph.at >= ? GROUP BY d ORDER BY d",
        (since,),
    ).fetchall()
    return [{"date": r["d"], "avg": round(r["avg_price"] or 0), "n": r["n"]} for r in rows]
