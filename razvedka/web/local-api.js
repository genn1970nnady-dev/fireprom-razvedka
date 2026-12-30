/* Локальный режим: приложение работает без сервера.
 *
 * Подменяет fetch на локальный API (rz/rz-api.js), перехватывает ссылки на файлы
 * отчётов и экспорт, включает планировщик на время работы приложения.
 * Загружается после snapshot.js и модулей rz/*, но до app.js.
 */
(function (root) {
  "use strict";

  var RZ = root.RZ;
  if (!RZ || !RZ.api) return;

  var store = RZ.store.open();
  var originalFetch = root.fetch ? root.fetch.bind(root) : null;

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
