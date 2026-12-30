/* Разбор списка источников: CSV, TSV, обычный текст (по ссылке в строке).
   Модуль без DOM и сети — только превращение текста в записи. */
(function (root) {
  "use strict";

  var MAX_ROWS = 200;
  var URL_RE = /^(https?:\/\/)?([\w\u0400-\u04FF-]+\.)+[a-z\u0400-\u04FF]{2,}(:\d{2,5})?(\/[^\s]*)?$/i;

  // имена колонок, которые считаем «адресом», «названием», «регионом», «частотой»
  var KEYS = {
    url: ["url", "ссылка", "адрес", "сайт", "site", "link", "каталог", "страница", "domain", "домен"],
    name: ["name", "название", "конкурент", "компания", "бренд", "title", "имя"],
    region: ["region", "регион", "город", "city", "область"],
    freq: ["freq", "частота", "period", "период", "интервал"]
  };

  function normHeader(h) {
    return String(h || "").toLowerCase().replace(/^\ufeff/, "").replace(/["'`]/g, "").trim();
  }

  function headerKind(cell) {
    var h = normHeader(cell);
    for (var k in KEYS) {
      if (KEYS[k].indexOf(h) >= 0) return k;
    }
    return "";
  }

  // выбираем разделитель по первой непустой строке
  function detectSep(text) {
    var sample = "";
    var lines = String(text || "").split(/\r?\n/);
    for (var i = 0; i < lines.length; i++) { if (lines[i].trim()) { sample = lines[i]; break; } }
    if (sample.indexOf("\t") >= 0) return "\t";
    var counts = { ";": 0, ",": 0 };
    var inQ = false;
    for (var j = 0; j < sample.length; j++) {
      var ch = sample[j];
      if (ch === '"') inQ = !inQ;
      else if (!inQ && (ch === ";" || ch === ",")) counts[ch] += 1;
    }
    // разделитель — тот, которого в шапке больше; запятая в «12,5» проигрывает точкам с запятой
    if (counts[";"] > counts[","]) return ";";
    if (counts[","] > counts[";"]) return ",";
    return ";";
  }

  // строки CSV с поддержкой кавычек и переносов внутри кавычек
  function splitCsv(text, sep) {
    var rows = [], row = [], cell = "", inQ = false;
    var s = String(text || "").replace(/^\ufeff/, "");
    for (var i = 0; i < s.length; i++) {
      var ch = s[i];
      if (inQ) {
        if (ch === '"') {
          if (s[i + 1] === '"') { cell += '"'; i++; }
          else inQ = false;
        } else cell += ch;
        continue;
      }
      if (ch === '"') { inQ = true; continue; }
      if (ch === sep) { row.push(cell); cell = ""; continue; }
      if (ch === "\n") { row.push(cell); rows.push(row); row = []; cell = ""; continue; }
      if (ch === "\r") continue;
      cell += ch;
    }
    row.push(cell);
    rows.push(row);
    return rows;
  }

  function linesMode(text) {
    return String(text || "").split(/\r?\n/).some(function (l) {
      var s = l.trim();
      return s && s.indexOf(";") < 0 && s.indexOf(",") < 0 && s.indexOf("\t") < 0 && /\s/.test(s);
    });
  }

  function cleanUrl(v) {
    var s = String(v || "").trim().replace(/^[<("'\[]+|[>)"'\],;.]+$/g, "");
    if (!s) return "";
    if (/^\/\//.test(s)) s = "https:" + s;
    if (!/^https?:\/\//i.test(s)) s = "https://" + s;
    return s;
  }

  function normFreq(v) {
    var s = String(v || "").trim().toLowerCase();
    if (!s) return "";
    if (s.indexOf("дн") >= 0 || s.indexOf("day") >= 0 || s === "24h" || s === "1d") return "Каждый день";
    if (s.indexOf("недел") >= 0 || s.indexOf("week") >= 0 || s === "7d") return "Раз в неделю";
    if (s.indexOf("мес") >= 0 || s.indexOf("month") >= 0 || s === "30d") return "Раз в месяц";
    return String(v || "").trim().slice(0, 40);
  }

  /* parseList(text) → { sep, header, rows:[{line,url,name,region,freq,error}], total } */
  function parseList(text) {
    var raw = String(text == null ? "" : text);
    var out = { sep: ";", header: null, rows: [], total: 0 };
    if (!raw.trim()) return out;

    var sep = detectSep(raw);
    out.sep = sep;

    var grid = splitCsv(raw, sep);
    // строки без разделителя — это список «по одной ссылке в строке»
    var dense = grid.filter(function (r) {
      return r.some(function (c) { return String(c).trim(); });
    }).filter(function (r) { return r.length > 1; }).length;
    var mode = dense === 0 || (linesMode(raw) && dense < 2) ? "lines" : "csv";

    if (mode === "lines") {
      raw.split(/\r?\n/).forEach(function (line, idx) {
        var s = line.trim().replace(/^[-*•]\s*/, "");
        if (!s || s[0] === "#") return;
        var m = /(https?:\/\/[^\s;,|]+|(?:^|\s)((?:[\w-]+\.)+[a-z\u0400-\u04FF]{2,}(?:\/[^\s;,|]*)?))/i.exec(s);
        var url = "";
        if (m) url = cleanUrl(m[1] || m[2]);
        else url = cleanUrl(s.split(/[\s;,|]+/)[0]);
        var name = s.replace(m && (m[1] || m[2]) ? (m[1] || m[2]) : "", "").replace(/^[\s,;|\-–—]+|[\s,;|\-–—]+$/g, "");
        out.rows.push({
          line: idx + 1, url: url,
          name: name.slice(0, 120), region: "", freq: "",
          error: URL_RE.test(url) ? "" : "не похоже на адрес"
        });
      });
      out.total = out.rows.length;
      return out;
    }

    // CSV: ищем шапку в первой непустой строке
    var start = 0, map = { url: 0, name: 1, region: 2, freq: 3 };
    var first = grid[0] || [];
    var kinds = first.map(headerKind);
    if (kinds.indexOf("url") >= 0) {
      out.header = first.map(function (c) { return String(c).trim(); });
      map = { url: -1, name: -1, region: -1, freq: -1 };
      kinds.forEach(function (k, i) { if (k && map[k] < 0) map[k] = i; });
      if (map.url < 0) map.url = 0;
      start = 1;
    }

    for (var i = start; i < grid.length && out.rows.length < MAX_ROWS; i++) {
      var cells = grid[i];
      if (!cells.some(function (c) { return String(c).trim(); })) continue;
      var url = cleanUrl(cells[map.url]);
      var name = map.name >= 0 ? String(cells[map.name] || "").trim().slice(0, 120) : "";
      var region = map.region >= 0 ? String(cells[map.region] || "").trim().slice(0, 60) : "";
      var freq = map.freq >= 0 ? normFreq(cells[map.freq]) : "";
      out.rows.push({
        line: i + 1, url: url, name: name, region: region, freq: freq,
        error: URL_RE.test(url) ? "" : (url ? "не похоже на адрес" : "пустой адрес")
      });
    }
    out.total = out.rows.length;
    return out;
  }

  /* planImport(parsed, knownDomains) → что добавится, что пропустится и почему */
  function planImport(parsed, knownDomains) {
    var known = {};
    (knownDomains || []).forEach(function (d) { known[String(d).toLowerCase()] = 1; });
    var seen = {};
    var add = [], skip = [];
    (parsed.rows || []).forEach(function (r) {
      if (r.error) { skip.push({ line: r.line, value: r.url, reason: r.error }); return; }
      var dom = domainOf(r.url);
      if (!dom) { skip.push({ line: r.line, value: r.url, reason: "не похоже на адрес" }); return; }
      if (known[dom]) { skip.push({ line: r.line, value: r.url, reason: "домен уже в источниках" }); return; }
      if (seen[dom]) { skip.push({ line: r.line, value: r.url, reason: "повтор в списке" }); return; }
      seen[dom] = 1;
      add.push({ url: r.url, name: r.name || dom, region: r.region || "", freq: r.freq || "" });
    });
    return { add: add, skip: skip };
  }

  function domainOf(url) {
    var m = /^https?:\/\/([^\/?#]+)/i.exec(String(url || ""));
    if (!m) return "";
    return m[1].toLowerCase().replace(/^www\./, "").replace(/:\d+$/, "");
  }

  var TEMPLATE = "url;name;region;freq\n" +
    "https://example-konkurent.ru/catalog/podezdnye-dveri;Пример конкурента;СПб;Каждый день\n" +
    "https://vtoroy.ru/podezdnye-dveri;Второй конкурент;Москва;Раз в неделю\n";

  root.RZ = root.RZ || {};
  root.RZ.imp = {
    parseList: parseList, planImport: planImport, domainOf: domainOf,
    detectSep: detectSep, cleanUrl: cleanUrl, normFreq: normFreq,
    MAX_ROWS: MAX_ROWS, TEMPLATE: TEMPLATE
  };
})(typeof window !== "undefined" ? window : globalThis);
