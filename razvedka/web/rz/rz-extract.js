/* Извлечение позиций и цен из HTML каталогов — порт core/extract.py на JavaScript.
 *
 * Работает в WebView и в Node (нужен DOMParser: в тестах подставляется из jsdom).
 * Сетевых запросов не делает: на вход подаётся уже загруженный HTML.
 */
(function (root) {
  "use strict";

  var CATS = [
    "Подъездные двери для МКД",
    "Технические двери",
    "Люки и лазы",
    "Металлоконструкции",
    "Противопожарные (второстеп.)"
  ];

  var REGIONS_SZFO = [
    "СПб", "Ленинградская обл.", "Калининград", "Мурманск", "Архангельск",
    "Карелия", "Коми", "Вологодская обл.", "Новгородская обл.", "Псковская обл.", "НАО"
  ];

  var REGION_PATTERNS = [
    ["Ленинградская обл.", "ленинградск|ленобласт|выборг|гатчин|всеволожск|мурино|кудрово|соснов\\w+ бор"],
    ["СПб", "санкт-петербург|спб|петербург|петроградск|приморск\\w+ район"],
    ["Калининград", "калининград|советск\\b|черняховск|гусев"],
    ["Мурманск", "мурманск|апатит|кировск|североморск|мончегорск"],
    ["Архангельск", "архангельск|северодвинск|новодвинск|котлас"],
    ["Карелия", "карели|петрозаводск|сегежа|кондопог|сортавал"],
    ["Коми", "республик\\w+ коми|сыктывкар|ухта|воркута|печор"],
    ["Вологодская обл.", "вологод|череповец"],
    ["Новгородская обл.", "новгородск|великий новгород|борович|стар\\w+ русс"],
    ["Псковская обл.", "псков|великие луки"],
    ["НАО", "ненецк|нарьян-мар|нарьянмар"]
  ];

  var B2B_PATTERNS = [
    ["УК", "\\bуправляющ\\w+ компан|\\bук\\b|\\bу\\.\\s?к\\."],
    ["ТСЖ", "\\bтсж\\b"],
    ["ЖКС", "\\bжкс\\b"],
    ["ЖСК", "\\bжск\\b"],
    ["МКД", "\\bмкд\\b|многоквартирн"],
    ["ЖК", "\\bжк\\b|жилой комплекс"],
    ["оптом", "оптом|опт\\b|оптов"],
    ["тендер", "тендер|котировочн|\\bзакупк"],
    ["44-ФЗ", "44-фз|44 фз"],
    ["223-ФЗ", "223-фз|223 фз"],
    ["застройщик", "застройщик|девелопер"],
    ["домофон", "домофон"],
    ["СКУД", "\\bскуд\\b|контрол\\w+ доступа"],
    ["капремонт", "капремонт|капитальн\\w+ ремонт"]
  ];

  var DOOR_WORDS = new RegExp(
    "двер|люк|лаз\\b|ворота|калитк|огражден|решетк|решётк|металлоконструкц|тамбур|парадн|" +
    "противопожарн|огнестойк|\\bei\\s?[36]0\\b|\\bei\\s?[39]0\\b", "i");

  var JUNK_WORDS = new RegExp(
    "доставк|монтаж|установк[аи]\\b|замер|демонтаж|утилизац|фурнитур|\\bзамок\\b|ручк|петл|доводчик|" +
    "глазок|цилиндр|наличник|\\bпорог|скидк|акци[яию]|сертификат|оплат|кредит|рассрочк|бонус|подарок|" +
    "консультац|звонок|\\bобразец|видео|отзыв|статья|калькулятор|сравнени", "i");

  var PRICE_TEXT_RE = new RegExp(
    "(?:от\\s*)?(\\d{1,3}(?:[ \\u00a0\\u202f\\u2009]\\d{3})+|\\d{4,9})(?:[.,](\\d{1,2}))?" +
    "\\s*(?:₽|руб(?:\\.|лей|ля)?|р\\.?(?=\\s|$|,)|rub|rur)", "i");

  var SIZE_IN_NAME_RE = new RegExp("(\\d{3,4})\\s*[хx×*]\\s*(\\d{3,4})", "i");
  var OLD_PRICE_CLASS = /old|strik|through|было|before|discount-old/i;
  var JUNK_NAME_START = new RegExp(
    "^(?:установк|монтаж|демонтаж|доставк|ремонт|замена|изготовление на заказ|замер|" +
    "консультац|оплата|скидк|акция|услуг)", "i");
  var CLASS_NAME_RE = /(?:^|[-_ ])(?:name|title|model|nazvanie)(?:$|[-_ ])/i;
  var CLASS_BAD_RE = /param|label|attr|prop|spec|characterist|badge|option|filter|menu|brand/i;
  var CURRENCY_ONLY_RE = new RegExp(
    "^(?:от\\s*)?\\d[\\d \\u00a0\\u202f\\u2009]*(?:[.,]\\d{1,2})?\\s*(?:₽|руб\\.?|р\\.?|rub)$", "i");
  var PRICE_CLASS = /price|cost|cena|цен|amount|tovar__price|стоим/i;
  var IMG_URL_RE = /\.(?:jpe?g|png|webp|gif|svg|bmp|avif)(?:[?#]|$)/i;
  var WS_RE = /[\s\u00a0\u202f\u2009]+/g;

  function normSpace(s) {
    return String(s == null ? "" : s).replace(/[\r\n]/g, " ").replace(WS_RE, " ").trim();
  }

  function text(el) {
    if (!el) return "";
    return normSpace(el.textContent || "");
  }

  function parsePrice(raw) {
    if (raw == null) return null;
    var t = normSpace(raw);
    if (!t) return null;
    var m = PRICE_TEXT_RE.exec(t);
    var digits, frac = null;
    if (m) {
      digits = m[1].replace(/\D/g, "");
      frac = m[2] || null;
    } else {
      if (!/^\d[\d\s]*(?:[.,]\d{1,2})?$/.test(t)) return null;
      digits = t.split(",")[0].split(".")[0].replace(/\D/g, "");
      var tail = /[.,]\d{2}$/.exec(t);
      if (tail) frac = tail[0].slice(1);
    }
    if (!digits) return null;
    var val = parseFloat(digits);
    if (frac) val += parseFloat("0." + frac);
    return val > 0 ? val : null;
  }

  function plausiblePrice(v) {
    return v != null && v >= 1000 && v <= 3000000;
  }

  function plainPrice(raw) {
    var t = normSpace(raw);
    if (!t || t.length > 18) return null;
    if (/[хx×*]|мм|см\b|м2|м²|кг|шт\.?\s*$/i.test(t)) return null;
    if (!/^\d{1,3}(?:[ \u00a0\u202f\u2009]\d{3})+(?:[.,]\d{1,2})?$|^\d{4,7}(?:[.,]\d{1,2})?$/.test(t)) {
      return null;
    }
    var m = /^(\d[\d \u00a0\u202f\u2009]*)(?:[.,](\d{1,2}))?$/.exec(t);
    if (!m) return null;
    var val = parseFloat(m[1].replace(/\D/g, ""));
    if (m[2]) val += parseFloat("0." + m[2]);
    if (val >= 1900 && val <= 2100) return null; // год, а не цена
    return val >= 1000 && val <= 3000000 ? val : null;
  }

  function cleanName(raw) {
    var s = normSpace(raw)
      .replace(/^(?:купить|заказать|в корзину|подробнее)\s+/i, "")
      .replace(/\s+(?:в корзину|купить|подробнее|заказать)$/i, "")
      .replace(/\s*\(\s*\d+\s*(?:фото|шт\.?)\s*\)\s*$/i, "");
    return s.slice(0, 220).trim();
  }

  function classify(name) {
    var n = String(name || "").toLowerCase();
    if (/\bлюк\b|\bлаз\b|лаза\b/.test(n)) return 2;
    if (/техническ\w* двер|двер\w* техническ|щитов\w* двер|электрощит/.test(n)) return 1;
    if (/ворота|калитк|огражден|решетк|решётк|металлоконструкц|навес|козырек|козырёк/.test(n)) return 3;
    if (/подъезд|парадн|тамбур|входная двер|дверь в подъезд|двер\w* в подъезд|мкд|жилой дом|квартир/.test(n)) {
      return 0;
    }
    if (/противопожарн|огнестойк|\bei\s?[369]0\b|дымов/.test(n)) return 4;
    return -1;
  }

  function detectSize(name, extra) {
    var t = String(name || "") + " " + String(extra || "");
    var m = SIZE_IN_NAME_RE.exec(t);
    if (!m) return "";
    var a = parseInt(m[1], 10), b = parseInt(m[2], 10);
    if (a > b) { var t0 = a; a = b; b = t0; }
    if (b >= 2000) { var t1 = a; a = b; b = t1; }
    if (a >= 1500 && a <= 2600 && b >= 500 && b <= 2000) return a + " × " + b;
    return "";
  }

  function detectB2b() {
    var blob = Array.prototype.slice.call(arguments).filter(Boolean).join(" ");
    var out = [];
    for (var i = 0; i < B2B_PATTERNS.length; i++) {
      var tag = B2B_PATTERNS[i][0], pat = B2B_PATTERNS[i][1];
      if (new RegExp(pat, "i").test(blob) && out.indexOf(tag) < 0) out.push(tag);
      if (out.length >= 5) break;
    }
    return out;
  }

  function detectRegion() {
    var blob = Array.prototype.slice.call(arguments).filter(Boolean).join(" ");
    for (var i = 0; i < REGION_PATTERNS.length; i++) {
      if (new RegExp(REGION_PATTERNS[i][1], "i").test(blob)) return REGION_PATTERNS[i][0];
    }
    return "";
  }

  function looksLikeName(t) {
    if (!t || t.length < 6 || t.length > 200) return false;
    if (PRICE_TEXT_RE.test(t)) return false;
    if (JUNK_NAME_START.test(t)) return false;
    if (JUNK_WORDS.test(t) && !DOOR_WORDS.test(t)) return false;
    return DOOR_WORDS.test(t);
  }

  function abs(href, base) {
    if (!href) return "";
    try { return new URL(href, base).href; } catch (e) { return href; }
  }

  function classes(el) {
    var c = el && el.getAttribute ? (el.getAttribute("class") || "") : "";
    return c;
  }

  function findPrice(node) {
    var el = node.querySelector('[itemprop="price"]');
    if (el) {
      var v0 = parsePrice(el.getAttribute("content") || text(el));
      if (plausiblePrice(v0)) return v0;
    }
    var attrs = node.querySelectorAll("[data-price],[data-product-price],[data-price-value]");
    for (var i = 0; i < attrs.length; i++) {
      var a = attrs[i];
      if (OLD_PRICE_CLASS.test(classes(a))) continue;
      var raw = a.getAttribute("data-price") || a.getAttribute("data-product-price") ||
                a.getAttribute("data-price-value") || "";
      var v1 = parsePrice(raw) || plainPrice(raw);
      if (plausiblePrice(v1)) return v1;
    }
    var byClass = node.querySelectorAll(
      '[class*="price"],[class*="cost"],[class*="cena"],[class*="current"],[class*="стоим"]');
    for (var j = 0; j < byClass.length; j++) {
      var c = byClass[j];
      if (OLD_PRICE_CLASS.test(classes(c))) continue;
      var t = text(c);
      if (t.length > 60) continue;
      var v2 = parsePrice(t) || plainPrice(t);
      if (plausiblePrice(v2)) return v2;
    }
    var all = node.querySelectorAll("*");
    var limit = Math.min(all.length, 400);
    for (var k = 0; k < limit; k++) {
      var e = all[k];
      var tag = e.tagName ? e.tagName.toLowerCase() : "";
      if (tag === "script" || tag === "style" || tag === "meta" || tag === "input" || tag === "option") continue;
      if (OLD_PRICE_CLASS.test(classes(e))) continue;
      var tx = text(e);
      if (tx.length <= 3 || tx.length > 40) continue;
      if (CURRENCY_ONLY_RE.test(tx)) {
        var v3 = parsePrice(tx);
        if (plausiblePrice(v3)) return v3;
      }
    }
    return null;
  }

  function findOldPrice(node) {
    var els = node.querySelectorAll('[class*="old"],[class*="strik"],[class*="through"],[itemprop="highPrice"]');
    for (var i = 0; i < els.length; i++) {
      var v = parsePrice(text(els[i])) || plainPrice(text(els[i]));
      if (plausiblePrice(v)) return v;
    }
    return null;
  }

  function findName(node) {
    var cands = [];
    var meta = node.querySelectorAll('[itemprop="name"],[data-product-name],[data-name],[data-title]');
    for (var i = 0; i < meta.length; i++) {
      var el = meta[i];
      var tag = el.tagName ? el.tagName.toLowerCase() : "";
      var t = (tag === "meta" || tag === "script" || tag === "link")
        ? (el.getAttribute("content") || el.getAttribute("data-name") || el.getAttribute("data-title") || "")
        : (el.getAttribute("data-name") || el.getAttribute("data-title") || text(el));
      t = cleanName(t);
      if (looksLikeName(t)) cands.push([2, t.length, t]);
    }
    var els = node.querySelectorAll("a,h1,h2,h3,h4,span,div,p");
    var lim = Math.min(els.length, 600);
    for (var j = 0; j < lim; j++) {
      var e = els[j];
      var name = e.tagName.toLowerCase();
      if (!e.getAttribute("href") && name !== "a") {
        var cls = classes(e);
        if (!cls || !CLASS_NAME_RE.test(cls) || CLASS_BAD_RE.test(cls)) continue;
      }
      var tt = cleanName(text(e));
      if (looksLikeName(tt)) {
        var bonus = name === "a" ? 3 : (name.charAt(0) === "h" ? 2 : 1);
        cands.push([bonus, tt.length, tt]);
      }
    }
    var imgs = node.querySelectorAll("img");
    for (var k = 0; k < imgs.length; k++) {
      var alt = cleanName(imgs[k].getAttribute("alt") || "");
      if (looksLikeName(alt)) cands.push([0, alt.length, alt]);
    }
    if (!cands.length) return "";
    cands.sort(function (a, b) {
      if (a[0] !== b[0]) return b[0] - a[0];
      return b[1] - a[1];
    });
    return cands[0][2];
  }

  function pageCategoryHint(html, baseUrl) {
    var hints = [];
    if (baseUrl) hints.push(baseUrl.replace(/-/g, " ").replace(/[/_]/g, " "));
    var m = /<h1[^>]*>([\s\S]*?)<\/h1>/i.exec(html || "");
    if (m) hints.push(m[1].replace(/<[^>]+>/g, " "));
    var crumbRe = /(?:breadcrumb|хлебн)[^>]*>([\s\S]{0,400}?)<\/(?:ol|ul|div|nav)>/gi, cm;
    while ((cm = crumbRe.exec(html || "")) !== null) hints.push(cm[1].replace(/<[^>]+>/g, " "));
    var t = /<title[^>]*>([\s\S]*?)<\/title>/i.exec(html || "");
    if (t) hints.push(t[1]);
    for (var i = 0; i < hints.length; i++) {
      var cat = classify(normSpace(hints[i]).slice(0, 300));
      if (cat >= 0) return cat;
    }
    return -1;
  }

  function item(o) {
    return {
      name: o.name || "", price: o.price || 0, url: o.url || "", price_old: o.price_old || null,
      image: o.image || "", sku: o.sku || "", size: o.size || "", cat: o.cat == null ? -1 : o.cat,
      b2b: o.b2b || [], availability: o.availability || "", method: o.method || "",
      confidence: o.confidence == null ? 0.5 : o.confidence
    };
  }

  function fromMicrodata(doc, base) {
    var out = [];
    var nodes = doc.querySelectorAll("[itemtype]");
    var used = 0;
    for (var i = 0; i < nodes.length && used < 600; i++) {
      var node = nodes[i];
      if ((node.getAttribute("itemtype") || "").toLowerCase().indexOf("schema.org/product") < 0) continue;
      used++;
      var name = findName(node);
      if (!name) continue;
      var a = node.querySelector("a[href]");
      var img = node.querySelector("img");
      var av = node.querySelector('[itemprop="availability"]');
      var sk = node.querySelector('[itemprop="sku"]');
      out.push(item({
        name: name,
        price: findPrice(node) || 0,
        url: a ? abs(a.getAttribute("href"), base) : "",
        price_old: findOldPrice(node),
        image: img ? abs(img.getAttribute("src") || img.getAttribute("data-src") || "", base) : "",
        sku: sk ? ((sk.getAttribute("content") || text(sk)).slice(0, 40)) : "",
        availability: av ? (av.getAttribute("href") || text(av)).split("/").pop() : "",
        method: "microdata", confidence: 0.9
      }));
    }
    return out;
  }

  function fromDataAttrs(doc, base) {
    var out = [];
    var nodes = doc.querySelectorAll("[data-price], [data-cost], [data-price-value]");
    var lim = Math.min(nodes.length, 600);
    for (var i = 0; i < lim; i++) {
      var node = nodes[i];
      var raw = node.getAttribute("data-price") || node.getAttribute("data-cost") ||
                node.getAttribute("data-price-value");
      var price = parsePrice(raw) || plainPrice(raw);
      if (!plausiblePrice(price)) continue;
      var name = findName(node);
      if (!name) continue;
      var a = node.tagName.toLowerCase() === "a" ? node : node.querySelector("a[href]");
      out.push(item({
        name: name, price: price,
        url: a ? abs(a.getAttribute("href"), base) : "",
        method: "data-attr", confidence: 0.85
      }));
    }
    return out;
  }

  function iterLd(obj, cb) {
    if (!obj) return;
    if (Array.isArray(obj)) {
      for (var i = 0; i < obj.length; i++) iterLd(obj[i], cb);
      return;
    }
    if (typeof obj === "object") {
      cb(obj);
      for (var k in obj) if (Object.prototype.hasOwnProperty.call(obj, k)) iterLd(obj[k], cb);
    }
  }

  function fromJsonLd(doc, base) {
    var out = [];
    var scripts = doc.querySelectorAll('script[type="application/ld+json"]');
    var lim = Math.min(scripts.length, 20);
    for (var i = 0; i < lim; i++) {
      var raw = (scripts[i].textContent || "").trim().replace(/^\ufeff/, "");
      if (!raw) continue;
      raw = raw.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g, " ");
      var data;
      try {
        data = JSON.parse(raw);
      } catch (e) {
        try { data = JSON.parse(raw.replace(/,\s*([}\]])/g, "$1")); } catch (e2) { continue; }
      }
      iterLd(data, function (node) {
        if (String(node["@type"] || "").indexOf("Product") < 0) return;
        var name = cleanName(String(node.name || ""));
        if (!looksLikeName(name)) return;
        var price = null;
        var offers = node.offers;
        var list = Array.isArray(offers) ? offers : [offers];
        for (var j = 0; j < list.length; j++) {
          var off = list[j];
          if (!off || typeof off !== "object") continue;
          price = parsePrice(String(off.price || off.lowPrice || ""));
          if (plausiblePrice(price)) break;
        }
        if (!plausiblePrice(price)) price = parsePrice(String(node.price || ""));
        var img = typeof node.image === "string" ? abs(node.image, base) : "";
        out.push(item({
          name: name,
          price: plausiblePrice(price) ? price : 0,
          url: abs(String(node.url || ""), base),
          image: img,
          sku: String(node.sku || "").slice(0, 40),
          method: "json-ld", confidence: 0.8
        }));
      });
    }
    return out;
  }

  function fromHeuristics(doc, base) {
    var priceNodes = [];
    var all = doc.querySelectorAll("*");
    var lim = Math.min(all.length, 25000);
    for (var i = 0; i < lim; i++) {
      var el = all[i];
      var tag = el.tagName ? el.tagName.toLowerCase() : "";
      if (tag === "html" || tag === "body" || tag === "script" || tag === "style" ||
          tag === "meta" || tag === "link") continue;
      if (el.getAttribute("itemprop") === "price" || el.getAttribute("data-price")) continue;
      var cls = classes(el);
      if (cls && PRICE_CLASS.test(cls)) {
        var t = text(el);
        if (t.length < 60 && (PRICE_TEXT_RE.test(t) || plainPrice(t))) priceNodes.push(el);
        continue;
      }
      if (tag === "span" || tag === "div" || tag === "p" || tag === "b" || tag === "strong" ||
          tag === "ins" || tag === "em" || tag === "td") {
        var tx = text(el);
        if (tx.length < 18 && PRICE_TEXT_RE.test(tx)) priceNodes.push(el);
      }
    }

    var out = [];
    var usedCards = new Set();
    var lim2 = Math.min(priceNodes.length, 900);
    for (var j = 0; j < lim2; j++) {
      var pnode = priceNodes[j];
      var raw = text(pnode);
      if (OLD_PRICE_CLASS.test(classes(pnode))) continue;
      var price = parsePrice(raw) || plainPrice(raw);
      if (!plausiblePrice(price)) continue;
      var cur = pnode;
      for (var step = 0; step < 8; step++) {
        cur = cur.parentElement;
        if (!cur) break;
        var ctag = cur.tagName ? cur.tagName.toLowerCase() : "";
        if (ctag === "body" || ctag === "html") break;
        if (usedCards.has(cur)) break;
        if (text(cur).length > 2500) break;
        var name = findName(cur);
        if (!name) continue;
        if (cur.querySelectorAll("a[href]").length > 14) break;
        var a = cur.querySelector("a[href]");
        usedCards.add(cur);
        out.push(item({
          name: name, price: price,
          url: a ? abs(a.getAttribute("href"), base) : "",
          price_old: findOldPrice(cur),
          method: "heuristic", confidence: 0.6
        }));
        break;
      }
    }
    return out;
  }

  function cleanUrlKey(url) {
    return url ? url.split("?")[0].replace(/\/+$/, "") : "";
  }

  function dedupe(batches, hintCat) {
    var best = {}, byUrl = {};
    for (var b = 0; b < batches.length; b++) {
      var batch = batches[b];
      for (var i = 0; i < batch.length; i++) {
        var it = batch[i];
        it.name = cleanName(it.name);
        if (!it.name || !looksLikeName(it.name)) continue;
        it.cat = classify(it.name);
        if (it.cat < 0) it.cat = hintCat;
        if (it.cat < 0) continue;
        var key = it.name.toLowerCase().replace(/[^a-zа-я0-9]+/g, " ").trim();
        if (key.length < 4) continue;
        it.size = it.size || detectSize(it.name);
        it.b2b = detectB2b(it.name, it.url);
        var urlKey = cleanUrlKey(it.url);
        if (urlKey && byUrl[urlKey]) continue;
        var prev = best[key];
        if (!prev) {
          best[key] = it;
          if (urlKey) byUrl[urlKey] = key;
          continue;
        }
        var prevScore = [prev.price ? 1 : 0, prev.confidence];
        var newScore = [it.price ? 1 : 0, it.confidence];
        var better = newScore[0] > prevScore[0] ||
                     (newScore[0] === prevScore[0] && newScore[1] > prevScore[1]);
        if (better) {
          it.url = it.url || prev.url;
          it.image = it.image || prev.image;
          best[key] = it;
          if (urlKey) byUrl[urlKey] = key;
        } else {
          prev.url = prev.url || it.url;
          prev.image = prev.image || it.image;
        }
      }
    }
    return best;
  }

  function cleanProductUrl(url, base) {
    if (!url || IMG_URL_RE.test(url)) return base;
    return url;
  }

  function extractProducts(html, baseUrl, limit) {
    limit = limit || 300;
    if (!html || html.length < 200) return [];
    var DP = (root.DOMParser) || (typeof DOMParser !== "undefined" ? DOMParser : null);
    if (!DP) throw new Error("нет DOMParser");
    var doc = new DP().parseFromString(html, "text/html");
    var bad = doc.querySelectorAll("script, style, noscript, header, footer, nav");
    for (var i = 0; i < bad.length; i++) {
      if (bad[i].parentNode) bad[i].parentNode.removeChild(bad[i]);
    }
    var batches = [
      fromMicrodata(doc, baseUrl),
      fromDataAttrs(doc, baseUrl),
      fromJsonLd(doc, baseUrl),
      fromHeuristics(doc, baseUrl)
    ];
    var hint = pageCategoryHint(html, baseUrl);
    var bestMap = dedupe(batches, hint);
    var items = [];
    for (var k in bestMap) {
      if (!Object.prototype.hasOwnProperty.call(bestMap, k)) continue;
      var it = bestMap[k];
      if (plausiblePrice(it.price)) items.push(it);
    }
    for (var j = 0; j < items.length; j++) items[j].url = cleanProductUrl(items[j].url, baseUrl);
    items.sort(function (a, b) {
      if (b.confidence !== a.confidence) return b.confidence - a.confidence;
      return a.price - b.price;
    });
    return items.slice(0, limit);
  }

  function pageRegion(html) {
    if (!html) return "";
    return detectRegion(normSpace(html.slice(0, 90000).replace(/<[^>]+>/g, " ")));
  }

  function pageTextSignals(html) {
    return detectB2b(normSpace(String(html || "").replace(/<[^>]+>/g, " ")).slice(0, 150000));
  }

  root.RZ = root.RZ || {};
  root.RZ.extract = {
    CATS: CATS, REGIONS_SZFO: REGIONS_SZFO,
    normSpace: normSpace, parsePrice: parsePrice, plainPrice: plainPrice,
    plausiblePrice: plausiblePrice, classify: classify, detectSize: detectSize,
    detectB2b: detectB2b, detectRegion: detectRegion, cleanName: cleanName,
    looksLikeName: looksLikeName, pageCategoryHint: pageCategoryHint,
    cleanProductUrl: cleanProductUrl, extractProducts: extractProducts,
    pageRegion: pageRegion, pageTextSignals: pageTextSignals,
    findName: findName, findPrice: findPrice, findOldPrice: findOldPrice
  };
})(typeof window !== "undefined" ? window : globalThis);
