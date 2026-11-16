# -*- coding: utf-8 -*-
"""Тесты сопоставления позиций конкурентов с номенклатурой ФАЙЕРПРОМ."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.db import OUR_PRICES  # noqa: E402
from core.match import (  # noqa: E402
    SEGMENT_REFS, best_match, match_product, plausible_pair, segment_reference,
    similarity,
)


class TestSimilarity(unittest.TestCase):
    def test_model_code_beats_wording(self):
        self.assertGreater(
            similarity("Входная дверь в подъезд ТБ11", "Подъездная дверь ТБ-11"),
            0.8,
        )

    def test_different_models_are_far(self):
        self.assertLess(similarity("Дверь ТБ11", "Дверь ТБ46"), 0.6)

    def test_empty_and_single_word(self):
        self.assertEqual(similarity("", "Подъездная дверь"), 0.0)
        self.assertIsInstance(similarity("Дверь", "Дверь"), float)
        self.assertGreaterEqual(similarity("Дверь", "Дверь"), 0.0)

    def test_threshold_filters_random_match(self):
        pos, score = best_match({"name": "Люк металлический 600х600", "cat": 2, "size": ""}, OUR_PRICES)
        self.assertIsNotNone(pos)
        self.assertGreaterEqual(score, 0.42)


class TestSegments(unittest.TestCase):
    def test_cheap_door_goes_to_economy_segment(self):
        ref, seg = segment_reference(0, 12_000, OUR_PRICES)
        self.assertEqual(seg, "эконом")
        self.assertEqual(ref["sku"], "ФП-ПД 06")

    def test_mid_door_goes_to_standard(self):
        ref, seg = segment_reference(0, 50_000, OUR_PRICES)
        self.assertEqual(seg, "стандарт")
        self.assertEqual(ref["sku"], "ФП-ПД 02")

    def test_expensive_door_goes_to_premium(self):
        ref, seg = segment_reference(0, 90_000, OUR_PRICES)
        self.assertEqual(seg, "премиум")
        self.assertEqual(ref["sku"], "ФП-ПД 01")

    def test_boundaries_are_inclusive(self):
        self.assertEqual(segment_reference(0, 32_000, OUR_PRICES)[1], "эконом")
        self.assertEqual(segment_reference(0, 32_001, OUR_PRICES)[1], "стандарт")

    def test_unknown_price_defaults_to_middle_segment(self):
        ref, seg = segment_reference(0, None, OUR_PRICES)
        self.assertEqual(seg, "стандарт")

    def test_unknown_category_returns_none(self):
        self.assertEqual(segment_reference(9, 10_000, OUR_PRICES), (None, ""))

    def test_every_category_has_references(self):
        for cat in (0, 1, 2, 3, 4):
            for _limit, sku, _seg in SEGMENT_REFS[cat]:
                self.assertTrue(any(p["sku"] == sku for p in OUR_PRICES), f"{cat}: {sku}")


class TestMatchProduct(unittest.TestCase):
    def test_exact_match_by_model_and_price(self):
        m = match_product({"name": "Ворота распашные с калиткой МК-2", "cat": 3, "size": "", "price": 85_000}, OUR_PRICES)
        self.assertEqual(m["kind"], "exact")
        self.assertEqual(m["sku"], "ФП-МК 02")

    def test_near_model_but_other_price_class_is_demoted(self):
        # «техническая дверь» за 70 000 ₽ — не аналог нашей за 18 400 ₽
        m = match_product({"name": "Техническая дверь МТД-77773", "cat": 1, "size": "", "price": 70_000}, OUR_PRICES)
        self.assertEqual(m["kind"], "typical")
        self.assertEqual(m["sku"], "ФП-ТХ 02")

    def test_generic_name_gets_segment_reference(self):
        m = match_product({"name": "Входная дверь в подъезд МКД", "cat": 0, "size": "", "price": 11_800}, OUR_PRICES)
        self.assertEqual(m["kind"], "typical")
        self.assertEqual(m["sku"], "ФП-ПД 06")
        self.assertEqual(m["seg"], "эконом")

    def test_missing_price_does_not_crash(self):
        m = match_product({"name": "Подъездная дверь", "cat": 0, "size": "", "price": None}, OUR_PRICES)
        self.assertIn(m["kind"], ("typical", "exact"))
        self.assertIsNotNone(m["sku"])

    def test_unknown_category_returns_none_kind(self):
        m = match_product({"name": "Плинтус ПВХ", "cat": -1, "size": "", "price": 500}, OUR_PRICES)
        self.assertEqual(m["kind"], "none")
        self.assertIsNone(m["sku"])

    def test_price_plausibility_bounds(self):
        self.assertTrue(plausible_pair(50_000, 52_500))
        self.assertFalse(plausible_pair(12_000, 52_500))   # ×0,23
        self.assertFalse(plausible_pair(200_000, 52_500))  # ×3,8
        self.assertTrue(plausible_pair(None, 52_500))      # нет данных — не отсекаем

    def test_size_boost(self):
        with_size = match_product(
            {"name": "Дверь ТХ-1", "cat": 1, "size": "2050 × 900", "price": 18_400}, OUR_PRICES
        )
        self.assertEqual(with_size["kind"], "exact")


if __name__ == "__main__":
    unittest.main(verbosity=2)
