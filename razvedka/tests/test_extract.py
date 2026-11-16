# -*- coding: utf-8 -*-
"""Тесты извлечения позиций и цен из HTML.

Часть кейсов — на сохранённых реальных страницах (tests/samples), часть —
синтетическая разметка на пограничные случаи.
Запуск: python3 -m unittest discover -s tests -v
"""
import gzip
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.extract import (  # noqa: E402
    CATS, classify, detect_b2b, detect_region, detect_size, extract_products,
    clean_product_url, page_category_hint, page_region, parse_price,
    plausible_price, plain_price,
)

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")


def sample(name: str) -> str:
    with gzip.open(os.path.join(SAMPLES, name), "rt", encoding="utf-8", errors="replace") as f:
        return f.read()


class TestParsePrice(unittest.TestCase):
    def test_currency_variants(self):
        self.assertEqual(parse_price("58 900 руб."), 58900)
        self.assertEqual(parse_price("от 12 300 ₽"), 12300)
        self.assertEqual(parse_price("17000 руб"), 17000)
        self.assertEqual(parse_price("21\xa0300 руб."), 21300)  # неразрывный пробел
        self.assertEqual(parse_price("12 500 руб./шт."), 12500)
        self.assertEqual(parse_price("59 900,50 руб."), 59900.5)

    def test_plain_numbers_without_currency(self):
        # сайты вроде Двербург отдают цену без «₽» и «руб.»
        self.assertEqual(plain_price("165 000"), 165000)
        self.assertEqual(plain_price("16 700"), 16700)
        self.assertEqual(plain_price("21990"), 21990)

    def test_rejects_sizes_dates_and_noise(self):
        for junk in ("2000х810", "2100 × 900", "50 мм", "2026", "2026 г.", "Хит", ""):
            with self.subTest(junk=junk):
                self.assertIsNone(plain_price(junk))

    def test_year_is_not_a_price(self):
        # «2026» в карточке — это год, а не цена
        self.assertIsNone(plain_price("2026"))
        self.assertIsNone(plain_price("1998"))

    def test_price_out_of_range(self):
        # цены ниже 1 000 ₽ парсер не считает ценой двери
        self.assertIsNone(parse_price("150 ₽"))
        self.assertIsNone(plain_price("12"))
        self.assertFalse(plausible_price(300))
        self.assertTrue(plausible_price(24900))


class TestClassify(unittest.TestCase):
    def test_categories(self):
        cases = {
            "Подъездная дверь с домофоном": 0,
            "Входная дверь в подъезд МКД": 0,
            "Тамбурная дверь ТАД-1270": 0,
            "Техническая дверь МТД-1251": 1,
            "Люк металлический 600×600": 2,
            "Люк-лаз утеплённый": 2,
            "Ворота распашные с калиткой": 3,
            "Ограждение входной группы": 3,
            "Дверь противопожарная EI60": 4,
            "Дверь противопожарная EI30 двустворчатая": 4,
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(classify(name), expected, name)

    def test_unknown_returns_minus_one(self):
        self.assertEqual(classify("Плинтус ПВХ 2,5 м"), -1)
        self.assertEqual(classify("Замок врезной"), -1)

    def test_priority_luk_over_fire(self):
        # люк противопожарный — это люк, а не «противопожарная дверь»
        self.assertEqual(classify("Люк противопожарный EI60"), 2)


class TestSizeAndTags(unittest.TestCase):
    def test_size_detection(self):
        self.assertEqual(detect_size("Дверь 2100х900"), "2100 × 900")
        self.assertEqual(detect_size("Дверь 2000*810"), "2000 × 810")
        self.assertEqual(detect_size("Дверь 900х2100"), "2100 × 900")  # порядок нормализуется
        self.assertEqual(detect_size("Дверь"), "")

    def test_b2b_tags(self):
        tags = detect_b2b("Подъездная дверь для УК и ТСЖ, оптом", "https://x.ru/mkd")
        self.assertIn("УК", tags)
        self.assertIn("ТСЖ", tags)
        self.assertIn("оптом", tags)
        self.assertEqual(detect_b2b("Дверь в квартиру"), [])

    def test_region_detection(self):
        self.assertEqual(detect_region("Доставка по Санкт-Петербургу"), "СПб")
        self.assertEqual(detect_region("Работаем в Калининграде"), "Калининград")
        self.assertEqual(detect_region("Мурманск, ул. Ленина"), "Мурманск")
        # Ленинградская область должна побеждать «Петербург», если указана явно
        self.assertEqual(detect_region("Ленинградская область, Выборг"), "Ленинградская обл.")
        self.assertEqual(detect_region("Просто текст без региона"), "")


class TestRealPages(unittest.TestCase):
    """Проверки на сохранённых страницах: парсер не должен деградировать молча."""

    def test_dozor_microdata(self):
        items = extract_products(sample("dozor_microdata.html.gz"),
                                 "https://dozor-dveri.ru/catalog/vhodnye-dveri-v-podezd/")
        self.assertGreaterEqual(len(items), 8, f"позиций: {len(items)}")
        self.assertTrue(all(i.price > 1000 for i in items))
        self.assertTrue(all(i.cat >= 0 for i in items))
        names = " ".join(i.name for i in items)
        self.assertIn("подъезд", names.lower())
        # артикул из названия не должен попадать в имя как мусор
        self.assertFalse(any(i.name.startswith("Отделка") for i in items))

    def test_smk24_data_attributes(self):
        items = extract_products(sample("smk24_dataattrs.html.gz"),
                                 "https://www.smk24.ru/shop/dveri-podezdnye-metallicheskie/")
        self.assertGreaterEqual(len(items), 25)
        methods = {i.method for i in items}
        self.assertIn("data-attr", methods)
        self.assertTrue(all(i.price > 1000 for i in items))

    def test_dverburg_prices_without_currency(self):
        items = extract_products(sample("dverburg_nocurrency.html.gz"),
                                 "https://www.dverburg.ru/vhodnye-dveri/podezd/")
        self.assertGreaterEqual(len(items), 30, f"позиций: {len(items)}")
        self.assertTrue(any(i.name.startswith("Входная дверь в подъезд") for i in items))
        self.assertTrue(all(1000 <= i.price <= 3_000_000 for i in items))

    def test_mosdveri_dedupe(self):
        items = extract_products(sample("mosdveri_microdata.html.gz"),
                                 "https://spb.mosdveri.ru/podezdnye_dveri/")
        self.assertGreaterEqual(len(items), 50)
        names = [i.name.lower() for i in items]
        self.assertEqual(len(names), len(set(names)), "дубли позиций не отфильтрованы")

    def test_page_region_from_real_page(self):
        self.assertEqual(
            page_region(sample("mosdveri_microdata.html.gz")), "СПб"
        )

    def test_page_category_hint(self):
        html = "<html><body><h1>Металлические двери в подъезд</h1></body></html>"
        self.assertEqual(page_category_hint(html, "https://x.ru/catalog/"), 0)


# extract_products игнорирует страницы короче 200 символов (заглушки, редиректы)
MINI_PAGE_PREFIX = ("<html><head><title>Каталог подъездных дверей</title></head><body>"
                    '<div class="breadcrumbs">Главная / Каталог / Двери в подъезд</div>')


class TestEdgeCases(unittest.TestCase):
    def test_empty_and_short_html(self):
        self.assertEqual(extract_products("", "https://x.ru"), [])
        self.assertEqual(extract_products("<html></html>", "https://x.ru"), [])

    def test_microdata_without_price_is_dropped(self):
        html = """<html><body>
        <div itemscope itemtype="https://schema.org/Product">
          <span itemprop="name">Подъездная дверь без цены</span>
        </div></body></html>"""
        self.assertEqual(extract_products(html, "https://x.ru/catalog"), [])

    def test_itemprop_name_is_meta_label_not_product(self):
        # у Дозора itemprop=name висит на метке характеристики — её нельзя брать как название
        html = """<html><body>
        <div itemscope itemtype="https://schema.org/Product">
          <ul><li itemprop="additionalProperty" itemscope>
            <meta content="Отделка двери" itemprop="name"/><span itemprop="value">Нитроэмаль</span>
          </li></ul>
          <a class="product_name" href="/d-1/">Входная дверь в подъезд Д-1</a>
          <div class="price">от 11 800 руб.</div>
        </div></body></html>"""
        items = extract_products(html, "https://x.ru/catalog")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].name, "Входная дверь в подъезд Д-1")
        self.assertEqual(items[0].price, 11800)

    def test_price_split_across_nodes(self):
        html = """<html><body>
        <div itemscope itemtype="https://schema.org/Product">
          <a href="/d-2/">Тамбурная дверь Т-2</a>
          <div class="current">от <span class="number">13 900</span> руб.</div>
        </div></body></html>"""
        items = extract_products(html, "https://x.ru/catalog")
        self.assertEqual([i.price for i in items], [13900])

    def test_old_price_is_not_used_as_current(self):
        html = """<html><body>
        <div class="card" itemscope itemtype="https://schema.org/Product">
          <a href="/d-3/">Подъездная дверь Д-3</a>
          <span class="old-price">21 300 руб.</span>
          <span class="price">19 700 руб.</span>
        </div></body></html>"""
        items = extract_products(html, "https://x.ru/catalog")
        self.assertEqual([i.price for i in items], [19700])

    def test_services_are_filtered_out(self):
        html = """<html><body>
        <div class="card"><a href="/s1/">Установка двери в подъезд</a><span class="price">2 500 руб.</span></div>
        <div class="card"><a href="/s2/">Доставка дверей МКД</a><span class="price">1 000 руб.</span></div>
        <div class="card"><a href="/d-4/">Подъездная дверь Д-4</a><span class="price">25 000 руб.</span></div>
        </body></html>"""
        items = extract_products(html, "https://x.ru/catalog")
        self.assertEqual([i.name for i in items], ["Подъездная дверь Д-4"])

    def test_heuristic_without_any_markup(self):
        html = MINI_PAGE_PREFIX + """
        <div class="row"><div class="col">
          <a href="/p/1">Металлическая дверь в подъезд М-1</a>
          <div class="cost">32 900 р.</div>
        </div></div></body></html>"""
        items = extract_products(html, "https://x.ru/catalog")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].method, "heuristic")
        self.assertEqual(items[0].price, 32900)

    def test_image_link_is_replaced_with_catalog_url(self):
        # ссылка-галерея на .jpg не должна становиться ссылкой на товар
        self.assertEqual(clean_product_url("https://x.ru/pics/dver.jpg", "https://x.ru/catalog/"),
                         "https://x.ru/catalog/")
        self.assertEqual(clean_product_url("https://x.ru/pics/dver.WEBP?v=2", "https://x.ru/catalog/"),
                         "https://x.ru/catalog/")
        self.assertEqual(clean_product_url("", "https://x.ru/catalog/"), "https://x.ru/catalog/")
        self.assertEqual(clean_product_url("https://x.ru/tovar/d-1/", "https://x.ru/catalog/"),
                         "https://x.ru/tovar/d-1/")

    def test_dozor_portfolio_card_points_to_catalog(self):
        items = extract_products(sample("dozor_microdata.html.gz"),
                                 "https://dozor-dveri.ru/catalog/vhodnye-dveri-v-podezd/")
        self.assertFalse(any("wp-content" in i.url for i in items))

    def test_categories_cover_result(self):
        items = extract_products(sample("dozor_microdata.html.gz"),
                                 "https://dozor-dveri.ru/catalog/vhodnye-dveri-v-podezd/")
        for i in items:
            self.assertIn(i.cat, range(len(CATS)))
        # страница про подъездные двери: большинство позиций — категория 0
        share = sum(1 for i in items if i.cat == 0) / len(items)
        self.assertGreaterEqual(share, 0.8, f"доля категории 0: {share:.0%}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
