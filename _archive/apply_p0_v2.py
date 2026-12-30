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

# ================= extract.py =================
OK &= patch("core/extract.py",
  r'for bad in soup.select("script, style, noscript, header, footer, nav"):',
  r'''for bad in soup.select('script:not([type="application/ld+json"]), style, noscript, header, footer, nav'):''',
  "extract: JSON-LD before decompose")

OK &= patch("core/extract.py",
  r'if re.search(r"подъезд|парадн|тамбур|входная двер|дверь в подъезд|двер\w* в подъезд|мкд|жилой дом|квартир", n):',
  r'if re.search(r"подъезд|парадн|тамбур|двер\w* в подъезд|мкд|жилой дом", n):',
  "extract: classify — без «квартир»/«входная двер»")

OK &= patch("core/extract.py",
  r'''        if 1500 <= a <= 2600 and 500 <= b <= 2000:
            return f"{a} × {b}"''',
  r'''        if 400 <= a <= 2600 and 300 <= b <= 2000:
            return f"{a} × {b}"''',
  "extract: detect_size #1 (люки)", count=1)

OK &= patch("core/extract.py",
  r'''        if 1500 <= a <= 2600 and 500 <= b <= 2000:
            return f"{a} × {b}"''',
  r'''        if 400 <= a <= 2600 and 300 <= b <= 2000:
            return f"{a} × {b}"''',
  "extract: detect_size #2 (люки)", count=1)

# ================= fetch.py =================
OK &= patch("core/fetch.py",
r'''def _throttle(host: str) -> None:
    if not host:
        return
    with _lock:
        now = time.time()
        last = _last_hit.get(host, 0)
        wait = MIN_INTERVAL - (now - last)
        if wait > 0:
            time.sleep(wait)
        _last_hit[host] = time.time()''',
r'''def _throttle(host: str, interval: float = None) -> None:
    if not host:
        return
    if interval is None:
        interval = MIN_INTERVAL
    wait = 0.0
    with _lock:
        now = time.time()
        last = _last_hit.get(host, 0)
        wait = interval - (now - last)
        if wait > 0:
            _last_hit[host] = now + wait
        else:
            _last_hit[host] = now
            wait = 0.0
    if wait > 0:
        time.sleep(wait)''',
  "fetch: throttle — sleep вне lock + interval")

OK &= patch("core/fetch.py",
r'''_session = requests.Session()
_session.headers.update(''',
r'''_session = requests.Session()
_thread_local = threading.local()

def _get_session() -> requests.Session:
    s = getattr(_thread_local, "session", None)
    if s is None:
        s = requests.Session()
        s.headers.update(_session.headers)
        _thread_local.session = s
    return s

def _is_ssrf_url(url: str) -> bool:
    try:
        import ipaddress, socket
        from urllib.parse import urlparse
        p = urlparse(url)
        if p.scheme not in ("http", "https"):
            return True
        host = (p.hostname or "").strip().lower()
        if not host:
            return True
        if host in ("localhost", "localhost.localdomain", "0.0.0.0"):
            return True
        try:
            ip = ipaddress.ip_address(host)
            return (ip.is_private or ip.is_loopback or ip.is_link_local
                    or ip.is_reserved or ip.is_multicast or ip.is_unspecified)
        except ValueError:
            pass
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror:
            return False
        for info in infos:
            try:
                ip = ipaddress.ip_address(info[4][0])
                if (ip.is_private or ip.is_loopback or ip.is_link_local
                        or ip.is_reserved or ip.is_multicast or ip.is_unspecified):
                    return True
            except ValueError:
                continue
        return False
    except Exception:
        return True

def _get_crawl_delay(url: str) -> float:
    try:
        from urllib.parse import urlparse
        parts = urlparse(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        with _robots_lock:
            rb = _robots_cache.get(origin)
        if rb and rb.crawl_delay:
            return rb.crawl_delay
    except Exception:
        pass
    return MIN_INTERVAL

_session.headers.update(''',
  "fetch: thread-local session + SSRF + crawl_delay helper")

OK &= patch("core/fetch.py",
r'''    if throttle:
        _throttle(host_of(url))
    t0 = time.time()
    try:
        r = _session.get(url, timeout=timeout, allow_redirects=True)''',
r'''    if _is_ssrf_url(url):
        res.error = "Запрещённый адрес (SSRF)"
        return res
    if throttle:
        _throttle(host_of(url), _get_crawl_delay(url))
    t0 = time.time()
    try:
        r = _get_session().get(url, timeout=timeout, allow_redirects=True, stream=True)
        if _is_ssrf_url(r.url):
            r.close()
            res.error = "Редирект на запрещённый адрес (SSRF)"
            return res''',
  "fetch: SSRF + crawl_delay + stream + redirect-check")

OK &= patch("core/fetch.py",
r'''        res.bytes_ = len(r.content or b"")
        if r.encoding is None or r.encoding.lower() in ("iso-8859-1", "ascii"):
            r.encoding = r.apparent_encoding or "utf-8"
        res.text = r.text or ""''',
r'''        ct = (r.headers.get("Content-Type") or "").lower()
        if ct and not (ct.startswith("text/") or "html" in ct or "xml" in ct or "json" in ct):
            r.close()
            res.error = f"Неподходящий Content-Type: {ct[:60]}"
            return res
        MAX_BYTES = 2_000_000
        buf = bytearray()
        for chunk in r.iter_content(65536):
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) >= MAX_BYTES:
                r.close()
                res.error = f"Ответ больше {MAX_BYTES} байт"
                return res
        r.close()
        r._content = bytes(buf)
        r._content_consumed = True
        res.bytes_ = len(buf)
        if r.encoding is None or r.encoding.lower() in ("iso-8859-1", "ascii"):
            r.encoding = r.apparent_encoding or "utf-8"
        res.text = r.text or ""''',
  "fetch: Content-Type + лимит 2 МБ")

# ================= scan.py =================
OK &= patch("core/scan.py",
r'''" our_price=?, our_sku=?, our_name=?, match_score=?, match_kind=?, match_seg=?, b2b=? WHERE id=?",''',
r'''" cat=COALESCE(?, cat), size=COALESCE(NULLIF(?, ''), size), sku=COALESCE(NULLIF(?, ''), sku),"
                                " our_price=?, our_sku=?, our_name=?, match_score=?, match_kind=?, match_seg=?, b2b=? WHERE id=?",''',
  "scan: UPDATE products — cat/size/sku (×2)", count=2)

OK &= patch("core/scan.py",
r'''(new_price, old_price, it.price_old, ts, ts, it.url, it.image, it.image,''',
r'''(new_price, old_price, it.price_old, ts, ts, it.url, it.image, it.image,
                                 getattr(it, "cat", None), getattr(it, "size", ""), getattr(it, "sku", ""),''',
  "scan: UPDATE #1 params")

OK &= patch("core/scan.py",
r'''(ts, it.price_old, it.url, it.image, it.image,''',
r'''(ts, it.price_old, it.url, it.image, it.image,
                                 getattr(it, "cat", None), getattr(it, "size", ""), getattr(it, "sku", ""),''',
  "scan: UPDATE #2 params")

# ================= api.py =================
OK &= patch("core/api.py",
r'''    hist = conn.execute(
        "SELECT substr(h.at,1,10) d, AVG(h.price/p.our_price) r FROM price_history h"
        " JOIN products p ON p.id=h.product_id WHERE p.our_price>0 AND p.active=1"
        " GROUP BY d ORDER BY d"
    ).fetchall()
    series = [{"date": r["d"], "index": round(r["r"] * 100)} for r in hist]''',
r'''    hist = conn.execute(
        "SELECT d, r FROM ("
        "  SELECT substr(h.at,1,10) d, h.price / p.our_price r,"
        "         ROW_NUMBER() OVER (PARTITION BY substr(h.at,1,10), h.product_id ORDER BY h.at DESC) rn"
        "  FROM price_history h JOIN products p ON p.id=h.product_id"
        "  WHERE p.our_price>0 AND p.active=1"
        ") WHERE rn=1"
    ).fetchall()
    by_day = {}
    for row in hist:
        by_day.setdefault(row["d"], []).append(row["r"])
    series = [{"date": d, "index": round(median(vals) * 100)}
              for d, vals in sorted(by_day.items())]''',
  "api: market_index — медиана в series + дедуп")

OK &= patch("core/api.py",
r'''def build_report(conn, kind: str = "prices", period: str = "Последние 7 дней", fmt: str = "HTML") -> dict:
    kind = kind if kind in KINDS else "prices"''',
r'''def build_report(conn, kind: str = "prices", period: str = "Последние 7 дней", fmt: str = "HTML") -> dict:
    from html import escape as _esc_html
    kind = kind if kind in KINDS else "prices"
    period_esc = _esc_html(period, quote=True)''',
  "api: build_report — import escape + period_esc")

OK &= patch("core/api.py",
r'''Период: {period} · источников:''',
r'''Период: {period_esc} · источников:''',
  "api: build_report HTML — period_esc")

# ================= server.py =================
OK &= patch("server.py",
r'''            m = re.fullmatch(r"competitors/(\d+)", path)
            if m and method == "DELETE":
                sid = int(m.group(1))
                conn.execute("DELETE FROM sources WHERE id=?", (sid,))
                conn.commit()
                return self.json({"ok": True})''',
r'''            m = re.fullmatch(r"competitors/(\d+)", path)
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
                return self.json({"ok": True, "id": sid, "freq": freq})''',
  "server: PATCH /api/competitors/<id>")

# ================= web/index.html =================
OK &= patch("web/index.html",
r'''const res = await fetch(`/api/seo/gap?my=${my}&comp=${comp}`);''',
r'''const res = await fetch(`/api/seo/gap?my=${encodeURIComponent(my)}&comp=${encodeURIComponent(comp)}`);''',
  "SEO: encodeURIComponent")

OK &= patch("web/index.html",
r'''out += `<li style="margin-bottom:3px;"><b>${item.keyword}</b> <span style="color:#888;">(Частота: ${item.volume})</span></li>`;''',
r'''out += `<li style="margin-bottom:3px;"><b>${String(item.keyword).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))}</b> <span style="color:#888;">(Частота: ${item.volume})</span></li>`;''',
  "SEO: escape keyword")

# ================= web/app.js =================
OK &= patch("web/app.js",
r'''  document.addEventListener("change", function (e) {
    var t = e.target;''',
r'''  document.addEventListener("change", function (e) {
    var t = e.target;
    if (t && t.matches && t.matches("select[data-freq]")) {
      var _sid = Number(t.dataset.freq);
      api("competitors/" + _sid, { method: "PATCH", body: { freq: t.value } })
        .then(function () { toast("Частота обхода обновлена."); loadSources(); })
        .catch(function (er) { toast("Ошибка: " + esc(er.message), true); });
      return;
    }''',
  "app.js: data-freq change handler")

print()
print("RESULT:", "OK" if OK else "FAILURES — see [FAIL] above")
