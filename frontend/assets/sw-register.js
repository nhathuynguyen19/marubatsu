/* Marubatsu — Dang ky Service Worker + kiem tra phien ban khi khong co SW.
 * ---------------------------------------------------------------------
 * Tach ra tu tab-shell.js (10/12, khi lam lai kien truc layout/partial):
 * dang ky SW + kiem tra manifest phai chay tren MOI trang (ke ca Home,
 * Dang nhap, Ho so...), khong chi 6 trang Hoc — vi vay no nam o file
 * rieng, nap boi layout.html (tat ca trang build deu co).
 * - Co SW (secure context): dang ky sw.js, SW moi kich hoat thi tai lai
 *   1 lan de dung ban moi.
 * - Khong co SW (vd dien thoai qua LAN IP, origin http khong secure):
 *   moi lan tai trang lay /__manifest, file nao doi hash thi tai lai
 *   bang cache:'reload' roi tai lai trang 1 lan.
 * File nay nam trong SHELL_CRITICAL cua SW (vo offline can no de dang ky lai).
 */
/* Đăng ký Service Worker cho chế độ offline (chỉ chạy trên secure context:
 * localhost / HTTPS). Trên điện thoại qua LAN IP trình duyệt không cho đăng ký
 * SW — lúc đó tầng dự phòng là cache HTTP (serve.py) + dữ liệu local
 * (assets/offline-data.js). Đăng ký sau khi trang tải xong để không chặn hiển thị. */
(function () {
  if (!('serviceWorker' in navigator) || !window.isSecureContext) return;
  var reloaded = false;
  var hadController = false;
  try { hadController = !!navigator.serviceWorker.controller; } catch (e) {}

  /* Thong bao chuan bi offline (12/12): lan dau chua co controller ma SW
   * con installing/waiting qua 800ms thi hien pill khong chan thao tac;
   * co controller thi doi "Da san sang" roi tu an ~3s; loi/timeout thi
   * bao chua xong, khong hua offline. Ban update (da co controller)
   * khong hien pill. Chi o tai lieu chinh, tranh bottom-nav/feedback. */
  var pill = null, pillTimer = null, pillHideTimer = null, pillDone = false;
  function showPill(text, autoHideMs) {
    if (window !== window.top || !document.body) return;
    if (!pill) {
      pill = document.createElement('div');
      pill.id = 'offlineReadyPill';
      pill.setAttribute('role', 'status');
      pill.setAttribute('aria-live', 'polite');
      var dark = document.documentElement.classList.contains('dark');
      var reduced = false;
      try { reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) {}
      pill.style.cssText =
        'position:fixed;left:16px;z-index:90;pointer-events:none;' +
        'bottom:calc(84px + env(safe-area-inset-bottom, 0px));' +
        'max-width:calc(100vw - 24px);width:max-content;' +
        'font-size:13px;' +
        'box-shadow:0 4px 16px rgba(0,0,0,.18);' +
        (dark ? 'background:#1F2937;color:#E5E7EB;border:1px solid #374151;'
              : 'background:#111827;color:#F9FAFB;border:1px solid #111827;') +
        (reduced ? '' : 'transition:opacity .25s ease;');
      document.body.appendChild(pill);
    }
    while (pill.firstChild) pill.removeChild(pill.firstChild);
    var pillText = document.createElement('span');
    pillText.textContent = text;
    pill.appendChild(pillText);
    if (window.MarubatsuNotify) {
      window.MarubatsuNotify.show(pill);
      window.MarubatsuNotify.enhance(pill, {
        pill: true, label: text,
        onDismiss: function () {
          /* Chi an pill; khong huy chuan bi offline hay reload da hen
           * sau dong bo. */
          if (pillHideTimer) { clearTimeout(pillHideTimer); pillHideTimer = null; }
          if (window.MarubatsuNotify && pill) {
            window.MarubatsuNotify.cancelAutoHide(pill);
          }
          if (pill && pill.parentNode) pill.parentNode.removeChild(pill);
          pill = null;
        }
      });
    }
    pill.style.opacity = '1';
    if (pillHideTimer) { clearTimeout(pillHideTimer); pillHideTimer = null; }
    if (window.MarubatsuNotify) window.MarubatsuNotify.cancelAutoHide(pill);
    if (autoHideMs) {
      var hidePill = function () {
        if (pill) pill.style.opacity = '0';
        setTimeout(function () {
          if (pill && pill.parentNode) pill.parentNode.removeChild(pill);
          pill = null;
        }, 300);
      };
      if (window.MarubatsuNotify && window.MarubatsuNotify.autoHide) {
        window.MarubatsuNotify.autoHide(pill, autoHideMs, hidePill);
      } else {
        pillHideTimer = setTimeout(hidePill, autoHideMs);
      }
    }
  }
  function pillPreparing() {
    if (hadController || pillDone || pillTimer) return;
    pillTimer = setTimeout(function () {
      pillTimer = null;
      if (!pillDone && !navigator.serviceWorker.controller) {
        showPill('Đang chuẩn bị dùng offline…');
      }
    }, 800);
    /* Qua 30s van chua co controller: coi nhu chua chuan bi xong. */
    setTimeout(function () {
      if (!pillDone && !navigator.serviceWorker.controller) {
        pillDone = true;
        showPill('Chưa sẵn sàng offline — mở lại trang khi có mạng', 6000);
      }
    }, 30000);
  }
  function pillReady() {
    if (hadController || pillDone) return;
    pillDone = true;
    if (pillTimer) { clearTimeout(pillTimer); pillTimer = null; }
    if (pill) showPill('Đã sẵn sàng dùng offline', 3000);
  }
  function pillFailed() {
    if (hadController || pillDone) return;
    pillDone = true;
    if (pillTimer) { clearTimeout(pillTimer); pillTimer = null; }
    if (pill) showPill('Chưa sẵn sàng offline — mở lại trang khi có mạng', 6000);
  }

  window.addEventListener('load', function () {
    /* updateViaCache:'none' de trinh duyet luon kiem tra sw.js moi khi mo trang. */
    navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' })
      .then(function (reg) {
        if (hadController) return;
        if (navigator.serviceWorker.controller) { pillReady(); return; }
        var worker = reg.installing || reg.waiting;
        if (worker) {
          pillPreparing();
          worker.addEventListener('statechange', function () {
            if (worker.state === 'redundant') pillFailed();
            if (worker.state === 'activated') pillReady();
          });
        } else if (reg.active) {
          pillReady();
        }
        reg.addEventListener('updatefound', function () {
          if (!hadController && reg.installing) pillPreparing();
        });
      })
      .catch(function () { pillFailed(); });
  });
  /* SW mới kích hoạt (skipWaiting) thì tải lại 1 lần để dùng bản mới.
   * CHI tai lai khi trang DA CO SW cu dieu khien (cap nhat ban moi).
   * Lan dau dang ky SW: clients.claim() cung kich hoat controllerchange
   * (controller chuyen tu null -> SW moi) — luc do trang vua tai xong
   * tu mang, khong co ban cu nao can thay, tai lai chi xoa sach o nhap
   * user vua dien (vd form Dang nhap) ma khong duoc gi. Nen chi tai
   * lai khi luc nap script da co controller (tuc la dang cap nhat). */
  function askWarm() {
    try {
      var c = navigator.serviceWorker.controller;
      if (c) c.postMessage({ type: 'marubatsu-warm-offline' });
    } catch (e) {}
  }
  window.addEventListener('load', askWarm);
  window.addEventListener('online', askWarm);
  /* Khong reload cat ngang sync dang chay (Chu tich bao 11:06
   * 15/12: deploy reload lam sync chua xong ma nguoi dung khong
   * biet). Hoan toi khi sync xong, bao ro bang pill aria-live;
   * marker resume trong sync-modal la lop du phong neu reload van
   * xay ra vi duong khac. */
  function reloadWhenSyncDone() {
    if (reloaded) return;
    var syncing = false;
    try {
      syncing = !!(window.MarubatsuSyncModal && window.MarubatsuSyncModal.isSyncing
        && window.MarubatsuSyncModal.isSyncing());
    } catch (e) {}
    if (!syncing) { reloaded = true; window.location.reload(); return; }
    showPill('Bản mới sẽ tải lại sau đồng bộ');
    var waitSync = setInterval(function () {
      var still = false;
      try {
        still = !!(window.MarubatsuSyncModal && window.MarubatsuSyncModal.isSyncing
          && window.MarubatsuSyncModal.isSyncing());
      } catch (e) {}
      if (!still) {
        clearInterval(waitSync);
        if (!reloaded) { reloaded = true; window.location.reload(); }
      }
    }, 500);
  }
  navigator.serviceWorker.addEventListener('controllerchange', function () {
    pillReady();
    if (!hadController) return;
    reloadWhenSyncDone();
  });

  /* A124: tab mo tu truoc deploy giu DOM/content-only cu (nut huong
   * dan chet du live da sua) vi khong co su kien nao kiem lai ban.
   * Kiem /__manifest khi tai trang, quay lai tab (visibility/focus/
   * pageshow) va truoc khi chuyen tab (tab-shell goi
   * MarubatsuManifestRecheck). SHA version doi thi ep tai lai dung
   * 1 lan cho version do (marker sessionStorage chong vong lap neu
   * reload van tra ban cu); sync dang chay thi doi sync xong. */
  var MANIFEST_KEY = 'marubatsu-manifest';
  var RELOADED_KEY = 'marubatsu-manifest-reloaded-version';
  var manifestInflight = null;
  var lastManifestCheckAt = 0;
  function checkManifestVersion(force) {
    if (window !== window.top) return Promise.resolve(false);
    var now = Date.now();
    if (!force && now - lastManifestCheckAt < 15000) {
      return Promise.resolve(false);
    }
    if (manifestInflight) return manifestInflight;
    lastManifestCheckAt = now;
    manifestInflight = fetch('/__manifest', { cache: 'no-store' })
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (manifest) {
        if (!manifest || !manifest.files || !manifest.version) return false;
        var stored = null;
        try { stored = JSON.parse(localStorage.getItem(MANIFEST_KEY) || 'null'); } catch (e) {}
        if (!stored || !stored.version) {
          try { localStorage.setItem(MANIFEST_KEY, JSON.stringify(manifest)); } catch (e) {}
          return false;
        }
        if (stored.version === manifest.version) return false;
        try { localStorage.setItem(MANIFEST_KEY, JSON.stringify(manifest)); } catch (e) {}
        var already = null;
        try { already = sessionStorage.getItem(RELOADED_KEY); } catch (e) {}
        if (already === manifest.version) return false;
        try { sessionStorage.setItem(RELOADED_KEY, manifest.version); } catch (e) {}
        reloadWhenSyncDone();
        return true;
      })
      .catch(function () { return false; })
      .then(function (changed) {
        manifestInflight = null;
        return changed;
      });
    return manifestInflight;
  }
  window.MarubatsuManifestRecheck = checkManifestVersion;
  window.addEventListener('load', function () { checkManifestVersion(false); });
  document.addEventListener('visibilitychange', function () {
    if (!document.hidden) checkManifestVersion(false);
  });
  window.addEventListener('focus', function () { checkManifestVersion(false); });
  window.addEventListener('pageshow', function (e) {
    if (e.persisted) checkManifestVersion(true);
  });
})();

/* Kiem tra phien ban khi KHONG co Service Worker (vd dien thoai qua LAN IP,
 * trinh duyet khong cho dang ky SW o origin http — luc do SW khong lo duoc).
 * Moi lan tai trang: lay /__manifest tu server (SHA-256 tung file), so voi ban
 * manifest da luu o localStorage; file nao doi hash thi tai lai bang
 * cache:'reload' (cap nhat HTTP cache) roi tai lai trang 1 lan de hien ban moi.
 * Mat mang / server khong co manifest thi bo qua, dung ban da cache nhu cu.
 * Neu co SW (secure context) thi SW tu kiem tra, khoi nay khong chay.
 * Chi chay o tai lieu chinh — iframe an khong tu goi /__manifest rieng
 * (tai lieu chinh da kiem tra, iframe dung chung ket qua qua localStorage). */
(function () {
  if (('serviceWorker' in navigator) && window.isSecureContext) return;
  if (window !== window.top) return;
  var KEY = 'marubatsu-manifest';
  /* Giam polling manifest (chong bao request 11/12): chi kiem tra toi
   * da 1 lan/5 phut trong phien tab, thay vi moi lan tai trang. */
  try {
    var lastManifestCheck = Number(sessionStorage.getItem('marubatsu-manifest-checked-at') || 0);
    if (lastManifestCheck && (Date.now() - lastManifestCheck) < 300000) return;
    sessionStorage.setItem('marubatsu-manifest-checked-at', String(Date.now()));
  } catch (e) {}
  function checkVersion() {
    var stored = null;
    try { stored = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) {}
    fetch('/__manifest', { cache: 'no-store' }).then(function (res) {
      if (!res.ok) return;
      return res.json();
    }).then(function (manifest) {
      if (!manifest || !manifest.files) return;
      if (!stored) {
        /* Lan dau: file vua tai ve chinh la ban moi nhat — chi luu manifest, khong tai lai. */
        try { localStorage.setItem(KEY, JSON.stringify(manifest)); } catch (e) {}
        return;
      }
      if (stored.version === manifest.version) return;
      var oldFiles = stored ? stored.files : {};
      var changed = Object.keys(manifest.files).filter(function (f) {
        return oldFiles[f] !== manifest.files[f];
      });
      if (!changed.length) {
        try { localStorage.setItem(KEY, JSON.stringify(manifest)); } catch (e) {}
        return;
      }
      var ok = 0;
      Promise.all(changed.map(function (f) {
        return fetch(f, { cache: 'reload' }).then(function (r) {
          if (r && r.status === 200) ok++;
        }).catch(function () {});
      })).then(function () {
        if (ok !== changed.length) return; /* tai chua du: de lan sau thu lai */
        try { localStorage.setItem(KEY, JSON.stringify(manifest)); } catch (e) {}
        window.location.reload();
      });
    }).catch(function () {});
  }
  if (document.readyState === 'complete') checkVersion();
  else window.addEventListener('load', checkVersion);
})();
