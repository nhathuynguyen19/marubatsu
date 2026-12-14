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
  /* Chi kanji/kana moi co du lieu net (written_characters 3 loai
   * kanji/hiragana/katakana). Ky tu khac (so fullwidth, latin,
   * dau cau) khong fetch: truoc day moi lan hien tu chua so
   * fullwidth lai GET /catalog/characters/<so> -> 404 (13/12). */
  function hasStrokeData(ch) {
    if (!ch || ch.length !== 1) return false;
    var c = ch.charCodeAt(0);
    return (c >= 0x3040 && c <= 0x30FF) || (c >= 0x3400 && c <= 0x4DBF) ||
      (c >= 0x4E00 && c <= 0x9FFF) || (c >= 0xF900 && c <= 0xFAFF) ||
      c === 0x3005 || c === 0x3007;
  }
  var strokeMem = {};
  function fetchStroke(ch) {
    if (!hasStrokeData(ch)) return Promise.resolve(null);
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

  /* ================================================================
   * MarubatsuCache — module cache dùng chung (kế hoạch Việc 14).
   *
   * Tải Kho 1 lần, cache-first: mở trang gọi 1 lần GET /sync/version
   * (public, no-store, bypass SW, KHÔNG poll); khớp version đã lưu thì
   * dùng cache IndexedDB, khác thì gọi delta rồi merge, không tải lại hết.
   *
   * - Dùng chung DB `marubatsu-offline-v1`, store `kv` với MarubatsuOffline
   *   (không tạo DB mới). MarubatsuOffline giữ nguyên 100%.
   * - `last_sync` LUÔN là `catalog_version` từ response full/delta mới
   *   nhất — KHÔNG BAO GIỜ dùng `now` làm mốc (now chỉ để tham khảo).
   * - Không hàm nào throw chặn trang: lỗi thì trả fallback (giữ cache cũ).
   * - Kho character dùng chung: khóa theo ký tự `catalog:characters:<ch>`,
   *   dedupe trước khi tải (xem getCharacter/putCharacter/getCharacters).
   * ================================================================ */
  var SCHEMA_VERSION = 1;
  var KEY_VERSIONS = 'catalog:versions';
  var KEY_SCHEMA = 'catalog:schema';
  var GROUP_NAMES = ['courses', 'lessons', 'words', 'grammar_points', 'occurrences'];
  /* Nhom tai luoi cache-first (Chu tich duyet 13/12): kanji/foundations
   * khong nam trong /catalog/full nen truoc day trang tu fetch no-store
   * moi lan mo. Nay luu IndexedDB catalog:groups:<group> nhu Kho, chi
   * tai lan dau vao trang (cold), bam Thu lai thu cong, hoac version
   * nhom lech khi kiem version luc sync. Vao trang co cache = 0 GET. */
  var LAZY_GROUP_NAMES = ['kanji', 'foundations'];
  var VERSION_GROUP_NAMES = GROUP_NAMES.concat(LAZY_GROUP_NAMES).concat(['written_characters']);
  var memStore = {}; // fallback bộ nhớ khi IndexedDB không dùng được

  function groupKey(group) { return 'catalog:groups:' + group; }
  function charKey(ch) { return 'catalog:characters:' + ch; }

  /* Đọc/ghi cache: thử IndexedDB trước, hỏng thì dùng bộ nhớ trong phiên.
   * dbPut có sẵn đã nuốt lỗi (resolve luôn), nên ghi cả 2 nơi để bộ nhớ
   * luôn đồng bộ làm fallback. */
  function cacheGet(key) {
    return dbGet(key).catch(function () {
      return Object.prototype.hasOwnProperty.call(memStore, key) ? memStore[key] : null;
    });
  }
  function cachePut(key, value) {
    memStore[key] = value;
    return dbPut(key, value);
  }
  function cacheDelete(key) {
    delete memStore[key];
    return openDb().then(function (db) {
      return new Promise(function (resolve) {
        var tx = db.transaction(STORE, 'readwrite');
        tx.objectStore(STORE).delete(key);
        tx.oncomplete = function () { resolve(); };
        tx.onerror = function () { resolve(); };
      });
    }).catch(function () { /* IndexedDB hỏng: chỉ xóa bộ nhớ */ });
  }
  function cacheDeletePrefix(prefix) {
    Object.keys(memStore).forEach(function (k) {
      if (k.indexOf(prefix) === 0) delete memStore[k];
    });
    return openDb().then(function (db) {
      return new Promise(function (resolve) {
        var tx = db.transaction(STORE, 'readwrite');
        var store = tx.objectStore(STORE);
        var req = store.openCursor();
        req.onsuccess = function () {
          var cur = req.result;
          if (!cur) { resolve(); return; }
          if (typeof cur.key === 'string' && cur.key.indexOf(prefix) === 0) cur.delete();
          cur.continue();
        };
        req.onerror = function () { resolve(); };
      });
    }).catch(function () { /* IndexedDB hỏng: chỉ xóa bộ nhớ */ });
  }
  function cacheKeysWithPrefix(prefix) {
    return openDb().then(function (db) {
      return new Promise(function (resolve) {
        var out = [];
        var tx = db.transaction(STORE, 'readonly');
        var req = tx.objectStore(STORE).openCursor();
        req.onsuccess = function () {
          var cur = req.result;
          if (!cur) { resolve(out); return; }
          if (typeof cur.key === 'string' && cur.key.indexOf(prefix) === 0) out.push(cur.key);
          cur.continue();
        };
        req.onerror = function () { resolve(out); };
      });
    }).catch(function () { return Object.keys(memStore).filter(function (k) { return k.indexOf(prefix) === 0; }); });
  }

  /* Fetch co timeout: server cham/treo (Koyeb instance ngu) khong duoc
   * chan chuoi tai mai mai — qua han coi nhu loi, loadCatalog rot ve
   * cache/catalog public nhu cac loi mang khac (Chu tich bao ket tai
   * 11/12 ~15:26). */
  function fetchWithTimeout(url, opts, ms) {
    opts = opts || {};
    if (typeof AbortController === 'undefined') return fetch(url, opts);
    var ctl = new AbortController();
    var timer = setTimeout(function () { ctl.abort(); }, ms || 20000);
    opts.signal = ctl.signal;
    return fetch(url, opts).then(function (res) {
      clearTimeout(timer);
      return res;
    }).catch(function (err) {
      clearTimeout(timer);
      throw err;
    });
  }
  function fetchNoStore(path) {
    return fetchWithTimeout(apiBase() + path, { cache: 'no-store' }).then(function (res) {
      if (!res.ok) throw new Error('HTTP ' + res.status);
      return res.json();
    });
  }

  /* Fetch endpoint can dang nhap (/sync/delta, /sync/full) KEM access
   * token. Truoc day fetchNoStore khong gan Authorization nen dang
   * nhap van 401 chac chan: delta loi -> fallback full cung 401 ->
   * version khong luu duoc -> moi lan mo trang/iframe lai thu lai
   * (log QA delta/full 401 lap xen catalog/full 200, 11/12). Token lay
   * qua MarubatsuAuth.getAccessToken (iframe muon cua top, top tu
   * refresh). 401 thi ep refresh 1 lan roi thu lai dung 1 lan. */
  function authToken(force) {
    var a = window.MarubatsuAuth;
    if (!a || !a.getAccessToken) return Promise.resolve(null);
    return a.getAccessToken(force).catch(function () { return null; });
  }
  function fetchAuthed(path) {
    function once(token) {
      var headers = {};
      if (token) headers['Authorization'] = 'Bearer ' + token;
      return fetchWithTimeout(apiBase() + path, { cache: 'no-store', headers: headers }).then(function (res) {
        if (!res.ok) {
          var err = new Error('HTTP ' + res.status);
          err.status = res.status;
          throw err;
        }
        return res.json();
      });
    }
    return authToken(false).then(once).catch(function (err) {
      if (!err || err.status !== 401) throw err;
      return authToken(true).then(function (fresh) {
        if (!fresh) throw err;
        return once(fresh);
      });
    });
  }

  /* Đọc versions đã lưu. null = chưa có cache/version (cold). */
  function getVersions() {
    return cacheGet(KEY_VERSIONS).then(function (v) {
      if (!v || typeof v !== 'object') return null;
      return v;
    }).catch(function () { return null; });
  }
  function getSchema() {
    return cacheGet(KEY_SCHEMA).then(function (s) { return (typeof s === 'number') ? s : null; }).catch(function () { return null; });
  }
  /* Chuan hoa versions ve dang {catalog_version, groups, last_sync}.
   * API tra nhom o CAP TREN CUNG (CatalogVersionsOut/SyncVersionOut:
   * catalog_version + courses/lessons/words/occurrences/grammar_points),
   * KHONG co khoa `groups` long nhau — rut nhom vao `groups` de so sanh. */
  function normalizeVersions(versions) {
    if (!versions || typeof versions !== 'object') return null;
    var groups = {};
    var src = versions.groups && typeof versions.groups === 'object' ? versions.groups : versions;
    VERSION_GROUP_NAMES.forEach(function (g) {
      if (src[g] && typeof src[g] === 'object' && src[g].version) groups[g] = { version: src[g].version, count: src[g].count };
    });
    return {
      catalog_version: versions.catalog_version || null,
      groups: groups,
      last_sync: versions.catalog_version || null
    };
  }
  /* Lưu versions + last_sync. last_sync LUÔN = catalog_version. */
  function saveVersions(versions) {
    seedCountsFromVersion(versions);
    var v = normalizeVersions(versions);
    if (!v || !v.catalog_version) return Promise.resolve(null);
    return cachePut(KEY_VERSIONS, v).then(function () { return v; });
  }

  /* Goi /sync/version SOM (Viec 73 — load song song): version la public,
   * khong phu thuoc auth/layout — ban fetch ngay khi module nap (neu da
   * co cache, tuc warm load se can den no) de no chay song song voi
   * boot/auth/me, thay vi doi loadCatalog (sau modal/push/restore) moi
   * goi. Quyet dinh delta/full van doi version xong (thu tu bat buoc
   * giu nguyen), chi la fetch bat dau som. Ban som qua 60s thi
   * checkVersion fetch lai (tranh dung ban cu khi user dung lau o modal
   * dang nhap). Ban som loi (blip mang) thi luc can that thu lai 1 lan. */
  var earlyVersion = null; // {promise, at}
  /* Gieo tong so tu tu words.count cua /sync/version (giam doc duyet
   * 11/12): tong hien ngay khi version tra ve, khong doi /sync/full/
   * catalog tai xong (profile moi chua co knownTotal thi sidebar +
   * thong ke het ket "…" luc full cham). Ghi vao localStorage
   * marubatsu-sidebar-stats (giu due da luu) roi phat su kien de
   * layout/Study render lai. Tong that khi catalog tai du se ghi de
   * (catalogTotalWords) nhu cu. */
  /* Counts dong toan site (Chu tich chot 13/12/2026): mot nguon duy
   * nhat la count tung nhom cua GET /sync/version (backend cache RAM
   * truoc database). Client giu ban sao o localStorage
   * marubatsu-counts-v1 {catalog_version, counts} de render ngay khi
   * mo trang/offline khong nhay layout; luc moi load offline-data da
   * kiem tra version (early fetch, throttle 60s dung chung cac tab),
   * chi khi catalog_version hoac count doi moi ghi cache + render lai.
   * Moi cho hien so ghi <span data-count="words">…</span> (khoa: courses,
   * lessons, words, occurrences, grammar_points, kanji, foundations,
   * written_characters) — khong ghi cung so dich trong HTML. */
  var COUNT_GROUPS = ['courses', 'lessons', 'words', 'occurrences',
    'grammar_points', 'kanji', 'foundations', 'written_characters'];
  var countsState = null; // {catalog_version, counts}
  function formatCount(n) {
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  }
  function renderCounts() {
    if (!countsState || !countsState.counts) return;
    var els = document.querySelectorAll('[data-count]');
    for (var i = 0; i < els.length; i++) {
      var key = els[i].getAttribute('data-count');
      var n = countsState.counts[key];
      if (typeof n !== 'number') continue;
      var text = formatCount(n);
      if (els[i].textContent !== text) els[i].textContent = text;
    }
  }
  function loadCountsCache() {
    try {
      var raw = JSON.parse(localStorage.getItem('marubatsu-counts-v1') || 'null');
      if (raw && raw.counts && typeof raw.counts === 'object') {
        countsState = raw;
        renderCounts();
        return true;
      }
    } catch (e) {}
    return false;
  }
  function seedCountsFromVersion(remote) {
    try {
      if (!remote || typeof remote !== 'object') return;
      var counts = {};
      var complete = true;
      COUNT_GROUPS.forEach(function (g) {
        var c = remote[g] && remote[g].count;
        if (typeof c === 'number' && c >= 0) counts[g] = c;
        else complete = false;
      });
      if (!complete) return;
      var version = remote.catalog_version || null;
      var same = countsState && countsState.catalog_version === version &&
        COUNT_GROUPS.every(function (g) { return countsState.counts[g] === counts[g]; });
      if (same) { renderCounts(); return; }
      countsState = { catalog_version: version, counts: counts };
      try { localStorage.setItem('marubatsu-counts-v1', JSON.stringify(countsState)); } catch (e) {}
      renderCounts();
      window.dispatchEvent(new CustomEvent('marubatsu:counts', { detail: countsState }));
    } catch (e) {}
  }
  /* Render cache ngay khi module nap (defer: DOM da parse) + theo doi
   * tab-shell thay #content de dien counts cho trang moi chuyen tab,
   * khong can tung trang tu goi. Observer chi render khi text lech
   * (renderCounts tu kiem) nen khong vong lap. */
  if (!loadCountsCache()) {
    /* Chua co cache counts (ban cu): lay tam count 5 nhom Kho tu
     * versions IndexedDB da luu, early fetch /sync/version se bo sung
     * du 8 nhom ngay sau do. */
    getVersions().then(function (v) {
      if (!v || !v.groups || countsState) return;
      var counts = {};
      Object.keys(v.groups).forEach(function (g) {
        if (typeof v.groups[g].count === 'number') counts[g] = v.groups[g].count;
      });
      if (Object.keys(counts).length) {
        countsState = { catalog_version: v.catalog_version || null, counts: counts };
        renderCounts();
      }
    }).catch(function () {});
  }
  if (typeof MutationObserver !== 'undefined' && document.body) {
    new MutationObserver(function () { renderCounts(); })
      .observe(document.body, { childList: true, subtree: true });
  }
  function seedTotalFromVersion(remote) {
    try {
      var count = remote && remote.words && remote.words.count;
      if (typeof count !== 'number' || !(count > 0)) return;
      var saved = null;
      try { saved = JSON.parse(localStorage.getItem('marubatsu-sidebar-stats') || 'null'); } catch (e) {}
      var customTotal = (saved && typeof saved.customTotal === 'number' &&
        saved.customTotal > 0) ? saved.customTotal : 0;
      var total = count + customTotal;
      if (saved && saved.catalogTotal === count && saved.total === total) return;
      var due = (saved && typeof saved.due === 'number') ? saved.due : 0;
      localStorage.setItem('marubatsu-sidebar-stats', JSON.stringify({
        total: total, due: due, catalogTotal: count,
        customTotal: customTotal, owner: (saved && saved.owner) || null
      }));
      window.dispatchEvent(new CustomEvent('marubatsu:total-known', { detail: { total: total } }));
    } catch (e) {}
  }
  /* Chong bao request (Giam doc Backend - Kaito bao log 250 request/phut
   * 11/12): moi iframe/tab deu ban /sync/version luc nap. Throttle dung
   * chung qua localStorage: da kiem tra trong 60 giay thi document khac
   * bo qua, dung cache; catalog doi thi delta cham toi da 60 giay. */
  var VERSION_THROTTLE_MS = 60000;
  function versionRecentlyChecked() {
    try {
      var at = Number(localStorage.getItem('marubatsu-version-checked-at') || 0);
      return at > 0 && (Date.now() - at) < VERSION_THROTTLE_MS;
    } catch (e) { return false; }
  }
  function markVersionChecked() {
    try { localStorage.setItem('marubatsu-version-checked-at', String(Date.now())); } catch (e) {}
  }
  function startEarlyVersion() {
    if (earlyVersion) return earlyVersion.promise;
    if (versionRecentlyChecked()) {
      earlyVersion = { promise: Promise.resolve(null), at: Date.now(), throttled: true };
      return earlyVersion.promise;
    }
    markVersionChecked();
    var p = fetchNoStore('/sync/version').then(function (remote) {
      seedTotalFromVersion(remote);
      seedCountsFromVersion(remote);
      return remote;
    }).catch(function () { return null; });
    earlyVersion = { promise: p, at: Date.now() };
    return p;
  }
  function remoteVersion(force) {
    if (force) { earlyVersion = null; markVersionChecked(); return fetchNoStore('/sync/version'); }
    if (earlyVersion && earlyVersion.throttled) return Promise.resolve(null);
    if (earlyVersion && (Date.now() - earlyVersion.at) < 60000) {
      return earlyVersion.promise.then(function (remote) {
        if (remote) return remote;
        earlyVersion = null;
        markVersionChecked();
        return fetchNoStore('/sync/version');
      });
    }
    markVersionChecked();
    return fetchNoStore('/sync/version');
  }
  /* Ban fetch version som khi module nap. Warm load: checkVersion dung
   * lai ban som (Viec 73). Cold load (chua co cache): van ban som de
   * gieo tong so tu tu words.count (seedTotalFromVersion) — 1 request
   * nhe, khong doi full; quyet dinh delta/full khong doi. */
  startEarlyVersion();

  /* Gọi GET /sync/version 1 lần (no-store, bypass SW), so với version đã
   * lưu. Chỉ gọi 1 lần lúc mở trang, KHÔNG poll. Lỗi thì dùng cache.
   * Fetch remote dung ban som o tren neu con tuoi (Viec 73). */
  function checkVersion(force) {
    return getVersions().then(function (stored) {
      return remoteVersion(force).then(function (remote) {
        if (!remote) {
          /* Throttle bao request: document khac vua kiem tra version
           * trong 60 giay — dung cache, khong ban them request. */
          return { changed: false, groupsChanged: [], versions: stored, countMismatch: [] };
        }
        seedTotalFromVersion(remote);
        seedCountsFromVersion(remote);
        /* Nhom luoi kanji/foundations: version da co san o day thi so
         * luon, lech moi tai lai dung nhom (nen, khong chan Kho). */
        refreshLazyGroups(remote).catch(function () {});
        var groupsChanged = [];
        var countMismatch = [];
        if (!stored || !stored.catalog_version) {
          return { changed: true, groupsChanged: ['all'], versions: remote };
        }
        var sg = stored.groups || {};
        var rg = normalizeVersions(remote).groups || {};
        GROUP_NAMES.forEach(function (g) {
          var sv = sg[g] && sg[g].version;
          var rv = rg[g] && rg[g].version;
          if (rv && rv !== sv) groupsChanged.push(g);
          /* Q3 (a) — doi chieu count (anh duyet 00:34:52): xoa han khong
           * lam version nhom nhich (khong con dong de dong dau), chi
           * count giam. Neu count lech (dac biet nhom words) thi coi nhu
           * doi + can tai lai full (delta khong bieu dien duoc tu da
           * xoa han — van de cua PR #13). Chi so khi ca 2 ben deu co
           * count so (cache cu chua co count thi bo qua nhom do). */
          var sc = sg[g] && sg[g].count;
          var rc = rg[g] && rg[g].count;
          if (typeof sc === 'number' && typeof rc === 'number' && sc !== rc) {
            countMismatch.push(g);
          }
        });
        if (remote.catalog_version && remote.catalog_version !== stored.catalog_version) {
          if (groupsChanged.length === 0) groupsChanged = ['unknown'];
          return { changed: true, groupsChanged: groupsChanged, versions: remote, countMismatch: countMismatch };
        }
        /* catalog_version khong doi nhung count lech (xoa han) -> van doi. */
        if (countMismatch.length > 0) {
          return { changed: true, groupsChanged: countMismatch, versions: remote, countMismatch: countMismatch };
        }
        return { changed: false, groupsChanged: [], versions: remote };
      }).catch(function () {
        /* Gọi version lỗi (mất mạng, 500, timeout): dùng cache, không chặn. */
        return { changed: false, groupsChanged: [], versions: stored };
      });
    });
  }

  function getGroup(group) {
    return cacheGet(groupKey(group)).then(function (v) {
      return Array.isArray(v) ? v : null;
    }).catch(function () { return null; });
  }
  /* Index theo bai (tai dung bai dang hoc truoc, Chu tich de xuat
   * 11/12): ghi words/occurrences thi tach san theo lesson_id vao khoa
   * rieng de loadLessonFirst doc dung 1 bai, khong doc ca nhom
   * 2395 tu truoc khi hien the. */
  function lessonIndexKey(kind, lessonId) {
    return 'catalog:lesson-' + kind + ':' + lessonId;
  }
  function indexByLesson(kind, items) {
    var byLesson = {};
    (items || []).forEach(function (item) {
      if (!item || item.lesson_id == null) return;
      var k = String(item.lesson_id);
      if (!byLesson[k]) byLesson[k] = [];
      byLesson[k].push(item);
    });
    return Promise.all(Object.keys(byLesson).map(function (lessonId) {
      return cachePut(lessonIndexKey(kind, lessonId), byLesson[lessonId]);
    })).catch(function () {});
  }
  function putGroup(group, items) {
    if (!Array.isArray(items)) items = [];
    var writes = [cachePut(groupKey(group), items)];
    if (group === 'words') writes.push(indexByLesson('words', items));
    if (group === 'occurrences') writes.push(indexByLesson('occurrences', items));
    return Promise.all(writes).then(function () { return undefined; });
  }
  function readAllGroups() {
    /* 5 nhom doc song song (Viec 73) — khoa khac nhau, khong phu thuoc. */
    return Promise.all(GROUP_NAMES.map(function (g) {
      return getGroup(g).then(function (items) { return [g, items]; });
    })).then(function (pairs) {
      var out = {};
      pairs.forEach(function (pair) { out[pair[0]] = pair[1]; });
      return out;
    });
  }

  /* ---- Nhom tai luoi kanji/foundations (cache-first dai han) ---- */
  function lazyStampKey(group) { return 'catalog:groups:' + group + ':version'; }
  function getLazyStamp(group) {
    return cacheGet(lazyStampKey(group)).then(function (s) {
      return (s && typeof s === 'object') ? s : null;
    }).catch(function () { return null; });
  }
  function saveLazyStamp(group, stamp) {
    return cachePut(lazyStampKey(group), stamp || {});
  }
  /* Tai nguyen nhom tu API. Kanji phan trang limit=1000 + X-Total-Count
   * (891 chu xong 1 request, thu lai 1 lan tung trang nhu trang cu);
   * foundations list nhe light=true (detail tai rieng khi mo modal). */
  function fetchLazyGroupFromApi(group) {
    if (group === 'foundations') {
      return fetchNoStore('/catalog/foundations?light=true').then(function (d) {
        return Array.isArray(d) ? d : (d && Array.isArray(d.items) ? d.items : []);
      });
    }
    if (group !== 'kanji') return Promise.reject(new Error('unknown lazy group ' + group));
    var collected = [];
    function fetchPage(offset, attempt) {
      return fetchWithTimeout(apiBase() + '/catalog/kanji?limit=1000&offset=' + offset,
        { cache: 'no-store' }).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        var total = parseInt(r.headers.get('X-Total-Count'), 10);
        return r.json().then(function (data) {
          var items = Array.isArray(data) ? data : (data && data.items) || [];
          collected = collected.concat(items);
          if (items.length && !isNaN(total) && collected.length < total) {
            return fetchPage(collected.length, 0);
          }
          return collected;
        });
      }).catch(function (err) {
        if (!attempt) return fetchPage(offset, 1);
        throw err;
      });
    }
    return fetchPage(0, 0);
  }
  /* Dong dau version nhom sau khi tai: uu tien version da biet tu
   * catalog:versions; chua biet thi chi ghi count, luc refresh so
   * count khop thi dong dau version ma khong tai lai. */
  function stampLazyGroup(group, items, remoteGroup) {
    if (remoteGroup && remoteGroup.version) {
      return saveLazyStamp(group, { version: remoteGroup.version, count: items.length });
    }
    return getVersions().then(function (stored) {
      var g = stored && stored.groups && stored.groups[group];
      return saveLazyStamp(group, {
        version: (g && g.version) || null, count: items.length
      });
    });
  }
  var lazyLoading = {};
  /* Cache-first: co cache (mang khong rong) va khong force thi tra ngay
   * 0 request ke ca offline. Cold/force moi fetch roi luu IndexedDB.
   * Fetch loi khi da co cache thi tra cache cu (khong trong trang). */
  function loadLazyGroup(group, opts) {
    opts = opts || {};
    if (LAZY_GROUP_NAMES.indexOf(group) === -1) {
      return Promise.reject(new Error('unknown lazy group ' + group));
    }
    if (lazyLoading[group] && !opts.force) return lazyLoading[group];
    var p = getGroup(group).then(function (cached) {
      var hasCache = Array.isArray(cached) && cached.length > 0;
      if (hasCache && !opts.force) {
        return { items: cached, fromCache: true };
      }
      return fetchLazyGroupFromApi(group).then(function (items) {
        if (!items.length) return { items: items, fromCache: false };
        return putGroup(group, items).then(function () {
          return stampLazyGroup(group, items, null);
        }).then(function () { return { items: items, fromCache: false }; });
      }).catch(function (err) {
        if (hasCache) return { items: cached, fromCache: true, error: err };
        throw err;
      });
    });
    lazyLoading[group] = p;
    var cleanup = function () { delete lazyLoading[group]; };
    p.then(cleanup, cleanup);
    return p;
  }
  /* Cap nhat nhom luoi khi version doi — chi goi tren duong sync
   * (nut Dong bo/timer 5 phut qua sync-modal) hoac khi checkVersion da
   * co san remote. Nhom chua tung tai (chua vao trang) thi bo qua,
   * khong tai ngam. Version/count khop thi 0 GET du lieu; lech thi
   * tai lai dung nhom do 1 lan roi phat su kien cho trang dang mo.
   * Loi thi giu cache cu. Khong truyen remote thi kiem /sync/version
   * (force: sync chu dong thi kiem tuoi, throttle khong chan). */
  function refreshLazyGroups(remote) {
    var remoteP = remote ? Promise.resolve(remote)
      : remoteVersion(true).catch(function () { return null; });
    return remoteP.then(function (remoteData) {
      if (!remoteData) return { refreshed: [] };
      seedTotalFromVersion(remoteData);
      var remoteGroups = normalizeVersions(remoteData).groups || {};
      return Promise.all(LAZY_GROUP_NAMES.map(function (group) {
        var rg = remoteGroups[group];
        if (!rg || !rg.version) return Promise.resolve(null);
        return Promise.all([getGroup(group), getLazyStamp(group)]).then(function (pair) {
          var cached = pair[0], stamp = pair[1];
          if (!Array.isArray(cached) || !cached.length) return null;
          var versionOk = stamp && stamp.version === rg.version;
          var countOk = typeof rg.count !== 'number' || cached.length === rg.count;
          if (versionOk && countOk) return null;
          if (!stamp || !stamp.version) {
            /* Chua dong dau version (tai cold truoc khi biet version):
             * count khop thi chi dong dau, khong tai lai du lieu. */
            if (countOk) {
              return saveLazyStamp(group, { version: rg.version, count: cached.length })
                .then(function () { return null; });
            }
          }
          return fetchLazyGroupFromApi(group).then(function (items) {
            if (!items.length) return null;
            return putGroup(group, items).then(function () {
              return saveLazyStamp(group, { version: rg.version, count: items.length });
            }).then(function () {
              try {
                window.dispatchEvent(new CustomEvent('marubatsu:lazy-group-updated',
                  { detail: { group: group, items: items } }));
              } catch (e) {}
              return group;
            });
          }).catch(function () { return null; });
        });
      })).then(function (done) {
        return { refreshed: done.filter(function (g) { return !!g; }) };
      });
    }).catch(function () { return { refreshed: [] }; });
  }
  /* Net kana (Bang chu cai, Chu tich chot 13/12): du lieu ky tu khong
   * doi nen cache lau dai IndexedDB; net viet la du lieu chung nen van
   * pull/cap nhat khi version nhom written_characters doi. Version khop
   * thi 0 GET file net; version doi (hoac chua co cache) moi fetch dung
   * 1 lan kem ?v=<version> (SW bypass duong nay, no-store) roi dong dau
   * version moi. Offline/khong kiem duoc version thi dung cache cu. */
  var KANA_STROKES_KEY = 'catalog:kana-strokes';
  var kanaStrokesLoading = null;
  function writtenCharsVersion(versions) {
    if (!versions || typeof versions !== 'object') return null;
    var groups = normalizeVersions(versions).groups || {};
    return (groups.written_characters && groups.written_characters.version) || null;
  }
  function getKanaStrokes() {
    if (kanaStrokesLoading) return kanaStrokesLoading;
    var p = Promise.all([cacheGet(KANA_STROKES_KEY), getVersions()])
      .then(function (pair) {
        var entry = pair[0];
        var storedVersion = writtenCharsVersion(pair[1]);
        var hasCache = entry && typeof entry === 'object' && entry.data &&
          typeof entry.data === 'object';
        return remoteVersion(false).catch(function () { return null; })
          .then(function (remote) {
            var remoteVersionValue = writtenCharsVersion(remote);
            var version = remoteVersionValue || storedVersion;
            if (hasCache && (!version || entry.version === version)) {
              return entry.data;
            }
            var url = 'assets/data/kana-strokes.json' +
              (version ? '?v=' + encodeURIComponent(version) : '');
            return fetchWithTimeout(url, { cache: 'no-store' }).then(function (res) {
              if (!res.ok) throw new Error('HTTP ' + res.status);
              return res.json();
            }).then(function (data) {
              return cachePut(KANA_STROKES_KEY,
                { data: data, version: version }).then(function () { return data; });
            }).catch(function () {
              return hasCache ? entry.data : null;
            });
          });
      }).catch(function () { return null; });
    kanaStrokesLoading = p;
    var cleanup = function () { kanaStrokesLoading = null; };
    p.then(cleanup, cleanup);
    return p;
  }

  /* Chi tiet Kiến thuc nen cache-first: khoa rieng theo id, mo modal
   * lan sau 0 GET; version nhom doi (refreshLazyGroups) thi trang xoa
   * detailCache phien, ban IndexedDB duoc ghi de khi tai lai chi tiet
   * sau khi list doi (stamp khac thi coi nhu chua co). */
  function foundationDetailKey(id) { return 'catalog:foundations-detail:' + id; }
  function getFoundationDetail(id) {
    return Promise.all([cacheGet(foundationDetailKey(id)), getLazyStamp('foundations')])
      .then(function (pair) {
        var entry = pair[0], stamp = pair[1];
        if (entry && typeof entry === 'object' && entry.data &&
            (!stamp || !stamp.version || entry.version === stamp.version)) {
          return entry.data;
        }
        return fetchNoStore('/catalog/foundations/' + encodeURIComponent(id))
          .then(function (data) {
            return cachePut(foundationDetailKey(id),
              { data: data, version: stamp ? stamp.version : null })
              .then(function () { return data; });
          });
      });
  }

  /* Gọi delta: đã đăng nhập dùng /sync/delta (có dữ liệu user, KEM
   * token), guest dùng /catalog/delta (public, chỉ phần Kho). Delta
   * dang nhap loi (token chet that) thi rot ve delta public de Kho
   * van tuoi thay vi giu cache cu + 401 lap moi lan mo trang; du
   * lieu user do luong restore/push rieng xu ly. */
  function syncDelta(since) {
    return fetchAuthed('/sync/delta?since=' + encodeURIComponent(since))
      .catch(function (err) {
        /* Chi token chet that (401 sau refresh) moi rot ve delta
         * public. Loi tam thoi (500/mang) thi nem ra de warm giu
         * cache + thu delta lan sau, khong tai full thay the. */
        if (err && err.status === 401) return catalogDelta(since);
        throw err;
      });
  }
  function catalogDelta(since) {
    return fetchNoStore('/catalog/delta?since=' + encodeURIComponent(since));
  }

  /* Merge delta vào cache. Chỉ lưu version MỚI SAU KHI merge xong.
   * - words/grammar: upsert theo id; xóa theo deleted_*_ids.
   * - courses/lessons: nhóm nhỏ — khi version nhóm đổi thì tải lại toàn
   *   bộ nhóm qua API catalog rồi putGroup (né "không có tombstone").
   *   Nếu tải lại lỗi thì upsert các dòng delta có sẵn (an toàn vì
   *   courses/lessons gần như không bao giờ bị xóa — chỉ seed).
   * - occurrences: delta trả danh sách (khác null) thì thay toàn bộ;
   *   trả null thì giữ nguyên. Schema khai mặc định [] nên xử lý cả 2.
   * - custom_words/progress/study_states: dữ liệu USER, KHÔNG thuộc
   *   module cache Kho — bỏ qua, trang xử lý theo luồng hiện có. */
  function upsertById(items, changed) {
    var byId = {};
    items.forEach(function (it) { if (it && it.id != null) byId[String(it.id)] = it; });
    var out = items.slice();
    (changed || []).forEach(function (it) {
      if (!it || it.id == null) return;
      var k = String(it.id);
      if (Object.prototype.hasOwnProperty.call(byId, k)) {
        /* Delta slim/thieu truong khong duoc ghi de mat noi dung da
           cache: written_form (kanji) / reading / meaning rong hoac
           thieu thi giu ban cu, tranh mat truoc mat kanji thanh kana
           (loi production 11/12). */
        var prev = byId[k], merged = {};
        Object.keys(prev).forEach(function (f) { merged[f] = prev[f]; });
        Object.keys(it).forEach(function (f) {
          if ((f === 'written_form' || f === 'reading' || f === 'meaning') &&
              (it[f] == null || String(it[f]).trim() === '') && prev[f]) return;
          merged[f] = it[f];
        });
        byId[k] = merged;
        for (var i = 0; i < out.length; i++) {
          if (String(out[i].id) === k) { out[i] = merged; break; }
        }
      } else {
        out.push(it);
        byId[k] = it;
      }
    });
    return out;
  }
  function removeByIds(items, ids) {
    if (!ids || ids.length === 0) return items;
    var drop = {};
    ids.forEach(function (id) { drop[String(id)] = true; });
    return items.filter(function (it) { return !drop[String(it.id)]; });
  }
  function reloadGroupFromApi(group) {
    if (group === 'courses') {
      return fetchNoStore('/catalog/courses').then(function (d) {
        return Array.isArray(d) ? d : (d && Array.isArray(d.items) ? d.items : []);
      });
    }
    if (group === 'lessons') {
      return fetchNoStore('/catalog/lessons').then(function (d) {
        return Array.isArray(d) ? d : (d && Array.isArray(d.items) ? d.items : []);
      });
    }
    return Promise.reject(new Error('no reload endpoint for ' + group));
  }
  function mergeDelta(delta) {
    if (!delta || typeof delta !== 'object') return Promise.reject(new Error('delta sai dang'));
    var versions = normalizeVersions(delta.versions);
    return getVersions().then(function (stored) {
      var storedGroups = (stored && stored.groups) || {};
      var remoteGroups = (versions && versions.groups) || {};
      /* 5 nhom merge song song (Viec 73) — khoa khac nhau, khong phu
       * thuoc nhau. Moi viec tra ten nhom neu co doi, null neu khong. */
      var tasks = [];
      /* words */
      tasks.push(getGroup('words').then(function (words) {
        words = words || [];
        words = upsertById(words, delta.words);
        words = removeByIds(words, delta.deleted_word_ids);
        return putGroup('words', words).then(function () {
          return ((delta.words && delta.words.length) || (delta.deleted_word_ids && delta.deleted_word_ids.length)) ? 'words' : null;
        });
      }));
      /* grammar_points */
      tasks.push(getGroup('grammar_points').then(function (gps) {
        gps = gps || [];
        gps = upsertById(gps, delta.grammar_points);
        gps = removeByIds(gps, delta.deleted_grammar_point_ids);
        return putGroup('grammar_points', gps).then(function () {
          return ((delta.grammar_points && delta.grammar_points.length) || (delta.deleted_grammar_point_ids && delta.deleted_grammar_point_ids.length)) ? 'grammar_points' : null;
        });
      }));
      /* occurrences: danh sách thì thay toàn bộ, null thì giữ nguyên */
      tasks.push((function () {
        if (delta.occurrences === null || delta.occurrences === undefined) return Promise.resolve(null);
        if (!Array.isArray(delta.occurrences)) return Promise.resolve(null);
        return putGroup('occurrences', delta.occurrences).then(function () { return 'occurrences'; });
      })());
      /* courses/lessons: version nhóm đổi thì tải lại toàn bộ nhóm */
      ['courses', 'lessons'].forEach(function (group) {
        tasks.push((function () {
          var sv = storedGroups[group] && storedGroups[group].version;
          var rv = remoteGroups[group] && remoteGroups[group].version;
          var deltaItems = delta[group] || [];
          if (rv && sv && rv === sv && deltaItems.length === 0) return Promise.resolve(null);
          if (!rv && deltaItems.length === 0) return Promise.resolve(null);
          return reloadGroupFromApi(group).then(function (full) {
            return putGroup(group, full);
          }).catch(function () {
            /* Tải lại lỗi: upsert các dòng delta có sẵn. */
            return getGroup(group).then(function (cur) {
              return putGroup(group, upsertById(cur || [], deltaItems));
            });
          }).then(function () { return group; });
        })());
      });
      return Promise.all(tasks).then(function (changed) {
        var acc = { changedGroups: changed.filter(function (g) { return !!g; }) };
        /* Chỉ lưu version SAU KHI merge xong. */
        if (versions && versions.catalog_version) {
          return saveVersions(versions).then(function () { return acc; });
        }
        return acc;
      });
    });
  }

  /* Cold load mặc định: /catalog/full (guest) hoặc /sync/full (đã đăng
   * nhập) — 1 request, trả đủ nhóm + versions. Lưu version từ chính
   * response full, KHÔNG gọi thêm /sync/version. */
  function coldLoadBuiltIn(authed) {
    /* Dang nhap: /sync/full KEM token; loi (token chet that) thi rot
     * ve /catalog/full public de Kho van tai duoc. Guest: catalog. */
    var load = authed
      ? fetchAuthed('/sync/full').catch(function () { return fetchNoStore('/catalog/full'); })
      : fetchNoStore('/catalog/full');
    return load.then(function (full) {
      var groups = {
        courses: full.courses || [],
        lessons: full.lessons || [],
        words: full.words || [],
        grammar_points: full.grammar_points || [],
        occurrences: full.occurrences || []
      };
      /* Ghi 5 nhom song song (Viec 73) — khoa khac nhau. */
      return Promise.all(GROUP_NAMES.map(function (g) { return putGroup(g, groups[g]); })).then(function () {
        return cachePut(KEY_SCHEMA, SCHEMA_VERSION).then(function () {
          if (full.versions) return saveVersions(full.versions);
          return null;
        }).then(function () { return groups; });
      });
    });
  }
  /* Migrate từ cache cũ (M-9): chỉ có entry api:<path> mà chưa có
   * catalog:groups:* thì gom thành nhóm, không cold load lại.
   * Ưu tiên api:/catalog/full (đủ nhóm + versions); nếu không có thì gom
   * từ các entry per-course/per-lesson của trang Học/Ngữ pháp. */
  function migrateFromApiCache() {
    return cacheGet('api:/catalog/full').then(function (full) {
      if (full && typeof full === 'object' && Array.isArray(full.words)) {
        var groups = {
          courses: full.courses || [],
          lessons: full.lessons || [],
          words: full.words || [],
          grammar_points: full.grammar_points || [],
          occurrences: full.occurrences || []
        };
        /* Ghi 5 nhom song song (Viec 73) — khoa khac nhau. */
        return Promise.all(GROUP_NAMES.map(function (g) { return putGroup(g, groups[g]); })).then(function () {
          return cachePut(KEY_SCHEMA, SCHEMA_VERSION).then(function () {
            if (full.versions) return saveVersions(full.versions);
            return fetchNoStore('/sync/version').then(function (v) { return saveVersions(v); }).catch(function () { return null; });
          }).then(function () { return groups; });
        });
      }
      return null;
    }).catch(function () { return null; });
  }

  /* Hàm chính mỗi trang gọi. Luồng: đọc cache → checkVersion → khớp thì
   * trả cache; khác thì gọi delta → merge; chưa có cache thì cold load.
   * opts: {authed: boolean, coldLoader?: function(): Promise<{groups, versions}>} */
  function loadCatalog(opts) {
    opts = opts || {};
    var authed = !!opts.authed;
    /* Doc schema/versions/groups song song (Viec 73) — doc lap nhau:
     * bat dau ca 3 ngay tu dau, await theo thu tu cu. */
    var schemaP = getSchema();
    var storedP = getVersions();
    var groupsP = readAllGroups();
    return schemaP.then(function (schema) {
      return storedP.then(function (stored) {
        return groupsP.then(function (groups) {
          var hasCache = stored && stored.catalog_version && groups.words !== null && groups.courses !== null;
          if (schema !== null && schema !== SCHEMA_VERSION) hasCache = false; // schema khác → cold load
          if (!hasCache) {
            /* Thử migrate từ cache cũ trước (M-9), rồi mới cold load. */
            return migrateFromApiCache().then(function (migrated) {
              if (migrated) return { groups: migrated, fromCache: true, changed: false };
              var loader = (typeof opts.coldLoader === 'function')
                ? opts.coldLoader().then(function (r) {
                    var g = r.groups || {};
                    /* Ghi cac nhom loader tra song song (Viec 73). Nhóm
                     * thiếu (cold loader không tải, vd trang Học
                     * không trả grammar_points) thì BỎ QUA — không ghi
                     * đè cache dùng chung (trả [] sẽ "nhiễm" cache:
                     * Ngữ pháp đọc cache thấy 0 điểm). Chỉ ghi nhóm
                     * nào loader thực sự trả. (Sửa lỗi "nhiễm" cache,
                     * Tinh chỉnh UI phát hiện 11/12, giám đốc giao.) */
                    var writes = GROUP_NAMES.filter(function (gn) {
                      return g[gn] !== undefined && g[gn] !== null;
                    }).map(function (gn) { return putGroup(gn, g[gn]); });
                    return Promise.all(writes).then(function () {
                      return cachePut(KEY_SCHEMA, SCHEMA_VERSION).then(function () {
                        if (r.versions) return saveVersions(r.versions);
                        return null;
                      }).then(function () { return g; });
                    });
                  })
                : coldLoadBuiltIn(authed);
              return loader.then(function (g) { return { groups: g, fromCache: false, changed: true }; });
            });
          }
          if (opts.renderFirst) {
            /* Render-first (giam doc duyet 11/12, push/full cham khong
             * chan nap hoc): tra cache NGAY de trang render the, version/
             * delta merge o nen. Delta ve chi merge cache + phat su kien
             * marubatsu:catalog-updated — trang KHONG dung lai deck/the
             * dang hoc (chot voi Truong phong Sua UI - Minh), catalog moi
             * ap tu lan chon bai/tai trang sau; tong doi thi cap nhat so
             * tong qua seedTotalFromVersion trong checkVersion. */
            warmSyncCatalog(authed, stored, groups, opts.forceCheck).then(function (res) {
              if (res && res.changed) {
                try {
                  window.dispatchEvent(new CustomEvent('marubatsu:catalog-updated',
                    { detail: { changed: true } }));
                } catch (e) {}
              }
            }).catch(function () {});
            return { groups: groups, fromCache: true, changed: false, renderFirst: true };
          }
          return warmSyncCatalog(authed, stored, groups, opts.forceCheck);
        });
      });
    });
  }

  /* Dong bo warm: checkVersion -> khong doi dung cache; count lech tai
   * full; doi thi delta merge. Loi giu cache cu. */
  function warmSyncCatalog(authed, stored, groups, force) {
    return checkVersion(force).then(function (chk) {
            /* Q3 (a) bo sung — doi chieu count remote voi do dai thuc te
             * cua cache (bat ca truong hop cache bi thieu/nhiem: vd
             * grammar_points null sau cold load cua trang Hoc nhung count
             * luu la 113). Nhom chua ghi (null) tinh la 0. */
            var remoteGroups = (chk.versions && normalizeVersions(chk.versions).groups) || {};
            var localMismatch = [];
            GROUP_NAMES.forEach(function (g) {
              var rc = remoteGroups[g] && remoteGroups[g].count;
              var localLen = Array.isArray(groups[g]) ? groups[g].length : 0;
              if (typeof rc === 'number' && localLen !== rc) localMismatch.push(g);
            });
            var countMismatch = (chk.countMismatch || []).slice();
            localMismatch.forEach(function (g) {
              if (countMismatch.indexOf(g) === -1) countMismatch.push(g);
            });
            if (!chk.changed && countMismatch.length === 0) {
              return { groups: groups, fromCache: true, changed: false };
            }
            if (countMismatch.length > 0) {
              /* Count lech (xoa han hoac cache thieu/nhiem) -> tai lai
               * full, KHONG lay delta (delta khong co id tu da xoa han).
               * Full loi thi giu cache cu. */
              return coldLoadBuiltIn(authed).then(function (g) {
                return { groups: g, fromCache: false, changed: true };
              }).catch(function () {
                return { groups: groups, fromCache: true, changed: false };
              });
            }
            var since = (stored && stored.last_sync) || stored.catalog_version;
            var deltaCall = authed ? syncDelta(since) : catalogDelta(since);
            return deltaCall.then(function (delta) {
              return mergeDelta(delta).then(function () {
                return readAllGroups().then(function (merged) {
                  return { groups: merged, fromCache: false, changed: true };
                });
              });
            }).catch(function () {
              /* Delta loi: giu cache cu, version chua luu nen lan kiem
               * tra sau thu delta lai. KHONG roi ve /sync/full (Chu
               * tich 09:39 14/12: version doi chi pull delta). Full
               * chi con cold that / cache lech count o tren. */
              return { groups: groups, fromCache: true, changed: false };
            });
    });
  }

  function getWordsByLesson(lessonId) {
    return getGroup('words').then(function (words) {
      if (!words) return [];
      return words.filter(function (w) { return String(w.lesson_id) === String(lessonId); });
    });
  }

  /* Tai dung bai dang hoc truoc (Chu tich de xuat 11/12): trang Hoc
   * doc user state (khoa/bai dang hoc) roi goi ham nay — doc cache
   * song song, tra NGAY tu + occurrence cua dung bai do de render the,
   * version/delta merge o nen (catalog-updated), phan con lai khong
   * chan. Chua co cache thi tra null de trang cold load nhu cu. */
  function loadLessonFirst(lessonId, opts) {
    opts = opts || {};
    /* Duong nhanh: doc khoa index rieng cua bai + courses/lessons nho,
     * khong doc ca nhom words/occurrences. Chua co index (cache cu
     * truoc ban nay) thi roi ve duong doc nhom + ghi index cho lan sau. */
    return Promise.all([
      getGroup('courses'), getGroup('lessons'),
      cacheGet(lessonIndexKey('words', lessonId)),
      cacheGet(lessonIndexKey('occurrences', lessonId)),
      getVersions(),
      /* Du lieu net cua dung bai (Chu tich bo sung 11/12): vao hoc la
       * viet duoc ngay, khong cho tai net. Co cache thi kem ngay;
       * chua co thi tai nen + su kien lesson-characters-ready. */
      cacheGet(lessonCharsKey(lessonId))
    ]).then(function (parts) {
      var courses = parts[0], lessons = parts[1], lessonWords = parts[2],
        lessonOccurrences = parts[3], stored = parts[4],
        lessonCharacters = lessonCharsList(parts[5]);
      if (!lessonCharacters) {
        getLessonCharacters(lessonId).then(function (chars) {
          try {
            window.dispatchEvent(new CustomEvent('marubatsu:lesson-characters-ready',
              { detail: { lessonId: lessonId, characters: chars } }));
          } catch (e) {}
        }).catch(function () {});
        lessonCharacters = [];
      }
      if (!courses || !lessons) return null;
      var lesson = null;
      for (var i = 0; i < lessons.length; i++) {
        if (String(lessons[i].id) === String(lessonId)) { lesson = lessons[i]; break; }
      }
      if (!lesson) return null;
      if (!Array.isArray(lessonWords)) {
        return Promise.all([getGroup('words'), getGroup('occurrences')]).then(function (full) {
          if (!full[0]) return null;
          lessonWords = full[0].filter(function (w) {
            return String(w.lesson_id) === String(lessonId);
          });
          lessonOccurrences = (full[1] || []).filter(function (o) {
            return String(o.lesson_id) === String(lessonId);
          });
          indexByLesson('words', full[0]);
          indexByLesson('occurrences', full[1] || []);
          return finishLessonFirst(courses, lessons, lesson, lessonWords, lessonOccurrences, stored, opts, lessonCharacters);
        });
      }
      return finishLessonFirst(courses, lessons, lesson, lessonWords,
        Array.isArray(lessonOccurrences) ? lessonOccurrences : [], stored, opts, lessonCharacters);
    }).catch(function () { return null; });
  }
  function finishLessonFirst(courses, lessons, lesson, lessonWords, lessonOccurrences, stored, opts, lessonCharacters) {
      if (stored && stored.catalog_version) {
        readAllGroups().then(function (groups) {
          return warmSyncCatalog(!!opts.authed, stored, groups);
        }).then(function (res) {
          if (res && res.changed) {
            try {
              window.dispatchEvent(new CustomEvent('marubatsu:catalog-updated',
                { detail: { changed: true } }));
            } catch (e) {}
          }
        }).catch(function () {});
      }
      /* Hop dong voi trang Hoc: course cua bai, words dung thu tu
       * occurrence (position), versions de trang doi chieu, characters
       * net. Custom/deck-link la du lieu user (khong nam trong cache
       * Kho) — trang Hoc tu gop tu local state. Cache miss/bai khong
       * con tra null o loadLessonFirst de trang fallback cold load. */
      var course = null;
      for (var i = 0; i < courses.length; i++) {
        if (String(courses[i].id) === String(lesson.course_id)) { course = courses[i]; break; }
      }
      var order = {};
      (lessonOccurrences || []).forEach(function (o, idx) {
        order[String(o.word_id)] = (o.position != null ? o.position : idx);
      });
      var orderedWords = lessonWords.slice().sort(function (a, b) {
        var pa = order[String(a.id)], pb = order[String(b.id)];
        if (pa == null && pb == null) return 0;
        if (pa == null) return 1;
        if (pb == null) return -1;
        return pa - pb;
      });
      /* versions/schema khong hop le thi khong render tu cache nay. */
      if (!stored || !stored.catalog_version ||
          (stored.schema != null && stored.schema !== SCHEMA_VERSION)) return null;
      lesson.word_count = orderedWords.length;
      return {
        courses: courses, lessons: lessons, course: course, lesson: lesson,
        words: orderedWords, occurrences: lessonOccurrences,
        characters: lessonCharacters || [],
        charactersComplete: !!(lessonCharacters && lessonCharacters.length),
        versions: {
          catalog_version: stored.catalog_version,
          schema: SCHEMA_VERSION,
          /* stale: chua biet server doi chua — van render, delta nen
           * cap nhat + catalog-updated, khong nhay the. */
          stale: false
        },
        fromCache: true
      };
  }

  /* Kho character dùng chung (anh dặn 15:53): khóa theo ký tự, dedupe
   * trước khi tải. Entry: {data, version} — version là catalog_version
   * lúc tải; đọc mà version khác catalog_version hiện tại thì coi như
   * chưa có (tải lại). */
  function currentCatalogVersion() {
    return getVersions().then(function (v) { return v ? v.catalog_version : null; });
  }
  function getCharacter(ch) {
    return Promise.all([cacheGet(charKey(ch)), currentCatalogVersion()]).then(function (pair) {
      var entry = pair[0];
      var cur = pair[1];
      if (entry && typeof entry === 'object' && ('data' in entry)) {
        if (!cur || !entry.version || entry.version === cur) return entry.data;
      }
      /* Miss (chua co / sai dinh dang / version cu) -> fetch bu (D16
         (ii) / V12, anh chon 11/12 ~07:07): doi link word_characters co
         the lam ky tu chuyen chua dung <-> da dung; ky tu moi dung co
         the chua co trong cache (tai 1 lan luc dau chi gom ky tu da
         dung luc do). Fetch le 1 ky tu qua GET /catalog/characters/{ch}
         da co san, luu vao kho roi tra ve. */
      return fetchCharacterCompensation(ch);
    }).catch(function () { return null; });
  }
  /* Fetch bu 1 ky tu (dedupe request dang bay cho cung ky tu). Loi fetch
   * (404/offline) thi tra null nhu cu, khong throw. */
  var charFetching = {};
  function fetchCharacterCompensation(ch) {
    if (!hasStrokeData(ch)) return Promise.resolve(null);
    if (Object.prototype.hasOwnProperty.call(charFetching, ch)) return charFetching[ch];
    var p = fetchNoStore('/catalog/characters/' + encodeURIComponent(ch)).then(function (d) {
      if (!d) return null;
      return putCharacter(ch, d).then(function () { return d; }).catch(function () { return d; });
    }).catch(function () { return null; });
    charFetching[ch] = p;
    var cleanup = function () { delete charFetching[ch]; };
    p.then(cleanup, cleanup);
    return p;
  }
  function putCharacter(ch, data) {
    return currentCatalogVersion().then(function (cur) {
      return cachePut(charKey(ch), { data: data, version: cur });
    });
  }
  function getCharacters(chars) {
    /* Doc/fetch cac ky tu song song (Viec 73) — dedupe fetch trung ky tu
     * da co trong fetchCharacterCompensation. */
    var out = {};
    return Promise.all((chars || []).map(function (ch) {
      return getCharacter(ch).then(function (d) { out[ch] = d; });
    })).then(function () { return out; });
  }
  /* Lấy written character của 1 bài qua endpoint gom, cache theo ký tự.
   * Trả mảng ký tự (mỗi phần tử giữ nguyên dạng endpoint trả về). */
  /* Ky tu net cua 1 bai: cache du + version khop thi tra ngay 0
   * request; chi miss/version lech moi fetch (etag 304 neu net
   * khong doi). */
  function lessonCharsKey(lessonId) { return 'catalog:lesson-chars:' + lessonId; }
  /* Entry net bai: {data, version, etag}. Ban cu la mang tran (chua
   * version/etag) -> coi nhu chua dong dau, tai lai 1 lan de dong
   * version/etag roi cac lan sau cache du thi 0 request. */
  function lessonCharsEntry(cached) {
    if (Array.isArray(cached)) return { data: cached, version: null, etag: null };
    if (cached && Array.isArray(cached.data)) {
      return { data: cached.data, version: cached.version || null, etag: cached.etag || null };
    }
    return null;
  }
  function lessonCharsList(cached) {
    var entry = lessonCharsEntry(cached);
    return entry ? entry.data : null;
  }
  function saveLessonCharacters(lessonId, list, etag) {
    return currentCatalogVersion().then(function (cur) {
      var writes = [cachePut(lessonCharsKey(lessonId),
        { data: list, version: cur, etag: etag || null })];
      list.forEach(function (item) {
        var ch = item && (item.character || item.ch || item.written_form);
        if (ch) writes.push(putCharacter(ch, item));
      });
      return Promise.all(writes).then(function () { return list; });
    });
  }
  /* Chi fetch khi miss / version lech. Version lech ma co etag thi
   * gui If-None-Match: 304 = net bai khong doi, chi cap nhat version
   * dong dau, khong tai lai payload. Cache du + version khop thi
   * getLessonCharacters tra thang, KHONG fetchNoStore nen nua
   * (truoc day moi lan chon bai/reload cum bai deu ban 1 request/bai
   * o nen du cache da du). */
  var lessonCharsFetching = {};
  function fetchLessonCharacters(lessonId, entry) {
    var key = String(lessonId);
    if (Object.prototype.hasOwnProperty.call(lessonCharsFetching, key)) {
      return lessonCharsFetching[key];
    }
    var headers = {};
    if (entry && entry.etag) headers['If-None-Match'] = entry.etag;
    var p = fetchWithTimeout(
      apiBase() + '/catalog/lessons/' + encodeURIComponent(lessonId) + '/characters',
      { cache: 'no-store', headers: headers }
    ).then(function (res) {
      if (res.status === 304 && entry) {
        return saveLessonCharacters(lessonId, entry.data,
          (res.headers && res.headers.get('ETag')) || entry.etag);
      }
      if (!res.ok) throw new Error('HTTP ' + res.status);
      var etag = res.headers ? res.headers.get('ETag') : null;
      return res.json().then(function (d) {
        var list = Array.isArray(d) ? d : (d && Array.isArray(d.characters) ? d.characters : (d && Array.isArray(d.items) ? d.items : []));
        return saveLessonCharacters(lessonId, list, etag);
      });
    }).catch(function (err) {
      /* Co cache cu thi dung tam ban cu (offline/version lech fetch
       * loi) thay vi mat net; miss han thi nem loi nhu cu. */
      if (entry) return entry.data;
      throw err;
    });
    lessonCharsFetching[key] = p;
    var cleanup = function () { delete lessonCharsFetching[key]; };
    p.then(cleanup, cleanup);
    return p;
  }
  function getLessonCharacters(lessonId) {
    return Promise.all([cacheGet(lessonCharsKey(lessonId)), currentCatalogVersion()])
      .then(function (pair) {
        var entry = lessonCharsEntry(pair[0]);
        var cur = pair[1];
        if (entry && (!cur || entry.version === cur)) return entry.data;
        return fetchLessonCharacters(lessonId, entry);
      }).catch(function () {
        return fetchLessonCharacters(lessonId, null).catch(function () { return []; });
      });
  }

  function clear() {
    return cacheDeletePrefix('catalog:').then(function () {
      memStore = {};
    });
  }

  window.MarubatsuCache = {
    getVersions: getVersions,
    getCounts: function () { return countsState; },
    renderCounts: renderCounts,
    checkVersion: checkVersion,
    loadCatalog: loadCatalog,
    syncDelta: syncDelta,
    catalogDelta: catalogDelta,
    getGroup: getGroup,
    putGroup: putGroup,
    loadLazyGroup: loadLazyGroup,
    getKanaStrokes: getKanaStrokes,
    refreshLazyGroups: refreshLazyGroups,
    getFoundationDetail: getFoundationDetail,
    lazyGroupNames: LAZY_GROUP_NAMES.slice(),
    mergeDelta: mergeDelta,
    getWordsByLesson: getWordsByLesson,
    loadLessonFirst: loadLessonFirst,
    getLessonCharacters: getLessonCharacters,
    getCharacter: getCharacter,
    putCharacter: putCharacter,
    getCharacters: getCharacters,
    clear: clear,
    schemaVersion: SCHEMA_VERSION
  };
})();
