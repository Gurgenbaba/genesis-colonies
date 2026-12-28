/* GC-COMEBACK-001: classic page of the comeback event. One delegated listener, so page swaps need no re-binding. */
(function () {
  "use strict";

  var busy = false;
  var page = function () { return document.getElementById("comeback-page"); };
  var skew = null;

  function tell(text, kind) {
    if (window.GC && typeof window.GC.showNotify === "function") window.GC.showNotify(text, kind);
    else if (typeof window.showNotify === "function") window.showNotify(text, kind);
  }

  function setBadge(count) {
    var badge = document.querySelector("[data-comeback-badge]");
    if (!badge) return;
    badge.textContent = String(count);
    badge.hidden = !count;
    badge.classList.toggle("hidden", !count);
  }

  function reload() {
    skew = null;
    return window.GC.reloadCurrentPage({ force: true });
  }

  document.addEventListener("click", async function (event) {
    var button = event.target.closest && event.target.closest("[data-comeback-claim]");
    var root = page();
    if (!button || !root || busy) return;
    busy = true;
    button.disabled = true;
    try {
      var res = await window.GC.fetchGameAction("/api/comeback/claim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ gift: button.getAttribute("data-comeback-claim") })
      });
      if (res && res.ok) {
        setBadge(Number(res.count) || 0);
        tell(root.dataset.got + " " + res.rewards.map(function (part) {
          return part.name_text + " " + (typeof part.amount === "number" ? "×" + part.amount.toLocaleString(document.documentElement.lang) : part.amount);
        }).join(", "), "success");
      } else {
        tell((res && res.message) || root.dataset.failed, "error");
      }
      await reload();
    } catch (_) {
      tell(root.dataset.failed, "error");
      button.disabled = false;
    } finally {
      busy = false;
    }
  });

  // Countdown; after midnight the page fetches the new day once.
  window.setInterval(function () {
    var root = page();
    if (!root || document.hidden) return;
    var now = Date.now() / 1000;
    if (skew === null || root.dataset.seen !== "1") {
      skew = Number(root.dataset.now) - now;
      root.dataset.seen = "1";
    }
    now += skew;
    var end = root.querySelector("[data-comeback-until]");
    if (end) {
      var left = Math.max(0, Math.floor(Number(end.dataset.comebackUntil) - now));
      var two = function (n) { return String(n).padStart(2, "0"); };
      end.textContent = (left >= 86400 ? Math.floor(left / 86400) + "d " : "") + two(Math.floor(left % 86400 / 3600)) + ":" + two(Math.floor(left % 3600 / 60)) + ":" + two(left % 60);
    }
    if (now > Number(root.dataset.next) + 2 && root.dataset.asked !== "1") {
      root.dataset.asked = "1";
      reload();
    }
  }, 1000);
})();
