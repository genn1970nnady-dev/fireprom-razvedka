# -*- coding: utf-8 -*-
"""Тесты слоя данных: схема, агрегаты, экспорт, отчёты, каскады, планировщик."""
import csv
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import api, db, scheduler  # noqa: E402


class DbTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="razvedka-test-")
        db.DB_PATH = os.path.join(self.tmp, "test.db")
        db._initialized = False
        db.init_db()
        self.conn = db.connect()

    def tearDown(self):
        self.conn.close()
        db._initialized = False

    # helpers -------------------------------------------------------------
    def add_source(self, name="Тест-Конкурент", url="https://test.ru/catalog/", **kw):
        cur = self.conn.execute(
            "INSERT INTO sources (name,url,region,cat,freq,status,created_at,last_scan)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (name, url, kw.get("region", "СПб"), kw.get("cat", 0),
             kw.get("freq", "Каждый день"), kw.get("status", "ok"),
             db.now_iso(), kw.get("last_scan", db.now_iso())),
        )
        self.conn.commit()
        return cur.lastrowid

    def add_product(self, source_id, name, price, our_price=52_500, cat=0, b2b=None, watch=0, kind="typical"):
        cur = self.conn.execute(
            "INSERT INTO products (source_id,name,url,cat,size,price,our_price,our_sku,our_name,"
            "match_score,match_kind,match_seg,b2b,first_seen,last_seen,updated_at,watch,active)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
            (source_id, name, "https://test.ru/p/1", cat, "2100 × 900", price, our_price,
             "ФП-ПД 02", "Подъездная дверь ПД-2", 0.6, kind, "стандарт",
             json.dumps(b2b or [], ensure_ascii=False), db.now_iso(), db.now_iso(), db.now_iso(), watch),
        )
        self.conn.execute(
            "INSERT INTO price_history (product_id,price,at) VALUES (?,?,?)",
            (cur.lastrowid, price, db.now_iso()),
        )
        self.conn.commit()
        return cur.lastrowid


class TestSchemaAndSeed(DbTestCase):
    def test_sources_and_nomenclature_seeded(self):
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM sources").fetchone()["c"], 6)
        prices = db.our_prices(self.conn)
        self.assertEqual(len(prices), 15)
        self.assertTrue(all(p.get("segment") for p in prices), "у позиций должен быть сегмент")

    def test_migration_adds_missing_columns(self):
        self.conn.execute("ALTER TABLE sources DROP COLUMN b2b")
        self.conn.commit()
        db._initialized = False
        db.init_db()
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(sources)")}
        self.assertIn("b2b", cols)

    def test_wal_enabled(self):
        mode = self.conn.execute("PRAGMA journal_mode").fetchone()[0]
        self.assertEqual(str(mode).lower(), "wal")


class TestOverview(DbTestCase):
    def setUp(self):
        super().setUp()
        self.conn.execute("DELETE FROM sources")
        self.conn.commit()
        self.s1 = self.add_source("Дешёвый", "https://a.ru/catalog/")
        self.s2 = self.add_source("Дорогой", "https://b.ru/catalog/")
        self.add_product(self.s1, "Дверь в подъезд А", 30_000, our_price=52_500, b2b=["МКД"])
        self.add_product(self.s1, "Дверь в подъезд Б", 40_000, our_price=52_500)
        self.add_product(self.s2, "Дверь в подъезд В", 70_000, our_price=52_500, b2b=["оптом"])

    def test_kpi_counts(self):
        ov = api.overview_payload(self.conn)
        k = ov["kpi"]
        self.assertEqual(k["positions"], 3)
        self.assertEqual(k["matched"], 3)
        self.assertEqual(k["risk"], 2)          # 30 000 и 40 000 ниже 52 500
        self.assertEqual(k["b2b"], 2)
        self.assertEqual(k["sources"], 2)

    def test_market_index_is_median_ratio(self):
        ov = api.overview_payload(self.conn)
        # медиана отношений: 30/52,5=57, 40/52,5=76, 70/52,5=133 → 76
        self.assertEqual(ov["kpi"]["index"], 76)

    def test_categories_use_median(self):
        ov = api.overview_payload(self.conn)
        cat0 = next(c for c in ov["categories"] if c["cat"] == 0)
        self.assertEqual(cat0["count"], 3)
        self.assertEqual(cat0["avg_market"], 40_000)

    def test_diff_lists_split_by_sign(self):
        ov = api.overview_payload(self.conn)
        self.assertTrue(all(p["delta"] < 0 for p in ov["diff"]["below"]))
        self.assertTrue(all(p["delta"] > 0 for p in ov["diff"]["above"]))
        self.assertEqual(len(ov["diff"]["below"]), 2)
        self.assertEqual(len(ov["diff"]["above"]), 1)

    def test_competitors_aggregate(self):
        ov = api.overview_payload(self.conn)
        cheap = next(c for c in ov["competitors"] if c["name"] == "Дешёвый")
        self.assertEqual(cheap["products"], 2)
        self.assertEqual(cheap["avg_price"], 35_000)  # медиана 30к и 40к

    def test_products_filters_and_sort(self):
        d = api.products_payload(self.conn, sort="price-asc")
        self.assertEqual([i["price"] for i in d["items"]], [30_000, 40_000, 70_000])
        d = api.products_payload(self.conn, q="подъезд", limit=2)
        self.assertEqual(d["total"], 3)
        self.assertEqual(len(d["items"]), 2)
        d = api.products_payload(self.conn, comp=str(self.s2))
        self.assertEqual(d["total"], 1)
        d = api.products_payload(self.conn, watch=True)
        self.assertEqual(d["total"], 0)

    def test_empty_base_does_not_crash(self):
        self.conn.execute("DELETE FROM products")
        self.conn.commit()
        ov = api.overview_payload(self.conn)
        self.assertIsNone(ov["kpi"]["index"])
        self.assertEqual(ov["kpi"]["positions"], 0)
        self.assertEqual(ov["diff"]["below"], [])


class TestExport(DbTestCase):
    def setUp(self):
        super().setUp()
        self.conn.execute("DELETE FROM sources")
        self.conn.commit()
        s = self.add_source()
        self.add_product(s, "Подъездная дверь; с точкой с запятой", 30_000)

    def test_csv_has_bom_and_semicolons(self):
        text = api.products_csv(self.conn)
        self.assertTrue(text.startswith("\ufeff"))
        rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=";"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][0], "Конкурент")
        self.assertIn("Подъездная дверь; с точкой с запятой", rows[1][2])

    def test_report_html_and_csv(self):
        rep = api.build_report(self.conn, "prices", "Последние 7 дней", "HTML")
        html = api.report_html(self.conn, rep["id"])
        self.assertIn("<html", html)
        self.assertIn("Подъездная дверь", html)
        self.assertIn("ФАЙЕРПРОМ", html)

        rep_csv = api.build_report(self.conn, "dumping", "Квартал", "CSV")
        body, ctype, ext = api.report_file(self.conn, rep_csv["id"])
        self.assertEqual((ctype, ext), ("text/csv; charset=utf-8", "csv"))
        self.assertIn(";", body)

        self.assertEqual(api.reports_payload(self.conn)[0]["fmt"], "CSV")

    def test_report_kinds_limit_rows(self):
        s = self.add_source("Второй", "https://c.ru/")
        self.add_product(s, "Дверь дорогая", 90_000)
        self.add_product(s, "Дверь с оптом", 80_000, b2b=["оптом"])
        dumping = api.build_report(self.conn, "dumping", "Период", "HTML")
        self.assertEqual(dumping["count"], 1)  # только 30 000 ₽ ниже 52 500 ₽
        b2b = api.build_report(self.conn, "b2b", "Период", "HTML")
        self.assertEqual(b2b["count"], 1)


class TestCascadeDelete(DbTestCase):
    def test_deleting_source_removes_products_and_history(self):
        s = self.add_source()
        self.add_product(s, "Дверь", 30_000)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM products").fetchone()["c"], 1)
        self.conn.execute("DELETE FROM sources WHERE id=?", (s,))
        self.conn.commit()
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM products").fetchone()["c"], 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM price_history").fetchone()["c"], 0)

    def test_signals_survive_source_deletion(self):
        # сигналы хранят текст и остаются как история, product_id становится «висячим»
        s = self.add_source()
        pid = self.add_product(s, "Дверь", 30_000)
        db.log_signal(self.conn, "price_down", "Тест: Дверь", "30 000 → 28 000 ₽", "Тест", pid, -6.7)
        self.conn.execute("DELETE FROM sources WHERE id=?", (s,))
        self.conn.commit()
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM signals").fetchone()["c"], 1)


class TestScheduler(DbTestCase):
    def _src(self, **kw):
        self.conn.execute("DELETE FROM sources")
        self.conn.commit()
        return self.add_source(**kw)

    def test_due_when_last_scan_is_old(self):
        sid = self._src(freq="Каждый день",
                        last_scan=(datetime.now() - timedelta(hours=25)).strftime("%Y-%m-%d %H:%M:%S"))
        self.assertEqual(scheduler.due_source_ids(self.conn), [sid])

    def test_not_due_when_recent(self):
        self._src(freq="Каждый день",
                  last_scan=(datetime.now() - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S"))
        self.assertEqual(scheduler.due_source_ids(self.conn), [])

    def test_manual_freq_never_due(self):
        self._src(freq="Вручную", last_scan=None)
        self.assertEqual(scheduler.due_source_ids(self.conn), [])
        state = scheduler.state(self.conn)
        self.assertEqual(state["auto_sources"], 0)
        self.assertIsNone(state["sources"][0]["next_run"])

    def test_never_scanned_is_due(self):
        sid = self._src(freq="Раз в неделю", last_scan=None)
        self.assertEqual(scheduler.due_source_ids(self.conn), [sid])

    def test_weekly_not_due_after_day(self):
        self._src(freq="Раз в неделю",
                  last_scan=(datetime.now() - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S"))
        self.assertEqual(scheduler.due_source_ids(self.conn), [])

    def test_state_reports_next_run_and_toggle(self):
        self._src(freq="Каждые 6 часов", last_scan=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        st = scheduler.state(self.conn)
        self.assertTrue(st["enabled"])
        self.assertIsNotNone(st["next_run"])
        scheduler.set_enabled(self.conn, False)
        self.assertFalse(scheduler.state(self.conn)["enabled"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
