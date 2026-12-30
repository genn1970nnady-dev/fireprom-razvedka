/* Фоновый обход (JobService): проверяет, каким источникам пора обновиться,
 * прогоняет их через локальное ядро и отдаёт результат в Java-уведомление.
 * Работает без экрана: тот же origin razvedka.local, значит та же база в localStorage.
 */
(function (root) {
  "use strict";

  function reply(obj) {
    try {
      if (root.RzJob && root.RzJob.finished) root.RzJob.finished(JSON.stringify(obj));
    } catch (e) { /* ignore */ }
  }

  var RZ = root.RZ;
  if (!RZ || !RZ.api) {
    reply({ ok: false, error: "локальное ядро не загрузилось" });
    return;
  }
  if (RZ.api.isRunning) {
    reply({ ok: true, skipped: "обход уже выполняется" });
    return;
  }

  var state;
  try {
    RZ.store.open();
    state = RZ.api.schedulerState();
  } catch (e) {
    reply({ ok: false, error: "база недоступна: " + e });
    return;
  }
  if (!state.enabled) {
    reply({ ok: true, skipped: "автообход выключен в настройках" });
    return;
  }

  var due = RZ.api.dueSourceIds();
  if (!due.length) {
    reply({ ok: true, skipped: "всем источникам обновление пока не нужно" });
    return;
  }

  var started = Date.now();
  var res = RZ.api.startScan(due);
  if (!res.ok) {
    reply({ ok: false, error: res.error || "не удалось запустить обход" });
    return;
  }

  (function wait() {
    if (!RZ.api.isRunning) {
      var snap = RZ.api.scanSnapshot();
      var changes = snap.changed || 0;
      reply({
        ok: snap.status === "done",
        status: snap.status,
        due: due.length,
        scanned: snap.sources_done,
        products: snap.products_found,
        changes: changes,
        at: RZ.store.nowIso()
      });
      return;
    }
    if (Date.now() - started > 7 * 60 * 1000) {
      reply({ ok: false, error: "обход не уложился в 7 минут" });
      return;
    }
    setTimeout(wait, 400);
  })();
})(typeof window !== "undefined" ? window : globalThis);
