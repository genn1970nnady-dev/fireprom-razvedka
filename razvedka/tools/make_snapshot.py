#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сборка офлайн-снимка для мобильного приложения.

Кладёт в mobile/assets/web/:
  snapshot.js      — данные (bootstrap, overview, products, детали, источники, отчёты, сигналы)
  offline-api.js   — подмена fetch для /api/* (только чтение)
  offline/index.html — копия web/index.html с подключёнными модулями rz/* и local-api.js
  app.css, app.js  — копии фронтенда
  rz/*             — порт ядра на JS: извлечение, сопоставление, robots, хранилище, API
  offline/reports/ — файлы отчётов (HTML/CSV), чтобы ссылки открывались без сервера

Запуск: python3 tools/make_snapshot.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import api, db  # noqa: E402
from core.extract import CATS, REGIONS_SZFO  # noqa: E402

ASSETS = os.path.join(ROOT, "web")
WEB = os.path.join(ROOT, "web")
RZ_SRC = os.path.join(WEB, "rz")

# порядок важен: данные → модули ядра → локальный API → интерфейс
LOCAL_SCRIPTS = [
    "snapshot.js",
    "rz/rz-extract.js",
    "rz/rz-match.js",
    "rz/rz-robots.js",
    "rz/rz-discover.js",
    "rz/rz-import.js",
    "rz/rz-store.js",
    "rz/rz-api.js",
    "local-api.js",
]


def jdump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def main() -> int:
    conn = db.connect()
    products = api.products_payload(conn, limit=10000)["items"]

    # история цен компактно: {id: [[дата, цена], ...]} — детали собираются на клиенте,
    # иначе снимок раздувается дублями строк товаров
    history = {}
    for row in conn.execute("SELECT product_id, price, at FROM price_history ORDER BY at"):
        history.setdefault(str(row["product_id"]), []).append([row["at"], round(row["price"])])

    reports = api.reports_payload(conn)
    snapshot = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "origin": "офлайн-снимок",
        "bootstrap": {
            "cats": CATS,
            "regions": REGIONS_SZFO,
            "queries": db.SEED_QUERIES,
            "our_prices": db.our_prices(conn),
            "now": datetime.now().strftime("%d.%m.%Y %H:%M"),
            "report_kinds": api.KINDS,
        },
        "overview": api.overview_payload(conn),
        "products": products,
        "history": history,
        "sources": dict(api.sources_payload(conn), scheduler={
            # во встроенном снимке планировщика нет — обход возможен только с сервером
            "enabled": False, "tick_seconds": 0, "next_run": None, "auto_sources": 0,
            "sources": [{"id": s["id"], "name": s["name"], "freq": s["freq"],
                         "last_scan": s["last_scan"], "next_run": None, "auto": False}
                        for s in api.sources_payload(conn)["sources"]],
        }),
        "reports": {"items": reports},
        "signals": {"items": [dict(r) for r in conn.execute(
            "SELECT * FROM signals ORDER BY id DESC LIMIT 200")],
            "unread": conn.execute("SELECT COUNT(*) c FROM signals WHERE read=0").fetchone()["c"]},
    }

    os.makedirs(os.path.join(ASSETS, "offline", "reports"), exist_ok=True)

    with open(os.path.join(ASSETS, "snapshot.js"), "w", encoding="utf-8") as fh:
        fh.write("/* Офлайн-снимок данных «Разведка» — сгенерирован %s */\n" % snapshot["generated_at"])
        fh.write("window.__SNAPSHOT__ = " + jdump(snapshot) + ";\n")

    # фронтенд
    for name in ("app.css", "app.js"):
        src = os.path.join(WEB, name)
        dst = os.path.join(ASSETS, name)
        if os.path.abspath(src) != os.path.abspath(dst):
            shutil.copyfile(src, dst)

    html = open(os.path.join(WEB, "index.html"), encoding="utf-8").read()
    inject = "".join(
        '<script src="/%s"></script>\n' % src for src in LOCAL_SCRIPTS
    )
    if "/snapshot.js" not in html:
        html = re.sub(r'<script src="/?app\.js[^"]*"></script>',
                      lambda m: inject + m.group(0), html, count=1)
    # офлайн-бандл — это index.html в подпапке, ссылки на статику делаем абсолютными
    html = re.sub(r'(src|href)="(?!https?:|/|#|data:)([^"]+)"', lambda m: f'{m.group(1)}="/{m.group(2)}"', html)
    with open(os.path.join(ASSETS, "offline", "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html)

    # файлы отчётов
    for rep in reports:
        body, _ctype, ext = api.report_file(conn, rep["id"])
        if body:
            with open(os.path.join(ASSETS, "offline", "reports", f"{rep['id']}.{ext}"), "w",
                      encoding="utf-8") as fh:
                fh.write(body)

    total = len(products)
    size = sum(
        os.path.getsize(os.path.join(dp, f))
        for dp, _dn, fn in os.walk(ASSETS) for f in fn
    )
    print(f"снимок: {total} позиций, история по {len(history)} позициям, {len(reports)} отчётов")
    print(f"размер assets/web: {size / 1024:.0f} КБ")
    print(f"дата снимка: {snapshot['generated_at']}")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
