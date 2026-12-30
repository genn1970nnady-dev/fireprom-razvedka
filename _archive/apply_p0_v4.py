#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys
from pathlib import Path

ROOT = Path.cwd()
if not (ROOT / "core").exists():
    sys.exit("Run from ~/fireprom_combine/razvedka")

def patch(rel, old, new, name, count=1):
    p = ROOT / rel
    src = p.read_text(encoding="utf-8")
    if new in src and old not in src:
        print(f"[skip] {name}"); return True
    n = src.count(old)
    if n != count:
        print(f"[FAIL] {name}: expected {count}, found {n}")
        return False
    p.write_text(src.replace(old, new, count), encoding="utf-8")
    print(f"[ok]   {name}")
    return True

OK = True

OK &= patch("core/api.py",
r'''    rows = []
    for i in items[:400]:''',
r'''    def _esc_cell(v):
        return _esc_html(str(v), quote=True)

    rows = []
    for i in items[:400]:''',
  "build_report: helper _esc_cell")

OK &= patch("core/api.py",
r'''            cells = [i["comp"], i["name"], money(i["price"]), i["our_sku"] or "—", money(i["our_price"]), fmt_delta(i["delta"])]''',
r'''            cells = [_esc_cell(i["comp"]), _esc_cell(i["name"]), money(i["price"]),
                     _esc_cell(i["our_sku"] or "—"), money(i["our_price"]), fmt_delta(i["delta"])]''',
  "build_report: dumping — escape comp/name/sku")

OK &= patch("core/api.py",
r'''            cells = [i["comp"], i["name"], ", ".join(i["b2b"]), money(i["price"]), i["our_sku"] or "—", fmt_delta(i["delta"])]''',
r'''            cells = [_esc_cell(i["comp"]), _esc_cell(i["name"]),
                     _esc_cell(", ".join(i["b2b"])), money(i["price"]),
                     _esc_cell(i["our_sku"] or "—"), fmt_delta(i["delta"])]''',
  "build_report: b2b — escape comp/name/b2b/sku")

OK &= patch("core/api.py",
r'''            cells = [i["cat_name"], i["comp"], i["name"], money(i["price"]), i["our_sku"] or "—", money(i["our_price"]), fmt_delta(i["delta"])]''',
r'''            cells = [_esc_cell(i["cat_name"]), _esc_cell(i["comp"]), _esc_cell(i["name"]),
                     money(i["price"]), _esc_cell(i["our_sku"] or "—"),
                     money(i["our_price"]), fmt_delta(i["delta"])]''',
  "build_report: prices — escape cat/comp/name/sku")

OK &= patch("core/api.py",
r'''        f"<tr><td>{c['name']}</td><td class='n'>{c['count']}</td>"''',
r'''        f"<tr><td>{_esc_html(str(c['name']), quote=True)}</td><td class='n'>{c['count']}</td>"''',
  "build_report: cat_rows — escape category name")

print()
print("RESULT:", "OK" if OK else "FAILURES")
