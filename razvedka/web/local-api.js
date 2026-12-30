/* Локальный режим: приложение работает без сервера.
 *
 * Подменяет fetch на локальный API (rz/rz-api.js), перехватывает ссылки на файлы
 * отчётов и экспорт, включает планировщик на время работы приложения.
 * Загружается после snapshot.js, offline/seo_snapshot.js и модулей rz/*, но до app.js.
 */
(function (root) {
  "use strict";

  var RZ = root.RZ;
  if (!RZ || !RZ.api) return;

  var store = RZ.store.open();
  var originalFetch = root.fetch ? root.fetch.bind(root) : null;

  // ---------------------------------------------------- офлайн SEO (window.__SEO__)
  // Данные экспортируются из seo.db в _archive/seo_snapshot.json. Логика gap
  // повторяет server.py: competitor position <= 10 и отсутствует у my position <= 50.
  var originalApiHandle = RZ.api.handle;
  var seoCache = null;

  function seoSource() {
    var source = root.__SEO__;
    return source && source.available !== false ? source : null;
  }

  function seoError(message, status) {
    return Promise.resolve([status || 400, { error: message }]);
  }

  function seoArray(value) {
    return Array.isArray(value) ? value : [];
  }

  function seoId(value) {
    return value == null ? "" : String(value);
  }

  function seoNormalizeDomain(value) {
    return String(value || "").trim().toLowerCase()
      .replace(/^https?:\/\//, "")
      .replace(/^www\./, "")
      .split("/")[0]
      .split(":")[0]
      .replace(/\.$/, "");
  }

  function seoLatest(source, table, rowsKey) {
    var dates = source.dates || {};
    if (dates[table]) return dates[table];
    var latest = "";
    seoArray(source[rowsKey || table]).forEach(function (row) {
      var date = row && row.snapshot_date;
      if (date && date > latest) latest = date;
    });
    return latest;
  }

  function seoBuildIndex() {
    var source = seoSource();
    if (!source) return null;
    if (seoCache && seoCache.source === source) return seoCache;

    var index = {
      source: source, domains: {}, domainIds: {}, keywords: {}, positions: [], ads: []
    };
    seoArray(source.domains).forEach(function (domain) {
      if (!domain || domain.id == null) return;
      var id = seoId(domain.id);
      var name = seoNormalizeDomain(domain.domain);
      index.domains[id] = { id: id, name: name, raw: domain };
      if (!index.domainIds[name]) index.domainIds[name] = [];
      index.domainIds[name].push(id);
    });
    seoArray(source.keywords).forEach(function (keyword) {
      if (!keyword || keyword.id == null) return;
      var id = seoId(keyword.id);
      index.keywords[id] = {
        id: id,
        phrase: keyword.phrase || keyword.keyword || "",
        wordstat_count: Number(keyword.wordstat_count || keyword.volume || 0),
        intent: keyword.intent || "",
        cpc: Number(keyword.cpc || 0)
      };
    });

    var positionDate = seoLatest(source, "domain_keyword_stats", "positions");
    seoArray(source.positions).forEach(function (position) {
      if (!position) return;
      var date = position.snapshot_date || positionDate;
      if (positionDate && date && date !== positionDate) return;
      var domainId = position.d != null ? position.d : position.domain_id;
      var keywordId = position.k != null ? position.k : position.keyword_id;
      var value = position.p != null ? position.p : position.position;
      if (domainId == null || keywordId == null || value == null || value === "") return;
      value = Number(value);
      if (!isFinite(value) || value <= 0) return;
      index.positions.push({
        d: seoId(domainId), k: seoId(keywordId),
        e: String(position.e || position.engine || "").toLowerCase(),
        r: String(position.r || position.region || "").toLowerCase(),
        p: value, date: date || ""
      });
    });

    var adsDate = seoLatest(source, "ads", "ads");
    seoArray(source.ads).forEach(function (ad) {
      if (!ad) return;
      var date = ad.snapshot_date || adsDate;
      if (adsDate && date && date !== adsDate) return;
      index.ads.push({
        raw: ad,
        d: seoId(ad.domain_id != null ? ad.domain_id : ad.d),
        k: seoId(ad.keyword_id != null ? ad.keyword_id : ad.k),
        e: String(ad.engine || ad.e || "").toLowerCase(),
        r: String(ad.region || ad.r || "").toLowerCase(),
        date: date || ""
      });
    });
    seoCache = index;
    return index;
  }

  function seoDomainId(index, value) {
    var name = seoNormalizeDomain(value);
    if (!name) return null;
    if (index.domainIds[name] && index.domainIds[name].length) {
      return index.domainIds[name][0];
    }
    // Поддерживаем www./subdomain в данных без неявного совпадения по подстроке.
    var names = Object.keys(index.domainIds);
    for (var i = 0; i < names.length; i++) {
      var candidate = names[i];
      if ((name.length > candidate.length && name.slice(-(candidate.length + 1)) === "." + candidate) ||
          (candidate.length > name.length && candidate.slice(-(name.length + 1)) === "." + name)) {
        return index.domainIds[candidate][0];
      }
    }
    return null;
  }

  function seoMatches(row, region, engine) {
    region = String(region || "all").toLowerCase();
    engine = String(engine || "all").toLowerCase();
    return (!region || region === "all" || row.r === region) &&
           (!engine || engine === "all" || row.e === engine);
  }

  function seoBestPositions(index, domainId, region, engine) {
    var best = {};
    index.positions.forEach(function (position) {
      if (position.d !== String(domainId) || !seoMatches(position, region, engine)) return;
      if (best[position.k] == null || position.p < best[position.k]) {
        best[position.k] = position.p;
      }
    });
    return best;
  }

  function seoAdsRows(index, domainId, region, engine) {
    return index.ads.filter(function (ad) {
      return ad.d === String(domainId) && seoMatches(ad, region, engine);
    }).map(function (ad) {
      var row = {};
      Object.keys(ad.raw).forEach(function (key) { row[key] = ad.raw[key]; });
      var keyword = index.keywords[ad.k] || {};
      if (row.domain_id == null) row.domain_id = ad.d;
      if (row.keyword_id == null) row.keyword_id = ad.k;
      if (!row.engine) row.engine = ad.e;
      if (!row.region) row.region = ad.r;
      row.phrase = keyword.phrase || row.phrase || "";
      row.keyword = keyword.phrase || row.keyword || row.phrase;
      row.wordstat_count = keyword.wordstat_count || row.wordstat_count || 0;
      row.intent = keyword.intent || row.intent || "";
      return row;
    }).sort(function (a, b) {
      return Number(b.est_daily_budget || 0) - Number(a.est_daily_budget || 0);
    });
  }

  function seoLimit(rows, value) {
    if (value == null || value === "") return rows;
    var limit = parseInt(value, 10);
    return isFinite(limit) && limit >= 0 ? rows.slice(0, limit) : rows;
  }

  function seoGap(params) {
    var index = seoBuildIndex();
    if (!index) return seoError("SEO-данные не включены: добавьте seo_snapshot.json", 503);
    var my = seoNormalizeDomain(params.my);
    var comp = seoNormalizeDomain(params.comp);
    if (!my || !comp) return seoError("Укажите оба домена");
    if (my === comp) return seoError("Выберите два разных домена");
    var myId = seoDomainId(index, my);
    var compId = seoDomainId(index, comp);
    if (!myId || !compId) return seoError("Домен не найден в SEO-снимке", 404);

    var region = String(params.region || "all").toLowerCase();
    var engine = String(params.engine || "all").toLowerCase();
    var myBest = seoBestPositions(index, myId, region, engine);
    var compBest = seoBestPositions(index, compId, region, engine);
    var rows = [];
    Object.keys(compBest).forEach(function (keywordId) {
      var position = compBest[keywordId];
      if (position > 10) return;
      // NOT EXISTS: у нашего домена нет позиции <= 50 в том же срезе.
      if (myBest[keywordId] != null && myBest[keywordId] <= 50) return;
      var keyword = index.keywords[keywordId];
      if (!keyword) return;
      rows.push({
        keyword: keyword.phrase, phrase: keyword.phrase, keyword_id: keyword.id,
        comp_position: position, competitor_pos: position,
        volume: keyword.wordstat_count, wordstat_count: keyword.wordstat_count,
        cpc: keyword.cpc, intent: keyword.intent
      });
    });
    rows.sort(function (a, b) {
      if (b.volume !== a.volume) return b.volume - a.volume;
      var aa = String(a.keyword), bb = String(b.keyword);
      return aa < bb ? -1 : aa > bb ? 1 : 0;
    });
    var total = rows.length;
    var missingWordstat = rows.reduce(function (sum, row) {
      return sum + Number(row.wordstat_count || 0);
    }, 0);
    var adsRows = seoAdsRows(index, compId, region, engine);
    // Как в server.py: в data не больше 50 строк, а missing_phrases — общий итог.
    rows = seoLimit(rows, params.limit == null || params.limit === "" ? 50 : params.limit);
    return Promise.resolve([200, {
      my: my, comp: comp, region: region, engine: engine,
      latest: seoLatest(index.source, "domain_keyword_stats", "positions"),
      missing_phrases: total, missing_wordstat: missingWordstat,
      ads_rows: adsRows.length, data: rows, rows: rows
    }]);
  }

  function seoAds(params) {
    var index = seoBuildIndex();
    if (!index) return seoError("SEO-данные не включены: добавьте seo_snapshot.json", 503);
    var domain = seoNormalizeDomain(params.domain);
    if (!domain) return seoError("Укажите домен");
    var domainId = seoDomainId(index, domain);
    if (!domainId) return seoError("Домен не найден в SEO-снимке", 404);
    var region = String(params.region || "all").toLowerCase();
    var engine = String(params.engine || "all").toLowerCase();
    var allRows = seoAdsRows(index, domainId, region, engine);
    var dailyBudget = allRows.reduce(function (sum, row) {
      return sum + Number(row.est_daily_budget || 0);
    }, 0);
    var clicksDay = allRows.reduce(function (sum, row) {
      return sum + Number(row.est_clicks_day || 0);
    }, 0);
    var avgCpc = 0;
    if (allRows.length) {
      avgCpc = allRows.reduce(function (sum, row) {
        return sum + Number(row.est_cpc || 0);
      }, 0) / allRows.length;
    }
    var summary = {
      keywords_bought: allRows.length,
      daily_budget: Math.round(dailyBudget),
      monthly_budget: Math.round(dailyBudget * 30),
      avg_cpc: Math.round(avgCpc * 100) / 100,
      clicks_day: Math.round(clicksDay * 10) / 10
    };
    var byEngine = {};
    allRows.forEach(function (row) {
      var key = row.engine || "all";
      byEngine[key] = (byEngine[key] || 0) + 1;
    });
    var rows = seoLimit(allRows, params.limit == null || params.limit === "" ? 50 : params.limit);
    return Promise.resolve([200, {
      domain: index.domains[domainId].name, latest: seoLatest(index.source, "ads", "ads"),
      region: region, engine: engine, ads_rows: allRows.length,
      summary: summary, by_engine: byEngine, rows: rows, data: rows
    }]);
  }

  // local-api.js является точкой входа offline API, поэтому обёртка работает
  // и для fetch('/api/...'), и для прямых вызовов RZ.api.handle(...).
  RZ.api.handle = function (path, params, method, body) {
    var clean = String(path || "").replace(/^\/api\//, "").replace(/\/+$/, "");
    var verb = String(method || "GET").toUpperCase();
    if (verb === "GET" && clean === "seo/gap") return seoGap(params || {});
    if (verb === "GET" && clean === "seo/ads") return seoAds(params || {});
    return originalApiHandle.call(this, path, params, method, body);
  };
  root.RZ.seo = {
    gap: seoGap, ads: seoAds, normalizeDomain: seoNormalizeDomain
  };

  function jsonResponse(data, status) {
    var body = JSON.stringify(data);
    try {
      return new Response(body, {
        status: status || 200,
        headers: { "Content-Type": "application/json; charset=utf-8" }
      });
    } catch (e) {
      return {
        ok: (status || 200) < 400, status: status || 200,
        json: function () { return Promise.resolve(data); },
        text: function () { return Promise.resolve(body); }
      };
    }
  }

  function parseQuery(qs) {
    var out = {};
    if (!qs) return out;
    qs.split("&").forEach(function (kv) {
      if (!kv) return;
      var eq = kv.indexOf("=");
      var k = eq >= 0 ? kv.slice(0, eq) : kv;
      var v = eq >= 0 ? kv.slice(eq + 1) : "";
      try { out[decodeURIComponent(k)] = decodeURIComponent(v.replace(/\+/g, " ")); }
      catch (e) { out[k] = v; }
    });
    return out;
  }

  root.fetch = function (input, init) {
    var url = typeof input === "string" ? input : (input && input.url) || "";
    var idx = url.indexOf("/api/");
    if (idx < 0) {
      if (originalFetch) return originalFetch(input, init);
      return Promise.resolve(jsonResponse({ error: "офлайн" }, 503));
    }
    var rest = url.slice(idx + 5);
    var qi = rest.indexOf("?");
    var path = qi >= 0 ? rest.slice(0, qi) : rest;
    var params = parseQuery(qi >= 0 ? rest.slice(qi + 1) : "");
    var method = ((init && init.method) || (input && input.method) || "GET").toUpperCase();
    var body = null;
    if (init && init.body) {
      try { body = JSON.parse(init.body); } catch (e) { body = null; }
    }
    return RZ.api.handle(path, params, method, body).then(function (r) {
      // включили/выключили автообход — сразу меняем расписание фоновых задач
      if (path === "scheduler" && method === "POST") syncBackground();
      return jsonResponse(r[1], r[0]);
    });
  };

  // ------------------------------------------------- файлы отчётов и экспорт
  function bridgeSave(name, content, mime) {
    var b = root.RZBridge;
    if (b && typeof b.saveFile === "function") {
      try {
        var res = b.saveFile(name, content, mime || "text/plain");
        return res || "ok";
      } catch (e) {
        return "err: " + e;
      }
    }
    return "err: нет доступа к файлам";
  }

  function overlay(title, html) {
    var old = document.getElementById("rzFileView");
    if (old) old.parentNode.removeChild(old);
    var back = document.createElement("div");
    back.id = "rzFileView";
    back.style.cssText =
      "position:fixed;inset:0;z-index:99999;background:rgba(23,26,29,.72);" +
      "display:flex;flex-direction:column;padding:10px;box-sizing:border-box";
    var bar = document.createElement("div");
    bar.style.cssText =
      "display:flex;gap:8px;align-items:center;background:#171A1D;color:#fff;padding:8px 10px;border-radius:6px 6px 0 0;" +
      "font:600 12px/1.2 system-ui,Arial,sans-serif";
    var t = document.createElement("div");
    t.textContent = title;
    t.style.cssText = "flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap";
    var close = document.createElement("button");
    close.textContent = "Закрыть";
    close.style.cssText =
      "background:#D62B1F;color:#fff;border:0;border-radius:4px;padding:6px 12px;font:600 11px system-ui,Arial";
    close.onclick = function () { back.parentNode.removeChild(back); };
    bar.appendChild(t);
    bar.appendChild(close);
    var frame = document.createElement("iframe");
    frame.style.cssText = "flex:1;width:100%;border:0;background:#fff;border-radius:0 0 6px 6px";
    frame.setAttribute("sandbox", "allow-same-origin");
    frame.srcdoc = html;
    back.appendChild(bar);
    back.appendChild(frame);
    document.body.appendChild(back);
  }

  function fileName(rep) {
    var ext = String(rep.fmt || "HTML").toUpperCase() === "CSV" ? "csv" : "html";
    return "fayerprom-report-" + rep.id + "." + ext;
  }

  function openReport(id, download) {
    RZ.api.handle("reports/" + id + "/file", {}, "GET", null).then(function (r) {
      if (r[0] !== 200) return;
      var rep = r[1];
      var isCsv = String(rep.fmt).toUpperCase() === "CSV";
      if (download) {
        var res = bridgeSave(fileName(rep), rep.body, isCsv ? "text/csv" : "text/html");
        if (root.RZ && root.rzToast) root.rzToast(res.indexOf("err") === 0 ? res : "Сохранено: " + res, res.indexOf("err") === 0);
        else if (res.indexOf("err") === 0) overlay(rep.title, "<pre style='padding:16px'>" + escapeHtml(rep.body.slice(0, 4000)) + "</pre>");
        return;
      }
      var html = isCsv
        ? "<pre style='padding:16px;font:12px/1.5 monospace;white-space:pre-wrap'>" +
          escapeHtml(rep.body) + "</pre>"
        : rep.body;
      overlay(rep.title + " · " + rep.period, html);
    });
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"]/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c];
    });
  }

  function saveCsvExport() {
    var csv = RZ.api.productsCsv();
    var name = "fayerprom-razvedka-" + new Date().toISOString().slice(0, 10) + ".csv";
    var res = bridgeSave(name, csv, "text/csv");
    if (res.indexOf("err") === 0) {
      overlay("Экспорт позиций (CSV)", "<pre style='padding:16px;font:12px/1.5 monospace;white-space:pre-wrap'>" +
        escapeHtml(csv.slice(0, 20000)) + "</pre>");
    }
  }

  function closestAnchor(el) {
    // Element.closest есть не во всех старых WebView — поднимаемся вручную
    while (el && el !== document) {
      if (el.tagName && el.tagName.toLowerCase() === "a" && el.getAttribute("href")) return el;
      el = el.parentNode;
    }
    return null;
  }

  // перехват клика по ссылкам на файлы: в приложении это не адрес сервера
  document.addEventListener("click", function (ev) {
    var a = closestAnchor(ev.target);
    if (!a) return;
    var href = a.getAttribute("href") || "";
    var m = /^\/api\/reports\/(\d+)\/file/.exec(href);
    if (m) {
      ev.preventDefault();
      openReport(m[1], href.indexOf("download=1") >= 0);
      return;
    }
    if (/^\/api\/export\/products/.test(href)) {
      ev.preventDefault();
      saveCsvExport();
    }
  }, true);

  // ------------------------------------------- фоновый обход (JobScheduler)
  function syncBackground() {
    var b = root.RZBridge;
    if (!b || typeof b.setBackgroundMonitoring !== "function") return "";
    try {
      return b.setBackgroundMonitoring(RZ.api.schedulerState().enabled);
    } catch (e) {
      return "err: " + e;
    }
  }

  // ----------------------------------------------------------- планировщик
  function tick() {
    try { RZ.api.schedulerTick(); } catch (e) { /* ignore */ }
  }
  setTimeout(function () { syncBackground(); tick(); }, 4000);
  setInterval(tick, 60000);

  // подсказка для интерфейса
  root.__LOCAL_MODE__ = {
    products: RZ.api.productsPayload({ limit: 1 }).total,
    seeded_at: store.seeded_at,
    platform: (root.RZBridge && root.RZBridge.platform) ? root.RZBridge.platform() : "web",
    background: (root.RZBridge && root.RZBridge.monitoringState) ? root.RZBridge.monitoringState() : "нет"
  };
})(typeof window !== "undefined" ? window : globalThis);

/* --- RZ bridge shim для MainActivity (APK) --- */
;(function(){
  try {
    window.RZ = window.RZ || {};
    if (typeof window.RZ.applyPriceUpdate !== 'function') {
      window.RZ.applyPriceUpdate = function(payload){
        payload = payload || {};
        try {
          if (window.RZ && window.RZ.imp && typeof window.RZ.imp.applyPriceUpdate === 'function')
            return window.RZ.imp.applyPriceUpdate(payload);
        } catch(e) {}
        try {
          var snap = window.__SNAPSHOT__;
          if (snap && Array.isArray(snap.products) && payload.productId != null) {
            for (var i = 0; i < snap.products.length; i++) {
              if (String(snap.products[i].id) === String(payload.productId)) {
                snap.products[i].price = payload.price;
                break;
              }
            }
          }
        } catch(e) {}
        try { window.dispatchEvent(new CustomEvent('rz:price-updated', { detail: payload })); } catch(e) {}
        return 'OK';
      };
    }
  } catch(e) {}
})();
