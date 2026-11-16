/* Проверка клиента в jsdom: рендер всех разделов + базовые клики. */
const fs = require("fs");
const { JSDOM } = require("jsdom");

const BASE = "http://127.0.0.1:8000";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  let html = fs.readFileSync("web/index.html", "utf8");
  html = html.replace('<script src="app.js"></script>', "");

  const dom = new JSDOM(html, { url: BASE + "/", runScripts: "outside-only", pretendToBeVisual: true });
  const { window } = dom;

  const errors = [];
  window.addEventListener("error", (e) => errors.push("window.error: " + e.message));
  window.confirm = () => true;
  window.open = () => null;
  window.scrollTo = () => {};
  window.navigator.clipboard = { writeText: () => Promise.resolve() };
  window.fetch = (url, cfg) => {
    const full = url.startsWith("http") ? url : BASE + url;
    return fetch(full, cfg);
  };

  window.eval(fs.readFileSync("web/app.js", "utf8"));
  await sleep(2500);

  const $ = (s) => window.document.querySelector(s);
  const txt = (s) => ($(s) ? $(s).textContent.trim().replace(/\s+/g, " ") : "<missing>");
  const count = (s) => window.document.querySelectorAll(s).length;

  console.log("=== ОБЗОР ===");
  console.log("KPI индекс      :", txt("#kIndex"));
  console.log("KPI тренд       :", txt("#kIndexTrend"));
  console.log("Позиции         :", txt("#kPositions"), "|", txt("#kPositionsDelta"));
  console.log("Риск            :", txt("#kRisk"), "|", txt("#kRiskDelta"));
  console.log("B2B             :", txt("#kB2B"));
  console.log("Позиционирование:", count("#posRows .posrow"), "строк");
  console.log("Сигналы         :", count("#sigList .sig"));
  console.log("Лента           :", count("#tapeScroll .tape-item"));
  console.log("Конкуренты      :", count("#compBody tr"), "строк");
  console.log("Расхождения     :", count("#diffList .sig"));
  console.log("Категории       :", count("#catList .cat-row"));
  console.log("Монитор         :", txt("#monPlan"), "|", txt("#syncTime"), "|", txt("#lastRun"));

  console.log("\n=== ТОВАРЫ ===");
  window.document.querySelector('[data-view="products"]').click();
  await sleep(400);
  console.log("строк           :", count("#prodBody tr"));
  console.log("первая строка   :", txt("#prodBody tr td"));
  console.log("счётчик         :", txt("#prodCount"), "|", txt("#matchRate"));
  // фильтр по поиску
  const inp = $("#pSearch");
  inp.value = "домофон";
  inp.dispatchEvent(new window.Event("input", { bubbles: true }));
  await sleep(200);
  console.log("поиск 'домофон' :", count("#prodBody tr"), "строк");
  inp.value = "";
  inp.dispatchEvent(new window.Event("input", { bubbles: true }));

  console.log("\n=== МАТРИЦА ===");
  window.document.querySelector('[data-view="prices"]').click();
  await sleep(400);
  console.log("строк матрицы   :", count("#matrixTable tbody tr"), "| колонок:", count("#matrixTable thead th"));
  console.log("агрессивные     :", count("#aggrList .sig"), "| индекс кат.:", count("#catListFull .cat-row"));

  console.log("\n=== ИСТОЧНИКИ ===");
  window.document.querySelector('[data-view="sources"]').click();
  await sleep(900);
  console.log("карточек        :", count("#srcGrid .src"), "| добавить:", count("#srcGrid .src-add"));
  console.log("первая карточка :", txt("#srcGrid .src .src-name b"), "|", txt("#srcGrid .src .src-url"));
  console.log("lastRun         :", txt("#lastRun"));

  console.log("\n=== ПОИСК КОНКУРЕНТОВ ===");
  window.document.querySelector('[data-view="search"]').click();
  await sleep(400);
  console.log("запросов        :", count("#seedBody .seed-item"), "|", txt("#seedCount"));
  console.log("волн            :", count("#seedBody .wave"));

  console.log("\n=== ОТЧЁТЫ ===");
  window.document.querySelector('[data-view="reports"]').click();
  await sleep(500);
  console.log("история         :", count("#repList .rep-item"), "|", txt("#repCount"));

  console.log("\n=== DRAWER ===");
  window.document.querySelector('[data-view="products"]').click();
  await sleep(300);
  const row = window.document.querySelector("#prodBody tr[data-pid]");
  if (row) {
    row.click();
    await sleep(900);
    console.log("открыт          :", $("#drawer").classList.contains("on"));
    console.log("заголовок       :", txt("#dwTitle"));
    console.log("блоков          :", count("#dwBody .dw-sec"), "| offers:", count("#dwBody .offer"));
    console.log("рекомендация    :", txt("#dwBody .dw-sec:last-child div:last-child").slice(0, 90));
    $("#dwClose").click();
    await sleep(200);
  } else console.log("нет строк для проверки");

  console.log("\n=== ПЛАНИРОВЩИК ===");
  window.document.querySelector('[data-view="sources"]').click();
  await sleep(900);
  console.log("переключатель   :", $("#schedSwitch") ? $("#schedSwitch").checked : "<missing>", "|", txt("#schedNext"));
  console.log("след. обход в к :", txt(".src .sync-note"));
  console.log("автообход в монитор:", txt("#monitorP").slice(-58));

  console.log("\n=== МОДАЛКИ ===");
  window.document.querySelector("[data-add-source]").click();
  await sleep(200);
  console.log("форма источника :", $("#addBack").classList.contains("on"), "| категорий:", count("#addCat option"), "| регионов:", count("#addRegion option"));
  $("#addBack .m-head .x").click();

  console.log("\nОшибки JS       :", errors.length ? errors : "нет");
  console.log("Необработанных  :", "см. выше");
  process.exit(0);
})().catch((e) => {
  console.error("FAIL:", e);
  process.exit(1);
});
