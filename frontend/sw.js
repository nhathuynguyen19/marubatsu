/* Marubatsu — Service Worker (che do offline).
 * Sinh boi tools/gen-sw.py — sua file goc o do, khong sua truc tiep file nay.
 * - Cai dat: tai truoc (precache) toan bo vo trang (6 trang + CSS + font + JS + anh + du lieu du phong).
 * - Moi lan mo trang (navigation): lay /__manifest tu server (SHA-256 tung file),
 *   so voi ban manifest da luu; file nao doi thi tai lai (cache:'reload') truoc khi
 *   tra trang — de nguoi dung luon thay ban moi nhat, khong ket ban cu.
 *   Mat mang hoac server khong tra manifest thi bo qua buoc nay, dung cache nhu cu.
 * - /__manifest va /__version khong qua SW (di thang mang) de luon lay so tuoi.
 * - Dieu huong (mo trang): mang truoc, mat mang thi lay ban trong cache.
 * - Tai san cung origin (CSS/JS/font/anh/JSON): tra cache truoc, dong thoi cap nhat nen.
 * - API (khac origin, chi GET): tra cache truoc neu co, dong thoi cap nhat nen.
 *   Chi cache response 200. Du lieu API doi hiem (tu Kho) nen cach nay vua nhanh vua offline duoc.
 * - Chu y: Service Worker chi dang ky duoc tren secure context (localhost / HTTPS).
 *   Tren dien thoai qua LAN IP (http://192.168.1.61:3000) trinh duyet khong cho dang ky SW;
 *   luc do tang du phong la cache HTTP (serve.py) + du lieu local (assets/offline-data.js).
 */
var CACHE = 'marubatsu-v3';
var SHELL = [
    '/',
    '/study',
    '/grammar',
    '/foundations',
    '/lookup',
    '/add-words',
    '/kana',
    '/login',
    '/register',
    '/forgot-password',
    '/reset-password',
    '/profile',
    '/admin',
    'assets/app.css',
    'assets/fonts.css',
    'assets/tab-shell.js',
    'assets/offline-data.js',
    'assets/layout.js',
    'assets/auth.js',
    'assets/sw-register.js',
    'assets/img/icon-marubatsu-64.png',
    'assets/img/icon-marubatsu-128.png',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.100.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.101.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.102.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.103.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.104.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.105.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.106.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.107.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.108.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.109.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.110.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.111.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.112.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.113.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.114.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.115.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.116.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.117.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.118.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.119.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.36.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.48.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.54.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.61.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.64.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.65.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.66.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.67.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.69.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.70.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.72.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.73.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.74.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.75.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.76.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.77.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.78.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.79.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.80.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.81.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.82.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.83.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.84.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.85.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.86.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.87.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.88.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.89.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.90.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.91.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.92.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.93.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.94.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.95.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.96.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.97.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.98.woff2',
    'assets/fonts/-F62fjtqLzI2JPCgQBnw7HFow2oe2EcP5pp0erwTqsSWs9Jezazjcb4.99.woff2',
    'assets/fonts/6NUu8FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0K7iN7hzFUPJH58nib14c0qv86Rg.woff2',
    'assets/fonts/6NUu8FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0K7iN7hzFUPJH58nib14c1qv86Rg.woff2',
    'assets/fonts/6NUu8FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0K7iN7hzFUPJH58nib14c7qv8.woff2',
    'assets/fonts/6NUu8FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0K7iN7iQcIfJD58njt0oc0qv86Rg.woff2',
    'assets/fonts/6NUu8FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0K7iN7iQcIfJD58njt0oc1qv86Rg.woff2',
    'assets/fonts/6NUu8FyLNQOQZAnv9bYEvDiIdE9Ea92uemAk_WBq8U_9v0c2Wa0K7iN7iQcIfJD58njt0oc7qv8.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HSMIG81Rb0.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HSMIG86Rb0bcw.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HSMIG87Rb0bcw.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HTEJm81Rb0.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HTEJm86Rb0bcw.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HTEJm87Rb0bcw.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HToIW81Rb0.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HToIW86Rb0bcw.woff2',
    'assets/fonts/QdVMSTAyLFyeg_IDWvOJmVES_HToIW87Rb0bcw.woff2',
    'assets/fonts/QdVPSTAyLFyeg_IDWvOJmVES_Hw3BXo.woff2',
    'assets/fonts/QdVPSTAyLFyeg_IDWvOJmVES_Hw4BXoKZA.woff2',
    'assets/fonts/QdVPSTAyLFyeg_IDWvOJmVES_Hw5BXoKZA.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.100.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.101.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.102.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.103.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.104.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.105.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.106.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.107.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.108.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.109.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.110.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.111.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.112.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.113.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.114.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.115.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.116.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.117.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.118.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.119.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.36.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.48.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.54.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.61.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.64.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.65.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.66.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.67.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.69.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.70.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.72.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.73.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.74.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.75.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.76.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.77.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.78.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.79.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.80.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.81.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.82.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.83.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.84.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.85.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.86.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.87.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.88.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.89.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.90.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.91.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.92.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.93.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.94.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.95.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.96.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.97.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.98.woff2',
    'assets/fonts/wXK1E2wCr44tulPdnn-xbIpJ9RgT9-nKMo9P2xCx5m9m2kVb449GP2pukmm_jQafeeM.99.woff2',
    'assets/data/kana-strokes.json',
    'assets/data/offline-a1-1.json'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (c) {
      return c.addAll(SHELL).then(function () {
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

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return k !== CACHE; })
        .map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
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
            if (r && r.status === 200) return c.put(new URL(r.url).pathname, r);
          }).catch(function () {});
        });
        removed.forEach(function (f) { jobs.push(c.delete(f)); });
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
  if (url.pathname === '/catalog/delta') return;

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
