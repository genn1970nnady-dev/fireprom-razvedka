/* Локальный API приложения: обход конкурентов, агрегаты, отчёты — без сервера.
 *
 * Заменяет core/api.py, core/scan.py и HTTP-роутер server.py.
 * Сеть — через мост RZBridge (Java: HttpURLConnection, без CORS);
 * без моста (браузер/тесты) используется fetch, если он есть.
 */
(function (root) {
  "use strict";

  var S = root.RZ.store, E = root.RZ.extract, M = root.RZ.match, Rb = root.RZ.robots;
  var D = root.RZ.discover;
  var CATS = E.CATS;
  var DELAY_MS = root.RZ_DELAY_MS != null ? root.RZ_DELAY_MS : 1500; // пауза между запросами к одному хосту
  var MAX_HTML = 4 * 1024 * 1024;

  function db() { return S.open(); }

  // ------------------------------------------------------------------ сеть
  var lastHostHit = {};

  function hostOf(url) {
    try { return new URL(url).host; } catch (e) { return url; }
  }

  function sleep(ms) {
    return new Promise(function (r) { setTimeout(r, ms); });
  }

  function bridgeReady() {
    var b = root.RZBridge;
    return !!(b && typeof b.queue === "function" && typeof b.take === "function");
  }

  function nativeFetch(url) {
    if (bridgeReady()) {
      return new Promise(function (resolve) {
        var id;
        try { id = root.RZBridge.queue(url); } catch (e) {
          resolve({ status: 0, body: "", error: String(e) });
          return;
        }
        var tries = 0;
        (function poll() {
          var raw = "";
          try { raw = root.RZBridge.take(id); } catch (e) { raw = ""; }
          if (raw) {
            var res;
            try { res = JSON.parse(raw); } catch (e2) { res = { status: 0, error: "битый ответ моста" }; }
            resolve(res);
            return;
          }
          if (++tries > 400) { resolve({ status: 0, body: "", error: "таймаут" }); return; }
          setTimeout(poll, 100);
        })();
      });
    }
    if (typeof root.fetch === "function") {
      return root.fetch(url, { headers: { "Accept": "text/html,*/*" } }).then(function (r) {
        return r.text().then(function (t) { return { status: r.status, body: t }; });
      }).catch(function (e) { return { status: 0, body: "", error: String(e) }; });
    }
    return Promise.resolve({ status: 0, body: "", error: "нет доступа к сети" });
  }

  function get(url) {
    var host = hostOf(url);
    var wait = Math.max(0, (lastHostHit[host] || 0) + DELAY_MS - Date.now());
    return sleep(wait).then(function () {
      lastHostHit[host] = Date.now();
      var t0 = Date.now();
      return nativeFetch(url).then(function (res) {
        res.ms = Date.now() - t0;
        res.body = (res.body || "").slice(0, MAX_HTML);
        return res;
      });
    });
  }

  // ------------------------------------------------------------- позиции
  function sourcesById() {
    var map = {};
    db().sources.forEach(function (s) { map[s.id] = s; });
    return map;
  }

  function productRow(p) {
    var src = sourcesById()[p.source_id] || { name: "", region: "" };
    return {
      id: p.id, name: p.name, url: p.url || "", image: p.image || "",
      comp: src.name, comp_id: p.source_id, region: src.region || "",
      cat: p.cat, cat_name: CATS[p.cat] || "", size: p.size || "",
      price: p.price ? Math.round(p.price) : 0,
      price_prev: p.price_prev ? Math.round(p.price_prev) : null,
      price_old: p.price_old ? Math.round(p.price_old) : null,
      our_price: p.our_price ? Math.round(p.our_price) : null,
      our_sku: p.our_sku || "", our_name: p.our_name || "",
      match_kind: p.match_kind || "none", match_seg: p.match_seg || "",
      match_score: p.match_score, delta: S.delta(p.price, p.our_price),
      b2b: p.b2b || [], watch: !!p.watch,
      updated: p.updated_at || p.last_seen || "", sku: p.sku || ""
    };
  }

  function activeRows() {
    return db().products.filter(function (p) { return p.active !== 0; });
  }

  function productsPayload(opts) {
    opts = opts || {};
    var items = activeRows().map(productRow);
    var q = (opts.q || "").toLowerCase();
    if (q) {
      items = items.filter(function (i) {
        return i.name.toLowerCase().indexOf(q) >= 0 ||
               i.comp.toLowerCase().indexOf(q) >= 0 ||
               i.b2b.join(" ").toLowerCase().indexOf(q) >= 0 ||
               (i.our_sku || "").toLowerCase().indexOf(q) >= 0;
      });
    }
    if (opts.cat != null && String(opts.cat) !== "all" && opts.cat !== "") {
      items = items.filter(function (i) { return String(i.cat) === String(opts.cat); });
    }
    if (opts.comp != null && String(opts.comp) !== "all" && opts.comp !== "") {
      items = items.filter(function (i) { return String(i.comp_id) === String(opts.comp); });
    }
    if (opts.region != null && String(opts.region) !== "all" && opts.region !== "") {
      items = items.filter(function (i) { return i.region === opts.region; });
    }
    if (opts.watch) items = items.filter(function (i) { return i.watch; });

    var key = ({
      "delta-asc": function (i) { return [i.delta == null ? 1 : 0, i.delta || 0]; },
      "delta-desc": function (i) { return [i.delta == null ? 1 : 0, -(i.delta || 0)]; },
      "price-desc": function (i) { return -i.price; },
      "price-asc": function (i) { return i.price; },
      "updated": function (i) { return i.updated; },
      "name": function (i) { return i.name; }
    })[opts.sort] || function (i) { return i.price; };
    items.sort(function (a, b) {
      var ka = key(a), kb = key(b);
      if (Array.isArray(ka)) {
        if (ka[0] !== kb[0]) return ka[0] - kb[0];
        return ka[1] - kb[1];
      }
      return ka < kb ? -1 : ka > kb ? 1 : 0;
    });
    var limit = opts.limit == null ? 400 : parseInt(opts.limit, 10) || 400;
    var offset = parseInt(opts.offset || 0, 10) || 0;
    return {
      items: items.slice(offset, offset + limit),
      total: items.length,
      matched: items.filter(function (i) { return i.our_price; }).length
    };
  }

  function competitorsPayload() {
    var out = [];
    db().sources.slice().sort(function (a, b) { return a.id - b.id; }).forEach(function (s) {
      var rows = activeRows().filter(function (p) { return p.source_id === s.id; });
      var prices = rows.map(function (r) { return r.price; }).filter(Boolean);
      var deltas = rows.map(function (r) { return S.delta(r.price, r.our_price); })
                       .filter(function (v) { return v != null; });
      var b2bCount = rows.filter(function (r) { return (r.b2b || []).length; }).length;
      var avg = deltas.length
        ? Math.round((deltas.reduce(function (a, b) { return a + b; }, 0) / deltas.length) * 10) / 10
        : null;
      out.push({
        id: s.id, name: s.name, url: s.url, region: s.region || "", cat: s.cat,
        freq: s.freq, status: s.status, robots_state: s.robots_state || "",
        http_status: s.http_status || 0, elapsed_ms: s.elapsed_ms || 0,
        products: rows.length,
        avg_price: prices.length ? Math.round(S.median(prices)) : null,
        avg_delta: avg,
        b2b_share: rows.length ? Math.round((b2bCount / rows.length) * 100) : 0,
        b2b: s.b2b || [], last_scan: s.last_scan || "", last_ok: s.last_ok || "",
        error: s.error || ""
      });
    });
    return out;
  }

  function catStats() {
    var rows = activeRows().filter(function (p) { return p.price > 0; });
    return CATS.map(function (name, i) {
      var sub = rows.filter(function (p) { return p.cat === i; });
      if (!sub.length) {
        return { cat: i, name: name, count: 0, avg_market: 0, avg_our: 0, avg_delta: null, delta: null };
      }
      var deltas = sub.map(function (p) { return S.delta(p.price, p.our_price); })
                      .filter(function (v) { return v != null; });
      var our = sub.map(function (p) { return p.our_price; }).filter(Boolean);
      var d = deltas.length ? S.round1(S.median(deltas)) : null;
      return {
        cat: i, name: name, count: sub.length,
        avg_market: Math.round(S.median(sub.map(function (p) { return p.price; }))),
        avg_our: our.length ? Math.round(S.median(our)) : 0,
        avg_delta: d, delta: d
      };
    });
  }

  function marketIndex() {
    var rows = activeRows().filter(function (p) { return p.price > 0 && p.our_price > 0; });
    if (!rows.length) return { index: null, series: [] };
    var index = Math.round(S.median(rows.map(function (p) { return p.price / p.our_price; })) * 100);

    var byId = {};
    db().products.forEach(function (p) { byId[p.id] = p; });
    var byDate = {};
    db().history.forEach(function (h) {
      var p = byId[h.product_id];
      if (!p || !p.our_price || p.active === 0) return;
      var d = String(h.at).slice(0, 10);
      byDate[d] = byDate[d] || { sum: 0, n: 0 };
      byDate[d].sum += h.price / p.our_price;
      byDate[d].n += 1;
    });
    var series = Object.keys(byDate).sort().map(function (d) {
      return { date: d, index: Math.round((byDate[d].sum / byDate[d].n) * 100) };
    });
    if (!series.length) {
      series = [{ date: S.nowIso().slice(0, 10), index: index }];
    }
    return { index: index, series: series };
  }

  function lastScan() {
    var scans = db().scans;
    return scans.length ? scans[scans.length - 1] : null;
  }

  function overviewPayload() {
    var data = productsPayload({ limit: 100000 });
    var items = data.items;
    var matched = items.filter(function (i) { return i.our_price; });
    var risk = matched.filter(function (i) { return i.delta != null && i.delta < 0; });
    var b2b = items.filter(function (i) { return (i.b2b || []).length; });
    var comps = competitorsPayload();
    var mi = marketIndex();
    var scan = lastScan();
    var signals = db().signals.slice(0, 12);

    var positioning = comps.filter(function (c) { return c.avg_delta != null; })
      .map(function (c) {
        return { id: c.id, name: c.name, region: c.region, delta: c.avg_delta, positions: c.products };
      })
      .sort(function (a, b) { return a.delta - b.delta; });

    var below = matched.filter(function (i) { return i.delta != null && i.delta < 0; })
      .sort(function (a, b) { return a.delta - b.delta; }).slice(0, 6);
    var above = matched.filter(function (i) { return i.delta != null && i.delta > 0; })
      .sort(function (a, b) { return b.delta - a.delta; }).slice(0, 6);

    var trend = null;
    if (mi.series.length >= 2) trend = mi.series[mi.series.length - 1].index - mi.series[0].index;

    var lastUpd = items.reduce(function (acc, i) { return i.updated > acc ? i.updated : acc; }, "");

    return {
      kpi: {
        index: mi.index, index_trend: trend, positions: items.length, matched: matched.length,
        risk: risk.length, b2b: b2b.length, sources: comps.length,
        sources_ok: comps.filter(function (c) { return c.status === "ok"; }).length,
        changes: scan ? scan.changed : 0,
        last_scan: scan ? (scan.finished_at || scan.started_at) : "",
        last_scan_status: scan ? scan.status : "idle"
      },
      series: mi.series,
      positioning: positioning,
      signals: db().signals.slice(0, 6),
      tape: signals.map(function (s) {
        return { comp: s.comp, title: s.title, detail: s.detail, delta: s.delta, type: s.type, at: s.at };
      }),
      competitors: comps,
      categories: catStats(),
      diff: { below: below, above: above },
      scan: scanSnapshot(),
      updated: lastUpd
    };
  }

  function productDetail(id) {
    id = parseInt(id, 10);
    var p = null;
    activeRows().forEach(function (x) { if (x.id === id) p = x; });
    if (!p) return null;
    var item = productRow(p);
    var src = sourcesById()[p.source_id] || {};
    var hist = db().history.filter(function (h) { return h.product_id === id; })
      .sort(function (a, b) { return a.at < b.at ? -1 : 1; })
      .map(function (h) { return { price: Math.round(h.price), at: h.at }; });
    var market = activeRows()
      .filter(function (x) { return x.cat === p.cat && x.id !== id && x.our_price; })
      .sort(function (a, b) { return a.price - b.price; })
      .slice(0, 40)
      .map(productRow);
    var tags = {};
    activeRows().forEach(function (x) {
      if (x.source_id !== p.source_id) return;
      (x.b2b || []).forEach(function (t) { tags[t] = 1; });
    });
    (src.b2b || []).forEach(function (t) { tags[t] = 1; });
    return {
      item: item,
      competitor: { name: src.name || item.comp, region: src.region || item.region, url: src.url || "" },
      history: hist, market: market, b2b_site: Object.keys(tags).sort()
    };
  }

  function schedulerState() {
    var enabled = !!(db().settings && db().settings.scheduler_enabled);
    var HOURS = { "Каждые 6 часов": 6, "Каждый день": 24, "Раз в неделю": 168 };
    var now = Date.now();
    var list = db().sources.map(function (s) {
      var h = HOURS[s.freq];
      var next = null;
      if (h && s.last_scan) {
        var t = new Date(String(s.last_scan).replace(" ", "T")).getTime();
        if (!isNaN(t)) next = fmtMinute(new Date(t + h * 3600 * 1000));
      }
      return { id: s.id, name: s.name, freq: s.freq, last_scan: s.last_scan || "",
               next_run: next, auto: !!h };
    });
    var nexts = list.map(function (s) { return s.next_run; }).filter(Boolean).sort();
    return {
      enabled: enabled, tick_seconds: 60, next_run: nexts.length ? nexts[0] : null,
      auto_sources: list.filter(function (s) { return s.auto; }).length,
      sources: list, local: true, now: now
    };
  }

  function fmtMinute(d) {
    function p(n) { return (n < 10 ? "0" : "") + n; }
    return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) + " " +
           p(d.getHours()) + ":" + p(d.getMinutes());
  }

  function sourcesPayload() {
    return {
      sources: competitorsPayload(),
      queries: db().queries || [],
      scan: scanSnapshot(),
      last_scan: lastScan(),
      limit: 12,
      delay: DELAY_MS / 1000,
      scheduler: schedulerState(),
      local: true
    };
  }

  function searchPayload(q) {
    q = (q || "").trim();
    if (q.length < 2) return { products: [], competitors: [], signals: [], q: q };
    var ql = q.toLowerCase();
    return {
      products: productsPayload({ q: q, limit: 40 }),
      competitors: competitorsPayload().filter(function (c) {
        return c.name.toLowerCase().indexOf(ql) >= 0 || (c.region || "").toLowerCase().indexOf(ql) >= 0;
      }),
      signals: db().signals.filter(function (s) {
        return (s.title + " " + (s.detail || "")).toLowerCase().indexOf(ql) >= 0;
      }).slice(0, 20),
      queries: (db().queries || []).filter(function (s) {
        return s.q.toLowerCase().indexOf(ql) >= 0;
      }),
      q: q
    };
  }

  // ------------------------------------------------------------- обход
  var scan = { status: "idle", pct: 0, label: "Обход не запускался", steps: [], log: [],
               started: null, finished: null, products_found: 0, changed: 0,
               sources_total: 0, sources_done: 0, running: false, stop: false };

  function scanSnapshot() {
    return {
      id: scan.id, status: scan.status, pct: scan.pct, label: scan.label,
      steps: scan.steps, log: scan.log.slice(-120), started: scan.started, finished: scan.finished,
      products_found: scan.products_found, changed: scan.changed,
      sources_total: scan.sources_total, sources_done: scan.sources_done, local: true
    };
  }

  function ts() {
    var d = new Date();
    function p(n) { return (n < 10 ? "0" : "") + n; }
    return p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds());
  }

  function logScan(text, kind) {
    scan.log.push({ t: ts(), text: text, kind: kind || "info" });
    if (scan.log.length > 400) scan.log = scan.log.slice(-400);
  }

  function setStep(i, state) {
    scan.steps.forEach(function (s, idx) {
      if (idx < i && s.state !== "done" && s.state !== "skip") s.state = "done";
      else if (idx === i) s.state = state;
    });
  }

  function normalizeUrl(url) {
    var u = String(url || "").trim();
    if (!u) return "";
    if (!/^https?:\/\//i.test(u)) u = "https://" + u;
    try { return new URL(u).href; } catch (e) { return u; }
  }

  function originOf(url) {
    try { var u = new URL(url); return u.origin; } catch (e) { return url; }
  }

  function robotsFor(pageUrl) {
    var robotsUrl = originOf(pageUrl) + "/robots.txt";
    return get(robotsUrl).then(function (res) {
      if (res.status === 200 && res.body) {
        return new Rb.Robots(originOf(pageUrl), res.body, true);
      }
      // 404/403/ошибка — трактуем как «файла нет» (как RFC 9309)
      return new Rb.Robots(originOf(pageUrl), "", false);
    });
  }

  function scanOne(src) {
    var found = 0, changed = 0;
    return robotsFor(src.url).then(function (robots) {
      var allowed = robots.allows(src.url);
      src.robots_state = robots.summary(src.url);
      if (!allowed) {
        src.status = "robots";
        src.error = "robots.txt запрещает обход каталога";
        logScan(src.name + ": robots.txt запрещает обход — пропуск", "warn");
        setStep(0, "skip");
        return { found: 0, changed: 0 };
      }
      setStep(0, "done");
      setStep(1, "run");
      scan.label = "Источник " + (scan.sources_done + 1) + " / " + scan.sources_total + ": " + src.name;
      return get(src.url).then(function (res) {
        if (!res.status || res.status >= 400) {
          src.status = "error";
          src.error = res.error || ("HTTP " + res.status);
          logScan(src.name + ": ошибка загрузки — " + src.error, "warn");
          return { found: 0, changed: 0 };
        }
        src.http_status = res.status;
        src.elapsed_ms = res.ms;
        logScan(src.name + ": HTTP " + res.status + ", " + Math.round(res.body.length / 1024) +
                " КБ за " + res.ms + " мс", "ok");

        setStep(2, "run");
        var items;
        try {
          items = E.extractProducts(res.body, src.url);
        } catch (e) {
          src.status = "error";
          src.error = "ошибка разбора: " + e.message;
          logScan(src.name + ": ошибка разбора — " + e.message, "warn");
          return { found: 0, changed: 0 };
        }
        logScan(src.name + ": найдено позиций — " + items.length, items.length ? "ok" : "warn");
        var region = E.pageRegion(res.body) || src.region || "";
        src.b2b = E.pageTextSignals(res.body);

        setStep(3, "run");
        var ourList = S.ourPrices();
        var existing = {};
        activeRows().forEach(function (p) {
          if (p.source_id === src.id) existing[p.name] = p;
        });
        var hadProducts = Object.keys(existing).length > 0;
        var seen = {};
        var now = S.nowIso();

        items.forEach(function (it) {
          var name = String(it.name).slice(0, 220);
          seen[name] = 1;
          var mm = M.matchProduct({ name: name, cat: it.cat, size: it.size, price: it.price }, ourList);
          var matched = mm.sku ? { price: mm.price, sku: mm.sku, name: mm.name } : null;
          var prev = existing[name];
          if (!prev) {
            var id = S.nextId("product");
            db().products.push({
              id: id, source_id: src.id, name: name, url: it.url, image: it.image,
              sku: it.sku || "", cat: it.cat, size: it.size || "", price: it.price,
              price_prev: null, price_old: it.price_old,
              our_price: matched ? matched.price : null,
              our_sku: matched ? matched.sku : "", our_name: matched ? matched.name : "",
              match_score: mm.score, match_kind: mm.kind, match_seg: mm.seg || "",
              b2b: (it.b2b || []).slice(0, 5), first_seen: now, last_seen: now,
              updated_at: now, watch: 0, active: 1
            });
            db().history.push({ product_id: id, price: it.price, at: now });
            if (hadProducts) {
              S.addSignal("new", src.name + ": новая позиция " + name.slice(0, 60),
                          Math.round(it.price).toLocaleString("ru-RU") + " ₽", src.name, id, null);
            }
            found++;
            return;
          }
          var oldPrice = prev.price || 0;
          var pct = oldPrice ? ((it.price - oldPrice) / oldPrice) * 100 : 0;
          prev.price_old = it.price_old;
          prev.url = it.url || prev.url;
          prev.image = it.image || prev.image;
          prev.our_price = matched ? matched.price : prev.our_price;
          prev.our_sku = matched ? matched.sku : prev.our_sku;
          prev.our_name = matched ? matched.name : prev.our_name;
          prev.match_score = matched ? mm.score : prev.match_score;
          prev.match_kind = mm.kind;
          prev.match_seg = mm.seg || prev.match_seg;
          prev.b2b = (it.b2b || []).slice(0, 5);
          prev.last_seen = now;
          prev.active = 1;
          if (oldPrice && Math.abs(pct) >= 0.5) {
            prev.price_prev = oldPrice;
            prev.price = it.price;
            prev.updated_at = now;
            db().history.push({ product_id: prev.id, price: it.price, at: now });
            S.addSignal(pct < 0 ? "price_down" : "price_up",
                        src.name + ": " + name.slice(0, 70),
                        Math.round(oldPrice).toLocaleString("ru-RU") + " → " +
                        Math.round(it.price).toLocaleString("ru-RU") + " ₽ (" +
                        (pct > 0 ? "+" : "") + pct.toFixed(1) + "%)",
                        src.name, prev.id, S.round1(pct));
            changed++;
          }
          found++;
        });

        // позиции, исчезнувшие из каталога
        Object.keys(existing).forEach(function (name) {
          if (!seen[name]) existing[name].active = 0;
        });

        setStep(4, "run");
        harvestFromPage(src, res.body);
        var nActive = activeRows().filter(function (p) { return p.source_id === src.id; }).length;
        src.status = "ok";
        src.error = "";
        src.region = region;
        src.last_scan = S.nowIso();
        src.last_ok = src.last_scan;
        if (!hadProducts && nActive) {
          S.addSignal("info", "Источник подключён: " + src.name,
                      nActive + " позиций в базе, регион: " + (region || "—"), src.name, null, null);
        }
        S.save();
        return { found: found, changed: changed, nActive: nActive };
      });
    }).catch(function (e) {
      src.status = "error";
      src.error = String(e && e.message || e);
      logScan(src.name + ": сбой — " + src.error, "warn");
      S.save();
      return { found: 0, changed: 0 };
    });
  }

  function startScan(ids) {
    if (scan.running) {
      return { ok: false, error: "Обход уже выполняется", scan: scanSnapshot() };
    }
    var list = db().sources.slice();
    if (ids && ids.length) {
      var want = ids.map(Number);
      list = list.filter(function (s) { return want.indexOf(s.id) >= 0; });
    }
    if (!list.length) {
      return { ok: false, error: "Нет источников для обхода", scan: scanSnapshot() };
    }

    scan = {
      id: S.nextId("scan"), status: "running", pct: 0, label: "Подготовка",
      steps: [
        { name: "Проверка robots.txt", state: "wait" },
        { name: "Загрузка каталогов", state: "wait" },
        { name: "Извлечение позиций", state: "wait" },
        { name: "Сопоставление с номенклатурой", state: "wait" },
        { name: "История цен и сигналы", state: "wait" }
      ],
      log: [], started: S.nowIso(), finished: null, products_found: 0, changed: 0,
      sources_total: list.length, sources_done: 0, running: true, stop: false
    };
    logScan("Обход запущен на устройстве: " + list.length + " источников", "ok");

    (function next(i) {
      if (i >= list.length || scan.stop) {
        finishScan(scan.stop ? "stopped" : "done");
        return;
      }
      scanOne(list[i]).then(function (r) {
        scan.products_found += r.found;
        scan.changed += r.changed;
        scan.sources_done += 1;
        scan.pct = Math.round((scan.sources_done / scan.sources_total) * 100);
        next(i + 1);
      });
    })(0);

    return { ok: true, scan: scanSnapshot() };
  }

  function finishScan(status) {
    scan.running = false;
    scan.status = status;
    scan.finished = S.nowIso();
    scan.pct = status === "done" ? 100 : scan.pct;
    scan.label = status === "done" ? "Завершено" : "Остановлено";
    scan.steps.forEach(function (s) { if (s.state !== "skip") s.state = "done"; });
    logScan((status === "done" ? "Завершено" : "Остановлено") +
            ": позиций обработано " + scan.products_found + ", изменений " + scan.changed,
            status === "done" ? "ok" : "warn");
    db().scans.push({
      id: scan.id, started_at: scan.started, finished_at: scan.finished, status: status,
      sources_total: scan.sources_total, products_found: scan.products_found,
      changed: scan.changed, log: scan.log.slice(-40)
    });
    S.save();
  }

  function stopScan() {
    if (!scan.running) return { ok: false, error: "Обход не выполняется", scan: scanSnapshot() };
    scan.stop = true;
    return { ok: true, scan: scanSnapshot() };
  }

  function quickParse(url) {
    url = normalizeUrl(url);
    var out = { url: url, robots: "", allowed: true, items: [], error: "", region: "", total: 0 };
    if (!url) { out.error = "Укажите URL каталога"; return Promise.resolve(out); }
    return robotsFor(url).then(function (robots) {
      out.robots = robots.summary(url);
      out.allowed = robots.allows(url);
      if (!out.allowed) { out.error = "robots.txt запрещает обход этой страницы"; return out; }
      return get(url).then(function (res) {
        if (!res.status || res.status >= 400) {
          out.error = res.error || ("HTTP " + res.status);
          return out;
        }
        var items = E.extractProducts(res.body, url);
        out.total = items.length;
        out.region = E.pageRegion(res.body);
        out.status = res.status;
        out.bytes = res.body.length;
        out.items = items.slice(0, 12).map(function (i) {
          i.cat_name = CATS[i.cat] || "";
          return i;
        });
        return out;
      });
    });
  }

  // ------------------------------------------------------------ отчёты
  var KINDS = { prices: "Ценовой срез рынка", b2b: "B2B-конкуренты (УК / ТСЖ / МКД)", dumping: "Демпинг и угрозы" };

  function money(v) {
    return v ? String(Math.round(v)).replace(/\B(?=(\d{3})+(?!\d))/g, " ") : "";
  }
  function num1(v) {
    return v == null ? "" : String(v.toFixed(1)).replace(".", ",");
  }

  function reportRows(kind, items) {
    if (kind === "dumping") {
      return {
        head: ["Конкурент", "Позиция", "Цена конкурента, ₽", "Аналог ФП", "Цена ФП, ₽", "Δ, %"],
        rows: items.map(function (i) {
          return [i.comp, i.name, money(i.price), i.our_sku, money(i.our_price), num1(i.delta)];
        })
      };
    }
    if (kind === "b2b") {
      return {
        head: ["Конкурент", "Позиция", "B2B-маркеры", "Цена конкурента, ₽", "Аналог ФП", "Цена ФП, ₽", "Δ, %"],
        rows: items.map(function (i) {
          return [i.comp, i.name, i.b2b.join(", "), money(i.price), i.our_sku, money(i.our_price), num1(i.delta)];
        })
      };
    }
    return {
      head: ["Категория", "Конкурент", "Позиция", "Цена конкурента, ₽", "Аналог ФП", "Цена ФП, ₽", "Δ, %"],
      rows: items.map(function (i) {
        return [i.cat_name, i.comp, i.name, money(i.price), i.our_sku, money(i.our_price), num1(i.delta)];
      })
    };
  }

  function csvEscape(v) {
    var s = String(v == null ? "" : v);
    return /[";\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }

  function buildReport(kind, period, fmt) {
    kind = KINDS[kind] ? kind : "prices";
    fmt = String(fmt || "HTML").toUpperCase() === "CSV" ? "CSV" : "HTML";
    var items = productsPayload({ limit: 100000 }).items;
    if (kind === "dumping") {
      items = items.filter(function (i) { return i.delta != null && i.delta < 0; })
                   .sort(function (a, b) { return a.delta - b.delta; });
    } else if (kind === "b2b") {
      items = items.filter(function (i) { return i.b2b.length; })
                   .sort(function (a, b) {
                     return a.comp === b.comp ? a.price - b.price : (a.comp < b.comp ? -1 : 1);
                   });
    } else {
      items = items.filter(function (i) { return i.our_price; })
                   .sort(function (a, b) {
                     if (a.cat !== b.cat) return a.cat - b.cat;
                     if (a.comp !== b.comp) return a.comp < b.comp ? -1 : 1;
                     return a.price - b.price;
                   });
    }

    var table = reportRows(kind, items);
    var body;
    if (fmt === "CSV") {
      body = "\ufeff" + [table.head].concat(table.rows)
        .map(function (r) { return r.map(csvEscape).join(";"); }).join("\r\n");
    } else {
      var ov = overviewPayload();
      var catRows = ov.categories.map(function (c) {
        return "<tr><td>" + c.name + "</td><td class='n'>" + c.count + "</td><td class='n'>" +
          (money(c.avg_market) || "—") + "</td><td class='n'>" +
          (c.delta == null ? "—" : num1(c.delta) + " %") + "</td></tr>";
      }).join("");
      var rows = table.rows.slice(0, 400).map(function (r) {
        return "<tr>" + r.map(function (c, idx) {
          var cls = idx >= 2 && /^[-+0-9., ]+%?$/.test(String(c)) ? " class='n'" : "";
          return "<td" + cls + ">" + String(c == null ? "—" : c) + "</td>";
        }).join("") + "</tr>";
      }).join("");
      body = "<!DOCTYPE html><html lang=\"ru\"><head><meta charset=\"utf-8\">" +
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">" +
        "<title>" + KINDS[kind] + " · СЗФО</title><style>" +
        "body{font-family:Georgia,'Times New Roman',serif;color:#171A1D;margin:0;padding:24px;background:#fff;font-size:12px}" +
        ".brand{display:flex;justify-content:space-between;border-bottom:3px solid #D62B1F;padding-bottom:10px;margin-bottom:16px}" +
        ".brand b{font:800 14px/1 Arial,sans-serif;letter-spacing:.16em}.brand span{font:400 9px/1 'Courier New',monospace;color:#71766F}" +
        "h1{font:700 19px/1.2 Arial,sans-serif;margin:0 0 4px}h2{font:700 12px/1.2 Arial,sans-serif;margin:22px 0 8px;text-transform:uppercase;letter-spacing:.08em}" +
        ".meta{font:400 10px/1.5 'Courier New',monospace;color:#71766F}" +
        "table{width:100%;border-collapse:collapse;margin-top:6px}th{background:#171A1D;color:#fff;font:600 9px/1.3 Arial,sans-serif;text-align:left;padding:6px 7px;letter-spacing:.04em}" +
        "td{padding:5px 7px;border-bottom:1px solid #E7E3DA;vertical-align:top}td.n{text-align:right;font-family:'Courier New',monospace;white-space:nowrap}" +
        "tr:nth-child(even) td{background:#FAF8F4}" +
        "</style></head><body><div class=\"brand\"><div><b>ФАЙЕРПРОМ</b><span>РАЗВЕДКА · СЗФО</span></div>" +
        "<span>Сформировано на устройстве · " + S.nowIso().slice(0, 16).replace("-", ".").replace("-", ".") + "</span></div>" +
        "<h1>" + KINDS[kind] + " · СЗФО</h1><p class=\"meta\">Период: " + period +
        " · позиций: " + table.rows.length + " · индекс рынка: " + (ov.kpi.index == null ? "—" : ov.kpi.index) + "</p>" +
        "<h2>Сводка по категориям</h2><table><tr><th>Категория</th><th>Позиций</th><th>Медиана рынка, ₽</th><th>Δ к нам</th></tr>" +
        catRows + "</table><h2>Позиции</h2><table><tr>" +
        table.head.map(function (h) { return "<th>" + h + "</th>"; }).join("") + "</tr>" + rows + "</table>" +
        "<p class=\"meta\" style=\"margin-top:18px\">Данные собраны приложением «Разведка» на этом устройстве. " +
        "Источники — открытые каталоги конкурентов, robots.txt соблюдается.</p></body></html>";
    }

    var id = S.nextId("report");
    var rep = {
      id: id, kind: kind, title: KINDS[kind] + " · СЗФО", period: period || "Последние 7 дней",
      fmt: fmt, created_at: S.nowIso(), count: table.rows.length, body: body
    };
    db().reports.unshift(rep);
    S.save();
    return {
      id: id, kind: kind, title: rep.title, period: rep.period, fmt: fmt,
      created_at: rep.created_at, count: rep.count
    };
  }

  function reportById(id) {
    var found = null;
    db().reports.forEach(function (r) { if (String(r.id) === String(id)) found = r; });
    return found;
  }

  function productsCsv() {
    var head = ["Конкурент", "Регион", "Позиция", "Категория", "Типоразмер", "Цена конкурента, ₽",
                "Аналог ФП", "Цена ФП, ₽", "Δ к нам, %", "Тип сопоставления", "B2B", "Обновлено", "Ссылка"];
    var rows = productsPayload({ limit: 100000 }).items.map(function (i) {
      return [i.comp, i.region, i.name, i.cat_name, i.size, i.price, i.our_sku, i.our_price || "",
              i.delta == null ? "" : num1(i.delta),
              i.match_kind === "exact" ? "точный аналог" : i.match_kind === "typical" ? "типовой аналог" : "нет",
              i.b2b.join(", "), i.updated, i.url];
    });
    return "\ufeff" + [head].concat(rows)
      .map(function (r) { return r.map(csvEscape).join(";"); }).join("\r\n");
  }


  // ------------------------------------------------- автопоиск конкурентов
  var disco = {
    status: "idle", pct: 0, label: "", log: [], queries_total: 0, queries_done: 0,
    checked: 0, found: 0, added: 0, running: false, stop: false, started: null, finished: null
  };
  var AUTO_MIN_POSITIONS = 8;   // столько позиций с ценой — уже конкурент, добавляем сами

  function discoLog(text, kind) {
    disco.log.push({ t: ts(), text: text, kind: kind || "info" });
    if (disco.log.length > 300) disco.log = disco.log.slice(-300);
  }

  function discoSnapshot() {
    return {
      status: disco.status, pct: disco.pct, label: disco.label, log: disco.log.slice(-80),
      queries_total: disco.queries_total, queries_done: disco.queries_done,
      checked: disco.checked, found: disco.found, added: disco.added,
      running: disco.running, started: disco.started, finished: disco.finished,
      candidates: db().candidates.slice(0, 60), local: true
    };
  }

  function knownDomains() {
    var map = {};
    db().sources.forEach(function (s) { map[D.domainOf(s.url)] = 1; });
    db().candidates.forEach(function (c) {
      if (c.status !== "rejected") map[c.domain] = 1;
    });
    return map;
  }

  function baseDomainMap() {
    var map = {};
    db().sources.forEach(function (s) { map[D.domainOf(s.url)] = 1; });
    return map;
  }

  function addCandidate(obj) {
    var existing = null;
    db().candidates.forEach(function (c) {
      if (c.domain === obj.domain) existing = c;
    });
    if (existing) {
      if (existing.status === "new" && obj.positions > (existing.positions || 0)) {
        obj.id = existing.id;
        db().candidates = db().candidates.map(function (c) {
          return c.id === existing.id ? obj : c;
        });
      }
      S.save();
      return existing.id;
    }
    obj.id = S.nextId("candidate");
    obj.found_at = obj.found_at || S.nowIso();
    db().candidates.unshift(obj);
    S.save();
    return obj.id;
  }

  /** Добавляет найденный сайт как источник (то же, что ручное добавление). */
  function addSourceFromCandidate(cand, scanNow) {
    var exists = db().sources.some(function (s) {
      return D.domainOf(s.url) === cand.domain;
    });
    if (exists) return 0;
    var id = S.nextId("source");
    db().sources.push({
      id: id, name: (cand.name || cand.domain).slice(0, 120), url: cand.url,
      region: (cand.region || "").slice(0, 60), cat: cand.cat >= 0 ? cand.cat : 0,
      freq: cand.positions >= 20 ? "Каждый день" : "Раз в неделю", status: "pending",
      robots_state: "", http_status: 0, elapsed_ms: 0, last_scan: "", last_ok: "",
      error: "", b2b: cand.b2b || []
    });
    S.addSignal("info", "Найден конкурент: " + (cand.name || cand.domain),
                cand.positions + " позиций · " + (cand.region || "регион не определён"), cand.name || cand.domain, null, null);
    S.save();
    if (scanNow) {
      try { startScan([id]); } catch (e) { /* обход можно запустить вручную */ }
    }
    return id;
  }

  /** Сбор внешних «дверных» ссылок со страницы источника — второй канал поиска. */
  function harvestFromPage(src, html) {
    if (!D || !D.harvestLinks) return;
    var found = D.harvestLinks(html, src.url, baseDomainMap());
    var added = 0;
    found.slice(0, 3).forEach(function (f) {
      addCandidate({
        url: f.url, domain: f.domain, name: f.title || f.domain, region: "",
        cat: -1, positions: 0, sample_price: null, score: 0,
        via: f.via, status: "new", verified: false
      });
      added++;
    });
    if (added) {
      logScan(src.name + ": найдено новых доменов по ссылкам — " + added, "ok");
    }
  }

  /** Проверка сайта: robots.txt → главная → каталог → извлечение позиций. */
  function verifyTarget(target, opts) {
    opts = opts || {};
    var cand = {
      url: target.url, domain: target.domain, name: target.title || target.domain,
      region: "", cat: -1, positions: 0, sample_price: null, score: 0,
      via: target.via || "поиск", status: "new", verified: true, found_at: S.nowIso(),
      reason: "", b2b: []
    };
    return robotsFor(target.url).then(function (robots) {
      if (!robots.allows(target.url)) {
        cand.status = "rejected";
        cand.reason = "robots.txt запрещает обход";
        discoLog(target.domain + ": robots.txt запрещает обход — пропуск", "warn");
        return cand;
      }
      return get(target.url).then(function (res) {
        if (!res.status || res.status >= 400) {
          cand.status = "rejected";
          cand.reason = res.error || ("HTTP " + res.status);
          discoLog(target.domain + ": " + cand.reason, "warn");
          return cand;
        }
        var home = res.body;
        var items = E.extractProducts(home, target.url);
        var catalogUrl = "";
        if (items.filter(function (i) { return i.price > 0; }).length < 4) {
          catalogUrl = D.pickCatalogLink(home, target.url);
        }
        if (!catalogUrl) {
          return finishCandidate(cand, items, home);
        }
        return get(catalogUrl).then(function (res2) {
          if (res2.status === 200 && res2.body) {
            var items2 = E.extractProducts(res2.body, catalogUrl);
            if (items2.length > items.length) {
              cand.url = catalogUrl;
              return finishCandidate(cand, items2, res2.body);
            }
          }
          return finishCandidate(cand, items, home);
        });
      });
    }).catch(function (e) {
      cand.status = "rejected";
      cand.reason = String(e && e.message || e);
      return cand;
    });
  }

  function finishCandidate(cand, items, html) {
    var withPrice = items.filter(function (i) { return i.price > 0; });
    cand.positions = withPrice.length;
    cand.sample_price = withPrice.length ? Math.round(Math.min.apply(null, withPrice.map(function (i) { return i.price; }))) : null;
    cand.region = E.pageRegion(html) || "";
    cand.b2b = E.pageTextSignals(html);
    cand.score = D.scoreCandidate(items, html);
    var cats = {};
    withPrice.forEach(function (i) { cats[i.cat] = (cats[i.cat] || 0) + 1; });
    var bestCat = -1, bestCount = 0;
    Object.keys(cats).forEach(function (c) {
      if (cats[c] > bestCount) { bestCount = cats[c]; bestCat = parseInt(c, 10); }
    });
    cand.cat = bestCat;
    cand.name = (cand.name || "").length > 3 && cand.name !== cand.domain
      ? cand.name
      : D.pageTitle(html) || cand.domain;

    if (cand.positions < 3) {
      cand.status = "rejected";
      cand.reason = "не найдено позиций с ценами (" + cand.positions + ")";
      discoLog(cand.domain + ": не конкурент — " + cand.reason, "warn");
      return cand;
    }
    cand.status = "new";
    discoLog(cand.domain + ": " + cand.positions + " позиций, регион " + (cand.region || "—"),
             "ok");
    return cand;
  }

  function pickQueries(limit) {
    var all = (db().queries || []).slice();
    if (!all.length) return [];
    var used = (db().settings.disc_used || []);
    var fresh = all.filter(function (q) { return used.indexOf(q.q) < 0; });
    var pool = fresh.length ? fresh : all;
    if (!fresh.length) db().settings.disc_used = [];
    var out = pool.slice(0, limit);
    out.forEach(function (q) { db().settings.disc_used.push(q.q); });
    S.save();
    return out;
  }

  function searchSerp(query) {
    var i = 0;
    function attempt() {
      if (i >= D.PROVIDERS.length) return Promise.resolve([]);
      var provider = D.PROVIDERS[i++];
      return get(provider.url(query)).then(function (res) {
        if (res.status !== 200 || !res.body) return attempt();
        var results = provider.parse(res.body);
        if (results.length) return results;
        return attempt();
      }).catch(function () { return attempt(); });
    }
    return attempt();
  }

  function startDiscovery(opts) {
    if (disco.running) {
      return { ok: false, error: "Поиск уже идёт", discover: discoSnapshot() };
    }
    opts = opts || {};
    var queryLimit = Math.max(1, Math.min(parseInt(opts.queries || 4, 10) || 4, 20));
    var perQuery = Math.max(1, Math.min(parseInt(opts.targets || 2, 10) || 2, 6));
    var auto = opts.auto !== false;
    var queries = pickQueries(queryLimit);
    if (!queries.length) {
      return { ok: false, error: "Нет поисковых запросов в базе", discover: discoSnapshot() };
    }

    disco = {
      status: "running", pct: 0, label: "Поиск конкурентов", log: [],
      queries_total: queries.length, queries_done: 0, checked: 0, found: 0, added: 0,
      running: true, stop: false, started: S.nowIso(), finished: null
    };
    discoLog("Автопоиск: " + queries.length + " запросов, до " + perQuery + " сайтов на запрос", "ok");

    (function nextQuery(i) {
      if (i >= queries.length || disco.stop) {
        finishDiscovery(disco.stop ? "stopped" : "done");
        return;
      }
      var q = queries[i];
      disco.label = "Поиск: " + q.q;
      discoLog("Запрос: " + q.q, "info");
      searchSerp(q.q).then(function (results) {
        var targets = D.filterTargets(results, knownDomains(), perQuery);
        discoLog("«" + q.q + "»: доменов в выдаче " + results.length + ", проверяем " + targets.length,
                 targets.length ? "ok" : "warn");
        (function nextTarget(j) {
          if (j >= targets.length || disco.stop) {
            disco.queries_done++;
            disco.pct = Math.round((disco.queries_done / disco.queries_total) * 100);
            nextQuery(i + 1);
            return;
          }
          var t = targets[j];
          t.via = "поиск: " + q.q;
          verifyTarget(t).then(function (cand) {
            disco.checked++;
            var id = addCandidate(cand);
            if (cand.status === "new" && cand.positions >= 3) {
              disco.found++;
              if (auto && cand.positions >= AUTO_MIN_POSITIONS) {
                var sid = addSourceFromCandidate(cand, true);
                if (sid) {
                  cand.status = "added";
                  cand.source_id = sid;
                  db().candidates = db().candidates.map(function (c) {
                    return c.id === id ? cand : c;
                  });
                  S.save();
                  disco.added++;
                  discoLog("Добавлен источник: " + cand.name + " (id " + sid + ")", "ok");
                }
              }
            }
            S.save();
            nextTarget(j + 1);
          });
        })(0);
      });
    })(0);

    return { ok: true, discover: discoSnapshot() };
  }

  function finishDiscovery(status) {
    disco.running = false;
    disco.status = status;
    disco.finished = S.nowIso();
    disco.pct = status === "done" ? 100 : disco.pct;
    disco.label = status === "done" ? "Поиск завершён" : "Поиск остановлен";
    discoLog("Итог: проверено " + disco.checked + ", найдено " + disco.found +
             ", добавлено " + disco.added, "ok");
    S.save();
  }

  function stopDiscovery() {
    if (!disco.running) return { ok: false, error: "Поиск не выполняется", discover: discoSnapshot() };
    disco.stop = true;
    return { ok: true, discover: discoSnapshot() };
  }

  // ------------------------------------------------------------- роутер
  function handle(path, params, method, body) {
    params = params || {};
    method = (method || "GET").toUpperCase();
    path = String(path || "").replace(/^\/api\//, "").replace(/\/+$/, "");

    function ok(data) { return Promise.resolve([200, data]); }
    function err(msg, code) { return Promise.resolve([code || 400, { error: msg }]); }

    if (path === "health") {
      return ok({ ok: true, local: true, products: activeRows().length,
                  snapshot_at: db().seeded_at, platform: bridgeReady() ? "android" : "web" });
    }
    if (path === "bootstrap") {
      return ok({
        cats: CATS, regions: E.REGIONS_SZFO, queries: db().queries || [],
        our_prices: S.ourPrices(), now: S.nowIso().slice(0, 16),
        report_kinds: KINDS, local: true
      });
    }
    if (path === "overview") return ok(overviewPayload());
    if (path === "products") return ok(productsPayload(params));
    if (path === "sources") return ok(sourcesPayload());
    if (path === "scheduler") {
      if (method === "POST") {
        db().settings.scheduler_enabled = !!(body && body.enabled);
        S.save();
        return ok({ ok: true, scheduler: schedulerState() });
      }
      return ok(schedulerState());
    }
    if (path === "scan") {
      if (method === "POST") {
        var ids = body && body.source_ids ? body.source_ids.map(Number) : null;
        var res = startScan(ids);
        return Promise.resolve([res.ok ? 200 : 409, res]);
      }
      return ok(scanSnapshot());
    }
    if (path === "scan/stop" && method === "POST") return ok(stopScan());
    if (path === "parse" && method === "POST") {
      return quickParse(body && body.url);
    }
    if (path === "signals") {
      if (method === "POST") { // отметить прочитанными
        db().signals.forEach(function (s) { s.read = 1; });
        S.save();
        return ok({ ok: true });
      }
      var limit = parseInt(params.limit || "20", 10) || 20;
      return ok({
        items: db().signals.slice(0, limit),
        unread: db().signals.filter(function (s) { return !s.read; }).length
      });
    }
    if (path === "search") return ok(searchPayload(params.q || ""));
    if (path === "discover") {
      if (method === "POST") {
        var dRes = startDiscovery(body || {});
        return Promise.resolve([dRes.ok ? 200 : 409, dRes]);
      }
      return ok(discoSnapshot());
    }
    if (path === "discover/stop" && method === "POST") return ok(stopDiscovery());
    if (path === "candidates") return ok({ items: db().candidates.slice(0, 100) });
    if (path === "reports") {
      if (method === "POST") {
        var rep = buildReport(body && body.kind, body && body.period, body && body.fmt);
        return ok({ ok: true, report: rep });
      }
      return ok({
        items: db().reports.map(function (r) {
          return { id: r.id, kind: r.kind, title: r.title, period: r.period, fmt: r.fmt,
                   created_at: r.created_at, count: r.count };
        })
      });
    }
    if (path.indexOf("export/products") === 0) {
      return ok({ csv: productsCsv() }); // содержимое отдаёт локальный слой загрузки
    }
    if (path === "competitors" && method === "POST") {
      var url = normalizeUrl(body && body.url);
      if (!/^https?:\/\/[^/]+\.[a-zа-я]{2,}/i.test(url)) {
        return err("Укажите корректный адрес, например competitor.ru/catalog");
      }
      var exists = db().sources.some(function (s) { return s.url === url; });
      if (exists) return err("Этот источник уже добавлен", 409);
      var id = S.nextId("source");
      var name = (body && body.name || "").trim() || hostOf(url);
      db().sources.push({
        id: id, name: name.slice(0, 120), url: url, region: (body && body.region || "").slice(0, 60),
        cat: parseInt((body && body.cat) || 0, 10) || 0,
        freq: (body && body.freq || "Каждый день").slice(0, 40), status: "pending",
        robots_state: "", http_status: 0, elapsed_ms: 0, last_scan: "", last_ok: "",
        error: "", b2b: []
      });
      S.addSignal("info", "Добавлен источник: " + name, url, name, null, null);
      S.save();
      var result = { ok: true, id: id, url: url };
      if (body && body.scanNow) result.scan = startScan([id]).scan;
      return ok(result);
    }

    if ((path === "competitors/import" || path === "sources/import") && method === "POST") {
      var imp = root.RZ && root.RZ.imp;
      if (!imp || !imp.parseList) return err("Модуль разбора списка не загружен");
      var parsed = imp.parseList(body && body.text);
      if (!parsed.total) return err("В списке не найдено ни одной ссылки");
      var known = db().sources.map(function (s) { return imp.domainOf(s.url); });
      var plan = imp.planImport(parsed, known);
      if (plan.add.length > 50) plan.add = plan.add.slice(0, 50);
      var baseFreq = (body && body.freq || "").slice(0, 40);
      var baseRegion = (body && body.region || "").slice(0, 60);
      var baseCat = parseInt((body && body.cat) || 0, 10) || 0;
      var added = [];
      plan.add.forEach(function (row) {
        var url = normalizeUrl(row.url);
        if (!/^https?:\/\/[^/]+\.[a-zа-я]{2,}/i.test(url)) {
          plan.skip.push({ line: 0, value: row.url, reason: "некорректный адрес" });
          return;
        }
        var id = S.nextId("source");
        db().sources.push({
          id: id, name: String(row.name || hostOf(url)).slice(0, 120), url: url,
          region: String(row.region || baseRegion).slice(0, 60), cat: baseCat,
          freq: String(row.freq || baseFreq || "Каждый день").slice(0, 40), status: "pending",
          robots_state: "", http_status: 0, elapsed_ms: 0, last_scan: "", last_ok: "",
          error: "", b2b: [], added_from: "list"
        });
        added.push({ id: id, url: url, name: String(row.name || hostOf(url)).slice(0, 120) });
      });
      S.save();
      if (added.length) {
        S.addSignal("info", "Загружен список источников: " + added.length, "импорт списка",
          added.length + " шт.", null, null);
      }
      var res = {
        ok: true, total: parsed.total, added: added, skipped: plan.skip,
        sep: parsed.sep, header: parsed.header,
        scan: false
      };
      if (added.length && body && body.scanNow) {
        res.scan = startScan(added.map(function (a) { return a.id; })).scan;
      }
      return ok(res);
    }

    var m;
    if ((m = /^products\/(\d+)\/watch$/.exec(path)) && method === "POST") {
      var pid = parseInt(m[1], 10);
      var watch = !!(body && body.watch);
      db().products.forEach(function (p) { if (p.id === pid) p.watch = watch ? 1 : 0; });
      S.save();
      return ok({ ok: true });
    }
    if ((m = /^products\/(\d+)$/.exec(path))) {
      var d = productDetail(m[1]);
      return d ? ok(d) : err("Позиция не найдена", 404);
    }
    if ((m = /^candidates\/(\d+)\/(accept|reject)$/.exec(path)) && method === "POST") {
      var cid = parseInt(m[1], 10), action = m[2];
      var cand = null;
      db().candidates.forEach(function (c) { if (c.id === cid) cand = c; });
      if (!cand) return err("Кандидат не найден", 404);
      if (action === "reject") {
        cand.status = "rejected";
        cand.reason = "отклонён вручную";
        S.save();
        return ok({ ok: true, candidates: db().candidates.slice(0, 100) });
      }
      var newId = addSourceFromCandidate(cand, !!(body && body.scan));
      if (!newId) return err("Этот сайт уже добавлен в источники", 409);
      cand.status = "added";
      cand.source_id = newId;
      S.save();
      return ok({ ok: true, id: newId, candidates: db().candidates.slice(0, 100) });
    }
    if ((m = /^competitors\/(\d+)$/.exec(path)) && method === "DELETE") {
      var sid = parseInt(m[1], 10);
      db().sources = db().sources.filter(function (s) { return s.id !== sid; });
      db().products = db().products.filter(function (p) { return p.source_id !== sid; });
      S.save();
      return ok({ ok: true });
    }
    if ((m = /^reports\/(\d+)\/file$/.exec(path))) {
      var r = reportById(m[1]);
      if (!r) return err("Отчёт не найден", 404);
      if (!r.body) {
        // снимок из встроенных данных: содержимое собираем на месте
        var fresh = buildReport(r.kind, r.period, r.fmt);
        db().reports = db().reports.filter(function (x) { return x.id !== fresh.id; });
        r = reportById(m[1]);
      }
      return ok({ id: r.id, fmt: r.fmt, body: r.body, title: r.title });
    }
    if ((m = /^reports\/(\d+)\/html$/.exec(path))) {
      var rr = reportById(m[1]);
      return rr ? ok({ id: rr.id, body: rr.body, fmt: rr.fmt }) : err("Отчёт не найден", 404);
    }
    if ((m = /^reports\/(\d+)$/.exec(path)) && method === "DELETE") {
      var rid = parseInt(m[1], 10);
      db().reports = db().reports.filter(function (x) { return x.id !== rid; });
      S.save();
      return ok({ ok: true });
    }
    return err("Локальный API: метод /" + path + " не поддерживается", 404);
  }

  var FREQ_HOURS = { "Каждые 6 часов": 6, "Каждый день": 24, "Раз в неделю": 168 };

  /** Источники, которым пора обновляться (используют и приложение, и фоновый сервис). */
  function dueSourceIds() {
    var now = Date.now();
    return db().sources.filter(function (s) {
      var h = FREQ_HOURS[s.freq];
      if (!h) return false;                        // «Вручную» — никогда
      if (!s.last_scan) return true;               // ещё не обходился
      var t = new Date(String(s.last_scan).replace(" ", "T")).getTime();
      if (isNaN(t)) return true;
      return now - t >= h * 3600 * 1000;
    }).map(function (s) { return s.id; });
  }

  // планировщик, пока приложение открыто (в фоне то же делает JobService)
  function schedulerTick() {
    if (!schedulerState().enabled || scan.running) return;
    var due = dueSourceIds();
    if (due.length) {
      logScanCatchup(due.length);
      startScan(due);
    }
  }

  function logScanCatchup(n) {
    try { console.log("[scheduler] автозапуск обхода: " + n + " источников"); } catch (e) { /* ignore */ }
  }

  root.RZ = root.RZ || {};
  root.RZ.api = {
    KINDS: KINDS, handle: handle, startScan: startScan, stopScan: stopScan,
    scanSnapshot: scanSnapshot, quickParse: quickParse, schedulerTick: schedulerTick,
    dueSourceIds: dueSourceIds, startDiscovery: startDiscovery, stopDiscovery: stopDiscovery,
    discoSnapshot: discoSnapshot, verifyTarget: verifyTarget,
    schedulerState: schedulerState, overviewPayload: overviewPayload,
    productsPayload: productsPayload, productDetail: productDetail,
    searchPayload: searchPayload, buildReport: buildReport, productsCsv: productsCsv,
    get isRunning() { return scan.running; }
  };
})(typeof window !== "undefined" ? window : globalThis);
