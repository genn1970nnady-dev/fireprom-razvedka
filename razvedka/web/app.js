/* «Разведка» — клиент конкурентной разведки ФАЙЕРПРОМ.
   Работает поверх REST-API сервера (см. server.py). */
(function () {
  "use strict";

  // ------------------------------------------------------------------ utils
  var $ = function (s, c) { return (c || document).querySelector(s); };
  var $$ = function (s, c) { return Array.prototype.slice.call((c || document).querySelectorAll(s)); };
  var nf = function (n) {
    if (n === null || n === undefined || isNaN(n)) return "—";
    return Math.round(n).toLocaleString("ru-RU").replace(/\u00a0/g, " ");
  };
  var money = function (n) { return n === null || n === undefined ? "—" : nf(n) + " ₽"; };
  var esc = function (s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };
  var signed = function (v, d) {
    if (v === null || v === undefined) return "—";
    return (v > 0 ? "+" : "−") + Math.abs(v).toFixed(d == null ? 1 : d).replace(".", ",");
  };
  var initials = function (name) {
    var w = String(name || "—").replace(/[«»"]/g, "").split(/\s+/).filter(Boolean);
    return ((w[0] || "?")[0] + (w[1] ? w[1][0] : "")).toUpperCase();
  };
  var PALETTE = ["#8C2F26", "#2C4A52", "#7A5C2E", "#3D3A63", "#4A5D3A", "#6B3A52", "#2F5C55", "#5A4632"];
  var colorFor = function (name) {
    var h = 0, s = String(name || "");
    for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) % 9973;
    return PALETTE[h % PALETTE.length];
  };
  var nowTime = function () { return new Date().toLocaleTimeString("ru-RU").slice(0, 5); };
  var plural = function (n, one, few, many) {
    var m10 = n % 10, m100 = n % 100;
    if (m10 === 1 && m100 !== 11) return one;
    if (m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20)) return few;
    return many;
  };

  // ------------------------------------------------------------------ state
  var state = {
    view: "overview",
    diff: "below",
    onlyWatch: false,
    filters: { q: "", cat: "all", comp: "all", sort: "delta-asc" },
    ov: null,
    items: [],
    sources: null,
    reports: [],
    boot: { cats: [], regions: [], queries: [], our_prices: [] },
    seedWave: "all",
    seedRegion: "all",
    drawerId: null,
    scanning: false,
    scanTimer: null,
    parseUrl: ""
  };
  var CATS = [];

  // -------------------------------------------------------------------- api
  function api(path, opts) {
    opts = opts || {};
    var cfg = { method: opts.method || "GET", headers: {} };
    if (opts.body) {
      cfg.headers["Content-Type"] = "application/json";
      cfg.body = JSON.stringify(opts.body);
    }
    return fetch("/api/" + path, cfg).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        if (!r.ok) throw new Error(data.error || ("HTTP " + r.status));
        return data;
      });
    });
  }

  function toast(html, warn) {
    var w = $("#toasts"), t = document.createElement("div");
    t.className = "toast" + (warn ? " warn" : "");
    t.innerHTML = '<svg class="ic"><use href="#' + (warn ? "i-alert" : "i-check") + '"/></svg><div>' + html + "</div>";
    w.appendChild(t);
    setTimeout(function () {
      t.style.transition = "opacity .3s,transform .3s";
      t.style.opacity = "0";
      t.style.transform = "translateY(8px)";
      setTimeout(function () { t.remove(); }, 320);
    }, 4600);
  }

  function copyText(txt) {
    if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(txt);
    var t = document.createElement("textarea");
    t.value = txt;
    document.body.appendChild(t);
    t.select();
    try { document.execCommand("copy"); } catch (e) {}
    t.remove();
    return Promise.resolve();
  }

  // --------------------------------------------------------------- fragments
  function deltaChip(v, kind) {
    if (v === null || v === undefined) {
      return kind === "typical"
        ? '<span class="chip flat" title="Сопоставлено по категории">типовой</span>'
        : '<span class="chip amber">нет аналога</span>';
    }
    var c = v < -0.05 ? "bad" : (v > 0.05 ? "good" : "flat");
    return '<span class="chip ' + c + '">' + signed(v, 1) + "%</span>";
  }
  function b2bTags(arr) {
    if (!arr || !arr.length) return "";
    return arr.slice(0, 4).map(function (b) { return '<span class="b2b-badge">' + esc(b) + "</span>"; }).join("");
  }
  function regTag(reg) { return reg ? '<span class="reg-badge">' + esc(reg) + "</span>" : ""; }
  function sparkline(vals, color, w, h) {
    if (!vals || !vals.length) return "";
    if (vals.length === 1) vals = [vals[0], vals[0]];
    var min = Math.min.apply(null, vals), max = Math.max.apply(null, vals), rng = (max - min) || 1;
    var pts = vals.map(function (v, i) {
      return [i / (vals.length - 1) * (w - 2) + 1, h - 3 - ((v - min) / rng) * (h - 6)];
    });
    var d = "M" + pts.map(function (p) { return p[0].toFixed(1) + " " + p[1].toFixed(1); }).join(" L");
    return "<path d='" + d + "' fill='none' stroke='" + color + "' stroke-width='1.5' stroke-linejoin='round' stroke-linecap='round'/>";
  }
  function statusChip(c) {
    if (c.status === "ok") return '<span class="chip good"><i class="dot-s"></i>активен</span>';
    if (c.status === "robots") return '<span class="chip amber"><i class="dot-s"></i>robots</span>';
    if (c.status === "error") return '<span class="chip bad"><i class="dot-s"></i>ошибка</span>';
    return '<span class="chip flat"><i class="dot-s"></i>ожидает</span>';
  }

  // ---------------------------------------------------------------- overview
  function renderOverview() {
    var ov = state.ov;
    if (!ov) return;
    var k = ov.kpi;

    // KPI
    var idx = k.index;
    $("#kIndex").innerHTML = (idx == null ? "—" : idx.toFixed(1).replace(".", ",")) + "<small>пунктов</small>";
    var trendEl = $("#kIndexTrend");
    if (idx == null) {
      trendEl.textContent = "нет сопоставлений";
      $("#spIndex").innerHTML = "";
    } else {
      var diff = idx - 100;
      trendEl.textContent = (Math.abs(diff) < 0.05)
        ? "на уровне рынка"
        : (diff < 0 ? "рынок на " + Math.abs(diff).toFixed(1).replace(".", ",") + " п. дешевле нас"
                    : "рынок на " + diff.toFixed(1).replace(".", ",") + " п. дороже нас");
      var useEl = trendEl.parentNode.querySelector("use");
      if (useEl) useEl.setAttribute("href", diff < 0 ? "#i-arr-dn" : "#i-arr-up");
      var series = (ov.series || []).map(function (s) { return s.index; });
      $("#spIndex").innerHTML = sparkline(series, "#F08A80", 78, 24);
    }
    $("#kPositions").textContent = nf(k.positions);
    $("#kPositionsDelta").textContent = "сопоставлено " + nf(k.matched) + " из " + nf(k.positions);
    $("#kRisk").innerHTML = nf(k.risk) + "<small>из " + nf(k.matched) + "</small>";
    $("#kRiskDelta").textContent = k.matched
      ? Math.round(k.risk / k.matched * 100) + "% сопоставленных позиций"
      : "нет сопоставлений";
    $("#kB2B").textContent = nf(k.b2b);
    $("#spChanges").innerHTML = sparkline((ov.series || []).map(function (s) { return s.index; }), "#167A55", 78, 24);

    // шапка/сайдбар
    $("#syncTime").textContent = k.last_scan ? k.last_scan.slice(11, 16) : "—";
    $("#monLast").textContent = "СИНХР. " + (k.last_scan ? k.last_scan.slice(11, 16) : "—");
    $("#monPlan").textContent = k.sources_ok + " / " + k.sources;
    $("#monBar").style.width = (k.sources ? Math.min(100, k.sources_ok / k.sources * 100) : 0) + "%";
    $("#monTitle").textContent = state.scanning ? "Идёт обход" : "Мониторинг активен";
    $("#subSrc").textContent = k.sources;
    $("#subPos").textContent = nf(k.positions);
    $("#navSrcCount").textContent = k.sources;
    $("#navProdCount").textContent = nf(k.positions);
    $("#navWatch").textContent = state.items.filter(function (i) { return i.watch; }).length;
    $("#footCount").textContent = nf(k.positions) + " SKU";
    $("#footUpd").textContent = "обновлено " + (k.last_scan || "—");
    $("#bellCount").textContent = ov.signals ? ov.signals.length : 0;
    $("#rangeLabel").textContent = k.last_scan ? "сканировано " + k.last_scan.slice(0, 16) : "не запускалось";
    $("#tapeTime").textContent = "MSK " + nowTime();
    $("#ovFlag").textContent = state.scanning ? "PARSING" : (k.last_scan ? "LIVE" : "READY");
    $("#lastRun").textContent = k.last_scan
      ? k.last_scan + " · " + k.sources_ok + " " + plural(k.sources_ok, "источник", "источника", "источников") +
        " · " + nf(k.positions) + " " + plural(k.positions, "позиция", "позиции", "позиций")
      : "— ещё не запускался";

    renderTape(ov);
    renderPositioning(ov);
    renderSignals(ov);
    renderCompetitors(ov);
    renderDiff(ov);
    renderCats("#catList", ov.categories);
  }

  function renderTape(ov) {
    var host = $("#tapeScroll");
    var items = (ov.tape || []).filter(function (t) { return t.type !== "info"; }).slice(0, 10);
    if (!items.length) {
      host.innerHTML = '<span class="tape-item"><span class="t-comp">—</span><span>изменений нет — запустите повторный обход</span></span>';
      return;
    }
    host.innerHTML = items.map(function (t) {
      var sign = t.delta == null ? "" : (t.delta < 0 ? "−" : "+") + Math.abs(t.delta).toFixed(1).replace(".", ",") + "%";
      return '<span class="tape-item" title="' + esc(t.title) + '">' +
        '<span class="t-comp">' + esc(t.comp || "—") + "</span><b>" + esc(t.title.replace(/^[^:]+:\s*/, "").slice(0, 34)) + "</b>" +
        '<span class="t-d">' + esc(sign || "новое") + "</span></span>";
    }).join("");
  }

  function renderPositioning(ov) {
    var rows = (ov.positioning || []).filter(function (p) { return p.delta != null; });
    var maxAbs = 15;
    var html = rows.map(function (r) {
      var half = Math.min(50, Math.abs(r.delta) / maxAbs * 50);
      var side = r.delta < 0 ? (50 - half) : 50;
      return '<div class="posrow" data-goto="sources" role="button" tabindex="0">' +
        '<div class="pname"><span class="clogo" style="width:17px;height:17px;font-size:7px;background:' + colorFor(r.name) + '">' + esc(initials(r.name)) + "</span><span>" + esc(r.name) + "</span></div>" +
        '<div class="ptrack"><span class="zero"></span><span class="fill ' + (r.delta > 0 ? "good" : "") + '" style="left:' + side + "%;width:" + half + '%"></span></div>' +
        '<div class="pval ' + (r.delta < 0 ? "down" : (r.delta > 0 ? "up" : "flat")) + '">' + signed(r.delta, 1) + "%</div></div>";
    }).join("");
    var us = '<div class="posrow us"><div class="pname"><svg style="width:15px;height:15px" viewBox="0 0 34 34"><rect width="34" height="34" fill="#D62B1F"/><path d="M17 4.5l9.5 3.4v8.4c0 5.9-4.2 10.4-9.5 12.4-5.3-2-9.5-6.5-9.5-12.4V7.9L17 4.5z" fill="#fff"/></svg><span>ФАЙЕРПРОМ</span></div><div class="ptrack"><span class="zero"></span><span class="me"></span></div><div class="pval">база</div></div>';
    $("#posRows").innerHTML = us + (html || '<div style="padding:14px 16px;font-family:var(--mono);font-size:10px;color:var(--muted)">пока нет сопоставленных позиций — запустите парсинг</div>');
    $("#posCount").textContent = rows.length + " конк.";
  }

  var SIG_META = {
    price_down: { cls: "risk", icon: "i-arr-dn", label: "снижение" },
    price_up: { cls: "opp", icon: "i-arr-up", label: "рост" },
    new: { cls: "opp", icon: "i-plus", label: "новая позиция" },
    error: { cls: "risk", icon: "i-alert", label: "ошибка" },
    info: { cls: "info", icon: "i-bell", label: "инфо" }
  };
  function signalRow(s) {
    var m = SIG_META[s.type] || SIG_META.info;
    return '<div class="sig ' + m.cls + '" data-signal="' + s.id + '">' +
      '<span class="sdot"><svg class="ic"><use href="#' + m.icon + '"/></svg></span>' +
      '<div style="min-width:0;flex:1"><div class="st">' + esc(s.title) + "</div>" +
      '<div class="sm"><span class="tag">' + m.label + "</span>" +
      (s.detail ? "<span>" + esc(s.detail) + "</span>" : "") +
      (s.at ? "<span>· " + esc(String(s.at).slice(11, 16)) + "</span>" : "") +
      "</div></div>" +
      (s.delta != null ? '<div style="flex:none">' + deltaChip(s.delta) + "</div>" : "") +
      "</div>";
  }
  function renderSignals(ov) {
    var host = $("#sigList");
    var list = ov.signals || [];
    host.innerHTML = list.length
      ? list.slice(0, 5).map(signalRow).join("")
      : '<div class="rep-empty">Сигналов пока нет.<br>Они появятся после первого обхода и при изменении цен.</div>';
  }

  function renderCompetitors(ov) {
    var host = $("#compBody");
    var comps = ov.competitors || [];
    if (!comps.length) {
      host.innerHTML = '<tr><td colspan="7"><div class="rep-empty">Источников нет. Добавьте первый каталог конкурента.</div></td></tr>';
      return;
    }
    host.innerHTML = comps.map(function (c) {
      return '<tr class="click" data-comp-row="' + c.id + '">' +
        "<td><div class=\"cell-comp\"><span class=\"clogo\" style=\"background:" + colorFor(c.name) + '">' + esc(initials(c.name)) + "</span><div style=\"min-width:0\">" +
        '<span style="display:block;color:var(--ink);font-weight:600;line-height:1.3">' + esc(c.name) + "</span>" +
        '<span style="display:block;font-family:var(--mono);font-size:8.5px;color:var(--muted)">' + esc(c.region || "—") + "</span></div></div></td>" +
        '<td class="hide-sm"><div style="display:flex;flex-wrap:wrap;gap:2px">' + b2bTags(c.b2b || []) + regTag(c.region) + "</div></td>" +
        '<td class="num">' + nf(c.products) + "</td>" +
        '<td class="num hide-sm">' + money(c.avg_price) + "</td>" +
        '<td class="num">' + (c.avg_delta == null ? '<span class="chip flat">нет</span>' : deltaChip(c.avg_delta)) + "</td>" +
        '<td class="num hide-sm soft">' + esc(c.last_scan ? c.last_scan.slice(5, 16) : "—") + "</td>" +
        '<td><button class="icon-btn" style="width:24px;height:24px" data-scan-one="' + c.id + '" title="Обойти источник"><svg class="ic" style="width:12px;height:12px"><use href="#i-refresh"/></svg></button></td></tr>';
    }).join("");
  }

  function renderDiff(ov) {
    var host = $("#diffList");
    var list = (state.diff === "below" ? ov.diff.below : ov.diff.above) || [];
    if (!list.length) {
      host.innerHTML = '<div class="rep-empty">Пока нет сопоставленных позиций в этой выборке</div>';
      return;
    }
    host.innerHTML = list.slice(0, 5).map(function (p) {
      var d = p.delta;
      return '<div class="sig ' + (d < 0 ? "risk" : "opp") + '" style="align-items:center" data-pid="' + p.id + '">' +
        '<span class="sdot" style="width:26px;height:26px"><svg class="ic"><use href="#' + (d < 0 ? "i-arr-dn" : "i-arr-up") + '"/></svg></span>' +
        '<div style="min-width:0;flex:1"><div class="st" style="font-size:11px">' + esc(p.name) + "</div>" +
        '<div class="sm"><span>' + esc(p.comp) + "</span><span>·</span><span>" + esc(p.size || p.cat_name) + "</span></div></div>" +
        '<div style="text-align:right;flex:none"><div class="mono" style="font-size:10.5px">' + money(p.price) + "</div>" +
        '<div style="font-size:9px;color:var(--muted)">у нас ' + money(p.our_price) + "</div></div>" +
        '<div style="flex:none;margin-left:6px">' + deltaChip(d) + "</div></div>";
    }).join("");
  }

  function renderCats(target, cats) {
    var host = $(target);
    if (!host) return;
    var cs = (cats || []).filter(function (c) { return c.count > 0 && c.delta != null; });
    if (!cs.length) {
      host.innerHTML = '<div class="rep-empty">Категории появятся после первых сопоставлений</div>';
      return;
    }
    var max = Math.max.apply(null, cs.map(function (c) { return Math.abs(c.delta); }).concat([1]));
    host.innerHTML = cs.map(function (c) {
      var w = Math.max(4, Math.abs(c.delta) / max * 100);
      var col = c.delta <= 0 ? "var(--red)" : "#3E9C74";
      return '<div class="cat-row"><div class="ct"><b>' + esc(c.name) + "</b>" +
        '<span style="color:' + (c.delta <= 0 ? "var(--red-dark)" : "var(--green)") + '">' + signed(c.delta, 1) + "%</span></div>" +
        '<div class="cbar"><i style="width:' + w + "%;background:" + col + '"></i></div>' +
        '<div class="cm"><span>рынок ' + nf(c.avg_market) + " ₽</span><span>ФП " + nf(c.avg_our) + " ₽</span><span>" + c.count + " SKU</span></div></div>";
    }).join("");
  }

  // ---------------------------------------------------------------- products
  function filteredItems() {
    var f = state.filters, q = f.q.toLowerCase();
    var list = state.items.filter(function (p) {
      if (q && !(p.name.toLowerCase().indexOf(q) >= 0 || p.comp.toLowerCase().indexOf(q) >= 0 ||
                 p.our_sku.toLowerCase().indexOf(q) >= 0 || p.b2b.join(" ").toLowerCase().indexOf(q) >= 0)) return false;
      if (f.cat !== "all" && String(p.cat) !== String(f.cat)) return false;
      if (f.comp !== "all" && String(p.comp_id) !== String(f.comp)) return false;
      if (state.onlyWatch && !p.watch) return false;
      return true;
    });
    var key = {
      "delta-asc": function (a, b) { return (a.delta == null) - (b.delta == null) || (a.delta == null ? 0 : a.delta - b.delta); },
      "delta-desc": function (a, b) { return (a.delta == null) - (b.delta == null) || (b.delta == null ? 0 : b.delta - a.delta); },
      "price-desc": function (a, b) { return b.price - a.price; },
      "price-asc": function (a, b) { return a.price - b.price; },
      "updated": function (a, b) { return String(b.updated).localeCompare(String(a.updated)); },
      "name": function (a, b) { return a.name.localeCompare(b.name, "ru"); }
    }[f.sort] || function (a, b) { return a.price - b.price; };
    return list.sort(key);
  }

  function renderProducts() {
    var host = $("#prodBody");
    var list = filteredItems();
    host.innerHTML = list.slice(0, 400).map(function (p) {
      var analog = p.our_price != null
        ? '<span style="color:var(--ink-2)">' + money(p.our_price) + '</span><span style="display:block;font-size:8px;color:var(--muted)">' + esc(p.our_sku) +
          (p.match_kind === "typical" ? ' · <span class="match-typical">типовой' + (p.match_seg ? ": " + esc(p.match_seg) : "") + "</span>" : "") + "</span>"
        : '<span style="color:var(--amber);font-size:10px">нет аналога</span>';
      var seg = (p.b2b && p.b2b.length)
        ? '<div style="display:flex;flex-wrap:wrap;gap:2px">' + b2bTags(p.b2b) + "</div>"
        : '<span class="catbar"><i></i>' + esc(p.cat_name) + "</span>";
      return '<tr class="click" data-pid="' + p.id + '">' +
        '<td><div class="cell-name" style="flex-direction:row;align-items:flex-start;gap:6px"><svg class="ic watch-star ' + (p.watch ? "on" : "") + '" style="width:12px;height:12px;margin-top:3px"><use href="#i-star"/></svg>' +
        '<div style="min-width:0"><b>' + esc(p.name) + "</b><span>" + esc(p.size || p.sku || "") + "</span></div></div></td>" +
        '<td><div class="cell-comp"><span class="clogo" style="background:' + colorFor(p.comp) + '">' + esc(initials(p.comp)) + "</span><span>" + esc(p.comp) + "</span></div></td>" +
        '<td class="hide-sm">' + seg + "</td>" +
        '<td class="num">' + money(p.price) + "</td>" +
        '<td class="num">' + analog + "</td>" +
        '<td class="num">' + deltaChip(p.delta, p.match_kind) + "</td>" +
        '<td class="num hide-sm soft">' + esc(String(p.updated).slice(5, 16) || "—") + "</td></tr>";
    }).join("") || '<tr><td colspan="7"><div class="rep-empty">Ничего не найдено. Измените фильтры или запустите парсинг.</div></td></tr>';

    var n = list.length;
    $("#prodCount").textContent = n + " " + plural(n, "позиция", "позиции", "позиций") +
      (n > 400 ? " (показаны первые 400)" : "");
    var matched = state.items.filter(function (p) { return p.our_price; }).length;
    $("#matchRate").textContent = state.items.length
      ? "Сопоставлено: " + matched + " из " + state.items.length + " (" + Math.round(matched / state.items.length * 100) + "%)"
      : "—";
    $("#watchToggle").classList.toggle("btn-dark", state.onlyWatch);
  }

  function renderCompFilters() {
    var sel = $("#pComp"), cat = $("#pCat");
    if (!sel) return;
    var comps = (state.ov && state.ov.competitors) || [];
    sel.innerHTML = '<option value="all">Все конкуренты</option>' + comps.map(function (c) {
      return '<option value="' + c.id + '">' + esc(c.name) + "</option>";
    }).join("");
    sel.value = state.filters.comp;
    if (cat) {
      cat.innerHTML = '<option value="all">Все категории</option>' + CATS.map(function (c, i) {
        return '<option value="' + i + '">' + esc(c) + "</option>";
      }).join("");
      cat.value = state.filters.cat;
    }
  }

  // ----------------------------------------------------------------- matrix
  function renderMatrix() {
    var t = $("#matrixTable");
    if (!t) return;
    var comps = ((state.ov && state.ov.competitors) || []).filter(function (c) { return c.products > 0; });
    var cats = (state.ov && state.ov.categories) || [];
    var used = cats.filter(function (c) { return c.count > 0; });
    if (!used.length || !comps.length) {
      t.innerHTML = "<tbody><tr><td style='padding:20px;font-family:var(--mono);font-size:10px;color:var(--muted)'>Матрица заполнится после первого обхода</td></tr></tbody>";
      return;
    }
    var head = "<thead><tr><th>Категория · базовая комплектация</th>" + comps.map(function (c) {
      return "<th>" + esc(c.name) + "</th>";
    }).join("") + '<th class="our">ФАЙЕРПРОМ</th></tr></thead>';

    var body = "<tbody>" + used.map(function (cat) {
      var cells = comps.map(function (c) {
        var list = state.items.filter(function (p) { return p.cat === cat.cat && p.comp_id === c.id; });
        if (!list.length) return '<td class="na">—</td>';
        var sorted = list.map(function (p) { return p.price; }).sort(function (a, b) { return a - b; });
        var avg = sorted[Math.floor(sorted.length / 2)];
        var d = cat.avg_our ? (avg - cat.avg_our) / cat.avg_our * 100 : 0;
        var cls = d <= -5 ? "hot" : (d < -1.5 ? "warm" : (d < 1.5 ? "" : (d < 5 ? "cool" : "cold")));
        return '<td class="' + cls + '" title="' + signed(d, 1) + '%">' + nf(avg) + "</td>";
      }).join("");
      return "<tr><th>" + esc(cat.name) + '<span class="hint">' + cat.count + " SKU · рынок " + nf(cat.avg_market) + " ₽</span></th>" +
        cells + '<td class="our">' + nf(cat.avg_our) + "</td></tr>";
    }).join("") + "</tbody>";
    t.innerHTML = head + body;

    renderCats("#catListFull", cats);
    var aggr = state.items.filter(function (p) { return p.our_price != null && p.delta != null; })
      .sort(function (a, b) { return a.delta - b.delta; }).slice(0, 6);
    $("#aggrList").innerHTML = aggr.length ? aggr.map(function (p, i) {
      return '<div class="sig" data-pid="' + p.id + '" style="align-items:center">' +
        '<span class="mono" style="width:18px;flex:none;font-size:10px;color:var(--muted)">' + (i + 1 < 10 ? "0" : "") + (i + 1) + "</span>" +
        '<div style="min-width:0;flex:1"><div class="st" style="font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">' + esc(p.name) + "</div>" +
        '<div class="sm"><span>' + esc(p.comp) + "</span><span>·</span><span>" + money(p.price) + " против " + money(p.our_price) + "</span></div></div>" +
        '<div style="flex:none">' + deltaChip(p.delta) + "</div></div>";
    }).join("") : '<div class="rep-empty">Появится после сопоставления позиций</div>';
  }

  // ---------------------------------------------------------------- sources
  function renderSources() {
    var host = $("#srcGrid");
    var src = state.sources;
    if (!src) return;
    var list = src.sources || [];
    var sched = src.scheduler || { enabled: false, sources: [], next_run: null };
    var nextById = {};
    (sched.sources || []).forEach(function (x) { nextById[x.id] = x.next_run; });
    host.innerHTML = list.map(function (c) {
      var paused = c.status !== "ok";
      return '<div class="panel src ' + (paused ? "paused" : "") + '" data-src="' + c.id + '">' +
        '<div class="src-top"><span class="clogo" style="background:' + colorFor(c.name) + '">' + esc(initials(c.name)) + "</span>" +
        '<div class="src-name"><b>' + esc(c.name) + "</b><a href=\"" + esc(c.url) + '" target="_blank" rel="noopener noreferrer">' +
        esc(String(c.url).replace(/^https?:\/\//, "").slice(0, 42)) + '<svg class="ic"><use href="#i-ext"/></svg></a>' +
        '<span class="src-url">' + esc((c.robots_state || "robots.txt: не проверялся") + (c.http_status ? " · HTTP " + c.http_status : "") + (c.elapsed_ms ? " · " + c.elapsed_ms + " мс" : "")) + "</span></div>" +
        statusChip(c) + "</div>" +
        '<div class="src-tags">' + b2bTags(c.b2b || []) + regTag(c.region) + "</div>" +
        '<div class="src-stats"><div><b>' + nf(c.products) + "</b><span>позиций</span></div>" +
        "<div><b>" + money(c.avg_price) + "</b><span>медиана</span></div>" +
        '<div><b class="' + (c.avg_delta == null ? "" : (c.avg_delta < 0 ? "down" : "up")) + '">' + (c.avg_delta == null ? "—" : signed(c.avg_delta, 1) + "%") + "</b><span>Δ к нам</span></div></div>" +
        '<div class="src-freq">Обход<select class="sel" data-freq="' + c.id + '">' +
        ["Каждые 6 часов", "Каждый день", "Раз в неделю", "Вручную"].map(function (f) {
          return "<option" + (f === c.freq ? " selected" : "") + ">" + f + "</option>";
        }).join("") + "</select></div>" +
        '<div class="src-foot"><span class="sync-note">' + esc(
          c.error ? "ошибка: " + c.error.slice(0, 40)
                  : "обход: " + (c.last_scan || "—") + (nextById[c.id] ? " · след. " + String(nextById[c.id]).slice(5, 16) : " · вручную")
        ) + "</span>" +
        '<button class="icon-btn" style="width:25px;height:25px" data-scan-one="' + c.id + '" title="Обойти"><svg class="ic" style="width:12px;height:12px"><use href="#i-refresh"/></svg></button>' +
        '<button class="icon-btn" style="width:25px;height:25px" data-del-src="' + c.id + '" title="Удалить"><svg class="ic" style="width:12px;height:12px"><use href="#i-x"/></svg></button></div></div>';
    }).join("") + '<button class="src-add" data-add-source><span class="plus"><svg class="ic"><use href="#i-plus"/></svg></span><b>Добавить конкурента</b><span>Вставьте ссылку на каталог — сервер соберёт позиции</span></button>';

    var sw = $("#schedSwitch");
    if (sw) sw.checked = !!sched.enabled;
    var sn = $("#schedNext");
    if (sn) {
      sn.textContent = sched.enabled
        ? (sched.next_run ? "след. обход " + String(sched.next_run).slice(5, 16) : "нет источников по расписанию")
        : "автообход выключен";
      sn.style.color = sched.enabled ? "var(--green)" : "var(--amber)";
    }
    var mp = $("#monitorP");
    if (mp) {
      mp.textContent = "Фокус: подъездные двери для МКД · СЗФО. Задержка 1,5 с, robots.txt соблюдается. " +
        (sched.enabled ? "Автообход включён" + (sched.next_run ? ", следующий " + String(sched.next_run).slice(5, 16) : "") : "Автообход выключен — обход только по кнопке") + "." +
        (window.__LOCAL_MODE__ && window.__LOCAL_MODE__.background ? " Фоновый режим: " + window.__LOCAL_MODE__.background + "." : "");
    }

    var last = src.last_scan;
    if (last) {
      var st = { done: "завершён", error: "ошибка", stopped: "остановлен", running: "выполняется" }[last.status] || last.status;
      $("#lastRun").textContent = last.started_at + " → " + (last.finished_at || "…") + " · " + st +
        " · источников " + (last.sources_done || 0) + "/" + (last.sources_total || 0) +
        " · позиций " + (last.products_found || 0) + " · изменений " + (last.changed || 0);
    }
  }

  // ----------------------------------------------------------------- reports
  function renderReports() {
    var host = $("#repList");
    var list = state.reports || [];
    if (!list.length) {
      host.innerHTML = '<div class="rep-empty">Архив пуст.<br>Сформируйте первый отчёт.</div>';
    } else {
      host.innerHTML = list.map(function (r) {
        return '<div class="rep-item"><span class="rep-ico">' + esc(r.fmt || "HTML") + "</span>" +
          '<div class="rt"><b>' + esc(r.title) + "</b><span>" + esc(String(r.created_at).slice(0, 16)) + " · " + r.count + " " + plural(r.count, "строка", "строки", "строк") + "</span></div>" +
          '<a class="icon-btn" style="width:27px;height:27px" href="/api/reports/' + r.id + '/file?download=1" title="Скачать"><svg class="ic" style="width:13px;height:13px"><use href="#i-download"/></svg></a>' +
          ((r.fmt || "HTML").toUpperCase() === "HTML"
            ? '<a class="icon-btn" style="width:27px;height:27px" href="/api/reports/' + r.id + '/file" target="_blank" rel="noopener" title="Открыть"><svg class="ic" style="width:13px;height:13px"><use href="#i-ext"/></svg></a>'
            : "") +
          '<button class="icon-btn" style="width:27px;height:27px" data-del-report="' + r.id + '" title="Удалить"><svg class="ic" style="width:13px;height:13px"><use href="#i-x"/></svg></button></div>';
      }).join("");
    }
    var n = list.length;
    $("#repCount").textContent = n + " " + plural(n, "файл", "файла", "файлов") + " в архиве";
  }

  // ------------------------------------------------------------------- seed
  function renderSeed() {
    var body = $("#seedBody");
    if (!body) return;
    var list = (state.boot.queries || []).filter(function (s) {
      if (state.seedWave !== "all" && String(s.wave) !== String(state.seedWave)) return false;
      if (state.seedRegion !== "all" && s.region !== state.seedRegion) return false;
      return true;
    });
    $("#seedCount").textContent = list.length + " " + plural(list.length, "запрос", "запроса", "запросов");
    if (!list.length) { body.innerHTML = '<div class="rep-empty">Нет запросов по выбранным фильтрам</div>'; return; }

    var waves = {
      1: "Приоритетные B2B (УК / ТСЖ / МКД)",
      2: "Конструктив (домофон, СКУД, оцинковка)",
      3: "Тендеры и капремонт",
      4: "Производство (поиск заводов)"
    };
    var byWave = { 1: [], 2: [], 3: [], 4: [] };
    list.forEach(function (s) { (byWave[s.wave] || (byWave[s.wave] = [])).push(s); });

    var html = "";
    [1, 2, 3, 4].forEach(function (w) {
      if (!byWave[w] || !byWave[w].length) return;
      html += '<div class="wave"><div class="wave-h"><span class="num">' + w + "</span><b>Волна " + w + " · " + waves[w] + "</b><span>" + byWave[w].length + " шт.</span></div><div class=\"seed-grid\">";
      html += byWave[w].map(function (s) {
        return '<div class="seed-item"><span class="reg-badge">' + esc(s.region) + '</span><span class="q" title="' + esc(s.q) + '">' + esc(s.q) + "</span>" +
          '<div class="meta"><button class="abtn" data-seed-copy="' + esc(s.q) + '" title="Скопировать"><svg class="ic"><use href="#i-copy"/></svg></button>' +
          '<button class="abtn" data-seed-yandex="' + esc(s.q) + '" title="Открыть в Яндексе"><svg class="ic"><use href="#i-search"/></svg></button>' +
          '<button class="abtn" data-seed-google="' + esc(s.q) + '" title="Открыть в Google"><svg class="ic"><use href="#i-globe"/></svg></button></div></div>';
      }).join("");
      html += "</div></div>";
    });
    body.innerHTML = html;
  }

  // ----------------------------------------------------------------- drawer
  function openDrawer(pid) {
    state.drawerId = pid;
    $("#drawer").classList.add("on");
    $("#drawerBack").classList.add("on");
    $("#drawer").setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
    $("#dwBody").innerHTML = '<div class="chart-empty">Загрузка карточки…</div>';
    api("products/" + pid).then(function (d) {
      if (!d || d.error) { toast("Позиция не найдена", true); return; }
      state.drawerData = d;
      renderDrawer(d);
    }).catch(function (e) { toast("Ошибка: " + esc(e.message), true); });
  }

  function closeDrawer() {
    $("#drawer").classList.remove("on");
    $("#drawerBack").classList.remove("on");
    $("#drawer").setAttribute("aria-hidden", "true");
    if (!$("#addBack").classList.contains("on") && !$("#bulkBack").classList.contains("on") && !$("#scanBack").classList.contains("on") && !$("#parseBack").classList.contains("on")) {
      document.body.style.overflow = "";
    }
  }

  function historyChart(d) {
    var hist = d.history || [];
    if (hist.length < 2) {
      return '<div class="chart-empty">Недостаточно данных для графика.<br>Цена зафиксирована ' +
        (hist[0] ? esc(String(hist[0].at).slice(0, 16)) : "—") + ". Повторный обход покажет динамику.</div>";
    }
    var vals = hist.map(function (h) { return h.price; });
    var n = vals.length;
    var all = vals.concat(d.item.our_price ? [d.item.our_price] : []);
    var lo = Math.min.apply(null, all), hi = Math.max.apply(null, all);
    var pad = (hi - lo) * 0.22 || Math.max(500, hi * 0.03);
    lo -= pad; hi += pad;
    var W = 420, H = 106, L = 8, R = 412, T = 12, B = 82;
    var X = function (i) { return L + i / (n - 1) * (R - L); };
    var Y = function (v) { return T + (hi - v) / (hi - lo) * (B - T); };
    var pts = vals.map(function (v, i) { return [X(i), Y(v)]; });
    var line = pts.map(function (p, i) { return (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1); }).join(" ");
    var area = line + " L " + R + " " + B + " L " + L + " " + B + " Z";
    var grid = [0, 0.5, 1].map(function (t) {
      var y = T + (B - T) * t;
      return "<line x1='" + L + "' y1='" + y + "' x2='" + R + "' y2='" + y + "' stroke='#EDEAE2' stroke-width='1' stroke-dasharray='2 4'/>";
    }).join("");
    var dots = pts.map(function (p, i) {
      return "<circle cx='" + p[0].toFixed(1) + "' cy='" + p[1].toFixed(1) + "' r='" + (i === n - 1 ? 3.6 : 1.9) +
        "' fill='" + (i === n - 1 ? "#D62B1F" : "#fff") + "' stroke='#D62B1F' stroke-width='1.4'/>";
    }).join("");
    var ourY = d.item.our_price ? Y(d.item.our_price) : null;
    var ourLine = ourY
      ? "<line x1='" + L + "' y1='" + ourY.toFixed(1) + "' x2='" + R + "' y2='" + ourY.toFixed(1) + "' stroke='#167A55' stroke-width='1.3' stroke-dasharray='5 4'/>" +
        "<circle cx='" + R + "' cy='" + ourY.toFixed(1) + "' r='3' fill='#167A55'/>" +
        "<text x='" + R + "' y='" + (ourY - 6).toFixed(1) + "' text-anchor='end' font-family='monospace' font-size='8' fill='#167A55'>ФП " + money(d.item.our_price) + "</text>"
      : "";
    return "<svg viewBox='0 0 " + W + " " + H + "' style='width:100%;height:auto;display:block' role='img' aria-label='История цены'>" +
      grid + ourLine + "<path d='" + area + "' fill='#D62B1F' opacity='.07'/>" +
      "<path d='" + line + "' fill='none' stroke='#D62B1F' stroke-width='2' stroke-linejoin='round' stroke-linecap='round'/>" + dots +
      "<text x='" + L + "' y='" + H + "' font-family='monospace' font-size='8' fill='#9C968A'>" + money(Math.round(lo + pad)) + "</text>" +
      "<text x='" + R + "' y='" + H + "' text-anchor='end' font-family='monospace' font-size='8' fill='#9C968A'>" + money(Math.round(hi - pad)) + "</text></svg>";
  }

  function renderDrawer(d) {
    var p = d.item, c = d.competitor, delta = p.delta;
    $("#dwComp").textContent = (c.name || "—") + " · " + (p.cat_name || "");
    $("#dwTitle").textContent = p.name;
    var logo = '<svg style="width:14px;height:14px" viewBox="0 0 34 34"><rect width="34" height="34" fill="#D62B1F"/><path d="M17 4.5l9.5 3.4v8.4c0 5.9-4.2 10.4-9.5 12.4-5.3-2-9.5-6.5-9.5-12.4V7.9L17 4.5z" fill="#fff"/></svg>';
    var analog = p.our_price != null
      ? '<div class="offer alt"><div class="who">' + logo + 'ФАЙЕРПРОМ</div><div class="val">' + money(p.our_price) + "</div>" +
        '<div class="nm">' + esc(p.our_sku) + (p.match_kind === "typical" ? " · типовой аналог" + (p.match_seg ? ", " + esc(p.match_seg) : "") : " · точный аналог") + "</div></div>"
      : '<div class="offer alt"><div class="who">' + logo + 'ФАЙЕРПРОМ</div><div class="empty-mark">Аналог не сопоставлен</div></div>';
    var b2bBlock = (p.b2b && p.b2b.length)
      ? '<div style="display:flex;flex-wrap:wrap;gap:3px;margin-top:8px">' + b2bTags(p.b2b) + "</div>" : "";

    var rec = delta == null
      ? "Позиция не сопоставлена с номенклатурой. Проверьте вручную или уточните категорию источника."
      : delta < -5
        ? "Конкурент дешевле более чем на 5%. Проверьте себестоимость и подготовьте контр-оффер: акцент на сертификатах, монтаже и сроках 15 дней."
        : delta < 0
          ? "Небольшое отставание по цене. Работайте с ценностью: гарантия, домофон «под ключ», сервис по гарантии."
          : "Наша цена ниже рынка. Есть пространство для повышения маржи на 2–4% без потери конверсии.";

    var same = (d.market || []).filter(function (m) { return m.comp_id !== p.comp_id; }).slice(0, 6);
    var sameHtml = same.length
      ? '<div class="dw-sec"><span class="lbl">Похожие позиции рынка</span>' + same.map(function (m) {
          return '<div class="sig" data-pid="' + m.id + '" style="align-items:center"><span class="sdot" style="width:24px;height:24px"><svg class="ic"><use href="#i-box"/></svg></span>' +
            '<div style="min-width:0;flex:1"><div class="st" style="font-size:11px">' + esc(m.name) + "</div>" +
            '<div class="sm"><span>' + esc(m.comp) + "</span><span>·</span><span>" + esc(m.size || "—") + "</span></div></div>" +
            '<div class="mono" style="font-size:10.5px">' + money(m.price) + "</div>" +
            '<div style="margin-left:6px">' + deltaChip(m.delta) + "</div></div>";
        }).join("") + "</div>"
      : "";

    $("#dwBody").innerHTML =
      '<div class="dw-sec"><div class="duo">' +
        '<div class="offer hi"><div class="who"><span class="clogo" style="width:14px;height:14px;font-size:6px;background:' + colorFor(c.name) + '">' + esc(initials(c.name)) + "</span>" + esc(c.name) + "</div>" +
        '<div class="val">' + money(p.price) + "</div><div class=\"nm\">" + esc(p.size || p.sku || "—") + " · " + esc(String(p.updated).slice(0, 16)) + "</div></div>" +
        analog + "</div>" +
        (delta != null
          ? '<div style="display:flex;align-items:center;gap:8px;margin-top:8px;flex-wrap:wrap">' + deltaChip(delta) +
            '<span style="font-size:10.5px;color:var(--muted)">' + (delta < 0 ? "конкурент дешевле на " : "мы дешевле на ") +
            money(Math.abs(p.price - p.our_price)) + "</span></div>"
          : '<div style="margin-top:8px">' + deltaChip(null) + "</div>") +
        b2bBlock + "</div>" +
      '<div class="dw-sec"><span class="lbl">История цены конкурента</span><div class="chart-box">' + historyChart(d) +
        '<div class="chart-legend"><span><i style="background:#D62B1F"></i>цена конкурента</span>' +
        (p.our_price ? '<span><i style="background:#167A55"></i>наша цена ' + money(p.our_price) + "</span>" : "") + "</div></div></div>" +
      '<div class="dw-sec"><span class="lbl">Сопоставление</span><dl class="dw-meta">' +
        "<div><dt>Категория</dt><dd>" + esc(p.cat_name) + "</dd></div>" +
        "<div><dt>Типоразмер</dt><dd>" + esc(p.size || "—") + "</dd></div>" +
        "<div><dt>Артикул конкурента</dt><dd>" + esc(p.sku || "—") + "</dd></div>" +
        "<div><dt>Наш аналог</dt><dd>" + esc(p.our_sku || "не сопоставлено") + "</dd></div>" +
        "<div><dt>Тип сопоставления</dt><dd>" + (p.match_kind === "exact" ? "точный (" + Math.round((p.match_score || 0) * 100) + "%)" : (p.match_kind === "typical" ? "типовой" + (p.match_seg ? " · сегмент " + esc(p.match_seg) : "") : "нет")) + "</dd></div>" +
        "<div><dt>Обновлено</dt><dd>" + esc(String(p.updated).slice(0, 16) || "—") + "</dd></div>" +
        "<div><dt>Регион</dt><dd>" + (regTag(c.region) || "—") + "</dd></div>" +
        '<div><dt>Источник</dt><dd><a href="' + esc(c.url) + '" target="_blank" rel="noopener noreferrer" style="color:var(--red-dark)">' + esc(String(c.url).replace(/^https?:\/\//, "").slice(0, 34)) + "</a></dd></div>" +
      "</dl></div>" +
      sameHtml +
      '<div class="dw-sec" style="margin-bottom:0"><span class="lbl">Рекомендация</span>' +
      '<div style="border-left:2px solid var(--red);background:#FDF6F4;padding:9px 11px;font-size:11px;line-height:1.55;color:var(--ink-2)">' + esc(rec) + "</div></div>";

    $("#dwWatch").innerHTML = '<svg class="ic"><use href="#i-star"/></svg>' + (p.watch ? "В работе" : "В работу");
    $("#dwWatch").classList.toggle("btn-dark", !!p.watch);
    $("#dwWatch").classList.toggle("btn-red", !p.watch);
    $("#dwLink").href = p.url || c.url || "#";
  }

  // ------------------------------------------------------------------- scan
  var STEPS = ["Проверка robots.txt", "Загрузка каталогов", "Извлечение позиций", "Сопоставление с номенклатурой", "История цен и сигналы"];

  function openScanModal(label) {
    $("#scanBack").classList.add("on");
    document.body.style.overflow = "hidden";
    $("#scanPct").textContent = "0%";
    $("#scanLabel").textContent = label || "Подготовка";
    $("#scanBar").style.width = "0%";
    $("#scanDone").innerHTML = "";
    $("#scanSteps").innerHTML = STEPS.map(function (s, i) {
      return '<div class="sstep" data-step="' + i + '"><span class="sic"><svg class="ic"><use href="#i-check"/></svg></span><span>' + esc(s) +
        '</span><span class="snum">' + (i + 1 < 10 ? "0" : "") + (i + 1) + "</span></div>";
    }).join("");
    $("#scanLog").innerHTML = "";
    $("#scanStop").classList.remove("hide-imp");
  }
  function closeScanModal() {
    $("#scanBack").classList.remove("on");
    if (!$("#addBack").classList.contains("on") && !$("#drawer").classList.contains("on") && !$("#parseBack").classList.contains("on")) {
      document.body.style.overflow = "";
    }
  }

  function renderScan(s) {
    if (!s) return;
    var pct = Math.round(s.pct || 0);
    $("#scanPct").textContent = pct + "%";
    $("#scanBar").style.width = pct + "%";
    $("#scanLabel").textContent = s.label || "";
    (s.steps || []).forEach(function (st, i) {
      var el = $('#scanSteps .sstep[data-step="' + i + '"]');
      if (!el) return;
      el.classList.remove("act", "done", "err", "skip");
      if (st.state === "run") el.classList.add("act");
      else if (st.state === "done") el.classList.add("done");
      else if (st.state === "err") el.classList.add("err");
    });
    var log = $("#scanLog");
    var lines = (s.log || []).slice(-60);
    var atBottom = log.scrollTop + log.clientHeight >= log.scrollHeight - 24;
    log.innerHTML = lines.map(function (l) {
      var cls = l.kind === "err" ? "wr" : (l.kind === "head" ? "in" : (l.kind === "ok" ? "ok" : "in"));
      return '<div class="' + cls + '"><span style="opacity:.55">' + esc(l.t) + "</span> " + esc(l.text) + "</div>";
    }).join("");
    if (atBottom) log.scrollTop = log.scrollHeight;

    if (s.status === "done") {
      $("#scanDone").innerHTML = '<span class="chip good"><i class="dot-s"></i>завершено</span>';
      $("#scanStop").classList.add("hide-imp");
    } else if (s.status === "error") {
      $("#scanDone").innerHTML = '<span class="chip bad"><i class="dot-s"></i>ошибка</span>';
      $("#scanStop").classList.add("hide-imp");
    } else if (s.status === "stopped") {
      $("#scanDone").innerHTML = '<span class="chip amber"><i class="dot-s"></i>остановлено</span>';
      $("#scanStop").classList.add("hide-imp");
    }
  }

  function pollScan() {
    if (state.scanTimer) return;
    state.scanTimer = setInterval(function () {
      api("scan").then(function (s) {
        renderScan(s);
        if (s.status !== "running") {
          clearInterval(state.scanTimer);
          state.scanTimer = null;
          state.scanning = false;
          $("#monTitle").textContent = "Мониторинг активен";
          reloadAll();
          toast("<b>Обход завершён.</b> Позиций обработано: " + nf(s.products_found || 0) +
            ", изменений: " + (s.changed || 0) + ".");
        }
      }).catch(function () {});
    }, 800);
  }

  function startScan(sourceIds, label) {
    if (state.scanning) { toast("Обход уже выполняется.", true); return; }
    state.scanning = true;
    openScanModal(label || "Подготовка обхода");
    api("scan", { method: "POST", body: sourceIds ? { source_ids: sourceIds } : {} }).then(function (r) {
      if (!r.ok) {
        state.scanning = false;
        toast(esc(r.error || "Не удалось запустить обход"), true);
        if (r.scan) renderScan(r.scan);
        return;
      }
      renderScan(r.scan);
      pollScan();
    }).catch(function (e) {
      state.scanning = false;
      toast("Ошибка запуска: " + esc(e.message), true);
    });
  }

  // -------------------------------------------------------------- add source
  function openAdd(prefill) {
    $("#addBack").classList.add("on");
    document.body.style.overflow = "hidden";
    $("#addErr").classList.remove("show");
    $("#addCat").innerHTML = CATS.map(function (c, i) { return '<option value="' + i + '">' + esc(c) + "</option>"; }).join("");
    $("#addRegion").innerHTML = '<option value="">— не указан —</option>' + (state.boot.regions || []).map(function (r) {
      return '<option>' + esc(r) + "</option>";
    }).join("");
    if (prefill) {
      $("#addUrl").value = prefill.url || "";
      $("#addName").value = prefill.name || "";
      if (prefill.region) $("#addRegion").value = prefill.region;
      if (prefill.cat != null) $("#addCat").value = String(prefill.cat);
    } else if (!$("#addUrl").value) {
      $("#addUrl").value = "";
      $("#addName").value = "";
    }
  }
  function closeAdd() {
    $("#addBack").classList.remove("on");
    if (!$("#scanBack").classList.contains("on") && !$("#drawer").classList.contains("on") && !$("#parseBack").classList.contains("on")) {
      document.body.style.overflow = "";
    }
  }

  // -------------------------------------------------------------- quick parse
  function quickParse(url) {
    if (!url) { toast("Укажите URL каталога", true); return; }
    state.parseUrl = url;
    $("#parseBack").classList.add("on");
    document.body.style.overflow = "hidden";
    $("#parseTitle").textContent = "Разбор каталога";
    $("#parseSub").textContent = "ПРОВЕРКА ROBOTS + ИЗВЛЕЧЕНИЕ";
    $("#parseBody").innerHTML = '<div class="chart-empty">Загрузка страницы и разбор разметки…</div>';
    $("#parseSave").classList.remove("hide-imp");
    api("parse", { method: "POST", body: { url: url } }).then(function (r) {
      if (r.error) {
        $("#parseBody").innerHTML = '<div class="chart-empty">Не удалось разобрать страницу:<br><b>' + esc(r.error) + "</b><br><br>robots.txt: " + esc(r.robots || "—") + "</div>";
        $("#parseSave").classList.add("hide-imp");
        return;
      }
      var head = '<div style="display:flex;gap:14px;flex-wrap:wrap;align-items:center;padding:10px 12px;background:var(--surface-2);border:1px solid var(--line);margin-bottom:12px;font-family:var(--mono);font-size:10px">' +
        '<span>robots.txt: <b style="color:' + (r.allowed ? "var(--green)" : "var(--red)") + '">' + esc(r.robots) + "</b></span>" +
        "<span>HTTP: <b>" + esc(r.status) + "</b></span>" +
        "<span>размер: <b>" + nf(Math.round((r.bytes || 0) / 1024)) + " КБ</b></span>" +
        "<span>найдено: <b>" + nf(r.total || 0) + "</b> позиций</span>" +
        (r.region ? "<span>регион: <b>" + esc(r.region) + "</b></span>" : "") + "</div>";
      var rows = (r.items || []).map(function (it) {
        return "<tr><td>" + esc(it.name) + "</td><td>" + esc(it.cat_name || "") + "</td><td class='mono'>" + money(it.price) + "</td><td class='soft'>" +
          esc(it.size || "—") + "</td><td class='soft mono'>" + esc(it.method) + "</td></tr>";
      }).join("");
      $("#parseBody").innerHTML = head + (rows
        ? '<table><thead><tr><th>Позиция</th><th>Категория</th><th>Цена</th><th>Типоразмер</th><th>Метод</th></tr></thead><tbody>' + rows + "</tbody></table>"
        : '<div class="chart-empty">Позиции не найдены. Возможно, каталог подгружается скриптами или это не страница списка товаров.</div>');
    }).catch(function (e) {
      $("#parseBody").innerHTML = '<div class="chart-empty">Ошибка: ' + esc(e.message) + "</div>";
    });
  }

  // ---------------------------------------------------------------- reports
  function createReport() {
    var kind = ($('input[name="reptype"]:checked') || {}).value || "prices";
    var period = $("#repPeriod").value;
    var fmt = $("#repFormat").value;
    var btn = $("#repForm button[type=submit]");
    btn.disabled = true;
    api("reports", { method: "POST", body: { kind: kind, period: period, fmt: fmt } }).then(function (r) {
      btn.disabled = false;
      if (!r.ok) { toast("Не удалось сформировать отчёт", true); return; }
      loadReports();
      var openLink = (r.report.fmt || "HTML").toUpperCase() === "HTML"
        ? ' <a href="/api/reports/' + r.report.id + '/file" target="_blank" rel="noopener" style="text-decoration:underline">Открыть</a>'
        : ' <a href="/api/reports/' + r.report.id + '/file?download=1" style="text-decoration:underline">Скачать</a>';
      toast("<b>Отчёт сформирован.</b> " + esc(r.report.title) + " · строк: " + r.report.count + "." + openLink);
    }).catch(function (e) {
      btn.disabled = false;
      toast("Ошибка: " + esc(e.message), true);
    });
  }

  // ------------------------------------------------------------------ data
  function loadBoot() {
    return api("bootstrap").then(function (b) {
      state.boot = b;
      CATS = b.cats || [];
      var sel = $("#regionSel");
      if (sel) {
        sel.innerHTML = '<option value="all">Все регионы СЗФО</option>' + (b.regions || []).map(function (r) {
          return '<option value="' + esc(r) + '">' + esc(r) + "</option>";
        }).join("");
      }
    });
  }
  function loadOverview() {
    return api("overview").then(function (ov) {
      state.ov = ov;
      renderOverview();
      renderCompFilters();
      renderMatrix();
      if (state.view === "products") renderProducts();
    });
  }
  function loadItems() {
    return api("products?sort=name").then(function (d) {
      state.items = d.items || [];
      renderProducts();
      renderMatrix();
      if (state.ov) $("#navWatch").textContent = state.items.filter(function (i) { return i.watch; }).length;
    });
  }
  function loadSources() {
    return api("sources").then(function (s) {
      state.sources = s;
      renderSources();
      if (s.scan && s.scan.status === "running" && !state.scanning) {
        state.scanning = true;
        openScanModal(s.scan.label || "Обход выполняется");
        renderScan(s.scan);
        pollScan();
      }
    });
  }
  function loadReports() {
    return api("reports").then(function (r) {
      state.reports = r.items || [];
      renderReports();
    });
  }
  function reloadAll() {
    return Promise.all([loadOverview(), loadItems(), loadSources(), loadReports()]).catch(function (e) {
      toast("Ошибка загрузки данных: " + esc(e.message), true);
    });
  }

  // ------------------------------------------------------------------ views
  var TITLES = {
    overview: "Обзор рынка", search: "Поиск конкурентов", products: "Товары и аналоги",
    prices: "Ценовая матрица", sources: "Источники", reports: "Отчёты"
  };
  function setView(v) {
    state.view = v;
    $$(".view").forEach(function (s) { s.classList.toggle("on", s.id === "view-" + v); });
    $$(".nv").forEach(function (b) { b.classList.toggle("on", b.dataset.view === v && !b.dataset.tab); });
    $("#crumbNow").textContent = TITLES[v] || v;
    $("#side").classList.remove("open");
    $("#sideBack").classList.remove("on");
    if (v === "products") renderProducts();
    if (v === "prices") renderMatrix();
    if (v === "sources") loadSources();
    if (v === "reports") loadReports();
    if (v === "search") renderSeed();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }


  // ------------------------------------------------------- автопоиск конкурентов
  function mergeCandidates(r) {
    if (!r || !r.candidates || !state.disco) return;
    state.disco.candidates = r.candidates;
  }

  function renderDisco() {
    var d = state.disco;
    var panel = $("#discPanel");
    if (!panel || !d) return;
    var bar = $("#discBar");
    if (bar) bar.style.width = (d.pct || 0) + "%";
    var stop = $("#discStop");
    if (stop) stop.style.display = d.running ? "" : "none";
    var stat = $("#discStat");
    if (stat) {
      var n = (d.candidates || []).length;
      stat.textContent = d.running
        ? (d.label || "Поиск…") + " · запросов " + d.queries_done + "/" + d.queries_total +
          " · проверено " + d.checked + " · найдено " + d.found + " · добавлено " + d.added
        : (d.status === "idle"
            ? "Автопоиск ещё не запускался: известно " + n + " кандидатов"
            : "Проверено " + d.checked + ", найдено " + d.found + ", добавлено " + d.added +
              " · кандидатов в списке: " + n);
    }
    var log = $("#discLog");
    if (log) {
      log.innerHTML = (d.log || []).slice(-40).map(function (l) {
        return '<div class="sl"><span>' + esc(l.t) + "</span>" + esc(l.text) + "</div>";
      }).join("");
      log.scrollTop = log.scrollHeight;
    }
    var list = $("#discList");
    if (!list) return;
    var cands = (d.candidates || []).slice(0, 12);
    if (!cands.length) {
      list.innerHTML = '<div class="rep-empty">Кандидатов пока нет. Запустите автопоиск — парсер пройдёт по seed-запросам.</div>';
      return;
    }
    list.innerHTML = cands.map(function (c) {
      var st = c.status === "added" ? "добавлен" : (c.status === "rejected" ? "не конкурент" : (c.verified ? "проверен" : "ссылка"));
      var metaBits = [c.domain];
      if (c.positions) metaBits.push(c.positions + " " + plural(c.positions, "позиция", "позиции", "позиций"));
      if (c.sample_price) metaBits.push("от " + c.sample_price + " ₽");
      if (c.region) metaBits.push(c.region);
      if (c.via) metaBits.push(c.via);
      if (c.reason) metaBits.push(c.reason);
      return '<div class="cand"><span class="ci"><svg class="ic" style="width:12px;height:12px"><use href="#i-globe"/></svg></span>' +
        '<div class="cb"><b>' + esc(c.name || c.domain) + "</b><span>" + esc(metaBits.join(" · ")) + "</span></div>" +
        '<span class="st ' + c.status + '">' + st + "</span>" +
        (c.status === "new"
          ? '<div class="ca"><button class="btn btn-sm" data-cand-accept="' + c.id + '">Добавить</button>' +
            '<button class="btn btn-sm" data-cand-reject="' + c.id + '">Скрыть</button></div>'
          : "") +
        "</div>";
    }).join("");
  }

  function loadDisco() {
    return api("discover").then(function (d) {
      state.disco = d;
      var panel = $("#discPanel");
      if (panel) panel.style.display = "";
      renderDisco();
      return d;
    }).catch(function () {
      var panel = $("#discPanel");
      if (panel) panel.style.display = "none";   // серверная версия автопоиск не умеет
      return null;
    });
  }

  function pollDisco() {
    clearTimeout(state.discoTimer);
    state.discoTimer = setTimeout(function () {
      api("discover").then(function (d) {
        state.disco = d;
        renderDisco();
        if (d.running) {
          pollDisco();
        } else {
          reloadAll();
          toast("<b>Автопоиск завершён.</b> Проверено " + d.checked + ", добавлено " + d.added + ".");
        }
      }).catch(function () {});
    }, 1200);
  }

  function startDiscovery() {
    var btn = document.querySelector("[data-discover-start]");
    if (btn) btn.disabled = true;
    api("discover", { method: "POST", body: { queries: 4, targets: 2, auto: true } })
      .then(function (r) {
        state.disco = r.discover || r;
        setView("search");
        renderDisco();
        toast("<b>Поиск конкурентов запущен.</b> Парсер обходит выдачу и проверяет сайты.");
        pollDisco();
      })
      .catch(function (e) { toast("Ошибка поиска: " + esc(e.message), true); })
      .then(function () { if (btn) btn.disabled = false; });
  }

  // ----------------------------------------------------------------- events
  document.addEventListener("click", function (e) {
    var t;

    if ((t = e.target.closest("[data-view]"))) {
      if (t.dataset.tab === "watch") {
        state.onlyWatch = true;
        setView("products");
        renderProducts();
        return;
      }
      if (t.dataset.view === "products") state.onlyWatch = false;
      setView(t.dataset.view);
      if (t.dataset.view === "search") loadDisco();
      return;
    }
    if ((t = e.target.closest("[data-goto]"))) { setView(t.dataset.goto); return; }
    if ((t = e.target.closest("[data-export]"))) { window.location.href = "/api/export/products.csv"; toast("<b>CSV выгружается.</b>"); return; }
    if ((t = e.target.closest("[data-add-source]"))) { openAdd(); return; }
    if ((t = e.target.closest("[data-bulk-source]"))) { openBulk(); return; }
    if ((t = e.target.closest("[data-discover-start]"))) {
      if (t.dataset.gotoDiscover !== undefined) setView("search");
      startDiscovery();
      return;
    }
    if ((t = e.target.closest("[data-discover-stop]"))) {
      api("discover/stop", { method: "POST" }).then(function (r) {
        state.disco = r.discover || r; renderDisco(); toast("Поиск останавливается…");
      });
      return;
    }
    if ((t = e.target.closest("[data-cand-accept]"))) {
      var cid = Number(t.dataset.candAccept);
      api("candidates/" + cid + "/accept", { method: "POST", body: { scan: true } }).then(function (r) {
        toast("<b>Источник добавлен.</b> Запускаю обход.");
        mergeCandidates(r);
        renderDisco(); reloadAll();
      }).catch(function (er) { toast("Ошибка: " + esc(er.message), true); });
      return;
    }
    if ((t = e.target.closest("[data-cand-reject]"))) {
      var rid = Number(t.dataset.candReject);
      api("candidates/" + rid + "/reject", { method: "POST" }).then(function (r) {
        mergeCandidates(r);
        renderDisco();
      });
      return;
    }
    if ((t = e.target.closest("[data-open-scan]"))) { startScan(); return; }
    if ((t = e.target.closest("[data-scan-one]"))) {
      var sid = Number(t.dataset.scanOne);
      var name = ((state.sources && state.sources.sources) || []).concat((state.ov && state.ov.competitors) || [])
        .filter(function (c) { return c.id === sid; })[0];
      startScan([sid], name ? "Обход: " + name.name : "Обход источника");
      return;
    }
    if ((t = e.target.closest("[data-pid]"))) { if (t.dataset.pid) openDrawer(Number(t.dataset.pid)); return; }
    if ((t = e.target.closest("[data-comp-row]"))) { setView("sources"); return; }
    if ((t = e.target.closest("[data-close]"))) {
      $("#" + t.dataset.close).classList.remove("on");
      if (!$("#scanBack").classList.contains("on") && !$("#drawer").classList.contains("on")) document.body.style.overflow = "";
      return;
    }
    if ((t = e.target.closest("[data-del-src]"))) {
      var cid = Number(t.dataset.delSrc);
      if (!confirm("Удалить источник и все его позиции из базы?")) return;
      api("competitors/" + cid, { method: "DELETE" }).then(function () {
        toast("Источник удалён.");
        reloadAll();
      }).catch(function (er) { toast("Ошибка: " + esc(er.message), true); });
      return;
    }
    if ((t = e.target.closest("[data-del-report]"))) {
      api("reports/" + Number(t.dataset.delReport), { method: "DELETE" }).then(function () {
        loadReports(); toast("Отчёт удалён.");
      });
      return;
    }
    if ((t = e.target.closest("[data-seed-copy]"))) {
      copyText(t.dataset.seedCopy).then(function () { toast("<b>Скопировано:</b> " + esc(t.dataset.seedCopy)); });
      return;
    }
    if ((t = e.target.closest("[data-seed-yandex]"))) {
      window.open("https://yandex.ru/search/?text=" + encodeURIComponent(t.dataset.seedYandex), "_blank", "noopener");
      return;
    }
    if ((t = e.target.closest("[data-seed-google]"))) {
      window.open("https://www.google.com/search?q=" + encodeURIComponent(t.dataset.seedGoogle), "_blank", "noopener");
      return;
    }
    if ((t = e.target.closest("#waveSeg button"))) {
      state.seedWave = t.dataset.wave;
      $$("#waveSeg button").forEach(function (b) { b.classList.toggle("on", b === t); });
      renderSeed();
      return;
    }
    if ((t = e.target.closest("#diffSeg button"))) {
      state.diff = t.dataset.diff;
      $$("#diffSeg button").forEach(function (b) { b.classList.toggle("on", b === t); });
      renderDiff(state.ov);
      return;
    }
    if ((t = e.target.closest("#watchToggle"))) {
      state.onlyWatch = !state.onlyWatch;
      renderProducts();
      return;
    }
    if ((t = e.target.closest("#copyAllBtn"))) {
      var txt = (state.boot.queries || []).map(function (q) { return q.q; }).join("\n");
      copyText(txt).then(function () { toast("<b>Скопировано " + (state.boot.queries || []).length + " запросов.</b>"); });
      return;
    }
    if ((t = e.target.closest("#rulesBtn"))) {
      showInfo("Правила парсинга",
        "КАК РАБОТАЕТ ОБХОД",
        '<div style="font-size:12px;line-height:1.7;color:var(--ink-2)">' +
        "<p><b>1. robots.txt.</b> Перед загрузкой страницы сервер читает robots.txt домена и сверяет путь с правилами для своего user-agent (FayerpromRazvedka). Запрещённые разделы не обходятся — источник получает статус «robots».</p>" +
        "<p><b>2. Задержка.</b> Между запросами к одному домену — не менее 1,5 с. За один обход загружается одна страница каталога на источник.</p>" +
        "<p><b>3. Извлечение.</b> Позиции и цены ищутся в микроразметке schema.org/Product, data-атрибутах, JSON-LD, а при их отсутствии — эвристикой «цена рядом со ссылкой на товар».</p>" +
        "<p><b>4. Сопоставление.</b> Наименование, артикул, типоразмер и категория сравниваются с номенклатурой ФАЙЕРПРОМ. Если точного аналога нет — присваивается типовой аналог категории (отмечен в интерфейсе).</p>" +
        "<p><b>5. История.</b> Каждое изменение цены сохраняется в базе и превращается в сигнал на дашборде.</p>" +
        '<p style="color:var(--muted)">Данные собираются только из открытых страниц каталогов и используются для внутреннего конкурентного анализа.</p></div>');
      return;
    }
    if ((t = e.target.closest("#bellBtn"))) {
      api("signals?limit=25").then(function (s) {
        showInfo("Сигналы", "ПОСЛЕДНИЕ ИЗМЕНЕНИЯ РЫНКА",
          (s.items && s.items.length ? s.items.map(signalRow).join("") : '<div class="rep-empty">Сигналов пока нет</div>'));
        return api("signals/read", { method: "POST", body: {} });
      }).then(function () { loadOverview(); }).catch(function () {});
      return;
    }
    if (e.target.id === "parseSave") {
      var u = state.parseUrl;
      $("#parseBack").classList.remove("on");
      openAdd({ url: u });
      return;
    }
    if ((t = e.target.closest("#dwClose")) || e.target.id === "drawerBack") { closeDrawer(); return; }
    if (e.target.id === "scanClose" || e.target.id === "scanHide") { closeScanModal(); return; }
    if (e.target.id === "scanStop") {
      api("scan/stop", { method: "POST", body: {} }).then(function () { toast("Останавливаем обход…", true); });
      return;
    }
    if (e.target.id === "dwWatch") {
      var d = state.drawerData;
      if (!d) return;
      var nv = !d.item.watch;
      api("products/" + d.item.id + "/watch", { method: "POST", body: { watch: nv } }).then(function () {
        d.item.watch = nv;
        $("#dwWatch").innerHTML = '<svg class="ic"><use href="#i-star"/></svg>' + (nv ? "В работе" : "В работу");
        $("#dwWatch").classList.toggle("btn-dark", nv);
        $("#dwWatch").classList.toggle("btn-red", !nv);
        toast(nv ? "Позиция добавлена в «Мои позиции»." : "Позиция убрана из «Моих позиций».");
        loadItems();
      });
      return;
    }
    if (e.target.id === "burger") {
      $("#side").classList.toggle("open");
      $("#sideBack").classList.toggle("on", $("#side").classList.contains("open"));
      return;
    }
    if (e.target.id === "sideBack") {
      $("#side").classList.remove("open");
      $("#sideBack").classList.remove("on");
      return;
    }
  });

  document.addEventListener("change", function (e) {
    var t = e.target;
    if (t && t.matches && t.matches("select[data-freq]")) {
      var _sid = Number(t.dataset.freq);
      api("competitors/" + _sid, { method: "PATCH", body: { freq: t.value } })
        .then(function () { toast("Частота обхода обновлена."); loadSources(); })
        .catch(function (er) { toast("Ошибка: " + esc(er.message), true); });
      return;
    }
    if (t.id === "pCat" || t.id === "pComp" || t.id === "pSort") {
      if (t.id === "pCat") state.filters.cat = t.value;
      if (t.id === "pComp") state.filters.comp = t.value;
      if (t.id === "pSort") state.filters.sort = t.value;
      renderProducts();
      return;
    }
    if (t.id === "schedSwitch") {
      api("scheduler", { method: "POST", body: { enabled: t.checked } }).then(function () {
        toast(t.checked ? "<b>Автообход включён.</b> Источники будут обходиться по своей частоте." : "<b>Автообход выключен.</b> Обход только по кнопке.");
        loadSources();
      }).catch(function (e) { toast("Ошибка: " + esc(e.message), true); });
      return;
    }
    if (t.id === "regionSel") {
      state.seedRegion = t.value;
      renderSeed();
      return;
    }
  });

  document.addEventListener("input", function (e) {
    if (e.target.id === "pSearch") {
      state.filters.q = e.target.value.trim();
      renderProducts();
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      if ($("#drawer").classList.contains("on")) closeDrawer();
      if ($("#addBack").classList.contains("on")) closeAdd();
      if ($("#scanBack").classList.contains("on")) closeScanModal();
      if ($("#parseBack").classList.contains("on")) { $("#parseBack").classList.remove("on"); document.body.style.overflow = ""; }
    }
    if (e.key === "/" && document.activeElement.tagName !== "INPUT") {
      e.preventDefault();
      if (state.view !== "products") setView("products");
      var inp = $("#pSearch"); if (inp) inp.focus();
    }
  });

  $("#quickForm").addEventListener("submit", function (e) {
    e.preventDefault();
    var url = $("#quickUrl").value.trim();
    if (!url) { $("#quickUrl").classList.add("bad"); toast("Вставьте URL каталога", true); return; }
    $("#quickUrl").classList.remove("bad");
    quickParse(url);
  });

  $("#addForm").addEventListener("submit", function (e) {
    e.preventDefault();
    var url = $("#addUrl").value.trim();
    if (!/^(https?:\/\/)?[\w.-]+\.[a-zа-я]{2,}/i.test(url)) {
      $("#addErr").classList.add("show");
      return;
    }
    $("#addErr").classList.remove("show");
    var btn = $("#addSubmit");
    btn.disabled = true;
    api("competitors", {
      method: "POST",
      body: {
        url: url,
        name: $("#addName").value.trim(),
        cat: Number($("#addCat").value || 0),
        region: $("#addRegion").value,
        freq: $("#addFreq").value,
        scanNow: $("#addScan").checked
      }
    }).then(function (r) {
      btn.disabled = false;
      closeAdd();
      toast("<b>Источник добавлен.</b> " + esc(String(r.url).replace(/^https?:\/\//, "")));
      reloadAll();
      if (r.scan && r.scan.ok) { state.scanning = true; openScanModal("Обход: " + (r.url || "")); pollScan(); }
    }).catch(function (er) {
      btn.disabled = false;
      $("#addErr").textContent = er.message;
      $("#addErr").classList.add("show");
    });
  });

  // ------------------------------------------------- загрузка списка источников
  function openBulk() {
    $("#bulkBack").classList.add("on");
    document.body.style.overflow = "hidden";
    $("#bulkErr").classList.remove("show");
    $("#bulkRegion").innerHTML = '<option value="">— как в строке / не указан —</option>' +
      (state.boot && state.boot.regions || []).map(function (r) { return "<option>" + esc(r) + "</option>"; }).join("");
    bulkPreview(null);
  }

  function impMod() { return window.RZ && window.RZ.imp; }

  function bulkKnownDomains() {
    var list = (state.sources && state.sources.sources) || [];
    return list.map(function (s) { return impMod().domainOf(s.url); });
  }

  function bulkPlan() {
    var mod = impMod();
    if (!mod) return { add: [], skip: [], total: 0, rows: [] };
    var parsed = mod.parseList($("#bulkText").value);
    var plan = mod.planImport(parsed, bulkKnownDomains());
    plan.total = parsed.total;
    plan.sep = parsed.sep;
    plan.header = parsed.header;
    plan.rows = parsed.rows;
    return plan;
  }

  function bulkPreview(plan) {
    var box = $("#bulkPreview");
    if (!plan) {
      box.innerHTML = "Разбор покажет, сколько адресов добавится, а сколько отсеется как дубли или ошибки. " +
        "Агрегаторы (Авито, Озон, Яндекс) отсеиваются автоматически.";
      return;
    }
    if (!plan.total) {
      box.innerHTML = '<span style="color:var(--red-dark)">В списке не нашлось ссылок. Вставьте по одной ссылке в строке или CSV с колонкой url.</span>';
      return;
    }
    var html = '<div class="bulk-sum">' +
      '<span><b>' + plan.total + '</b>строк в списке</span>' +
      '<span><b style="color:var(--green,#1f7a3f)">' + plan.add.length + '</b>добавится</span>' +
      '<span><b style="color:var(--red-dark)">' + plan.skip.length + '</b>отсеется</span>' +
      '<span><b>' + esc(plan.sep === "\t" ? "TAB" : plan.sep) + '</b>разделитель' +
      (plan.header ? ", шапка: " + esc(plan.header.join(" / ").slice(0, 40)) : "") + '</span></div>';
    var rows = plan.add.slice(0, 8).map(function (a) {
      return '<div class="ok"><span class="u">' + esc(a.url) + '</span><span class="r">добавим' +
        (a.region ? " · " + esc(a.region) : "") + (a.freq ? " · " + esc(a.freq) : "") + '</span></div>';
    }).concat(plan.skip.slice(0, 8).map(function (x) {
      return '<div class="no"><span class="u">' + esc(x.value || "—") + '</span><span class="r">стр.' + x.line + " · " + esc(x.reason) + '</span></div>';
    })).join("");
    box.innerHTML = html + (rows ? '<div class="bulk-list">' + rows + '</div>' : "");
    if (plan.add.length + plan.skip.length > 16) {
      box.innerHTML += '<div class="bf-hint">показаны первые 8 + 8, всего ' + (plan.add.length + plan.skip.length) + '</div>';
    }
  }

  function bulkCheck() {
    var plan = bulkPlan();
    bulkPreview(plan);
    $("#bulkErr").classList.toggle("show", !plan.total);
    return plan;
  }

  function bulkTemplate() {
    var mod = impMod();
    var text = (mod && mod.TEMPLATE) || "url;name;region;freq\n";
    var name = "istochniki-shablon.csv";
    var bridge = window.RZBridge;
    if (bridge && typeof bridge.saveFile === "function") {
      bridge.saveFile(name, text, "text/csv");
      toast("<b>Шаблон сохранён:</b> " + esc(name));
      return;
    }
    try {
      var blob = new Blob(["\ufeff" + text], { type: "text/csv;charset=utf-8" });
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = name;
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1500);
      toast("<b>Шаблон сохранён:</b> " + esc(name));
    } catch (e) {
      toast("Шаблон: не удалось сохранить файл", true);
    }
  }

  function bulkSubmit(e) {
    e.preventDefault();
    var plan = bulkCheck();
    if (!plan.total) return;
    var btn = $("#bulkSubmit");
    btn.disabled = true;
    btn.textContent = "Загружаю…";
    api("competitors/import", {
      method: "POST",
      body: {
        text: $("#bulkText").value,
        region: $("#bulkRegion").value,
        freq: $("#bulkFreq").value,
        scanNow: $("#bulkScan").checked
      }
    }).then(function (r) {
      btn.disabled = false;
      btn.textContent = "Загрузить";
      if (!r.added.length) {
        bulkPreview({ total: r.total, add: [], skip: r.skipped, sep: r.sep, header: r.header });
        toast("<b>Ничего не добавлено.</b> Все адреса уже есть или некорректны", true);
        return;
      }
      $("#bulkBack").classList.remove("on");
      document.body.style.overflow = "";
      toast("<b>Добавлено " + r.added.length + " " + plural(r.added.length, "источник", "источника", "источников") + ".</b>" +
        (r.skipped.length ? " Пропущено: " + r.skipped.length : ""));
      reloadAll();
      if (r.scan && r.scan.ok) { state.scanning = true; openScanModal("Обход списка"); pollScan(); }
    }).catch(function (er) {
      // серверная версия может не знать маршрут импорта — тогда добавляем по одному
      if (plan.add.length) return bulkSequential(plan, btn);
      btn.disabled = false;
      btn.textContent = "Загрузить";
      $("#bulkErr").textContent = er.message || "Не удалось загрузить список";
      $("#bulkErr").classList.add("show");
    });
  }

  function bulkSequential(plan, btn) {
    var i = 0, okCount = 0, fails = [];
    function step() {
      if (i >= plan.add.length) {
        btn.disabled = false;
        btn.textContent = "Загрузить";
        if (!okCount) {
          $("#bulkErr").textContent = "Не удалось добавить ни одного источника" + (fails.length ? ": " + fails[0] : "");
          $("#bulkErr").classList.add("show");
          return;
        }
        $("#bulkBack").classList.remove("on");
        document.body.style.overflow = "";
        toast("<b>Добавлено " + okCount + " " + plural(okCount, "источник", "источника", "источников") + ".</b>" +
          (fails.length ? " Пропущено: " + fails.length : ""));
        reloadAll();
        return;
      }
      var row = plan.add[i++];
      btn.textContent = "Добавляю " + i + " из " + plan.add.length + "…";
      api("competitors", {
        method: "POST",
        body: { url: row.url, name: row.name, region: row.region || $("#bulkRegion").value,
                freq: row.freq || $("#bulkFreq").value, scanNow: false }
      }).then(function () { okCount++; step(); })
        .catch(function (e) { fails.push((row.url || "") + ": " + (e.message || "ошибка")); step(); });
    }
    step();
  }

  // вставка из буфера: сначала мост Android, потом браузерный API
  function bulkPasteText(text) {
    var area = $("#bulkText");
    var cur = area.value;
    var ins = String(text || "").replace(/\r\n/g, "\n").replace(/\s+$/, "");
    area.value = cur && cur.trim() ? cur.replace(/\s+$/, "") + "\n" + ins : ins;
    area.dispatchEvent(new Event("input", { bubbles: true }));
    var plan = bulkCheck();
    var hint = $("#bulkPasteHint");
    hint.className = "bf-hint";
    hint.textContent = "вставлено " + ins.split("\n").filter(function (l) { return l.trim(); }).length +
      " строк · добавится " + plan.add.length;
    area.scrollTop = area.scrollHeight;
    toast("<b>Вставлено из буфера.</b> Строк: " + plan.total + ", добавится: " + plan.add.length);
  }

  function bulkPaste() {
    var bridge = window.RZBridge;
    var hint = $("#bulkPasteHint");
    if (bridge && typeof bridge.readClipboard === "function") {
      var fromBridge = "";
      try { fromBridge = bridge.readClipboard() || ""; } catch (e) { fromBridge = ""; }
      if (fromBridge.trim()) { bulkPasteText(fromBridge); return; }
    }
    if (navigator.clipboard && navigator.clipboard.readText) {
      navigator.clipboard.readText().then(function (t) {
        if (t && t.trim()) { bulkPasteText(t); return; }
        hint.className = "bf-hint bad";
        hint.textContent = "в буфере нет текста — скопируйте список и нажмите снова";
        toast("<b>Буфер пуст.</b> Скопируйте список ссылок", true);
      }).catch(function () {
        hint.className = "bf-hint bad";
        hint.textContent = "браузер не дал доступ к буферу — вставьте вручную (Ctrl+V / долгое нажатие)";
        toast("<b>Нет доступа к буферу.</b> Вставьте текст вручную", true);
      });
      return;
    }
    hint.className = "bf-hint bad";
    hint.textContent = "буфер недоступен — вставьте вручную (Ctrl+V / долгое нажатие)";
    toast("<b>Буфер недоступен.</b> Вставьте текст вручную", true);
  }

  // та же вставка в окне «Новый источник» — только одна строка адреса
  function addPasteClick() {
    var hint = $("#addPasteHint");
    function use(text) {
      var first = String(text || "").split(/\r?\n/).map(function (l) { return l.trim(); })
        .filter(Boolean)[0] || "";
      if (!first) return false;
      var m = /https?:\/\/[^\s;,|]+|(?:[\w-]+\.)+[a-zа-я]{2,}(?:\/[^\s;,|]*)?/i.exec(first);
      $("#addUrl").value = m ? m[0] : first;
      $("#addErr").classList.remove("show");
      hint.className = "bf-hint";
      hint.textContent = /^https?:/.test($("#addUrl").value) ? "вставлено из буфера" : "вставлено, проверьте адрес";
      $("#addUrl").focus();
      return true;
    }
    var bridge = window.RZBridge, raw = "";
    if (bridge && typeof bridge.readClipboard === "function") {
      try { raw = bridge.readClipboard() || ""; } catch (e) { raw = ""; }
    }
    if (raw && use(raw)) return;
    if (navigator.clipboard && navigator.clipboard.readText) {
      navigator.clipboard.readText().then(function (t) {
        if (!use(t)) { hint.className = "bf-hint bad"; hint.textContent = "в буфере нет текста"; }
      }).catch(function () {
        hint.className = "bf-hint bad";
        hint.textContent = "нет доступа к буферу — вставьте вручную";
      });
      return;
    }
    hint.className = "bf-hint bad";
    hint.textContent = "буфер недоступен — вставьте вручную";
  }

  $("#bulkPaste").addEventListener("click", bulkPaste);
  $("#bulkClear").addEventListener("click", function () {
    $("#bulkText").value = "";
    $("#bulkText").dispatchEvent(new Event("input", { bubbles: true }));
    $("#bulkFileName").textContent = "файл не выбран · кодировка UTF-8 · до 200 строк";
    $("#bulkPasteHint").className = "bf-hint";
    $("#bulkPasteHint").textContent = "скопируйте список заранее — вставим одной кнопкой";
    bulkPreview(null);
  });

  $("#addPaste").addEventListener("click", addPasteClick);
  $("#bulkForm").addEventListener("submit", bulkSubmit);
  $("#bulkCheck").addEventListener("click", bulkCheck);
  $("#bulkTemplate").addEventListener("click", bulkTemplate);
  $("#bulkText").addEventListener("input", function () { bulkPreview(null); });
  $("#bulkFile").addEventListener("change", function () {
    var f = this.files && this.files[0];
    if (!f) return;
    var name = f.name;
    var hint = $("#bulkFileName");
    hint.textContent = name + " · " + Math.max(1, Math.round(f.size / 1024)) + " КБ · читаю…";
    hint.className = "bf-hint";
    var reader = new FileReader();
    reader.onload = function () {
      $("#bulkText").value = String(reader.result || "").replace(/^\ufeff/, "");
      var plan = bulkCheck();
      hint.textContent = name + " · строк " + plan.total + " · добавится " + plan.add.length +
        (plan.skip.length ? " · отсеется " + plan.skip.length : "");
      hint.className = "bf-hint" + (plan.total ? "" : " bad");
    };
    reader.onerror = function () {
      hint.textContent = name + " · не удалось прочитать файл";
      hint.className = "bf-hint bad";
    };
    reader.readAsText(f, "utf-8");
  });

  $("#repForm").addEventListener("submit", function (e) {
    e.preventDefault();
    createReport();
  });

  function showInfo(title, sub, html) {
    $("#parseTitle").textContent = title;
    $("#parseSub").textContent = sub || "";
    $("#parseBody").innerHTML = html;
    $("#parseSave").classList.add("hide-imp");
    $("#parseBack").classList.add("on");
    document.body.style.overflow = "hidden";
  }

  // -------------------------------------------------------------------- boot
  function boot() {
    loadBoot().then(function () {
      return Promise.all([reloadAll(), loadDisco()]);
    }).then(function () {
      setView("overview");
      var ov = state.ov;
      if (ov && !ov.kpi.last_scan) {
        setTimeout(function () {
          toast("<b>База пуста.</b> Запустите первый обход — сервер соберёт цены с " +
            (ov.kpi.sources || 0) + " " + plural(ov.kpi.sources || 0, "источника", "источников", "источников") + ".", true);
        }, 900);
      }
      setInterval(function () {
        if (!state.scanning && state.view === "overview") {
          api("overview").then(function (o) { state.ov = o; renderOverview(); }).catch(function () {});
        }
      }, 60000);
    }).catch(function (e) {
      toast("Сервер недоступен: " + esc(e.message), true);
      console.error(e);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
