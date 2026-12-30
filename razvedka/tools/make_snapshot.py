#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сборка офлайн-снимка для мобильного приложения.

Кладёт в mobile/assets/web/:
  snapshot.js      — данные (bootstrap, overview, products, детали, источники, отчёты, сигналы)
  local-api.js     — подмена fetch для /api/* и офлайн SEO API
  offline/seo_snapshot.js — необязательный SEO-снимок window.__SEO__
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
REPO_ROOT = os.path.dirname(ROOT)
SEO_SNAPSHOT = os.environ.get(
    "RAZVEDKA_SEO_SNAPSHOT",
    os.path.join(REPO_ROOT, "_archive", "seo_snapshot.json"),
)

# порядок важен: данные → модули ядра → локальный API → интерфейс
LOCAL_SCRIPTS = [
    "snapshot.js",
    "offline/seo_snapshot.js",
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


def load_seo_snapshot(path: str) -> dict:
    """Возвращает SEO-снимок или явный unavailable-объект для офлайн-API.

    Файл не является обязательным для сборки снимка razvedka.db:
    так патчи можно проверить до экспорта seo.db. При наличии JSON он целиком
    переносится в window.__SEO__ без потери полей ads/domain_daily/positions.
    """
    if not os.path.exists(path):
        return {
            "available": False,
            "error": "SEO-данные не включены: добавьте _archive/seo_snapshot.json и пересоберите снимок",
        }
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Некорректный SEO-снимок {path}: {exc}")
    if not isinstance(data, dict):
        raise SystemExit(f"Некорректный SEO-снимок {path}: ожидался JSON-объект")
    data["available"] = True
    return data


def main() -> int:
    seo = load_seo_snapshot(SEO_SNAPSHOT)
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
            # в снимке планировщик отключён; обход выполняет локальный API через RZBridge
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

    # SEO-снимок отдельным файлом: он не смешивается с razvedka.db и может
    # отсутствовать на этапе проверки патчей до экспорта seo.db.
    seo_path = os.path.join(ASSETS, "offline", "seo_snapshot.js")
    os.makedirs(os.path.dirname(seo_path), exist_ok=True)
    with open(seo_path, "w", encoding="utf-8") as fh:
        fh.write("/* Офлайн-SEO-снимок для window.__SEO__ */\n")
        fh.write("window.__SEO__ = " + jdump(seo) + ";\n")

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
    if seo.get("available"):
        print(
            "SEO-снимок: "
            f"{len(seo.get('ads', []))} ads, "
            f"{len(seo.get('domain_daily', []))} domain_daily, "
            f"{len(seo.get('positions', []))} positions"
        )
    else:
        print(f"SEO-снимок: {seo.get('error', 'не найден')}")
    print(f"размер assets/web: {size / 1024:.0f} КБ")
    print(f"дата снимка: {snapshot['generated_at']}")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
