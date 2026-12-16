/* Marubatsu — nut X cho moi thong bao tu hien (Chu tich duyet mock
 * 20:30 15/12/2026 + bo sung vien thuoc gon).
 * - Vien thuoc 1 hang thap/gon: cao thi giac 36px, padding 5px doc.
 * - Nut X vung cham 44x44 can giua tuyet doi, tran 4px tren/duoi
 *   vien thuoc, khong day chieu cao thi giac len 44px. Icon/vong
 *   hover chi 30px. Thong bao dai man nho xuong nhieu hang, X van
 *   can giua phai.
 * - Bam X chi an thong bao: khong huy dong bo/tai du lieu, khong xoa
 *   du lieu, khong tu quyet viec cho. Loi giu Thu lai + role alert o
 *   noi goi. Khong cuop focus khi xuat hien; dong thi tra focus ve
 *   phan tu truoc do. Escape khi focus trong thong bao thi dong.
 * - Noi dung moi (chu doi hoac code hien lai) thi thong bao hien lai,
 *   khong bi trang thai da dong cua lan truoc nuot mat.
 */
(function () {
  'use strict';
  if (window.MarubatsuNotify) return;

  var CSS = [
    '.mb-notify-pill{display:flex;align-items:center;gap:8px;min-height:36px;padding:5px 46px 5px 14px;border-radius:999px;box-sizing:border-box;line-height:1.35;overflow-wrap:anywhere}',
    '.mb-notify-pill:not(.fixed):not(.absolute),.mb-notify-box:not(.fixed):not(.absolute),.mb-notify-inline:not(.fixed):not(.absolute){position:relative}',
    '.mb-notify-box{padding-right:46px!important;box-sizing:border-box}',
    '.mb-notify-inline{min-height:36px;padding-right:46px!important;box-sizing:border-box;display:flex;align-items:center}',
    '.mb-notify-x{position:absolute;right:0;top:50%;transform:translateY(-50%);width:44px;height:44px;flex:none;border:0;border-radius:50%;background:transparent;color:inherit;cursor:pointer;pointer-events:auto;z-index:2;display:grid;place-items:center;padding:0;margin:0}',
    '.mb-notify-x::before{content:"";position:absolute;left:50%;top:50%;width:30px;height:30px;border-radius:50%;transform:translate(-50%,-50%);background:transparent}',
    '.mb-notify-x:hover::before{background:rgba(127,127,127,.22)}',
    '.mb-notify-x:focus-visible{outline:3px solid #7FA3D8;outline-offset:-3px}',
    '.mb-notify-x svg{position:relative;width:18px;height:18px;display:block}',
    '.mb-notify-x-top{top:2px;transform:none}',
    '.mb-notify-action{position:relative;height:28px;min-height:28px;align-self:center;flex:none}',
    '.mb-notify-action::after{content:"";position:absolute;left:0;right:0;top:-8px;bottom:-8px}',
    'body.study-minimal .mb-notify-pill{font-size:13px}',
    '@media (prefers-reduced-motion: reduce){.mb-notify-x::before{transition:none}}'
  ].join('\n');

  var X_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
    'stroke-width="2.5" stroke-linecap="round" aria-hidden="true" focusable="false">' +
    '<path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>';

  var SELECTORS = [
    '[data-notify-dismissible]',
    '#copyToast', '#miniToast', '#kanjiCopyToast',
    '#feedbackSuccess', '#selectNotice', '#guestNotice', '#savingWarning', '#addStatus',
    '#vocabStatusBox', '#promptStatus', '#grammarUndoBox',
    '#foundationUndoBox', '[id$="ErrorBox"]', '.mgr-live',
    '#syncStatus', '#logoutStatus', '#requeueNote', '#writeStatus', '#loadNotice',
    '.mb-key-status'
  ].join(',');

  function ensureStyle() {
    if (document.getElementById('mbNotifyStyle')) return;
    var st = document.createElement('style');
    st.id = 'mbNotifyStyle';
    st.textContent = CSS;
    (document.head || document.documentElement).appendChild(st);
  }

  function textOf(el) {
    if (!el) return '';
    var cloneText = '';
    for (var i = 0; i < el.childNodes.length; i++) {
      var n = el.childNodes[i];
      if (n.nodeType === 1 && n.classList && n.classList.contains('mb-notify-x')) continue;
      cloneText += n.textContent || '';
    }
    return cloneText.replace(/\s+/g, ' ').trim();
  }

  function isVisible(el) {
    if (!el || el.hidden || el.classList.contains('hidden')) return false;
    var cs = window.getComputedStyle ? window.getComputedStyle(el) : null;
    if (cs && (cs.display === 'none' || cs.visibility === 'hidden' ||
        cs.opacity === '0')) return false;
    return true;
  }

  function captureReturnFocus(el) {
    var active = document.activeElement;
    if (active && active !== document.body && !el.contains(active)) {
      el._notifyReturnFocus = active;
    }
  }

  function returnFocus(el) {
    var target = el._notifyReturnFocus;
    if (target && target.isConnected && typeof target.focus === 'function') {
      try { target.focus({ preventScroll: true }); return; } catch (e) {}
    }
    var main = document.querySelector('main');
    if (main) {
      if (!main.hasAttribute('tabindex')) main.setAttribute('tabindex', '-1');
      try { main.focus({ preventScroll: true }); } catch (e) {}
    }
  }

  function dismiss(el) {
    if (!el) return;
    cancelAutoHide(el);
    el._notifyDismissing = true;
    el.setAttribute('data-notify-dismissed-text', textOf(el));
    el.classList.add('hidden');
    el.classList.remove('show');
    el._notifyDismissing = false;
    returnFocus(el);
  }

  function show(el) {
    if (!el) return el;
    el.removeAttribute('data-notify-dismissed-text');
    el.classList.remove('hidden');
    captureReturnFocus(el);
    return el;
  }

  function createClose(label, onDismiss) {
    ensureStyle();
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'mb-notify-x';
    btn.innerHTML = X_SVG;
    btn.setAttribute('aria-label',
      'Đóng thông báo' + (label ? ': ' + label : ''));
    if (onDismiss) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        e.stopPropagation();
        onDismiss();
      });
    }
    return btn;
  }

  function enhance(el, opts) {
    if (!el || el.nodeType !== 1) return el;
    opts = opts || {};
    ensureStyle();
    if (opts.pill) el.classList.add('mb-notify-pill');
    else if (el.classList.contains('mb-notify-pill')) { /* giu pill */ }
    else if (opts.inline) el.classList.add('mb-notify-inline');
    else el.classList.add('mb-notify-box');
    if (isVisible(el)) captureReturnFocus(el);
    if (!el.hasAttribute('aria-live')) {
      el.setAttribute('aria-live',
        el.getAttribute('role') === 'alert' ? 'assertive' : 'polite');
    }

    if (opts.onDismiss) el._notifyOnDismiss = opts.onDismiss;
    var existing = el.querySelector(':scope > .mb-notify-x');
    if (existing) {
      if (opts.label) {
        existing.setAttribute('aria-label', 'Đóng thông báo: ' + opts.label);
      }
      return el;
    }

    var label = opts.label || textOf(el).slice(0, 80);
    var btn = createClose(label, function () {
      if (el._notifyOnDismiss) {
        el._notifyOnDismiss();
        returnFocus(el);
      } else {
        dismiss(el);
      }
    });
    if (opts.top) btn.classList.add('mb-notify-x-top');
    el.appendChild(btn);
    el.setAttribute('data-notify-dismissible', '');

    if (!el._notifyEscapeBound) {
      el._notifyEscapeBound = true;
      el.addEventListener('keydown', function (e) {
        if (e.key !== 'Escape') return;
        if (!el.contains(document.activeElement)) return;
        e.preventDefault();
        e.stopPropagation();
        btn.click();
      }, true);
    }
    return el;
  }

  /* Tu an sau ms nhung TAM DUNG dem nguoc khi nguoi dung re chuot
   * hoac Tab focus vao thong bao (WCAG 2.2.1/2.2.2): toast loi kem
   * nut Thu lai khong bien mat giua luc nguoi dung dang doc/tim nut.
   * Roi chuot/focus thi dem tiep phan con lai, khong dem lai tu dau.
   * Goi autoHide lai tren cung el thi thay the hen cu. */
  function cancelAutoHide(el) {
    if (!el || !el._notifyAutoHide) return;
    if (el._notifyAutoHide.timer) clearTimeout(el._notifyAutoHide.timer);
    el._notifyAutoHide = null;
  }

  function autoHide(el, ms, hideFn) {
    if (!el || !(ms > 0) || typeof hideFn !== 'function') return null;
    cancelAutoHide(el);
    var state = {
      remaining: ms, startedAt: 0, timer: null,
      hover: false, focus: false, hideFn: hideFn
    };
    el._notifyAutoHide = state;
    function arm() {
      if (el._notifyAutoHide !== state || state.hover || state.focus) return;
      state.startedAt = Date.now();
      state.timer = setTimeout(function () {
        if (el._notifyAutoHide !== state) return;
        el._notifyAutoHide = null;
        state.hideFn();
      }, state.remaining);
    }
    function pause() {
      if (!state.timer) return;
      clearTimeout(state.timer);
      state.timer = null;
      state.remaining = Math.max(0,
        state.remaining - (Date.now() - state.startedAt));
    }
    if (!el._notifyAutoHideBound) {
      el._notifyAutoHideBound = true;
      el.addEventListener('mouseenter', function () {
        var s = el._notifyAutoHide;
        if (s) { s.hover = true; pauseCurrent(el); }
      });
      el.addEventListener('mouseleave', function () {
        var s = el._notifyAutoHide;
        if (s) { s.hover = false; resumeCurrent(el); }
      });
      el.addEventListener('focusin', function () {
        var s = el._notifyAutoHide;
        if (s) { s.focus = true; pauseCurrent(el); }
      });
      el.addEventListener('focusout', function (e) {
        if (e.relatedTarget && el.contains(e.relatedTarget)) return;
        var s = el._notifyAutoHide;
        if (s) { s.focus = false; resumeCurrent(el); }
      });
    }
    function pauseCurrent(node) {
      var s = node._notifyAutoHide;
      if (s && s._pause) s._pause();
    }
    function resumeCurrent(node) {
      var s = node._notifyAutoHide;
      if (s && s._arm) s._arm();
    }
    state._pause = pause;
    state._arm = arm;
    /* Focus da o san trong thong bao (vd bam Thu lai roi hien lai)
     * thi chua dem cho toi khi focus roi di. */
    if (el.contains(document.activeElement)) state.focus = true;
    arm();
    return state;
  }

  function kindFor(el) {
    if (el.classList.contains('mb-notify-pill') ||
        el.id === 'marubatsuToast' || el.id === 'syncToast' ||
        el.id === 'offlineReadyPill' || el.id === 'loadNotice' || el.id === 'copyToast' ||
        el.id === 'kanjiCopyToast') return { pill: true };
    if (el.id === 'addStatus' || el.id === 'syncStatus' ||
        el.id === 'logoutStatus' || el.id === 'requeueNote' ||
        el.id === 'writeStatus' || el.classList.contains('mgr-live') ||
        el.classList.contains('mb-key-status')) return { inline: true };
    return {};
  }

  function scan(root) {
    ensureStyle();
    var scope = root && root.querySelectorAll ? root : document;
    var nodes = [];
    if (scope !== document && scope.matches && scope.matches(SELECTORS)) {
      nodes.push(scope);
    }
    scope.querySelectorAll(SELECTORS).forEach(function (el) { nodes.push(el); });
    nodes.forEach(function (el) {
      var dismissedText = el.getAttribute('data-notify-dismissed-text');
      if (dismissedText !== null) {
        var nowText = textOf(el);
        var shownAgain = !el.classList.contains('hidden') && !el.hidden;
        if ((nowText && nowText !== dismissedText) || shownAgain) {
          el.removeAttribute('data-notify-dismissed-text');
          el.classList.remove('hidden');
        } else {
          return;
        }
      }
      /* Hop rong chua co noi dung thi chua gan X; observer se quet lai
       * khi chu xuat hien. Toast sao chep co chu mac dinh san. */
      if (!textOf(el) && !el.querySelector('button')) return;
      enhance(el, kindFor(el));
      if (isVisible(el)) captureReturnFocus(el);
    });
  }

  var scanQueued = false;
  function queueScan() {
    if (scanQueued) return;
    scanQueued = true;
    setTimeout(function () {
      scanQueued = false;
      scan(document);
    }, 0);
  }

  function init() {
    scan(document);
    if (window.MutationObserver && document.body) {
      var observer = new MutationObserver(function (mutations) {
        for (var i = 0; i < mutations.length; i++) {
          var m = mutations[i];
          if (m.type === 'attributes' && m.target &&
              m.target._notifyDismissing) continue;
          queueScan();
          return;
        }
      });
      observer.observe(document.body, {
        childList: true, subtree: true, characterData: true,
        attributes: true, attributeFilter: ['class', 'hidden', 'style']
      });
    }
  }

  window.MarubatsuNotify = {
    enhance: enhance,
    scan: scan,
    dismiss: dismiss,
    show: show,
    autoHide: autoHide,
    cancelAutoHide: cancelAutoHide,
    createClose: createClose
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
