# -*- coding: utf-8 -*-
"""Обход источников: загрузка, извлечение, история цен, сигналы."""
from __future__ import annotations

import json
import threading
import traceback
from datetime import datetime

from . import db
from .extract import extract_products, page_region, page_text_signals, CATS
from .fetch import fetch, get_robots, robots_summary, normalize_url
from .match import match_product

_lock = threading.Lock()
CURRENT = None  # активный ScanJob


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


class ScanJob:
    def __init__(self, source_ids=None):
        self.id = None
        self.status = "running"          # running | done | stopped | error
        self.pct = 0
        self.label = "Подготовка"
        self.steps = [
            {"name": "Проверка robots.txt", "state": "wait"},
            {"name": "Загрузка каталогов", "state": "wait"},
            {"name": "Извлечение позиций", "state": "wait"},
            {"name": "Сопоставление с номенклатурой", "state": "wait"},
            {"name": "История цен и сигналы", "state": "wait"},
        ]
        self.log = []
        self.started = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.finished = None
        self.products_found = 0
        self.changed = 0
        self.sources_total = 0
        self.sources_done = 0
        self.source_ids = source_ids
        self.stop_flag = threading.Event()

    # ---------------------------------------------------------------- service
    def add_log(self, text: str, kind: str = "info") -> None:
        self.log.append({"t": _ts(), "text": text, "kind": kind})
        if len(self.log) > 400:
            self.log = self.log[-400:]

    def set_step(self, index: int, state: str) -> None:
        for i, s in enumerate(self.steps):
            if i < index and s["state"] not in ("done", "skip"):
                s["state"] = "done"
            elif i == index:
                s["state"] = state

    def progress(self, pct: float, label: str | None = None) -> None:
        self.pct = max(0, min(100, int(pct)))
        if label:
            self.label = label

    def snapshot(self) -> dict:
        return {
            "id": self.id,
            "status": self.status,
            "pct": self.pct,
            "label": self.label,
            "steps": self.steps,
            "log": self.log[-120:],
            "started": self.started,
            "finished": self.finished,
            "products_found": self.products_found,
            "changed": self.changed,
            "sources_total": self.sources_total,
            "sources_done": self.sources_done,
        }

    # ------------------------------------------------------------------- main
    def run(self) -> None:
        global CURRENT
        conn = db.connect()
        try:
            cur = conn.execute(
                "INSERT INTO scans (started_at,status,sources_total,log) VALUES (?,?,?,?)",
                (self.started, "running", 0, "[]"),
            )
            self.id = cur.lastrowid
            conn.commit()

            if self.source_ids:
                ph = ",".join("?" for _ in self.source_ids)
                sources = conn.execute(
                    f"SELECT * FROM sources WHERE id IN ({ph}) ORDER BY id", self.source_ids
                ).fetchall()
            else:
                sources = conn.execute("SELECT * FROM sources ORDER BY id").fetchall()
            self.sources_total = len(sources)
            self.add_log(f"Запуск обхода: источников {len(sources)}", "head")

            our_list = db.our_prices(conn)
            total_items = 0
            new_items = 0

            for idx, src in enumerate(sources):
                if self.stop_flag.is_set():
                    self.status = "stopped"
                    self.add_log("Остановлено пользователем", "warn")
                    break
                base_pct = idx / max(1, len(sources)) * 100
                self.progress(base_pct, f"Источник {idx + 1} / {len(sources)}: {src['name']}")

                self.set_step(0, "run")
                robots = get_robots(src["url"])
                allowed = robots.allows(src["url"])
                self.add_log(
                    f"{src['name']}: robots.txt — {robots_summary(robots, src['url'])}",
                    "ok" if allowed else "err",
                )
                if not allowed:
                    conn.execute(
                        "UPDATE sources SET status=?, robots_state=?, last_scan=?, error=? WHERE id=?",
                        ("robots", "обход запрещён", db.now_iso(), "robots.txt запрещает обход", src["id"]),
                    )
                    conn.commit()
                    self.sources_done += 1
                    continue

                self.set_step(1, "run")
                res = fetch(src["url"])
                if not res.ok:
                    self.add_log(f"{src['name']}: ошибка загрузки — {res.error or res.status}", "err")
                    conn.execute(
                        "UPDATE sources SET status=?, http_status=?, error=?, last_scan=?, robots_state=? WHERE id=?",
                        ("error", res.status or 0, (res.error or f"HTTP {res.status}")[:200],
                         db.now_iso(), robots_summary(robots, src["url"]), src["id"]),
                    )
                    conn.commit()
                    db.log_signal(conn, "error", f"Источник недоступен: {src['name']}",
                                  res.error or f"HTTP {res.status}", src["name"])
                    conn.commit()
                    self.sources_done += 1
                    continue

                self.add_log(
                    f"{src['name']}: HTTP {res.status}, {round(res.bytes_ / 1024)} КБ за {res.elapsed_ms} мс",
                    "ok",
                )

                self.set_step(2, "run")
                items = extract_products(res.text, src["url"])
                region = page_region(res.text) or src["region"]
                page_b2b = page_text_signals(res.text)
                self.add_log(f"{src['name']}: найдено позиций — {len(items)}", "ok" if items else "warn")

                self.set_step(3, "run")
                had_products = conn.execute(
                    "SELECT COUNT(*) c FROM products WHERE source_id=?", (src["id"],)
                ).fetchone()["c"] > 0
                seen_names = set()
                src_changed = 0
                for it in items:
                    if self.stop_flag.is_set():
                        break
                    name = it.name[:220]
                    seen_names.add(name)
                    mm = match_product({"name": name, "cat": it.cat, "size": it.size, "price": it.price}, our_list)
                    matched = {"price": mm["price"], "sku": mm["sku"], "name": mm["name"]} if mm["sku"] else None
                    score = mm["score"]
                    mkind = mm["kind"]
                    mseg = mm.get("seg", "")
                    b2b = sorted(set(it.b2b))[:5]
                    row = conn.execute(
                        "SELECT * FROM products WHERE source_id=? AND name=?", (src["id"], name)
                    ).fetchone()
                    ts = db.now_iso()
                    if row is None:
                        c = conn.execute(
                            "INSERT INTO products (source_id,name,url,image,sku,cat,size,price,price_prev,price_old,"
                            "our_price,our_sku,our_name,match_score,match_kind,match_seg,b2b,first_seen,last_seen,updated_at,active)"
                            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
                            (src["id"], name, it.url, it.image, it.sku, it.cat, it.size, it.price, None,
                             it.price_old, matched["price"] if matched else None,
                             matched["sku"] if matched else None, matched["name"] if matched else None,
                             score, mkind, mseg, json.dumps(b2b, ensure_ascii=False), ts, ts, ts),
                        )
                        pid = c.lastrowid
                        conn.execute(
                            "INSERT INTO price_history (product_id,price,at) VALUES (?,?,?)",
                            (pid, it.price, ts),
                        )
                        if had_products:
                            # новый товар в уже известном каталоге — это сигнал;
                            # первый обход источника считается базовым и не шумит в ленте
                            db.log_signal(
                                conn, "new",
                                f"{src['name']}: новая позиция {name[:60]}",
                                f"{it.price:,.0f} ₽".replace(",", " "),
                                src["name"], pid, None,
                            )
                        new_items += 1
                        src_changed += 1
                    else:
                        total_items += 1
                        old_price = row["price"] or 0
                        new_price = it.price or old_price
                        changed_pct = (
                            (new_price - old_price) / old_price * 100 if old_price else 0
                        )
                        if old_price and abs(changed_pct) >= 0.5:
                            conn.execute(
                                "UPDATE products SET price=?, price_prev=?, price_old=?, updated_at=?,"
                                " last_seen=?, active=1, url=?,"
                                " image=CASE WHEN ?='' THEN image ELSE ? END,"
                                " cat=COALESCE(?, cat), size=COALESCE(NULLIF(?, ''), size), sku=COALESCE(NULLIF(?, ''), sku),"
                                " our_price=?, our_sku=?, our_name=?, match_score=?, match_kind=?, match_seg=?, b2b=? WHERE id=?",
                                (new_price, old_price, it.price_old, ts, ts, it.url, it.image, it.image,
                                 getattr(it, "cat", None), getattr(it, "size", ""), getattr(it, "sku", ""),
                                 matched["price"] if matched else row["our_price"],
                                 matched["sku"] if matched else row["our_sku"],
                                 matched["name"] if matched else row["our_name"],
                                 score if matched else row["match_score"], mkind, mseg,
                                 json.dumps(b2b, ensure_ascii=False), row["id"]),
                            )
                            conn.execute(
                                "INSERT INTO price_history (product_id,price,at) VALUES (?,?,?)",
                                (row["id"], new_price, ts),
                            )
                            db.log_signal(
                                conn,
                                "price_down" if changed_pct < 0 else "price_up",
                                f"{src['name']}: {name[:70]}",
                                f"{old_price:,.0f} → {new_price:,.0f} ₽ ({changed_pct:+.1f}%)".replace(",", " "),
                                src["name"], row["id"], round(changed_pct, 1),
                            )
                            self.changed += 1
                            src_changed += 1
                        else:
                            conn.execute(
                                "UPDATE products SET last_seen=?, active=1, price_old=?,"
                                " url=?, image=CASE WHEN ?='' THEN image ELSE ? END,"
                                " cat=COALESCE(?, cat), size=COALESCE(NULLIF(?, ''), size), sku=COALESCE(NULLIF(?, ''), sku),"
                                " our_price=?, our_sku=?, our_name=?, match_score=?, match_kind=?, match_seg=?, b2b=? WHERE id=?",
                                (ts, it.price_old, it.url, it.image, it.image,
                                 getattr(it, "cat", None), getattr(it, "size", ""), getattr(it, "sku", ""),
                                 matched["price"] if matched else row["our_price"],
                                 matched["sku"] if matched else row["our_sku"],
                                 matched["name"] if matched else row["our_name"],
                                 score if matched else row["match_score"], mkind, mseg,
                                 json.dumps(b2b, ensure_ascii=False), row["id"]),
                            )
                # позиции, исчезнувшие из каталога
                gone = conn.execute(
                    "SELECT id, name FROM products WHERE source_id=? AND active=1", (src["id"],)
                ).fetchall()
                for g in gone:
                    if g["name"] not in seen_names:
                        conn.execute("UPDATE products SET active=0 WHERE id=?", (g["id"],))
                n_active = conn.execute(
                    "SELECT COUNT(*) c FROM products WHERE source_id=? AND active=1", (src["id"],)
                ).fetchone()["c"]
                conn.execute(
                    "UPDATE sources SET status=?, http_status=?, elapsed_ms=?, products_count=?,"
                    " last_scan=?, last_ok=?, error='', robots_state=?, region=?, b2b=? WHERE id=?",
                    ("ok", res.status, res.elapsed_ms, n_active, db.now_iso(), db.now_iso(),
                     robots_summary(robots, src["url"]), region,
                     json.dumps(page_b2b, ensure_ascii=False), src["id"]),
                )
                if not had_products and n_active:
                    db.log_signal(
                        conn, "info", f"Источник подключён: {src['name']}",
                        f"{n_active} позиций в базе, регион: {region or '—'}", src["name"],
                    )
                conn.commit()
                self.sources_done += 1
                if src_changed:
                    self.add_log(f"{src['name']}: новых/изменённых позиций — {src_changed}", "ok")

            self.set_step(4, "run")
            if self.status != "stopped":
                self.status = "done"
            self.progress(100, "Готово" if self.status == "done" else "Остановлено")
            for s in self.steps:
                if s["state"] == "run":
                    s["state"] = "done"
            self.products_found = total_items + new_items
            self.finished = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.add_log(
                f"Завершено: позиций обработано {total_items + new_items}, новых {new_items},"
                f" изменений {self.changed}",
                "head",
            )
            conn.execute(
                "UPDATE scans SET finished_at=?, status=?, sources_total=?, sources_done=?,"
                " products_found=?, changed=?, log=? WHERE id=?",
                (self.finished, self.status, self.sources_total, self.sources_done,
                 total_items + new_items, self.changed, json.dumps(self.log[-200:], ensure_ascii=False), self.id),
            )
            conn.commit()
        except Exception as e:  # noqa: BLE001
            self.status = "error"
            self.label = "Ошибка обхода"
            self.add_log(f"Сбой: {type(e).__name__}: {e}", "err")
            self.add_log(traceback.format_exc()[-400:], "err")
            try:
                conn.execute(
                    "UPDATE scans SET finished_at=?, status='error', error=? WHERE id=?",
                    (db.now_iso(), str(e)[:300], self.id),
                )
                conn.commit()
            except Exception:
                pass
        finally:
            conn.close()
            self.finished = self.finished or datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def start_scan(source_ids=None) -> dict:
    """Запускает обход в фоновом потоке. Возвращает начальный снимок."""
    global CURRENT
    with _lock:
        if CURRENT is not None and CURRENT.status == "running":
            return {"ok": False, "error": "Обход уже выполняется", "scan": CURRENT.snapshot()}
        job = ScanJob(source_ids)
        CURRENT = job
    t = threading.Thread(target=job.run, name="razvedka-scan", daemon=True)
    t.start()
    # дождёмся присвоения id
    for _ in range(30):
        if job.id:
            break
        threading.Event().wait(0.05)
    return {"ok": True, "scan": job.snapshot()}


def is_running() -> bool:
    with _lock:
        job = CURRENT
    return job is not None and job.status == "running"


def current_snapshot() -> dict:
    with _lock:
        job = CURRENT
    if job is None:
        return {"status": "idle", "pct": 0, "label": "Обход не запускался", "steps": [], "log": []}
    return job.snapshot()


def stop_scan() -> dict:
    with _lock:
        job = CURRENT
    if job is None or job.status != "running":
        return {"ok": False, "error": "Нет активного обхода"}
    job.stop_flag.set()
    job.label = "Останавливаем…"
    return {"ok": True}


def last_scan(conn) -> dict | None:
    row = conn.execute("SELECT * FROM scans ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        d["log"] = json.loads(d.get("log") or "[]")
    except Exception:
        d["log"] = []
    return d


def quick_parse(url: str) -> dict:
    """Разовый разбор каталога без сохранения источника (для превью)."""
    url = normalize_url(url)
    robots = get_robots(url)
    allowed = robots.allows(url)
    out = {
        "url": url,
        "robots": robots_summary(robots, url),
        "allowed": allowed,
        "items": [],
        "error": "",
        "region": "",
    }
    if not allowed:
        out["error"] = "robots.txt запрещает обход этой страницы"
        return out
    res = fetch(url)
    if not res.ok:
        out["error"] = res.error or f"HTTP {res.status}"
        return out
    items = extract_products(res.text, url)
    out["items"] = [i.to_dict() for i in items[:12]]
    out["total"] = len(items)
    out["region"] = page_region(res.text)
    out["status"] = res.status
    out["bytes"] = res.bytes_
    out["items"] = [
        {**d, "cat_name": CATS[d["cat"]] if 0 <= d["cat"] < len(CATS) else ""} for d in out["items"]
    ]
    return out
