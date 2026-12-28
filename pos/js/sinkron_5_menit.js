/* ⏱️ SINKRON OTOMATIS 5 MENIT — detak rutin push+pull ke cloud.
   Memakai mesin _syncSilent() (core.js): aman saat checkout berjalan
   (ditunda otomatis) dan saat offline (ditunda sampai online). */
(function() {
  "use strict";
  var INTERVAL_MS = 5 * 60 * 1000;
  var timer = null;

  function loggedIn() {
    return typeof isLoggedIn !== "undefined" && isLoggedIn;
  }

  async function detak() {
    if (!loggedIn()) return;
    if (typeof navigator !== "undefined" && navigator.onLine === false) return;
    if (typeof _syncSilent !== "function") return;
    try {
      await _syncSilent();
    } catch (e) {
      console.warn("[Sinkron 5 menit] gagal:", (e && e.message) || e);
    }
  }

  function mulai() {
    if (timer) clearInterval(timer);
    timer = setInterval(detak, INTERVAL_MS);
  }

  window._sinkron5MenitSekarang = detak;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mulai);
  } else {
    mulai();
  }
})();
