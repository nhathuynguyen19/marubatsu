/* Khu Thong bao trong trang Admin/Manager (Chu tich chot 13:16
 * 15/12/2026): Manager chi soan/sua nhap cua minh + xem truoc +
 * gui cho duyet, khong thay nut Dang/Duyet/An/Khoi phuc/Bo; Admin
 * xem moi nhap (ke ca nhap deploy), chinh sua, duyet dang, bo kem
 * ly do, soan dang thang, an/khoi phuc/sua sau dang kem xac nhan.
 * Moi API qua phien quan ly 2FA step-up hien co (manager-admin.js
 * gate + ensureSensitive cho thao tac nhay cam). An nut khong phai
 * bao mat: server van chan 403, loi hien ro, khong mat noi dung
 * dang soan. Hop dong API packet Backend muc 5-6.
 * QA tich hop that 15/12/2026 doi chieu API Backend: preview la
 * GET, "Gui cho duyet" luu nhap roi POST .../submit (submitted_at),
 * ten nguoi soan o field creator_name. */
(function () {
  'use strict';
  if (window.MarubatsuAnnouncementsAdmin) return;

  var LIMITS = { title: 120, summary: 280, body: 4000 };
  var CATEGORY_LABELS = {
    feature: 'Tính năng mới', fix: 'Sửa lỗi', version: 'Phiên bản'
  };
  var STATUS_LABELS = {
    draft: 'Nháp — chờ Admin duyệt', published: 'Đã đăng',
    hidden: 'Đã ẩn', discarded: 'Đã bỏ'
  };
  var SOURCE_LABELS = { manual: 'Soạn tay', deploy: 'Nháp từ deploy' };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>\"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '\"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function api(path, opts) { return window.MarubatsuAuth.api(path, opts || {}); }
  function isInternalPath(p) {
    return typeof p === 'string' && p.charAt(0) === '/' && p.charAt(1) !== '/' &&
      p.indexOf('\\') < 0;
  }
  function fmtDate(iso) {
    if (!iso) return '—';
    var d = new Date(iso);
    return isNaN(d.getTime()) ? '—'
      : d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' });
  }

  function injectStyle() {
    if (document.getElementById('annAdminStyle')) return;
    var st = document.createElement('style');
    st.id = 'annAdminStyle';
    st.textContent = [
      '.ann-admin .mgr-input,.ann-admin .mgr-select,.ann-admin .mgr-textarea{font-size:16px}',
      '@media(min-width:1024px){.ann-admin .mgr-input,.ann-admin .mgr-select,.ann-admin .mgr-textarea{font-size:15px}}',
      '.ann-count{font-size:12.5px;color:#6B7280;margin-top:4px}',
      '.dark .ann-count{color:#9CA3AF}',
      '.ann-count.over{color:#B91C1C;font-weight:800}',
      '.dark .ann-count.over{color:#FCA5A5}',
      '.ann-chip{display:inline-flex;align-items:center;min-height:24px;padding:2px 8px;border-radius:999px;font-weight:800;font-size:12px}',
      '.ann-chip.feature{background:#E0F2FE;color:#075985}.ann-chip.fix{background:#DCFCE7;color:#15803D}.ann-chip.version{background:#FEF3C7;color:#B45309}',
      '.dark .ann-chip.feature{background:#082F49;color:#7DD3FC}.dark .ann-chip.fix{background:#052E16;color:#4ADE80}.dark .ann-chip.version{background:#451A03;color:#FBBF24}',
      '.ann-status{font-weight:800;font-size:13px}',
      '.ann-preview{border:1px solid #EDEDED;border-radius:16px;padding:16px;background:#fff}',
      '.dark .ann-preview{border-color:#262626;background:#1C1C1E}',
      '.ann-preview h4{font-size:20px;margin:8px 0 6px}',
      '.ann-preview .ann-pv-summary{color:#6B7280;line-height:1.6;margin:0 0 10px}',
      '.dark .ann-preview .ann-pv-summary{color:#9CA3AF}',
      '.ann-preview .ann-pv-body{white-space:pre-line;line-height:1.7;overflow-wrap:anywhere;margin:0 0 14px}',
      '.ann-cta{display:inline-flex;align-items:center;min-height:48px;border-radius:999px;background:#2F4B7C;color:#fff;font-weight:800;padding:0 20px;text-decoration:none}',
      '.ann-reason{margin-top:10px;padding:12px;border:1px solid #EDEDED;border-radius:16px}',
      '.dark .ann-reason{border-color:#262626}'
    ].join('\n');
    document.head.appendChild(st);
  }

  function mount(root, opts) {
    opts = opts || {};
    var role = opts.role || 'user';
    var user = opts.user || null;
    var isAdmin = role === 'admin';
    var ensureSensitive = opts.ensureSensitive ||
      function () { return Promise.resolve(true); };
    var live = opts.live || function (msg, isError) {
      var box = root.querySelector('.ann-live');
      if (box) {
        box.textContent = msg || '';
        box.setAttribute('role', isError ? 'alert' : 'status');
      }
    };
    injectStyle();

    var state = {
      items: [], nextCursor: null, editing: null, confirmSave: false
    };

    root.innerHTML =
      '<div class="ann-admin">' +
      '<p class="mgr-muted">' + (isAdmin
        ? 'Admin xem mọi nháp (kể cả nháp từ deploy), chỉnh sửa, duyệt đăng, bỏ kèm lý do, soạn đăng thẳng, ẩn/khôi phục/sửa sau đăng kèm xác nhận. Mọi thao tác ghi nhật ký.'
        : 'Manager chỉ soạn/sửa nháp của mình, xem trước và gửi chờ duyệt. Admin duyệt mới đăng; bạn không tự đăng được.') +
      '</p>' +
      '<div class="mgr-row" style="margin:12px 0">' +
      '<label class="mgr-label" for="annStatusFilter" style="margin:0">Trạng thái</label>' +
      '<select class="mgr-select" id="annStatusFilter" style="width:auto;min-width:170px">' +
      '<option value="">Tất cả trạng thái</option>' +
      '<option value="draft">Nháp — chờ Admin duyệt</option>' +
      '<option value="published">Đã đăng</option>' +
      '<option value="hidden">Đã ẩn</option>' +
      '<option value="discarded">Đã bỏ</option></select>' +
      '<label class="mgr-label" for="annSourceFilter" style="margin:0">Nguồn</label>' +
      '<select class="mgr-select" id="annSourceFilter" style="width:auto;min-width:160px">' +
      '<option value="">Mọi nguồn</option>' +
      '<option value="manual">Soạn tay</option>' +
      '<option value="deploy">Nháp từ deploy</option></select>' +
      '<button class="mgr-btn" type="button" id="annReloadBtn">Tải lại</button></div>' +
      '<div id="annList" class="mgr-grid"><p class="mgr-muted">Đang tải thông báo…</p></div>' +
      '<div class="mgr-row" style="margin-top:12px"><button class="mgr-btn" type="button" id="annMoreBtn" hidden>Xem thêm</button></div>' +
      '<h3 style="font-weight:700;margin:22px 0 10px" id="annFormTitle">Soạn thông báo mới</h3>' +
      '<form id="annForm" class="mgr-grid" novalidate>' +
      '<div><label class="mgr-label" for="annCategory">Loại thông báo</label>' +
      '<select class="mgr-select" id="annCategory">' +
      '<option value="feature">Tính năng mới</option>' +
      '<option value="fix">Sửa lỗi</option>' +
      '<option value="version">Phiên bản</option></select></div>' +
      '<div><label class="mgr-label" for="annTitle">Tiêu đề (tối đa ' + LIMITS.title + ' ký tự)</label>' +
      '<input class="mgr-input" id="annTitle" autocomplete="off">' +
      '<p class="ann-count" id="annTitleCount" aria-live="polite"></p></div>' +
      '<div><label class="mgr-label" for="annSummary">Tóm tắt hiện trong danh sách (tối đa ' + LIMITS.summary + ' ký tự)</label>' +
      '<textarea class="mgr-textarea" id="annSummary" rows="2"></textarea>' +
      '<p class="ann-count" id="annSummaryCount" aria-live="polite"></p></div>' +
      '<div><label class="mgr-label" for="annBody">Nội dung chi tiết, chữ thuần (tối đa ' + LIMITS.body + ' ký tự)</label>' +
      '<textarea class="mgr-textarea" id="annBody" rows="6"></textarea>' +
      '<p class="ann-count" id="annBodyCount" aria-live="polite"></p></div>' +
      '<div class="mgr-grid mgr-grid-2">' +
      '<div><label class="mgr-label" for="annVersionLabel">Nhãn phiên bản (bắt buộc khi loại là Phiên bản)</label>' +
      '<input class="mgr-input" id="annVersionLabel" autocomplete="off" placeholder="Ví dụ: Bản 15/12/2026"></div>' +
      '<div><label class="mgr-label" for="annCtaPath">Đường dẫn nút mở tính năng (nội bộ, bắt đầu bằng /)</label>' +
      '<input class="mgr-input" id="annCtaPath" autocomplete="off" placeholder="Ví dụ: /study"></div></div>' +
      (isAdmin
        ? '<label class="mgr-row" style="min-height:44px"><input type="checkbox" id="annMarkUnread" style="width:20px;height:20px"> ' +
          'Khi sửa thông báo đã đăng: đánh dấu chưa đọc lại cho mọi người (mặc định tắt)</label>'
        : '') +
      '<div id="annConfirmBox" class="ann-reason" hidden>' +
      '<p style="margin:0 0 10px"><strong>Xác nhận lưu sửa đổi cho thông báo đã đăng?</strong> ' +
      'Người học sẽ thấy nội dung mới ngay sau khi lưu.</p>' +
      '<div class="mgr-row"><button class="mgr-btn mgr-btn-primary" type="button" id="annConfirmSaveBtn">Xác nhận lưu</button>' +
      '<button class="mgr-btn" type="button" id="annCancelSaveBtn">Quay lại sửa tiếp</button></div></div>' +
      '<div class="mgr-row">' +
      '<button class="mgr-btn mgr-btn-primary" type="submit" id="annSaveBtn">' +
      (isAdmin ? 'Lưu nháp' : 'Lưu nháp gửi Admin duyệt') + '</button>' +
      (isAdmin
        ? '<button class="mgr-btn mgr-btn-primary" type="button" id="annPublishNowBtn">Đăng ngay</button>'
        : '<button class="mgr-btn" type="button" id="annSubmitBtn">Gửi chờ duyệt</button>') +
      '<button class="mgr-btn" type="button" id="annPreviewBtn">Xem trước như người học</button>' +
      '<button class="mgr-btn" type="button" id="annResetBtn">Soạn mục mới</button></div>' +
      '</form>' +
      '<div id="annPreviewBox" style="margin-top:16px"></div>' +
      '<p class="ann-live mgr-live" aria-live="polite"></p></div>';

    function $(id) { return root.querySelector('#' + id); }
    function errText(err, fallback) {
      if (err && err.status === 409) {
        return 'Bản này đã được sửa ở nơi khác (xung đột revision). ' +
          'Tải lại danh sách rồi sửa trên bản mới nhất; nội dung đang soạn vẫn giữ nguyên ở form.';
      }
      if (err && err.status === 403) {
        return 'Máy chủ từ chối (403): tài khoản không có quyền cho thao tác này, ' +
          'hoặc phiên quản lý 2FA đã hết hạn. Nội dung đang soạn vẫn giữ nguyên.';
      }
      return (err && err.message) || fallback || 'Có lỗi xảy ra. Thử lại sau.';
    }
    function ownItem(it) {
      if (it.is_own != null) return it.is_own === true;
      if (it.mine != null) return it.mine === true;
      var owner = it.created_by != null ? it.created_by
        : (it.created_by_id != null ? it.created_by_id : it.owner_id);
      if (owner != null && user) return String(owner) === String(user.id);
      return null; /* khong biet chu: cu thu, server chan 403 neu sai */
    }
    function canEdit(it) {
      if (isAdmin) return it.status !== 'discarded';
      return it.status === 'draft' && ownItem(it) !== false;
    }

    function formValues() {
      return {
        category: $('annCategory').value,
        title: $('annTitle').value.trim(),
        summary: $('annSummary').value.trim(),
        body: $('annBody').value.trim(),
        version_label: $('annVersionLabel').value.trim() || null,
        cta_path: $('annCtaPath').value.trim() || null
      };
    }
    function validate(v) {
      if (!v.title) return 'Tiêu đề không được để trống.';
      if (v.title.length > LIMITS.title) {
        return 'Tiêu đề dài ' + v.title.length + '/' + LIMITS.title +
          ' ký tự, vượt giới hạn. Rút ngắn lại, hệ thống không tự cắt.';
      }
      if (v.summary.length > LIMITS.summary) {
        return 'Tóm tắt dài ' + v.summary.length + '/' + LIMITS.summary +
          ' ký tự, vượt giới hạn. Rút ngắn lại, hệ thống không tự cắt.';
      }
      if (v.body.length > LIMITS.body) {
        return 'Nội dung dài ' + v.body.length + '/' + LIMITS.body +
          ' ký tự, vượt giới hạn. Rút ngắn lại, hệ thống không tự cắt.';
      }
      if (v.category === 'version' && !v.version_label) {
        return 'Loại Phiên bản bắt buộc có nhãn phiên bản.';
      }
      if (v.cta_path && !isInternalPath(v.cta_path)) {
        return 'Đường dẫn nút mở tính năng phải là đường dẫn nội bộ bắt đầu bằng / và không bắt đầu bằng //.';
      }
      return '';
    }
    function updateCounts() {
      [['annTitle', 'annTitleCount', LIMITS.title],
       ['annSummary', 'annSummaryCount', LIMITS.summary],
       ['annBody', 'annBodyCount', LIMITS.body]].forEach(function (row) {
        var input = $(row[0]), out = $(row[1]);
        if (!input || !out) return;
        var n = input.value.trim().length;
        out.textContent = n + '/' + row[2] + ' ký tự' +
          (n > row[2] ? ' — vượt giới hạn, cần rút ngắn' : '');
        out.className = 'ann-count' + (n > row[2] ? ' over' : '');
      });
    }
    ['annTitle', 'annSummary', 'annBody'].forEach(function (id) {
      $(id).addEventListener('input', updateCounts);
    });
    updateCounts();

    function renderPreview(v) {
      var box = $('annPreviewBox');
      box.textContent = '';
      var card = document.createElement('div');
      card.className = 'ann-preview';
      card.setAttribute('aria-label', 'Xem trước như người học thấy');
      var meta = document.createElement('p');
      meta.style.margin = '0';
      var chip = document.createElement('span');
      chip.className = 'ann-chip ' + (v.category || '');
      chip.textContent = CATEGORY_LABELS[v.category] || 'Thông báo';
      meta.appendChild(chip);
      meta.appendChild(document.createTextNode(
        ' ' + (v.version_label || fmtDate(v.published_at || v.created_at))));
      card.appendChild(meta);
      var h = document.createElement('h4');
      h.textContent = v.title || '(chưa có tiêu đề)';
      card.appendChild(h);
      if (v.summary) {
        var s = document.createElement('p');
        s.className = 'ann-pv-summary'; s.textContent = v.summary;
        card.appendChild(s);
      }
      if (v.body) {
        var b = document.createElement('p');
        b.className = 'ann-pv-body'; b.textContent = v.body;
        card.appendChild(b);
      }
      if (isInternalPath(v.cta_path)) {
        var cta = document.createElement('a');
        cta.className = 'ann-cta';
        cta.href = v.cta_path;
        cta.textContent = v.cta_label || 'Mở tính năng';
        card.appendChild(cta);
      }
      var note = document.createElement('p');
      note.className = 'mgr-muted';
      note.style.marginTop = '12px';
      note.textContent = 'Xem trước đúng như người học thấy trong panel chuông (sáng/tối/Minimal theo giao diện hiện tại).';
      card.appendChild(note);
      box.appendChild(card);
      card.scrollIntoView({ block: 'nearest' });
    }

    function itemHTML(it) {
      var own = ownItem(it);
      var actions = '';
      if (canEdit(it)) {
        actions += '<button class="mgr-btn" type="button" data-ann-action="edit" data-id="' +
          esc(it.id) + '" aria-label="Sửa: thông báo ' + esc(it.title || '') + '">Sửa</button>';
      }
      actions += '<button class="mgr-btn" type="button" data-ann-action="preview" data-id="' +
        esc(it.id) + '" aria-label="Xem trước: thông báo ' + esc(it.title || '') + '">Xem trước</button>';
      if (isAdmin && it.status === 'draft') {
        actions += '<button class="mgr-btn mgr-btn-primary" type="button" data-ann-action="publish" data-id="' +
          esc(it.id) + '" aria-label="Duyệt đăng: thông báo ' + esc(it.title || '') + '">Duyệt đăng</button>' +
          '<button class="mgr-btn mgr-btn-danger" type="button" data-ann-action="discard" data-id="' +
          esc(it.id) + '" aria-label="Bỏ nháp: thông báo ' + esc(it.title || '') + '">Bỏ nháp</button>';
      }
      if (isAdmin && it.status === 'published') {
        actions += '<button class="mgr-btn mgr-btn-danger" type="button" data-ann-action="hide" data-id="' +
          esc(it.id) + '" aria-label="Ẩn: thông báo ' + esc(it.title || '') + '">Ẩn</button>';
      }
      if (isAdmin && it.status === 'hidden') {
        actions += '<button class="mgr-btn mgr-btn-primary" type="button" data-ann-action="restore" data-id="' +
          esc(it.id) + '" aria-label="Khôi phục: thông báo ' + esc(it.title || '') + '">Khôi phục</button>';
      }
      return '<article class="mgr-item">' +
        '<p style="margin:0 0 6px"><span class="ann-chip ' + esc(it.category) + '">' +
        esc(CATEGORY_LABELS[it.category] || 'Thông báo') + '</span> ' +
        '<span class="ann-status">' + esc(STATUS_LABELS[it.status] || it.status || '') + '</span>' +
        ' · <span class="mgr-muted">' + esc(SOURCE_LABELS[it.source] || it.source || '') + '</span>' +
        (it.version_label ? ' · <span class="mgr-muted">' + esc(it.version_label) + '</span>' : '') +
        ' · <span class="mgr-muted">' + esc(fmtDate(it.published_at || it.created_at)) + '</span></p>' +
        '<p style="margin:0 0 4px"><strong>' + esc(it.title) + '</strong></p>' +
        (it.summary ? '<p class="mgr-muted" style="margin:0 0 6px">' + esc(it.summary) + '</p>' : '') +
        '<p class="mgr-muted" style="margin:0 0 8px">' +
        ((it.creator_name || it.created_by_name) ? 'Người soạn: ' +
          esc(it.creator_name || it.created_by_name) + ' · ' : '') +
        (own === true ? 'Nháp của bạn · ' : own === false ? 'Nháp của Manager khác · ' : '') +
        'Revision ' + esc(it.revision != null ? it.revision : '—') + '</p>' +
        '<div class="mgr-row">' + actions + '</div>' +
        '<div class="ann-action-host"></div></article>';
    }

    function renderList() {
      var host = $('annList');
      if (!state.items.length) {
        host.innerHTML = '<p class="mgr-muted">Chưa có thông báo nào khớp bộ lọc.</p>';
      } else {
        host.innerHTML = state.items.map(itemHTML).join('');
      }
      $('annMoreBtn').hidden = !state.nextCursor;
      host.querySelectorAll('[data-ann-action]').forEach(function (btn) {
        btn.addEventListener('click', function () {
          onAction(btn.dataset.annAction, btn.dataset.id, btn);
        });
      });
    }

    function load(append) {
      var status = $('annStatusFilter').value;
      var source = $('annSourceFilter').value;
      var path = '/admin/announcements?limit=20' +
        (status ? '&status=' + encodeURIComponent(status) : '') +
        (source ? '&source=' + encodeURIComponent(source) : '') +
        (append && state.nextCursor
          ? '&cursor=' + encodeURIComponent(state.nextCursor) : '');
      if (!append) $('annList').innerHTML = '<p class="mgr-muted">Đang tải thông báo…</p>';
      return api(path).then(function (data) {
        data = data || {};
        var list = data.items || data.announcements ||
          (Array.isArray(data) ? data : []);
        state.items = append ? state.items.concat(list) : list;
        state.nextCursor = data.next_cursor || data.nextCursor || data.cursor || null;
        renderList();
      }).catch(function (err) {
        $('annList').innerHTML = '<p class="mgr-muted"></p>';
        $('annList').firstChild.textContent =
          errText(err, 'Chưa tải được danh sách thông báo.');
        live(errText(err, 'Chưa tải được danh sách thông báo.'), true);
      });
    }

    function findItem(id) {
      for (var i = 0; i < state.items.length; i++) {
        if (String(state.items[i].id) === String(id)) return state.items[i];
      }
      return null;
    }

    function fillForm(it) {
      state.editing = it;
      state.confirmSave = false;
      $('annConfirmBox').hidden = true;
      $('annCategory').value = it.category || 'feature';
      $('annTitle').value = it.title || '';
      $('annSummary').value = it.summary || '';
      $('annBody').value = it.body || '';
      $('annVersionLabel').value = it.version_label || '';
      $('annCtaPath').value = it.cta_path || '';
      $('annFormTitle').textContent = 'Sửa thông báo: ' + (it.title || '');
      $('annSaveBtn').textContent = isAdmin ? 'Lưu sửa đổi' : 'Lưu nháp gửi Admin duyệt';
      updateCounts();
      $('annTitle').focus();
    }
    function resetForm() {
      state.editing = null;
      state.confirmSave = false;
      $('annConfirmBox').hidden = true;
      $('annForm').reset();
      $('annFormTitle').textContent = 'Soạn thông báo mới';
      $('annSaveBtn').textContent = isAdmin ? 'Lưu nháp' : 'Lưu nháp gửi Admin duyệt';
      updateCounts();
    }

    function saveDraft() {
      var v = formValues();
      var problem = validate(v);
      if (problem) { live(problem, true); return Promise.resolve(null); }
      var editing = state.editing;
      if (editing && (editing.status === 'published' || editing.status === 'hidden') &&
          !state.confirmSave) {
        $('annConfirmBox').hidden = false;
        $('annConfirmSaveBtn').focus();
        live('Thông báo này đã đăng. Bấm Xác nhận lưu để áp dụng sửa đổi.', false);
        return Promise.resolve(null);
      }
      var body = {
        category: v.category, title: v.title, summary: v.summary,
        body: v.body, version_label: v.version_label, cta_path: v.cta_path
      };
      var request;
      if (editing) {
        body.revision = editing.revision;
        if (isAdmin && $('annMarkUnread') && $('annMarkUnread').checked) {
          body.mark_unread_again = true;
        }
        request = api('/admin/announcements/' + encodeURIComponent(editing.id),
          { method: 'PATCH', body: body });
      } else {
        request = api('/admin/announcements', { method: 'POST', body: body });
      }
      return request.then(function (data) {
        var saved = (data && data.item) || data || {};
        if (saved.id) {
          state.editing = saved;
          $('annFormTitle').textContent = 'Sửa thông báo: ' + (saved.title || v.title);
        }
        state.confirmSave = false;
        $('annConfirmBox').hidden = true;
        return saved;
      });
    }

    function sensitive(action, fn) {
      return ensureSensitive().then(function (ok) {
        if (!ok) {
          live('Chưa xác thực lại nên chưa thực hiện thao tác nhạy cảm. Nội dung đang soạn vẫn giữ nguyên.', true);
          return null;
        }
        return fn();
      });
    }

    function onAction(action, id, btn) {
      var it = findItem(id);
      if (!it) return;
      if (action === 'edit') { fillForm(it); return; }
      if (action === 'preview') {
        api('/admin/announcements/' + encodeURIComponent(id) + '/preview',
          { method: 'GET' })
          .then(function (data) {
            renderPreview((data && data.item) || data || it);
            live('Đang xem trước như người học thấy.');
          })
          .catch(function (err) {
            renderPreview(it);
            live(errText(err, 'Chưa lấy được bản xem trước từ máy chủ; đang hiện bản tại máy.'), true);
          });
        return;
      }
      var labels = {
        publish: 'Duyệt đăng thông báo này? Người học sẽ thấy chấm đỏ ngay.',
        restore: 'Khôi phục thông báo đã ẩn? Trạng thái đã đọc cũ của người học được giữ nguyên.',
        hide: 'Ẩn thông báo này khỏi danh sách người học?',
        discard: 'Bỏ nháp này? Nháp sẽ không hiện với người học.'
      };
      var needReason = action === 'hide' || action === 'discard';
      var host = btn.closest('.mgr-item').querySelector('.ann-action-host');
      host.innerHTML =
        '<div class="ann-reason"><p style="margin:0 0 10px"><strong>' +
        esc(labels[action] || '') + '</strong></p>' +
        (needReason
          ? '<label class="mgr-label" for="annReason-' + esc(id) + '">Lý do (bắt buộc, ghi nhật ký)</label>' +
            '<input class="mgr-input" autocomplete="off" id="annReason-' + esc(id) + '">'
          : '') +
        '<div class="mgr-row" style="margin-top:10px">' +
        '<button class="mgr-btn mgr-btn-primary" type="button" data-ann-confirm>Xác nhận</button>' +
        '<button class="mgr-btn" type="button" data-ann-cancel>Hủy</button></div></div>';
      var reasonInput = host.querySelector('input');
      if (reasonInput) reasonInput.focus();
      host.querySelector('[data-ann-cancel]').addEventListener('click', function () {
        host.innerHTML = '';
        btn.focus();
      });
      host.querySelector('[data-ann-confirm]').addEventListener('click', function () {
        var reason = reasonInput ? reasonInput.value.trim() : '';
        if (needReason && !reason) {
          live('Ẩn/bỏ thông báo bắt buộc có lý do.', true);
          reasonInput.focus();
          return;
        }
        sensitive(action, function () {
          return api('/admin/announcements/' + encodeURIComponent(id) + '/' + action,
            { method: 'POST', body: needReason ? { reason: reason } : {} })
            .then(function () {
              var done = {
                publish: 'Đã duyệt đăng. Người chưa đọc sẽ thấy huy hiệu đỏ trên chuông.',
                restore: 'Đã khôi phục thông báo.',
                hide: 'Đã ẩn thông báo khỏi danh sách người học.',
                discard: 'Đã bỏ nháp kèm lý do.'
              };
              live(done[action] || 'Đã xong.');
              return load(false);
            })
            .catch(function (err) {
              live(errText(err, 'Chưa thực hiện được thao tác.'), true);
            });
        });
      });
    }

    $('annForm').addEventListener('submit', function (e) {
      e.preventDefault();
      saveDraft().then(function (saved) {
        if (!saved) return;
        live(isAdmin
          ? 'Đã lưu nháp. Nháp chưa hiện chấm đỏ với người học.'
          : 'Đã lưu nháp gửi Admin duyệt. Admin duyệt mới đăng, nháp chưa hiện với người học.');
        load(false);
      }).catch(function (err) {
        live(errText(err, 'Chưa lưu được nháp.'), true);
      });
    });
    var submitBtn = $('annSubmitBtn');
    if (submitBtn) submitBtn.addEventListener('click', function () {
      saveDraft().then(function (saved) {
        if (!saved || !saved.id) return null;
        return api('/admin/announcements/' + encodeURIComponent(saved.id) +
          '/submit', { method: 'POST', body: {} });
      }).then(function (submitted) {
        if (!submitted) return;
        live('Đã gửi chờ duyệt. Admin sẽ xem nháp trong danh sách chờ duyệt; bạn vẫn sửa được nháp của mình trước khi Admin đăng.');
        load(false);
      }).catch(function (err) {
        live(errText(err, 'Chưa gửi được nháp chờ duyệt.'), true);
      });
    });
    var publishNowBtn = $('annPublishNowBtn');
    if (publishNowBtn) publishNowBtn.addEventListener('click', function () {
      sensitive('publish', function () {
        return saveDraft().then(function (saved) {
          if (!saved || !saved.id) return null;
          return api('/admin/announcements/' + encodeURIComponent(saved.id) + '/publish',
            { method: 'POST', body: {} });
        }).then(function (res) {
          if (!res) return;
          live('Đã đăng ngay. Người chưa đọc sẽ thấy huy hiệu đỏ trên chuông.');
          resetForm();
          load(false);
        }).catch(function (err) {
          live(errText(err, 'Chưa đăng được thông báo.'), true);
        });
      });
    });
    $('annPreviewBtn').addEventListener('click', function () {
      var v = formValues();
      var problem = validate(v);
      if (problem) { live(problem, true); return; }
      renderPreview(v);
      live('Đang xem trước như người học thấy. Chưa lưu, chưa đăng.');
    });
    $('annResetBtn').addEventListener('click', resetForm);
    $('annConfirmSaveBtn').addEventListener('click', function () {
      state.confirmSave = true;
      $('annConfirmBox').hidden = true;
      sensitive('edit-published', function () {
        return saveDraft().then(function (saved) {
          if (!saved) return;
          live('Đã lưu sửa đổi cho thông báo đã đăng.');
          load(false);
        }).catch(function (err) {
          live(errText(err, 'Chưa lưu được sửa đổi.'), true);
        });
      });
    });
    $('annCancelSaveBtn').addEventListener('click', function () {
      state.confirmSave = false;
      $('annConfirmBox').hidden = true;
      $('annTitle').focus();
    });
    $('annReloadBtn').addEventListener('click', function () { load(false); });
    $('annStatusFilter').addEventListener('change', function () { load(false); });
    $('annSourceFilter').addEventListener('change', function () { load(false); });
    $('annMoreBtn').addEventListener('click', function () { load(true); });

    load(false);
    return { reload: function () { return load(false); } };
  }

  window.MarubatsuAnnouncementsAdmin = { mount: mount };
})();
