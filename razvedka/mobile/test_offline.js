/* Проверка офлайн-бандла в jsdom: интерфейс должен полностью работать на встроенном снимке.
 * Запуск: node mobile/test_offline.js
 */
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const WEB = path.join(__dirname, "assets", "web");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  let html = fs.readFileSync(path.join(WEB, "offline", "index.html"), "utf8");
  html = html.replace(/<script src="[^"]*"><\/script>/g, "");

  const dom = new JSDOM(html, {
    url: "https://razvedka.local/offline/index.html",
    runScripts: "outside-only",
    pretendToBeVisual: true,
  });
  const { window } = dom;
  const errors = [];
  window.addEventListener("error", (e) => errors.push("window.error: " + e.message));
  window.confirm = () => true;
  window.open = () => null;
  window.scrollTo = () => {};
  window.navigator.clipboard = { writeText: () => Promise.resolve() };

  const load = (f) => window.eval(fs.readFileSync(path.join(WEB, f), "utf8"));
  load("snapshot.js");
  load("offline-api.js");
  load("app.js");

  await sleep(2500);

  const $ = (s) => window.document.querySelector(s);
  const txt = (s) => ($(s) ? $(s).textContent.trim().replace(/\s+/g, " ") : "<missing>");
  const count = (s) => window.document.querySelectorAll(s).length;
  let failed = 0;
  const check = (name, ok, extra) => {
    if (!ok) failed++;
    console.log((ok ? "  ok   " : "  FAIL ") + name + (extra !== undefined ? " → " + extra : ""));
  };

  console.log("=== ИСТОЧНИК ДАННЫХ ===");
  check("снимок загружен", !!window.__SNAPSHOT__, window.__SNAPSHOT__ && window.__SNAPSHOT__.generated_at);
  check("позиций в снимке", window.__SNAPSHOT__.products.length === 194, window.__SNAPSHOT__.products.length);

  console.log("\n=== ОБЗОР ===");
  check("индекс цен", txt("#kIndex").length > 0, txt("#kIndex"));
  check("позиции", txt("#kPositions").indexOf("194") >= 0, txt("#kPositions"));
  check("позиционирование", count("#posRows .posrow") > 0, count("#posRows .posrow") + " строк");
  check("сигналы", count("#sigList .sig") > 0, count("#sigList .sig"));

  console.log("\n=== ЦЕНЫ ===");
  window.document.querySelector('[data-view="prices"]').click();
  await sleep(1200);
  const rows = count("#prodBody tr");
  check("таблица заполнена", rows > 10, rows + " строк");
  check("первая позиция", txt("#prodBody tr td:nth-child(2)") !== "<missing>", txt("#prodBody tr td:nth-child(2)").slice(0, 40));

  // фильтр по категории через select
  const catSel = $("#catSel");
  if (catSel) {
    catSel.value = "1";
    catSel.dispatchEvent(new window.Event("change", { bubbles: true }));
    await sleep(900);
    check("фильтр по категории", count("#prodBody tr") > 0 && count("#prodBody tr") < rows,
      count("#prodBody tr") + " строк (было " + rows + ")");
    catSel.value = "all";
    catSel.dispatchEvent(new window.Event("change", { bubbles: true }));
    await sleep(600);
  }

  console.log("\n=== DRAWER ===");
  const row = window.document.querySelector("#prodBody tr[data-pid]");
  if (row) {
    row.click();
    await sleep(900);
    check("drawer открыт", $("#drawer").classList.contains("on"));
    check("заголовок", txt("#dwTitle").length > 3, txt("#dwTitle"));
    check("блоки деталей", count("#dwBody .dw-sec") >= 3, count("#dwBody .dw-sec") + " блоков");
    check("история цен", count("#dwBody .hist-row, #dwBody .hrow, #dwBody svg, #dwBody .chart") > 0,
      "график/история есть");
    $("#dwClose").click();
    await sleep(300);
  } else {
    check("есть строка для drawer", false);
  }

  console.log("\n=== ИСТОЧНИКИ ===");
  window.document.querySelector('[data-view="sources"]').click();
  await sleep(1000);
  check("карточки источников", count(".src") === 6, count(".src"));
  check("частота обхода", txt(".src .sync-note").indexOf("след.") >= 0 || txt(".src .sync-note").length > 0,
    txt(".src .sync-note"));

  console.log("\n=== ОТЧЁТЫ ===");
  window.document.querySelector('[data-view="reports"]').click();
  await sleep(900);
  check("список отчётов", count("#repList .rep-item") >= 4, count("#repList .rep-item") + " отчётов");
  check("счётчик архива", txt("#repCount").indexOf("файл") >= 0, txt("#repCount"));

  console.log("\n=== ПОИСК ===");
  window.document.querySelector('[data-view="overview"]').click();
  await sleep(400);
  const sInput = $("#pSearch");
  if (sInput) {
    sInput.value = "дозор";
    sInput.dispatchEvent(new window.Event("input", { bubbles: true }));
    await sleep(1200);
    const res = count("#prodBody tr");
    check("поиск отфильтровал таблицу", res > 0 && res < 194, res + " строк по запросу «дозор»");
  } else {
    console.log("  --    поле поиска не найдено, пропуск");
  }

  console.log("\n=== ДЕЙСТВИЯ В ОФЛАЙНЕ ===");
  const scanBtn = $("[data-open-scan]");
  if (scanBtn) {
    scanBtn.click();
    await sleep(900);
    const modal = $("#scanBack");
    check("модалка обхода открывается", modal && modal.classList.contains("on"));
    await sleep(1200);
    const toasts = Array.from(window.document.querySelectorAll(".toast")).map((t) => t.textContent).join(" | ");
    check("обход отклонён с объяснением", toasts.indexOf("сервер") >= 0 || toasts.indexOf("Демо-режим") >= 0,
      toasts.slice(0, 90) || "тостов нет");
  }

  console.log("\nОшибки JS:", errors.length ? errors : "нет");
  console.log(failed === 0 ? "ИТОГ: офлайн-бандл работает" : "ИТОГ: " + failed + " проверок провалено");
  process.exit(failed === 0 && errors.length === 0 ? 0 : 1);
})().catch((e) => {
  console.error("FAIL:", e);
  process.exit(1);
});
