/* Сопоставление позиций конкурентов с номенклатурой — порт core/match.py. */
(function (root) {
  "use strict";

  var STOP = {};
  ("дверь двери дверной дверная металлическая металлический входная входной в для с и на из по от до шт " +
   "руб цена купить заказать новый новая серия класс эконом стандарт подъезд подъездная подъездной " +
   "тамбурная тамбурный уличная усиленная усиленный утеплённая утепленная оптом производство " +
   "производителя мкд жк ук тсж жкс жск").split(/\s+/).forEach(function (w) { STOP[w] = 1; });

  var CODE_RE = /\b([а-яa-z]{1,3})[-‑ ]?(\d{1,4})\b/gi;

  function tokens(text) {
    var t = String(text || "").toLowerCase().replace(/ё/g, "е");
    var words = t.match(/[a-zа-я0-9][a-zа-я0-9\-]*/g) || [];
    var out = {};
    words.forEach(function (w) {
      if (w.length >= 3 && !STOP[w] && !/^\d+$/.test(w)) out[w] = 1;
    });
    return Object.keys(out);
  }

  function codes(text) {
    var t = String(text || "").toLowerCase().replace(/ё/g, "е");
    var out = {}, m;
    CODE_RE.lastIndex = 0;
    while ((m = CODE_RE.exec(t)) !== null) {
      if (m[2]) out[(m[1] + "-" + m[2]).replace(/\s/g, "")] = 1;
    }
    return Object.keys(out);
  }

  function dice(a, b) {
    if (!a.length || !b.length) return 0;
    var set = {}, inter = 0;
    a.forEach(function (w) { set[w] = 1; });
    b.forEach(function (w) { if (set[w]) inter++; });
    return (2 * inter) / (a.length + b.length);
  }

  // приближение difflib.SequenceMatcher.ratio() через LCS по символам
  function seqRatio(a, b) {
    a = String(a || "").toLowerCase().slice(0, 140);
    b = String(b || "").toLowerCase().slice(0, 140);
    if (!a || !b) return 0;
    var n = b.length, prev = new Array(n + 1), cur = new Array(n + 1), i, j;
    for (j = 0; j <= n; j++) prev[j] = 0;
    for (i = 1; i <= a.length; i++) {
      cur[0] = 0;
      for (j = 1; j <= n; j++) {
        cur[j] = a.charAt(i - 1) === b.charAt(j - 1)
          ? prev[j - 1] + 1
          : Math.max(prev[j], cur[j - 1]);
      }
      var tmp = prev; prev = cur; cur = tmp;
    }
    return (2 * prev[n]) / (a.length + b.length);
  }

  function similarity(a, b) {
    var ta = tokens(a), tb = tokens(b);
    var score = 0.7 * dice(ta, tb) + 0.3 * seqRatio(a, b);
    var ca = codes(a), cb = codes(b);
    if (ca.length && cb.length) {
      for (var i = 0; i < ca.length; i++) {
        if (cb.indexOf(ca[i]) >= 0) { score = Math.max(score, 0.9); break; }
      }
    }
    return Math.round(Math.min(score, 1) * 10000) / 10000;
  }

  function bestMatch(product, ourList, threshold) {
    threshold = threshold == null ? 0.42 : threshold;
    var best = null, bestScore = 0;
    for (var i = 0; i < ourList.length; i++) {
      var pos = ourList[i];
      var s = similarity(product.name, pos.name);
      if (pos.cat != null && product.cat != null) s += pos.cat === product.cat ? 0.12 : -0.08;
      var sp = String(product.size || "").replace(/ /g, "");
      var so = String(pos.size || "").replace(/ /g, "");
      if (sp && so) s += sp === so ? 0.18 : -0.04;
      s = Math.round(Math.min(s, 1) * 10000) / 10000;
      if (s > bestScore) { best = pos; bestScore = s; }
    }
    if (bestScore < threshold) return [null, 0];
    return [best, bestScore];
  }

  // верхняя граница цены сегмента → артикул ФП и название сегмента
  var SEGMENT_REFS = {
    0: [[32000, "ФП-ПД 06", "эконом"], [60000, "ФП-ПД 02", "стандарт"], [null, "ФП-ПД 01", "премиум"]],
    1: [[22000, "ФП-ТХ 01", "базовый"], [null, "ФП-ТХ 02", "усиленный"]],
    2: [[15650, "ФП-ЛК 01", "базовый"], [null, "ФП-ЛК 02", "утеплённый"]],
    3: [[66000, "ФП-МК 01", "базовый"], [null, "ФП-МК 02", "усиленный"]],
    4: [[79000, "ФП-ПП 01", "EI60"], [null, "ФП-ПП 02", "EI30 двустворч."]]
  };

  function segmentReference(cat, price, ourList) {
    var tiers = SEGMENT_REFS[cat];
    if (!tiers) return [null, ""];
    var dflt = tiers[Math.min(1, tiers.length - 1)];
    var sku = dflt[1], seg = dflt[2];
    if (price) {
      for (var i = 0; i < tiers.length; i++) {
        if (tiers[i][0] == null || price <= tiers[i][0]) { sku = tiers[i][1]; seg = tiers[i][2]; break; }
      }
    }
    var pos = null;
    for (var j = 0; j < ourList.length; j++) {
      if (ourList[j].sku === sku) { pos = ourList[j]; break; }
    }
    return pos ? [pos, seg] : [null, ""];
  }

  function plausiblePair(a, b, lo, hi) {
    lo = lo == null ? 0.5 : lo;
    hi = hi == null ? 2 : hi;
    if (!a || !b) return true;
    var ratio = a / b;
    return ratio >= lo && ratio <= hi;
  }

  function matchProduct(product, ourList, threshold) {
    var r = bestMatch(product, ourList, threshold);
    var pos = r[0], score = r[1];
    if (pos && !plausiblePair(product.price, pos.price)) { pos = null; score = 0; }
    if (pos) {
      return { sku: pos.sku, name: pos.name, price: pos.price, score: score,
               kind: "exact", seg: pos.segment || "" };
    }
    var ref = segmentReference(product.cat, product.price, ourList);
    if (!ref[0]) return { sku: null, name: null, price: null, score: 0, kind: "none", seg: "" };
    return { sku: ref[0].sku, name: ref[0].name, price: ref[0].price,
             score: Math.round(score * 100) / 100, kind: "typical", seg: ref[1] };
  }

  root.RZ = root.RZ || {};
  root.RZ.match = {
    STOP: STOP, tokens: tokens, codes: codes, dice: dice, seqRatio: seqRatio,
    similarity: similarity, bestMatch: bestMatch, SEGMENT_REFS: SEGMENT_REFS,
    segmentReference: segmentReference, plausiblePair: plausiblePair, matchProduct: matchProduct
  };
})(typeof window !== "undefined" ? window : globalThis);
