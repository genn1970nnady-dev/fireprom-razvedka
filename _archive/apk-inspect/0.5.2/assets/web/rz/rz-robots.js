/* robots.txt: разбор и проверка правил для нашего агента — порт core/fetch.py. */
(function (root) {
  "use strict";

  var AGENT = "FayerpromRazvedka";
  var AGENT_TOKEN = "fayerprom-razvedka";

  function parseRobots(text) {
    var groups = [], cur = null;
    String(text || "").replace(/^\ufeff/, "").split(/\r?\n/).forEach(function (line) {
      var clean = line.replace(/#.*/, "").trim();
      if (!clean) return;
      var idx = clean.indexOf(":");
      if (idx < 0) return;
      var key = clean.slice(0, idx).trim().toLowerCase();
      var val = clean.slice(idx + 1).trim();
      if (key === "user-agent") {
        if (!cur || cur.rules.length || cur.crawl_delay != null) {
          cur = { agents: [], rules: [], crawl_delay: null };
          groups.push(cur);
        }
        cur.agents.push(val.toLowerCase());
      } else if (key === "disallow" || key === "allow") {
        if (!cur) { cur = { agents: [], rules: [], crawl_delay: null }; groups.push(cur); }
        cur.rules.push({ type: key, path: val });
      } else if (key === "crawl-delay") {
        if (!cur) { cur = { agents: [], rules: [], crawl_delay: null }; groups.push(cur); }
        var d = parseFloat(val.replace(",", "."));
        if (!isNaN(d)) cur.crawl_delay = d;
      }
    });
    return groups.filter(function (g) { return g.agents.length; });
  }

  function normAgent(name) {
    return String(name || "").toLowerCase().replace(/[^a-z0-9]/g, "");
  }

  function patternToRe(pattern) {
    var p = pattern;
    var anchored = false;
    if (p.endsWith("$")) { anchored = true; p = p.slice(0, -1); }
    var body = p.split("*").map(function (part) {
      return part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    }).join(".*");
    return new RegExp("^" + body + (anchored ? "$" : ""));
  }

  function ruleMatch(path, pattern) {
    if (!pattern) return false;
    if (pattern === "/") return true;
    try { return patternToRe(pattern).test(path); } catch (e) { return path.indexOf(pattern) === 0; }
  }

  function Robots(origin, raw, fetched) {
    this.origin = origin;
    this.raw = raw || "";
    this.fetched = !!fetched;
    this.groups = fetched ? parseRobots(raw) : [];
  }

  Robots.prototype.allows = function (url, agent) {
    agent = agent || AGENT_TOKEN;
    if (!this.fetched || !this.groups.length) return true;
    var u;
    try { u = new URL(url); } catch (e) { return true; }
    var path = u.pathname || "/";
    if (u.search) path += u.search;
    var our = normAgent(agent), rules = [];
    this.groups.forEach(function (g) {
      var agents = g.agents.map(function (a) {
        return a.trim() === "*" ? "*" : normAgent(a);
      });
      var specific = agents.some(function (a) {
        return a && a !== "*" && (a.indexOf(our) >= 0 || our.indexOf(a) >= 0);
      });
      if (!specific && agents.indexOf("*") < 0) return;
      g.rules.forEach(function (r) {
        rules.push({ type: r.type, path: r.path, priority: specific ? 1 : 0, len: r.path.length });
      });
    });
    if (!rules.length) return true;
    var top = Math.max.apply(null, rules.map(function (r) { return r.priority; }));
    rules = rules.filter(function (r) { return r.priority === top; });

    var bestLen = -1, bestType = null, tieAllow = false;
    rules.forEach(function (r) {
      if (!ruleMatch(path, r.path)) return;
      var len = r.path.length;
      if (len > bestLen) { bestLen = len; bestType = r.type; tieAllow = r.type === "allow"; }
      else if (len === bestLen && r.type === "allow") { bestType = "allow"; tieAllow = true; }
    });
    if (bestType === null) return true;
    return bestType === "allow";
  };

  Robots.prototype.summary = function (url) {
    if (!url) return this.fetched ? "robots.txt получен" : "robots.txt недоступен";
    return this.allows(url) ? "обход разрешён" : "robots.txt запрещает обход";
  };

  root.RZ = root.RZ || {};
  root.RZ.robots = { Robots: Robots, parseRobots: parseRobots, AGENT: AGENT,
                     AGENT_TOKEN: AGENT_TOKEN, USER_AGENT: AGENT + "/1.0" };
})(typeof window !== "undefined" ? window : globalThis);
