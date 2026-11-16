-- ============================================================
-- SpyScope MVP (fire-prom.ru) — схема БД демо-версии (SQLite 3)
-- Ниша: пожарная безопасность, B2B, Санкт-Петербург и Ленобласть.
-- Те же принципы, что и в общей версии (см. README.md):
--   1) Факты — дневные срезы (snapshot_date), INSERT-only.
--   2) provenance: crawl_source + fetched_at на каждой строке.
--   3) Предрассчитанный роллап domain_daily (аналог матвью).
--   4) NOT EXISTS вместо NOT IN.
-- Региональное измерение (region) — срезы выдачи:
--   'spb'  — Санкт-Петербург (Яндекс: Санкт-Петербург, 2)
--   'lo'   — Ленинградская область
--   'szfo' — весь Северо-Западный ФО (укрупнённый срез)
-- ============================================================

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS domain_daily;
DROP TABLE IF EXISTS ads;
DROP TABLE IF EXISTS domain_keyword_stats;
DROP TABLE IF EXISTS keywords;
DROP TABLE IF EXISTS domains;

-- ---------- Домены (клиент + конкуренты) ----------
CREATE TABLE domains (
    id            INTEGER PRIMARY KEY,
    domain        TEXT NOT NULL UNIQUE,
    title         TEXT NOT NULL,
    niche         TEXT NOT NULL DEFAULT 'пожарная безопасность (B2B)',
    region        TEXT NOT NULL DEFAULT 'Санкт-Петербург и Ленобласть',
    -- базовая «сила выдачи» 0..1 на начало/конец окна (для тренда-взлёта)
    seo_strength_start REAL NOT NULL DEFAULT 0.6,
    seo_strength_end   REAL NOT NULL DEFAULT 0.6,
    ppc_affinity       REAL NOT NULL DEFAULT 0.5,   -- интенсивность закупки Директа 0..1
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ---------- Семантика (нишевое ядро, СПб) ----------
-- wordstat_count — частотность по СПб (базовый срез); для лo/szfo
-- применяются региональные множители (см. seed.py и README.md).
CREATE TABLE keywords (
    id             INTEGER PRIMARY KEY,
    phrase         TEXT NOT NULL UNIQUE,
    wordstat_count INTEGER NOT NULL CHECK (wordstat_count >= 0),
    cpc            REAL NOT NULL CHECK (cpc >= 0),                 -- CPC в Директе, ₽
    competition    REAL NOT NULL DEFAULT 0.5 CHECK (competition BETWEEN 0 AND 1),
    intent         TEXT NOT NULL CHECK (intent IN ('buy','info','nav')),
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_keywords_intent   ON keywords(intent);
CREATE INDEX idx_keywords_wordstat ON keywords(wordstat_count DESC);

-- ---------- Факты: позиции домена по запросу (регион × день) ----------
CREATE TABLE domain_keyword_stats (
    id            INTEGER PRIMARY KEY,
    snapshot_date TEXT NOT NULL,
    domain_id     INTEGER NOT NULL REFERENCES domains(id) ON DELETE CASCADE,
    keyword_id    INTEGER NOT NULL REFERENCES keywords(id) ON DELETE CASCADE,
    engine        TEXT NOT NULL CHECK (engine IN ('yandex','google')),
    region        TEXT NOT NULL CHECK (region IN ('spb','lo','szfo')),
    position      INTEGER CHECK (position BETWEEN 1 AND 100),
    url           TEXT,
    crawl_source  TEXT NOT NULL DEFAULT 'demo-generator',
    fetched_at    TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (snapshot_date, domain_id, keyword_id, engine, region)
);
CREATE INDEX idx_dks_domain_date   ON domain_keyword_stats(domain_id, snapshot_date, region);
CREATE INDEX idx_dks_keyword_date  ON domain_keyword_stats(keyword_id, snapshot_date, region);
CREATE INDEX idx_dks_date          ON domain_keyword_stats(snapshot_date);
CREATE INDEX idx_dks_domain_kw     ON domain_keyword_stats(domain_id, keyword_id, region);
CREATE INDEX idx_dks_position      ON domain_keyword_stats(position);
CREATE INDEX idx_dks_region        ON domain_keyword_stats(region);

-- ---------- Факты: рекламные объявления (срез на дату) ----------
CREATE TABLE ads (
    id                  INTEGER PRIMARY KEY,
    snapshot_date       TEXT NOT NULL,
    domain_id           INTEGER NOT NULL REFERENCES domains(id) ON DELETE CASCADE,
    keyword_id          INTEGER NOT NULL REFERENCES keywords(id) ON DELETE CASCADE,
    engine              TEXT NOT NULL CHECK (engine IN ('yandex','google')),
    region              TEXT NOT NULL CHECK (region IN ('spb','lo','szfo')),
    ad_title            TEXT NOT NULL,
    ad_text             TEXT NOT NULL,
    display_url         TEXT,                -- посадочная страница (услуга/каталог)
    ad_position         INTEGER CHECK (ad_position IN (1,2,3,4,5)),
    est_cpc             REAL NOT NULL,
    est_clicks_day      REAL NOT NULL,
    est_daily_budget    REAL NOT NULL,
    crawl_source        TEXT NOT NULL DEFAULT 'demo-generator',
    fetched_at          TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (snapshot_date, domain_id, keyword_id, engine, region, ad_title)
);
CREATE INDEX idx_ads_domain_date ON ads(domain_id, snapshot_date, region);
CREATE INDEX idx_ads_keyword     ON ads(keyword_id);

-- ---------- Роллап: агрегаты по домену × двигатель × регион × день ----------
CREATE TABLE domain_daily (
    snapshot_date      TEXT NOT NULL,
    domain_id          INTEGER NOT NULL REFERENCES domains(id) ON DELETE CASCADE,
    engine             TEXT NOT NULL,
    region             TEXT NOT NULL,
    keywords_in_top10  INTEGER NOT NULL,
    keywords_in_top50  INTEGER NOT NULL,
    keywords_in_top100 INTEGER NOT NULL,
    visibility         REAL NOT NULL,
    est_organic_traffic INTEGER NOT NULL,    -- визитов/день (Wordstat × CTR(pos))
    est_ad_spend       REAL NOT NULL,        -- ₽/день по рекламе
    PRIMARY KEY (snapshot_date, domain_id, engine, region)
);
