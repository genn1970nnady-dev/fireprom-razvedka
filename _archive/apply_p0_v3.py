#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys
from pathlib import Path
ROOT = Path.cwd()
if not (ROOT / "core").exists():
    sys.exit("Run from ~/fireprom_combine/razvedka")

def patch(rel, old, new, name, count=1):
    p = ROOT / rel; src = p.read_text(encoding="utf-8")
    if new in src and old not in src:
        print(f"[skip] {name}"); return True
    n = src.count(old)
    if n != count:
        print(f"[FAIL] {name}: expected {count}, found {n}"); return False
    p.write_text(src.replace(old, new, count), encoding="utf-8")
    print(f"[ok]   {name}"); return True

OK = True

# 1) detect_size — оба вхождения сразу
OK &= patch("core/extract.py",
r'''        if 1500 <= a <= 2600 and 500 <= b <= 2000:
            return f"{a} × {b}"''',
r'''        if 400 <= a <= 2600 and 300 <= b <= 2000:
            return f"{a} × {b}"''',
  "extract: detect_size — люки (×2)", count=2)

# 2) market_index — последняя точка ряда = KPI (для сегодняшнего дня)
OK &= patch("core/api.py",
r'''    series = [{"date": d, "index": round(median(vals) * 100)}
              for d, vals in sorted(by_day.items())]''',
r'''    series = [{"date": d, "index": round(median(vals) * 100)}
              for d, vals in sorted(by_day.items())]
    # Согласование с KPI: за сегодня ряд по price_history неполный
    # (история пишется только при изменении цены), поэтому последнюю
    # точку берём по текущему состоянию products — она равна KPI.
    _today = datetime.now().strftime("%Y-%m-%d")
    if series and series[-1]["date"] == _today:
        series[-1]["index"] = index
    elif not series or series[-1]["date"] != _today:
        series.append({"date": _today, "index": index})''',
  "api: market_index — последняя точка = KPI")

print()
print("RESULT:", "OK" if OK else "FAILURES")
