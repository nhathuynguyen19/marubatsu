/* Marubatsu — Service Worker (che do offline).
 * Sinh boi tools/gen-sw.py — sua file goc o do, khong sua truc tiep file nay.
 * - Cai dat: chi precache SHELL_CRITICAL (vo + Hoc/Tra cuu + CSS/JS loi + icon)
 *   de activated/controller som; font/data/route phu (SHELL_DEFERRED) warm nen
 *   sau activate theo lo concurrency 5, loi tung muc khong lam hong install.
 * - Moi lan mo trang (navigation): lay /__manifest tu server (SHA-256 tung file),
 *   so voi ban manifest da luu; file nao doi thi tai lai (cache:'reload') truoc khi
 *   tra trang — de nguoi dung luon thay ban moi nhat, khong ket ban cu.
 *   Mat mang hoac server khong tra manifest thi bo qua buoc nay, dung cache nhu cu.
 * - /__manifest va /__version khong qua SW (di thang mang) de luon lay so tuoi.
 * - HTML/content-only: cache dai han marubatsu-html-long-v1 giu qua bump
 *   CACHE release. Reload/dieu huong kiem /__manifest dung mot lan (dedupe
 *   inflight toi khi xong that, khong race timeout), chi GET file HTML SHA
 *   doi/thieu that, roi tra ban long cache (0 GET HTML khi chua doi).
 *   Chuyen tab trong phien (content-only) cung kiem manifest truoc
 *   khi tra long cache (A124: tab cu khong giu content truoc deploy).
 *   File doi tai/put loi KHONG danh dau da dong bo trong manifest da luu,
 *   lan kiem sau retry dung file do. Dieu huong la (404/redirect cu): mang
 *   truoc sau khi kiem manifest, khong cache ban 404.
 *   Gioi han counts: fallback/meta trong HTML long cache co the cu neu
 *   counts DB doi ma SHA file chua doi; JS van ghi de counts dong qua
 *   /sync/version, crawler khong dung SW cache nen meta lay tuoi tu server.
 * - Bang chu cai (/kana, content-only/kana.html, kana-strokes.json):
 *   cache lau dai rieng marubatsu-kana-long-v1, khong xoa khi CACHE
 *   release doi, cache-first thuan khong fetch nen; HTML chi tai lai
 *   khi manifest SHA doi, net kana chi pull khi version
 *   written_characters doi (trang fetch kem ?v=<version>, SW bypass).
 *   Warm deferred bo qua muc kana da co trong cache lau dai (0 GET).
 * - content-only/*.html: kiem manifest truoc (dedupe inflight), roi
 *   cache-first tu long cache da cap nhat, khong fetch nen. Chi fetch
 *   HTML khi SHA doi/thieu hoac long cache + CACHE deu chua co.
 * - Tai san cung origin khac (CSS/JS/font/anh/JSON): tra cache truoc, cap nhat nen.
 * - API (khac origin, chi GET): tra cache truoc neu co, dong thoi cap nhat nen.
 *   Chi cache response 200. Du lieu API doi hiem (tu Kho) nen cach nay vua nhanh vua offline duoc.
 * - Chu y: Service Worker chi dang ky duoc tren secure context (localhost / HTTPS).
 *   Tren dien thoai qua LAN IP (http://192.168.1.61:3000) trinh duyet khong cho dang ky SW;
 *   luc do tang du phong la cache HTTP (serve.py) + du lieu local (assets/offline-data.js).
 */
var CACHE = 'marubatsu-__BUILD__';
var LONG_CACHE = 'marubatsu-kana-long-v1';
var HTML_LONG_CACHE = 'marubatsu-html-long-v1';
var KANA_LONG_PATHS = ['/kana', '/bang-chu-cai.html',
  '/content-only/kana.html', '/assets/data/kana-strokes.json'];
/* Route sach -> file HTML (khop ROUTES o app/frontend.py). HTML long cache
 * khoa theo route sach/content-only, manifest khoa theo ten file. */
var HTML_ROUTE_FILES = {
  '/': 'home.html', '/study': 'index.html', '/grammar': 'ngu-phap.html',
  '/foundations': 'kien-thuc-nen.html', '/lookup': 'tra-cuu.html',
  '/add-words': 'bo-sung-tu-vung.html', '/kana': 'bang-chu-cai.html',
  '/chatbot': 'chatbot.html', '/kanji': 'kanji.html',
  '/ranking': 'xep-hang.html', '/login': 'dang-nhap.html',
  '/register': 'dang-ky.html', '/forgot-password': 'quen-mat-khau.html',
  '/reset-password': 'dat-lai-mat-khau.html',
  '/verify-email': 'xac-minh-email.html', '/profile': 'ho-so.html',
  '/admin': 'quan-tri.html', '/privacy-policy': 'chinh-sach-bao-mat.html',
  '/terms-of-use': 'dieu-khoan-su-dung.html', '/gioi-thieu': 'gioi-thieu.html'
};
var HTML_FILE_ROUTES = { '404.html': '/404.html' };
Object.keys(HTML_ROUTE_FILES).forEach(function (route) {
  HTML_FILE_ROUTES[HTML_ROUTE_FILES[route]] = route;
});
var HTML_CONTENT_PATHS = ['home', 'study', 'grammar', 'foundations',
  'kanji', 'ranking', 'lookup', 'add-words', 'kana', 'chatbot', 'admin']
  .map(function (n) { return '/content-only/' + n + '.html'; });
var HTML_LONG_PATHS = Object.keys(HTML_ROUTE_FILES)
  .concat(['/404.html'], HTML_CONTENT_PATHS);

function htmlPathForRel(f) {
  if (HTML_FILE_ROUTES[f]) return HTML_FILE_ROUTES[f];
  if (f.indexOf('content-only/') === 0 && f.slice(-5) === '.html') {
    return '/' + f;
  }
  return null;
}
function isHtmlLongPath(path) {
  return HTML_LONG_PATHS.indexOf(path) !== -1;
}
function putHtmlLong(path, res) {
  if (KANA_LONG_PATHS.indexOf(path) !== -1) return Promise.resolve();
  return caches.open(HTML_LONG_CACHE).then(function (lc) {
    return lc.put(path, res);
  });
}
/* Tra HTML tu long cache; thieu thi lay ban CACHE release (chep sang long),
 * ca hai deu thieu moi fetch mang roi luu ca hai. Khong fetch nen. */
function serveHtmlLong(path, isNavigate) {
  return caches.open(HTML_LONG_CACHE).then(function (lc) {
    return lc.match(path).then(function (hit) {
      if (hit) return hit;
      return caches.match(path).then(function (shellHit) {
        if (shellHit) {
          lc.put(path, shellHit.clone()).catch(function () {});
          return shellHit;
        }
        return fetch(path).then(function (res) {
          if (res && res.status === 200) {
            var copy = res.clone();
            lc.put(path, copy).catch(function () {});
            caches.open(CACHE).then(function (c) {
              return c.put(path, res.clone());
            }).catch(function () {});
          }
          return res;
        }).catch(function (err) {
          if (!isNavigate) throw err;
          return caches.match('/').then(function (home) {
            if (home) return home;
            throw err;
          });
        });
      });
    });
  });
}
var SHELL_CRITICAL = [
    '/',
    '/study',
    '/lookup',
    'assets/app.632e735e70cb.css',
    'assets/fonts.b2eb9a0a6687.css',
    'assets/tab-shell.23d89831e907.js',
    'assets/offline-data.a5c6c7457020.js',
    'assets/layout.c4eea6972401.js',
    'assets/auth.341ba91d6833.js',
    'assets/sync-modal.54b49a6faf50.js',
    'assets/search.6e4edc983b38.js',
    'assets/speak.e8d84129ee9a.js',
    'assets/sw-register.93a276ba44a5.js',
    'assets/pull-refresh.d80be9ffa44c.js',
    'assets/chatbot.89c6e74b373b.js',
    'assets/img/icon-marubatsu-64.png',
    'assets/img/icon-marubatsu-128.png',
    'assets/img/apple-touch-icon.png',
    'favicon.ico',
    'content-only/home.html',
    'content-only/study.html',
    'content-only/lookup.html'
];
var SHELL_DEFERRED = [
    '/grammar',
    '/foundations',
    '/add-words',
    '/kana',
    '/chatbot',
    '/kanji',
    '/ranking',
    '/login',
    '/register',
    '/forgot-password',
    '/reset-password',
    '/verify-email',
    '/profile',
    '/admin',
    '/privacy-policy',
    '/terms-of-use',
    '/gioi-thieu',
    '/404.html',
    'content-only/grammar.html',
    'content-only/foundations.html',
    'content-only/kanji.html',
    'content-only/ranking.html',
    'content-only/add-words.html',
    'content-only/kana.html',
    'content-only/admin.html',
    'content-only/chatbot.html',
    'content-only/profile.html',
    'assets/img/icon-marubatsu-192.png',
    'assets/img/icon-marubatsu-512.png',
    'assets/img/icon-marubatsu-maskable-512.png',
    'assets/img/chatbot-mascot-idle.gif',
    'assets/img/chatbot-mascot-idle-front.png',
    'assets/img/chatbot-mascot-working.gif',
    'assets/img/chatbot-mascot-working-front.png',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.100.ebd0b58e4285.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.101.7f678d488342.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.102.cc20c986d54a.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.103.0fb1365f11f4.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.104.bf2d4809fe1a.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.105.35735498a219.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.106.835b976dad27.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.107.c41523b6bb43.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.108.9e288e859248.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.109.f5861b584d08.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.110.d264b7fb4eb8.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.111.add77686e506.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.112.1a41a1e026f0.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.113.030dfa6fc4f0.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.114.ce324843172a.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.115.5a2b7c813f01.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.116.30425125bb74.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.117.a4cb052e82a4.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.118.df20f01d9fa1.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.119.2c0a698f3f84.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.36.bbd7bab88d38.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.48.d7b4a8e4ea53.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.54.e3989740a877.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.61.0d41d2c75761.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.64.e2d4027723fa.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.65.eab9d56485fc.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.66.6b9b03a5f1c7.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.67.0deff73ff4c2.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.69.060df0b3ff95.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.70.4357f1ced5e8.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.72.0b183634ac33.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.73.7eb20e03471b.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.74.5d7d5d550296.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.75.886a9fe77b90.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.76.c676893087a2.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.77.0576573ee39b.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.78.7bbb9124201e.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.79.e92af94fb516.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.80.b1e3bcfae9db.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.81.9e6b8f448697.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.82.38bdce46b9ca.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.83.9d07de3c886a.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.84.34f9bb151947.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.85.9555ca3c3e95.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.86.0e6e03d20727.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.87.b95cee9ae535.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.88.031476ff358d.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.89.49ce40b325dc.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.90.98e1708d126e.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.91.e1fd8dda3c24.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.92.f8c808a6d9f7.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.93.814636ff75c8.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.94.b4cdf0203390.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.95.a5d77d839af3.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.96.ccf139ce62b0.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.97.bf6a8fd77c92.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.98.606cdec94b2e.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.99.6e7ef59f4b5e.woff2',
    'assets/fonts/6NUu8FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0K7iN7hzFUPJH58nib14c0qv86Rg.6b1ce1f5a057.woff2',
    'assets/fonts/6NUu8FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0K7iN7hzFUPJH58nib14c1qv86Rg.38f2042b0d77.woff2',
    'assets/fonts/6NUu8FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0K7iN7hzFUPJH58nib14c7qv8.090d1f0686f4.woff2',
    'assets/fonts/6NUu8FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0K7iN7iQcIfJD58njt0oc0qv86Rg.375667e264e4.woff2',
    'assets/fonts/6NUu8FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0K7iN7iQcIfJD58njt0oc1qv86Rg.2903fe0f4197.woff2',
    'assets/fonts/6NUu8FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0K7iN7iQcIfJD58njt0oc7qv8.228596f65d35.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HSMIG81Rb0.a193dd87699b.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HSMIG86Rb0bcw.4f58af2d1c3e.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HSMIG87Rb0bcw.33d57e5bd840.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HTEJm81Rb0.b621f77d35f7.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HTEJm86Rb0bcw.86341610cbe9.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HTEJm87Rb0bcw.947d592eb767.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HToIW81Rb0.9503dec2a7c5.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HToIW86Rb0bcw.97658c6f9a38.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HToIW87Rb0bcw.20cc75daeaaa.woff2',
    'assets/fonts/QdVPSTAyLFyeg_IDWvOJmVES_Hw3BXo.03d1b589cff1.woff2',
    'assets/fonts/QdVPSTAyLFyeg_IDWvOJmVES_Hw4BXoKZA.dc085e2fba34.woff2',
    'assets/fonts/QdVPSTAyLFyeg_IDWvOJmVES_Hw5BXoKZA.f7a2811e471c.woff2',
    'assets/fonts/klee-one-600-0.aca0c933e329.woff2',
    'assets/fonts/klee-one-600-1120.1d814332cc2a.woff2',
    'assets/fonts/klee-one-600-1280.3293a88b72e9.woff2',
    'assets/fonts/klee-one-600-1440.6513f82e6538.woff2',
    'assets/fonts/klee-one-600-160.9d427367cad6.woff2',
    'assets/fonts/klee-one-600-320.a4c1d561b4be.woff2',
    'assets/fonts/klee-one-600-480.7edd2393c38b.woff2',
    'assets/fonts/klee-one-600-640.221c2aa8c59d.woff2',
    'assets/fonts/klee-one-600-800.0b6880d1ac5c.woff2',
    'assets/fonts/klee-one-600-960.1dfdf617ba92.woff2',
    'assets/fonts/klee-one-600-kana.fb65ca5f1353.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.100.3270c4aa7e4e.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.101.88d8a02807ff.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.102.6e345e92f1ef.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.103.08978af5980a.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.104.a3e5706558b5.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.105.daeeb043fc8b.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.106.ffa22cfe8c8f.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.107.e74e58b60df7.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.108.30ec7497aea4.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.109.c9ec91f5659c.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.110.2cb5d8c7d8af.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.111.59551a83ca79.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.112.482789aebb0a.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.113.9394201bd000.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.114.2fc2eba5219e.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.115.17d22b115671.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.116.96d4a9675892.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.117.7d175068e18d.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.118.f1622072fa1d.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.119.7b3cfeb84f9e.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.36.1154ebdf47a7.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.48.83d1396b7ebb.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.54.9817c18c60cc.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.61.4862012bb7a7.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.64.72c9a1729b3a.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.65.3a0a7d1613fa.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.66.ad1c1ed0dcaa.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.67.01f684204ec9.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.69.b52f7c9382c0.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.70.2e5e18f29a0d.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.72.14c84f967a1d.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.73.f33b002a80a0.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.74.0fd4771f7afa.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.75.ce5a5fcb6c3e.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.76.eb6e8c76d2e5.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.77.46eb0e901bba.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.78.251b94f0f100.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.79.116434f40312.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.80.862164cabf5e.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.81.2142a7e4e4c0.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.82.64aec4e02643.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.83.213a3159a79b.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.84.e25a4273b3d5.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.85.f0a6551636b7.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.86.9c7a71f13abd.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.87.c400fc0ee6a1.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.88.43882fa981ed.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.89.e6b6ead078de.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.90.2ee94a3af27c.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.91.bd9e708d08e7.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.92.d2fadebbc2b6.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.93.bd64a69c9a60.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.94.5e0d8faa2e5a.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.95.476fff468895.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.96.3001276e19c3.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.97.a459f1e2ad8e.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.98.1f51404a1209.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.99.e53867f9c9d2.woff2',
    'assets/data/kana-strokes.json',
    'assets/data/offline-a1-1.json'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(HTML_LONG_CACHE).then(function (lc) {
      /* Chuyen HTML + manifest da luu tu cache release cu sang long cache
       * (neu long chua co) truoc khi activate xoa cache cu: ban chua doi
       * khong phai tai lai, SHA da dong bo khong mat. */
      var copies = HTML_LONG_PATHS.filter(function (path) {
        return KANA_LONG_PATHS.indexOf(path) === -1;
      }).map(function (path) {
        return lc.match(path).then(function (hit) {
          if (hit) return null;
          return caches.match(path).then(function (old) {
            return old ? lc.put(path, old) : null;
          });
        }).catch(function () {});
      });
      copies.push(lc.match('__manifest').then(function (hit) {
        if (hit) return null;
        return caches.match('__manifest').then(function (old) {
          return old ? lc.put('__manifest', old) : null;
        });
      }).catch(function () {}));
      return Promise.all(copies).then(function () { return lc; });
    }).then(function (lc) {
      var fetchedFreshHtml = {};
      return caches.open(CACHE).then(function (c) {
        // Tung muc rieng le (allSettled): thieu/hong 1 file shell khong
        // lam hong ca install nhu addAll atomic — trang van co vo offline.
        // HTML da co trong long cache thi bo qua (0 GET), chua co thi tai
        // vao CACHE roi chep sang long cache.
        return Promise.allSettled(SHELL_CRITICAL.map(function (u) {
          var path = u.charAt(0) === '/' ? u : '/' + u;
          if (!isHtmlLongPath(path) ||
              KANA_LONG_PATHS.indexOf(path) !== -1) return c.add(u);
          return lc.match(path).then(function (hit) {
            if (hit) return null;
            return c.add(u).then(function () {
              fetchedFreshHtml[path] = true;
              return c.match(u).then(function (fresh) {
                return fresh ? lc.put(path, fresh) : null;
              });
            });
          });
        })).then(function () {
          /* Gieo manifest da luu: asset + HTML critical vua precache tuoi
           * ghi SHA moi; HTML khac giu SHA cu (neu co) de checkManifest
           * lan reload sau chi tai dung file doi/thieu, khong tai lai
           * toan bo. Manifest loi/mat mang thi giu ban cu da chep. */
          return fetch('/__manifest', { cache: 'no-store' }).then(function (r) {
            return r.ok ? r.json() : null;
          }).catch(function () { return null; }).then(function (manifest) {
            if (!manifest || !manifest.files) return null;
            return lc.match('__manifest').then(function (storedRes) {
              return storedRes
                ? storedRes.json().catch(function () { return null; })
                : null;
            }).then(function (stored) {
              var files = {};
              var oldFiles = stored && stored.files ? stored.files : {};
              Object.keys(manifest.files).forEach(function (f) {
                var path = htmlPathForRel(f);
                /* Chi HTML tai tuoi that luc install moi ghi SHA moi;
                 * HTML bo qua vi da co long cache giu SHA cu de
                 * checkManifest tai dung file doi o reload sau. */
                var shellFresh = path && fetchedFreshHtml[path];
                if ((!path && f !== 'assets/data/kana-strokes.json') ||
                    shellFresh) {
                  files[f] = manifest.files[f];
                } else if (oldFiles[f]) {
                  files[f] = oldFiles[f];
                }
              });
              return lc.put('__manifest', new Response(JSON.stringify({
                version: (stored && stored.version) || '',
                files: files
              })));
            });
          });
        });
      });
    }).then(function () {
      // Chep san Bang chu cai vao cache lau dai (khong GET them: lay tu
      // ban precache vua tai) de cac release sau khong tai lai khi chua doi.
      return Promise.all([caches.open(CACHE), caches.open(LONG_CACHE)])
        .then(function (pair) {
          return Promise.all(KANA_LONG_PATHS.map(function (path) {
            return pair[0].match(path).then(function (hit) {
              return hit ? pair[1].put(path, hit) : null;
            });
          }));
        });
    }).then(function () { return self.skipWaiting(); })
  );
});

// Warm SHELL_DEFERRED sau activate: theo lo concurrency 5, bo qua muc da
// co trong cache (vd font da tai runtime), loi tung muc thi bo qua de lan
// mo sau warm tiep. Khong chan controller: claim truoc, warm sau.
// Muc Bang chu cai warm xong chep sang cache lau dai rieng.
function warmDeferred() {
  return caches.open(CACHE).then(function (c) {
    var queue = SHELL_CRITICAL.concat(SHELL_DEFERRED);
    function worker() {
      var u = queue.shift();
      if (!u) return Promise.resolve();
      var path = u.charAt(0) === '/' ? u : '/' + u;
      var isKanaLong = KANA_LONG_PATHS.indexOf(path) !== -1;
      var check = isKanaLong
        ? caches.open(LONG_CACHE).then(function (lc) { return lc.match(path); })
        : (isHtmlLongPath(path)
          ? caches.open(HTML_LONG_CACHE).then(function (lc) {
              return lc.match(path).then(function (hit) {
                return hit || c.match(u);
              });
            })
          : c.match(u));
      return check.then(function (hit) {
        if (hit) return null;
        return c.add(u).then(function () {
          if (!isKanaLong && !isHtmlLongPath(path)) return null;
          return c.match(u).then(function (fresh) {
            if (!fresh) return null;
            var target = isKanaLong ? LONG_CACHE : HTML_LONG_CACHE;
            return caches.open(target).then(function (lc) {
              return lc.put(path, fresh);
            });
          });
        });
      }).catch(function () {}).then(worker);
    }
    var workers = [];
    for (var i = 0; i < 5; i++) workers.push(worker());
    return Promise.all(workers);
  }).catch(function () {});
}

// Lan mo sau / khi co mang lai: warm tiep muc con thieu (deferred loi
// luc mat mang khong ket mai toi ban SW sau). sw-register gui message
// nay khi trang tai xong va khi su kien online.
self.addEventListener('message', function (event) {
  if (event.data && event.data.type === 'marubatsu-warm-offline') {
    event.waitUntil(warmDeferred());
  }
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return k !== CACHE && k !== LONG_CACHE && k !== HTML_LONG_CACHE; })
        .map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
      .then(function () { return warmDeferred(); })
  );
});

function isApi(url) {
  return url.origin !== self.location.origin;
}

// So sanh SHA: lay manifest moi tu server, doi tung file voi ban da luu
// trong HTML long cache. Chi file HTML (route/content-only) + net kana
// SHA doi/thieu that moi tai lai (cache:'reload', concurrency 5) va cap
// nhat CACHE + long cache; asset ten-hash/SWR/precache tu cap nhat nen
// khong tai o day. File tai/put loi KHONG danh dau da dong bo: manifest
// da luu chi ghi SHA moi cho file thanh cong, file loi giu SHA cu (hoac
// chua co) de lan kiem sau retry dung file do. Mat mang/server khong co
// manifest thi bo qua, dung long cache nhu cu.
/* Kiem tra manifest dang chay (neu co): nhieu tab/dieu huong dong thoi
 * dung chung 1 promise; inflight chi xoa khi work xong that (khong race
 * timeout 3s lam mat dedupe va phuc vu truoc khi file doi cap nhat). */
var checkManifestInflight = null;
function checkManifest() {
  if (checkManifestInflight) return checkManifestInflight;
  var work = fetch('/__manifest', { cache: 'no-store' }).then(function (res) {
    if (!res.ok) return false;
    return res.json();
  }).then(function (manifest) {
    if (!manifest || !manifest.files) return false;
    return Promise.all([caches.open(CACHE), caches.open(HTML_LONG_CACHE)])
      .then(function (opened) {
        var c = opened[0];
        var lc = opened[1];
        return lc.match('__manifest').then(function (storedRes) {
          if (storedRes) return storedRes;
          return caches.match('__manifest');
        }).then(function (storedRes) {
          return storedRes
            ? storedRes.json().catch(function () { return null; })
            : null;
        }).then(function (stored) {
          var oldFiles = stored && stored.files ? stored.files : {};
          var nextFiles = {};
          Object.keys(oldFiles).forEach(function (f) {
            nextFiles[f] = oldFiles[f];
          });
          var removed = Object.keys(oldFiles).filter(function (f) {
            return !Object.prototype.hasOwnProperty.call(manifest.files, f);
          });
          /* Asset khong phai HTML/net kana: danh dau dong bo theo SHA moi
           * ma khong tai o day (ten file co hash, SWR, precache/warm lo). */
          Object.keys(manifest.files).forEach(function (f) {
            if (!htmlPathForRel(f) &&
                f !== 'assets/data/kana-strokes.json') {
              nextFiles[f] = manifest.files[f];
            }
          });
          /* Chi tai khi SHA cu ton tai va khac SHA moi. SHA cu vang ma
           * ban long cache da co (precache/warm vua tai tuoi luc cai SW,
           * hoac ban chep tu cache cu kem manifest cu da chep theo) thi
           * coi da dong bo, khong tai lai toan bo HTML o reload dau. */
          var toFetch = Object.keys(manifest.files).filter(function (f) {
            var path = htmlPathForRel(f);
            if (!path && f !== 'assets/data/kana-strokes.json') return false;
            return !!oldFiles[f] && oldFiles[f] !== manifest.files[f];
          });
          /* HTML SHA chua doi nhung long cache thieu (warm chua xong/bi
           * xoa): co ban CACHE thi chep sang long (0 GET), ca hai thieu
           * moi tai dung file thieu. */
          var presence = Object.keys(manifest.files).filter(function (f) {
            var path = htmlPathForRel(f);
            return path && KANA_LONG_PATHS.indexOf(path) === -1 &&
              (!oldFiles[f] || oldFiles[f] === manifest.files[f]);
          }).map(function (f) {
            var path = htmlPathForRel(f);
            return lc.match(path).then(function (hit) {
              if (hit) return null;
              return caches.match(path).then(function (shellHit) {
                if (shellHit) return lc.put(path, shellHit);
                toFetch.push(f);
                return null;
              });
            }).catch(function () {});
          });
          return Promise.all(presence).then(function () {
            /* HTML da co ban long cache va khong nam trong toFetch thi
             * danh dau dong bo SHA moi (tru file se tai o duoi, chi ghi
             * khi fetch+put thanh cong). */
            Object.keys(manifest.files).forEach(function (f) {
              if (htmlPathForRel(f) && toFetch.indexOf(f) === -1) {
                nextFiles[f] = manifest.files[f];
              }
            });
            var queue = toFetch.slice();
            function fetchWorker() {
              var f = queue.shift();
              if (!f) return Promise.resolve();
              var path = htmlPathForRel(f) || ('/' + f);
              return fetch(path, { cache: 'reload' }).then(function (r) {
                if (!r || r.status !== 200) {
                  throw new Error('manifest fetch ' + r.status);
                }
                var puts = [c.put(path, r.clone())];
                if (KANA_LONG_PATHS.indexOf(path) !== -1) {
                  puts.push(caches.open(LONG_CACHE).then(function (kc) {
                    return kc.put(path, r);
                  }));
                } else {
                  puts.push(lc.put(path, r));
                }
                return Promise.all(puts);
              }).then(function () {
                /* Chi khi fetch + put thanh cong moi danh dau dong bo. */
                nextFiles[f] = manifest.files[f];
              }).catch(function () {
                /* Giu SHA cu/chua co trong nextFiles: lan kiem sau retry. */
              }).then(fetchWorker);
            }
            var workers = [];
            for (var i = 0; i < 5; i++) workers.push(fetchWorker());
            var removals = removed.map(function (f) {
              var path = htmlPathForRel(f) || f;
              var dels = [c.delete(path)];
              if (KANA_LONG_PATHS.indexOf(path) !== -1) {
                dels.push(caches.open(LONG_CACHE).then(function (kc) {
                  return kc.delete(path);
                }));
              } else if (htmlPathForRel(f)) {
                dels.push(lc.delete(path));
              }
              return Promise.all(dels).then(function () {
                delete nextFiles[f];
              }).catch(function () {});
            });
            return Promise.all(workers.concat(removals)).then(function () {
              var allSynced = Object.keys(manifest.files).every(
                function (f) { return nextFiles[f] === manifest.files[f]; });
              var toStore = {
                version: allSynced ? manifest.version
                  : ((stored && stored.version) || ''),
                files: nextFiles
              };
              return lc.put('__manifest',
                new Response(JSON.stringify(toStore)));
            }).then(function () {
              return toFetch.length > 0 || removed.length > 0;
            });
          });
        });
      });
  }).catch(function () { return false; });
  checkManifestInflight = work.then(function (r) {
    checkManifestInflight = null;
    return r;
  }, function () {
    checkManifestInflight = null;
    return false;
  });
  return checkManifestInflight;
}

self.addEventListener('fetch', function (event) {
  var req = event.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);

  // Manifest + version luon di thang mang (khong qua cache cua SW).
  if (url.pathname === '/__manifest' || url.pathname === '/__version' ||
      url.pathname === '/manifest.webmanifest') return;

  // API xac thuc: KHONG cache (trang thai theo tai khoan — role, xac minh,
  // danh sach admin thay doi theo DB; tra ban cu gay sai quyen). De trinh
  // duyet di thang mang. Chi ap dung GET; POST von da di thang mang.
  if (url.pathname.indexOf('/auth/') === 0) return;
  // Du lieu theo tai khoan / kho quan tri: bypass, khong cache SW.
  if (url.pathname.indexOf('/custom-words') === 0 ||
      url.pathname.indexOf('/feedback') === 0 ||
      url.pathname.indexOf('/admin/') === 0 ||
      url.pathname.indexOf('/study/') === 0 ||
      url.pathname.indexOf('/ranking/data') === 0) return;
  // URL chua token (xac minh email / dat lai mat khau): KHONG cache,
  // khong de token nam trong Cache API.
  if (url.searchParams.has('token') || url.searchParams.has('access_token') ||
      url.searchParams.has('refresh_token')) return;

  // Dong bo + delta (module cache MarubatsuCache, Việc 14): KHONG cache.
  // - /sync/*: du lieu THEO TAI KHOAN (progress, custom words, study
  //   states) nhung khoa cache cua SW chi theo URL, khong theo token —
  //   profile chung co the tra nham du lieu user khac (A dang nhap ->
  //   dang xuat -> B dang nhap cung profile, Tra cuu co the hien
  //   progress cua A). Bypass toan bo /sync/* (tu dong bao ca
  //   /sync/version + /sync/delta — version check KHONG BAO GIO duoc
  //   tra ban cu, neu khong client ket luan sai "khong co gi doi" va
  //   xai cache cu mai).
  // - /catalog/delta: du lieu Kho la cong khai (khong ro du lieu) nhung
  //   delta cho since=X da cache co the THIEU thay doi moi commit sau
  //   lan fetch dau; client merge delta thieu roi luu version moi thi
  //   MAT thay doi ma khong tu sua duoc (delta chinh la co che sua).
  //   `cache: 'no-store'` o phia fetch khong ngan duoc SW tra ban cache
  //   tu Cache API — nen SW PHAI bypass /catalog/delta tuong minh.
  //   /catalog/full thi GIU SW cache (cu o do tu sua duoc qua version
  //   check — /sync/version da bypass).
  if (url.pathname.indexOf('/sync/') === 0) return;
  // Google TTS (translate_tts): audio ngoai origin, bypass de tranh
  // SWR cache audio + Range request (Tinh chinh UI - Yuki de xuat).
  if (url.hostname === 'translate.google.com' ||
      url.pathname.indexOf('translate_tts') !== -1) return;
  if (url.pathname === '/catalog/delta') return;

  // Bang chu cai: cache lau dai, cache-first thuan, khong fetch nen.
  // ?v=<version> la duong pull net khi version written_characters doi
  // (trang tu luu IndexedDB) — bypass SW + no-store phia trang.
  if (url.origin === self.location.origin &&
      KANA_LONG_PATHS.indexOf(url.pathname) !== -1) {
    if (url.searchParams.has('v')) return;
    var kanaPath = url.pathname;
    var serveKanaLong = function () {
      return caches.open(LONG_CACHE).then(function (lc) {
        return lc.match(kanaPath).then(function (hit) {
          if (hit) return hit;
          return caches.match(kanaPath).then(function (shellHit) {
            if (shellHit) {
              lc.put(kanaPath, shellHit.clone());
              return shellHit;
            }
            return fetch(req).then(function (res) {
              if (res && res.status === 200) lc.put(kanaPath, res.clone());
              return res;
            });
          });
        });
      });
    };
    if (req.mode === 'navigate') {
      // HTML chi tai lai khi manifest SHA doi (checkManifest cap nhat
      // cache lau dai); chua doi thi tra cache, 0 GET HTML.
      event.respondWith(checkManifest().then(serveKanaLong).catch(serveKanaLong));
    } else {
      event.respondWith(serveKanaLong());
    }
    return;
  }

  // HTML route sach + content-only: long cache cache-first.
  // Reload/dieu huong va fetch content-only khi chuyen tab deu kiem
  // /__manifest truoc khi tra (dedupe inflight; chi GET file SHA
  // doi/thieu trong checkManifest, chua doi thi 0 GET HTML).
  // A124: truoc day content-only doc thang long cache khong kiem,
  // tab mo tu truoc deploy giu content cu (nut huong dan chet).
  if (url.origin === self.location.origin &&
      isHtmlLongPath(url.pathname)) {
    var htmlPath = url.pathname;
    if (req.mode === 'navigate') {
      event.respondWith(checkManifest().then(function () {
        return serveHtmlLong(htmlPath, true);
      }));
    } else if (url.pathname.indexOf('/content-only/') === 0) {
      event.respondWith(checkManifest().then(function () {
        return serveHtmlLong(htmlPath, false);
      }));
    } else {
      event.respondWith(serveHtmlLong(htmlPath, false));
    }
    return;
  }

  // Dieu huong la (route cu redirect, unknown 404): kiem manifest mot
  // lan, roi mang truoc; chi cache ban 200, khong cache 404/redirect
  // vao long cache. Mat mang thi lay cache, khong co thi ve trang Hoc.
  if (req.mode === 'navigate') {
    event.respondWith(
      checkManifest().then(function () {
        return fetch(req).then(function (res) {
          if (res && res.status === 200) {
            var copy = res.clone();
            caches.open(CACHE).then(function (c) { c.put(req, copy); });
          }
          return res;
        }).catch(function () {
          return caches.match(req).then(function (hit) {
            return hit || caches.match('/');
          });
        });
      })
    );
    return;
  }

  // content-only con lai (profile): cache-first THUAN, khong fetch nen.
  // Prefetch tab-shell (ranking/lookup) va go() khi bam tab deu qua day:
  // da co trong precache thi tra ngay, TUYET DOI khong fetch nen lay lai
  // ban chua doi. Ban moi: checkManifest khi dieu huong tai file doi +
  // bump CACHE moi release cai SW moi. Chi fetch khi cache chua co
  // (lan dau SW chua precache xong / file moi), roi luu vao cache.
  if (url.origin === self.location.origin &&
      url.pathname.indexOf('/content-only/') === 0 &&
      url.pathname.slice(-5) === '.html') {
    event.respondWith(
      caches.match(req).then(function (hit) {
        if (hit) return hit;
        return fetch(req).then(function (res) {
          if (res && res.status === 200) {
            var copy = res.clone();
            caches.open(CACHE).then(function (c) { c.put(req, copy); });
          }
          return res;
        });
      })
    );
    return;
  }

  // API: tra cache truoc neu co, dong thoi cap nhat nen (stale-while-revalidate).
  // Mat mang + cache trong: tra file du phong (assets/data/offline-a1-1.json)
  // theo dung duong dan API ma trang da goi.
  if (isApi(url)) {
    event.respondWith(
      caches.match(req).then(function (hit) {
        var net = fetch(req).then(function (res) {
          if (res && res.status === 200) {
            var copy = res.clone();
            caches.open(CACHE).then(function (c) { c.put(req, copy); });
          }
          return res;
        }).catch(function () {
          if (hit) return hit;
          return caches.match('assets/data/offline-a1-1.json').then(function (snapRes) {
            if (!snapRes) return hit;
            return snapRes.clone().json().then(function (snap) {
              var path = url.pathname + url.search;
              if (snap && snap.byPath && Object.prototype.hasOwnProperty.call(snap.byPath, path)) {
                return new Response(JSON.stringify(snap.byPath[path]), {
                  headers: { 'Content-Type': 'application/json' }
                });
              }
              return hit;
            }).catch(function () { return hit; });
          });
        });
        return hit || net;
      })
    );
    return;
  }

  // Tai san cung origin: tra cache truoc, cap nhat nen.
  event.respondWith(
    caches.match(req).then(function (hit) {
      var net = fetch(req).then(function (res) {
        if (res && res.status === 200) {
          var copy = res.clone();
          caches.open(CACHE).then(function (c) { c.put(req, copy); });
        }
        return res;
      }).catch(function () { return hit; });
      return hit || net;
    })
  );
});
