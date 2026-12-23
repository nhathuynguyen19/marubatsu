/* Marubatsu — Luu trang thai giao dien theo trang (A127, Chu tich
 * 23/12/2026: moi trang thai UI phai giu it nhat trong trinh duyet).
 *
 * Moi trang tu khai bao cac truong trang thai cua minh (tim kiem,
 * bo loc, bai/khoa da chon, tab, sap xep, phan trang...) va goi:
 *   var saved = MarubatsuUiState.load('kanji');   // {} neu chua co
 *   MarubatsuUiState.save('kanji', { q: ..., course: ... });
 * Du lieu luu localStorage khoa marubatsu-ui-state-v1:<page>, chi
 * chua trang thai giao dien cong khai (khong du lieu
 * ca nhan nhay cam). Dong thoi dong bo len URL bang replaceState (khong them
 * muc lich su moi lan go phim) de Back/Forward + chia se link giu
 * dung trang thai; tham so mac dinh/rong bi xoa khoi URL.
 *
 * Uu tien khi khoi tao: tham so URL (deep link trich dan chatbot
 * ?q=...&id=...) thang ban luu trinh duyet — trang tu xu ly thu tu
 * nay khi doc load() + URLSearchParams.
 */
(function () {
  'use strict';
  var PREFIX = 'marubatsu-ui-state-v1:';

  function load(page) {
    try {
      var raw = window.localStorage.getItem(PREFIX + page);
      var obj = raw ? JSON.parse(raw) : null;
      return (obj && typeof obj === 'object' && !Array.isArray(obj))
        ? obj : {};
    } catch (e) { return {}; }
  }

  function save(page, state) {
    try {
      window.localStorage.setItem(PREFIX + page, JSON.stringify(state));
    } catch (e) {}
  }

  /* Dong bo mot tap tham so len URL hien tai (replaceState). Gia tri
   * null/''/'all'/1 (trang dau) duoc coi la mac dinh va xoa khoi URL
   * tru khi trang truyen defaults rieng. Giu nguyen tham so khac
   * (vd id deep link) va hash. */
  function syncUrl(params, defaults) {
    try {
      var url = new URL(window.location.href);
      Object.keys(params).forEach(function (key) {
        var value = params[key];
        var dflt = defaults && Object.prototype.hasOwnProperty.call(
          defaults, key) ? defaults[key] : null;
        if (value === null || value === undefined || value === '' ||
            String(value) === String(dflt)) {
          url.searchParams.delete(key);
        } else {
          url.searchParams.set(key, String(value));
        }
      });
      var next = url.pathname + url.search + url.hash;
      if (next !== window.location.pathname + window.location.search +
          window.location.hash) {
        window.history.replaceState(window.history.state, '', next);
      }
    } catch (e) {}
  }

  window.MarubatsuUiState = { load: load, save: save, syncUrl: syncUrl };
})();
