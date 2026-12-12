/* Icon feedback theo ngu canh, noi du lieu that sau V29.
 * Nut tron nho xam trung tinh, dau cham than can giua thuoc bo
 * icon app (SVG 24, net 2, dau tron nhu Nghe/Copy), o goc the/hang:
 * Hoc (cung hang bong bong Nghe/Copy), ngu phap, tra cuu, kanji,
 * kana; trang khac: ngu canh trang. Vung cham 44px, mat tron 32px,
 * icon 17px. Bam mo modal feedback san co va hien banner ngu canh
 * context_type / context_id / nhan. Banner dataset duoc layout.js
 * doc khi submit de gui payload context_type/context_id that;
 * page giu rieng trong content/Admin. */
(function () {
  'use strict';
  var ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 6v7"/><path d="M12 17.5h.01"/></svg>';
  var style = document.createElement('style');
  style.textContent =
    '.fb-ctx-btn{width:44px;height:44px;flex:0 0 44px;display:inline-flex;align-items:center;justify-content:center;border:none;background:transparent;cursor:pointer;padding:0;-webkit-tap-highlight-color:transparent}' +
    '.fb-ctx-btn .fb-ctx-face{width:32px;height:32px;border-radius:999px;display:inline-flex;align-items:center;justify-content:center;border:1px solid #D1D5DB;background:#F9FAFB;color:#6B7280;box-shadow:0 1px 3px rgba(0,0,0,.10);transition:background .15s ease,color .15s ease,border-color .15s ease}' +
    '.fb-ctx-btn svg{width:17px;height:17px;display:block}' +
    '.fb-ctx-btn:hover .fb-ctx-face{background:#F3F4F6;color:#4B5563;border-color:#9CA3AF}' +
    '.fb-ctx-btn:focus-visible{outline:2px solid #2F4B7C;outline-offset:1px;border-radius:999px}' +
    '.dark .fb-ctx-btn .fb-ctx-face{border-color:#3A3A3A;background:#262626;color:#D1D5DB}' +
    '.dark .fb-ctx-btn:hover .fb-ctx-face{background:#303030;color:#F3F4F6;border-color:#525252}' +
    '.fb-ctx-host{position:relative}' +
    '.fb-ctx-corner{position:absolute;top:6px;right:6px;z-index:3}' +
    '.fb-ctx-inline{margin-left:auto;align-self:center}' +
    '#feedbackContextBanner{margin-top:12px;border:1px dashed #D1D5DB;background:#F9FAFB;color:#374151;border-radius:12px;padding:10px 12px;font-size:13px;line-height:1.5}' +
    '.dark #feedbackContextBanner{border-color:#3A3A3A;background:#262626;color:#E5E7EB}' +
    '#feedbackContextBanner code{font-size:12px;word-break:break-all}';
  document.head.appendChild(style);

  function text(el) { return el ? (el.textContent || '').trim().replace(/\s+/g, ' ') : ''; }
  function studyWordId() {
    try {
      var raw = window.localStorage.getItem('marubatsu-study-state-v1');
      var s = raw ? JSON.parse(raw) : null;
      return (s && (s.word_id || s.custom_word_id)) || '';
    } catch (e) { return ''; }
  }
  function pageContext() {
    return { type: 'page', id: window.location.pathname, label: document.title || window.location.pathname };
  }
  function openWith(ctx) {
    var modal = document.getElementById('feedbackModal');
    if (!modal) return;
    var banner = document.getElementById('feedbackContextBanner');
    if (!banner) {
      banner = document.createElement('div');
      banner.id = 'feedbackContextBanner';
      var form = document.getElementById('feedbackForm');
      if (form && form.parentNode) form.parentNode.insertBefore(banner, form);
    }
    banner.innerHTML = '';
    var head = document.createElement('div');
    head.innerHTML = '<strong>Góp ý về: </strong>';
    head.appendChild(document.createTextNode(ctx.label || ctx.type));
    var meta = document.createElement('div');
    var code = document.createElement('code');
    code.textContent = 'context_type=' + ctx.type + ' · context_id=' + (ctx.id || '(chưa có)');
    var pageLine = document.createElement('div');
    var pageCode = document.createElement('code');
    pageCode.textContent = 'page=' + window.location.pathname;
    pageLine.appendChild(pageCode);
    meta.appendChild(code);
    banner.appendChild(head); banner.appendChild(meta); banner.appendChild(pageLine);
    banner.dataset.contextType = ctx.type;
    banner.dataset.contextId = ctx.id || '';
    banner.dataset.contextLabel = ctx.label || '';
    modal.classList.remove('hidden');
    var msg = document.getElementById('feedbackMessage');
    if (msg) setTimeout(function () { msg.focus(); }, 50);
  }
  function makeBtn(ctxFn, extraClass) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'fb-ctx-btn' + (extraClass ? ' ' + extraClass : '');
    b.setAttribute('aria-label', 'Báo lỗi / Góp ý về mục này');
    b.title = 'Báo lỗi / Góp ý';
    b.innerHTML = '<span class="fb-ctx-face">' + ICON + '</span>';
    b.addEventListener('click', function (e) {
      e.preventDefault(); e.stopPropagation();
      openWith(ctxFn());
    });
    /* Khong de icon kich hoat lat the / mo chi tiet cua the cha. */
    b.addEventListener('pointerdown', function (e) { e.stopPropagation(); });
    return b;
  }
  function add(host, ctxFn, mode) {
    if (!host || host.querySelector(':scope > .fb-ctx-btn, :scope .fb-ctx-btn[data-fb-ctx="1"]')) return;
    var b = makeBtn(ctxFn, mode === 'corner' ? 'fb-ctx-corner' : 'fb-ctx-inline');
    b.dataset.fbCtx = '1';
    if (mode === 'corner') host.classList.add('fb-ctx-host');
    host.appendChild(b);
  }
  function scan() {
    /* Hoc: cung hang bong bong goc the (Nghe/Copy), khong che Next. */
    var corner = document.getElementById('cardCornerActions');
    if (corner && !corner.querySelector('.fb-ctx-btn')) {
      var sb = makeBtn(function () {
        return { type: 'study_word', id: studyWordId(),
          label: 'Thẻ học · ' + (text(document.getElementById('wordForm')) || 'từ đang học') +
                 ' · ' + text(document.getElementById('lessonBadge')) };
      });
      sb.dataset.fbCtx = '1';
      corner.appendChild(sb);
    }
    document.querySelectorAll('.grammar-card').forEach(function (card) {
      add(card, function () {
        return { type: 'grammar_point', id: card.dataset.id || '',
          label: 'Ngữ pháp · ' + text(card.querySelector('h3,h4,strong')) };
      }, 'corner');
    });
    document.querySelectorAll('#wordList > li').forEach(function (li) {
      add(li, function () {
        return { type: 'lookup_word', id: li.dataset.wordId || '',
          label: 'Tra cứu · ' + text(li.querySelector('.font-jp')) +
                 (li.dataset.lessonName ? ' · ' + li.dataset.lessonName : '') };
      }, 'inline');
    });
    document.querySelectorAll('.kanji-row').forEach(function (li) {
      add(li, function () {
        return { type: 'kanji', id: text(li.querySelector('.kanji-char')),
          label: 'Kanji · ' + text(li.querySelector('.kanji-char')) +
                 ' · ' + text(li.querySelector('.kanji-meaning')) };
      }, 'inline');
    });
    /* Kana: icon o goc bang chu cai (khong chen vao tung o nho). */
    document.querySelectorAll('.kana-cell').forEach(function (cell) {
      if (cell.dataset.fbCtxBound) return;
      cell.dataset.fbCtxBound = '1';
      cell.addEventListener('click', function () {
        window.__fbKanaCtx = { type: 'kana', id: cell.dataset.kana || '',
          label: 'Kana · ' + (cell.dataset.kana || '') + ' (' + (cell.dataset.romaji || '') +
                 ', ' + (cell.dataset.script || '') + ')' };
      });
    });
    var kanaModal = document.getElementById('kanaModal');
    if (kanaModal && !kanaModal.querySelector('.fb-ctx-btn')) {
      var panel = kanaModal.querySelector(':scope > div') || kanaModal;
      add(panel, function () { return window.__fbKanaCtx || pageContext(); }, 'corner');
    }
    document.querySelectorAll('#rankList > li').forEach(function (li) {
      add(li, function () {
        return { type: 'ranking_entry', id: text(li).slice(0, 60),
          label: 'Xếp hạng · ' + text(li).slice(0, 60) };
      }, 'inline');
    });
    var myRank = document.getElementById('myRank');
    if (myRank) add(myRank, function () {
      return { type: 'ranking_entry', id: 'me', label: 'Xếp hạng · Hạng của bạn' };
    }, 'corner');
    if (/ho-so|profile/.test(window.location.pathname)) {
      document.querySelectorAll('section.rounded-2xl').forEach(function (sec) {
        add(sec, function () {
          var h = text(sec.querySelector('h2,h3')) || 'Hồ sơ';
          return { type: 'profile_section', id: h, label: 'Hồ sơ · ' + h };
        }, 'corner');
      });
    }
    /* Ngu canh trang: nut feedback san co (sidebar/FAB) hien banner page. */
    ['feedbackBtn', 'feedbackFab'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el && !el.dataset.fbCtxPage) {
        el.dataset.fbCtxPage = '1';
        el.addEventListener('click', function () {
          setTimeout(function () { openWith(pageContext()); }, 0);
        });
      }
    });
  }
  var timer = null;
  function schedule() { clearTimeout(timer); timer = setTimeout(scan, 120); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', scan);
  else scan();
  new MutationObserver(schedule).observe(document.documentElement, { childList: true, subtree: true });
  window.MarubatsuFeedbackContext = { openWith: openWith, scan: scan };
})();
