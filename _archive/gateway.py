#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Мини-reverse-proxy: 8080 -> 8000 (Разведка) и /seo -> 8001 (SpyScope)."""
import http.client
import http.server
import socketserver
import sys

UPSTREAM_MAIN = ("127.0.0.1", 8000)
UPSTREAM_SEO = ("127.0.0.1", 8001)
PORT = 8080


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _proxy(self, method):
        raw_path = self.path
        target_seo = raw_path.startswith("/seo/") or raw_path == "/seo"
        if target_seo:
            if raw_path == "/seo":
                self.send_response(302)
                self.send_header("Location", "/seo/")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            upstream = UPSTREAM_SEO
            path = raw_path[len("/seo"):]  # /api/... /static/...
        else:
            upstream = UPSTREAM_MAIN
            path = raw_path

        body = b""
        cl = int(self.headers.get("Content-Length") or 0)
        if cl:
            body = self.rfile.read(cl)

        headers = {
            k: v
            for k, v in self.headers.items()
            if k.lower() not in ("host", "connection", "content-length")
        }
        headers["Connection"] = "close"
        if body:
            headers["Content-Length"] = str(len(body))

        conn = http.client.HTTPConnection(upstream[0], upstream[1], timeout=30)
        conn.request(method, path, body=body or None, headers=headers)
        r = conn.getresponse()
        data = r.read()
        ctype = r.getheader("Content-Type") or "application/octet-stream"

        if target_seo and ("text/html" in ctype or "javascript" in ctype):
            s = data.decode("utf-8", "replace")
            s = s.replace('"/api/', '"/seo/api/').replace("'/api/", "'/seo/api/")
            s = s.replace('"/static/', '"/seo/static/').replace(
                "'/static/", "'/seo/static/"
            )
            data = s.encode("utf-8")

        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() in ("transfer-encoding", "connection", "content-length"):
                continue
            if k.lower() == "location" and target_seo and v.startswith("/"):
                v = "/seo" + v
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if method != "HEAD":
            self.wfile.write(data)
        conn.close()

    def do_GET(self):
        self._proxy("GET")

    def do_HEAD(self):
        self._proxy("HEAD")

    def do_POST(self):
        self._proxy("POST")

    def do_PUT(self):
        self._proxy("PUT")

    def do_PATCH(self):
        self._proxy("PATCH")

    def do_DELETE(self):
        self._proxy("DELETE")


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    print(f"gateway on http://0.0.0.0:{PORT}  -> 8000 / /seo -> 8001", flush=True)
    Server(("0.0.0.0", PORT), Handler).serve_forever()
