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
 * File nay KHONG nam trong precache cua SW (dang ky SW xong moi co SW).
 */
/* Đăng ký Service Worker cho chế độ offline (chỉ chạy trên secure context:
 * localhost / HTTPS). Trên điện thoại qua LAN IP trình duyệt không cho đăng ký
 * SW — lúc đó tầng dự phòng là cache HTTP (serve.py) + dữ liệu local
 * (assets/offline-data.js). Đăng ký sau khi trang tải xong để không chặn hiển thị. */
(function () {
  if (!('serviceWorker' in navigator) || !window.isSecureContext) return;
  window.addEventListener('load', function () {
    /* updateViaCache:'none' de trinh duyet luon kiem tra sw.js moi khi mo trang. */
    navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).catch(function () {});
  });
  /* SW mới kích hoạt (skipWaiting) thì tải lại 1 lần để dùng bản mới.
   * CHI tai lai khi trang DA CO SW cu dieu khien (cap nhat ban moi).
   * Lan dau dang ky SW: clients.claim() cung kich hoat controllerchange
   * (controller chuyen tu null -> SW moi) — luc do trang vua tai xong
   * tu mang, khong co ban cu nao can thay, tai lai chi xoa sach o nhap
   * user vua dien (vd form Dang nhap) ma khong duoc gi. Nen chi tai
   * lai khi luc nap script da co controller (tuc la dang cap nhat). */
  var reloaded = false;
  var hadController = false;
  try { hadController = !!navigator.serviceWorker.controller; } catch (e) {}
  navigator.serviceWorker.addEventListener('controllerchange', function () {
    if (reloaded || !hadController) return;
    /* Khong reload cat ngang sync dang chay (Chu tich bao 11:06
     * 15/12: deploy reload lam sync chua xong ma nguoi dung khong
     * biet). Hoan toi khi sync xong; marker resume trong sync-modal
     * la lop du phong neu reload van xay ra vi duong khac. */
    var syncing = false;
    try {
      syncing = !!(window.MarubatsuSyncModal && window.MarubatsuSyncModal.isSyncing
        && window.MarubatsuSyncModal.isSyncing());
    } catch (e) {}
    if (!syncing) { reloaded = true; window.location.reload(); return; }
    try {
      var pill = document.createElement('div');
      pill.setAttribute('role', 'status');
      pill.setAttribute('aria-live', 'polite');
      pill.textContent = 'Đã có bản mới — sẽ tải lại sau khi đồng bộ xong';
      pill.style.cssText = 'position:fixed;left:12px;bottom:12px;z-index:9999;' +
        'background:#172A47;color:#fff;padding:8px 12px;border-radius:999px;' +
        'font:600 13px sans-serif;max-width:92vw';
      document.body.appendChild(pill);
    } catch (e) {}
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
