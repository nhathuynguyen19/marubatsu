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
  /* SW mới kích hoạt (skipWaiting) thì tải lại 1 lần để dùng bản mới. */
  var reloaded = false;
  navigator.serviceWorker.addEventListener('controllerchange', function () {
    if (!reloaded) { reloaded = true; window.location.reload(); }
  });
})();

/* Kiem tra phien ban khi KHONG co Service Worker (vd dien thoai qua LAN IP,
 * trinh duyet khong cho dang ky SW o origin http — luc do SW khong lo duoc).
 * Moi lan tai trang: lay /__manifest tu server (SHA-256 tung file), so voi ban
 * manifest da luu o localStorage; file nao doi hash thi tai lai bang
 * cache:'reload' (cap nhat HTTP cache) roi tai lai trang 1 lan de hien ban moi.
 * Mat mang / server khong co manifest thi bo qua, dung ban da cache nhu cu.
 * Neu co SW (secure context) thi SW tu kiem tra, khoi nay khong chay. */
(function () {
  if (('serviceWorker' in navigator) && window.isSecureContext) return;
  var KEY = 'marubatsu-manifest';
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
