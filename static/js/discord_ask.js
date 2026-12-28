// GC-DISCORD-ASK-001: Erinnerung nach dem Login. Verknuepfen oder ankreuzen, danach kommt sie nicht wieder.
(() => {
  "use strict";
  const box = document.getElementById("gc-dask"); if (!box || typeof box.showModal !== "function") return;
  const tick = box.querySelector("[data-dask-none]"), ok = box.querySelector("[data-dask-ok]"), msg = box.querySelector("[data-dask-msg]");
  // Escape schliesst nicht: verbinden oder ankreuzen
  let done = false;
  box.addEventListener("cancel", e => e.preventDefault());
  box.addEventListener("keydown", e => { if (e.key === "Escape") e.preventDefault(); });
  box.addEventListener("close", () => { if (!done) box.showModal(); });
  // Tasten gehen nicht an das Spiel dahinter
  for (const kind of ["keydown", "keyup", "wheel", "pointerdown"]) box.addEventListener(kind, e => e.stopPropagation());
  tick.addEventListener("change", () => { ok.disabled = !tick.checked; });
  ok.addEventListener("click", async () => {
    ok.disabled = true; msg.textContent = "";
    try {
      const r = await fetch(box.dataset.url, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": box.dataset.csrf }, body: "{}" });
      if (!r.ok || !(await r.json()).ok) throw new Error("answer");
      done = true; box.close(); box.remove();
    } catch { msg.textContent = box.dataset.error; ok.disabled = false; }
  });
  // In der 3D-Welt erst zeigen, wenn die Szene steht
  const load = document.getElementById("load"), t0 = Date.now();
  (function show() { if (load && getComputedStyle(load).opacity > .1 && Date.now() - t0 < 20000) return setTimeout(show, 250); if (!box.open) box.showModal(); })();
})();
