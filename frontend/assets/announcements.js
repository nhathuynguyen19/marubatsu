/* Chuong thong bao Marubatsu (Chu tich lenh code 21:07 15/12/2026,
 * mock da duyet 13:12). Chuong 44x44 truoc Dang nhap/avatar, huy
 * hieu do so chua doc toi da 9+, mobile bottom sheet 88dvh,
 * tablet/desktop panel phai 420px. Mo danh sach KHONG danh dau;
 * mo chi tiet danh dau muc do; Danh dau tat ca xoa huy hieu.
 * Khach: id da doc luu localStorage (tran 200), khong gui id khach
 * len server. Dang nhap: is_read/unread_count tu server, lan dau
 * gop union id khach roi xoa khoa khach; cache gan user, dang xuat/
 * doi tai khoan xoa cache tai khoan cu (khong lo reads cho khach).
 * Version moi chua mo panel: huy hieu toi thieu 1, khong popup.
 * Hop dong API packet Backend muc 5. Noi dung text thuan: chi gan
 * textContent, CTA chi path noi bo bat dau / khong //. */
(function () {
  'use strict';
  if (window.MarubatsuAnnouncements) return;

  var GUEST_KEY = 'marubatsu-announcements-read-v1';
  var VERSION_KEY = 'marubatsu-announcements-version-seen-v1';
  var CACHE_PREFIX = 'marubatsu-announcements-cache-v1:';
  var LAST_USER_KEY = 'marubatsu-announcements-last-user-v1';
  var MAX_GUEST_READ = 200;
  var PAGE_LIMIT = 20;
  var CATEGORY_LABELS = {
    feature: 'Tính năng mới', fix: 'Sửa lỗi', version: 'Phiên bản'
  };

  var bell = null, badge = null, panel = null, backdrop = null;
  var panelBody = null, markAllBtn = null, closeBtn = null, liveEl = null;
  var user = null, items = [], nextCursor = null, recentIds = [];
  var unread = 0, versionUnseen = false, currentVersion = null;
  var panelOpen = false, view = 'list', detailId = null;
  var listLoaded = false, lastCountAt = 0, prevOverflow = '';
  var guestRead = loadGuestRead();

  function loadGuestRead() {
    try {
      var raw = JSON.parse(localStorage.getItem(GUEST_KEY) || '[]');
      if (Array.isArray(raw)) return raw.map(String).slice(-MAX_GUEST_READ);
    } catch (e) {}
    return [];
  }
  function saveGuestRead() {
    guestRead = guestRead.slice(-MAX_GUEST_READ);
    try {
      if (guestRead.length) localStorage.setItem(GUEST_KEY, JSON.stringify(guestRead));
      else localStorage.removeItem(GUEST_KEY);
    } catch (e) {}
  }
  function isGuestRead(id) { return guestRead.indexOf(String(id)) >= 0; }
  function addGuestRead(ids) {
    ids.forEach(function (id) {
      id = String(id);
      if (!isGuestRead(id)) guestRead.push(id);
    });
    saveGuestRead();
  }

  function api(path, opts) {
    if (window.MarubatsuAuth && window.MarubatsuAuth.api) {
      return window.MarubatsuAuth.api(path, opts || {});
    }
    opts = opts || {};
    return fetch(path, {
      method: opts.method || 'GET',
      headers: { 'Content-Type': 'application/json' },
      body: opts.body ? JSON.stringify(opts.body) : undefined
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        if (!res.ok) {
          var err = new Error((data && data.detail) || ('Có lỗi xảy ra (' + res.status + ').'));
          err.status = res.status; err.data = data; throw err;
        }
        return data;
      });
    });
  }

  function isInternalPath(p) {
    return typeof p === 'string' && p.charAt(0) === '/' && p.charAt(1) !== '/' &&
      p.indexOf('\\') < 0;
  }
  function categoryLabel(c) { return CATEGORY_LABELS[c] || 'Thông báo'; }
  function fmtDate(iso) {
    if (!iso) return '';
    var d = new Date(iso);
    if (isNaN(d.getTime())) return '';
    return d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' });
  }
  function itemRead(it) {
    if (user) return it.is_read === true;
    return isGuestRead(it.id);
  }

  function injectStyle() {
    if (document.getElementById('announcementStyle')) return;
    var st = document.createElement('style');
    st.id = 'announcementStyle';
    st.textContent = [
      '.mb-bell-btn{position:relative;width:44px;height:44px;flex:none;display:grid;place-items:center;border:1px solid #E5E7EB;border-radius:999px;background:#fff;color:#374151;cursor:pointer;padding:0}',
      '.dark .mb-bell-btn{border-color:#2A2A2A;background:#1C1C1E;color:#D1D5DB}',
      '.mb-bell-btn:hover{background:#F1F3F5}.dark .mb-bell-btn:hover{background:#262626}',
      '.mb-bell-btn:focus-visible,.mb-ann-close:focus-visible,.mb-ann-markall:focus-visible,.mb-ann-item:focus-visible,.mb-ann-back:focus-visible,.mb-ann-more:focus-visible,.mb-ann-retry:focus-visible,.mb-ann-cta:focus-visible{outline:3px solid #7FA3D8;outline-offset:2px}',
      '.mb-bell-badge{position:absolute;top:-3px;right:-3px;min-width:19px;height:19px;padding:0 5px;display:grid;place-items:center;border:2px solid #F8F9FA;border-radius:999px;background:#DC2626;color:#fff;font-size:11px;font-weight:800;line-height:1;box-sizing:border-box}',
      '.dark .mb-bell-badge{border-color:#0F0F0F}',
      '.mb-bell-badge[hidden]{display:none}',
      '.mb-ann-backdrop{position:fixed;inset:0;z-index:90;background:rgba(15,23,42,.48);opacity:0;pointer-events:none;transition:opacity .2s ease}',
      '.mb-ann-backdrop.open{opacity:1;pointer-events:auto}',
      '.mb-ann-panel{position:fixed;z-index:91;left:0;right:0;bottom:0;height:min(88dvh,760px);display:flex;flex-direction:column;background:#fff;color:#1A1A1A;border-radius:24px 24px 0 0;box-shadow:0 18px 50px rgba(15,23,42,.22);transform:translateY(105%);transition:transform .24s ease;overflow:hidden;box-sizing:border-box}',
      '.dark .mb-ann-panel{background:#1C1C1E;color:#F5F5F5;box-shadow:0 18px 50px rgba(0,0,0,.55)}',
      '.mb-ann-panel.open{transform:none}',
      '.mb-ann-panel[hidden]{display:none}',
      '.mb-ann-grab{width:44px;height:5px;border-radius:999px;background:#E5E7EB;margin:10px auto 2px;flex:none;touch-action:none}',
      '.dark .mb-ann-grab{background:#2A2A2A}',
      '.mb-ann-head{display:flex;flex-direction:column;gap:2px;padding:12px 16px 12px;border-bottom:1px solid #E5E7EB;flex:none;touch-action:none}',
      '.dark .mb-ann-head{border-color:#2A2A2A}',
      '.mb-ann-head-row{display:flex;align-items:center;gap:8px}',
      '.mb-ann-head h2{font-size:24px;line-height:1.2;margin:0;font-weight:800;white-space:nowrap}',
      '.mb-ann-head p{margin:3px 0 0;color:#6B7280;font-size:13px;line-height:1.45}',
      '.dark .mb-ann-head p{color:#9CA3AF}',
      '.mb-ann-head-actions{margin-left:auto;display:flex;gap:4px;align-items:center;flex:none}',
      '.mb-ann-markall{min-height:44px;border:0;background:transparent;color:#2F4B7C;font-weight:800;font-size:13.5px;padding:0 8px;cursor:pointer;border-radius:999px}',
      '.dark .mb-ann-markall{color:#8AA6D6}',
      '.mb-ann-markall:disabled{color:#9CA3AF;cursor:default}',
      '.mb-ann-close{width:44px;height:44px;flex:none;border:0;border-radius:999px;background:#F1F3F5;color:inherit;font-size:22px;cursor:pointer;display:grid;place-items:center}',
      '.dark .mb-ann-close{background:#262626}',
      '.mb-ann-body{overflow-y:auto;padding:10px 12px calc(18px + env(safe-area-inset-bottom));flex:1;min-height:0}',
      '.mb-ann-summary{display:flex;align-items:center;gap:8px;margin:4px 6px 10px;color:#6B7280;font-size:13px}',
      '.dark .mb-ann-summary{color:#9CA3AF}',
      '.mb-ann-summary i{width:9px;height:9px;border-radius:999px;background:#DC2626;flex:none}',
      '.mb-ann-item{position:relative;width:100%;display:block;text-align:left;border:1px solid transparent;background:transparent;color:inherit;border-radius:16px;padding:15px 14px 15px 30px;cursor:pointer;box-sizing:border-box;min-height:44px}',
      '.mb-ann-item:hover{background:#F1F3F5}.dark .mb-ann-item:hover{background:#262626}',
      '.mb-ann-item.unread{background:#EEF2F8;border-color:rgba(47,75,124,.18)}',
      '.dark .mb-ann-item.unread{background:#26344D}',
      '.mb-ann-dot{position:absolute;left:13px;top:22px;width:9px;height:9px;border-radius:999px;background:#DC2626}',
      '.mb-ann-item.read .mb-ann-dot{background:transparent;border:1px solid #E5E7EB}',
      '.dark .mb-ann-item.read .mb-ann-dot{border-color:#2A2A2A}',
      '.mb-ann-meta{display:flex;flex-wrap:wrap;gap:7px;align-items:center;margin-bottom:7px;color:#6B7280;font-size:12px}',
      '.dark .mb-ann-meta{color:#9CA3AF}',
      '.mb-ann-chip{display:inline-flex;align-items:center;min-height:24px;padding:2px 8px;border-radius:999px;font-weight:800}',
      '.mb-ann-chip.feature{background:#E0F2FE;color:#075985}',
      '.mb-ann-chip.fix{background:#DCFCE7;color:#15803D}',
      '.mb-ann-chip.version{background:#FEF3C7;color:#B45309}',
      '.dark .mb-ann-chip.feature{background:#082F49;color:#7DD3FC}',
      '.dark .mb-ann-chip.fix{background:#052E16;color:#4ADE80}',
      '.dark .mb-ann-chip.version{background:#451A03;color:#FBBF24}',
      '.mb-ann-item h3{font-size:16px;line-height:1.4;margin:0 0 5px}',
      '.mb-ann-item.read h3{font-weight:600;color:#6B7280}',
      '.dark .mb-ann-item.read h3{color:#9CA3AF}',
      '.mb-ann-item p{margin:0;color:#6B7280;font-size:14px;line-height:1.5}',
      '.dark .mb-ann-item p{color:#9CA3AF}',
      '.mb-ann-readlabel{margin-top:8px;color:#15803D;font-size:12px;font-weight:800}',
      '.dark .mb-ann-readlabel{color:#4ADE80}',
      '.mb-ann-detail{padding:8px 6px 4px}',
      '.mb-ann-back{min-height:44px;border:0;background:transparent;color:#2F4B7C;font-weight:800;padding:0 4px;cursor:pointer;border-radius:999px}',
      '.dark .mb-ann-back{color:#8AA6D6}',
      '.mb-ann-detail h3{font-size:27px;line-height:1.25;margin:8px 0 10px}',
      '.mb-ann-detail .mb-ann-lead{color:#6B7280;line-height:1.65;margin:0 0 14px}',
      '.dark .mb-ann-detail .mb-ann-lead{color:#9CA3AF}',
      '.mb-ann-detail .mb-ann-text{line-height:1.7;white-space:pre-line;overflow-wrap:anywhere;margin:0 0 18px}',
      '.mb-ann-cta{display:inline-flex;align-items:center;min-height:48px;border-radius:999px;background:#2F4B7C;color:#fff;font-weight:800;padding:0 20px;text-decoration:none}',
      '.mb-ann-foot{margin-top:22px;padding-top:16px;border-top:1px solid #E5E7EB;color:#6B7280;font-size:13px;line-height:1.55}',
      '.dark .mb-ann-foot{border-color:#2A2A2A;color:#9CA3AF}',
      '.mb-ann-state{padding:54px 24px;text-align:center}',
      '.mb-ann-state h3{margin:0 0 8px;font-size:20px}',
      '.mb-ann-state p{color:#6B7280;line-height:1.6;margin:0 auto 18px;max-width:340px}',
      '.dark .mb-ann-state p{color:#9CA3AF}',
      '.mb-ann-retry,.mb-ann-more{position:relative;min-height:44px;border:0;border-radius:999px;background:#2F4B7C;color:#fff;font-weight:800;padding:0 20px;cursor:pointer}',
      '.mb-ann-more{display:block;margin:14px auto 4px;background:transparent;color:#2F4B7C;border:1px solid #E5E7EB}',
      '.dark .mb-ann-more{color:#8AA6D6;border-color:#2A2A2A}',
      '.mb-ann-skeleton{height:104px;border-radius:16px;background:linear-gradient(100deg,#F1F3F5 40%,#EEF2F8 50%,#F1F3F5 60%);background-size:200% 100%;animation:mb-ann-shimmer 1.2s infinite;margin:10px 2px}',
      '.dark .mb-ann-skeleton{background:linear-gradient(100deg,#262626 40%,#26344D 50%,#262626 60%);background-size:200% 100%}',
      '@keyframes mb-ann-shimmer{to{background-position:-200% 0}}',
      '.mb-ann-alert{margin:10px 2px;padding:12px 14px;border-radius:16px;background:#FEF2F2;border:1px solid #FECACA;color:#991B1B;font-size:14px;line-height:1.5}',
      '.dark .mb-ann-alert{background:rgba(220,38,38,.12);border-color:rgba(248,113,113,.35);color:#FCA5A5}',
      '.mb-ann-live{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}',
      '@media(min-width:768px){.mb-ann-panel{left:auto;top:0;right:0;bottom:0;width:420px;height:auto;border-radius:24px 0 0 24px;transform:translateX(105%)}.mb-ann-panel.open{transform:none}.mb-ann-grab{display:none}.mb-ann-head{padding-top:20px}}',
      '@media(prefers-reduced-motion:reduce){.mb-ann-panel,.mb-ann-backdrop{transition:none}.mb-ann-skeleton{animation:none}}'
    ].join('\n');
    document.head.appendChild(st);
  }

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function buildPanel() {
    backdrop = el('div', 'mb-ann-backdrop');
    backdrop.id = 'announcementBackdrop';
    panel = el('section', 'mb-ann-panel');
    panel.id = 'announcementPanel';
    panel.setAttribute('role', 'dialog');
    panel.setAttribute('aria-modal', 'true');
    panel.setAttribute('aria-labelledby', 'announcementPanelTitle');
    panel.setAttribute('aria-describedby', 'announcementPanelDesc');
    panel.hidden = true;
    var grab = el('div', 'mb-ann-grab');
    grab.setAttribute('aria-hidden', 'true');
    var head = el('div', 'mb-ann-head');
    var headRow = el('div', 'mb-ann-head-row');
    var h2 = el('h2', null, 'Thông báo');
    h2.id = 'announcementPanelTitle';
    var desc = el('p', null, 'Tính năng mới, sửa lỗi và phiên bản Marubatsu.');
    desc.id = 'announcementPanelDesc';
    headRow.appendChild(h2);
    var actions = el('div', 'mb-ann-head-actions');
    markAllBtn = el('button', 'mb-ann-markall', 'Đánh dấu tất cả đã xem');
    markAllBtn.type = 'button';
    closeBtn = el('button', 'mb-ann-close', '×');
    closeBtn.type = 'button';
    closeBtn.setAttribute('aria-label', 'Đóng thông báo');
    actions.appendChild(markAllBtn); actions.appendChild(closeBtn);
    headRow.appendChild(actions);
    head.appendChild(headRow); head.appendChild(desc);
    panelBody = el('div', 'mb-ann-body');
    panelBody.id = 'announcementPanelBody';
    panel.appendChild(grab); panel.appendChild(head); panel.appendChild(panelBody);
    liveEl = el('p', 'mb-ann-live');
    liveEl.id = 'announcementLive';
    liveEl.setAttribute('aria-live', 'polite');
    document.body.appendChild(backdrop);
    document.body.appendChild(panel);
    document.body.appendChild(liveEl);

    backdrop.addEventListener('click', closePanel);
    closeBtn.addEventListener('click', closePanel);
    markAllBtn.addEventListener('click', markAll);
    /* WCAG 2.1.2: nghe o document (bind mot lan) — focus roi ra BODY
       thi Escape van dong, Tab keo vao lai panel. */
    if (!buildPanel._kbBound) {
      buildPanel._kbBound = true;
      document.addEventListener('keydown', onPanelKeydown);
    }
    bindDrag(grab); bindDrag(head);
  }

  function bindDrag(handle) {
    var startY = null, dy = 0;
    handle.addEventListener('pointerdown', function (e) {
      if (window.innerWidth >= 768) return;
      startY = e.clientY; dy = 0;
      panel.style.transition = 'none';
    });
    handle.addEventListener('pointermove', function (e) {
      if (startY == null) return;
      dy = Math.max(0, e.clientY - startY);
      panel.style.transform = 'translateY(' + dy + 'px)';
    });
    function end(cancelled) {
      if (startY == null) return;
      startY = null;
      panel.style.transition = '';
      panel.style.transform = '';
      /* WCAG 2.5.2: pointercancel la huy thao tac — panel o lai,
       * chi pointerup qua nguong moi dong. */
      if (!cancelled && dy > 80) closePanel();
      dy = 0;
    }
    handle.addEventListener('pointerup', function () { end(false); });
    handle.addEventListener('pointercancel', function () { end(true); });
  }

  function onPanelKeydown(e) {
    if (!panelOpen) return;
    if (e.key === 'Escape') { e.preventDefault(); closePanel(); return; }
    if (e.key !== 'Tab') return;
    var focusables = Array.prototype.slice.call(
      panel.querySelectorAll('button:not(:disabled),a[href],input,select,textarea')
    ).filter(function (n) { return n.offsetParent !== null; });
    if (!focusables.length) return;
    var first = focusables[0], last = focusables[focusables.length - 1];
    if (e.shiftKey && (document.activeElement === first || !panel.contains(document.activeElement))) {
      e.preventDefault(); last.focus();
    } else if (!e.shiftKey && (document.activeElement === last || !panel.contains(document.activeElement))) {
      e.preventDefault(); first.focus();
    }
  }

  var announcedOnce = false;
  function updateBadge(announce) {
    var display = Math.max(unread, versionUnseen ? 1 : 0);
    if (badge) {
      badge.hidden = display === 0;
      badge.textContent = display > 9 ? '9+' : String(display);
    }
    var label = unread > 0
      ? 'Thông báo, ' + unread + ' thông báo chưa đọc'
      : (versionUnseen
        ? 'Thông báo, có phiên bản mới chưa xem'
        : 'Thông báo, không có thông báo chưa đọc');
    if (bell) bell.setAttribute('aria-label', label);
    if (markAllBtn) {
      var markAllHadFocus = document.activeElement === markAllBtn;
      markAllBtn.disabled = unread === 0;
      if (markAllHadFocus && unread === 0 && panelOpen && closeBtn) closeBtn.focus();
      markAllBtn.textContent = unread === 0 ? 'Đã xem tất cả' : 'Đánh dấu tất cả đã xem';
    }
    if (announce && announcedOnce && liveEl) liveEl.textContent = label + '.';
    announcedOnce = true;
  }

  function versionKey() {
    return VERSION_KEY + ':' + (user ? String(user.id) : 'guest');
  }
  function checkVersion() {
    function apply(v) {
      if (!v) return;
      currentVersion = String(v);
      var seen = null;
      try { seen = localStorage.getItem(versionKey()); } catch (e) {}
      if (seen == null) {
        /* Lan dau tren may nay: lay ban hien tai lam moc, khong do oan. */
        try { localStorage.setItem(versionKey(), currentVersion); } catch (e) {}
        versionUnseen = false;
      } else {
        versionUnseen = seen !== currentVersion;
      }
      updateBadge(false);
    }
    if (window.__marubatsuVersion) { apply(window.__marubatsuVersion); return; }
    fetch('/__version', { cache: 'no-store' })
      .then(function (r) { return r.text(); })
      .then(apply).catch(function () {});
  }
  function markVersionSeen() {
    if (!currentVersion) return;
    try { localStorage.setItem(versionKey(), currentVersion); } catch (e) {}
    if (versionUnseen) { versionUnseen = false; updateBadge(true); }
  }

  function clearStaleUserCache() {
    var last = null;
    try { last = localStorage.getItem(LAST_USER_KEY); } catch (e) {}
    var cur = user ? String(user.id) : '';
    if (last && last !== cur) {
      try { localStorage.removeItem(CACHE_PREFIX + last); } catch (e) {}
    }
    try {
      if (cur) localStorage.setItem(LAST_USER_KEY, cur);
      else localStorage.removeItem(LAST_USER_KEY);
    } catch (e) {}
  }
  function saveUserCache() {
    if (!user) return;
    try {
      localStorage.setItem(CACHE_PREFIX + String(user.id),
        JSON.stringify({ unread: unread, at: Date.now() }));
    } catch (e) {}
  }

  function mergeGuestReads() {
    /* Gop union id khach len tai khoan mot lan, roi xoa khoa khach
     * da gop. Id khong con ton tai (404) bo qua; loi khac giu lai
     * de lan sau gop tiep, khong mat trang thai. */
    if (!user || !guestRead.length) return Promise.resolve();
    var pending = guestRead.slice();
    var keep = [];
    var chain = Promise.resolve();
    pending.forEach(function (id) {
      chain = chain.then(function () {
        return api('/announcements/' + encodeURIComponent(id) + '/read',
          { method: 'POST', body: {} })
          .catch(function (err) {
            if (!err || err.status !== 404) keep.push(id);
          });
      });
    });
    return chain.then(function () {
      guestRead = keep;
      saveGuestRead();
    });
  }

  function parseUnread(data) {
    data = data || {};
    if (user) {
      var n = data.unread_count != null ? data.unread_count
        : (data.unread != null ? data.unread : data.count);
      if (typeof n === 'number') unread = Math.max(0, n);
      return;
    }
    var total = data.total_published != null ? data.total_published
      : (data.total != null ? data.total : null);
    var ids = data.recent_ids || data.published_ids || data.ids || [];
    recentIds = (Array.isArray(ids) ? ids : []).map(function (x) {
      return String(x && typeof x === 'object' ? x.id : x);
    });
    if (typeof data.unread_count === 'number' && total == null) {
      unread = Math.max(0, data.unread_count);
      return;
    }
    if (typeof total === 'number') {
      var recentUnread = recentIds.filter(function (id) {
        return !isGuestRead(id);
      }).length;
      unread = Math.max(recentUnread, total - guestRead.length, 0);
      if (total <= recentIds.length) unread = recentUnread;
    }
  }

  function refreshCount() {
    lastCountAt = Date.now();
    return mergeGuestReads()
      .then(function () { return api('/announcements/unread-count'); })
      .then(function (data) {
        parseUnread(data);
        saveUserCache();
        updateBadge(true);
      })
      .catch(function () {
        /* Loi tai so: giu huy hieu gan nhat, khong chan hoc. */
      });
  }

  function metaRow(it) {
    var meta = el('div', 'mb-ann-meta');
    var chip = el('span', 'mb-ann-chip ' + (it.category || ''), categoryLabel(it.category));
    meta.appendChild(chip);
    var when = it.version_label || fmtDate(it.published_at || it.created_at);
    if (when) meta.appendChild(el('span', null, String(when)));
    if (it.version_label && (it.published_at || it.created_at)) {
      meta.appendChild(el('span', null, '· ' + fmtDate(it.published_at || it.created_at)));
    }
    return meta;
  }

  function renderList() {
    view = 'list'; detailId = null;
    panelBody.textContent = '';
    var summary = el('div', 'mb-ann-summary');
    if (unread > 0) {
      var dot = el('i'); dot.setAttribute('aria-hidden', 'true');
      summary.appendChild(dot);
    }
    summary.appendChild(el('span', null,
      (unread > 0 ? unread + ' thông báo chưa đọc' : 'Bạn đã xem hết thông báo') +
      ' · ' + (user ? 'đồng bộ theo tài khoản' : 'khách: nhớ trên máy này')));
    panelBody.appendChild(summary);
    if (!items.length) {
      var state = el('div', 'mb-ann-state');
      state.appendChild(el('h3', null, 'Chưa có thông báo nào'));
      state.appendChild(el('p', null,
        'Khi Marubatsu có tính năng mới, sửa lỗi hoặc phiên bản mới, thông báo sẽ hiện ở đây.'));
      panelBody.appendChild(state);
      return;
    }
    items.forEach(function (it) {
      var read = itemRead(it);
      var btn = el('button', 'mb-ann-item ' + (read ? 'read' : 'unread'));
      btn.type = 'button';
      btn.setAttribute('aria-label',
        (it.title || 'Thông báo') + '. ' + (read ? 'Đã xem' : 'Chưa đọc'));
      var dot = el('span', 'mb-ann-dot');
      dot.setAttribute('aria-hidden', 'true');
      btn.appendChild(dot);
      btn.appendChild(metaRow(it));
      btn.appendChild(el('h3', null, it.title || ''));
      if (it.summary) btn.appendChild(el('p', null, it.summary));
      if (read) btn.appendChild(el('div', 'mb-ann-readlabel', '✓ Đã xem'));
      btn.addEventListener('click', function () { openDetail(it); });
      panelBody.appendChild(btn);
    });
    if (nextCursor) {
      var more = el('button', 'mb-ann-more', 'Xem thêm thông báo cũ hơn');
      more.type = 'button';
      more.addEventListener('click', function () {
        more.disabled = true;
        more.textContent = 'Đang tải…';
        loadList(true).then(function () {
          var next = panelBody.querySelector('.mb-ann-more');
          if (next) next.focus();
        });
      });
      panelBody.appendChild(more);
    }
  }

  function renderLoading() {
    panelBody.textContent = '';
    var wrap = el('div');
    wrap.setAttribute('role', 'status');
    wrap.setAttribute('aria-label', 'Đang tải thông báo');
    for (var i = 0; i < 3; i++) wrap.appendChild(el('div', 'mb-ann-skeleton'));
    panelBody.appendChild(wrap);
  }

  function renderError() {
    panelBody.textContent = '';
    var state = el('div', 'mb-ann-state');
    state.appendChild(el('h3', null, 'Không tải được thông báo'));
    state.appendChild(el('p', null,
      'Kết nối đang gián đoạn. Chấm đỏ vẫn giữ nguyên, bạn học tiếp bình thường và thử lại sau.'));
    var retry = el('button', 'mb-ann-retry', 'Thử lại');
    retry.type = 'button';
    retry.addEventListener('click', function () {
      renderLoading();
      loadList(false).catch(renderError);
    });
    state.appendChild(retry);
    panelBody.appendChild(state);
  }

  function loadList(append) {
    var path = '/announcements?limit=' + PAGE_LIMIT +
      (append && nextCursor ? '&cursor=' + encodeURIComponent(nextCursor) : '');
    return api(path).then(function (data) {
      data = data || {};
      var list = data.items || data.announcements || (Array.isArray(data) ? data : []);
      items = append ? items.concat(list) : list;
      nextCursor = data.next_cursor || data.nextCursor || data.cursor || null;
      if (user && typeof data.unread_count === 'number') {
        unread = Math.max(0, data.unread_count);
        saveUserCache();
      }
      if (!user) {
        recentIds = items.map(function (it) { return String(it.id); });
        if (!append) {
          unread = items.filter(function (it) { return !itemRead(it); }).length +
            Math.max(0, unread - items.length);
          if (!nextCursor) {
            unread = items.filter(function (it) { return !itemRead(it); }).length;
          }
        }
      }
      listLoaded = true;
      updateBadge(false);
      if (panelOpen && view === 'list') renderList();
    });
  }

  function showPanelAlert(msg) {
    var old = panelBody.querySelector('.mb-ann-alert');
    if (old) old.remove();
    var box = el('div', 'mb-ann-alert', msg);
    box.setAttribute('role', 'alert');
    panelBody.insertBefore(box, panelBody.firstChild);
    if (liveEl) liveEl.textContent = msg;
  }

  function openDetail(it) {
    view = 'detail'; detailId = String(it.id);
    var wasUnread = !itemRead(it);
    if (wasUnread) {
      /* Optimistic: so giam ngay; API loi thi hoan lai (rollback)
       * kem thong bao, khong mat trang thai that. */
      it.is_read = true;
      unread = Math.max(0, unread - 1);
      updateBadge(true);
      if (!user) {
        addGuestRead([it.id]);
      } else {
        saveUserCache();
        api('/announcements/' + encodeURIComponent(it.id) + '/read',
          { method: 'POST', body: {} })
          .then(function (data) {
            if (data && typeof data.unread_count === 'number') {
              unread = Math.max(0, data.unread_count);
              saveUserCache(); updateBadge(false);
            }
          })
          .catch(function () {
            it.is_read = false;
            unread += 1;
            saveUserCache(); updateBadge(true);
            if (panelOpen && view === 'detail' && detailId === String(it.id)) {
              showPanelAlert('Chưa đánh dấu đã xem được vì kết nối gián đoạn. Thông báo này vẫn tính là chưa đọc; mở lại sau để thử lại.');
            }
          });
      }
    }
    panelBody.textContent = '';
    panelBody.scrollTop = 0;
    var article = el('article', 'mb-ann-detail');
    var back = el('button', 'mb-ann-back', '← Quay lại tất cả thông báo');
    back.type = 'button';
    back.addEventListener('click', function () {
      renderList();
      var first = panelBody.querySelector('.mb-ann-item');
      if (first) first.focus();
    });
    article.appendChild(back);
    article.appendChild(metaRow(it));
    article.appendChild(el('h3', null, it.title || ''));
    if (it.summary) article.appendChild(el('p', 'mb-ann-lead', it.summary));
    if (it.body) article.appendChild(el('p', 'mb-ann-text', it.body));
    if (isInternalPath(it.cta_path)) {
      var cta = el('a', 'mb-ann-cta', it.cta_label || 'Mở tính năng');
      cta.href = it.cta_path;
      article.appendChild(cta);
    }
    var foot = el('div', 'mb-ann-foot',
      '✓ Đã đánh dấu đã xem' + (wasUnread ? ' khi mở chi tiết' : '') + '. ' +
      (user
        ? 'Trạng thái này đồng bộ theo tài khoản.'
        : 'Bạn đang là khách nên trạng thái chỉ nhớ trên máy này; đăng nhập sẽ đồng bộ theo tài khoản.'));
    article.appendChild(foot);
    panelBody.appendChild(article);
    back.focus();
  }

  function markAll() {
    if (unread === 0) return;
    var prevUnread = unread;
    var prevRead = items.map(function (it) { return it.is_read; });
    unread = 0;
    items.forEach(function (it) { it.is_read = true; });
    updateBadge(true);
    if (panelOpen && view === 'list') renderList();
    if (!user) {
      addGuestRead(items.map(function (it) { return it.id; }).concat(recentIds));
      if (liveEl) liveEl.textContent = 'Đã đánh dấu tất cả thông báo là đã xem.';
      return;
    }
    saveUserCache();
    api('/announcements/read-all', { method: 'POST', body: {} })
      .then(function (data) {
        var left = data && (data.unread_count != null ? data.unread_count
          : (data.unread_remaining != null ? data.unread_remaining : data.remaining));
        if (typeof left === 'number') unread = Math.max(0, left);
        saveUserCache(); updateBadge(false);
        if (panelOpen && view === 'list') renderList();
        if (liveEl) liveEl.textContent = 'Đã đánh dấu tất cả thông báo là đã xem.';
      })
      .catch(function () {
        unread = prevUnread;
        items.forEach(function (it, i) { it.is_read = prevRead[i]; });
        saveUserCache(); updateBadge(true);
        if (panelOpen && view === 'list') renderList();
        if (panelOpen) {
          showPanelAlert('Chưa đánh dấu tất cả được vì kết nối gián đoạn. Số chưa đọc đã hoàn lại như cũ; thử lại sau.');
        }
      });
  }

  function openPanel() {
    if (!panel) buildPanel();
    panelOpen = true;
    markVersionSeen();
    panel.hidden = false;
    prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    requestAnimationFrame(function () {
      panel.classList.add('open');
      backdrop.classList.add('open');
      if (bell) bell.setAttribute('aria-expanded', 'true');
      if (listLoaded) renderList(); else renderLoading();
      closeBtn.focus();
      loadList(false).catch(function () {
        if (!listLoaded) renderError();
        else if (view === 'list') {
          renderList();
          showPanelAlert('Chưa làm mới được danh sách vì kết nối gián đoạn. Đang hiện bản gần nhất; chấm đỏ giữ nguyên.');
        }
      });
      refreshCount();
    });
  }

  function closePanel() {
    if (!panelOpen) return;
    panelOpen = false;
    panel.classList.remove('open');
    backdrop.classList.remove('open');
    if (bell) bell.setAttribute('aria-expanded', 'false');
    document.body.style.overflow = prevOverflow;
    var reduced = window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    setTimeout(function () { if (!panelOpen) panel.hidden = true; },
      reduced ? 0 : 240);
    if (bell) bell.focus();
  }

  function init() {
    bell = document.getElementById('announcementBell');
    if (!bell) return;
    badge = document.getElementById('announcementBellBadge');
    injectStyle();
    buildPanel();
    bell.addEventListener('click', openPanel);
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'visible' &&
          Date.now() - lastCountAt > 30000) {
        resolveUser().then(refreshCount);
      }
    });
    window.addEventListener('storage', function (e) {
      if (e.key === 'marubatsu-refresh-token' || e.key === GUEST_KEY) {
        guestRead = loadGuestRead();
        resolveUser().then(refreshCount);
      }
    });
    resolveUser().then(function () {
      checkVersion();
      refreshCount();
    });
  }

  function resolveUser() {
    if (window.MarubatsuAuth && window.MarubatsuAuth.currentUser) {
      return window.MarubatsuAuth.currentUser()
        .then(function (u) { user = u && u.id ? u : null; })
        .catch(function () { user = null; })
        .then(function () { clearStaleUserCache(); });
    }
    user = null;
    clearStaleUserCache();
    return Promise.resolve();
  }

  window.MarubatsuAnnouncements = {
    open: openPanel,
    close: closePanel,
    refresh: function () { return resolveUser().then(refreshCount); },
    _state: function () {
      return { unread: unread, versionUnseen: versionUnseen, user: user };
    }
  };

  /* Cho DOMContentLoaded han: script defer o head chay truoc
   * auth.js (defer o cuoi body) khi readyState='interactive',
   * init ngay se tuong khach va bo gop union dang nhap. */
  if (document.readyState === 'complete') { init(); }
  else { document.addEventListener('DOMContentLoaded', init); }
})();
