/* =====================================================================
 * Marubatsu — layout dung chung (theme + thu gon sidebar + init).
 * ---------------------------------------------------------------------
 * Markup sidebar/header/bottomnav/footer KHONG con o day nua — no nam o
 *   frontend/src/partials/*.html, ghep vao trang boi tools/build-pages.py.
 * File nay chi giu HANH VI, nap dong bo trong <head> de:
 *   - ap theme (dark/light) truoc khi ve trang, tranh chop theme;
 *   - dang ky nghe 'storage' de dong bo theme qua tab/iframe.
 * Ham init() duoc layout.html goi dong bo o cuoi <body> (sau khi markup
 * layout da co), de gan su kien cho nut doi theme + nut thu gon sidebar.
 * Nut doi theme: CHI 1 NUT moi che do xem — tren desktop la nut o day
 * sidebar (#themeToggle), tren mobile la nut o header (#themeToggleMobile).
 * Nut #themeToggleTop o header desktop DA BO (theo yeu cau 10/12).
 * Theme luu chung key localStorage 'marubatsu-theme'.
 * Cac ham sidebar()/header()/bottomNav() chi de tuong thich nguoc voi
 * trang cu da cache (khong con placeholder de ve nua) — goi thi khong lam gi.
 * ===================================================================== */
(function () {
  'use strict';

  var KEY = 'marubatsu-theme';
  var root = document.documentElement;

  /* ---- 1. Theme bootstrap: chay ngay khi file duoc nap trong <head> ---- */
  try {
    var saved = localStorage.getItem(KEY);
    if (saved === 'dark' ||
        (!saved && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
      root.classList.add('dark');
    }
  } catch (e) {}

  /* ---- 1b. Auth gate (Chủ tịch dặn 11/12 ~13:07): đợi /auth/me xong
   * rồi mới hiện layout — tránh icon profile nháy sai trạng thái đăng
   * nhập (mặc định #authArea là nút "Đăng nhập", user đã đăng nhập
   * thấy nút đó rồi mới đổi thành avatar). File này chạy đồng bộ
   * trong <head> nên thêm class TRƯỚC lần vẽ đầu tiên; auth.js gỡ
   * class khi updateAuthArea() xong (hoặc hết timeout 3s). Lưới an
   * toàn ở đây: trang không nạp auth.js (vd kanji/xep-hang) thì
   * DOMContentLoaded gỡ class ngay; và sau 5s gỡ bằng mọi giá để
   * trang không bao giờ kẹt trắng. */
  root.classList.add('auth-gate');
  function releaseAuthGate() { root.classList.remove('auth-gate'); }
  document.addEventListener('DOMContentLoaded', function () {
    if (!window.MarubatsuAuth) releaseAuthGate();
  });
  setTimeout(releaseAuthGate, /\/(login|register)\/?$/.test(location.pathname) ? 8000 : 5000);

  /* ---- 2. CSS thu gon sidebar (1 nguon duy nhat) ---- */
  var collapseCss =
    /* Auth gate: an body khi class auth-gate con tren <html> (them o
     * muc 1b truoc lan ve dau tien); nen html cung doi theo theme de
     * trang trang khong chop trang khi dark mode. */
    'html.auth-gate { background: #F8F9FA; }' +
    'html.auth-gate.dark { background: #0F0F0F; }' +
    'html.auth-gate body { visibility: hidden; }' +
    /* Flyout subtab sidebar da bo (PR #172): subtab hien truc tiep trong
     * sidebar. Chan node #studyFlyout con sot tu ban JS cu trong cache
     * (display:block de len noi dung o man to, trung dieu huong) — an
     * bang CSS ngay tu head va go node trong init(). */
    '#studyFlyout { display: none !important; }' +
    /* Sidebar khong co hon be rong noi dung (232px) khi hien (tu md tro
     * len): thu nho cua so thi sidebar giu du cho cho nhan, khong bi ep
     * xuong rail 72px lam nhan bi che/vo. Mobile (<768px) sidebar an
     * (bottom nav) nen min-width khong gay tran ngang. Thu gon bang nut
     * thi van ve 72px (min-width 72px o duoi ghi de). */
    '@media (min-width: 768px) { aside#sidebar { min-width: 232px; } }' +
    'body.sidebar-collapsed aside#sidebar { width: 72px !important; min-width: 72px !important; }' +
    'body.sidebar-collapsed .side-label,' +
    'body.sidebar-collapsed .side-sub-label,' +
    'body.sidebar-collapsed .side-tagline,' +
    'body.sidebar-collapsed .side-total { display: none !important; }' +
    'body.sidebar-collapsed .side-nav-item { justify-content: center; padding-left: 0; padding-right: 0; }' +
    'body.sidebar-collapsed .side-logo-text { display: none; }' +
    'body.sidebar-collapsed .side-theme-pill { justify-content: center; padding-left: 0; padding-right: 0; }' +
    /* Nhom Hoc: div (1) #studyNavGroup chua button Hoc + div (2)
     * #studyNavSub chua 5 sub-tab. Div (2) an/hien theo
     * data-expanded cua div (1) (Chu tich chot cau truc 12/12);
     * hover/focus div (1) khi dang dong thi expanded=true tam thoi,
     * bam button thi doi trang thai co dinh (layout.js muc 4). */
    '#sidebar #studyNavGroup[data-expanded="false"] #studyNavSub { display: none !important; }' +
    /* Nhom Hoc: an muc con khi body.study-collapsed (bam tab Hoc de
     * dong/mo). Chi an trong sidebar, khong anh huong bottom nav. */
    'body.study-collapsed #sidebar [data-nav="vocab"],' +
    'body.study-collapsed #sidebar [data-nav="grammar"],' +
    'body.study-collapsed #sidebar [data-nav="foundations"],' +
    'body.study-collapsed #sidebar [data-nav="kanji"],' +
    'body.study-collapsed #sidebar [data-nav="kana"] { display: none !important; }' +
    /* Thu gon sidebar: muc con bo margin trai de icon khong bi day ra
       ngoai (Xep hang khong vao duoc khi thu gon — Chu tich bao 11/12). */
    'body.sidebar-collapsed #sidebar .side-nav-item { margin-left: 0 !important; }' +
    /* Mui ten o tab Hoc: xoay khi dong nhom; an khi sidebar thu gon. */
    '.study-chevron { transition: transform .2s; }' +
    '#sidebar #studyNavGroup[data-expanded="false"] .study-chevron { transform: rotate(-90deg); }' +
    'body.sidebar-collapsed .study-chevron { display: none !important; }' +
    /* Vien doc subtab nhom Hoc (Chu tich duyet hinh 11/12, bo sung
       tablet 12/12): sidebar mo rong tu tablet 768px, vien doc manh
       ben trai thang hang duoi icon Hoc, moi subtab gach ngang ngan
       noi tu vien vao chu nhu so do cay, muc dang chon nen xam dam,
       vien giu mau nhat. Thu gon dung vien rieng o duoi. */
    '@media (min-width: 768px) {' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="vocab"],' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="grammar"],' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="foundations"],' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="kanji"],' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="kana"] {' +
    'position: relative; margin-left: 28px !important; }' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="vocab"]::before,' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="grammar"]::before,' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="foundations"]::before,' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="kanji"]::before,' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="kana"]::before {' +
    'content: ""; position: absolute; left: -16px; top: -4px; bottom: -4px;' +
    'border-left: 1px solid #E5E7EB; }' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="kana"]::before { bottom: 50%; }' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="vocab"]::after,' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="grammar"]::after,' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="foundations"]::after,' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="kanji"]::after,' +
    'body:not(.sidebar-collapsed) #sidebar [data-nav="kana"]::after {' +
    'content: ""; position: absolute; left: -16px; top: 50%; width: 12px;' +
    'border-top: 1px solid #E5E7EB; }' +
    'html.dark body:not(.sidebar-collapsed) #sidebar [data-nav="vocab"]::before,' +
    'html.dark body:not(.sidebar-collapsed) #sidebar [data-nav="grammar"]::before,' +
    'html.dark body:not(.sidebar-collapsed) #sidebar [data-nav="foundations"]::before,' +
    'html.dark body:not(.sidebar-collapsed) #sidebar [data-nav="kanji"]::before,' +
    'html.dark body:not(.sidebar-collapsed) #sidebar [data-nav="kana"]::before,' +
    'html.dark body:not(.sidebar-collapsed) #sidebar [data-nav="vocab"]::after,' +
    'html.dark body:not(.sidebar-collapsed) #sidebar [data-nav="grammar"]::after,' +
    'html.dark body:not(.sidebar-collapsed) #sidebar [data-nav="foundations"]::after,' +
    'html.dark body:not(.sidebar-collapsed) #sidebar [data-nav="kanji"]::after,' +
    'html.dark body:not(.sidebar-collapsed) #sidebar [data-nav="kana"]::after {' +
    'border-color: #333333; }' +
    '}' +
    /* Tablet 768-1023: nav padding nho hon desktop 4px va muc con
       padding nho hon 2px, nen keo vien/gach ngang them 2px de duong
       doc thang mep trai icon Hoc va gach ngang van noi gan muc con. */
    '@media (min-width: 768px) and (max-width: 1023px) {' +
    /* Selector chung theo #studyNavSub: liet ke tung data-nav da sot
       kana khi Bang chu cai vao nhom Hoc, lam thanh cay lech 2px. */
    'body:not(.sidebar-collapsed) #sidebar #studyNavSub > a::before {' +
    'left: -18px; }' +
    'body:not(.sidebar-collapsed) #sidebar #studyNavSub > a::after {' +
    'left: -18px; width: 14px; }' +
    '}' +
    /* Thu gon sidebar (Chu tich duyet them hinh 11/12): chi con icon,
       vien doc VAN GIU o nhom subtab Hoc, icon subtab thut vao mot
       chut, gach ngang ngan noi vao vien doc, du Bang chu cai, re chuot
       hien ten muc (title). */
    'body.sidebar-collapsed #sidebar [data-nav="vocab"],' +
    'body.sidebar-collapsed #sidebar [data-nav="grammar"],' +
    'body.sidebar-collapsed #sidebar [data-nav="foundations"],' +
    'body.sidebar-collapsed #sidebar [data-nav="kanji"],' +
    'body.sidebar-collapsed #sidebar [data-nav="kana"] {' +
    'position: relative; margin-left: 14px !important; }' +
    'body.sidebar-collapsed #sidebar [data-nav="vocab"]::before,' +
    'body.sidebar-collapsed #sidebar [data-nav="grammar"]::before,' +
    'body.sidebar-collapsed #sidebar [data-nav="foundations"]::before,' +
    'body.sidebar-collapsed #sidebar [data-nav="kanji"]::before,' +
    'body.sidebar-collapsed #sidebar [data-nav="kana"]::before {' +
    'content: ""; position: absolute; left: -8px; top: -4px; bottom: -4px;' +
    'border-left: 1px solid #E5E7EB; }' +
    'body.sidebar-collapsed #sidebar [data-nav="kana"]::before { bottom: 50%; }' +
    'body.sidebar-collapsed #sidebar [data-nav="vocab"]::after,' +
    'body.sidebar-collapsed #sidebar [data-nav="grammar"]::after,' +
    'body.sidebar-collapsed #sidebar [data-nav="foundations"]::after,' +
    'body.sidebar-collapsed #sidebar [data-nav="kanji"]::after,' +
    'body.sidebar-collapsed #sidebar [data-nav="kana"]::after {' +
    'content: ""; position: absolute; left: -8px; top: 50%; width: 6px;' +
    'border-top: 1px solid #E5E7EB; }' +
    'html.dark body.sidebar-collapsed #sidebar [data-nav="vocab"]::before,' +
    'html.dark body.sidebar-collapsed #sidebar [data-nav="grammar"]::before,' +
    'html.dark body.sidebar-collapsed #sidebar [data-nav="foundations"]::before,' +
    'html.dark body.sidebar-collapsed #sidebar [data-nav="kanji"]::before,' +
    'html.dark body.sidebar-collapsed #sidebar [data-nav="kana"]::before,' +
    'html.dark body.sidebar-collapsed #sidebar [data-nav="vocab"]::after,' +
    'html.dark body.sidebar-collapsed #sidebar [data-nav="grammar"]::after,' +
    'html.dark body.sidebar-collapsed #sidebar [data-nav="foundations"]::after,' +
    'html.dark body.sidebar-collapsed #sidebar [data-nav="kanji"]::after,' +
    'html.dark body.sidebar-collapsed #sidebar [data-nav="kana"]::after {' +
    'border-color: #333333; }' +
    /* Xep hang cap chinh: rail thu gon chi hien icon cup can giua
       nhu moi muc (Chu tich bao 15/12: chu "Xep / hang" hai dong
       lech han cac muc con lai); nhan an theo rule chung .side-label
       o tren, ten muc van co title/aria-label. */
    /* Mobile (<768px): header B + tabbar an/hien theo cuon (main #531,
       port ve dev de bong bong chatbot dong bo). Chi transform. */
    '@media (max-width: 767px) {' +
    '#appHeader, #bottomNav { transition: transform .22s ease; }' +
    '#appHeader.mb-chrome-hidden { transform: translateY(-100%); }' +
    '#bottomNav.mb-chrome-hidden { transform: translateY(100%); }' +
    '}' +
    '@media (prefers-reduced-motion: reduce) {' +
    '#appHeader, #bottomNav { transition: none; }' +
    '}';
  var styleEl = document.createElement('style');
  styleEl.textContent = collapseCss;
  document.head.appendChild(styleEl);

  /* ---- 3. Theme: dong bo icon/nhan + doi + nghe tab khac ---- */
  function syncThemeUI() {
    var dark = root.classList.contains('dark');
    document.querySelectorAll('.theme-label').forEach(function (el) { el.textContent = dark ? 'Sáng' : 'Tối'; });
    document.querySelectorAll('.theme-icon-sun').forEach(function (el) { el.classList.toggle('hidden', dark); });
    document.querySelectorAll('.theme-icon-moon').forEach(function (el) { el.classList.toggle('hidden', !dark); });
    ['themeToggle', 'themeToggleMobile'].forEach(function (id) {
      var t = document.getElementById(id);
      if (t) t.setAttribute('aria-pressed', dark ? 'true' : 'false');
    });
  }
  function toggleTheme() {
    root.classList.toggle('dark');
    try { localStorage.setItem(KEY, root.classList.contains('dark') ? 'dark' : 'light'); } catch (e) {}
    syncThemeUI();
  }
  /* Dong bo khi tab khac doi theme: su kien storage chi ban o cac document
   * khac (ke ca iframe preload cua tab-shell). */
  window.addEventListener('storage', function (e) {
    if (e.key !== KEY) return;
    root.classList.toggle('dark', e.newValue === 'dark');
    syncThemeUI();
  });

  /* ---- 3b. Gop y / Bao loi: mo/dong modal + gui ----
   * Da dang nhap: muc Gop y trong dropdown profile (auth.js goi
   * MarubatsuOpenFeedback). Khach: nut #feedbackFooterBtn o footer.
   * Khong con nut noi/sidebar, khong icon theo ngu canh. */
  function wireFeedback() {
    var footerBtn = document.getElementById('feedbackFooterBtn');
    var modal = document.getElementById('feedbackModal');
    if (!modal) return;
    var form = document.getElementById('feedbackForm');
    var msg = document.getElementById('feedbackMessage');
    var err = document.getElementById('feedbackError');
    var ok = document.getElementById('feedbackSuccess');
    /* Ngu canh tu nhan (snapshot luc mo): modal chi tiet dang mo >
       the Hoc hien tai > trang. Chip tieng Viet, go duoc ve toan trang;
       context_type/context_id chi nam trong payload/Admin. */
    var fbContext = null;
    var feedbackReturnFocus = null;
    var feedbackPreviousOverflow = '';
    function feedbackFocusable() {
      return Array.prototype.filter.call(
        modal.querySelectorAll('button, select, textarea, input, a[href], [tabindex]:not([tabindex="-1"])'),
        function (el) {
          return !el.disabled && el.offsetParent !== null &&
            window.getComputedStyle(el).visibility !== 'hidden';
        });
    }
    function trapFeedbackTab(e) {
      var items = feedbackFocusable();
      if (!items.length) { e.preventDefault(); return; }
      var first = items[0], last = items[items.length - 1];
      if (e.shiftKey && (document.activeElement === first || !modal.contains(document.activeElement))) {
        e.preventDefault(); last.focus();
      } else if (!e.shiftKey && (document.activeElement === last || !modal.contains(document.activeElement))) {
        e.preventDefault(); first.focus();
      }
    }
    function pageName() {
      var map = { '/': 'Trang chủ', '/study': 'Học từ vựng', '/lookup': 'Tra cứu',
        '/grammar': 'Ngữ pháp', '/foundations': 'Kiến thức nền', '/kanji': 'Kanji',
        '/kana': 'Bảng chữ cái', '/add-words': 'Ghi chép từ vựng', '/ranking': 'Xếp hạng' };
      return map[window.location.pathname] ||
        document.title.replace(/^Marubatsu\s*[·—-]\s*/, '').trim() ||
        window.location.pathname;
    }
    function snapshotContext() {
      var modals = [['grammarModal', 'grammar_point', 'ngữ pháp'], ['foundationModal', 'foundation', 'kiến thức nền'],
        ['kanjiModal', 'kanji', 'kanji'], ['wordModal', 'lookup_word', 'từ'], ['kanaModal', 'kana', 'kana']];
      for (var i = 0; i < modals.length; i++) {
        var m = document.getElementById(modals[i][0]);
        if (m && !m.classList.contains('hidden')) {
          var titleEl = m.querySelector('h2, h3, [data-fb-title]');
          var label = titleEl ? titleEl.textContent.trim() : '';
          var id = m.dataset.contextId || m.dataset.pointId || m.dataset.wordId || label;
          if (id) return { type: modals[i][1], id: String(id), label: 'Đang góp ý về ' + modals[i][2] + (label ? ' ' + label : '') };
        }
      }
      var wf = document.getElementById('wordForm');
      var word = wf ? wf.textContent.trim() : '';
      if (word && word !== '...' && window.location.pathname.indexOf('/study') === 0) {
        var wid = '';
        try {
          var st = JSON.parse(localStorage.getItem('marubatsu-study-state-v1') || '{}');
          wid = st.word_id || st.custom_word_id || '';
        } catch (e) {}
        if (wid) return { type: 'study_word', id: String(wid), label: 'Đang góp ý về thẻ ' + word + ' · ' + pageName() };
      }
      return { type: 'page', id: window.location.pathname, label: 'Đang góp ý về trang ' + pageName() };
    }
    function renderChip() {
      var chip = document.getElementById('feedbackContextChip');
      var label = document.getElementById('feedbackContextLabel');
      if (!chip || !label) return;
      if (fbContext) {
        label.textContent = fbContext.label;
        chip.classList.remove('hidden'); chip.classList.add('flex');
      } else {
        chip.classList.add('hidden'); chip.classList.remove('flex');
      }
    }
    function open() {
      if (modal.classList.contains('hidden')) {
        feedbackReturnFocus = document.activeElement;
        feedbackPreviousOverflow = document.body.style.overflow;
      }
      fbContext = snapshotContext();
      renderChip();
      modal.classList.remove('hidden');
      document.body.style.overflow = 'hidden';
      if (form) form.classList.remove('hidden');
      if (ok) ok.classList.add('hidden');
      if (err) err.classList.add('hidden');
      if (msg) { msg.setAttribute('aria-invalid', 'false'); msg.focus(); }
    }
    window.MarubatsuOpenFeedback = open;
    var chipClear = document.getElementById('feedbackContextClear');
    if (chipClear) chipClear.addEventListener('click', function () {
      fbContext = { type: 'page', id: window.location.pathname, label: 'Đang góp ý về trang ' + pageName() };
      renderChip();
    });
    function close() {
      if (modal.classList.contains('hidden')) return;
      modal.classList.add('hidden');
      document.body.style.overflow = feedbackPreviousOverflow;
      if (feedbackReturnFocus && document.contains(feedbackReturnFocus)) {
        feedbackReturnFocus.focus();
      }
      feedbackReturnFocus = null;
    }
    if (footerBtn) footerBtn.addEventListener('click', open);
    var x = document.getElementById('feedbackClose');
    if (x) x.addEventListener('click', close);
    var cancel = document.getElementById('feedbackCancel');
    if (cancel) cancel.addEventListener('click', close);
    modal.addEventListener('click', function (e) { if (e.target === modal) close(); });
    document.addEventListener('keydown', function (e) {
      if (modal.classList.contains('hidden')) return;
      if (e.key === 'Escape') close();
      else if (e.key === 'Tab') trapFeedbackTab(e);
    });
    if (form) form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (!msg || !msg.value.trim()) {
        if (err) {
          err.textContent = 'Vui lòng nhập nội dung góp ý.';
          err.classList.remove('hidden');
        }
        if (msg) { msg.setAttribute('aria-invalid', 'true'); msg.focus(); }
        return;
      }
      if (err) err.classList.add('hidden');
      msg.setAttribute('aria-invalid', 'false');
      /* Gui gop y that: POST /feedback {type, message, page_url};
       * dang nhap thi kem Bearer qua MarubatsuAuth.api, guest gui
       * thuong. Loi thi bao ngay trong form, khong mat noi dung. */
      var typeEl = document.getElementById('feedbackType');
      var payload = {
        type: typeEl ? typeEl.value : 'other',
        content: msg.value.trim() + '\n\n[Trang: ' + window.location.pathname + ']'
      };
      if (fbContext) {
        payload.context_type = fbContext.type;
        if (fbContext.id) payload.context_id = fbContext.id;
      }
      var submitBtn = document.getElementById('feedbackSubmit');
      if (submitBtn) submitBtn.disabled = true;
      var send = (window.MarubatsuAuth && window.MarubatsuAuth.api)
        ? window.MarubatsuAuth.api('/feedback', { method: 'POST', body: payload })
        : fetch('/feedback', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
          }).then(function (r) {
            if (!r.ok) throw new Error('feedback ' + r.status);
            return r.json().catch(function () { return {}; });
          });
      send.then(function () {
        form.classList.add('hidden');
        if (ok) {
          ok.textContent = 'Đã gửi góp ý. Cảm ơn bạn!';
          ok.classList.remove('hidden');
          ok.focus();
        }
        if (typeof showToast === 'function') showToast('Đã gửi góp ý. Cảm ơn bạn!');
        msg.value = '';
      }).catch(function () {
        if (err) {
          err.textContent = 'Chưa gửi được góp ý. Nội dung vẫn được giữ, kiểm tra mạng rồi bấm Gửi lại nhé.';
          err.classList.remove('hidden');
        }
        if (msg) { msg.setAttribute('aria-invalid', 'true'); msg.focus(); }
      }).then(function () {
        if (submitBtn) submitBtn.disabled = false;
      });
    });
    if (msg) msg.addEventListener('input', function () {
      if (err) err.classList.add('hidden');
      msg.setAttribute('aria-invalid', 'false');
    });
  }

  /* ---- 3c. Toast dung chung (vd xoa tai khoan xong ve /): hien thong
   * bao ngan o duoi man hinh, tu an sau 4 giay. Trang khac muon hien
   * toast sau khi chuyen trang thi ghi sessionStorage 'marubatsu-toast'
   * truoc khi doi location; init() doc + xoa khoa roi hien. */
  function showToast(msg) {
    if (!msg) return;
    var t = document.getElementById('marubatsuToast');
    if (!t) {
      t = document.createElement('div');
      t.id = 'marubatsuToast';
      /* Vien thuoc gon 1 hang (20:30 15/12): cao thi giac 36px qua
       * .mb-notify-pill, X 44x44 tran tren/duoi khong phinh pill. */
      t.className = 'fixed left-1/2 -translate-x-1/2 bottom-20 md:bottom-6 z-[70] max-w-[calc(100vw-24px)] w-max bg-[#1F2937] dark:bg-white text-white dark:text-[#1F2937] text-sm font-medium shadow-lg';
      t.setAttribute('role', 'status');
      t.setAttribute('aria-live', 'polite');
      document.body.appendChild(t);
    }
    while (t.firstChild) t.removeChild(t.firstChild);
    var text = document.createElement('span');
    text.textContent = msg;
    t.appendChild(text);
    if (window.MarubatsuNotify) {
      window.MarubatsuNotify.show(t);
      window.MarubatsuNotify.enhance(t, {
        pill: true, label: msg,
        onDismiss: function () {
          clearTimeout(t._timer);
          if (window.MarubatsuNotify) window.MarubatsuNotify.cancelAutoHide(t);
          t.classList.add('hidden');
        }
      });
    } else {
      t.classList.remove('hidden');
    }
    clearTimeout(t._timer);
    /* Tam dung dem nguoc khi hover/focus vao toast (WCAG 2.2.1). */
    if (window.MarubatsuNotify && window.MarubatsuNotify.autoHide) {
      window.MarubatsuNotify.autoHide(t, 4000, function () {
        t.classList.add('hidden');
      });
    } else {
      t._timer = setTimeout(function () { t.classList.add('hidden'); }, 4000);
    }
  }
  function showPendingToast() {
    try {
      var msg = sessionStorage.getItem('marubatsu-toast');
      if (msg) { sessionStorage.removeItem('marubatsu-toast'); showToast(msg); }
    } catch (e) {}
  }

  /* ---- 3b. Den han FSRS: MOT dinh nghia duy nhat (Chu tich 22:31
   * 14/12/2026). Co tien do va now >= last_marked_at +
   * clamp(round(stability),1,36500) ngay, khong phan biet
   * known/half/unknown/forgotten hay tu Kho/tu tao. Thieu/hong ngay
   * cham thi coi den han de khong giau tu can on. Study (stats,
   * bo loc Hang doi), sidebar/Home deu dung ham nay. ---- */
  function dueIntervalDays(stability) {
    var s = parseFloat(stability);
    if (!(s > 0)) return 1;
    var iv = Math.round(s);
    if (iv < 1) iv = 1;
    if (iv > 36500) iv = 36500;
    return iv;
  }
  function dueAtMs(e) {
    if (!e || !e.last_marked_at) return null;
    var t = Date.parse(e.last_marked_at);
    if (!t) return null;
    return t + dueIntervalDays(e.stability) * 86400000;
  }
  function dueEntryDue(e, nowMs) {
    var due = dueAtMs(e);
    if (due === null) return true;
    return (typeof nowMs === "number" ? nowMs : Date.now()) >= due;
  }
  function dueCountFromGradeCache(gradeCache) {
    var n = 0;
    Object.keys(gradeCache || {}).forEach(function (k) {
      if ((k.charAt(0) === 'w' || k.charAt(0) === 'c') &&
          k.charAt(1) === ':' && dueEntryDue(gradeCache[k])) n++;
    });
    return n;
  }
  window.MarubatsuDue = {
    dueAt: dueAtMs,
    intervalDays: dueIntervalDays,
    entryDue: dueEntryDue,
    countFromGradeCache: dueCountFromGradeCache
  };

  /* ---- 4. Init: gan su kien cho nut theme + thu gon (goi 1 lan, dong bo,
   * o cuoi <body> khi markup layout da co) ---- */
  var inited = false;
  /* Dong sidebar: tong lay tu cache da luu (catalogTotal + customTotal),
   * due TINH LAI tu grade cache bang predicate FSRS chung — cache cu
   * dinh nghia cu (vd 306) tu cap nhat thanh so dung (409) ngay o
   * Home/sidebar, khong can vao Hoc truoc. Cache tien do cua tai
   * khoan khac (owner user:* khong khop phien hien tai, ke ca da dang
   * xuat may tin cay) thi due = 0 va tong chi con tu Kho, khong lo so
   * cua nguoi truoc tren may chung. */
  function restoreSidebarTotal() {
    var el = document.querySelector('.side-total');
    if (!el) return;
    var d = null;
    try { d = JSON.parse(localStorage.getItem('marubatsu-sidebar-stats') || 'null'); } catch (e) { return; }
    if (!d || typeof d.total !== 'number') return;
    var catalogTotal = (typeof d.catalogTotal === 'number') ? d.catalogTotal : d.total;
    var customTotal = (typeof d.customTotal === 'number' && d.customTotal > 0)
      ? d.customTotal : 0;
    var owner = null, identity = 'guest';
    try {
      owner = localStorage.getItem('marubatsu-grade-cache-owner-v1');
      if (localStorage.getItem('marubatsu-refresh-token')) {
        var me = JSON.parse(localStorage.getItem('marubatsu-me') || 'null');
        identity = (me && me.id) ? ('user:' + me.id) : null;
      }
    } catch (e) {}
    var foreign = !!(owner && owner.indexOf('user:') === 0 && owner !== identity);
    var due = 0;
    if (!foreign) {
      try {
        var gradeCache = JSON.parse(
          localStorage.getItem('marubatsu-grade-cache-v1') || 'null');
        if (gradeCache && typeof gradeCache === 'object') {
          due = dueCountFromGradeCache(gradeCache);
        } else if (typeof d.due === 'number') {
          due = d.due;
        }
      } catch (e) {
        if (typeof d.due === 'number') due = d.due;
      }
    }
    var total = catalogTotal + (foreign ? 0 : customTotal);
    el.textContent = 'Tổng ' + total + ' từ · đến hạn ' + due;
    try {
      localStorage.setItem('marubatsu-sidebar-stats', JSON.stringify({
        total: total, due: due, catalogTotal: catalogTotal,
        customTotal: customTotal, owner: d.owner || owner || identity || 'guest'
      }));
    } catch (e) {}
  }

  function init() {
    if (inited) return;
    inited = true;
    /* Go node flyout sot tu JS cu (cache tron ban): khong con flyout o
     * bat ky kich thuoc nao, dieu huong subtab nam thang trong sidebar
     * (man >=768px) va popup #studySubMenu (mobile). */
    document.querySelectorAll('#studyFlyout').forEach(function (el) { el.remove(); });
    /* Dong sidebar (viec 17): doc so total/due trang Hoc da luu vao
     * localStorage (khoa 'marubatsu-sidebar-stats') roi cap nhat
     * .side-total; chua co thi giu fallback "Tổng … từ · đến hạn …". */
    restoreSidebarTotal();
    /* Tong duoc gieo tu words.count cua /sync/version (offline-data.js)
     * sau khi trang mo (profile moi chua co knownTotal): doc lai
     * localStorage cap nhat sidebar ngay, khong doi catalog tai xong. */
    window.addEventListener('marubatsu:total-known', restoreSidebarTotal);
    var b = document.getElementById('themeToggle');
    if (b) b.addEventListener('click', toggleTheme);
    var bm = document.getElementById('themeToggleMobile');
    if (bm) bm.addEventListener('click', toggleTheme);
    /* Trang thai thu gon sidebar (sidebar_is_collapsed): ap dung khi
     * tai trang tu localStorage truoc, dang nhap thi dong bo tu
     * /auth/me (sidebar_is_collapsed) va luu lai khi bam thu gon/mo
     * rong qua PUT /study/states/sidebar. Guest chi luu local. */
    var SIDEBAR_KEY = 'marubatsu-sidebar-collapsed';
    var applySidebarCollapsed = function (collapsed) {
      document.body.classList.toggle('sidebar-collapsed', !!collapsed);
      var cbtn = document.getElementById('collapseBtn');
      if (cbtn) {
        cbtn.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
        cbtn.setAttribute('aria-label', collapsed ? 'Mở rộng sidebar' : 'Thu gọn sidebar');
      }
      try { localStorage.setItem(SIDEBAR_KEY, collapsed ? '1' : '0'); } catch (e) {}
    };
    try {
      applySidebarCollapsed(localStorage.getItem(SIDEBAR_KEY) === '1');
    } catch (e) {}
    if (window.MarubatsuAuth && window.MarubatsuAuth.currentUser) {
      window.MarubatsuAuth.currentUser().then(function (me) {
        if (me && typeof me.sidebar_is_collapsed === 'boolean') {
          applySidebarCollapsed(me.sidebar_is_collapsed);
        }
      }).catch(function () {});
    }
    var cb = document.getElementById('collapseBtn');
    if (cb) cb.addEventListener('click', function () {
      var collapsed = !document.body.classList.contains('sidebar-collapsed');
      applySidebarCollapsed(collapsed);
      if (window.MarubatsuAuth && window.MarubatsuAuth.api) {
        window.MarubatsuAuth.api('/study/states/sidebar', {
          method: 'PUT',
          body: { sidebar_is_collapsed: collapsed }
        }).catch(function () {});
      }
    });
    /* Form Gop y (desktop, nut o sidebar): mo/đong modal; nut Gui hien
     * trang thai cam on truoc (HTML-first, chua luu that). Khi phong Backend
     * ban giao API luu feedback thi goi o day (xem sendFeedback) thay cho
     * hien cam on ngay. */
    wireFeedback();
    showPendingToast();
    /* Phat hien chuot that — dung chung cho hover sidebar + popup bottomnav.
     * (hover: hover) dung cho desktop; them pointermove pointerType==='mouse'
     * de bat ca truong hop F12 gia lap mobile (media hover bi ghi de thanh
     * none) nhung van dung chuot that. Cam ung that khong tao pointermove
     * mouse nen khong bat hover. Kieu tuong tac theo thiet bi nhap, khong
     * theo kich thuoc man hinh. */
    var hasRealMouse = false;
    var mouseFns = [];
    function onRealMouse(fn) {
      if (hasRealMouse) { fn(); return; }
      mouseFns.push(fn);
    }
    function enableMouse() {
      if (hasRealMouse) return;
      hasRealMouse = true;
      var fns = mouseFns.slice();
      mouseFns.length = 0;
      fns.forEach(function (fn) { try { fn(); } catch (e) {} });
    }
    if (window.matchMedia && window.matchMedia('(hover: hover)').matches) {
      enableMouse();
    } else if (window.PointerEvent) {
      window.addEventListener('pointermove', function onMouseMove(e) {
        if (e.pointerType === 'mouse') {
          window.removeEventListener('pointermove', onMouseMove);
          enableMouse();
        }
      }, { passive: true });
    }
    /* Nhom Hoc sidebar (Chu tich chot cau truc 12/12): div (1)
     * #studyNavGroup chua button Hoc + div (2) #studyNavSub chua 6
     * sub-tab (/study, /grammar, /foundations, /kanji, /kana); Xep hang cap chinh ngoai nhom.
     * Div (2) an/hien theo data-expanded cua div (1): expanded=false
     * thi an, true thi hien (CSS muc 2). Bam button doi trang thai
     * co dinh + luu localStorage; dang o trang trong nhom Hoc thi
     * bat mo de thay muc dang chon. Hover/focus div (1) khi dang
     * dong thi expanded=true TAM THOI (khong ghi de trang thai co
     * dinh), roi chuot/focus ra ngoai div (1) thi tra ve co dinh —
     * nen hover mo roi bam button van dong duoc, khong bi danh lac. */
    var studyGroupEl = document.getElementById('studyNavGroup');
    var studyParent = document.querySelector('#sidebar [data-nav="study-parent"]');
    if (studyGroupEl && studyParent) {
      var STUDY_KEY = 'marubatsu-study-collapsed';
      var path = window.location.pathname;
      var onStudyPage = (path === '/study' || path === '/grammar' || path === '/foundations' || path === '/kanji' || path === '/kana');
      var baseCollapsed = false;
      try { baseCollapsed = localStorage.getItem(STUDY_KEY) === '1'; } catch (e) {}
      if (onStudyPage) baseCollapsed = false;
      /* Mot nguon trang thai duy nhat: data-expanded cua div (1);
       * aria-expanded cua button + class body.study-collapsed (tuong
       * thich nguoc) dong bo theo cung gia tri. */
      var setStudyExpanded = function (expanded) {
        studyGroupEl.setAttribute('data-expanded', expanded ? 'true' : 'false');
        studyParent.setAttribute('aria-expanded', expanded ? 'true' : 'false');
        document.body.classList.toggle('study-collapsed', !expanded);
      };
      var applyStudyCollapsed = function () { setStudyExpanded(!baseCollapsed); };
      applyStudyCollapsed();
      studyParent.addEventListener('click', function (e) {
        e.preventDefault();
        baseCollapsed = !baseCollapsed;
        try { localStorage.setItem(STUDY_KEY, baseCollapsed ? '1' : '0'); } catch (err) {}
        applyStudyCollapsed();
      });
      /* Chuot that (ke ca F12 gia lap man nho): hover div (1) khi
       * expanded=false thi expanded=true; roi chuot khoi div (1) thi
       * tra ve trang thai co dinh, tru khi focus ban phim dang o
       * trong div (1) (tranh an link dang focus, mat vi tri Tab). */
      onRealMouse(function () {
        studyGroupEl.addEventListener('mouseenter', function () {
          setStudyExpanded(true);
        });
        studyGroupEl.addEventListener('mouseleave', function () {
          if (studyGroupEl.contains(document.activeElement)) return;
          applyStudyCollapsed();
        });
      });
      /* Ban phim: focus vao button/sub-tab trong div (1) thi mo tam
       * thoi nhu hover de Tab toi duoc ca 5 muc ke ca khi dong co
       * dinh; focus ra ngoai div (1) thi tra ve co dinh, tru khi
       * chuot van dang hover div (1). */
      studyGroupEl.addEventListener('focusin', function () {
        setStudyExpanded(true);
      });
      studyGroupEl.addEventListener('focusout', function (e) {
        if (e.relatedTarget && studyGroupEl.contains(e.relatedTarget)) return;
        if (studyGroupEl.matches(':hover')) return;
        applyStudyCollapsed();
      });
    }
    /* Tab Hoc o thanh tab bar mobile: bam thi mo popup 3 lua chon
       (Tu vung / Ngu phap / Kien thuc nen) ben tren nut Hoc, thay vi
       dieu huong ngay sang /study. Bam lai nut Hoc hoac bam ra ngoai
       thi dong popup; bam 1 muc thi toi do (tab-shell xu ly link). */
    var studyTabBtn = document.querySelector('nav.fixed.bottom-0 #studyTabBtn');
    var studySubMenu = document.getElementById('studySubMenu');
    if (studyTabBtn && studySubMenu) {
      function studyPopupItems() {
        return Array.prototype.slice.call(
          studySubMenu.querySelectorAll('a[href]:not([aria-disabled="true"])'));
      }
      function focusStudyPopupItem(index) {
        var items = studyPopupItems();
        if (!items.length) return;
        var i = ((index % items.length) + items.length) % items.length;
        items[i].focus();
      }
      function openStudyPopup() {
        studySubMenu.classList.remove('hidden');
        studyTabBtn.setAttribute('aria-expanded', 'true');
      }
      function closeStudyPopup(returnFocus) {
        if (studySubMenu.classList.contains('hidden')) return;
        studySubMenu.classList.add('hidden');
        studyTabBtn.setAttribute('aria-expanded', 'false');
        if (returnFocus) studyTabBtn.focus();
      }
      studyTabBtn.addEventListener('click', function (e) {
        e.preventDefault();
        e.stopPropagation();
        /* Chuot that: hover da mo popup khi di chuot qua nut, nen bam nut
         * khong bat/tat nua (bam sau hover se dong ngay lap tuc). Chi bam
         * (cam ung, detail>0) moi bat/tat popup; Enter/Space ban phim sinh
         * click detail=0 nen van mo/dong duoc ke ca khi da co chuot that. */
        if (hasRealMouse && e.detail > 0) return;
        if (studySubMenu.classList.contains('hidden')) openStudyPopup();
        else closeStudyPopup(false);
      });
      /* Ban phim theo mau menu: mui ten xuong mo + vao muc dau, mui ten
       * len mo + vao muc cuoi; trong popup mui ten/Home/End di chuyen,
       * Escape dong va tra focus ve nut Hoc, Tab dong de focus di tiep. */
      studyTabBtn.addEventListener('keydown', function (e) {
        if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
        e.preventDefault();
        openStudyPopup();
        focusStudyPopupItem(e.key === 'ArrowDown' ? 0 : -1);
      });
      studySubMenu.addEventListener('keydown', function (e) {
        var items = studyPopupItems();
        var idx = items.indexOf(document.activeElement);
        if (e.key === 'Escape') {
          e.preventDefault();
          e.stopPropagation();
          closeStudyPopup(true);
        } else if (e.key === 'ArrowDown') {
          e.preventDefault();
          focusStudyPopupItem(idx + 1);
        } else if (e.key === 'ArrowUp') {
          e.preventDefault();
          focusStudyPopupItem(idx - 1);
        } else if (e.key === 'Home') {
          e.preventDefault();
          focusStudyPopupItem(0);
        } else if (e.key === 'End') {
          e.preventDefault();
          focusStudyPopupItem(-1);
        } else if (e.key === 'Tab') {
          closeStudyPopup(false);
        }
      });
      studySubMenu.addEventListener('focusout', function (e) {
        if (e.relatedTarget &&
            (studySubMenu.contains(e.relatedTarget) ||
             studyTabBtn.contains(e.relatedTarget))) return;
        closeStudyPopup(false);
      });
      studySubMenu.addEventListener('click', function (e) {
        var link = e.target && e.target.closest ? e.target.closest('a[href]') : null;
        if (link) closeStudyPopup(false);
      });
      document.addEventListener('click', function (e) {
        if (studySubMenu.classList.contains('hidden')) return;
        if (studySubMenu.contains(e.target) || studyTabBtn.contains(e.target)) return;
        closeStudyPopup(false);
      });
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && !studySubMenu.classList.contains('hidden')) {
          closeStudyPopup(true);
        }
      });
      /* Chuot: di chuot qua nut Hoc o tab bar thi mo popup (khong can bam).
       * Roi chuot khoi ca nut + popup thi dong (doi 150ms de chuot kip di
       * qua khoang cach giua nut va popup). Chi khi dung chuot that — ke ca
       * F12 gia lap man nho. Cam ung van bam de mo nhu cu. Khong dong khi
       * focus ban phim dang o trong popup. */
      onRealMouse(function () {
        var popupTimer = null;
        var openPopup = function () {
          if (popupTimer) { clearTimeout(popupTimer); popupTimer = null; }
          openStudyPopup();
        };
        var closePopupSoon = function () {
          if (popupTimer) clearTimeout(popupTimer);
          popupTimer = setTimeout(function () {
            if (!studySubMenu.contains(document.activeElement)) {
              closeStudyPopup(false);
            }
            popupTimer = null;
          }, 150);
        };
        studyTabBtn.addEventListener('mouseenter', openPopup);
        studyTabBtn.addEventListener('mouseleave', closePopupSoon);
        studySubMenu.addEventListener('mouseenter', openPopup);
        studySubMenu.addEventListener('mouseleave', closePopupSoon);
      });
    }

    /* Mobile (<768px): header B + tabbar an khi luot len (cuon xuong),
       hien lai khi keo xuong (cuon len), port tu main #531. Bong bong
       chatbot doc body.mb-tabbar-hidden de ha xuong safe-area khi
       tabbar an, van hien/bam duoc. Sheet chatbot mo thi khoa trang
       thai chrome; dong sheet khoi phuc dung trang thai truoc mo. */
    (function wireMobileChromeScroll() {
      var header = document.getElementById('appHeader');
      var tabbar = document.getElementById('bottomNav');
      if (!header && !tabbar) return;
      var mq = window.matchMedia ? window.matchMedia('(max-width: 767px)') : null;
      var lastY = Math.max(0, window.scrollY || 0);
      var downAcc = 0, upAcc = 0, ticking = false;
      function setHidden(el, hidden) {
        if (!el) return;
        el.classList.toggle('mb-chrome-hidden', hidden);
        if (el === tabbar && document.body) {
          document.body.classList.toggle('mb-tabbar-hidden', hidden);
        }
        if (hidden) {
          el.setAttribute('aria-hidden', 'true');
          if ('inert' in el) el.inert = true;
        } else {
          el.removeAttribute('aria-hidden');
          if ('inert' in el) el.inert = false;
        }
      }
      function showAll() { setHidden(header, false); setHidden(tabbar, false); }
      function update() {
        ticking = false;
        var y = Math.max(0, window.scrollY || 0);
        var delta = y - lastY;
        lastY = y;
        if (document.body && (document.body.classList.contains('mb-chat-modal-open') ||
            document.body.classList.contains('mb-chat-restoring-chrome'))) return;
        if (!mq || !mq.matches) { showAll(); downAcc = 0; upAcc = 0; return; }
        var maxY = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
        if (y <= 8 || maxY - y <= 4) { showAll(); downAcc = 0; upAcc = 0; return; }
        if (delta > 0) { downAcc += delta; upAcc = 0; }
        else if (delta < 0) { upAcc += -delta; downAcc = 0; }
        else return;
        var focusInside = document.activeElement &&
          ((header && header.contains(document.activeElement)) ||
           (tabbar && tabbar.contains(document.activeElement)));
        var popupOpen = studySubMenu && !studySubMenu.classList.contains('hidden');
        if (downAcc > 24 && !focusInside) {
          if (y > 70) setHidden(header, true);
          if (y > 80) {
            if (popupOpen) {
              studySubMenu.classList.add('hidden');
              if (studyTabBtn) studyTabBtn.setAttribute('aria-expanded', 'false');
            }
            setHidden(tabbar, true);
          }
        } else if (upAcc > 12) {
          setHidden(tabbar, false);
          if (upAcc > 24) setHidden(header, false);
        }
      }
      window.addEventListener('scroll', function () {
        if (!ticking) { ticking = true; window.requestAnimationFrame(update); }
      }, { passive: true });
      if (mq && mq.addEventListener) mq.addEventListener('change', function () {
        lastY = Math.max(0, window.scrollY || 0); downAcc = 0; upAcc = 0; showAll();
      });
      window.addEventListener('popstate', function () {
        if (!(document.body && document.body.classList.contains('mb-chat-modal-open'))) showAll();
      });
    })();
    syncThemeUI();
  }

  /* layout.js nap defer (12/12): tu init khi DOM san sang; init()
     van goi duoc thu cong, idempotent nho co inited. */
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  window.MarubatsuLayout = {
    init: init,
    sidebar: function () {},
    header: function () {},
    bottomNav: function () {}
  };
})();
