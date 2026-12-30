#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Автономный HTML-превью локального режима: один файл, без сети и сервера.

Внутрь встраиваются те же модули, что работают в APK: данные (snapshot.js),
ядро парсинга и API на JavaScript, интерфейс. Открывается двойным щелчком —
удобно посмотреть приложение до установки APK.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
OUT = os.path.join(ROOT, "preview-offline.html")

SCRIPTS = [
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
    "app.js",
]

BANNER = (
    '<div style="position:fixed;bottom:0;left:0;right:0;z-index:9999;'
    'font:11px/1.5 ui-monospace,Menlo,monospace;letter-spacing:.06em;'
    'background:#171A1D;color:#A9701A;padding:5px 12px;text-align:center">'
    'ПРЕВЬЮ ЛОКАЛЬНОГО РЕЖИМА · ТО ЖЕ ЯДРО, ЧТО В APK · БЕЗ СЕРВЕРА</div>'
)


def main() -> None:
    html = open(os.path.join(WEB, "offline", "index.html"), encoding="utf-8").read()

    css = open(os.path.join(WEB, "app.css"), encoding="utf-8").read()
    html = re.sub(r'<link[^>]+href="/app\.css(?:\?[^"]*)?"[^>]*>', "", html)
    html = html.replace("</head>", "<style>\n" + css + "\n</style>\n</head>", 1)

    blocks = []
    for name in SCRIPTS:
        script_path = os.path.join(WEB, name)
        if name == "offline/seo_snapshot.js" and not os.path.exists(script_path):
            # make_preview.py можно запустить до первого make_snapshot.py.
            js = 'window.__SEO__ = {"available":false,"error":"SEO-данные не включены"};'
        else:
            js = open(script_path, encoding="utf-8").read()
        # внутри <script> нельзя оставлять закрывающие теги в строковых литералах
        js = js.replace("</script", "<\\/script").replace("<!--", "<\\!--")
        html = re.sub(r'<script src="/%s(?:\?[^"]*)?"></script>\n?' % re.escape(name), "", html)
        blocks.append("<script>\n" + js + "\n</script>")

    # вставляем в самый конец документа (rfind): строки "</body>" встречаются
    # внутри JS-шаблонов отчётов и при наивной замене ломают разметку
    idx = html.rfind("</body>")
    html = html[:idx] + BANNER + "\n" + "\n".join(blocks) + "\n" + html[idx:]

    open(OUT, "w", encoding="utf-8").write(html)
    print(f"{OUT}: {os.path.getsize(OUT) / 1024:.0f} КБ")


if __name__ == "__main__":
    main()
