/* Marubatsu — keo xuong tai lai (pull-to-refresh) cho PWA/cam ung.
 * Chu tich duyet mock 13:43 15/12/2026.
 * - Chi o dinh trang, chi ngon tay/but cam ung; chuot desktop khong bat.
 * - Keo dan hoi toi da 120px, du 72px hien "Tha de tai lai", tha tay
 *   moi reload; chua du thi bat ve, khong reload.
 * - Modal/chatbot dang mo, o nhap, canvas viet, tabbar/sidebar va vung
 *   cuon rieng dang cuon do khong kich hoat; khong chan cuon trang,
 *   vuot/lat the hay keo dong chatbot.
 * - Dong bo dang chay thi hoan reload toi khi sync xong (guard #861),
 *   bao ro bang vien thuoc + aria-live, khong cat ngang sync.
 */
(function () {
  'use strict';
  if (window.MarubatsuPullRefresh) return;

  var THRESHOLD = 72;
  var MAX_PULL = 120;
  var HOLD_PX = 64;
  var state = 'rest'; /* rest | tracking | pulling | loading | waiting-sync */
  var drag = null;
  var pullPx = 0;
  var readyAnnounced = false;
  var suppressClickUntil = 0;
  var syncTimer = null;

  var css =
    '@media (pointer: coarse) { html, body { overscroll-behavior-y: contain; } }' +
    '#pullRefreshIndicator { position: fixed; top: calc(10px + env(safe-area-inset-top, 0px));' +
    ' left: 50%; z-index: 95; display: flex; align-items: center; gap: 8px;' +
    ' min-height: 36px; padding: 5px 14px 5px 8px; border-radius: 999px; pointer-events: none;' +
    ' background: #FFFFFF; color: #1A1A1A; border: 1px solid #E5E7EB;' +
    ' box-shadow: 0 4px 12px rgba(15,23,42,.08); font-size: 14px; font-weight: 600;' +
    ' line-height: 1.35; white-space: nowrap; opacity: 0;' +
    ' transform: translate(-50%, -64px); }' +
    'html.dark #pullRefreshIndicator { background: #1C1C1E; color: #F5F5F5;' +
    ' border-color: #2A2A2A; box-shadow: 0 4px 12px rgba(0,0,0,.45); }' +
    'body.study-minimal #pullRefreshIndicator { font-size: 13px; padding: 5px 12px 5px 8px; }' +
    '#pullRefreshIndicator .pull-refresh-ring { width: 24px; height: 24px; flex: none;' +
    ' border-radius: 50%; display: grid; place-items: center;' +
    ' background: #EEF2F8; color: #2F4B7C; }' +
    'html.dark #pullRefreshIndicator .pull-refresh-ring { background: #26344D; color: #8AA6D6; }' +
    '#pullRefreshIndicator.is-ready .pull-refresh-ring { background: #2F4B7C; color: #FFFFFF; }' +
    '#pullRefreshIndicator svg { width: 16px; height: 16px; display: block; }' +
    '#pullRefreshIndicator .pull-refresh-spin { width: 16px; height: 16px; border-radius: 50%;' +
    ' border: 2.5px solid #E5E7EB; border-top-color: #2F4B7C;' +
    ' animation: pull-refresh-spin .8s linear infinite; }' +
    'html.dark #pullRefreshIndicator .pull-refresh-spin { border-color: #2A2A2A;' +
    ' border-top-color: #8AA6D6; }' +
    '@keyframes pull-refresh-spin { to { transform: rotate(360deg); } }' +
    '@media (prefers-reduced-motion: reduce) {' +
    ' #pullRefreshIndicator .pull-refresh-spin { animation: none; } }' +
    '.pull-refresh-sr { position: absolute; width: 1px; height: 1px; overflow: hidden;' +
    ' clip: rect(0 0 0 0); white-space: nowrap; }';
  var style = document.createElement('style');
  style.id = 'pullRefreshStyle';
  style.textContent = css;
  document.head.appendChild(style);

  var indicator = document.createElement('div');
  indicator.id = 'pullRefreshIndicator';
  indicator.setAttribute('aria-hidden', 'true');
  indicator.innerHTML =
    '<span class="pull-refresh-ring">' +
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' +
    '<path d="M12 4v13"/><path d="m6 11 6 6 6-6"/></svg></span>' +
    '<span class="pull-refresh-text">Kéo xuống để tải lại</span>';

  var live = document.createElement('div');
  live.className = 'pull-refresh-sr';
  live.setAttribute('role', 'status');
  live.setAttribute('aria-live', 'polite');

  function mount() {
    if (!document.body) return;
    if (!indicator.parentNode) document.body.appendChild(indicator);
    if (!live.parentNode) document.body.appendChild(live);
  }
  if (document.body) mount();
  else document.addEventListener('DOMContentLoaded', mount);

  function column() {
    return document.getElementById('appColumn');
  }

  function isVisible(el) {
    if (!el || el.hidden) return false;
    var cs = window.getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') {
      return false;
    }
    var rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  }

  function overlayOpen() {
    if (document.body && document.body.classList.contains('mb-chat-modal-open')) {
      return true;
    }
    var chat = document.getElementById('mbChatPanel');
    if (chat && isVisible(chat)) return true;
    var modals = document.querySelectorAll('[aria-modal="true"]');
    for (var i = 0; i < modals.length; i++) {
      if (isVisible(modals[i])) return true;
    }
    var menus = document.querySelectorAll('[role="menu"], [role="listbox"]');
    for (var j = 0; j < menus.length; j++) {
      if (isVisible(menus[j])) return true;
    }
    return false;
  }

  function scrollableAncestor(target) {
    var el = target && target.nodeType === 1 ? target : null;
    while (el && el !== document.body && el !== document.documentElement) {
      var cs = window.getComputedStyle(el);
      var scrollsY = /(auto|scroll)/.test(cs.overflowY) &&
        el.scrollHeight > el.clientHeight + 1;
      if (scrollsY && el.scrollTop > 0) return el;
      el = el.parentElement;
    }
    return null;
  }

  function blockedTarget(target) {
    if (!target || !target.closest) return true;
    if (target.closest(
      'input, textarea, select, [contenteditable="true"], ' +
      'canvas, .write-cell, #writeGrid, ' +
      '#mbChatPanel, #mbChatBubble, #bottomNav, #sidebar, ' +
      '[data-pull-refresh-ignore]')) {
      return true;
    }
    return !!scrollableAncestor(target);
  }

  function isSyncing() {
    try {
      return !!(window.MarubatsuSyncModal &&
        window.MarubatsuSyncModal.isSyncing &&
        window.MarubatsuSyncModal.isSyncing());
    } catch (e) {
      return false;
    }
  }

  function render(px, mode) {
    pullPx = px;
    var col = column();
    if (col) {
      col.style.transform = px > 0 ? 'translateY(' + px + 'px)' : '';
    }
    var progress = Math.min(px / THRESHOLD, 1);
    indicator.style.opacity = (px > 6 || mode === 'loading' ||
      mode === 'waiting-sync') ? '1' : '0';
    indicator.style.transform =
      'translate(-50%, ' + (-52 + Math.min(px, HOLD_PX)) + 'px)';
    indicator.classList.toggle('is-ready',
      mode === 'ready' || mode === 'loading' || mode === 'waiting-sync');
    var ring = indicator.querySelector('.pull-refresh-ring');
    var text = indicator.querySelector('.pull-refresh-text');
    if (mode === 'loading' || mode === 'waiting-sync') {
      if (!ring.querySelector('.pull-refresh-spin')) {
        ring.innerHTML = '<span class="pull-refresh-spin" aria-hidden="true"></span>';
      }
      text.textContent = mode === 'waiting-sync'
        ? 'Sẽ tải lại sau khi đồng bộ xong'
        : 'Đang tải lại…';
    } else {
      var arrow = ring.querySelector('svg');
      if (!arrow) {
        ring.innerHTML =
          '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
          'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" ' +
          'aria-hidden="true" focusable="false"><path d="M12 4v13"/><path d="m6 11 6 6 6-6"/></svg>';
        arrow = ring.querySelector('svg');
      }
      arrow.style.transform = 'rotate(' + (progress * 180) + 'deg)';
      text.textContent = mode === 'ready'
        ? 'Thả để tải lại'
        : 'Kéo xuống để tải lại';
    }
  }

  function setTransition(on) {
    var reduced = !!(window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    if (reduced) on = false;
    var value = on ? 'transform .28s cubic-bezier(.2,.8,.3,1)' : 'none';
    var col = column();
    if (col) col.style.transition = value;
    indicator.style.transition = on
      ? 'transform .28s cubic-bezier(.2,.8,.3,1), opacity .2s'
      : 'opacity .15s';
  }

  function resetPull(announce) {
    state = 'rest';
    drag = null;
    readyAnnounced = false;
    setTransition(true);
    render(0, 'rest');
    if (announce) live.textContent = 'Chưa đủ ngưỡng, chưa tải lại trang';
    window.setTimeout(function () {
      if (state === 'rest') {
        var col = column();
        if (col) {
          col.style.transform = '';
          col.style.transition = '';
          col.style.willChange = '';
        }
      }
    }, 320);
  }

  function doReload() {
    state = 'loading';
    setTransition(true);
    render(HOLD_PX, 'loading');
    live.textContent = 'Đang tải lại trang';
    window.setTimeout(function () {
      window.location.reload();
    }, 60);
  }

  function startReload() {
    drag = null;
    readyAnnounced = false;
    if (isSyncing()) {
      state = 'waiting-sync';
      setTransition(true);
      render(HOLD_PX, 'waiting-sync');
      live.textContent = 'Sẽ tải lại sau khi đồng bộ xong';
      if (syncTimer) window.clearInterval(syncTimer);
      syncTimer = window.setInterval(function () {
        if (!isSyncing()) {
          window.clearInterval(syncTimer);
          syncTimer = null;
          doReload();
        }
      }, 500);
      return;
    }
    doReload();
  }

  function onPointerDown(e) {
    if (state === 'loading' || state === 'waiting-sync') return;
    if (drag) {
      /* Ngon thu hai (pinch/zoom): huy cu chi keo, khong reload. */
      resetPull(false);
      return;
    }
    if (e.pointerType !== 'touch' && e.pointerType !== 'pen') return;
    if (e.isPrimary === false) return;
    if (window.scrollY > 0) return;
    if (window.visualViewport && window.visualViewport.scale > 1.01) return;
    if (overlayOpen() || blockedTarget(e.target)) return;
    mount();
    drag = {
      id: e.pointerId,
      startX: e.clientX,
      startY: e.clientY,
      claimed: false
    };
    state = 'tracking';
    readyAnnounced = false;
    setTransition(false);
    var col = column();
    if (col) col.style.willChange = 'transform';
  }

  function onPointerMove(e) {
    if (!drag || e.pointerId !== drag.id) return;
    if (window.scrollY > 0 || overlayOpen()) {
      resetPull(false);
      return;
    }
    var dx = e.clientX - drag.startX;
    var dy = e.clientY - drag.startY;
    if (!drag.claimed) {
      if (dy < 8) return;
      if (Math.abs(dx) > Math.abs(dy)) {
        /* Vuot ngang (lat the/chuyen muc): tra cu chi cho trang. */
        drag = null;
        state = 'rest';
        return;
      }
      drag.claimed = true;
      state = 'pulling';
    }
    if (dy <= 0) {
      render(0, 'rest');
      return;
    }
    if (e.cancelable) e.preventDefault();
    var px = Math.min(Math.sqrt(dy) * 9, MAX_PULL);
    var ready = px >= THRESHOLD;
    render(px, ready ? 'ready' : 'pulling');
    if (ready && !readyAnnounced) {
      readyAnnounced = true;
      live.textContent = 'Thả để tải lại trang';
    } else if (!ready) {
      readyAnnounced = false;
    }
  }

  function onTouchMove(e) {
    /* Khoa overscroll/native pull-to-refresh chi khi cu chi da duoc
     * phan loai la keo xuong o dinh trang; truoc do khong chan cuon. */
    if (drag && drag.claimed && e.cancelable) e.preventDefault();
  }

  function finishDrag(e, cancelled) {
    if (!drag || e.pointerId !== drag.id) return;
    var claimed = drag.claimed;
    if (claimed && pullPx > 8) {
      /* Keo tu nut/the roi tha: khong de click cham/dieu huong kich hoat. */
      suppressClickUntil = Date.now() + 450;
    }
    if (!cancelled && claimed && pullPx >= THRESHOLD) {
      startReload();
    } else if (claimed) {
      resetPull(!cancelled && pullPx > 6);
    } else {
      drag = null;
      state = 'rest';
      render(0, 'rest');
    }
  }

  document.addEventListener('pointerdown', onPointerDown, true);
  document.addEventListener('pointermove', onPointerMove, { passive: false });
  document.addEventListener('touchmove', onTouchMove, { passive: false });
  document.addEventListener('pointerup', function (e) {
    finishDrag(e, false);
  }, true);
  document.addEventListener('pointercancel', function (e) {
    finishDrag(e, true);
  }, true);
  document.addEventListener('click', function (e) {
    if (Date.now() < suppressClickUntil) {
      e.preventDefault();
      e.stopPropagation();
      suppressClickUntil = 0;
    }
  }, true);

  /* WCAG 2.5.7: nut "Tai lai trang" o footer la duong bam mot cham
   * thay keo xuong; dung chung startReload de van hoan khi dang
   * dong bo, khong cat ngang sync. */
  function wireReloadButton() {
    var btn = document.getElementById('footerReloadBtn');
    if (!btn || btn._pullRefreshWired) return;
    btn._pullRefreshWired = true;
    btn.addEventListener('click', function () {
      if (state === 'loading' || state === 'waiting-sync') return;
      mount();
      startReload();
    });
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', wireReloadButton);
  } else {
    wireReloadButton();
  }

  window.MarubatsuPullRefresh = {
    threshold: THRESHOLD,
    maxPull: MAX_PULL,
    reload: startReload,
    getState: function () { return state; },
    getPullPx: function () { return pullPx; }
  };
})();
