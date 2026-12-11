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

  /* ---- 2. CSS thu gon sidebar (1 nguon duy nhat) ---- */
  var collapseCss =
    'body.sidebar-collapsed aside#sidebar { width: 72px !important; }' +
    'body.sidebar-collapsed .side-label,' +
    'body.sidebar-collapsed .side-sub-label,' +
    'body.sidebar-collapsed .side-tagline,' +
    'body.sidebar-collapsed .side-total { display: none !important; }' +
    'body.sidebar-collapsed .side-nav-item { justify-content: center; padding-left: 0; padding-right: 0; }' +
    'body.sidebar-collapsed .side-logo-text { display: none; }' +
    'body.sidebar-collapsed .side-theme-pill { justify-content: center; padding-left: 0; padding-right: 0; }' +
    /* Nhom Hoc: an 3 muc con khi body.study-collapsed (bam tab Hoc de
     * dong/mo). Chi an trong sidebar, khong anh huong bottom nav. */
    'body.study-collapsed #sidebar [data-nav="vocab"],' +
    'body.study-collapsed #sidebar [data-nav="grammar"],' +
    'body.study-collapsed #sidebar [data-nav="foundations"] { display: none !important; }' +
    /* Mui ten o tab Hoc: xoay khi dong nhom; an khi sidebar thu gon. */
    '.study-chevron { transition: transform .2s; }' +
    'body.study-collapsed .study-chevron { transform: rotate(-90deg); }' +
    'body.sidebar-collapsed .study-chevron { display: none !important; }';
  var styleEl = document.createElement('style');
  styleEl.textContent = collapseCss;
  document.head.appendChild(styleEl);

  /* ---- 3. Theme: dong bo icon/nhan + doi + nghe tab khac ---- */
  function syncThemeUI() {
    var dark = root.classList.contains('dark');
    document.querySelectorAll('.theme-label').forEach(function (el) { el.textContent = dark ? 'Sáng' : 'Tối'; });
    document.querySelectorAll('.theme-icon-sun').forEach(function (el) { el.classList.toggle('hidden', dark); });
    document.querySelectorAll('.theme-icon-moon').forEach(function (el) { el.classList.toggle('hidden', !dark); });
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

  /* ---- 4. Init: gan su kien cho nut theme + thu gon (goi 1 lan, dong bo,
   * o cuoi <body> khi markup layout da co) ---- */
  var inited = false;
  /* Dong sidebar (viec 17): doc {total, due} trang Hoc da luu vao
   * localStorage roi cap nhat .side-total tren moi trang. Chi cap nhat
   * khi du lieu hop le (total la so, due la so); khong co hoac hong thi
   * giu nguyen fallback trong partial. */
  function restoreSidebarTotal() {
    var el = document.querySelector('.side-total');
    if (!el) return;
    var raw = null;
    try { raw = localStorage.getItem('marubatsu-sidebar-stats'); } catch (e) { return; }
    if (!raw) return;
    var d = null;
    try { d = JSON.parse(raw); } catch (e) { return; }
    if (!d || typeof d.total !== 'number' || typeof d.due !== 'number') return;
    el.textContent = 'Tổng ' + d.total + ' từ · đến hạn ' + d.due;
  }

  function init() {
    if (inited) return;
    inited = true;
    /* Dong sidebar (viec 17): doc so total/due trang Hoc da luu vao
     * localStorage (khoa 'marubatsu-sidebar-stats') roi cap nhat
     * .side-total; chua co thi giu fallback "Tổng … từ · đến hạn …". */
    restoreSidebarTotal();
    var b = document.getElementById('themeToggle');
    if (b) b.addEventListener('click', toggleTheme);
    var bm = document.getElementById('themeToggleMobile');
    if (bm) bm.addEventListener('click', toggleTheme);
    var cb = document.getElementById('collapseBtn');
    if (cb) cb.addEventListener('click', function () {
      document.body.classList.toggle('sidebar-collapsed');
    });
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
    /* Nhom Hoc: bam tab Hoc de dong/mo 3 muc con (Tu vung, Ngu phap,
     * Kien thuc nen). Luu trang thai vao localStorage; khi dang o 1 trang
     * trong nhom Hoc thi luon mo de thay muc dang chon. */
    var studyParent = document.querySelector('#sidebar [data-nav="study-parent"]');
    if (studyParent) {
      var STUDY_KEY = 'marubatsu-study-collapsed';
      var path = window.location.pathname;
      var onStudyPage = (path === '/study' || path === '/grammar' || path === '/foundations');
      var studyCollapsed = false;
      try { studyCollapsed = localStorage.getItem(STUDY_KEY) === '1'; } catch (e) {}
      if (onStudyPage) studyCollapsed = false;
      document.body.classList.toggle('study-collapsed', studyCollapsed);
      studyParent.setAttribute('aria-expanded', studyCollapsed ? 'false' : 'true');
      studyParent.addEventListener('click', function (e) {
        e.preventDefault();
        var collapsed = document.body.classList.toggle('study-collapsed');
        try { localStorage.setItem(STUDY_KEY, collapsed ? '1' : '0'); } catch (err) {}
        studyParent.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
      });
      /* Chuot: di chuot qua tab Hoc thi mo 3 muc con — chi ap dung khi dung
       * chuot that (ke ca F12 gia lap man nho). Roi chuot khoi nhom Hoc thi
       * tra ve trang thai da luu (khong ghi de localStorage). */
      onRealMouse(function () {
        var studySubs = ['vocab', 'grammar', 'foundations'].map(function (n) {
          return document.querySelector('#sidebar [data-nav="' + n + '"]');
        }).filter(function (el) { return !!el; });
        var studyGroup = [studyParent].concat(studySubs);
        var inStudyGroup = function (el) {
          return !!el && studyGroup.some(function (g) { return g === el || g.contains(el); });
        };
        var restoreStudyGroup = function () {
          var collapsed = false;
          try { collapsed = localStorage.getItem(STUDY_KEY) === '1'; } catch (e) {}
          if (onStudyPage) collapsed = false;
          document.body.classList.toggle('study-collapsed', collapsed);
          studyParent.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
        };
        studyGroup.forEach(function (el) {
          el.addEventListener('mouseenter', function () {
            document.body.classList.remove('study-collapsed');
            studyParent.setAttribute('aria-expanded', 'true');
          });
          el.addEventListener('mouseleave', function (e) {
            if (inStudyGroup(e.relatedTarget)) return;
            restoreStudyGroup();
          });
        });
      });
    }
    /* Tab Hoc o thanh tab bar mobile: bam thi mo popup 3 lua chon
       (Tu vung / Ngu phap / Kien thuc nen) ben tren nut Hoc, thay vi
       dieu huong ngay sang /study. Bam lai nut Hoc hoac bam ra ngoai
       thi dong popup; bam 1 muc thi toi do (tab-shell xu ly link). */
    var studyTabBtn = document.querySelector('nav.fixed.bottom-0 #studyTabBtn');
    var studySubMenu = document.getElementById('studySubMenu');
    if (studyTabBtn && studySubMenu) {
      studyTabBtn.addEventListener('click', function (e) {
        e.preventDefault();
        e.stopPropagation();
        /* Chuot that: hover da mo popup khi di chuot qua nut, nen bam nut
         * khong bat/tat nua (bam sau hover se dong ngay lap tuc). Chi bam
         * (cam ung) moi bat/tat popup. */
        if (hasRealMouse) return;
        var hidden = studySubMenu.classList.toggle('hidden');
        studyTabBtn.setAttribute('aria-expanded', hidden ? 'false' : 'true');
      });
      studySubMenu.addEventListener('click', function (e) {
        var link = e.target && e.target.closest ? e.target.closest('a[href]') : null;
        if (link) {
          studySubMenu.classList.add('hidden');
          studyTabBtn.setAttribute('aria-expanded', 'false');
        }
      });
      document.addEventListener('click', function (e) {
        if (studySubMenu.classList.contains('hidden')) return;
        if (studySubMenu.contains(e.target) || studyTabBtn.contains(e.target)) return;
        studySubMenu.classList.add('hidden');
        studyTabBtn.setAttribute('aria-expanded', 'false');
      });
      /* Chuot: di chuot qua nut Hoc o tab bar thi mo popup (khong can bam).
       * Roi chuot khoi ca nut + popup thi dong (doi 150ms de chuot kip di
       * qua khoang cach giua nut va popup). Chi khi dung chuot that — ke ca
       * F12 gia lap man nho. Cam ung van bam de mo nhu cu. */
      onRealMouse(function () {
        var popupTimer = null;
        var openPopup = function () {
          if (popupTimer) { clearTimeout(popupTimer); popupTimer = null; }
          studySubMenu.classList.remove('hidden');
          studyTabBtn.setAttribute('aria-expanded', 'true');
        };
        var closePopupSoon = function () {
          if (popupTimer) clearTimeout(popupTimer);
          popupTimer = setTimeout(function () {
            studySubMenu.classList.add('hidden');
            studyTabBtn.setAttribute('aria-expanded', 'false');
            popupTimer = null;
          }, 150);
        };
        studyTabBtn.addEventListener('mouseenter', openPopup);
        studyTabBtn.addEventListener('mouseleave', closePopupSoon);
        studySubMenu.addEventListener('mouseenter', openPopup);
        studySubMenu.addEventListener('mouseleave', closePopupSoon);
      });
    }
    syncThemeUI();
  }

  window.MarubatsuLayout = {
    init: init,
    sidebar: function () {},
    header: function () {},
    bottomNav: function () {}
  };
})();
