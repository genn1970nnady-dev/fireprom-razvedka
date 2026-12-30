#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
«Разведка» — сервер конкурентной разведки ФАЙЕРПРОМ.

Запуск:  python3 server.py [--port 8000]
Зависимости: только предустановленные (requests, beautifulsoup4, lxml).
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import sys
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from core import api, db, scan, scheduler  # noqa: E402
from core.extract import CATS, REGIONS_SZFO  # noqa: E402
from core.fetch import normalize_url  # noqa: E402

WEB_DIR = os.path.join(BASE_DIR, "web")
STARTED_AT = datetime.now()

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".json": "application/json; charset=utf-8",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "Razvedka/1.0"
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------------ utils
    def log_message(self, fmt, *args):  # тише в консоли
        if os.environ.get("RAZVEDKA_VERBOSE"):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, code: int, body: bytes, ctype="application/json; charset=utf-8",
              extra_headers=None, filename=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, data, code=200):
        self._send(code, json.dumps(data, ensure_ascii=False, default=str).encode("utf-8"))

    def error(self, msg, code=400):
        self.json({"error": msg}, code)

    def body_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0:
                return {}
            raw = self.rfile.read(n)
            return json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            return {}

    def query(self):
        parts = urlsplit(self.path)
        return parse_qs(parts.query), unquote(parts.path)

    # ------------------------------------------------------------------- HTTP
    def do_GET(self):
        self.dispatch("GET")

    def do_HEAD(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def do_DELETE(self):
        self.dispatch("DELETE")

    def do_PATCH(self):
        self.dispatch("PATCH")

    def dispatch(self, method):
        try:
            qs, path = self.query()
            if path.startswith("/ap" + "i/"):
                return self.route_api(method, path[5:], qs)
            if method == "GET":
                return self.serve_static(path)
            return self.error("Метод не поддерживается", 405)
        except BrokenPipeError:
            return
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            try:
                self.error(f"Внутренняя ошибка сервера: {type(e).__name__}: {e}", 500)
            except Exception:
                pass

    # --------------------------------------------------------------- static
    def serve_static(self, path: str):
        if path in ("/", ""):
            path = "/index.html"
        rel = os.path.normpath(path.lstrip("/"))
        if rel.startswith("..") or os.path.isabs(rel):
            return self.error("Недопустимый путь", 403)
        full = os.path.join(WEB_DIR, rel)
        if not os.path.isfile(full):
            return self._send(404, b"Not found", "text/plain; charset=utf-8")
        ctype = CONTENT_TYPES.get(os.path.splitext(full)[1].lower()) or "application/octet-stream"
        with open(full, "rb") as fh:
            data = fh.read()
        extra = {"Content-Security-Policy": "default-src 'self'; img-src * data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'"}
        self._send(200, data, ctype, extra)

    # ------------------------------------------------------------------ API
    def route_api(self, method: str, path: str, qs: dict):
        path = path.rstrip("/")
        conn = db.connect()
        try:
            if path in ("health", ""):
                return self.json({
                    "ok": True,
                    "uptime_sec": int((datetime.now() - STARTED_AT).total_seconds()),
                    "db": db.DB_PATH,
                    "products": conn.execute("SELECT COUNT(*) c FROM products").fetchone()["c"],
                })

            if path == "bootstrap":
                return self.json({
                    "cats": CATS,
                    "regions": REGIONS_SZFO,
                    "queries": db.SEED_QUERIES,
                    "our_prices": db.our_prices(conn),
                    "now": datetime.now().strftime("%d.%m.%Y %H:%M"),
                    "report_kinds": api.KINDS,
                })

            if path == "overview":
                return self.json(api.overview_payload(conn))

            if path == "products":
                return self.json(api.products_payload(
                    conn,
                    q=qs.get("q", [""])[0],
                    cat=qs.get("cat", ["all"])[0],
                    comp=qs.get("comp", ["all"])[0],
                    sort=qs.get("sort", ["delta-asc"])[0],
                    watch=qs.get("watch", ["0"])[0] in ("1", "true", "yes"),
                ))

            m = re.fullmatch(r"products/(\d+)", path)
            if m:
                return self.json(api.product_detail(conn, int(m.group(1))))

            m = re.fullmatch(r"products/(\d+)/watch", path)
            if m and method == "POST":
                pid = int(m.group(1))
                data = self.body_json()
                val = 1 if data.get("watch") else 0
                conn.execute("UPDATE products SET watch=? WHERE id=?", (val, pid))
                conn.commit()
                return self.json({"ok": True, "id": pid, "watch": bool(val)})

            if path == "competitors" and method == "POST":
                data = self.body_json()
                url = normalize_url(data.get("url", ""))
                if not re.match(r"^https?://[^/]+\.[a-zа-я]{2,}", url or "", re.I):
                    return self.error("Укажите корректный адрес, например competitor.ru/catalog")
                name = (data.get("name") or "").strip() or urlsplit(url).netloc
                exists = conn.execute("SELECT id FROM sources WHERE url=?", (url,)).fetchone()
                if exists:
                    return self.error("Этот источник уже добавлен", 409)
                cur = conn.execute(
                    "INSERT INTO sources (name,url,region,cat,freq,status,created_at) VALUES (?,?,?,?,?,?,?)",
                    (name[:120], url, (data.get("region") or "")[:60],
                     int(data.get("cat") or 0), (data.get("freq") or "Каждый день")[:40],
                     "pending", db.now_iso()),
                )
                conn.commit()
                sid = cur.lastrowid
                db.log_signal(conn, "info", f"Добавлен источник: {name}", url, name)
                conn.commit()
                res = {"ok": True, "id": sid, "url": url}
                if data.get("scanNow"):
                    res["scan"] = scan.start_scan([sid])
                return self.json(res)

            m = re.fullmatch(r"competitors/(\d+)", path)
            if m and method == "DELETE":
                sid = int(m.group(1))
                conn.execute("DELETE FROM sources WHERE id=?", (sid,))
                conn.commit()
                return self.json({"ok": True})
            if m and method == "PATCH":
                sid = int(m.group(1))
                data = self.body_json()
                freq = (data.get("freq") or "").strip()
                VALID_FREQS = {"Каждые 6 часов", "Каждый день", "Раз в неделю", "Вручную"}
                if freq not in VALID_FREQS:
                    return self.error("Некорректная частота обхода", 400)
                conn.execute("UPDATE sources SET freq=? WHERE id=?", (freq, sid))
                conn.commit()
                return self.json({"ok": True, "id": sid, "freq": freq})

            if path == "sources":
                payload = api.sources_payload(conn)
                payload["scheduler"] = scheduler.state(conn)
                return self.json(payload)

            if path == "scan" and method == "POST":
                data = self.body_json()
                ids = data.get("source_ids") or None
                if ids:
                    ids = [int(i) for i in ids]
                return self.json(scan.start_scan(ids))

            if path == "scan":
                return self.json(scan.current_snapshot())

            if path == "scheduler" and method == "POST":
                data = self.body_json()
                scheduler.set_enabled(conn, bool(data.get("enabled")))
                return self.json({"ok": True, "scheduler": scheduler.state(conn)})

            if path == "scheduler":
                return self.json(scheduler.state(conn))

            if path == "scan/stop" and method == "POST":
                return self.json(scan.stop_scan())

            if path == "parse" and method == "POST":
                data = self.body_json()
                url = (data.get("url") or "").strip()
                if not url:
                    return self.error("Укажите URL каталога")
                return self.json(scan.quick_parse(url))

            if path == "signals":
                limit = int(qs.get("limit", ["20"])[0])
                rows = conn.execute("SELECT * FROM signals ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
                return self.json({"items": [dict(r) for r in rows],
                                  "unread": conn.execute("SELECT COUNT(*) c FROM signals WHERE read=0").fetchone()["c"]})

            if path == "signals/read" and method == "POST":
                conn.execute("UPDATE signals SET read=1")
                conn.commit()
                return self.json({"ok": True})

            if path == "search":
                return self.json(api.search_payload(conn, qs.get("q", [""])[0]))

            if path == "reports" and method == "POST":
                data = self.body_json()
                rep = api.build_report(conn, data.get("kind", "prices"),
                                       data.get("period", "Последние 7 дней"),
                                       data.get("fmt", "HTML"))
                return self.json({"ok": True, "report": rep})

            if path == "reports":
                return self.json({"items": api.reports_payload(conn)})

            m = re.fullmatch(r"reports/(\d+)", path)
            if m and method == "DELETE":
                conn.execute("DELETE FROM reports WHERE id=?", (int(m.group(1)),))
                conn.commit()
                return self.json({"ok": True})

            m = re.fullmatch(r"reports/(\d+)/file", path)
            if m:
                body, ctype, ext = api.report_file(conn, int(m.group(1)))
                if not body:
                    return self.error("Отчёт не найден", 404)
                download = qs.get("download", ["0"])[0] in ("1", "true")
                return self._send(
                    200, body.encode("utf-8"), ctype,
                    filename=(f"fayerprom-report-{m.group(1)}.{ext}" if download else None),
                )

            m = re.fullmatch(r"reports/(\d+)/html", path)
            if m:
                html = api.report_html(conn, int(m.group(1)))
                if not html:
                    return self.error("Отчёт не найден", 404)
                download = qs.get("download", ["0"])[0] in ("1", "true")
                return self._send(
                    200, html.encode("utf-8"), "text/html; charset=utf-8",
                    filename=(f"fayerprom-report-{m.group(1)}.html" if download else None),
                )

            if path in ("export/products.csv", "export/products"):
                data = api.products_csv(conn).encode("utf-8")
                return self._send(
                    200, data, "text/csv; charset=utf-8",
                    filename=f"fayerprom-razvedka-{datetime.now():%Y-%m-%d}.csv",
                )


            # --- ИНТЕГРАЦИЯ SEO (GAP-АНАЛИЗ) ---
            if path == "seo/gap":
                my_dom = qs.get("my", [""])[0]
                comp_dom = qs.get("comp", [""])[0]
                my_dom = my_dom.replace('https://', '').replace('http://', '').replace('www.', '').strip('/').strip('.')
                comp_dom = comp_dom.replace('https://', '').replace('http://', '').replace('www.', '').strip('/').strip('.')
                if not my_dom or not comp_dom:
                    return self.error("Укажите оба домена")
                
                import sqlite3
                seo_conn = sqlite3.connect(os.path.join(BASE_DIR, "data", "seo.db"))
                seo_conn.row_factory = sqlite3.Row
                seo_cursor = seo_conn.cursor()
                
                sql = """
    SELECT k.phrase as keyword, MIN(s2.position) as comp_position, MAX(k.wordstat_count) as volume
    FROM domain_keyword_stats s2
    JOIN keywords k ON s2.keyword_id = k.id
    JOIN domains d2 ON s2.domain_id = d2.id
    WHERE d2.domain LIKE ? 
    AND s2.position <= 10
    AND s2.snapshot_date = (SELECT MAX(snapshot_date) FROM domain_keyword_stats)
    AND NOT EXISTS (
        SELECT 1 FROM domain_keyword_stats s1
        JOIN domains d1 ON s1.domain_id = d1.id
        WHERE s1.keyword_id = s2.keyword_id
        AND d1.domain LIKE ?
        AND s1.position <= 50
        AND s1.snapshot_date = (SELECT MAX(snapshot_date) FROM domain_keyword_stats)
    )
    GROUP BY k.phrase
    ORDER BY volume DESC LIMIT 50
"""
                
                try:
                    seo_cursor.execute(sql, (f'%{comp_dom}%', f'%{my_dom}%'))
                    rows = seo_cursor.fetchall()
                except Exception as e:
                    return self.error(f"Ошибка SQL: {e}")
                finally:
                    seo_conn.close()
                
                return self.json({"my": my_dom, "comp": comp_dom, "data": [dict(r) for r in rows]})
            # -----------------------------------

            return self.error("Неизвестный метод API: /" + path, 404)
        finally:
            conn.close()


class _QuietHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    def handle_error(self, request, client_address):
        import sys
        et = sys.exc_info()[1]
        if isinstance(et, (BrokenPipeError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)


def main():
    port = int(os.environ.get("PORT") or (sys.argv[sys.argv.index("--port") + 1] if "--port" in sys.argv else 8000))
    db.init_db()
    mimetypes.add_type("application/javascript", ".js")
    httpd = _QuietHTTPServer(("0.0.0.0", port), Handler)
    print(f"Разведка ФАЙЕРПРОМ — http://0.0.0.0:{port}  (БД: {db.DB_PATH})", flush=True)
    if os.environ.get("RAZVEDKA_NO_SCHEDULER") not in ("1", "true", "yes"):
        scheduler.start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Остановлено", flush=True)


if __name__ == "__main__":
    main()
