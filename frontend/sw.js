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
 * - Dieu huong (mo trang): mang truoc, mat mang thi lay ban trong cache.
 * - Bang chu cai (/kana, content-only/kana.html, kana-strokes.json):
 *   cache lau dai rieng marubatsu-kana-long-v1, khong xoa khi CACHE
 *   release doi, cache-first thuan khong fetch nen; HTML chi tai lai
 *   khi manifest SHA doi, net kana chi pull khi version
 *   written_characters doi (trang fetch kem ?v=<version>, SW bypass).
 *   Warm deferred bo qua muc kana da co trong cache lau dai (0 GET).
 * - content-only/*.html: cache-first THUAN, khong fetch nen (Chu tich chot
 *   13/12: chua doi thi khong lay lai; ban moi do checkManifest khi dieu
 *   huong tai dung file SHA doi + CACHE tu dong theo build lo). Chi fetch
 *   khi cache chua co.
 * - Tai san cung origin khac (CSS/JS/font/anh/JSON): tra cache truoc, cap nhat nen.
 * - API (khac origin, chi GET): tra cache truoc neu co, dong thoi cap nhat nen.
 *   Chi cache response 200. Du lieu API doi hiem (tu Kho) nen cach nay vua nhanh vua offline duoc.
 * - Chu y: Service Worker chi dang ky duoc tren secure context (localhost / HTTPS).
 *   Tren dien thoai qua LAN IP (http://192.168.1.61:3000) trinh duyet khong cho dang ky SW;
 *   luc do tang du phong la cache HTTP (serve.py) + du lieu local (assets/offline-data.js).
 */
var CACHE = 'marubatsu-__BUILD__';
var LONG_CACHE = 'marubatsu-kana-long-v1';
var KANA_LONG_PATHS = ['/kana', '/bang-chu-cai.html',
  '/content-only/kana.html', '/assets/data/kana-strokes.json'];
var SHELL_CRITICAL = [
    '/',
    '/study',
    '/lookup',
    'assets/app.2c3bd1b3a31e.css',
    'assets/fonts.ea87b5a9a9a8.css',
    'assets/tab-shell.7882f0298b69.js',
    'assets/offline-data.c418e4e4d5cf.js',
    'assets/layout.b3e7add4f30c.js',
    'assets/auth.8293d095475a.js',
    'assets/sync-modal.09000f698db4.js',
    'assets/search.3a690858a5c7.js',
    'assets/speak.e8d84129ee9a.js',
    'assets/sw-register.016b3b23e19d.js',
    'assets/chatbot.ed75a12bf0f8.js',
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
    '/login',
    '/register',
    '/forgot-password',
    '/reset-password',
    '/profile',
    '/admin',
    'content-only/grammar.html',
    'content-only/foundations.html',
    'content-only/kanji.html',
    'content-only/ranking.html',
    'content-only/add-words.html',
    'content-only/kana.html',
    'content-only/chatbot.html',
    'content-only/admin.html',
    'assets/data/kana-strokes.json',
    'assets/data/offline-a1-1.json',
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
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.99.e53867f9c9d2.woff2'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (c) {
      // Tung muc rieng le (allSettled): thieu/hong 1 file critical khong
      // lam hong ca install nhu addAll atomic — trang van co vo offline.
      return Promise.allSettled(SHELL_CRITICAL.map(function (u) {
        return c.add(u);
      })).then(function () {
        // Luu manifest hien tai de lan mo trang sau so sanh SHA.
        return fetch('/__manifest', { cache: 'no-store' }).then(function (r) {
          return r.ok ? r.json() : { version: '', files: {} };
        }).catch(function () { return { version: '', files: {} }; }).then(function (m) {
          return c.put('__manifest', new Response(JSON.stringify(m)));
        });
      });
    }).then(function () { return self.skipWaiting(); })
  );
});

// Warm SHELL_DEFERRED sau activate: theo lo concurrency 5, bo qua muc da
// co trong cache (vd font da tai runtime), loi tung muc thi bo qua de lan
// mo sau warm tiep. Khong chan controller: claim truoc, warm sau.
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
        : c.match(u);
      return check.then(function (hit) {
        if (hit) return null;
        return c.add(u).then(function () {
          if (!isKanaLong) return null;
          return c.match(u).then(function (fresh) {
            if (!fresh) return null;
            return caches.open(LONG_CACHE).then(function (lc) {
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
      return Promise.all(keys.filter(function (k) { return k !== CACHE && k !== LONG_CACHE; })
        .map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
      .then(function () { return warmDeferred(); })
  );
});

function isApi(url) {
  return url.origin !== self.location.origin;
}

// So sanh SHA: lay manifest moi tu server, doi tung file voi ban da luu.
// File nao doi hash thi tai lai (bo qua HTTP cache) va cap nhat cache + manifest.
// Tra true neu co file doi (trang se duoc tra ban moi o buoc sau).
// Mat mang / het 3s / server khong co manifest thi tra false (dung cache nhu cu).
/* Kiem tra manifest dang chay (neu co): 6 tab mo cung luc (tai lieu chinh +
 * 5 iframe an) se goi checkManifest() gan nhu dong thoi — dung chung 1
 * promise dang chay thay vi goi /__manifest 6 lan. */
var checkManifestInflight = null;
function checkManifest() {
  if (checkManifestInflight) return checkManifestInflight;
  var done = false;
  var timeout = new Promise(function (resolve) {
    setTimeout(function () { if (!done) { done = true; resolve(false); } }, 3000);
  });
  var work = fetch('/__manifest', { cache: 'no-store' }).then(function (res) {
    if (!res.ok) return false;
    return res.json();
  }).then(function (manifest) {
    if (!manifest || !manifest.files) return false;
    return caches.open(CACHE).then(function (c) {
      return c.match('__manifest').then(function (storedRes) {
        return storedRes ? storedRes.json().catch(function () { return null; }) : null;
      }).then(function (stored) {
        var oldFiles = stored ? stored.files : {};
        var changed = Object.keys(manifest.files).filter(function (f) {
          return oldFiles[f] !== manifest.files[f];
        });
        var removed = Object.keys(oldFiles).filter(function (f) {
          return !Object.prototype.hasOwnProperty.call(manifest.files, f);
        });
        var jobs = changed.map(function (f) {
          return fetch(f, { cache: 'reload' }).then(function (r) {
            /* Luu theo URL cuoi cung sau redirect (vd 'tra-cuu.html' -> '/lookup')
             * de khoa cache luon la route sach va khong lech URL phan hoi. */
            if (r && r.status === 200) {
              var path = new URL(r.url).pathname;
              var jobs2 = [c.put(path, r.clone())];
              if (KANA_LONG_PATHS.indexOf(path) !== -1) {
                jobs2.push(caches.open(LONG_CACHE).then(function (lc) {
                  return lc.put(path, r);
                }));
              }
              return Promise.all(jobs2);
            }
          }).catch(function () {});
        });
        removed.forEach(function (f) {
          jobs.push(c.delete(f));
          if (KANA_LONG_PATHS.indexOf(f) !== -1) {
            jobs.push(caches.open(LONG_CACHE).then(function (lc) {
              return lc.delete(f);
            }));
          }
        });
        return Promise.all(jobs).then(function () {
          return c.put('__manifest', new Response(JSON.stringify(manifest)));
        }).then(function () { return changed.length > 0 || removed.length > 0; });
      });
    });
  }).catch(function () { return false; });
  checkManifestInflight = Promise.race([work, timeout]).then(function (r) {
    checkManifestInflight = null;
    return r;
  });
  return checkManifestInflight;
}

self.addEventListener('fetch', function (event) {
  var req = event.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);

  // Manifest + version luon di thang mang (khong qua cache cua SW).
  if (url.pathname === '/__manifest' || url.pathname === '/__version') return;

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
      event.respondWith(checkManifest().then(serveKanaLong).catch(serveKanaLong));
    } else {
      event.respondWith(serveKanaLong());
    }
    return;
  }

  // Dieu huong: kiem tra SHA truoc, roi mang truoc, mat mang lay cache,
  // khong co thi ve trang Hoc.
  if (req.mode === 'navigate') {
    event.respondWith(
      checkManifest().then(function () {
        return fetch(req).then(function (res) {
          var copy = res.clone();
          caches.open(CACHE).then(function (c) { c.put(req, copy); });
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

  // content-only/*.html: cache-first THUAN (Chu tich chot 13/12).
  // Prefetch tab-shell (ranking/lookup) va go() khi bam tab deu qua day:
  // da co trong precache thi tra ngay, TUYET DOI khong fetch nen lay lai
  // ban chua doi. Ban moi: reload dieu huong kiem /__manifest mot lan,
  // checkManifest chi tai dung file SHA doi; CACHE tu dong theo build
  // cai SW moi moi release. Chi fetch khi cache chua co (lan dau SW
  // chua precache xong / file moi), roi luu vao cache.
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
