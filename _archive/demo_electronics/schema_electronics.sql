-- ============================================================
-- SpyScope MVP — схема БД демо-версии (SQLite 3)
-- Проектирована по «боевым» принципам, чтобы генератор demo
-- можно было заменить парсером DataForSEO без переписывания SQL:
--
--   1) Сырьевые метрики хранятся датовыми срезами (snapshot_date)
--      — как MergeTree в ClickHouse: INSERT-only, без UPDATE.
--   2) Каждая строка имеет crawl_source и fetched_at — видно,
--      откуда и когда взяты данные (demo-generator | dataforseo | wordstat).
--   3) Предрассчитанные роллапы (domain_daily) — как SummingMergeTree /
--      материализованное представление: дашборд читает агрегаты,
--      а не сканирует факты.
--   4) Все джойны по индексированным колонкам, никаких NOT IN по
--      подзапросу с NULL (классический баг) — только NOT EXISTS / LEFT JOIN.
--
-- Продакшен-миграция: ClickHouse
--   CREATE TABLE domain_keyword_stats (...) ENGINE = MergeTree
--   PARTITION BY toYYYYMM(snapshot_date)
--   ORDER BY (domain_id, keyword_id, engine, snapshot_date);
--   CREATE MATERIALIZED VIEW ... TO domain_daily_mv AS SELECT ... GROUP BY ...
-- ============================================================

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS domain_daily;
DROP TABLE IF EXISTS ads;
DROP TABLE IF EXISTS domain_keyword_stats;
DROP TABLE IF EXISTS keywords;
DROP TABLE IF EXISTS domains;

-- ---------- Справочник доменов (конкурентов) ----------
CREATE TABLE domains (
    id            INTEGER PRIMARY KEY,
    domain        TEXT NOT NULL UNIQUE,
    title         TEXT NOT NULL,
    niche         TEXT NOT NULL DEFAULT 'электроника и бытовая техника',
    region        TEXT NOT NULL DEFAULT 'Россия (Москва)',
    -- базовая «сила» домена 0..1: множитель вероятности попадания в топ и глубины позиций.
    -- В проде это поле не нужно: сила выводится из фактической выдачи.
    seo_strength_start REAL NOT NULL DEFAULT 0.6,
    seo_strength_end   REAL NOT NULL DEFAULT 0.6,
    ppc_affinity       REAL NOT NULL DEFAULT 0.5,   -- интенсивность закупки рекламы 0..1
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ---------- Семантика (Wordstat-ядро) ----------
CREATE TABLE keywords (
    id             INTEGER PRIMARY KEY,
    phrase         TEXT NOT NULL UNIQUE,
    wordstat_count INTEGER NOT NULL CHECK (wordstat_count >= 0),  -- частотность, показов/мес
    cpc            REAL NOT NULL CHECK (cpc >= 0),                 -- средняя цена клика в Директе, ₽
    competition    REAL NOT NULL DEFAULT 0.5 CHECK (competition BETWEEN 0 AND 1),
    intent         TEXT NOT NULL CHECK (intent IN ('buy','info','nav')),
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_keywords_intent     ON keywords(intent);
CREATE INDEX idx_keywords_wordstat   ON keywords(wordstat_count DESC);
-- Для ClickHouse: ORDER BY (phrase) + проекция по intent для gap-анализа.

-- ---------- Факты: позиции домена по запросу (срезы по дням) ----------
CREATE TABLE domain_keyword_stats (
    id            INTEGER PRIMARY KEY,
    snapshot_date TEXT NOT NULL,          -- 'YYYY-MM-DD' — дата среза выдачи
    domain_id     INTEGER NOT NULL REFERENCES domains(id) ON DELETE CASCADE,
    keyword_id    INTEGER NOT NULL REFERENCES keywords(id) ON DELETE CASCADE,
    engine        TEXT NOT NULL CHECK (engine IN ('yandex','google')),
    position      INTEGER CHECK (position BETWEEN 1 AND 100),  -- NULL = вне топ-100
    url           TEXT,
    crawl_source  TEXT NOT NULL DEFAULT 'demo-generator',      -- provenance: демо | парсер
    fetched_at    TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (snapshot_date, domain_id, keyword_id, engine)
);
CREATE INDEX idx_dks_domain_date   ON domain_keyword_stats(domain_id, snapshot_date);
CREATE INDEX idx_dks_keyword_date  ON domain_keyword_stats(keyword_id, snapshot_date);
CREATE INDEX idx_dks_date          ON domain_keyword_stats(snapshot_date);
CREATE INDEX idx_dks_domain_kw     ON domain_keyword_stats(domain_id, keyword_id);
CREATE INDEX idx_dks_position      ON domain_keyword_stats(position);

-- ---------- Факты: рекламные объявления (срезы по дням) ----------
CREATE TABLE ads (
    id                  INTEGER PRIMARY KEY,
    snapshot_date       TEXT NOT NULL,
    domain_id           INTEGER NOT NULL REFERENCES domains(id) ON DELETE CASCADE,
    keyword_id          INTEGER NOT NULL REFERENCES keywords(id) ON DELETE CASCADE,
    engine              TEXT NOT NULL CHECK (engine IN ('yandex','google')),
    ad_title            TEXT NOT NULL,
    ad_text             TEXT NOT NULL,
    display_url         TEXT,
    ad_position         INTEGER CHECK (ad_position IN (1,2,3,4,5)),  -- спецразмещение / премиум
    est_cpc             REAL NOT NULL,        -- оценка цены клика, ₽
    est_clicks_day      REAL NOT NULL,        -- оценка кликов/день = wordstat/30 × ad_CTR(позиция)
    est_daily_budget    REAL NOT NULL,        -- est_cpc × est_clicks_day
    crawl_source        TEXT NOT NULL DEFAULT 'demo-generator',
    fetched_at          TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (snapshot_date, domain_id, keyword_id, engine, ad_title)
);
CREATE INDEX idx_ads_domain_date ON ads(domain_id, snapshot_date);
CREATE INDEX idx_ads_keyword     ON ads(keyword_id);

-- ---------- Роллап: агрегаты по домену на каждый день ----------
-- (аналог материализованного представления; пересчитывается ETL-шагом)
CREATE TABLE domain_daily (
    snapshot_date      TEXT NOT NULL,
    domain_id          INTEGER NOT NULL REFERENCES domains(id) ON DELETE CASCADE,
    engine             TEXT NOT NULL,
    keywords_in_top10  INTEGER NOT NULL,
    keywords_in_top50  INTEGER NOT NULL,
    keywords_in_top100 INTEGER NOT NULL,
    visibility         REAL NOT NULL,      -- Σ wordstat × CTR(pos) / Σ wordstat × 0.35, ×100
    est_organic_traffic INTEGER NOT NULL,  -- визитов/день по органике
    est_ad_spend       REAL NOT NULL,      -- ₽/день по рекламе
    PRIMARY KEY (snapshot_date, domain_id, engine)
);
