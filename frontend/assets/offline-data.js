/* Marubatsu — dữ liệu local cho chế độ offline.
 *
 * Cách dùng (trang Học / các trang gọi API):
 *   MarubatsuOffline.fetchJSON('/catalog/lessons/<id>/words?limit=500')
 *     .then(function (data) { ... })
 *   Hàm này thử theo thứ tự: mạng (Service Worker sẽ cache lại nếu có)
 *   -> dữ liệu đã lưu trong IndexedDB -> file dự phòng kèm theo trang
 *   (assets/data/offline-lesson-a2-3-l1.json). Mất mạng vẫn trả được dữ liệu
 *   nếu đã từng tải rồi, hoặc dùng file dự phòng nếu chưa từng tải.
 *
 * API_BASE lấy theo host của trang (location.hostname) để cùng 1 code chạy
 * được trên laptop (localhost), trên điện thoại qua LAN (192.168.1.61) và
 * trên VM (127.0.0.1) — không hardcode localhost nữa.
 */
(function () {
  'use strict';

  var DB_NAME = 'marubatsu-offline-v1';
  var STORE = 'kv';
  var SNAPSHOT_URL = 'assets/data/offline-a1-1.json';
  var snapshotCache = null;

  function apiBase() {
    // Dev: frontend chay rieng o :3000 (serve.py), API o :8000.
    // Koyeb/production: frontend + API cung origin (443) -> same-origin.
    if (window.location.port === '3000') {
      return 'http://' + window.location.hostname + ':8000';
    }
    return '';
  }

  function openDb() {
    return new Promise(function (resolve, reject) {
      if (!('indexedDB' in window)) { reject(new Error('no indexedDB')); return; }
      var req = indexedDB.open(DB_NAME, 1);
      req.onupgradeneeded = function () {
        req.result.createObjectStore(STORE, { keyPath: 'key' });
      };
      req.onsuccess = function () { resolve(req.result); };
      req.onerror = function () { reject(req.error); };
    });
  }

  function dbGet(key) {
    return openDb().then(function (db) {
      return new Promise(function (resolve, reject) {
        var tx = db.transaction(STORE, 'readonly');
        var req = tx.objectStore(STORE).get(key);
        req.onsuccess = function () { resolve(req.result ? req.result.value : null); };
        req.onerror = function () { reject(req.error); };
      });
    });
  }

  function dbPut(key, value) {
    return openDb().then(function (db) {
      return new Promise(function (resolve, reject) {
        var tx = db.transaction(STORE, 'readwrite');
        tx.objectStore(STORE).put({ key: key, value: value, savedAt: Date.now() });
        tx.oncomplete = function () { resolve(); };
        tx.onerror = function () { reject(tx.error); };
      });
    }).catch(function () { /* luu local that bai thi bo qua, khong chan hoc */ });
  }

  function loadSnapshot() {
    if (snapshotCache) return Promise.resolve(snapshotCache);
    return fetch(SNAPSHOT_URL).then(function (r) {
      if (!r.ok) throw new Error('snapshot ' + r.status);
      return r.json();
    }).then(function (j) { snapshotCache = j; return j; });
  }

  function fromSnapshot(path) {
    return loadSnapshot().then(function (snap) {
      if (snap && snap.byPath && Object.prototype.hasOwnProperty.call(snap.byPath, path)) {
        return snap.byPath[path];
      }
      return null;
    }).catch(function () { return null; });
  }

  function fetchJSON(path) {
    var url = apiBase() + path;
    return fetch(url).then(function (res) {
      if (!res.ok) throw new Error('HTTP ' + res.status);
      return res.json();
    }).then(function (data) {
      dbPut('api:' + path, data); // luu lai de lan sau mat mang van co
      return data;
    }).catch(function () {
      return dbGet('api:' + path).then(function (cached) {
        if (cached) return cached;
        return fromSnapshot(path);
      }).then(function (data) {
        if (data) return data;
        throw new Error('offline: khong co du lieu cho ' + path);
      });
    });
  }

  /* Lay du lieu net viet 1 ky tu ({p, m} | null) — dung cho trang Hoc.
   * Tra null khi offline ma khong co du lieu (giong hanh vi cu cua fetchStroke). */
  var strokeMem = {};
  function fetchStroke(ch) {
    if (Object.prototype.hasOwnProperty.call(strokeMem, ch)) {
      return Promise.resolve(strokeMem[ch]);
    }
    return fetchJSON('/catalog/characters/' + encodeURIComponent(ch)).then(function (d) {
      var sd = d && d.stroke_data ? d.stroke_data : null;
      strokeMem[ch] = (sd && sd.p && sd.m) ? sd : null;
      return strokeMem[ch];
    }).catch(function () {
      strokeMem[ch] = null;
      return null;
    });
  }

  window.MarubatsuOffline = {
    apiBase: apiBase,
    fetchJSON: fetchJSON,
    fetchStroke: fetchStroke,
    loadSnapshot: loadSnapshot
  };
})();
