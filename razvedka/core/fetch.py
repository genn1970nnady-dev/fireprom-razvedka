# -*- coding: utf-8 -*-
"""
Сетевой слой: вежливые HTTP-запросы, разбор robots.txt (RFC 9309),
ограничение частоты обращений к домену.
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit, urlunsplit, quote

import requests

USER_AGENT = (
    "Mozilla/5.0 (compatible; FayerpromRazvedka/1.0; "
    "+https://fayerprom.ru/robots-policy)"
)
ROBOTS_AGENT_TOKEN = "fayerprom-razvedka"
MIN_INTERVAL = 1.5  # секунд между запросами к одному домену
TIMEOUT = 25

_lock = threading.Lock()
_last_hit: dict = {}


@dataclass
class FetchResult:
    url: str
    final_url: str = ""
    status: int = 0
    text: str = ""
    error: str = ""
    elapsed_ms: int = 0
    bytes_: int = 0

    @property
    def ok(self) -> bool:
        return self.status == 200 and bool(self.text)


def normalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    parts = urlsplit(url)
    path = quote(parts.path or "/", safe="/%:@&=+$,-_.!~*'()[]")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, ""))


def host_of(url: str) -> str:
    try:
        return urlsplit(url).netloc.lower()
    except Exception:
        return ""


def _throttle(host: str) -> None:
    if not host:
        return
    with _lock:
        now = time.time()
        last = _last_hit.get(host, 0)
        wait = MIN_INTERVAL - (now - last)
        if wait > 0:
            time.sleep(wait)
        _last_hit[host] = time.time()


_session = requests.Session()
_session.headers.update(
    {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.7",
        "Accept-Encoding": "gzip, deflate",
    }
)


def fetch(url: str, timeout: int = TIMEOUT, throttle: bool = True) -> FetchResult:
    """Загружает страницу и возвращает текст (с определением кодировки)."""
    url = normalize_url(url)
    res = FetchResult(url=url)
    if not url:
        res.error = "Пустой URL"
        return res
    if throttle:
        _throttle(host_of(url))
    t0 = time.time()
    try:
        r = _session.get(url, timeout=timeout, allow_redirects=True)
        res.status = r.status_code
        res.final_url = r.url
        res.bytes_ = len(r.content or b"")
        if r.encoding is None or r.encoding.lower() in ("iso-8859-1", "ascii"):
            r.encoding = r.apparent_encoding or "utf-8"
        res.text = r.text or ""
        if r.status_code >= 400:
            res.error = f"HTTP {r.status_code}"
    except requests.exceptions.Timeout:
        res.error = "Таймаут соединения"
    except requests.exceptions.SSLError:
        res.error = "Ошибка SSL-сертификата"
    except requests.exceptions.ConnectionError:
        res.error = "Сайт недоступен (DNS / соединение)"
    except Exception as e:  # noqa: BLE001
        res.error = f"{type(e).__name__}: {e}"[:160]
    res.elapsed_ms = int((time.time() - t0) * 1000)
    return res


# --------------------------------------------------------------------------
# robots.txt
# --------------------------------------------------------------------------
@dataclass
class Robots:
    origin: str = ""
    raw: str = ""
    groups: list = field(default_factory=list)
    fetched: bool = False
    error: str = ""
    crawl_delay: float = MIN_INTERVAL

    def allows(self, url: str, agent: str = ROBOTS_AGENT_TOKEN) -> bool:
        if not self.fetched or not self.groups:
            return True  # robots.txt отсутствует — обход разрешён
        path = urlsplit(url).path or "/"
        if urlsplit(url).query:
            path += "?" + urlsplit(url).query
        our = _norm_agent(agent)
        rules = []
        for g in self.groups:
            agents = ["*" if a.strip() == "*" else _norm_agent(a) for a in g["agents"]]
            # группа подходит, если в ней наш агент (в любой записи) или «*»
            specific = any(a and a != "*" and (a in our or our in a) for a in agents)
            if specific or "*" in agents:
                for r in g["rules"]:
                    rules.append((r["type"], r["path"], 1 if specific else 0))
        if not rules:
            return True
        # специфичные для нашего агента группы имеют приоритет
        top = max(r[2] for r in rules)
        rules = [r for r in rules if r[2] == top]
        best = None
        for typ, pat, _ in rules:
            if not pat:
                continue
            if _match(path, pat):
                if best is None or len(pat) > len(best[1]) or (
                    len(pat) == len(best[1]) and typ == "allow"
                ):
                    best = (typ, pat)
        return True if best is None else best[0] == "allow"


def _norm_agent(name: str) -> str:
    """Нормализация имени агента: FayerpromRazvedka == fayerprom-razvedka."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def _match(path: str, pattern: str) -> bool:
    anchored = pattern.endswith("$")
    p = pattern[:-1] if anchored else pattern
    regex = "^" + re.escape(p).replace(r"\*", ".*") + ("$" if anchored else "")
    try:
        return re.match(regex, path) is not None
    except re.error:
        return False


def parse_robots(txt: str) -> list:
    groups = []
    cur = None
    for raw in (txt or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, val = line.split(":", 1)
        key, val = key.strip().lower(), val.strip()
        if key == "user-agent":
            if cur is None or cur["rules"]:
                cur = {"agents": [], "rules": [], "crawl_delay": None}
                groups.append(cur)
            cur["agents"].append(val.lower())
        elif key in ("disallow", "allow") and cur is not None:
            cur["rules"].append({"type": key, "path": val})
        elif key == "crawl-delay" and cur is not None:
            try:
                cur["crawl_delay"] = float(val.replace(",", "."))
            except ValueError:
                pass
    return groups


_robots_cache: dict = {}
_robots_lock = threading.Lock()


def get_robots(url: str, use_cache: bool = True) -> Robots:
    parts = urlsplit(normalize_url(url))
    origin = f"{parts.scheme}://{parts.netloc}"
    if use_cache:
        with _robots_lock:
            if origin in _robots_cache:
                return _robots_cache[origin]
    rb = Robots(origin=origin)
    res = fetch(origin + "/robots.txt", timeout=12, throttle=False)
    if res.status == 200 and res.text.strip():
        rb.raw = res.text[:200_000]
        rb.groups = parse_robots(rb.raw)
        rb.fetched = True
        for g in rb.groups:
            if g.get("crawl_delay"):
                rb.crawl_delay = max(rb.crawl_delay, min(g["crawl_delay"], 10.0))
    elif res.status and res.status != 200:
        rb.fetched = False
        rb.error = f"robots.txt: HTTP {res.status}"
    else:
        rb.fetched = False
        rb.error = res.error or "robots.txt недоступен"
    with _robots_lock:
        _robots_cache[origin] = rb
    return rb


def robots_summary(robots: Robots, page_url: str) -> str:
    """Человекочитаемый статус robots.txt для интерфейса."""
    if not robots.fetched:
        return "нет файла — обход разрешён"
    allowed = robots.allows(page_url)
    return "обход разрешён" if allowed else "обход запрещён правилами"
