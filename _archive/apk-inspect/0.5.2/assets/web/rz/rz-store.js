/* Локальная база приложения: localStorage + первоначальное наполнение из встроенного снимка.
 *
 * Это замена SQLite-базы сервера: те же сущности (источники, позиции, история цен,
 * сигналы, отчёты, журнал обходов), только на устройстве.
 */
(function (root) {
  "use strict";

  var KEY = "rz_db_v2";
  var DB = null;

  function nowIso() {
    var d = new Date();
    function p(n) { return (n < 10 ? "0" : "") + n; }
    return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) + " " +
           p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds());
  }

  function median(arr) {
    var a = arr.filter(function (v) { return typeof v === "number" && isFinite(v); })
               .slice().sort(function (x, y) { return x - y; });
    if (!a.length) return 0;
    var mid = Math.floor(a.length / 2);
    return a.length % 2 ? a[mid] : (a[mid - 1] + a[mid]) / 2;
  }

  function round1(v) { return v == null ? null : Math.round(v * 10) / 10; }

  function delta(price, ourPrice) {
    if (!price || !ourPrice) return null;
    return round1(((price - ourPrice) / ourPrice) * 100);
  }

  function emptyDb() {
    return {
      v: 2,
      seq: { product: 0, signal: 0, report: 0, scan: 0, source: 0, candidate: 0 },
      sources: [], products: [], history: [], signals: [], reports: [], scans: [], candidates: [],
      settings: { scheduler_enabled: true, disc_used: [] },
      our_prices: [], queries: [],
      seeded_at: null, touched_at: null
    };
  }

  function nextId(kind) {
    DB.seq[kind] = (DB.seq[kind] || 0) + 1;
    return DB.seq[kind];
  }

  function save() {
    DB.touched_at = nowIso();
    try {
      root.localStorage.setItem(KEY, JSON.stringify(DB));
      return true;
    } catch (e) {
      // переполнение localStorage: чистим самую тяжёлую часть — старую историю цен
      try {
        DB.history = DB.history.slice(-2000);
        root.localStorage.setItem(KEY, JSON.stringify(DB));
        return true;
      } catch (e2) {
        return false;
      }
    }
  }

  function seedFromSnapshot() {
    var snap = root.__SNAPSHOT__;
    if (!snap) return false;
    var db = emptyDb();
    db.our_prices = (snap.bootstrap && snap.bootstrap.our_prices) || [];
    db.queries = (snap.bootstrap && snap.bootstrap.queries) || [];
    db.report_kinds = (snap.bootstrap && snap.bootstrap.report_kinds) || null;

    ((snap.sources && snap.sources.sources) || []).forEach(function (s) {
      db.seq.source = Math.max(db.seq.source, s.id);
      db.sources.push({
        id: s.id, name: s.name, url: s.url, region: s.region || "", cat: s.cat || 0,
        freq: s.freq || "Каждый день", status: s.status || "ok",
        robots_state: s.robots_state || "", http_status: s.http_status || 0,
        elapsed_ms: s.elapsed_ms || 0, last_scan: s.last_scan || "",
        last_ok: s.last_ok || "", error: s.error || "", b2b: s.b2b || []
      });
    });

    (snap.products || []).forEach(function (p) {
      db.seq.product = Math.max(db.seq.product, p.id);
      db.products.push({
        id: p.id, source_id: p.comp_id, name: p.name, url: p.url || "", image: p.image || "",
        sku: p.sku || "", cat: p.cat, size: p.size || "", price: p.price,
        price_prev: p.price_prev, price_old: p.price_old,
        our_price: p.our_price, our_sku: p.our_sku || "", our_name: p.our_name || "",
        match_score: p.match_score, match_kind: p.match_kind || "none",
        match_seg: p.match_seg || "", b2b: p.b2b || [],
        first_seen: p.updated || "", last_seen: p.updated || "", updated_at: p.updated || "",
        watch: !!p.watch, active: 1
      });
    });

    Object.keys(snap.history || {}).forEach(function (pid) {
      (snap.history[pid] || []).forEach(function (h) {
        db.history.push({ product_id: parseInt(pid, 10), price: h[1], at: h[0] });
      });
    });

    ((snap.signals && snap.signals.items) || []).forEach(function (s) {
      db.seq.signal = Math.max(db.seq.signal, s.id || 0);
      db.signals.push({
        id: s.id || nextId("signal"), type: s.type, title: s.title, detail: s.detail || "",
        comp: s.comp || "", product_id: s.product_id, delta: s.delta,
        at: s.at || nowIso(), read: s.read || 0
      });
    });

    ((snap.reports && snap.reports.items) || []).forEach(function (r) {
      db.seq.report = Math.max(db.seq.report, r.id);
      db.reports.push({
        id: r.id, kind: r.kind, title: r.title, period: r.period,
        fmt: r.fmt || "HTML", created_at: r.created_at || nowIso(), count: r.count || 0, body: ""
      });
    });

    var kpi = (snap.overview && snap.overview.kpi) || {};
    db.scans.push({
      id: nextId("scan"), started_at: kpi.last_scan || nowIso(),
      finished_at: kpi.last_scan || nowIso(), status: kpi.last_scan_status || "done",
      sources_total: kpi.sources || 0, products_found: kpi.positions || 0,
      changed: kpi.changes || 0, log: [], seeded: true
    });

    db.seeded_at = (snap.generated_at || nowIso());
    DB = db;
    save();
    return true;
  }

  function open() {
    if (DB) return DB;
    var raw = null;
    try { raw = root.localStorage.getItem(KEY); } catch (e) { raw = null; }
    if (raw) {
      try {
        var parsed = JSON.parse(raw);
        if (parsed && parsed.v === 2) {
          // миграция баз, созданных до появления автопоиска конкурентов
          parsed.candidates = parsed.candidates || [];
          parsed.seq = parsed.seq || {};
          parsed.seq.candidate = parsed.seq.candidate || 0;
          parsed.settings = parsed.settings || { scheduler_enabled: true };
          parsed.settings.disc_used = parsed.settings.disc_used || [];
          DB = parsed;
          return DB;
        }
      } catch (e) { /* повреждённая база — пересоздаём */ }
    }
    DB = emptyDb();
    if (!seedFromSnapshot()) {
      DB.our_prices = [];
    }
    return DB;
  }

  function reset() {
    try { root.localStorage.removeItem(KEY); } catch (e) { /* ignore */ }
    DB = null;
    return open();
  }

  function addSignal(type, title, detail, comp, productId, dlt) {
    var db = open();
    var id = nextId("signal");
    db.signals.unshift({
      id: id, type: type, title: title, detail: detail || "", comp: comp || "",
      product_id: productId == null ? null : productId, delta: dlt == null ? null : dlt,
      at: nowIso(), read: 0
    });
    if (db.signals.length > 400) db.signals = db.signals.slice(0, 400);
    return id;
  }

  function ourPrices() {
    var db = open();
    return db.our_prices && db.our_prices.length ? db.our_prices : [];
  }

  root.RZ = root.RZ || {};
  root.RZ.store = {
    KEY: KEY, open: open, save: save, reset: reset, nowIso: nowIso, median: median,
    round1: round1, delta: delta, nextId: nextId, addSignal: addSignal,
    ourPrices: ourPrices, seedFromSnapshot: seedFromSnapshot,
    get data() { return open(); }
  };
})(typeof window !== "undefined" ? window : globalThis);
