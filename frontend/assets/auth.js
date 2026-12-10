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
  var accessToken = null;
  var accessExpiresAt = 0; // ms epoch
  var refreshPromise = null;
  var meCache = null;
  var mePromise = null;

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

  function applyTokens(data) {
    accessToken = data.access_token || null;
    accessExpiresAt = data.access_expires_at
      ? Date.parse(data.access_expires_at) : 0;
    if (data.refresh_token) {
      try { localStorage.setItem(KEY_REFRESH, data.refresh_token); } catch (e) {}
    }
    meCache = null;
    mePromise = null;
  }
  function clearTokens() {
    accessToken = null;
    accessExpiresAt = 0;
    meCache = null;
    mePromise = null;
    try { localStorage.removeItem(KEY_REFRESH); } catch (e) {}
  }
  function storedRefresh() {
    try { return localStorage.getItem(KEY_REFRESH); } catch (e) { return null; }
  }

  /* Lay access token moi neu het han (chi top-level refresh). */
  function refresh() {
    if (!isTop()) return Promise.resolve(false);
    if (refreshPromise) return refreshPromise;
    var rt = storedRefresh();
    if (!rt) return Promise.resolve(false);
    refreshPromise = fetch(apiBase() + '/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: rt })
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
        if (storedRefresh() !== rt) { return false; }
        clearTokens(); return false;
      }
      if (!res.ok) { return false; }
      return res.json().then(function (data) { applyTokens(data); return true; });
    }).catch(function () { return false; })   /* loi mang/timeout: GIU token */
      .then(function (ok) { refreshPromise = null; return ok; });
    return refreshPromise;
  }

  function getAccessToken() {
    if (accessToken && Date.now() < accessExpiresAt - 30000) {
      return Promise.resolve(accessToken);
    }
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
      if (method === 'GET') return Promise.resolve();
      var baseline = window.__marubatsuVersion;
      if (!baseline) return Promise.resolve();
      return fetch('/__version', { cache: 'no-store' }).then(function (r) { return r.text(); }).then(function (t) {
        if (t !== baseline) {
          location.reload();
          return new Promise(function () {});
        }
      }).catch(function () { return Promise.resolve(); });
    }
    function doFetch(token) {
      var headers = { 'Content-Type': 'application/json' };
      if (token) headers['Authorization'] = 'Bearer ' + token;
      return fetch(apiBase() + path, {
        method: method,
        headers: headers,
        body: opts.body ? JSON.stringify(opts.body) : undefined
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
          if (err && err.status === 401) {
            accessToken = null;
            return refresh().then(function () { return doFetch(accessToken); });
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

  /* Nguoi dung hien tai (cache trong phien). Iframe doc tu top. */
  function currentUser() {
    var top = topAuth();
    if (top) return top.currentUser();
    if (meCache) return Promise.resolve(meCache);
    if (mePromise) return mePromise;
    mePromise = getAccessToken().then(function (token) {
      if (!token) return null;
      return api('/auth/me', { auth: true }).then(function (u) {
        meCache = u;
        return u;
      }).catch(function () { return null; });
    }).then(function (u) { mePromise = null; return u; });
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
  function register(name, email, password) {
    return api('/auth/register', {
      method: 'POST', auth: false,
      body: { name: name, email: email, password: password,
              captcha: captchaValue() }
    });
  }
  function logout(redirectTo) {
    var rt = storedRefresh();
    var done = function () {
      clearTokens();
      if (redirectTo) window.location.href = redirectTo;
    };
    if (!rt) { done(); return Promise.resolve(); }
    return api('/auth/logout', {
      method: 'POST', auth: false, body: { refresh_token: rt }
    }).catch(function () {}).then(done);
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
  function changePassword(currentPassword, newPassword) {
    return api('/auth/change-password', {
      method: 'POST',
      body: { current_password: currentPassword, new_password: newPassword }
    });
  }
  function adminListUsers(offset, limit) {
    return api('/auth/admin/users?offset=' + (offset || 0) +
      '&limit=' + (limit || 100), {});
  }
  function adminSetRole(userId, role) {
    return api('/auth/admin/users/' + userId + '/role', {
      method: 'PATCH', body: { role: role }
    });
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
  function adminListGrammar(lessonId) {
    return api('/catalog/lessons/' + lessonId + '/grammar?limit=100', {});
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

  /* ---- Vung auth o header (layout.js ve <div id="authArea">) ---- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function initialOf(user) {
    var name = (user && user.name) || (user && user.email) || '?';
    return name.trim().charAt(0).toUpperCase() || '?';
  }
  function updateAuthArea() {
    var area = document.getElementById('authArea');
    var adminLink = document.getElementById('adminNavLink');
    /* Tab Quan tri o sidebar: chi hien khi role admin (an mac dinh).
       Sidebar chi co o layout chung; trang doc lap khong co adminLink
       nen ham nay khong lam gi o do. */
    function toggleAdminLink(user) {
      if (!adminLink) return;
      var isAdmin = !!(user && (user.role || 'user') === 'admin');
      adminLink.classList.toggle('hidden', !isAdmin);
      adminLink.classList.toggle('flex', isAdmin);
    }
    currentUser().then(function (user) {
      toggleAdminLink(user);
      if (!area) return;
      if (!user) {
        area.innerHTML = '<a href="/login" class="flex items-center justify-center h-9 px-3 rounded-full bg-brand text-white text-sm font-semibold shrink-0">Đăng nhập</a>';
        return;
      }
      area.innerHTML = '<a href="/profile" title="' +
        esc(user.name || user.email || '') +
        '" class="flex items-center justify-center w-9 h-9 rounded-full bg-brand text-white font-semibold text-base shrink-0">' +
        esc(initialOf(user)) + '</a>';
    });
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

  /* Tu cap nhat vung auth khi trang tai xong (khong chan hien thi trang). */
  function autoInit() {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', updateAuthArea);
    } else {
      updateAuthArea();
    }
  }

  window.MarubatsuAuth = {
    api: api,
    login: login,
    register: register,
    logout: logout,
    logoutEverywhere: logoutEverywhere,
    forgotPassword: forgotPassword,
    resetPassword: resetPassword,
    captchaChallengeUrl: captchaChallengeUrl,
    captchaValue: captchaValue,
    isSecureContext: isSecureContext,
    ensureFallbackCaptcha: ensureFallbackCaptcha,
    resetCaptcha: resetCaptcha,
    changePassword: changePassword,
    adminListUsers: adminListUsers,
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
    currentUser: currentUser,
    requireAuth: requireAuth,
    requireAdmin: requireAdmin,
    updateAuthArea: updateAuthArea,
    hasRefreshToken: function () { return !!storedRefresh(); }
  };
  autoInit();
})();
