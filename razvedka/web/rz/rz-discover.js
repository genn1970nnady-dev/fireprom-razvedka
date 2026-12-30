/* Автопоиск конкурентов: seed-запрос → выдача → проверка сайта → кандидат в источники.
 *
 * Поиск идёт через DuckDuckGo HTML-версию (её robots.txt разрешает обход: «Allow: /»).
 * Кандидат проверяется как настоящий конкурент: robots.txt, каталог, наличие цен
 * и дверных позиций. Только после этого он попадает в источники — мусор отсекается.
 */
(function (root) {
  "use strict";

  var E = root.RZ.extract;

  // агрегаторы, маркетплейсы, справочники и медиа — не конкуренты-производители
  var BAD_DOMAINS = [
    "avito.ru", "ozon.ru", "wildberries.ru", "market.yandex.ru", "yandex.ru", "yandex.com",
    "google.com", "google.ru", "youtube.com", "rutube.ru", "vk.com", "ok.ru", "mail.ru",
    "wikipedia.org", "dzen.ru", "zen.yandex.ru", "2gis.ru", "flamp.ru", "zoon.ru", "yell.ru",
    "tiu.ru", "pulscen.ru", "satom.ru", "blizko.ru", "flagma.ru", "prom.ua", "supl.biz",
    "tender.pro", "zakupki.gov.ru", "sberbank-ast.ru", "roseltorg.ru", "rts-tender.ru",
    "hh.ru", "avito.st", "irr.ru", "youla.ru", "livemaster.ru", "ozon.by", "leroymerlin.ru",
    "petrovich.ru", "vseinstrumenti.ru", "castorama.ru", "maxidom.ru", "stroymaterialy.ru",
    "dver.ru", "doorsnews.ru", "forbes.ru", "rbc.ru", "kommersant.ru", "dp.ru", "fontanka.ru"
  ];

  // слова, по которым узнаём каталог дверей и «дверные» ссылки
  var DOOR_LINK_RE = /подъезд|двер|люк|лаз|ворот|калитк|металлоконструкц|тамбур|противопожарн|catalog|katalog|shop|product/i;
  var BAD_LINK_RE = /(о\s*компании|о\s*нас|контакт|доставк|оплат|корзин|новост|стать|блог|ваканс|политик|отзыв|вход|регистрац|избранн|сравнен|поиск|карта\s*сайта|sitemap|privacy)/i;

  var PROVIDERS = [
    {
      id: "ddg-html",
      url: function (q) {
        return "https://html.duckduckgo.com/html/?q=" + encodeURIComponent(q) + "&kl=ru-ru";
      },
      parse: parseDdgHtml
    },
    {
      id: "ddg-lite",
      url: function (q) {
        return "https://lite.duckduckgo.com/lite/?q=" + encodeURIComponent(q) + "&kl=ru-ru";
      },
      parse: parseDdgLite
    }
  ];

  function domainOf(url) {
    try {
      return new URL(url).host.replace(/^www\./, "").toLowerCase();
    } catch (e) {
      return "";
    }
  }

  function isBadDomain(domain) {
    if (!domain) return true;
    for (var i = 0; i < BAD_DOMAINS.length; i++) {
      if (domain === BAD_DOMAINS[i] || domain.endsWith("." + BAD_DOMAINS[i])) return true;
    }
    return false;
  }

  function decodeDdgLink(href) {
    if (!href) return "";
    var h = href.trim();
    if (h.indexOf("//duckduckgo.com/l/") === 0) h = "https:" + h;
    var m = /[?&]uddg=([^&]+)/.exec(h);
    if (m) {
      try { return decodeURIComponent(m[1]); } catch (e) { return ""; }
    }
    if (/^https?:\/\//.test(h)) return h;
    return "";
  }

  function parseDdgHtml(html) {
    var out = [], seen = {};
    var DP = root.DOMParser;
    if (!DP) return out;
    var doc = new DP().parseFromString(html, "text/html");
    var links = doc.querySelectorAll("a.result__a");
    for (var i = 0; i < links.length; i++) {
      var url = decodeDdgLink(links[i].getAttribute("href"));
      var title = (links[i].textContent || "").replace(/\s+/g, " ").trim();
      if (!url) continue;
      var d = domainOf(url);
      if (!d || seen[d]) continue;
      seen[d] = 1;
      out.push({ url: url, domain: d, title: title });
    }
    return out;
  }

  function parseDdgLite(html) {
    var out = [], seen = {};
    var DP = root.DOMParser;
    if (!DP) return out;
    var doc = new DP().parseFromString(html, "text/html");
    var links = doc.querySelectorAll("a.result-link");
    for (var i = 0; i < links.length; i++) {
      var url = decodeDdgLink(links[i].getAttribute("href"));
      if (!url || !/^https?:/.test(url)) continue;
      var d = domainOf(url);
      if (!d || seen[d]) continue;
      seen[d] = 1;
      out.push({ url: url, domain: d, title: (links[i].textContent || "").trim() });
    }
    return out;
  }

  /** Кандидаты из выдачи: дедуп по домену, отсев агрегаторов и уже известных сайтов. */
  function filterTargets(results, knownDomains, limit) {
    var out = [], seen = {};
    for (var i = 0; i < results.length; i++) {
      var r = results[i];
      if (!r.domain || seen[r.domain]) continue;
      if (isBadDomain(r.domain)) continue;
      if (knownDomains[r.domain]) continue;
      seen[r.domain] = 1;
      out.push(r);
      if (limit && out.length >= limit) break;
    }
    return out;
  }

  /** Внутренняя ссылка на каталог: по анкору и адресу, без служебных страниц. */
  function pickCatalogLink(html, baseUrl) {
    var DP = root.DOMParser;
    if (!DP) return "";
    var doc = new DP().parseFromString(html, "text/html");
    var best = "", bestScore = 0;
    var links = doc.querySelectorAll("a[href]");
    var lim = Math.min(links.length, 900);
    for (var i = 0; i < lim; i++) {
      var a = links[i];
      var text = (a.textContent || "").replace(/\s+/g, " ").trim();
      var href = a.getAttribute("href") || "";
      if (!href || href.charAt(0) === "#" || /^(mailto|tel|javascript):/i.test(href)) continue;
      if (/\.(pdf|jpg|jpeg|png|webp|gif|zip|docx?|xlsx?)(\?|$)/i.test(href)) continue;
      var abs;
      try { abs = new URL(href, baseUrl).href; } catch (e) { continue; }
      if (domainOf(abs) !== domainOf(baseUrl)) continue;
      var score = 0;
      var blob = (text + " " + abs).toLowerCase();
      if (/подъезд|в\s*подъезд/.test(blob)) score += 5;
      if (/входн|металлическ|техническ|тамбур/.test(blob)) score += 3;
      if (/каталог|catalog|katalog|product|shop|dveri|двери/.test(blob)) score += 2;
      if (BAD_LINK_RE.test(text)) score -= 6;
      if (abs === baseUrl) score -= 3;
      var depth = (abs.split("/").length - 3);
      if (depth >= 1 && depth <= 3) score += 1;
      if (score > bestScore) { bestScore = score; best = abs; }
    }
    return bestScore >= 4 ? best : "";
  }

  function pageTitle(html) {
    var m = /<title[^>]*>([\s\S]{0,300}?)<\/title>/i.exec(html || "");
    var title = m ? E.normSpace(m[1].replace(/<[^>]+>/g, " ")) : "";
    var og = /<meta[^>]+property=["']og:site_name["'][^>]+content=["']([^"']+)["']/i.exec(html || "");
    if (og) return E.normSpace(og[1]).slice(0, 60);
    title = title.replace(/\s*[—|·-]\s*(официальный сайт|интернет-магазин|купить|производство|завод|фабрика).*$/i, "");
    title = title.split(/\s*[—|·]\s*/)[0];
    return title.slice(0, 60);
  }

  /** Внешние домены, на которые ссылается страница конкурента (для пополнения базы). */
  function harvestLinks(html, baseUrl, knownDomains) {
    var DP = root.DOMParser;
    if (!DP) return [];
    var doc = new DP().parseFromString(html, "text/html");
    var own = domainOf(baseUrl);
    var out = [], seen = {};
    var links = doc.querySelectorAll("a[href]");
    var lim = Math.min(links.length, 1500);
    for (var i = 0; i < lim; i++) {
      var a = links[i];
      var href = a.getAttribute("href") || "";
      if (!href || /^(mailto|tel|javascript):/i.test(href)) continue;
      var abs;
      try { abs = new URL(href, baseUrl).href; } catch (e) { continue; }
      var d = domainOf(abs);
      var text = (a.textContent || "").replace(/\s+/g, " ").trim();
      if (!d || d === own || seen[d]) continue;
      if (isBadDomain(d) || (knownDomains && knownDomains[d])) continue;
      if (!DOOR_LINK_RE.test(text + " " + abs)) continue;
      seen[d] = 1;
      out.push({ url: abs, domain: d, title: text.slice(0, 80), via: "ссылка с " + own });
      if (out.length >= 8) break;
    }
    return out;
  }

  /** Оценка кандидата: сколько позиций с ценой, B2B-маркеры, дверная тематика. */
  function scoreCandidate(items, html) {
    var withPrice = items.filter(function (i) { return i.price > 0; }).length;
    var b2b = E.pageTextSignals(html || "").length;
    var score = withPrice + b2b * 2;
    if (withPrice >= 20) score += 6;
    else if (withPrice >= 10) score += 3;
    return score;
  }

  root.RZ = root.RZ || {};
  root.RZ.discover = {
    BAD_DOMAINS: BAD_DOMAINS, PROVIDERS: PROVIDERS,
    domainOf: domainOf, isBadDomain: isBadDomain, decodeDdgLink: decodeDdgLink,
    parseDdgHtml: parseDdgHtml, parseDdgLite: parseDdgLite, filterTargets: filterTargets,
    pickCatalogLink: pickCatalogLink, pageTitle: pageTitle, harvestLinks: harvestLinks,
    scoreCandidate: scoreCandidate
  };
})(typeof window !== "undefined" ? window : globalThis);
