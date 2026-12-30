# -*- coding: utf-8 -*-
"""Сборка данных для интерфейса и генерация отчётов."""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timedelta

from . import db
from .extract import CATS, REGIONS_SZFO
from .scan import current_snapshot, last_scan


def median(vals):
    vals = sorted(v for v in vals if v)
    if not vals:
        return 0
    n = len(vals)
    return vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2


def _f(v, default=None):
    return round(float(v), 1) if v is not None else default


def _delta(price, our_price):
    if not price or not our_price:
        return None
    return round((price - our_price) / our_price * 100, 1)


def _active_products(conn):
    return conn.execute(
        "SELECT p.*, s.name AS comp_name, s.region AS comp_region FROM products p"
        " JOIN sources s ON s.id=p.source_id WHERE p.active=1"
    ).fetchall()


def market_index(conn) -> tuple:
    rows = conn.execute(
        "SELECT price, our_price FROM products WHERE active=1 AND our_price>0 AND price>0"
    ).fetchall()
    if not rows:
        return None, []
    ratios = [r["price"] / r["our_price"] for r in rows]
    # медиана вместо среднего: устойчива к дорогим премиум-позициям и «техническим» выбросам
    index = round(median(ratios) * 100)
    hist = conn.execute(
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
              for d, vals in sorted(by_day.items())]
    # Согласование с KPI: за сегодня ряд по price_history неполный
    # (история пишется только при изменении цены), поэтому последнюю
    # точку берём по текущему состоянию products — она равна KPI.
    _today = datetime.now().strftime("%Y-%m-%d")
    if series and series[-1]["date"] == _today:
        series[-1]["index"] = index
    elif not series or series[-1]["date"] != _today:
        series.append({"date": _today, "index": index})
    if not series:
        series = [{"date": datetime.now().strftime("%Y-%m-%d"), "index": index}]
    return index, series


def _signals(conn, limit=8, only_unread=False):
    q = "SELECT * FROM signals"
    if only_unread:
        q += " WHERE read=0"
    q += " ORDER BY id DESC LIMIT ?"
    return [dict(r) for r in conn.execute(q, (limit,)).fetchall()]


def competitors_payload(conn):
    out = []
    for s in conn.execute("SELECT * FROM sources ORDER BY id").fetchall():
        rows = conn.execute(
            "SELECT p.price, p.our_price, p.b2b FROM products p WHERE p.source_id=? AND p.active=1",
            (s["id"],),
        ).fetchall()
        prices = [r["price"] for r in rows if r["price"]]
        deltas = [_delta(r["price"], r["our_price"]) for r in rows if r["price"] and r["our_price"]]
        b2b = sum(1 for r in rows if (r["b2b"] or "[]") not in ("[]", "", None))
        out.append(
            {
                "id": s["id"],
                "name": s["name"],
                "url": s["url"],
                "region": s["region"] or "",
                "cat": s["cat"],
                "freq": s["freq"],
                "status": s["status"],
                "robots_state": s["robots_state"] or "",
                "http_status": s["http_status"],
                "elapsed_ms": s["elapsed_ms"],
                "products": len(rows),
                "avg_price": round(median(prices)) if prices else None,
                "avg_delta": round(sum(deltas) / len(deltas), 1) if deltas else None,
                "b2b_share": round(b2b / len(rows) * 100) if rows else 0,
                "b2b": json.loads(s["b2b"] or "[]"),
                "last_scan": s["last_scan"],
                "last_ok": s["last_ok"],
                "error": s["error"] or "",
            }
        )
    return out


def cat_stats(conn):
    out = []
    for i, name in enumerate(CATS):
        rows = conn.execute(
            "SELECT price, our_price FROM products WHERE active=1 AND cat=? AND price>0", (i,)
        ).fetchall()
        if rows:
            avg_market = median([r["price"] for r in rows])
            matched = [r for r in rows if r["our_price"]]
            avg_our = median([r["our_price"] for r in matched]) if matched else 0
            deltas = [_delta(r["price"], r["our_price"]) for r in rows if r["price"] and r["our_price"]]
            delta = round(median(deltas), 1) if deltas else None
        else:
            avg_market = avg_our = 0
            delta = None
        out.append(
            {
                "cat": i,
                "name": name,
                "count": len(rows),
                "avg_market": round(avg_market),
                "avg_our": round(avg_our),
                "avg_delta": delta,
                "delta": delta,
            }
        )
    return out


def product_row(p):
    delta = _delta(p["price"], p["our_price"])
    return {
        "id": p["id"],
        "name": p["name"],
        "url": p["url"] or "",
        "image": p["image"] or "",
        "comp": p["comp_name"] if "comp_name" in p.keys() else "",
        "comp_id": p["source_id"],
        "region": p["comp_region"] if "comp_region" in p.keys() else "",
        "cat": p["cat"],
        "cat_name": CATS[p["cat"]] if 0 <= p["cat"] < len(CATS) else "",
        "size": p["size"] or "",
        "price": round(p["price"] or 0),
        "price_prev": round(p["price_prev"]) if p["price_prev"] else None,
        "price_old": round(p["price_old"]) if p["price_old"] else None,
        "our_price": round(p["our_price"]) if p["our_price"] else None,
        "our_sku": p["our_sku"] or "",
        "our_name": p["our_name"] or "",
        "match_kind": p["match_kind"] or "none",
        "match_seg": p["match_seg"] or "",
        "match_score": p["match_score"],
        "delta": delta,
        "b2b": json.loads(p["b2b"] or "[]"),
        "watch": bool(p["watch"]),
        "updated": p["updated_at"] or p["last_seen"] or "",
        "sku": p["sku"] or "",
    }


def products_payload(conn, q="", cat="all", comp="all", sort="delta-asc", watch=False, limit=400):
    rows = _active_products(conn)
    items = [product_row(r) for r in rows]
    if q:
        ql = q.lower()
        items = [
            it for it in items
            if ql in it["name"].lower() or ql in it["comp"].lower() or ql in " ".join(it["b2b"]).lower()
            or ql in it["our_sku"].lower()
        ]
    if cat not in ("all", "", None):
        items = [it for it in items if str(it["cat"]) == str(cat)]
    if comp not in ("all", "", None):
        items = [it for it in items if str(it["comp_id"]) == str(comp)]
    if watch:
        items = [it for it in items if it["watch"]]
    key = {
        "delta-asc": lambda i: (i["delta"] is None, i["delta"] if i["delta"] is not None else 0),
        "delta-desc": lambda i: (i["delta"] is None, -(i["delta"] or 0)),
        "price-desc": lambda i: -i["price"],
        "price-asc": lambda i: i["price"],
        "updated": lambda i: i["updated"],
        "name": lambda i: i["name"],
    }.get(sort, lambda i: i["price"])
    items.sort(key=key)
    total = len(items)
    matched = sum(1 for i in items if i["our_price"])
    return {"items": items[:limit], "total": total, "matched": matched}


def overview_payload(conn):
    index, series = market_index(conn)
    products = products_payload(conn, limit=10000)
    items = products["items"]
    matched = [i for i in items if i["our_price"]]
    risk = [i for i in matched if i["delta"] is not None and i["delta"] < 0]
    b2b = [i for i in items if i["b2b"]]
    comps = competitors_payload(conn)
    cats = cat_stats(conn)
    scan = last_scan(conn)
    cur = current_snapshot()

    # позиционирование конкурентов
    positioning = [
        {"id": c["id"], "name": c["name"], "region": c["region"], "delta": c["avg_delta"], "positions": c["products"]}
        for c in comps if c["avg_delta"] is not None
    ]
    positioning.sort(key=lambda x: x["delta"])

    # расхождения
    below = sorted([i for i in matched if i["delta"] is not None and i["delta"] < 0], key=lambda i: i["delta"])[:6]
    above = sorted([i for i in matched if i["delta"] is not None and i["delta"] > 0], key=lambda i: -i["delta"])[:6]

    trend = None
    if len(series) >= 2:
        trend = series[-1]["index"] - series[0]["index"]

    tape = [
        {
            "comp": s["comp"],
            "title": s["title"],
            "detail": s["detail"],
            "delta": s["delta"],
            "type": s["type"],
            "at": s["at"],
        }
        for s in _signals(conn, limit=12)
    ]

    last_upd = max((i["updated"] for i in items), default="") or ""
    return {
        "kpi": {
            "index": index,
            "index_trend": trend,
            "positions": len(items),
            "matched": len(matched),
            "risk": len(risk),
            "b2b": len(b2b),
            "sources": len(comps),
            "sources_ok": sum(1 for c in comps if c["status"] == "ok"),
            "changes": scan["changed"] if scan else 0,
            "last_scan": (scan or {}).get("finished_at") or (scan or {}).get("started_at") or "",
            "last_scan_status": (scan or {}).get("status") or "idle",
        },
        "series": series,
        "positioning": positioning,
        "signals": _signals(conn, limit=6),
        "tape": tape,
        "competitors": comps,
        "categories": cats,
        "diff": {"below": below, "above": above},
        "scan": cur,
        "updated": last_upd,
    }


def product_detail(conn, pid: int) -> dict:
    row = conn.execute(
        "SELECT p.*, s.name AS comp_name, s.region AS comp_region, s.url AS comp_url"
        " FROM products p JOIN sources s ON s.id=p.source_id WHERE p.id=?", (pid,)
    ).fetchone()
    if not row:
        return {"error": "not found"}
    item = product_row(row)
    hist = conn.execute(
        "SELECT price, at FROM price_history WHERE product_id=? ORDER BY at", (pid,)
    ).fetchall()
    others = conn.execute(
        "SELECT p.*, s.name AS comp_name, s.region AS comp_region FROM products p"
        " JOIN sources s ON s.id=p.source_id WHERE p.cat=? AND p.id<>? AND p.active=1"
        " AND p.our_price IS NOT NULL ORDER BY p.price LIMIT 40",
        (row["cat"], pid),
    ).fetchall()
    b2b_page = conn.execute(
        "SELECT b2b FROM products WHERE source_id=? AND b2b<>'[]' LIMIT 20", (row["source_id"],)
    ).fetchall()
    tags = set()
    for b in b2b_page:
        for t in json.loads(b["b2b"] or "[]"):
            tags.add(t)
    return {
        "item": item,
        "competitor": {"name": row["comp_name"], "region": row["comp_region"], "url": row["comp_url"]},
        "history": [{"price": round(h["price"]), "at": h["at"]} for h in hist],
        "market": [product_row(r) for r in others],
        "b2b_site": sorted(tags),
    }


def sources_payload(conn):
    return {
        "sources": competitors_payload(conn),
        "queries": db.SEED_QUERIES,
        "scan": current_snapshot(),
        "last_scan": last_scan(conn),
        "limit": 12,
        "delay": 1.5,
    }


def search_payload(conn, q: str):
    q = (q or "").strip()
    if len(q) < 2:
        return {"products": [], "competitors": [], "signals": [], "q": q}
    ql = q.lower()
    products = products_payload(conn, q=q, limit=40)
    comps = [c for c in competitors_payload(conn) if ql in c["name"].lower() or ql in (c["region"] or "").lower()]
    sigs = [
        dict(r) for r in conn.execute(
            "SELECT * FROM signals WHERE lower(title) LIKE ? OR lower(detail) LIKE ? ORDER BY id DESC LIMIT 20",
            (f"%{ql}%", f"%{ql}%"),
        ).fetchall()
    ]
    queries = [s for s in db.SEED_QUERIES if ql in s["q"].lower()]
    return {"products": products, "competitors": comps, "signals": sigs, "queries": queries, "q": q}


# --------------------------------------------------------------------------
# Экспорт
# --------------------------------------------------------------------------
CSV_HEADERS = [
    "Конкурент", "Регион", "Позиция", "Категория", "Типоразмер", "Цена конкурента, ₽",
    "Аналог ФП", "Цена ФП, ₽", "Δ к нам, %", "Тип сопоставления", "B2B", "Обновлено", "Ссылка",
]


def products_csv(conn) -> str:
    data = products_payload(conn, limit=100000)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    w.writerow(CSV_HEADERS)
    for i in data["items"]:
        w.writerow([
            i["comp"], i["region"], i["name"], i["cat_name"], i["size"], i["price"],
            i["our_sku"], i["our_price"] or "", ("%.1f" % i["delta"]).replace(".", ",") if i["delta"] is not None else "",
            {"exact": "точный аналог", "typical": "типовой аналог"}.get(i["match_kind"], "нет"),
            ", ".join(i["b2b"]), i["updated"], i["url"],
        ])
    return "\ufeff" + buf.getvalue()


# --------------------------------------------------------------------------
# Отчёты
# --------------------------------------------------------------------------
KINDS = {
    "prices": "Ценовой срез рынка",
    "b2b": "B2B-конкуренты (УК / ТСЖ / МКД)",
    "dumping": "Демпинг и угрозы",
}


def _report_rows(conn, kind: str, items: list):
    """Плоские строки отчёта: заголовки + данные."""
    money = lambda v: f"{v:,.0f}".replace(",", " ") if v else ""  # noqa: E731
    d = lambda v: ("%.1f" % v).replace(".", ",") if v is not None else ""  # noqa: E731
    if kind == "dumping":
        head = ["Конкурент", "Позиция", "Цена конкурента, ₽", "Аналог ФП", "Цена ФП, ₽", "Δ, %"]
        rows = [[i["comp"], i["name"], money(i["price"]), i["our_sku"], money(i["our_price"]), d(i["delta"])] for i in items]
    elif kind == "b2b":
        head = ["Конкурент", "Позиция", "B2B-маркеры", "Цена конкурента, ₽", "Аналог ФП", "Цена ФП, ₽", "Δ, %"]
        rows = [[i["comp"], i["name"], ", ".join(i["b2b"]), money(i["price"]), i["our_sku"], money(i["our_price"]), d(i["delta"])] for i in items]
    else:
        head = ["Категория", "Конкурент", "Позиция", "Цена конкурента, ₽", "Аналог ФП", "Цена ФП, ₽", "Δ, %"]
        rows = [[i["cat_name"], i["comp"], i["name"], money(i["price"]), i["our_sku"], money(i["our_price"]), d(i["delta"])] for i in items]
    return head, rows


def build_report(conn, kind: str = "prices", period: str = "Последние 7 дней", fmt: str = "HTML") -> dict:
    from html import escape as _esc_html
    kind = kind if kind in KINDS else "prices"
    period_esc = _esc_html(period, quote=True)
    ov = overview_payload(conn)
    data = products_payload(conn, limit=100000)
    items = data["items"]

    if kind == "dumping":
        items = [i for i in items if i["delta"] is not None and i["delta"] < 0]
        items.sort(key=lambda i: i["delta"])
        cols = ["Конкурент", "Позиция", "Цена", "Аналог ФП", "Цена ФП", "Δ"]
    elif kind == "b2b":
        items = [i for i in items if i["b2b"]]
        items.sort(key=lambda i: (i["comp"], i["price"]))
        cols = ["Конкурент", "Позиция", "B2B-маркеры", "Цена", "Аналог ФП", "Δ"]
    else:
        items = [i for i in items if i["our_price"]]
        items.sort(key=lambda i: (i["cat"], i["comp"], i["price"]))
        cols = ["Категория", "Конкурент", "Позиция", "Цена", "Аналог ФП", "Цена ФП", "Δ"]

    head_cols, csv_rows = _report_rows(conn, kind, items)
    fmt = "CSV" if str(fmt).upper() == "CSV" else "HTML"

    def fmt_delta(d):
        if d is None:
            return "—"
        cls = "neg" if d < 0 else ("pos" if d > 0 else "")
        return f'<span class="{cls}">{d:+.1f} %</span>'.replace(".", ",")

    def _esc_cell(v):
        return _esc_html(str(v), quote=True)

    rows = []
    for i in items[:400]:
        money = lambda v: f"{v:,.0f}".replace(",", " ") if v else "—"  # noqa: E731
        if kind == "dumping":
            cells = [_esc_cell(i["comp"]), _esc_cell(i["name"]), money(i["price"]),
                     _esc_cell(i["our_sku"] or "—"), money(i["our_price"]), fmt_delta(i["delta"])]
        elif kind == "b2b":
            cells = [_esc_cell(i["comp"]), _esc_cell(i["name"]),
                     _esc_cell(", ".join(i["b2b"])), money(i["price"]),
                     _esc_cell(i["our_sku"] or "—"), fmt_delta(i["delta"])]
        else:
            cells = [_esc_cell(i["cat_name"]), _esc_cell(i["comp"]), _esc_cell(i["name"]),
                     money(i["price"]), _esc_cell(i["our_sku"] or "—"),
                     money(i["our_price"]), fmt_delta(i["delta"])]
        rows.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")

    index = ov["kpi"]["index"]
    title = f"{KINDS[kind]} · СЗФО"
    created = datetime.now().strftime("%d.%m.%Y %H:%M")
    cat_rows = "".join(
        f"<tr><td>{_esc_html(str(c['name']), quote=True)}</td><td class='n'>{c['count']}</td>"
        f"<td class='n'>{('{:,.0f}'.format(c['avg_market'])).replace(',', ' ') if c['avg_market'] else '—'}</td>"
        f"<td class='n'>{fmt_delta(c['delta'])}</td></tr>"
        for c in ov["categories"]
    )

    html = f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8">
<title>{title}</title>
<style>
 body{{font-family:Georgia,'Times New Roman',serif;color:#171A1D;margin:0;padding:36px 44px;background:#fff;font-size:12px}}
 .brand{{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:3px solid #D62B1F;padding-bottom:12px;margin-bottom:18px}}
 .brand b{{font:800 15px/1 Arial,sans-serif;letter-spacing:.16em}}
 .brand span{{font:400 9px/1 'Courier New',monospace;letter-spacing:.14em;color:#71766F;display:block;margin-top:6px}}
 h1{{font:700 22px/1.2 Arial,sans-serif;margin:0 0 6px}}
 h2{{font:700 13px/1.2 Arial,sans-serif;margin:26px 0 8px;text-transform:uppercase;letter-spacing:.08em}}
 .meta{{font:400 10px/1.5 'Courier New',monospace;color:#71766F}}
 table{{width:100%;border-collapse:collapse;margin-top:8px;font-size:11px}}
 th{{background:#F2F0EB;text-align:left;font:600 9px/1 Arial,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:#3C4147;padding:7px 8px;border-bottom:1px solid #D2CDC1}}
 td{{padding:6px 8px;border-bottom:1px solid #E2DED5;vertical-align:top}}
 td.n{{text-align:right;font-family:'Courier New',monospace}}
 .neg{{color:#A81D14;font-weight:700}} .pos{{color:#167A55;font-weight:700}}
 .kpis{{display:flex;gap:10px;margin:16px 0 4px}}
 .k{{flex:1;border:1px solid #E2DED5;padding:10px 12px;background:#F8F6F2}}
 .k i{{font:400 8.5px/1 'Courier New',monospace;letter-spacing:.1em;text-transform:uppercase;color:#71766F;font-style:normal}}
 .k b{{display:block;font:700 19px/1.2 Arial,sans-serif;margin-top:6px}}
 .k b small{{font-size:10px;font-weight:400;color:#71766F}}
 .note{{margin-top:22px;padding-top:10px;border-top:1px solid #E2DED5;font:400 9.5px/1.6 'Courier New',monospace;color:#71766F}}
 @media print{{body{{padding:0}}}}
</style></head><body>
<div class="brand">
  <div><b>ФАЙЕРПРОМ</b><span>КОНКУРЕНТНАЯ РАЗВЕДКА · СЗФО</span></div>
  <div class="meta" style="text-align:right">Отчёт №{conn.execute('SELECT COALESCE(MAX(id),0)+1 c FROM reports').fetchone()['c']}<br>{created} MSK</div>
</div>
<h1>{title}</h1>
<div class="meta">Период: {period_esc} · источников: {ov['kpi']['sources']} · позиций в базе: {ov['kpi']['positions']} · сопоставлено: {ov['kpi']['matched']}</div>

<div class="kpis">
  <div class="k"><i>Индекс цен рынка</i><b>{index if index else '—'}<small> из 100</small></b></div>
  <div class="k"><i>Ниже нашей цены</i><b>{ov['kpi']['risk']}<small> позиций</small></b></div>
  <div class="k"><i>B2B-позиции</i><b>{ov['kpi']['b2b']}<small> шт.</small></b></div>
  <div class="k"><i>Последний обход</i><b style="font-size:12px">{ov['kpi']['last_scan'] or '—'}</b></div>
</div>

<h2>Индекс по категориям</h2>
<table><thead><tr><th>Категория</th><th>Позиций</th><th>Средняя рынка, ₽</th><th>Δ к ФП</th></tr></thead>
<tbody>{cat_rows}</tbody></table>

<h2>Позиции — {len(items)}</h2>
<table><thead><tr>{''.join(f'<th>{c}</th>' for c in cols)}</tr></thead><tbody>{''.join(rows)}</tbody></table>

<div class="note">
Источник данных: автоматический обход каталогов конкурентов с соблюдением robots.txt.
Цены приведены «как на сайте» (базовая комплектация, самовывоз), без НДС и монтажа.
Позиции с отметкой «типовой аналог» сопоставлены с ФАЙЕРПРОМ по категории и конструктиву,
точные аналоги — по наименованию, артикулу и типоразмеру. Документ предназначен для внутреннего
конкурентного анализа. Сформирован автоматически {created}.
</div>
</body></html>"""

    payload = {"count": len(items), "index": index, "html": html}
    if fmt == "CSV":
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
        w.writerow([f"# {title} · {period} · {created}"])
        w.writerow(head_cols)
        w.writerows(csv_rows)
        payload["csv"] = "\ufeff" + buf.getvalue()

    cur = conn.execute(
        "INSERT INTO reports (kind,title,period,fmt,created_at,payload) VALUES (?,?,?,?,?,?)",
        (kind, title, period, fmt, db.now_iso(), json.dumps(payload, ensure_ascii=False)),
    )
    conn.commit()
    return {"id": cur.lastrowid, "title": title, "kind": kind, "period": period, "fmt": fmt,
            "count": len(items), "created_at": db.now_iso()}


def reports_payload(conn):
    out = []
    for r in conn.execute("SELECT id,kind,title,period,fmt,created_at,payload FROM reports ORDER BY id DESC").fetchall():
        try:
            pl = json.loads(r["payload"] or "{}")
        except Exception:
            pl = {}
        out.append({
            "id": r["id"], "kind": r["kind"], "title": r["title"], "period": r["period"],
            "fmt": r["fmt"], "created_at": r["created_at"], "count": pl.get("count", 0),
        })
    return out


def report_html(conn, rid: int) -> str:
    row = conn.execute("SELECT payload FROM reports WHERE id=?", (rid,)).fetchone()
    if not row:
        return ""
    try:
        return json.loads(row["payload"] or "{}").get("html", "")
    except Exception:
        return ""


def report_file(conn, rid: int):
    """Возвращает (содержимое, content-type, расширение) для скачивания."""
    row = conn.execute("SELECT fmt,payload FROM reports WHERE id=?", (rid,)).fetchone()
    if not row:
        return "", "", ""
    try:
        pl = json.loads(row["payload"] or "{}")
    except Exception:
        pl = {}
    if (row["fmt"] or "HTML").upper() == "CSV" and pl.get("csv"):
        return pl["csv"], "text/csv; charset=utf-8", "csv"
    return pl.get("html", ""), "text/html; charset=utf-8", "html"
