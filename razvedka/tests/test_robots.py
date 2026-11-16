# -*- coding: utf-8 -*-
"""Тесты разбора robots.txt (RFC 9309) без сетевых запросов."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.fetch import Robots, parse_robots  # noqa: E402


def robots_from(text: str) -> Robots:
    return Robots(origin="https://x.ru", raw=text, groups=parse_robots(text), fetched=True)


class TestParseGroups(unittest.TestCase):
    def test_multiple_user_agent_groups(self):
        txt = """User-agent: Googlebot
Disallow: /private/

User-agent: *
Disallow: /catalog/

User-agent: FayerpromRazvedka
Allow: /catalog/
Disallow: /catalog/private/
"""
        groups = parse_robots(txt)
        self.assertEqual(len(groups), 3)
        self.assertEqual(groups[2]["agents"], ["fayerpromrazvedka"])
        self.assertEqual(len(groups[2]["rules"]), 2)

    def test_multiple_agents_in_one_group(self):
        txt = "User-agent: A\nUser-agent: B\nDisallow: /x\n"
        groups = parse_robots(txt)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["agents"], ["a", "b"])

    def test_comments_and_empty_lines_ignored(self):
        txt = "# комментарий\n\nUser-agent: *\nDisallow: /secret  # внутри строки\n"
        groups = parse_robots(txt)
        self.assertEqual(groups[0]["rules"], [{"type": "disallow", "path": "/secret"}])

    def test_crawl_delay(self):
        txt = "User-agent: *\nCrawl-delay: 2.5\nDisallow:\n"
        self.assertEqual(parse_robots(txt)[0]["crawl_delay"], 2.5)


class TestAllowLogic(unittest.TestCase):
    def test_missing_file_allows_all(self):
        r = Robots(origin="https://x.ru", fetched=False)
        self.assertTrue(r.allows("https://x.ru/catalog/dveri/"))

    def test_empty_disallow_allows_all(self):
        r = robots_from("User-agent: *\nDisallow:\n")
        self.assertTrue(r.allows("https://x.ru/anything"))

    def test_disallow_all(self):
        r = robots_from("User-agent: *\nDisallow: /\n")
        self.assertFalse(r.allows("https://x.ru/catalog/"))

    def test_specific_group_wins_over_wildcard(self):
        txt = """User-agent: *
Disallow: /

User-agent: FayerpromRazvedka
Disallow: /private/
"""
        r = robots_from(txt)
        self.assertTrue(r.allows("https://x.ru/catalog/dveri/"))
        self.assertFalse(r.allows("https://x.ru/private/x"))

    def test_longest_match_wins(self):
        txt = """User-agent: *
Disallow: /catalog/
Allow: /catalog/podezd/
"""
        r = robots_from(txt)
        self.assertFalse(r.allows("https://x.ru/catalog/tovary/"))
        self.assertTrue(r.allows("https://x.ru/catalog/podezd/dveri/"))

    def test_allow_wins_tie(self):
        txt = "User-agent: *\nDisallow: /catalog\nAllow: /catalog\n"
        r = robots_from(txt)
        self.assertTrue(r.allows("https://x.ru/catalog"))

    def test_wildcard_suffix(self):
        txt = "User-agent: *\nDisallow: /*?\n"
        r = robots_from(txt)
        self.assertFalse(r.allows("https://x.ru/catalog?page=2"))
        self.assertTrue(r.allows("https://x.ru/catalog/page2/"))

    def test_end_anchor(self):
        txt = "User-agent: *\nDisallow: /*.pdf$\n"
        r = robots_from(txt)
        self.assertFalse(r.allows("https://x.ru/price.pdf"))
        self.assertTrue(r.allows("https://x.ru/price.pdf?x=1"))

    def test_query_string_is_part_of_path(self):
        txt = "User-agent: *\nDisallow: /*?sort=\n"
        r = robots_from(txt)
        self.assertFalse(r.allows("https://x.ru/catalog?sort=price"))
        self.assertTrue(r.allows("https://x.ru/catalog"))

    def test_rules_for_other_agent_are_ignored(self):
        txt = "User-agent: Googlebot\nDisallow: /\n"
        r = robots_from(txt)
        self.assertTrue(r.allows("https://x.ru/catalog/"))

    def test_real_example_mosdveri(self):
        """Правила, реально отдаваемые spb.mosdveri.ru (сохранён фрагмент)."""
        txt = """User-agent: *
Disallow: *?*
Disallow: /*?page=
Disallow: /privacy-policy/
Allow: *.jpg
"""
        r = robots_from(txt)
        self.assertTrue(r.allows("https://spb.mosdveri.ru/podezdnye_dveri/"))
        self.assertFalse(r.allows("https://spb.mosdveri.ru/podezdnye_dveri/?page=2"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
