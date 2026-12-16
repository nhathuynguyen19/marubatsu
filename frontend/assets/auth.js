/* =====================================================================
 * Marubatsu — auth client (dung chung cho moi trang).
 * API: same-origin khi frontend + API chung origin (Koyeb);
 * rieng cong 8000 chi khi frontend chay rieng o :3000 (serve.py, dev).
 * - Refresh token luu localStorage 'marubatsu-refresh-token'.
 * - Access token CHI giu trong bo nho JS (bien module), khong luu tru;
 *   het han (15 phut) thi dung refresh token lay cai moi.
 * - CHI document top-level moi refresh (refresh token xoay vong — neu
 *   iframe preload cua tab-shell cung refresh thi dua nhau lam mat token).
 *   Iframe doc trang thai dang nhap tu document top (cung origin).
 * - Goi API 401 -> refresh 1 lan roi thu lai.
 * - Dang nhap/dang ky can CAPTCHA ALTCHA (backend Đ6, 2026-12-10): widget
 *   o trang login/register tu giai proof-of-work, gui kem `captcha`.
 * - KHONG con xac minh email (Đ6 da bo): verifyEmail/resendVerification
 *   da xoa; dang ky xong dung duoc ngay, khong gui mail xac minh.
 * ===================================================================== */
(function () {
  'use strict';

  var KEY_REFRESH = 'marubatsu-refresh-token';
  /* Cache /auth/me (anh dặn 10/12 ~23:45 qua giám đốc): luu trong app
   * (bo nho JS + localStorage), KHONG qua SW hay HTTP cache theo URL
   * (se ro thong tin user nay sang user khac nhu loi /sync/* — SW cache
   * theo URL khong theo token). Chi tai lai khi dang nhap, dang xuat,
   * doi vai tro hoac sua ho so; dang xuat thi xoa. Iframe lay tu tai
   * lieu chinh (topAuth), khong tu goi rieng. */
  var KEY_ME = 'marubatsu-me';
  /* Moc kiem tra lai /auth/me gan nhat: reload/chuyen trang trong
   * 60s dung cache ngay, khong ban lai request nen moi document.
   * Sau 60s moi revalidate 1 lan de cap nhat ten/avatar/vai tro. */
  var KEY_ME_VALIDATED_AT = 'marubatsu-me-validated-at-v1';
  var ME_REVALIDATE_MS = 60000;
  /* Access token luu sessionStorage (tang toc login/refresh, Chu tich
   * hoi 11/12): document moi (redirect sau login, chuyen trang) dung
   * lai token con han thay vi POST /auth/refresh noi tiep (~2,65s live)
   * roi moi goi duoc API. sessionStorage xoa khi dong tab; refresh
   * token van o localStorage nhu cu. Het han thi refresh nhu cu. */
  var KEY_ACCESS = 'marubatsu-access-token';
  /* Ban sao access token o localStorage de tab khac dung chung khi
   * single-flight refresh (chong bao 250 request/phut, Giam doc
   * Backend - Kaito bao 11/12): tab dang refresh giu khoa, tab khac
   * cho roi lay token chia se thay vi refresh tranh nhau (xoay token
   * -> 401 hang loat). Refresh token von da o localStorage. */
  var KEY_ACCESS_SHARED = 'marubatsu-access-token-shared';
  var KEY_REFRESH_LOCK = 'marubatsu-refresh-lock';
  var refreshCooldownUntil = 0; // backoff sau refresh that bai/401
  var accessToken = null;
  var accessExpiresAt = 0; // ms epoch
  function readSharedAccess() {
    try {
      var raw = localStorage.getItem(KEY_ACCESS_SHARED);
      if (!raw) return null;
      var d = JSON.parse(raw);
      if (d && d.token && d.expiresAt && Date.now() < d.expiresAt - 30000) return d;
    } catch (e) {}
    return null;
  }
  (function restoreAccessToken() {
    try {
      var raw = sessionStorage.getItem(KEY_ACCESS);
      var d = raw ? JSON.parse(raw) : readSharedAccess();
      if (d && d.token && d.expiresAt && Date.now() < d.expiresAt - 30000) {
        accessToken = d.token;
        accessExpiresAt = d.expiresAt;
      }
    } catch (e) {}
  })();
  var refreshPromise = null;
  var meCache = null;
  var mePromise = null;
  var authStateVersion = 0;

  function apiBase() {
    // Dev: frontend chay rieng o :3000 (serve.py), API o :8000.
    // Koyeb/production: frontend + API cung origin (443) -> same-origin.
    if (window.location.port === '3000') {
      return 'http://' + window.location.hostname + ':8000';
    }
    return '';
  }

  /* ---- CAPTCHA ALTCHA (dang nhap/dang ky) ---- */
  /* URL thu thach cho <altcha-widget challenge="..."> — trang login/
   * register gan vao widget khi tai trang (cung apiBase dong). */
  function captchaChallengeUrl() {
    return apiBase() + '/auth/captcha-challenge';
  }
  function isSecureContext() {
    try { return window.isSecureContext === true; } catch (e) { return false; }
  }
  /* Payload base64 CAPTCHA da giai xong ('' neu chua giai xong).
   * - Secure context (localhost/HTTPS): widget ALTCHA v2. Widget v3
   *   KHONG dua payload vao w.value (luon '') ma nhet vao input an
   *   input[name="altcha"] — phai doc input an truoc, w.value chi la
   *   du phong.
   * - Khong secure (IP LAN/Tailscale): widget khong chay duoc
   *   (can WebCrypto) — dung loi giai v1 da giai san (xem duoi). */
  function captchaValue() {
    try {
      if (!isSecureContext()) return fallbackCaptcha || '';
      var input = document.querySelector('input[name="altcha"]');
      if (input && input.value) return String(input.value);
      var w = document.querySelector('altcha-widget');
      return (w && w.value) ? String(w.value) : '';
    } catch (e) { return ''; }
  }

  /* ---- CAPTCHA v1 du phong (trinh duyet khong co secure context) ---- */
  /* Widget ALTCHA can WebCrypto nen bao loi "Secure context (HTTPS)
   * required" khi mo trang qua IP LAN/Tailscale. Luc do giai thu
   * thach v1 bang SHA-256 thuan JS (assets/sha256.js): SHA-256(salt
   * + n) == challenge, tim n trong [0, maxNumber). Server chap nhan
   * ca payload v2 (widget) lan v1 (du phong) o cung truong captcha. */
  var fallbackCaptcha = '';
  var fallbackSolving = null;
  function toBase64(str) {
    try { return btoa(unescape(encodeURIComponent(str))); } catch (e) { return ''; }
  }
  function solveV1(ch) {
    var sha = window.MarubatsuSha256 && window.MarubatsuSha256.hex;
    if (!sha) return null;
    for (var n = 0; n < ch.maxNumber; n++) {
      if (sha(ch.salt + n) === ch.challenge) return n;
    }
    return null;
  }
  function ensureFallbackCaptcha() {
    if (isSecureContext()) return Promise.resolve('');
    if (fallbackCaptcha) return Promise.resolve(fallbackCaptcha);
    if (fallbackSolving) return fallbackSolving;
    fallbackSolving = fetch(apiBase() + '/auth/captcha-challenge-v1')
      .then(function (res) { if (!res.ok) throw new Error('captcha'); return res.json(); })
      .then(function (ch) {
        var n = solveV1(ch);
        if (n === null) throw new Error('captcha');
        fallbackCaptcha = toBase64(JSON.stringify({
          algorithm: ch.algorithm, challenge: ch.challenge,
          number: n, salt: ch.salt, signature: ch.signature
        }));
        return fallbackCaptcha;
      })
      .catch(function () { return ''; })
      .then(function (v) { fallbackSolving = null; return v; });
    return fallbackSolving;
  }
  /* Lam moi CAPTCHA sau khi gui that bai (ca widget lan v1 deu dung 1 lan). */
  function resetCaptcha() {
    fallbackCaptcha = '';
    try {
      var w = document.querySelector('altcha-widget');
      if (w && w.reset) w.reset();
    } catch (e) {}
    if (!isSecureContext()) ensureFallbackCaptcha();
  }
  function isTop() {
    try { return window.top === window.self; } catch (e) { return true; }
  }
  function topAuth() {
    try {
      if (!isTop() && window.top && window.top.MarubatsuAuth) {
        return window.top.MarubatsuAuth;
      }
    } catch (e) {}
    return null;
  }

  function errMessage(data, fallback) {
    if (!data) return fallback;
    var d = data.detail;
    if (typeof d === 'string' && d) return d;
    if (Array.isArray(d) && d.length) {
      var m = d[0] && (d[0].msg || d[0].message);
      if (m) return m;
    }
    if (data.message) return data.message;
    return fallback;
  }

  /* Xoa cache progress cua tai khoan cu kem custom/sidebar/pull
   * watermark/heal marker: sot custom/state/watermark lam restore
   * tuong da co du lieu local, progress server khong duoc keo lai
   * va so lieu hien gan 0 (bug 16/12). */
  function clearProgressCaches(uid) {
    localStorage.removeItem('marubatsu-grade-cache-v1');
    localStorage.removeItem('marubatsu-study-state-v1');
    localStorage.removeItem('marubatsu-grade-cache-owner-v1');
    localStorage.removeItem('marubatsu-custom-cache-v1');
    localStorage.removeItem('marubatsu-sidebar-stats');
    if (uid) {
      localStorage.removeItem('marubatsu-progress-pull-at-v1:' + uid);
      localStorage.removeItem('marubatsu-progress-heal-v1:' + uid);
    }
  }
  function applyTokens(data) {
    accessToken = data.access_token || null;
    accessExpiresAt = data.access_expires_at
      ? Date.parse(data.access_expires_at) : 0;
    try {
      if (accessToken && accessExpiresAt) {
        var payload = JSON.stringify({ token: accessToken, expiresAt: accessExpiresAt });
        sessionStorage.setItem(KEY_ACCESS, payload);
        localStorage.setItem(KEY_ACCESS_SHARED, payload);
      } else {
        sessionStorage.removeItem(KEY_ACCESS);
        localStorage.removeItem(KEY_ACCESS_SHARED);
      }
    } catch (e) {}
    refreshCooldownUntil = 0;
    if (data.refresh_token) {
      try { localStorage.setItem(KEY_REFRESH, data.refresh_token); } catch (e) {}
    }
    /* Cache /auth/me: chi xoa khi DOI tai khoan (user_id khac cache).
     * Refresh cung phien thi giu — truoc day moi refresh xoa cache me
     * nen currentUser lai goi /auth/me noi tiep (~1,68s live) chan
     * chuoi tai. Login tra kem user (neu backend bo sung) thi ghi
     * thang vao cache, document sau dung ngay. */
    var newUid = (data.user && data.user.id) || data.user_id || null;
    if (newUid) {
      try {
        var owner = localStorage.getItem('marubatsu-grade-cache-owner-v1');
        if (owner && owner.indexOf('user:') === 0 && owner !== 'user:' + newUid) {
          clearProgressCaches(owner.slice(5));
        }
      } catch (e) {}
    }
    if (data.user && data.user.id) {
      meCache = data.user;
      writeMeCache(data.user);
    } else if (data.user_id) {
      var cached = null;
      try { cached = JSON.parse(localStorage.getItem(KEY_ME) || 'null'); } catch (e) {}
      if (!cached || String(cached.id) !== String(data.user_id)) clearMeCache();
    }
  }
  /* Cache tien do thuoc tai khoan: dang xuat/doi tai khoan thi xoa de
   * tai khoan sau/khach khong thay tien do nguoi truoc tren may chung.
   * Cache guest (chua chon dong bo o modal) giu nguyen. */
  function clearAccountOwnedCaches() {
    try { sessionStorage.removeItem('marubatsu-ranking-snapshot-v1'); } catch (e) {}
    try {
      var owner = localStorage.getItem('marubatsu-grade-cache-owner-v1');
      if (owner && owner.indexOf('user:') === 0) {
        /* May tin cay cua dung tai khoan (Chu tich 12/12 18:03): giu
         * cache gan account id de lan sau tu dong bo, tai khoan khac
         * dang nhap se bi owner-mismatch thay bang du lieu cua ho.
         * May chung/chua tin cay: dang xuat xoa sach cache tai khoan. */
        var uid = owner.slice(5), trusted = false;
        try {
          var tv = JSON.parse(localStorage.getItem('marubatsu-trusted-device-v1:' + uid) || 'null');
          trusted = !!(tv && tv.trusted === true);
        } catch (e2) {}
        if (!trusted) clearProgressCaches(uid);
      }
    } catch (e) {}
  }
  function clearTokens() {
    authStateVersion += 1;
    clearAccountOwnedCaches();
    accessToken = null;
    accessExpiresAt = 0;
    clearMeCache(); // dang xuat: xoa ca cache /auth/me (JS + localStorage)
    try { localStorage.removeItem(KEY_REFRESH); } catch (e) {}
    try { sessionStorage.removeItem(KEY_ACCESS); } catch (e) {}
    try { localStorage.removeItem(KEY_ACCESS_SHARED); } catch (e) {}
  }
  function storedRefresh() {
    try { return localStorage.getItem(KEY_REFRESH); } catch (e) { return null; }
  }

  /* Doc cache /auth/me tu localStorage. Chi dung khi van con refresh
   * token (dang dang nhap); khong co token thi bo qua (da dang xuat)
   * de khong dung du lieu user cu. Tra ve user object hoac null. */
  function readMeCache() {
    try {
      if (!storedRefresh()) return null;
      var raw = localStorage.getItem(KEY_ME);
      if (!raw) return null;
      var u = JSON.parse(raw);
      if (!u || typeof u !== 'object' || !u.id) return null;
      return u;
    } catch (e) { return null; }
  }
  function writeMeCache(u) {
    try {
      if (!u) return;
      localStorage.setItem(KEY_ME, JSON.stringify(u));
      localStorage.setItem(KEY_ME_VALIDATED_AT, String(Date.now()));
    } catch (e) {}
  }
  function readMeValidatedAt() {
    try { return Number(localStorage.getItem(KEY_ME_VALIDATED_AT)) || 0; }
    catch (e) { return 0; }
  }
  function markMeRevalidateAttempt() {
    try { localStorage.setItem(KEY_ME_VALIDATED_AT, String(Date.now())); } catch (e) {}
  }
  /* Xoa cache /auth/me ca bo nho JS lan localStorage (dang nhap, dang
   * xuat, doi vai tro, sua ho so deu goi ham nay de lan sau tai lai). */
  function clearMeCache() {
    meCache = null;
    mePromise = null;
    try {
      localStorage.removeItem(KEY_ME);
      localStorage.removeItem(KEY_ME_VALIDATED_AT);
    } catch (e) {}
  }
  function invalidateMe() { clearMeCache(); }

  /* Lay access token moi neu het han (chi top-level refresh). */
  function refresh() {
    if (!isTop()) return Promise.resolve(false);
    if (refreshPromise) return refreshPromise;
    var rt = storedRefresh();
    if (!rt) return Promise.resolve(false);
    /* Thu refresh 1 lan; neu 401 thi thu lai 1 lan nua voi token moi
     * nhat da luu truoc khi ket luan token chet (Kiem thu bao token
     * con hieu luc (curl refresh tra 200) nhung app van xoa khi tai
     * trang — 401 co the la nhat thoi do 2 refresh chay song song /
     * server race, khong phai token that su het han). Chi xoa khi
     * 401 lap lai 2 lan lien tiep voi cung 1 token. */
    function doRefresh(token, isRetry) {
      return fetch(apiBase() + '/auth/refresh', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: token })
      }).then(function (res) {
        /* CHI xoa token khi 401 (token that su het han/khong hop le).
         * Loi tam thoi (429/500/502/503/...) thi GIU token, chi tra false —
         * lan refresh sau (tai lai trang / API call ke) se thu lai duoc.
         * Truoc day: bat ky !res.ok nao cung xoa token -> loi tam thoi
         * (vd Koyeb free instance dang ngu, refresh timeout) lam mat han
         * phien (anh bao 15:44; Code Business xac nhan BE dung 11/12 ~04:55). */
        if (res.status === 401) {
          /* Bao ve chong xoay token o tab/context khac (Kiem thu tai hien
           * vong 1: 401 tren token VUA MOI cap vai giay truoc — kho giai
           * thich bang "het han"; co the tab/context khac da refresh/xoay
           * token trong luc request nay dang chay): neu localStorage da co
           * token KHAC token vua dung (tab khac da xoay thanh cong) thi
           * 401 nay la do token CU da bi xoay — KHONG xoa token moi.
           * Chi xoa khi token da luu van la token vua dung (that su sai). */
          if (storedRefresh() !== token) { return false; }
          if (!isRetry) {
            /* 401 lan dau: thu lai 1 lan voi token moi nhat da luu
             * (co the 401 la nhat thoi do race; neu token that su
             * chet thi lan thu lai cung 401 roi moi xoa). */
            var fresh = storedRefresh();
            if (fresh && fresh !== token) { return false; }
            if (fresh) return doRefresh(fresh, true);
          }
          /* 401 lap lai (hoac khong con token de thu lai): token chet.
           * Chi xoa khi token da luu van la token vua thu (tranh xoa
           * token moi do tab khac xoay trong luc thu lai). */
          if (storedRefresh() === token) { clearTokens(); }
          return false;
        }
        if (!res.ok) { return false; }
        return res.json().then(function (data) { applyTokens(data); return true; });
      }).catch(function () { return false; });   /* loi mang/timeout: GIU token */
    }
    /* Single-flight xuyen tab + backoff 401 (chong bao request):
     * - Refresh vua that bai: nghi 30 giay, khong ban refresh don dap
     *   (moi API call 401 lai kich refresh -> bao 401).
     * - Tab khac dang refresh (khoa localStorage con tuoi <10s): cho
     *   toi da 6 giay lay access token chia se, khong refresh tranh
     *   nhau lam xoay token. Iframe von muon token top (PR #71). */
    if (Date.now() < refreshCooldownUntil) return Promise.resolve(false);
    /* Web Locks (Giam doc Backend - Kaito yeu cau gap vang login):
     * khoa refresh xuyen tab that su, cho khoa toi da 15s; trong khoa
     * doc lai token moi nhat (tab khac co the da xoay) va dung access
     * chia se neu con tuoi, khong refresh tranh lam xoay token roi
     * 401 vang login. 401 token moi thu lai da co trong doRefresh. */
    if (navigator.locks && navigator.locks.request) {
      var lockSignal = null;
      try { lockSignal = AbortSignal.timeout(15000); } catch (e) {}
      refreshPromise = navigator.locks.request(
        'marubatsu-refresh',
        lockSignal ? { signal: lockSignal } : {},
        function () {
          var shared = readSharedAccess();
          if (shared) {
            accessToken = shared.token;
            accessExpiresAt = shared.expiresAt;
            return true;
          }
          var fresh = storedRefresh();
          if (!fresh) return false;
          return doRefresh(fresh, false);
        }
      ).then(function (ok) {
        refreshPromise = null;
        if (!ok) refreshCooldownUntil = Date.now() + 30000;
        return ok;
      }).catch(function () {
        /* Cho khoa qua 15s / loi khoa: khong xoa token, nghi ngan. */
        refreshPromise = null;
        refreshCooldownUntil = Date.now() + 3000;
        return false;
      });
      return refreshPromise;
    }
    var lockId = Math.random().toString(36).slice(2);
    function readLock() {
      try { return JSON.parse(localStorage.getItem(KEY_REFRESH_LOCK) || 'null'); } catch (e) { return null; }
    }
    var held = readLock();
    if (held && held.id !== lockId && (Date.now() - held.at) < 10000) {
      refreshPromise = new Promise(function (resolve) {
        var waited = 0;
        var iv = setInterval(function () {
          waited += 250;
          var shared = readSharedAccess();
          var lock = readLock();
          if (shared) {
            accessToken = shared.token;
            accessExpiresAt = shared.expiresAt;
            clearInterval(iv);
            resolve(true);
          } else if (!lock || (Date.now() - lock.at) >= 10000 || waited >= 15000) {
            clearInterval(iv);
            resolve(false);
          }
        }, 250);
      }).then(function (ok) { refreshPromise = null; return ok; });
      return refreshPromise;
    }
    try { localStorage.setItem(KEY_REFRESH_LOCK, JSON.stringify({ id: lockId, at: Date.now() })); } catch (e) {}
    /* Gia han khoa moi 3s trong luc refresh (fallback khong Web Locks)
     * de tab khac khong tuong khoa chet ma refresh tranh. */
    var lockHeartbeat = setInterval(function () {
      try {
        var cur = readLock();
        if (cur && cur.id === lockId) {
          localStorage.setItem(KEY_REFRESH_LOCK, JSON.stringify({ id: lockId, at: Date.now() }));
        }
      } catch (e) {}
    }, 3000);
    refreshPromise = doRefresh(rt, false)
      .then(function (ok) {
        clearInterval(lockHeartbeat);
        refreshPromise = null;
        try {
          var lock = readLock();
          if (lock && lock.id === lockId) localStorage.removeItem(KEY_REFRESH_LOCK);
        } catch (e) {}
        if (!ok) refreshCooldownUntil = Date.now() + 30000;
        return ok;
      });
    return refreshPromise;
  }

  /* Lay access token moi neu het han. CHI top-level refresh (refresh
   * token xoay vong); iframe muon token cua top qua getAccessToken
   * (top tu refresh khi can) — truoc day iframe api() khong co token
   * nao (accessToken rieng = null, refresh bi chan vi khong phai top)
   * nen moi call can dang nhap trong iframe deu 401 x2 (QA log delta/
   * full 401 lap xen full 200, 11/12). force=true: bo token cu, refresh
   * lai (dung khi API tra 401 du token chua het han theo dong ho). */
  function getAccessToken(force) {
    var top = topAuth();
    if (top && top.getAccessToken) return top.getAccessToken(force);
    if (!force && accessToken && Date.now() < accessExpiresAt - 30000) {
      return Promise.resolve(accessToken);
    }
    if (force) { accessToken = null; accessExpiresAt = 0; }
    return refresh().then(function () { return accessToken; });
  }

  /* Goi API. opts: {method, body, auth} — auth mac dinh true khi co token. */
  function api(path, opts) {
    opts = opts || {};
    var method = opts.method || 'GET';
    var useAuth = opts.auth !== false;
    /* Kiem tra version truoc khi luu/sua/xoa (anh chot 10/12): chi goi
     * /__version khi mo trang (INJECT trong serve.py luu vao
     * window.__marubatsuVersion) va truoc tac vu thay doi du lieu,
     * KHONG poll lien tuc. Neu frontend da co ban moi (file doi sau khi
     * mo trang) thi tai lai trang de lam viec tren ban moi thay vi gui
     * thay doi tu ban cu. Chi ap dung cho POST/PATCH/PUT/DELETE, khong
     * ap dung cho GET (doc du lieu). */
    function ensureFresh() {
      /* Chot 13/12 21:37: thao tac thuong KHONG goi version; chi
       * duong dong bo (nut Dong bo / timer 5 phut, opts.syncVersionCheck)
       * moi kiem /__version truoc khi push. */
      if (!opts.syncVersionCheck) return Promise.resolve();
      var baseline = window.__marubatsuVersion;
      /* Neu o trong iframe an (tab-shell): ban cua iframe khong tu goi
       * /__version (INJECT trong serve.py chi goi o tai lieu chinh) —
       * doc ban tu tai lieu chinh (top) de van kiem tra tuoi khi ghi. */
      if (!baseline && window !== window.top) {
        try { baseline = window.top.__marubatsuVersion; } catch (e) {}
      }
      if (!baseline) return Promise.resolve();
      return fetch('/__version', { cache: 'no-store' }).then(function (r) { return r.text(); }).then(function (t) {
        if (t !== baseline) {
          location.reload();
          return new Promise(function () {});
        }
      }).catch(function () { return Promise.resolve(); });
    }
    function doFetch(token) {
      var isForm = typeof FormData !== 'undefined' && opts.body instanceof FormData;
      var isBlob = typeof Blob !== 'undefined' && opts.body instanceof Blob;
      var headers = isForm ? {} : { 'Content-Type': 'application/json' };
      if (isBlob) headers = { 'Content-Type': opts.body.type || 'application/octet-stream' };
      if (opts.headers) {
        for (var hk in opts.headers) headers[hk] = opts.headers[hk];
      }
      if (token) headers['Authorization'] = 'Bearer ' + token;
      return fetch(apiBase() + path, {
        method: method,
        headers: headers,
        cache: opts.cache || 'default',
        keepalive: !!opts.keepalive,
        body: opts.body ? ((isForm || isBlob) ? opts.body : JSON.stringify(opts.body)) : undefined
      }).then(function (res) {
        if (res.status === 204) return null;
        return res.json().catch(function () { return {}; }).then(function (data) {
          if (!res.ok) {
            var err = new Error(errMessage(data, 'Có lỗi xảy ra (' + res.status + ').'));
            err.status = res.status;
            err.data = data;
            throw err;
          }
          return data;
        });
      });
    }
    if (!useAuth) return ensureFresh().then(function () { return doFetch(null); });
    return ensureFresh().then(function () {
      return getAccessToken().then(function (token) {
        return doFetch(token).catch(function (err) {
          if (err && err.status === 401 && storedRefresh()) {
            /* Token bi tu choi: ep refresh 1 lan (iframe thi top refresh
             * ho qua getAccessToken) roi thu lai dung 1 lan — khong lap
             * vo han. Khong co refresh token (guest) thi khong thu lai
             * cung 1 call khong token nhu cu (401 x2 vo ich). */
            return getAccessToken(true).then(function (fresh) {
              if (!fresh || fresh === token) throw err;
              return doFetch(fresh);
            });
          }
          throw err;
        });
      }).catch(function (err) {
        if (err instanceof TypeError) {
          throw new Error('Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại.');
        }
        throw err;
      });
    });
  }

  /* Nguoi dung hien tai (cache trong phien + localStorage). Iframe doc tu top.
   * Thu tu: bo nho JS -> localStorage (chi khi con refresh token) -> goi API.
   * Go API dung cache:'no-store' de trinh duyet khong luu HTTP cache (KHONG
   * dung SW/HTTP cache theo URL — se ro user nhu loi /sync/*). */
  var meRevalidated = false; // da kiem tra lai /auth/me nen trong document nay chua
  function currentUser() {
    var top = topAuth();
    if (top) return top.currentUser();
    var version = authStateVersion;
    if (meCache) return Promise.resolve(meCache);
    if (mePromise) return mePromise;
    var cached = readMeCache();
    if (cached) {
      meCache = cached;
      /* Tra cache ngay (khong chan nap hoc). Chi kiem tra lai
       * /auth/me o nen khi moc kiem tra truoc da qua 60s; ghi moc
       * truoc khi goi de reload lien tuc/offline khong ban lai.
       * Doi vai tro/ten thi cap nhat cache + vung auth. Loi thi giu
       * cache, khong pha trang. */
      if (!meRevalidated && Date.now() - readMeValidatedAt() >= ME_REVALIDATE_MS) {
        meRevalidated = true;
        markMeRevalidateAttempt();
        getAccessToken().then(function (token) {
          if (!token) return null;
          return api('/auth/me', { auth: true, cache: 'no-store' });
        }).then(function (u) {
          if (version !== authStateVersion) return;
          if (u && u.id) {
            var changed = JSON.stringify(u) !== JSON.stringify(meCache);
            meCache = u;
            writeMeCache(u);
            if (changed && typeof updateAuthArea === 'function') updateAuthArea();
          }
        }).catch(function () {});
      }
      return Promise.resolve(cached);
    }
    mePromise = getAccessToken().then(function (token) {
      if (!token) return null;
      return api('/auth/me', { auth: true, cache: 'no-store' }).then(function (u) {
        if (version !== authStateVersion) return null;
        meCache = u;
        writeMeCache(u);
        return u;
      }).catch(function () { return null; });
    }).then(function (u) {
      mePromise = null;
      return version === authStateVersion ? u : currentUser();
    });
    return mePromise;
  }

  /* ---- Cac thao tac auth ---- */
  function login(email, password) {
    return api('/auth/login', {
      method: 'POST', auth: false,
      body: { email: email, password: password, device_label: 'web',
              captcha: captchaValue() }
    }).then(function (data) { applyTokens(data); return data; });
  }
  /* Phien ban Chinh sach bao mat hien hanh (muc phap ly, anh chot 11/12):
   * form dang ky gui kem policy_version nay; trang /privacy-policy cung
   * hien "Phien ban 1.0". Khi chinh sach doi phien ban thi doi ca 2 cho
   * (hang nay + trang chinh sach) va hang CURRENT_POLICY_VERSION o Backend. */
  var POLICY_VERSION = '1.1';
  function register(name, email, password, opts) {
    opts = opts || {};
    return api('/auth/register', {
      method: 'POST', auth: false,
      body: { username: opts.username || '', name: name || null, email: email, password: password,
              captcha: captchaValue(),
              consent: opts.consent === true,
              policy_version: opts.policyVersion || POLICY_VERSION }
    });
  }
  function logout(redirectTo, opts) {
    var rt = storedRefresh();
    var done = function () {
      clearTokens();
      /* Dang xuat xoa cache SW theo tai khoan, tranh user sau thay
       * du lieu user truoc tren cung profile. */
      if (window.caches && caches.keys) {
        caches.keys().then(function (keys) {
          return Promise.all(keys.map(function (k) { return caches.delete(k); }));
        }).catch(function () {}).then(function () {
          if (redirectTo) window.location.href = redirectTo;
        });
      } else if (redirectTo) window.location.href = redirectTo;
    };
    if (!rt) { done(); return Promise.resolve(); }
    return api('/auth/logout', {
      method: 'POST', auth: false, body: { refresh_token: rt }
    }).catch(function (err) {
      if (!(opts && opts.throwOnError)) return undefined;
      throw err;
    }).then(done);
  }
  function logoutEverywhere() {
    return api('/auth/logout-everywhere', { method: 'POST' })
      .then(function (r) { clearTokens(); return r; });
  }
  function forgotPassword(email) {
    return api('/auth/forgot-password', {
      method: 'POST', auth: false, body: { email: email }
    });
  }
  function resetPassword(token, newPassword) {
    return api('/auth/reset-password', {
      method: 'POST', auth: false,
      body: { token: token, new_password: newPassword }
    });
  }
  /* Xac minh email (Đ6 ĐẢO LẠI 10/12 — đưa xác minh trở lại, SMTP thật):
   * bam link trong email -> GET /auth/verify-email?token=... de kich hoat.
   * Gui lai link: POST /auth/resend-verification {email}. */
  function verifyEmail(token) {
    return api('/auth/verify-email?token=' + encodeURIComponent(token), {
      method: 'GET', auth: false
    });
  }
  function resendVerification(email) {
    return api('/auth/resend-verification', {
      method: 'POST', auth: false, body: { email: email }
    });
  }
  /* Cho trang dang ky lang nghe socket doi xac minh xong (muc mail 3,
   * anh chot 11/12): sau khi dang ky xong, trang dang ky mo WebSocket
   * toi /auth/verify-wait?email=...; khi user bam link xac minh trong
   * mail, backend day message {"type":"verified","email":...} thi goi
   * onVerified (trang dang ky luu tai khoan vao sessionStorage roi sang
   * /login dien san — KHONG truyen mat khau qua URL).
   * HOP DONG SOCKET (FE gia dinh, Backend can trien khai theo — hien
   * Backend CHUA co endpoint nay):
   *   - URL: ws(s)://<api-host>/auth/verify-wait?email=<email>
   *     (ws:// khi trang http, wss:// khi trang https; port 8000 khi
   *     frontend chay :3000, cung origin khi production).
   *   - Message: JSON {"type":"verified","email":"..."}.
   * Neu socket loi/khong noi duoc thi im lang that bai — user van xac
   * minh bang link trong mail roi bam "Dang nhap" thu cong duoc. */
  function waitForVerification(email, onVerified) {
    try {
      var base = apiBase();
      var wsBase;
      if (base) {
        wsBase = base.replace(/^http/, 'ws');
      } else {
        wsBase = (window.location.protocol === 'https:' ? 'wss://' : 'ws://') + window.location.host;
      }
      var ws = new WebSocket(wsBase + '/auth/verify-wait?email=' + encodeURIComponent(email));
      ws.onmessage = function (ev) {
        try {
          var d = JSON.parse(ev.data);
          if (d && d.type === 'verified' && (!d.email || d.email === email)) {
            try { ws.close(); } catch (e) {}
            onVerified();
          }
        } catch (e) {}
      };
      ws.onerror = function () { try { ws.close(); } catch (e) {} };
      return ws;
    } catch (e) { return null; }
  }
  function changePassword(currentPassword, newPassword) {
    return api('/auth/change-password', {
      method: 'POST',
      body: { current_password: currentPassword, new_password: newPassword }
    }).then(function (r) { clearMeCache(); return r; }); // sua ho so: tai lai /auth/me lan sau
  }
  /* Xoa tai khoan (muc phap ly 2, anh chot lam truoc, Backend quyet
   * Q1–Q3 11/12): DELETE /auth/me, body { password } bat buoc, thanh
   * cong 204 No Content. 401 = mat khau sai (api() se thu refresh 1
   * lan roi moi tra loi — loi 401 van toi duoc cho goi). 403 = admin
   * cuoi cung (khong duoc xoa). Q1 xoa cung, Q2 bat nhap lai mat
   * khau, Q3 giu feedback an danh. */
  function deleteAccount(password) {
    return api('/auth/me', { method: 'DELETE', body: { password: password } });
  }
  function adminListUsers(offset, limit) {
    /* GET /auth/admin/users tra PageOut {items, total} (khong phai mang
       tran) — boc lay items de cac cho goi cu (renderRows, loadAll)
       nhan duoc mang nhu truoc. Khong truyen limit thi backend tra tat ca. */
    var q = '/auth/admin/users?offset=' + (offset || 0);
    if (limit) q += '&limit=' + limit;
    return api(q, {}).then(function (data) {
      if (Array.isArray(data)) return data;
      if (data && Array.isArray(data.items)) return data.items;
      return [];
    });
  }
  function adminCreateUser(data) {
    return api('/auth/admin/users', { method: 'POST', body: data });
  }
  function adminDeleteUser(userId) {
    return api('/auth/admin/users/' + userId, { method: 'DELETE' });
  }
  function adminSetRole(userId, role) {
    return api('/auth/admin/users/' + userId + '/role', {
      method: 'PATCH', body: { role: role }
    }).then(function (r) { clearMeCache(); return r; }); // doi vai tro: tai lai /auth/me lan sau
  }
  function adminSetActivated(userId, isActivated) {
    return api('/auth/admin/users/' + userId + '/activated', {
      method: 'PATCH', body: { is_activated: isActivated }
    });
  }

  /* ---- Quan tri Kho (tu vung) + danh muc (dung o trang Admin) ---- */
  function adminListCourses() {
    return api('/catalog/courses', {});
  }
  function adminListLessons(courseId) {
    return api('/catalog/courses/' + courseId + '/lessons?limit=100', {});
  }
  function adminListWords(lessonId, offset, limit) {
    return api('/catalog/lessons/' + lessonId + '/words?offset=' + (offset || 0) +
      '&limit=' + (limit || 100), {});
  }
  function adminListGrammar(lessonId, limit) {
    return api('/catalog/lessons/' + lessonId + '/grammar?limit=' + (limit || 100), {});
  }
  function adminUpdateKhoWord(wordId, data) {
    return api('/kho/words/' + wordId, { method: 'PATCH', body: data });
  }
  function adminSoftDeleteWord(wordId) {
    return api('/kho/words/' + wordId + '/soft-delete', { method: 'POST' });
  }
  function adminRestoreWord(wordId) {
    return api('/kho/words/' + wordId + '/restore', { method: 'POST' });
  }
  function adminDeleteWord(wordId) {
    return api('/kho/words/' + wordId, { method: 'DELETE' });
  }
  function adminCreateKhoWord(data) {
    /* POST /kho/words (201) — admin them tu vao Kho (nhom 1, giam doc
       giao 10/12 ~22:06: da co san tren VM). */
    return api('/kho/words', { method: 'POST', body: data });
  }
  function adminCreateGrammar(data) {
    /* POST /catalog/kho/grammar (201) — admin them diem ngu phap (nhom 2). */
    return api('/catalog/kho/grammar', { method: 'POST', body: data });
  }
  function adminUpdateGrammar(grammarId, data) {
    /* PATCH /catalog/kho/grammar/{id} — sua diem ngu phap (ghi de toan bo
       truong); gui is_deleted=false de khoi phuc diem da xoa mem. */
    return api('/catalog/kho/grammar/' + grammarId, { method: 'PATCH', body: data });
  }
  function adminDeleteGrammar(grammarId) {
    /* DELETE /catalog/kho/grammar/{id} — XOA MEM (tra GrammarPointOut voi
       is_deleted=true); khoi phuc qua PATCH is_deleted=false. */
    return api('/catalog/kho/grammar/' + grammarId, { method: 'DELETE' });
  }
  function adminListFoundations() {
    /* GET /kho/foundations — danh sach admin (PageOut {items, total});
       khong truyen limit thi tra tat ca. */
    return api('/kho/foundations', {});
  }
  function adminCreateFoundation(data) {
    /* POST /kho/foundations (201) — admin them kien thuc nen (nhom 3,
       giam doc giao 10/12 ~22:38: da co san tren VM, Code Business
       kiem live 12/12 + suite 263 passed). */
    return api('/kho/foundations', { method: 'POST', body: data });
  }
  function adminUpdateFoundation(foundationId, data) {
    /* PATCH /kho/foundations/{id} — PARTIAL (chi sua truong gui len,
       khac PATCH ngu phap ghi de toan bo); gui is_deleted=false de khoi
       phuc muc da xoa mem; example "" de xoa vi du, null thi giu nguyen
       (theo ghi chu cua Code Business). */
    return api('/kho/foundations/' + foundationId, { method: 'PATCH', body: data });
  }
  function adminDeleteFoundation(foundationId) {
    /* DELETE /kho/foundations/{id} — XOA MEM (tra FoundationOut voi
       is_deleted=true); khoi phuc qua PATCH is_deleted=false. */
    return api('/kho/foundations/' + foundationId, { method: 'DELETE' });
  }

  /* ---- Vung auth o header (layout.js ve <div id="authArea">) ---- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  /* Icon rieng tung muc dropdown profile (Chu tich giao 11/12). */
  var MENU_ICONS = {
    profile: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.6-6 8-6s8 2 8 6"/></svg>',
    feedback: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
    sync: '<svg id="syncIcon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/></svg>',
    logout: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="M16 17l5-5-5-5"/><path d="M21 12H9"/></svg>'
  };
  var KEY_LAST_SYNC = 'marubatsu-last-sync-at';
  function fmtSyncTime(ts) {
    var d = new Date(ts);
    function pad(n) { return (n < 10 ? '0' : '') + n; }
    return pad(d.getDate()) + '/' + pad(d.getMonth() + 1) + '/' + d.getFullYear() +
      ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
  }
  function lastSyncText() {
    try {
      var ts = Number(localStorage.getItem(KEY_LAST_SYNC) || 0);
      if (ts > 0) return 'Đồng bộ lần cuối: ' + fmtSyncTime(ts);
    } catch (e) {}
    return '';
  }
  /* Cap nhat dong "Dong bo lan cuoi" trong dropdown ngay khi dong bo
   * xong (su kien tu sync-modal), khong can reload/mo lai menu. */
  function refreshSyncStatus() {
    var el = document.getElementById('syncStatus');
    if (el && lastSyncText()) {
      el.textContent = lastSyncText();
      el.classList.remove('hidden');
    }
  }
  if (!window.__marubatsuLastSyncListener) {
    window.__marubatsuLastSyncListener = true;
    window.addEventListener('marubatsu:last-sync', refreshSyncStatus);
  }
  function initialOf(user) {
    var name = (user && user.name) || (user && user.username) || '?';
    return name.trim().charAt(0).toUpperCase() || '?';
  }
  /* Sua ho so (ten hien thi/avatar) o cung tab: storage event khong
   * ban trong tab dang ghi nen header khong tu ve lai. Ham nay gop
   * patch vao cache user (bo nho + localStorage) roi ve lai vung
   * auth ngay, khong can reload. Iframe tab-shell uy quyen top. */
  function updateCachedUser(patch) {
    var top = topAuth();
    if (top && top.updateCachedUser) return top.updateCachedUser(patch);
    if (!patch || typeof patch !== 'object') return null;
    var base = meCache || readMeCache();
    if (!base) return null;
    var merged = {};
    for (var k in base) merged[k] = base[k];
    for (var k2 in patch) merged[k2] = patch[k2];
    meCache = merged;
    writeMeCache(merged);
    if (typeof updateAuthArea === 'function') updateAuthArea();
    return merged;
  }
  /* Dang xuat/dang nhap o tab khac cap nhat ngay tab nay. Refresh token
   * xoay vong (gia tri cu -> gia tri moi) khong phai dang nhap/xuat nen
   * khong ve lai vung auth; chi xu ly khi token xuat hien/bien mat,
   * cache user doi, hoac access token dung chung bi xoa. */
  window.addEventListener('storage', function (e) {
    if (e.key === KEY_ACCESS_SHARED) {
      authStateVersion += 1;
      if (!e.newValue) {
        accessToken = null;
        accessExpiresAt = 0;
        try { sessionStorage.removeItem(KEY_ACCESS); } catch (err) {}
      } else {
        var shared = readSharedAccess();
        if (shared) {
          accessToken = shared.token;
          accessExpiresAt = shared.expiresAt;
        }
      }
      return;
    }
    var refreshAppeared = e.key === KEY_REFRESH && !e.oldValue && !!e.newValue;
    var refreshRemoved = e.key === KEY_REFRESH && !!e.oldValue && !e.newValue;
    if (e.key !== KEY_ME && !refreshAppeared && !refreshRemoved && e.key !== null) return;
    authStateVersion += 1;
    meCache = null;
    mePromise = null;
    meRevalidated = false;
    if (refreshRemoved || e.key === null) {
      accessToken = null;
      accessExpiresAt = 0;
      try { sessionStorage.removeItem(KEY_ACCESS); } catch (err) {}
    }
    if (typeof updateAuthArea === 'function') updateAuthArea();
  });
  function updateAuthArea() {
    var area = document.getElementById('authArea');
    var adminLink = document.getElementById('adminNavLink');
    /* Tab Quan tri o sidebar: chi hien khi role admin (an mac dinh).
       Sidebar chi co o layout chung; trang doc lap khong co adminLink
       nen ham nay khong lam gi o do. */
    function toggleAdminLink(user) {
      if (!adminLink) return;
      var role = (user && user.role) || 'user';
      var canManage = role === 'admin' || role === 'manager';
      adminLink.classList.toggle('hidden', !canManage);
      adminLink.classList.toggle('flex', canManage);
      var label = adminLink.querySelector('.side-label');
      if (label) label.textContent = role === 'manager' ? 'Quản lý nội dung' : 'Quản trị';
    }
    function wireAvatarMenu() {
      var btn = document.getElementById('avatarBtn');
      var menu = document.getElementById('avatarMenu');
      var syncBtn = document.getElementById('syncBtn');
      var syncStatus = document.getElementById('syncStatus');
      var logoutBtn = document.getElementById('logoutBtn');
      var feedbackMenuBtn = document.getElementById('feedbackMenuBtn');
      if (feedbackMenuBtn) {
        feedbackMenuBtn.addEventListener('click', function () {
          var menu = document.getElementById('avatarMenu');
          if (menu) menu.classList.add('hidden');
          var btn = document.getElementById('avatarBtn');
          if (btn) { btn.setAttribute('aria-expanded', 'false'); btn.focus(); }
          if (typeof window.MarubatsuOpenFeedback === 'function') window.MarubatsuOpenFeedback();
        });
      }
      if (syncStatus && lastSyncText()) {
        syncStatus.textContent = lastSyncText();
        syncStatus.classList.remove('hidden');
      }
      var logoutBusy = false;
      var logoutStatus = document.getElementById('logoutStatus');
      var logoutOriginalHtml = logoutBtn ? logoutBtn.innerHTML : '';
      function setLogoutBusy(busy, error) {
        logoutBusy = busy;
        if (menu) menu.setAttribute('aria-busy', busy ? 'true' : 'false');
        if (logoutBtn) {
          logoutBtn.disabled = true;
          logoutBtn.setAttribute('aria-busy', busy ? 'true' : 'false');
          if (busy) {
            if (!document.getElementById('logoutSpinStyle')) {
              var st = document.createElement('style');
              st.id = 'logoutSpinStyle';
              st.textContent = '@keyframes marubatsu-logout-spin{to{transform:rotate(360deg)}}' +
                '@media (prefers-reduced-motion: reduce){.logoutSpinner{animation:none!important}}';
              document.head.appendChild(st);
            }
            logoutBtn.innerHTML = '<span class="logoutSpinner" aria-hidden="true" style="width:16px;height:16px;flex:none;border:2px solid currentColor;border-top-color:transparent;border-radius:9999px;animation:marubatsu-logout-spin .8s linear infinite"></span><span>Đang đăng xuất…</span>';
          } else {
            logoutBtn.innerHTML = logoutOriginalHtml;
            logoutBtn.disabled = false;
          }
        }
        if (syncBtn) syncBtn.disabled = true;
        if (feedbackMenuBtn) feedbackMenuBtn.disabled = true;
        if (btn) btn.disabled = busy;
        if (!busy) {
          if (syncBtn) syncBtn.disabled = false;
          if (feedbackMenuBtn) feedbackMenuBtn.disabled = false;
        }
        var profileLink = menu ? menu.querySelector('a[href="/profile"]') : null;
        if (profileLink) {
          profileLink.setAttribute('aria-disabled', busy ? 'true' : 'false');
          profileLink.tabIndex = busy ? -1 : 0;
          profileLink.style.pointerEvents = busy ? 'none' : '';
          profileLink.style.opacity = busy ? '.55' : '';
        }
        if (logoutStatus) {
          logoutStatus.className = 'px-4 py-2 text-xs ' + (error
            ? 'text-red-600 dark:text-red-400' : 'text-gray-500 dark:text-gray-400');
          logoutStatus.setAttribute('role', error ? 'alert' : 'status');
          logoutStatus.textContent = error
            ? 'Chưa đăng xuất được · thử lại'
            : (busy ? 'Đang đăng xuất…' : '');
          if (!busy && !error) logoutStatus.classList.add('hidden');
        }
      }
      if (logoutBtn) {
        logoutBtn.addEventListener('click', function () {
          if (logoutBusy) return;
          setLogoutBusy(true, false);
          logout('/login', { throwOnError: true }).catch(function () {
            setLogoutBusy(false, true);
            logoutBtn.focus();
          });
        });
      }
      if (!btn || !menu) return;
      function closeMenu(returnFocus) {
        if (logoutBusy) return;
        menu.classList.add('hidden');
        btn.setAttribute('aria-expanded', 'false');
        if (returnFocus) btn.focus();
      }
      function avatarMenuItems() {
        return Array.prototype.slice.call(menu.querySelectorAll(
          '[role="menuitem"]:not([disabled]):not([aria-disabled="true"])'));
      }
      function focusAvatarMenuItem(index) {
        var items = avatarMenuItems();
        if (!items.length) return;
        var i = ((index % items.length) + items.length) % items.length;
        items[i].focus();
      }
      /* Click trong iframe cua tab-shell khong noi len document goc
         (iframe chi chuyen tiep click tren link tab) nen phai gan
         listener truc tiep vao document cua moi iframe de dong menu
         khi bam ra ngoai. Iframe tai dong nen gan lai moi lan mo menu. */
      function closeOnIframeClick() {
        var frames = document.querySelectorAll('iframe');
        for (var i = 0; i < frames.length; i++) {
          try {
            var doc = frames[i].contentDocument;
            if (doc && !doc.__avatarMenuListener) {
              doc.__avatarMenuListener = true;
              doc.addEventListener('click', function () { closeMenu(); }, true);
            }
          } catch (e) {}
        }
      }
      function openMenu() {
        refreshSyncStatus();
        menu.classList.remove('hidden');
        btn.setAttribute('aria-expanded', 'true');
        closeOnIframeClick();
      }
      /* Profile la view tab-shell: bam Ho so khong tai lai trang nen
         menu phai tu dong (truoc day dieu huong day du tu dong). */
      var profileLink = menu.querySelector('a[href="/profile"]');
      if (profileLink) profileLink.addEventListener('click', function (e) {
        if (logoutBusy) { e.preventDefault(); return; }
        closeMenu();
      });
      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        if (menu.classList.contains('hidden')) openMenu(); else closeMenu(false);
      });
      /* Ban phim theo mau menu: mui ten xuong/len mo menu va vao muc
       * dau/cuoi; trong menu mui ten/Home/End di chuyen, Escape dong va
       * tra focus ve avatar, Tab dong de focus di tiep ra ngoai. */
      btn.addEventListener('keydown', function (e) {
        if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
        e.preventDefault();
        openMenu();
        focusAvatarMenuItem(e.key === 'ArrowDown' ? 0 : -1);
      });
      menu.addEventListener('keydown', function (e) {
        var items = avatarMenuItems();
        var idx = items.indexOf(document.activeElement);
        if (e.key === 'Escape') {
          e.preventDefault();
          e.stopPropagation();
          closeMenu(true);
        } else if (e.key === 'ArrowDown') {
          e.preventDefault();
          focusAvatarMenuItem(idx + 1);
        } else if (e.key === 'ArrowUp') {
          e.preventDefault();
          focusAvatarMenuItem(idx - 1);
        } else if (e.key === 'Home') {
          e.preventDefault();
          focusAvatarMenuItem(0);
        } else if (e.key === 'End') {
          e.preventDefault();
          focusAvatarMenuItem(-1);
        } else if (e.key === 'Tab') {
          closeMenu(false);
        }
      });
      menu.addEventListener('focusout', function (e) {
        if (e.relatedTarget &&
            (menu.contains(e.relatedTarget) || btn.contains(e.relatedTarget))) return;
        closeMenu(false);
      });
      /* Capture phase: chay TRUOC stopPropagation() cua cac nut tren trang
         (vd nut loc cua Tra cuu) nen bam ra ngoai luon dong duoc menu. */
      document.addEventListener('click', function (e) {
        if (menu.classList.contains('hidden')) return;
        if (menu.contains(e.target) || btn.contains(e.target)) return;
        closeMenu();
      }, true);
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && !menu.classList.contains('hidden')) closeMenu(true);
      });
      if (syncBtn) {
        syncBtn.addEventListener('click', function () {
          /* Chi goi module sync-modal that (check truoc khi push): module
             chua nap xong thi CHO MarubatsuSyncModalReady, khong fallback
             iframe Hoc pushNow skipCheck (push truoc khi nguoi dung chon). */
          syncBtn.disabled = true;
          var syncIcon = document.getElementById('syncIcon');
          if (syncIcon) {
            syncIcon.style.transition = 'transform 0.8s linear';
            syncIcon.style.animation = 'marubatsu-sync-spin 0.8s linear infinite';
            if (!document.getElementById('syncSpinStyle')) {
              var st = document.createElement('style');
              st.id = 'syncSpinStyle';
              st.textContent = '@keyframes marubatsu-sync-spin{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}' +
                '@media (prefers-reduced-motion: reduce){#syncIcon{animation:none!important;transition:none!important}}';
              document.head.appendChild(st);
            }
          }
          if (syncStatus) {
            syncStatus.textContent = 'Đang đồng bộ…';
            syncStatus.classList.remove('hidden');
          }
          var ready = (window.MarubatsuSyncModal && window.MarubatsuSyncModal.__real)
            ? Promise.resolve(window.MarubatsuSyncModal)
            : (window.MarubatsuSyncModalReady || Promise.resolve(null));
          Promise.resolve(ready).then(function (m) {
            if (!m || !m.__real || typeof m.syncNow !== 'function') {
              return { loggedIn: true, skipped: true, moduleMissing: true };
            }
            return m.syncNow({ notify: true });
          }).then(function (res) {
            res = res || {};
            if (syncStatus) {
              if (res.loggedIn === false) {
                syncStatus.textContent = 'Cần đăng nhập để đồng bộ.';
              } else if (res.pushed > 0) {
                try { localStorage.setItem(KEY_LAST_SYNC, String(Date.now())); } catch (e) {}
                syncStatus.textContent = 'Đã đồng bộ ' + res.pushed + ' mục · ' + lastSyncText();
              } else if (res.moduleMissing) {
                syncStatus.textContent = 'Đang tải đồng bộ · thử lại sau';
              } else if (res.fullFailed) {
                syncStatus.textContent = 'Chưa kiểm tra được · sẽ thử lại';
              } else if (res.modal) {
                syncStatus.textContent = res.choice === 'logout' ? 'Đã đăng xuất.'
                  : res.choice === 'later' ? 'Đã để sau'
                  : 'Đã xử lý đồng bộ.';
              } else if (res.skipped422) {
                syncStatus.textContent = 'Đồng bộ lỗi · tiến độ vẫn còn';
              } else {
                try { localStorage.setItem(KEY_LAST_SYNC, String(Date.now())); } catch (e) {}
                syncStatus.textContent = 'Không có gì mới · ' + lastSyncText();
              }
            }
          }).catch(function () {
            if (syncStatus) syncStatus.textContent = 'Đồng bộ lỗi · tiến độ vẫn còn';
          }).then(function () {
            syncBtn.disabled = false;
            var icon = document.getElementById('syncIcon');
            if (icon) icon.style.animation = '';
          });
        });
      }
    }
    var version = authStateVersion;
    return currentUser().then(function (user) {
      if (version !== authStateVersion) return updateAuthArea();
      toggleAdminLink(user);
      /* Gop y: da dang nhap dung muc trong dropdown profile; khach
         dung nut o footer (Chu tich chot 12/12). Chi mot loi vao
         theo trang thai dang nhap, khong trung. */
      var footerFeedback = document.getElementById('feedbackFooterBtn');
      if (footerFeedback) {
        footerFeedback.classList.toggle('hidden', !!user);
        footerFeedback.classList.toggle('inline-flex', !user);
      }
      if (!area) return user;
      if (!user) {
        area.innerHTML = '<a href="/login" class="flex items-center justify-center h-9 px-3 rounded-full bg-brand text-white text-sm font-semibold shrink-0">Đăng nhập</a>';
        return user;
      }
      /* Dropdown avatar (anh dan 12:35): bam avatar mo menu co muc
         Profile + nut Sync. Bam Profile vao /profile (khong bam anh
         de vao nhu truoc). Nut Sync goi MarubatsuStudySync.pushNow
         cua trang Hoc (POST /sync/push), hien trang thai that. */
      area.innerHTML = '<div class="relative">' +
        '<button type="button" id="avatarBtn" aria-haspopup="menu" aria-expanded="false" aria-controls="avatarMenu" aria-label="Mở menu tài khoản" title="' +
        esc(user.name || (user.username ? '@' + user.username : '')) +
        '" class="flex items-center justify-center w-9 h-9 rounded-full bg-brand text-white font-semibold text-base shrink-0 overflow-hidden">' +
        (user.avatar_url
          ? '<img alt="Ảnh đại diện" width="64" height="64" class="w-full h-full object-cover" src="' + esc(user.avatar_url) + '" onerror="this.parentNode.textContent=\'' + esc(initialOf(user)) + '\'">'
          : esc(initialOf(user))) + '</button>' +
        '<div id="avatarMenu" role="menu" aria-label="Menu tài khoản" class="hidden absolute right-0 top-11 w-56 rounded-xl bg-white dark:bg-[#1C1C1E] border border-gray-200 dark:border-white/10 shadow-lg z-50 py-1">' +
        '<a href="/profile" role="menuitem" class="flex items-center gap-2.5 px-4 py-2.5 text-sm font-medium hover:bg-gray-100 dark:hover:bg-white/5" style="min-height:44px">' + MENU_ICONS.profile + 'Hồ sơ</a>' +
        ((user.role === 'manager' || user.role === 'admin')
          ? '<a href="/admin" role="menuitem" class="flex items-center gap-2.5 px-4 py-2.5 text-sm font-medium hover:bg-gray-100 dark:hover:bg-white/5" style="min-height:44px">' + MENU_ICONS.profile + (user.role === 'manager' ? 'Quản lý nội dung' : 'Quản trị') + '</a>'
          : '') +
        '<button type="button" id="syncBtn" role="menuitem" class="w-full flex items-center gap-2.5 px-4 py-2.5 text-sm font-medium text-left hover:bg-gray-100 dark:hover:bg-white/5 disabled:opacity-50" style="min-height:44px">' + MENU_ICONS.sync + 'Đồng bộ</button>' +
        '<p id="syncStatus" class="hidden px-4 py-2 text-xs text-gray-500 dark:text-gray-400"></p>' +
        '<button type="button" id="feedbackMenuBtn" role="menuitem" class="w-full flex items-center gap-2.5 px-4 py-2.5 text-sm font-medium text-left hover:bg-gray-100 dark:hover:bg-white/5" style="min-height:44px">' + MENU_ICONS.feedback + '<span>Góp ý<span class="block text-xs font-normal text-gray-500 dark:text-gray-400">Báo lỗi hoặc đề xuất</span></span></button>' +
        '<button type="button" id="logoutBtn" role="menuitem" aria-describedby="logoutStatus" class="w-full flex items-center gap-2.5 px-4 py-2.5 text-sm font-medium text-left text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/10 border-t border-gray-100 dark:border-white/5 disabled:opacity-70 disabled:cursor-wait" style="min-height:44px">' + MENU_ICONS.logout + '<span>Đăng xuất</span></button>' +
        '<p id="logoutStatus" class="hidden px-4 py-2 text-xs text-gray-500 dark:text-gray-400" aria-live="polite"></p>' +
        '</div></div>';
      wireAvatarMenu();
      /* Viec dong bo cho (banner/modal 2 buoc): gan cham vang avatar +
         the viec cho tren cung dropdown neu module sync da biet pending. */
      try {
        if (window.MarubatsuSyncModal && window.MarubatsuSyncModal.__real &&
            typeof window.MarubatsuSyncModal.refreshPendingUI === 'function') {
          window.MarubatsuSyncModal.refreshPendingUI();
        }
      } catch (e) {}
      return user;
    });
  }

  /* next/return hop le: chi duong dan cung origin, khong open redirect,
   * khong quay lai /login|/register (tranh vong lap). */
  function safeNextUrl(fallback) {
    var fb = fallback || '/';
    try {
      var q = new URLSearchParams(window.location.search);
      var raw = q.get('next') || q.get('return') || q.get('returnUrl') || q.get('redirect');
      if (!raw) return fb;
      raw = String(raw).trim();
      if (!raw || raw.charAt(0) !== '/' || raw.charAt(1) === '/' ||
          raw.charAt(1) === '\\' || /[\u0000-\u0020\\]/.test(raw)) return fb;
      var u = new URL(raw, window.location.origin);
      if (u.origin !== window.location.origin) return fb;
      var p = u.pathname.replace(/\/+$/, '') || '/';
      if (p === '/login' || p === '/register' ||
          p === '/dang-nhap.html' || p === '/dang-ky.html') return fb;
      return u.pathname + u.search + u.hash;
    } catch (e) { return fb; }
  }
  function isAuthPage() {
    var p = (window.location.pathname || '').replace(/\/+$/, '') || '/';
    return p === '/login' || p === '/register' ||
      p === '/dang-nhap.html' || p === '/dang-ky.html';
  }
  /* Xac minh phien that (khong tin cache me): het han -> null de hien form. */
  function verifySession() {
    if (!storedRefresh() && !accessToken) return Promise.resolve(null);
    return getAccessToken().then(function (token) {
      if (!token) return null;
      return api('/auth/me', { auth: true, cache: 'no-store' });
    }).then(function (u) {
      if (u && u.id) { meCache = u; writeMeCache(u); return u; }
      return null;
    }).catch(function () { return null; });
  }
  var authRedirectPromise = null;
  function redirectIfAuthenticated() {
    if (!isAuthPage() || !isTop()) return Promise.resolve(false);
    if (authRedirectPromise) return authRedirectPromise;
    authRedirectPromise = verifySession().then(function (user) {
      if (!user) return false;
      window.location.replace(safeNextUrl('/'));
      return true;
    });
    return authRedirectPromise;
  }

  /* Chan trang can dang nhap: chua dang nhap -> ve /login?next=... */
  function requireAuth() {
    return currentUser().then(function (user) {
      if (user) return user;
      var next = window.location.pathname + window.location.search;
      window.location.href = '/login?next=' + encodeURIComponent(next);
      return null;
    });
  }
  function requireAdmin() {
    return requireAuth().then(function (user) {
      if (!user) return null;
      if ((user.role || 'user') !== 'admin') {
        var err = new Error('Tài khoản này không có quyền quản trị.');
        err.status = 403;
        throw err;
      }
      return user;
    });
  }

  /* Auth gate (Chủ tịch dặn 11/12 ~13:07): đợi /auth/me xong rồi mới
   * hiện layout — layout.js đã ẩn body từ <head> (class auth-gate);
   * ở đây gỡ class khi vùng auth đã cập nhật xong (icon profile đúng
   * trạng thái ngay từ đầu, không nháy sai). Timeout 3s: nếu /auth/me
   * chậm/kẹt thì vẫn hiện trang (vùng auth mặc định có thể nháy sửa
   * sau — chấp nhận được cho trường hợp chậm; trang không bao giờ
   * kẹt trắng). */
  var GATE_TIMEOUT_MS = 3000;
  var authReadyPromise = null;
  function releaseAuthGate() {
    try { document.documentElement.classList.remove('auth-gate'); } catch (e) {}
  }
  function autoInit() {
    var run = function () {
      if (isAuthPage()) {
        /* Giu auth-gate (an form) toi khi biet phien: da dang nhap thi
         * replace ve trang chu/next, khach/het phien moi hien form. */
        authReadyPromise = redirectIfAuthenticated().then(function (redirected) {
          if (redirected) return null;
          return updateAuthArea();
        });
        authReadyPromise.then(releaseAuthGate, releaseAuthGate);
        setTimeout(releaseAuthGate, 8000);
        return;
      }
      authReadyPromise = updateAuthArea();
      if (authReadyPromise && authReadyPromise.then) {
        authReadyPromise.then(releaseAuthGate, releaseAuthGate);
      } else {
        releaseAuthGate();
      }
      setTimeout(releaseAuthGate, GATE_TIMEOUT_MS);
    };
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', run);
    } else {
      run();
    }
  }
  /* Promise chờ /auth/me lần đầu xong (user hoặc null) — trang Học
   * (Trưởng phòng Sửa UI - Minh) chờ promise này trước khi gọi
   * /sync/full (Việc 71). */
  function ready() {
    if (authReadyPromise) return authReadyPromise;
    return currentUser().then(function (u) { return u; });
  }

  window.MarubatsuAuth = {
    api: api,
    login: login,
    register: register,
    POLICY_VERSION: POLICY_VERSION,
    logout: logout,
    logoutEverywhere: logoutEverywhere,
    forgotPassword: forgotPassword,
    resetPassword: resetPassword,
    verifyEmail: verifyEmail,
    resendVerification: resendVerification,
    waitForVerification: waitForVerification,
    captchaChallengeUrl: captchaChallengeUrl,
    captchaValue: captchaValue,
    isSecureContext: isSecureContext,
    ensureFallbackCaptcha: ensureFallbackCaptcha,
    resetCaptcha: resetCaptcha,
    changePassword: changePassword,
    deleteAccount: deleteAccount,
    clearTokens: clearTokens,
    adminListUsers: adminListUsers,
    adminCreateUser: adminCreateUser,
    adminDeleteUser: adminDeleteUser,
    adminSetRole: adminSetRole,
    adminSetActivated: adminSetActivated,
    adminListCourses: adminListCourses,
    adminListLessons: adminListLessons,
    adminListWords: adminListWords,
    adminListGrammar: adminListGrammar,
    adminUpdateKhoWord: adminUpdateKhoWord,
    adminSoftDeleteWord: adminSoftDeleteWord,
    adminRestoreWord: adminRestoreWord,
    adminDeleteWord: adminDeleteWord,
    adminCreateKhoWord: adminCreateKhoWord,
    adminCreateGrammar: adminCreateGrammar,
    adminUpdateGrammar: adminUpdateGrammar,
    adminDeleteGrammar: adminDeleteGrammar,
    adminListFoundations: adminListFoundations,
    adminCreateFoundation: adminCreateFoundation,
    adminUpdateFoundation: adminUpdateFoundation,
    adminDeleteFoundation: adminDeleteFoundation,
    currentUser: currentUser,
    getAccessToken: getAccessToken,
    ready: ready,
    invalidateMe: invalidateMe,
    requireAuth: requireAuth,
    safeNextUrl: safeNextUrl,
    redirectIfAuthenticated: redirectIfAuthenticated,
    requireAdmin: requireAdmin,
    updateAuthArea: updateAuthArea,
    updateCachedUser: updateCachedUser,
    hasRefreshToken: function () { return !!storedRefresh(); }
  };
  autoInit();
})();

/* Kiem tra mat khau dung chung (Chu tich duyet 12/12): khong liet ke
 * sau loi; khi go chi bao MOT loi dau tien theo thu tu du 8 ky tu ->
 * chu hoa -> chu thuong -> chu so -> ky tu dac biet -> nhap lai khop.
 * Loi chu cuc nho nghieng do ngay tren o nhap; vien do khi chua dat,
 * xanh khi dat. Dung cho Dang ky/Profile/dat lai mat khau. */
(function () {
  function attach() {
    var fields = document.querySelectorAll('input[autocomplete="new-password"]');
    if (!fields.length) return;
    var pw = fields[0];
    var pw2 = fields.length > 1 ? fields[1] : null;
    if (document.getElementById('pwRules')) return;
    var box = document.createElement('p');
    box.id = 'pwRules';
    box.className = 'hidden text-red-600 dark:text-red-400';
    box.setAttribute('aria-live', 'polite');
    box.style.cssText = 'position:absolute;right:0;top:2px;max-width:68%;' +
      'font-size:11px;line-height:1.2;font-style:italic;text-align:right;' +
      'white-space:nowrap;pointer-events:none;';
    if (pw.parentElement &&
        window.getComputedStyle(pw.parentElement).position === 'static') {
      pw.parentElement.style.position = 'relative';
    }
    pw.insertAdjacentElement('beforebegin', box);
    var touched = !!(pw.value || (pw2 && pw2.value));
    function passwordError() {
      var v = pw.value;
      if (v.length < 8) return 'Ít nhất 8 ký tự';
      if (!/[A-Z]/.test(v)) return 'Cần có chữ hoa';
      if (!/[a-z]/.test(v)) return 'Cần có chữ thường';
      if (!/[0-9]/.test(v)) return 'Cần có chữ số';
      if (!/[^A-Za-z0-9]/.test(v)) return 'Cần có ký tự đặc biệt';
      return '';
    }
    function firstError() {
      var err = passwordError();
      if (err) return err;
      if (pw2 && pw2.value.length > 0 && pw2.value !== pw.value) {
        return 'Nhập lại chưa khớp';
      }
      return '';
    }
    function setBorder(input, state) {
      if (!input) return;
      input.style.borderColor = state === 'ok' ? '#16a34a'
        : state === 'error' ? '#dc2626' : '';
      if (state) input.setAttribute('aria-invalid', state === 'error' ? 'true' : 'false');
      else input.removeAttribute('aria-invalid');
    }
    function render() {
      if (!touched) {
        box.classList.add('hidden');
        box.textContent = '';
        setBorder(pw, '');
        setBorder(pw2, '');
        return;
      }
      var err = firstError();
      setBorder(pw, err ? 'error' : 'ok');
      if (pw2) {
        setBorder(pw2, !pw2.value ? ''
          : pw2.value === pw.value && !passwordError() ? 'ok' : 'error');
      }
      if (!err) {
        box.classList.add('hidden');
        box.textContent = '';
        return;
      }
      box.textContent = '✗ ' + err;
      box.classList.remove('hidden');
    }
    function onInput() { touched = true; render(); }
    pw.addEventListener('input', onInput);
    if (pw2) pw2.addEventListener('input', onInput);
    render();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', attach);
  } else { attach(); }
})();

/* Modal dong bo dung chung toan trang (Chu tich): logic buoc 6 nam o
 * assets/sync-modal.js, auth.js (nap moi trang) chi nap module do va
 * phoi MOT API window.MarubatsuSyncModal {check, syncNow, isOpen}.
 * Chi document top mo modal (module tu chan iframe), chua chon thi
 * chuyen tab/tai lai check() hien lai. Trang Hoc nap san sync-modal.js
 * (defer) nen loader thay module that thi chi goi check. */
(function () {
  if (window !== window.top) return;
  var readyResolve;
  var authScriptSrc = (document.currentScript && document.currentScript.src) || '';
  window.MarubatsuSyncModalReady = new Promise(function (r) { readyResolve = r; });
  function runCheck() {
    readyResolve(window.MarubatsuSyncModal || null);
    if (window.MarubatsuSyncModal && window.MarubatsuSyncModal.check) {
      window.MarubatsuSyncModal.check();
    }
  }
  function start() {
    if (window.MarubatsuSyncModal && window.MarubatsuSyncModal.__real) { runCheck(); return; }
    var s = document.createElement('script');
    s.src = authScriptSrc
      ? authScriptSrc.replace(/auth(\.[0-9a-f]{12})?\.js(\?.*)?$/, 'sync-modal.js')
      : 'assets/sync-modal.js';
    s.onload = runCheck;
    s.onerror = function () { readyResolve(null); };
    document.head.appendChild(s);
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start);
  } else { start(); }
})();

/* Tai khoan cu needs_username_setup: nhac dat username rieng qua
 * PATCH /auth/me/username o Ho so, khong hien email lam username.
 * Port tu cay marubatsu-username-setup 148a47c; dung inline style vi
 * class Tailwind runtime khong co trong app.css build. Khong hien o
 * /profile (da co form doi username), dong duoc trong phien. */
(function () {
  function check() {
    try {
      if (window !== window.top) return;
      if (location.pathname === '/profile') return;
      if (sessionStorage.getItem('usernameSetupDismissed')) return;
      var me = JSON.parse(localStorage.getItem('marubatsu-me') || 'null');
      if (!me || !me.needs_username_setup) return;
      if (document.getElementById('usernameSetupBanner')) return;
      var bar = document.createElement('div');
      bar.id = 'usernameSetupBanner';
      bar.setAttribute('role', 'status');
      bar.style.cssText = 'position:fixed;left:50%;transform:translateX(-50%);' +
        'bottom:calc(' + (window.innerWidth < 768 ? '132px' : '84px') + ' + env(safe-area-inset-bottom,0px));z-index:60;' +
        'background:#2F4B7C;color:#fff;border-radius:999px;padding:5px 8px 5px 14px;min-height:36px;' +
        'box-shadow:0 8px 24px rgba(15,23,42,.25);font-size:14px;' +
        'display:flex;align-items:center;gap:12px;width:min(92vw,480px);box-sizing:border-box';
      var text = document.createElement('span');
      text.style.flex = '1';
      text.textContent = 'Đặt tên đăng nhập riêng cho tài khoản.';
      var link = document.createElement('a');
      link.href = '/profile';
      link.textContent = 'Đặt ngay';
      link.className = 'mb-notify-action';
      link.style.cssText = 'font-weight:700;text-decoration:underline;color:#fff;flex:none;display:inline-flex;align-items:center;padding:5px 8px;';
      var close = document.createElement('button');
      close.type = 'button';
      close.textContent = '×';
      close.setAttribute('aria-label', 'Đóng nhắc đặt tên đăng nhập');
      /* X vung cham 44x44, margin doc am de thanh 1 hang van gon
       * 36px khong phinh cao vi nut. */
      close.style.cssText = 'background:none;border:0;color:#fff;font-size:18px;' +
        'line-height:1;cursor:pointer;padding:0;flex:none;width:44px;height:44px;' +
        'margin:-4px 0;display:grid;place-items:center;border-radius:50%';
      close.addEventListener('click', function () {
        try { sessionStorage.setItem('usernameSetupDismissed', '1'); } catch (e) {}
        bar.remove();
      });
      bar.appendChild(text);
      bar.appendChild(link);
      bar.appendChild(close);
      document.body.appendChild(bar);
    } catch (e) {}
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', check);
  } else { check(); }
})();
