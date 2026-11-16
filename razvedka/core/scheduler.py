# -*- coding: utf-8 -*-
"""
Планировщик обходов.

Без него «мониторинг» — это снимок по нажатию кнопки. Планировщик проверяет
частоту обхода каждого источника (`sources.freq`) и запускает общий обход,
когда подходит срок. Работает в фоновом потоке внутри процесса сервера:
внешний cron не нужен, но при перезапуске сервера таймеры пересчитываются
от `sources.last_scan` — то есть пропущенные обходы догоняются.
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta

from . import db

FREQ_HOURS = {
    "Каждые 6 часов": 6,
    "Каждый день": 24,
    "Раз в неделю": 168,
    "Вручную": None,  # автозапуск отключён для источника
}

TICK_SECONDS = 30
_stop = threading.Event()
_thread = None


def parse_ts(value: str):
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


def source_due(src, now: datetime | None = None):
    """Возвращает (срок наступил, момент следующего обхода) для источника."""
    hours = FREQ_HOURS.get(src["freq"] or "Вручную")
    if not hours:
        return False, None
    now = now or datetime.now()
    last = parse_ts(src["last_scan"])
    if last is None:
        return True, now  # ещё ни разу не обходился
    next_run = last + timedelta(hours=hours)
    return next_run <= now, next_run


def next_run_of(src, now: datetime | None = None):
    """Момент следующего обхода для интерфейса (None — автозапуск выключен)."""
    hours = FREQ_HOURS.get(src["freq"] or "Вручную")
    if not hours:
        return None
    last = parse_ts(src["last_scan"])
    if last is None:
        return datetime.now().strftime("%Y-%m-%d %H:%M")
    return (last + timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")


def state(conn) -> dict:
    enabled = db.get_setting(conn, "scheduler_enabled", True) is not False
    rows = conn.execute("SELECT * FROM sources ORDER BY id").fetchall()
    now = datetime.now()
    sources = []
    for s in rows:
        next_run = next_run_of(s, now)
        sources.append({
            "id": s["id"],
            "name": s["name"],
            "freq": s["freq"],
            "last_scan": s["last_scan"],
            "next_run": next_run,
            "auto": next_run is not None,
        })
    upcoming = [s["next_run"] for s in sources if s["next_run"]]
    return {
        "enabled": enabled,
        "tick_seconds": TICK_SECONDS,
        "sources": sources,
        "next_run": min(upcoming) if upcoming else None,
        "auto_sources": sum(1 for s in sources if s["auto"]),
    }


def due_source_ids(conn, now: datetime | None = None) -> list:
    """Источники, у которых наступил срок обхода."""
    now = now or datetime.now()
    out = []
    for s in conn.execute("SELECT * FROM sources").fetchall():
        due, _ = source_due(s, now)
        if due:
            out.append(s["id"])
    return out


def set_enabled(conn, value: bool) -> None:
    db.set_setting(conn, "scheduler_enabled", bool(value))
    conn.commit()


def loop() -> None:
    """Фоновый цикл планировщика: раз в TICK_SECONDS проверяет сроки."""
    from . import scan  # локальный импорт, чтобы не было циклической зависимости

    while not _stop.is_set():
        try:
            conn = db.connect()
            try:
                enabled = db.get_setting(conn, "scheduler_enabled", True) is not False
                if enabled and not scan.is_running():
                    due = due_source_ids(conn)
                    if due:
                        scan.start_scan(due)
            finally:
                conn.close()
        except Exception as e:  # noqa: BLE001 — планировщик не должен падать
            print(f"[scheduler] ошибка: {type(e).__name__}: {e}", flush=True)
        _stop.wait(TICK_SECONDS)


def start() -> None:
    global _thread
    if _thread is not None and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=loop, name="razvedka-scheduler", daemon=True)
    _thread.start()
    print(f"[scheduler] запущен, проверка каждые {TICK_SECONDS} с", flush=True)


def stop() -> None:
    _stop.set()
