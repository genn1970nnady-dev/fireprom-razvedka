#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Экспорт нужных таблиц seo.db в один JSON для офлайн-APK (вариант B)."""
import datetime
import json
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "razvedka" / "data" / "seo.db"
OUT = Path(__file__).resolve().parent / "seo_snapshot.json"

if not DB.exists():
    raise SystemExit(f"нет {DB}")

con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row

dates = {}
for tbl, col in (("domain_keyword_stats", "snapshot_date"),
                 ("domain_daily", "snapshot_date"),
                 ("ads", "snapshot_date")):
    dates[tbl] = con.execute(f"SELECT MAX({col}) FROM {tbl}").fetchone()[0]

data = {
    "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
    "dates": dates,
    "domains": [dict(r) for r in con.execute(
        "SELECT id, domain, title FROM domains ORDER BY id")],
    "keywords": [dict(r) for r in con.execute(
        "SELECT id, phrase, wordstat_count, intent, cpc FROM keywords ORDER BY id")],
    "ads": [dict(r) for r in con.execute(
        "SELECT * FROM ads WHERE snapshot_date=?", (dates["ads"],))],
    "domain_daily": [dict(r) for r in con.execute(
        "SELECT * FROM domain_daily WHERE snapshot_date=?", (dates["domain_daily"],))],
    "positions": [
        {"d": r[0], "k": r[1], "e": r[2], "r": r[3], "p": r[4]}
        for r in con.execute(
            "SELECT domain_id, keyword_id, engine, region, position "
            "FROM domain_keyword_stats WHERE snapshot_date=?", (dates["domain_keyword_stats"],))
    ],
}
con.close()

OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"[export] {OUT}  {OUT.stat().st_size/1024/1024:.2f} MB")
print("[counts]", {k: len(v) if isinstance(v, list) else v for k, v in data.items() if k in
                   ("domains", "keywords", "ads", "domain_daily", "positions", "dates")})
