#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Собирает автономный HTML-превью того, что показывает мобильное приложение в демо-режиме.

Всё встраивается внутрь одного файла (CSS, JS, данные) — файл открывается без сервера
и без сети: удобно показать интерфейс до установки APK.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "mobile", "assets", "web")
OUT = os.path.join(ROOT, "mobile", "preview-offline.html")


def main() -> None:
    html = open(os.path.join(WEB, "offline", "index.html"), encoding="utf-8").read()

    css = open(os.path.join(WEB, "app.css"), encoding="utf-8").read()
    html = re.sub(r'<link[^>]+href="/app\.css"[^>]*>', "", html)
    html = html.replace("</head>", "<style>\n" + css + "\n</style>\n</head>", 1)

    for name in ("snapshot", "offline-api", "app"):
        js = open(os.path.join(WEB, name + ".js"), encoding="utf-8").read()
        js = js.replace("</script", "<\\/script")
        html = re.sub(r'<script src="/%s\.js"></script>' % name, "", html)
        html = html.replace("</body>", "<script>\n" + js + "\n</script>\n</body>", 1)

    banner = ('<div style="position:fixed;bottom:0;left:0;right:0;z-index:9999;'
              'font:11px/1.5 ui-monospace,Menlo,monospace;letter-spacing:.06em;'
              'background:#171A1D;color:#A9701A;padding:5px 12px;text-align:center">'
              'ПРЕВЬЮ ДЕМО-РЕЖИМА APK · ВСТРОЕННЫЙ СНИМОК · БЕЗ СЕТИ</div>')
    html = html.replace("</body>", banner + "\n</body>", 1)

    open(OUT, "w", encoding="utf-8").write(html)
    print(f"{OUT}: {os.path.getsize(OUT) / 1024:.0f} КБ")


if __name__ == "__main__":
    main()
