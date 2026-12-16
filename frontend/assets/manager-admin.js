/* Manager/Admin UI (Chu tich duyet mock 12:59 15/12/2026).
 * Manager: badge, tab noi dung 4 loai + Ban nhap + Gop y; moi ghi vao
 * nhap toi da 50 muc cho Admin duyet tung muc. Admin: tab Cho duyet
 * (diff truoc-sau, duyet mot phan, xung dot) + Cap/thu hoi Manager.
 * Ca hai: 2FA step-up chi khi vao tab quan ly, may tin cay nho toi
 * dang xuat/thu hoi role, thao tac nhay cam xac thuc lai.
 * Hop dong API (Backend): GET /admin/session, POST /admin/step-up,
 * POST /admin/step-up/recovery, POST /admin/totp/enroll,
 * POST /admin/totp/confirm, GET/DELETE /admin/trusted-devices[/{id}],
 * GET/POST /admin/drafts, PATCH /admin/drafts/{id},
 * POST /admin/drafts/{id}/submit|withdraw,
 * GET /admin/review-queue,
 * POST /admin/drafts/{id}/items/{itemId}/approve|request-changes|reject,
 * GET /feedback (Manager da che email), PATCH /feedback/{id},
 * POST /auth/admin/users/{id}/manager-role {action, reason}.
 * Tu vung/ngu phap: payload.lesson_id la bai hoc Manager chon tu
 * GET /catalog/courses + GET /catalog/lessons (create bat buoc,
 * update de trong = giu bai cu; khong tu bia/mac dinh bai).
 * Backend chua san sang (404 /admin/session): Admin giu luong cu,
 * Manager thay thong bao ro rang, khong khoa Admin hien tai.
 * An UI khong phai bao mat: server van chan 403 theo permission. */
(function () {
  'use strict';
  var MAX_ITEMS = 50;
  var CONTENT_TYPES = [
    { id: 'vocabulary', label: 'Từ vựng', needsLesson: true, fields: [['written_form', 'Cách viết'], ['reading', 'Cách đọc'], ['meaning', 'Nghĩa']] },
    { id: 'grammar', label: 'Ngữ pháp', needsLesson: true, fields: [['title', 'Tiêu đề'], ['pattern', 'Mẫu câu'], ['usage', 'Cách dùng'], ['meaning_vi', 'Nghĩa tiếng Việt']] },
    { id: 'foundation', label: 'Kiến thức nền', fields: [['topic', 'Chủ đề'], ['content', 'Nội dung']] },
    { id: 'kanji', label: 'Kanji', fields: [['character', 'Mặt chữ'], ['on_reading', 'Âm On'], ['kun_reading', 'Âm Kun'], ['han_viet', 'Hán-Việt'], ['meaning', 'Nghĩa']] }
  ];
  var ACTIONS = [
    { id: 'create', label: 'Đề xuất thêm' },
    { id: 'update', label: 'Đề xuất sửa' },
    { id: 'soft_delete', label: 'Đề xuất xóa mềm' },
    { id: 'restore', label: 'Đề xuất khôi phục' }
  ];
  var STATUS_LABELS = {
    draft: 'Nháp chưa gửi', pending_review: 'Chờ Admin duyệt',
    changes_requested: 'Cần sửa lại', conflict: 'Xung đột phiên bản',
    publishing: 'Đang xuất bản', published: 'Đã xuất bản',
    rejected: 'Bị từ chối', withdrawn: 'Đã rút',
    publish_failed: 'Xuất bản lỗi', approved_applied: 'Đã xuất bản'
  };
  var state = {
    user: null, role: 'user', session: null, legacy: false,
    items: [], drafts: [], queue: [], feedback: [], users: [],
    courses: [], lessons: [], lessonsState: 'idle', lessonsError: '',
    composerCourseId: '', composerLessonId: '',
    activeTab: null, sensitiveResolve: null
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function $(id) { return document.getElementById(id); }
  function api(path, opts) { return window.MarubatsuAuth.api(path, opts || {}); }
  function errText(err, fallback) {
    return (err && err.message) || fallback || 'Có lỗi xảy ra. Thử lại sau.';
  }
  function typeLabel(id) {
    for (var i = 0; i < CONTENT_TYPES.length; i++) if (CONTENT_TYPES[i].id === id) return CONTENT_TYPES[i].label;
    return id || '';
  }
  function actionLabel(id) {
    for (var i = 0; i < ACTIONS.length; i++) if (ACTIONS[i].id === id) return ACTIONS[i].label;
    return id || '';
  }

  function injectStyle() {
    if ($('mgrStyle')) return;
    var st = document.createElement('style');
    st.id = 'mgrStyle';
    st.textContent = [
      '.mgr-card{background:#fff;border:1px solid #EDEDED;border-radius:16px;padding:20px;box-shadow:0 1px 2px rgba(15,23,42,.04)}',
      '.dark .mgr-card{background:#1C1C1E;border-color:#262626}',
      '.mgr-badge{display:inline-flex;align-items:center;min-height:28px;padding:2px 10px;border-radius:999px;background:#EEF2F8;color:#243A61;font-size:13px;font-weight:700}',
      '.dark .mgr-badge{background:#26344D;color:#8AA6D6}',
      '.mgr-tabs{display:flex;gap:8px;flex-wrap:wrap}',
      '.mgr-tab{min-height:44px;padding:0 16px;border-radius:12px;border:1px solid #E5E7EB;background:#fff;font-weight:600;font-size:14px;cursor:pointer}',
      '.dark .mgr-tab{background:#1C1C1E;border-color:#2A2A2A;color:#F5F5F5}',
      '.mgr-tab[aria-selected="true"]{background:#2F4B7C;border-color:#2F4B7C;color:#fff}',
      '.mgr-btn{min-height:44px;padding:0 16px;border-radius:12px;border:1px solid #E5E7EB;background:#fff;font-weight:600;font-size:14px;cursor:pointer}',
      '.dark .mgr-btn{background:#1C1C1E;border-color:#2A2A2A;color:#F5F5F5}',
      '.mgr-btn-primary{background:#2F4B7C;border-color:#2F4B7C;color:#fff}',
      '.mgr-btn-danger{color:#B91C1C;border-color:#FECACA}',
      '.dark .mgr-btn-danger{color:#FCA5A5;border-color:rgba(248,113,113,.35)}',
      '.mgr-btn[disabled]{opacity:.45;cursor:not-allowed}',
      '.mgr-input,.mgr-select,.mgr-textarea{width:100%;min-height:44px;padding:10px 14px;border-radius:12px;border:1px solid #E5E7EB;background:#fff;font-size:16px;box-sizing:border-box}',
      '@media(min-width:1024px){.mgr-input,.mgr-select,.mgr-textarea{font-size:15px}}',
      '.dark .mgr-input,.dark .mgr-select,.dark .mgr-textarea{background:#1C1C1E;border-color:rgba(255,255,255,.1);color:#F5F5F5}',
      '.mgr-label{display:block;font-size:14px;font-weight:600;margin:0 0 6px}',
      '.mgr-grid{display:grid;gap:12px}',
      '@media(min-width:768px){.mgr-grid-2{grid-template-columns:1fr 1fr}}',
      '.mgr-diff{display:grid;gap:8px}',
      '@media(min-width:768px){.mgr-diff{grid-template-columns:1fr 1fr}}',
      '.mgr-diff-cell{border:1px solid #EDEDED;border-radius:12px;padding:10px 12px;font-size:14px;overflow-wrap:anywhere}',
      '.dark .mgr-diff-cell{border-color:#262626}',
      '.mgr-diff-new{background:#EEF2F8}',
      '.dark .mgr-diff-new{background:#26344D}',
      '.mgr-status{font-size:13px;font-weight:700}',
      '.mgr-muted{color:#6B7280;font-size:14px}',
      '.dark .mgr-muted{color:#9CA3AF}',
      '.mgr-live{margin-top:12px;font-size:14px}',
      '.mgr-progress{height:10px;border-radius:999px;background:#E5E7EB;overflow:hidden}',
      '.dark .mgr-progress{background:#2A2A2A}',
      '.mgr-progress>div{height:100%;background:#2F4B7C;transition:width .2s ease}',
      '@media(prefers-reduced-motion:reduce){.mgr-progress>div{transition:none}}',
      'body.study-minimal .mgr-scope-note{display:none}',
      '.mgr-tab:focus-visible,.mgr-btn:focus-visible,.mgr-input:focus-visible,.mgr-select:focus-visible,.mgr-textarea:focus-visible{outline:2px solid #2F4B7C;outline-offset:2px}',
      '.mgr-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}',
      '.mgr-item{border:1px solid #EDEDED;border-radius:14px;padding:14px}',
      '.dark .mgr-item{border-color:#262626}'
    ].join('\n');
    document.head.appendChild(st);
  }

  function live(root, msg, isError) {
    var el = root.querySelector('.mgr-live');
    if (!el) return;
    el.textContent = msg || '';
    el.setAttribute('role', isError ? 'alert' : 'status');
  }

  /* ---------- 2FA step-up gate ---------- */
  function renderGate(root, onOk) {
    var s = state.session || {};
    var enrolled = s.totp_enrolled !== false;
    root.innerHTML =
      '<section class="mgr-card" aria-labelledby="mgrGateTitle">' +
      '<p><span class="mgr-badge">' + esc(state.role === 'admin' ? 'Admin' : 'Manager') +
      (state.user && state.user.name ? ' · ' + esc(state.user.name) : '') + '</span></p>' +
      '<h2 id="mgrGateTitle" style="font-size:20px;font-weight:700;margin:12px 0 6px">Xác thực hai lớp để vào khu quản lý</h2>' +
      '<p class="mgr-muted mgr-scope-note">Học và đăng nhập bình thường không cần mã. Chỉ tab Manager/Admin mới cần mã TOTP 6 số. Phiên quản lý hết hạn khi không hoạt động; thao tác nhạy cảm sẽ xác thực lại.</p>' +
      (enrolled
        ? '<form id="mgrStepUpForm" class="mgr-grid" style="margin-top:14px">' +
          '<div><label class="mgr-label" for="mgrCode">Mã TOTP 6 số</label>' +
          '<input class="mgr-input" id="mgrCode" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required aria-describedby="mgrGateHint"></div>' +
          '<p class="mgr-muted" id="mgrGateHint">Nhập mã từ ứng dụng xác thực của bạn.</p>' +
          '<label class="mgr-row" style="min-height:44px"><input type="checkbox" id="mgrRemember" style="width:20px;height:20px"> Nhớ máy này (máy tin cậy tới khi đăng xuất khỏi máy này hoặc bị thu hồi quyền; không chọn trên máy dùng chung)</label>' +
          '<div class="mgr-row"><button class="mgr-btn mgr-btn-primary" type="submit">Mở khu quản lý</button>' +
          '<button class="mgr-btn" type="button" id="mgrRecoveryToggle">Dùng mã khôi phục</button></div></form>' +
          '<form id="mgrRecoveryForm" class="mgr-grid" style="margin-top:14px" hidden>' +
          '<div><label class="mgr-label" for="mgrRecoveryCode">Mã khôi phục (dùng một lần)</label>' +
          '<input class="mgr-input" id="mgrRecoveryCode" autocomplete="one-time-code" required></div>' +
          '<div class="mgr-row"><button class="mgr-btn mgr-btn-primary" type="submit">Xác thực bằng mã khôi phục</button></div></form>'
        : '<div class="mgr-grid" style="margin-top:14px"><p class="mgr-muted">Tài khoản chưa bật xác thực hai lớp. Bật TOTP để dùng quyền quản lý.</p>' +
          '<div class="mgr-row"><button class="mgr-btn mgr-btn-primary" type="button" id="mgrEnrollBtn">Bật xác thực hai lớp</button></div>' +
          '<div id="mgrEnrollBox"></div></div>') +
      '<p class="mgr-live" aria-live="polite"></p></section>';

    var form = $('mgrStepUpForm');
    if (form) form.addEventListener('submit', function (e) {
      e.preventDefault();
      var btn = form.querySelector('button[type="submit"]');
      btn.disabled = true;
      api('/admin/step-up', { method: 'POST', body: { code: $('mgrCode').value.trim(), remember_device: $('mgrRemember').checked } })
        .then(function (res) { state.session = res || state.session; onOk(); })
        .catch(function (err) { live(root, errText(err, 'Mã không đúng hoặc đã hết hạn. Thử lại.'), true); btn.disabled = false; });
    });
    var recToggle = $('mgrRecoveryToggle');
    if (recToggle) recToggle.addEventListener('click', function () {
      var rf = $('mgrRecoveryForm');
      rf.hidden = !rf.hidden;
      if (!rf.hidden) $('mgrRecoveryCode').focus();
    });
    var recForm = $('mgrRecoveryForm');
    if (recForm) recForm.addEventListener('submit', function (e) {
      e.preventDefault();
      api('/admin/step-up/recovery', { method: 'POST', body: { code: $('mgrRecoveryCode').value.trim() } })
        .then(function (res) { state.session = res || state.session; onOk(); })
        .catch(function (err) { live(root, errText(err, 'Mã khôi phục không đúng hoặc đã dùng.'), true); });
    });
    var enrollBtn = $('mgrEnrollBtn');
    if (enrollBtn) enrollBtn.addEventListener('click', function () {
      enrollBtn.disabled = true;
      api('/admin/totp/enroll', { method: 'POST', body: {} }).then(function (res) {
        var box = $('mgrEnrollBox');
        box.innerHTML =
          '<p class="mgr-muted">Quét mã QR bằng ứng dụng xác thực hoặc nhập khóa thủ công, rồi nhập mã 6 số đầu tiên để kích hoạt. Khóa chỉ hiện lần này.</p>' +
          (res && res.qr_svg ? '<div aria-hidden="true">' + res.qr_svg + '</div>' : '') +
          '<p><label class="mgr-label" for="mgrSecret">Khóa nhập thủ công</label>' +
          '<input class="mgr-input" id="mgrSecret" autocomplete="off" readonly value="' + esc(res && res.secret_manual) + '"></p>' +
          '<form id="mgrConfirmForm" class="mgr-grid" style="margin-top:12px">' +
          '<div><label class="mgr-label" for="mgrConfirmCode">Mã 6 số đầu tiên</label>' +
          '<input class="mgr-input" id="mgrConfirmCode" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required></div>' +
          '<div class="mgr-row"><button class="mgr-btn mgr-btn-primary" type="submit">Kích hoạt</button></div></form>';
        $('mgrConfirmForm').addEventListener('submit', function (e) {
          e.preventDefault();
          api('/admin/totp/confirm', { method: 'POST', body: { code: $('mgrConfirmCode').value.trim() } })
            .then(function (res2) {
              var codes = (res2 && res2.recovery_codes) || [];
              box.innerHTML = '<p class="mgr-muted">Đã bật xác thực hai lớp. Lưu các mã khôi phục sau ở nơi an toàn; mỗi mã chỉ dùng một lần và chỉ hiện lần này:</p>' +
                '<ul>' + codes.map(function (c) { return '<li><code>' + esc(c) + '</code></li>'; }).join('') + '</ul>' +
                '<div class="mgr-row"><button class="mgr-btn mgr-btn-primary" type="button" id="mgrEnrollDone">Đã lưu, vào khu quản lý</button></div>';
              $('mgrEnrollDone').addEventListener('click', function () {
                state.session = (res2 && res2.session) || state.session;
                if (state.session) state.session.totp_enrolled = true;
                renderGate(root, onOk);
              });
            })
            .catch(function (err) { live(root, errText(err, 'Mã xác nhận không đúng.'), true); });
        });
      }).catch(function (err) {
        live(root, errText(err, 'Chưa bật được xác thực hai lớp.'), true);
        enrollBtn.disabled = false;
      });
    });
    var codeInput = $('mgrCode');
    if (codeInput) codeInput.focus();
  }

  /* Xac thuc lai thao tac nhay cam khi phien chua tuoi. */
  function ensureSensitive(root) {
    if (state.legacy) return Promise.resolve(true);
    if (state.session && state.session.sensitive_fresh) return Promise.resolve(true);
    return new Promise(function (resolve) {
      var host = document.createElement('div');
      host.innerHTML =
        '<section class="mgr-card" role="alertdialog" aria-modal="true" aria-labelledby="mgrSensitiveTitle" style="margin-top:12px">' +
        '<h3 id="mgrSensitiveTitle" style="font-weight:700">Xác thực lại cho thao tác nhạy cảm</h3>' +
        '<form id="mgrSensitiveForm" class="mgr-grid" style="margin-top:10px">' +
        '<div><label class="mgr-label" for="mgrSensitiveCode">Mã TOTP 6 số</label>' +
        '<input class="mgr-input" id="mgrSensitiveCode" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required></div>' +
        '<div class="mgr-row"><button class="mgr-btn mgr-btn-primary" type="submit">Xác thực</button>' +
        '<button class="mgr-btn" type="button" id="mgrSensitiveCancel">Hủy</button></div></form>' +
        '<p class="mgr-live" aria-live="polite"></p></section>';
      root.appendChild(host);
      var input = host.querySelector('#mgrSensitiveCode');
      input.focus();
      function done(ok) { host.remove(); resolve(ok); }
      host.querySelector('#mgrSensitiveCancel').addEventListener('click', function () { done(false); });
      host.querySelector('#mgrSensitiveForm').addEventListener('submit', function (e) {
        e.preventDefault();
        api('/admin/step-up', { method: 'POST', body: { code: input.value.trim(), sensitive: true } })
          .then(function (res) {
            state.session = res || state.session;
            if (state.session) state.session.sensitive_fresh = true;
            done(true);
          })
          .catch(function (err) { live(host, errText(err, 'Mã không đúng.'), true); });
      });
    });
  }

  /* ---------- Manager: soan nhap ---------- */
  /* Khoa/bai that tu catalog cho tu vung/ngu phap (Backend #881 can
   * payload.lesson_id). Khong tu chon bai dau tien: Manager tu chon
   * khoa roi bai; create thieu bai thi chan them vao nhap. */
  function courseLabel(c) {
    return [c.code, c.name].filter(Boolean).join(' · ') || String(c.id || '');
  }
  function lessonLabel(l) {
    var name = String(l.name || '').trim().replace(/\s+/g, ' ');
    if (/^L\d+(\s+\S+.*)?$/.test(name)) return name;
    return 'L' + (l.lesson_number != null ? l.lesson_number : '') +
      (name ? ' ' + name : '') + (l.book_type ? ' · ' + l.book_type : '');
  }
  function lessonById(id) {
    for (var i = 0; i < state.lessons.length; i++) {
      if (String(state.lessons[i].id) === String(id)) return state.lessons[i];
    }
    return null;
  }
  function lessonsOfCourse(courseId) {
    return state.lessons.filter(function (l) {
      return String(l.course_id) === String(courseId);
    }).sort(function (a, b) {
      return (a.lesson_number || 0) - (b.lesson_number || 0) ||
        String(a.name || '').localeCompare(String(b.name || ''));
    });
  }
  function lessonSelectHTML() {
    var loading = state.lessonsState === 'loading' || state.lessonsState === 'idle';
    var courseOpts = '<option value="">' +
      (loading ? 'Đang tải khóa học…' : 'Chọn khóa học') + '</option>' +
      state.courses.map(function (c) {
        return '<option value="' + esc(c.id) + '"' +
          (String(c.id) === String(state.composerCourseId) ? ' selected' : '') +
          '>' + esc(courseLabel(c)) + '</option>';
      }).join('');
    var lessons = state.composerCourseId ? lessonsOfCourse(state.composerCourseId) : [];
    var lessonOpts = '<option value="">' +
      (loading ? 'Đang tải bài học…'
        : state.composerCourseId ? 'Chọn bài học' : 'Chọn khóa học trước') +
      '</option>' + lessons.map(function (l) {
        return '<option value="' + esc(l.id) + '"' +
          (String(l.id) === String(state.composerLessonId) ? ' selected' : '') +
          '>' + esc(lessonLabel(l)) + '</option>';
      }).join('');
    return '<div><label class="mgr-label" for="mgrCourse">Khóa học</label>' +
      '<select class="mgr-select" id="mgrCourse" aria-describedby="mgrLessonHint"' +
      (loading || state.lessonsState === 'error' ? ' disabled' : '') + '>' +
      courseOpts + '</select></div>' +
      '<div><label class="mgr-label" for="mgrLesson">Bài học</label>' +
      '<select class="mgr-select" id="mgrLesson" aria-describedby="mgrLessonHint"' +
      (!state.composerCourseId || loading || state.lessonsState === 'error' ? ' disabled' : '') + '>' +
      lessonOpts + '</select></div>' +
      '<p class="mgr-muted" id="mgrLessonHint" style="grid-column:1/-1">' +
      (state.lessonsState === 'error'
        ? esc(state.lessonsError || 'Chưa tải được danh sách khóa/bài học.') +
          ' <button class="mgr-btn" type="button" id="mgrLessonsRetry">Tải lại danh sách bài</button>'
        : 'Đề xuất thêm bắt buộc chọn đúng khóa và bài học. Đề xuất sửa để trống bài học là Giữ bài hiện tại; chọn bài khác chỉ khi muốn chuyển bài.') +
      '</p>';
  }
  function refreshLessonSelects(root) {
    var course = $('mgrCourse'), lesson = $('mgrLesson');
    if (!course || !lesson) return;
    var host = course.closest('.mgr-grid');
    /* Cap nhat tai cho, khong render lai de khong mat noi dung dang go. */
    var tmp = document.createElement('div');
    tmp.innerHTML = lessonSelectHTML();
    ['mgrCourse', 'mgrLesson', 'mgrLessonHint'].forEach(function (id) {
      var oldEl = $(id), newEl = tmp.querySelector('#' + id);
      if (oldEl && newEl) oldEl.replaceWith(newEl);
    });
    bindLessonSelects(root);
    void host;
  }
  function ensureLessons(root) {
    if (state.lessonsState === 'loading' || state.lessonsState === 'ready') return;
    state.lessonsState = 'loading';
    state.lessonsError = '';
    Promise.all([
      api('/catalog/courses'),
      api('/catalog/lessons?limit=1000')
    ]).then(function (res) {
      state.courses = Array.isArray(res[0]) ? res[0] : ((res[0] && res[0].items) || []);
      state.lessons = Array.isArray(res[1]) ? res[1] : ((res[1] && res[1].items) || []);
      state.courses.sort(function (a, b) {
        return String(a.code || a.name || '').localeCompare(String(b.code || b.name || ''));
      });
      /* Lua chon cu khong con trong catalog thi bo, khong giu id la. */
      if (state.composerLessonId && !lessonById(state.composerLessonId)) {
        state.composerLessonId = '';
      }
      if (state.composerCourseId && !state.courses.some(function (c) {
        return String(c.id) === String(state.composerCourseId);
      })) {
        state.composerCourseId = '';
        state.composerLessonId = '';
      }
      state.lessonsState = 'ready';
      refreshLessonSelects(root);
    }).catch(function (err) {
      state.lessonsState = 'error';
      state.lessonsError = errText(err, 'Chưa tải được danh sách khóa/bài học.');
      refreshLessonSelects(root);
    });
  }
  function bindLessonSelects(root) {
    var course = $('mgrCourse'), lesson = $('mgrLesson'), retry = $('mgrLessonsRetry');
    if (course) course.addEventListener('change', function () {
      state.composerCourseId = course.value;
      state.composerLessonId = '';
      refreshLessonSelects(root);
      var next = $('mgrLesson');
      if (next && !next.disabled) next.focus();
    });
    if (lesson) lesson.addEventListener('change', function () {
      state.composerLessonId = lesson.value;
      var picked = lessonById(lesson.value);
      if (picked) state.composerCourseId = String(picked.course_id || state.composerCourseId);
    });
    if (retry) retry.addEventListener('click', function () {
      state.lessonsState = 'idle';
      refreshLessonSelects(root);
      ensureLessons(root);
    });
  }

  function composerHTML(type) {
    var fields = type.fields.map(function (f) {
      return '<div><label class="mgr-label" for="mgrF-' + f[0] + '">' + esc(f[1]) + '</label>' +
        '<input class="mgr-input" autocomplete="off" id="mgrF-' + f[0] + '" data-field="' + f[0] + '"></div>';
    }).join('');
    return '<div class="mgr-grid mgr-grid-2">' +
      '<div><label class="mgr-label" for="mgrAction">Loại đề xuất</label>' +
      '<select class="mgr-select" id="mgrAction">' +
      ACTIONS.map(function (a) { return '<option value="' + a.id + '">' + esc(a.label) + '</option>'; }).join('') +
      '</select></div>' +
      '<div><label class="mgr-label" for="mgrTargetId">Mã bản ghi (khi sửa/xóa mềm/khôi phục)</label>' +
      '<input class="mgr-input" id="mgrTargetId" autocomplete="off"></div>' +
      (type.needsLesson ? lessonSelectHTML() : '') + fields + '</div>' +
      '<div class="mgr-row" style="margin-top:12px"><button class="mgr-btn mgr-btn-primary" type="button" id="mgrAddItem">Thêm vào nháp</button></div>';
  }

  function draftSummaryHTML() {
    var n = state.items.length;
    return '<div class="mgr-item" aria-label="Nháp đang soạn">' +
      '<div class="mgr-row" style="justify-content:space-between"><strong>Nháp đang soạn</strong>' +
      '<span id="mgrDraftCount">' + n + '/' + MAX_ITEMS + ' mục</span></div>' +
      '<div class="mgr-progress" role="progressbar" aria-label="Số mục trong nháp" aria-valuemin="0" aria-valuemax="' + MAX_ITEMS + '" aria-valuenow="' + n + '" style="margin:10px 0"><div style="width:' + Math.min(100, n * 100 / MAX_ITEMS) + '%"></div></div>' +
      (n ? '<ul class="mgr-grid" style="list-style:none;padding:0;margin:0">' + state.items.map(function (it, i) {
        return '<li class="mgr-row" style="justify-content:space-between"><span>' + esc(typeLabel(it.content_type)) + ' · ' +
          esc(actionLabel(it.action)) + ' · ' + esc(it.payload.written_form || it.payload.title || it.payload.topic || it.payload.character || ('#' + (it.target_id || ''))) +
          (it.payload.lesson_id && lessonById(it.payload.lesson_id)
            ? ' · ' + esc(lessonLabel(lessonById(it.payload.lesson_id))) : '') + '</span>' +
          '<button class="mgr-btn" type="button" data-remove-item="' + i + '" aria-label="Bỏ mục ' + (i + 1) + ' khỏi nháp">Bỏ mục</button></li>';
      }).join('') + '</ul>'
        : '<p class="mgr-muted">Chưa có mục nào. Thêm mục từ các tab nội dung; tối đa ' + MAX_ITEMS + ' mục mỗi nháp.</p>') +
      '<div class="mgr-row" style="margin-top:12px">' +
      '<button class="mgr-btn" type="button" id="mgrSaveDraft" ' + (n ? '' : 'disabled') + '>Lưu nháp</button>' +
      '<button class="mgr-btn mgr-btn-primary" type="button" id="mgrSubmitDraft" ' + (n ? '' : 'disabled') + '>Gửi Admin duyệt</button></div></div>';
  }

  function bindComposer(root, type) {
    if (type.needsLesson) {
      bindLessonSelects(root);
      ensureLessons(root);
    }
    var add = $('mgrAddItem');
    if (!add) return;
    add.addEventListener('click', function () {
      if (state.items.length >= MAX_ITEMS) {
        live(root, 'Một nháp tối đa ' + MAX_ITEMS + ' mục. Gửi duyệt nháp này rồi tạo nháp mới.', true);
        return;
      }
      var payload = {};
      root.querySelectorAll('[data-field]').forEach(function (el) {
        if (el.value.trim()) payload[el.dataset.field] = el.value.trim();
      });
      var action = $('mgrAction').value;
      var targetId = $('mgrTargetId').value.trim();
      if (action !== 'create' && !targetId) {
        live(root, 'Đề xuất sửa/xóa mềm/khôi phục cần mã bản ghi.', true);
        return;
      }
      if (type.needsLesson && (action === 'create' || action === 'update')) {
        var lessonEl = $('mgrLesson');
        var lessonId = lessonEl ? lessonEl.value : state.composerLessonId;
        if (action === 'create' && !lessonId) {
          live(root, 'Chọn khóa và bài học cho mục này trước khi thêm vào nháp.', true);
          var focusEl = lessonEl && !lessonEl.disabled ? lessonEl : $('mgrCourse');
          if (focusEl) focusEl.focus();
          return;
        }
        if (lessonId) {
          if (!lessonById(lessonId)) {
            live(root, 'Bài học đã chọn không còn trong danh sách. Chọn lại khóa và bài học.', true);
            return;
          }
          payload.lesson_id = lessonId;
          state.composerLessonId = lessonId;
        }
      }
      state.items.push({
        content_type: type.id, action: action,
        target_id: targetId || null, payload: payload
      });
      renderManager(root);
      live(root, 'Đã thêm mục ' + state.items.length + '/' + MAX_ITEMS + ' vào nháp. Bản đang xuất bản chưa đổi.');
    });
    root.querySelectorAll('[data-remove-item]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.items.splice(Number(btn.dataset.removeItem), 1);
        renderManager(root);
        live(root, 'Đã bỏ mục khỏi nháp. Còn ' + state.items.length + '/' + MAX_ITEMS + ' mục.');
      });
    });
    var save = $('mgrSaveDraft'), submit = $('mgrSubmitDraft');
    function send(submitAfter) {
      var btn = submitAfter ? submit : save;
      btn.disabled = true;
      api('/admin/drafts', { method: 'POST', body: { items: state.items } })
        .then(function (draft) {
          if (submitAfter && draft && draft.id) {
            return api('/admin/drafts/' + draft.id + '/submit', { method: 'POST', body: {} });
          }
          return draft;
        })
        .then(function () {
          state.items = [];
          renderManager(root);
          live(root, submitAfter ? 'Đã gửi nháp chờ Admin duyệt. Bản đang xuất bản chưa đổi.' : 'Đã lưu nháp.');
          loadDrafts(root);
        })
        .catch(function (err) {
          live(root, errText(err, 'Chưa lưu được nháp.'), true);
          btn.disabled = false;
        });
    }
    if (save) save.addEventListener('click', function () { send(false); });
    if (submit) submit.addEventListener('click', function () { send(true); });
  }

  function diffHTML(item) {
    var before = item.before || {}, after = item.payload || item.after || {};
    var keys = {};
    Object.keys(before).forEach(function (k) { keys[k] = 1; });
    Object.keys(after).forEach(function (k) { keys[k] = 1; });
    var rows = Object.keys(keys).map(function (k) {
      var changed = String(before[k] == null ? '' : before[k]) !== String(after[k] == null ? '' : after[k]);
      return '<div class="mgr-diff"><div class="mgr-diff-cell"><span class="mgr-muted">Đang xuất bản · ' + esc(k) + '</span><br>' +
        esc(before[k] == null ? '—' : before[k]) + '</div>' +
        '<div class="mgr-diff-cell' + (changed ? ' mgr-diff-new' : '') + '"><span class="mgr-muted">Manager đề xuất · ' + esc(k) + (changed ? ' (thay đổi)' : '') + '</span><br>' +
        esc(after[k] == null ? '—' : after[k]) + '</div></div>';
    }).join('');
    return rows || '<p class="mgr-muted">Không có trường thay đổi.</p>';
  }

  function draftCardHTML(draft, mine) {
    var items = draft.items || [];
    return '<article class="mgr-item"><div class="mgr-row" style="justify-content:space-between">' +
      '<strong>Nháp #' + esc(draft.id) + '</strong>' +
      '<span class="mgr-status">' + esc(STATUS_LABELS[draft.status] || draft.status || '') + '</span></div>' +
      '<p class="mgr-muted">Người tạo: ' + esc(draft.owner_name || 'Manager') + (mine ? ' (của bạn)' : '') +
      ' · ' + items.length + ' mục</p>' +
      items.map(function (it) {
        return '<div style="margin-top:10px"><p><strong>' + esc(typeLabel(it.content_type)) + '</strong> · ' +
          esc(actionLabel(it.action)) + ' · <span class="mgr-status">' + esc(STATUS_LABELS[it.status] || it.status || '') + '</span></p>' +
          diffHTML(it) +
          (it.impact ? '<p class="mgr-muted">Ảnh hưởng quan hệ: ' + esc(it.impact) + '</p>' : '') +
          (it.review_comment ? '<p class="mgr-muted">Nhận xét Admin: ' + esc(it.review_comment) + '</p>' : '') + '</div>';
      }).join('') +
      (mine && draft.status === 'pending_review'
        ? '<div class="mgr-row" style="margin-top:12px"><button class="mgr-btn" type="button" data-withdraw="' + esc(draft.id) + '" aria-label="Rút nháp #' + esc(draft.id) + '">Rút nháp</button></div>'
        : '') +
      (!mine ? '<p class="mgr-muted">Nháp của Manager khác: chỉ xem, không sửa được.</p>' : '') +
      '</article>';
  }

  function loadDrafts(root) {
    var host = $('mgrDraftList');
    if (!host) return;
    host.innerHTML = '<p class="mgr-muted">Đang tải bản nháp…</p>';
    api('/admin/drafts?scope=all').then(function (data) {
      state.drafts = (data && data.items) || data || [];
      if (!state.drafts.length) {
        host.innerHTML = '<p class="mgr-muted">Chưa có bản nháp nào.</p>';
        return;
      }
      host.innerHTML = '<div class="mgr-grid">' + state.drafts.map(function (d) {
        var mine = state.user && String(d.owner_id) === String(state.user.id);
        return draftCardHTML(d, mine);
      }).join('') + '</div>';
      host.querySelectorAll('[data-withdraw]').forEach(function (btn) {
        btn.addEventListener('click', function () {
          btn.disabled = true;
          api('/admin/drafts/' + btn.dataset.withdraw + '/withdraw', { method: 'POST', body: {} })
            .then(function () { live(root, 'Đã rút nháp.'); loadDrafts(root); })
            .catch(function (err) { live(root, errText(err, 'Chưa rút được nháp.'), true); btn.disabled = false; });
        });
      });
    }).catch(function (err) {
      host.innerHTML = '<p class="mgr-muted">' + esc(errText(err, 'Chưa tải được bản nháp.')) + '</p>';
    });
  }

  function loadFeedback(root) {
    var host = $('mgrFeedbackList');
    if (!host) return;
    host.innerHTML = '<p class="mgr-muted">Đang tải góp ý…</p>';
    api('/feedback').then(function (data) {
      state.feedback = (data && data.items) || data || [];
      if (!state.feedback.length) {
        host.innerHTML = '<p class="mgr-muted">Chưa có góp ý nào.</p>';
        return;
      }
      host.innerHTML = '<div class="mgr-grid">' + state.feedback.map(function (f) {
        return '<article class="mgr-item"><p><strong>' + esc(f.sender_name || 'Người gửi ẩn danh') + '</strong> · ' +
          '<span class="mgr-status">' + esc(f.is_resolved ? 'Đã xử lý' : 'Chưa xử lý') + '</span></p>' +
          '<p>' + esc(f.content || '') + '</p>' +
          (f.reply ? '<p class="mgr-muted">Đã trả lời: ' + esc(f.reply) + '</p>' : '') +
          '<form class="mgr-grid" data-feedback-reply="' + esc(f.id) + '" style="margin-top:10px">' +
          '<div><label class="mgr-label" for="mgrReply-' + esc(f.id) + '">Trả lời trực tiếp (không qua email)</label>' +
          '<textarea class="mgr-textarea" id="mgrReply-' + esc(f.id) + '" maxlength="5000" rows="3" required></textarea></div>' +
          '<div class="mgr-row"><button class="mgr-btn mgr-btn-primary" type="submit">Gửi trả lời</button>' +
          '<button class="mgr-btn" type="button" data-feedback-resolve="' + esc(f.id) + '">Đánh dấu đã xử lý</button></div></form></article>';
      }).join('') + '</div>';
      host.querySelectorAll('[data-feedback-reply]').forEach(function (form) {
        form.addEventListener('submit', function (e) {
          e.preventDefault();
          var id = form.dataset.feedbackReply;
          var text = form.querySelector('textarea').value.trim();
          api('/feedback/' + id, { method: 'PATCH', body: { reply: text } })
            .then(function () { live(root, 'Đã gửi trả lời góp ý.'); loadFeedback(root); })
            .catch(function (err) { live(root, errText(err, 'Chưa gửi được trả lời.'), true); });
        });
      });
      host.querySelectorAll('[data-feedback-resolve]').forEach(function (btn) {
        btn.addEventListener('click', function () {
          api('/feedback/' + btn.dataset.feedbackResolve, { method: 'PATCH', body: { is_resolved: true } })
            .then(function () { live(root, 'Đã đánh dấu góp ý đã xử lý.'); loadFeedback(root); })
            .catch(function (err) { live(root, errText(err, 'Chưa cập nhật được góp ý.'), true); });
        });
      });
    }).catch(function (err) {
      host.innerHTML = '<p class="mgr-muted">' + esc(errText(err, 'Chưa tải được góp ý.')) + '</p>';
    });
  }

  function managerTabs() {
    return CONTENT_TYPES.map(function (t) { return { id: t.id, label: t.label }; })
      .concat([{ id: 'drafts', label: 'Bản nháp' },
               { id: 'announcements', label: 'Thông báo' },
               { id: 'feedback', label: 'Góp ý' }]);
  }

  /* Khu Thong bao chuong (announcements-admin.js): Manager soan
   * nhap/gui cho duyet, Admin duyet dang/an/khoi phuc/bo. Qua
   * cung phien quan ly 2FA step-up + ensureSensitive o day. */
  function mountAnnouncements(root) {
    var host = $('mgrAnnouncementsRoot');
    if (host && window.MarubatsuAnnouncementsAdmin) {
      window.MarubatsuAnnouncementsAdmin.mount(host, {
        role: state.role, user: state.user,
        ensureSensitive: function () { return ensureSensitive(root); },
        live: function (msg, isError) { live(root, msg, isError); }
      });
    }
  }

  function renderManager(root) {
    var tabs = managerTabs();
    if (!state.activeTab || !tabs.some(function (t) { return t.id === state.activeTab; })) {
      state.activeTab = tabs[0].id;
    }
    var type = CONTENT_TYPES.filter(function (t) { return t.id === state.activeTab; })[0];
    root.innerHTML =
      '<section class="mgr-card" aria-labelledby="mgrTitle">' +
      '<div class="mgr-row" style="justify-content:space-between"><h2 id="mgrTitle" style="font-size:20px;font-weight:700;margin:0">Quản lý nội dung</h2>' +
      '<span class="mgr-badge">Manager' + (state.user && state.user.name ? ' · ' + esc(state.user.name) : '') + '</span></div>' +
      '<p class="mgr-muted mgr-scope-note">Thêm/sửa/xóa mềm/khôi phục đều vào nháp tối đa ' + MAX_ITEMS +
      ' mục; Admin duyệt từng mục mới đăng. Không xem tài khoản/email, không xóa hẳn.</p>' +
      '<div class="mgr-tabs" role="tablist" aria-label="Khu vực Manager" style="margin:14px 0">' +
      tabs.map(function (t) {
        var on = t.id === state.activeTab;
        return '<button type="button" role="tab" id="mgrTab-' + t.id + '" data-mgr-tab="' + t.id +
          '" aria-selected="' + on + '" aria-controls="mgrPanel" tabindex="' + (on ? '0' : '-1') +
          '" class="mgr-tab">' + esc(t.label) + '</button>';
      }).join('') + '</div>' +
      '<div id="mgrPanel" role="tabpanel" aria-labelledby="mgrTab-' + state.activeTab + '" tabindex="0">' +
      (type ? composerHTML(type) + '<div style="margin-top:14px">' + draftSummaryHTML() + '</div>'
        : state.activeTab === 'drafts' ? draftSummaryHTML() + '<h3 style="font-weight:700;margin:18px 0 10px">Nháp của mọi Manager</h3><div id="mgrDraftList"></div>'
        : state.activeTab === 'announcements' ? '<div id="mgrAnnouncementsRoot"></div>'
        : '<div id="mgrFeedbackList"></div>') +
      '</div><p class="mgr-live" aria-live="polite"></p></section>';
    bindTabs(root, tabs, function () { renderManager(root); });
    if (type || state.activeTab === 'drafts') bindComposer(root, type || CONTENT_TYPES[0]);
    if (state.activeTab === 'drafts') loadDrafts(root);
    if (state.activeTab === 'announcements') mountAnnouncements(root);
    if (state.activeTab === 'feedback') loadFeedback(root);
  }

  function bindTabs(root, tabs, rerender) {
    var els = Array.prototype.slice.call(root.querySelectorAll('[data-mgr-tab]'));
    els.forEach(function (btn) {
      btn.addEventListener('click', function () { state.activeTab = btn.dataset.mgrTab; rerender(); });
      btn.addEventListener('keydown', function (e) {
        var idx = els.indexOf(btn), next = null;
        if (e.key === 'ArrowRight') next = els[(idx + 1) % els.length];
        else if (e.key === 'ArrowLeft') next = els[(idx - 1 + els.length) % els.length];
        else if (e.key === 'Home') next = els[0];
        else if (e.key === 'End') next = els[els.length - 1];
        if (!next) return;
        e.preventDefault();
        state.activeTab = next.dataset.mgrTab;
        rerender();
        var el = root.querySelector('[data-mgr-tab="' + state.activeTab + '"]');
        if (el) el.focus();
      });
    });
  }

  /* ---------- Admin: hang doi duyet + cap/thu hoi ---------- */
  function queueItemHTML(draft, item) {
    var conflict = item.status === 'conflict';
    var done = ['published', 'approved_applied', 'rejected'].indexOf(item.status) >= 0;
    return '<article class="mgr-item"><p><strong>' + esc(typeLabel(item.content_type)) + '</strong> · ' +
      esc(actionLabel(item.action)) + ' · <span class="mgr-status">' + esc(STATUS_LABELS[item.status] || item.status || '') + '</span></p>' +
      diffHTML(item) +
      (item.impact ? '<p class="mgr-muted">Ảnh hưởng quan hệ: ' + esc(item.impact) + '</p>' : '') +
      (conflict ? '<p class="mgr-muted">Bản đang xuất bản đã đổi từ lúc Manager soạn. Không duyệt đè; yêu cầu Manager cập nhật trên nền mới. Mục khác vẫn duyệt được.</p>' : '') +
      (!done
        ? '<div style="margin-top:10px"><label class="mgr-label" for="mgrComment-' + esc(item.id) + '">Nhận xét (bắt buộc khi yêu cầu sửa/từ chối)</label>' +
          '<input class="mgr-input" autocomplete="off" id="mgrComment-' + esc(item.id) + '"></div>' +
          '<div class="mgr-row" style="margin-top:10px">' +
          '<button class="mgr-btn mgr-btn-primary" type="button" data-review="approve" data-draft="' + esc(draft.id) + '" data-item="' + esc(item.id) + '" aria-label="Duyệt và xuất bản: mục ' + esc(typeLabel(item.content_type)) + ' · ' + esc(actionLabel(item.action)) + ' (nháp #' + esc(draft.id) + ')' + '"' + (conflict ? ' disabled aria-disabled="true"' : '') + '>Duyệt và xuất bản</button>' +
          '<button class="mgr-btn" type="button" data-review="request-changes" data-draft="' + esc(draft.id) + '" data-item="' + esc(item.id) + '" aria-label="Yêu cầu sửa lại: mục ' + esc(typeLabel(item.content_type)) + ' · ' + esc(actionLabel(item.action)) + ' (nháp #' + esc(draft.id) + ')' + '">Yêu cầu sửa lại</button>' +
          '<button class="mgr-btn mgr-btn-danger" type="button" data-review="reject" data-draft="' + esc(draft.id) + '" data-item="' + esc(item.id) + '" aria-label="Từ chối: mục ' + esc(typeLabel(item.content_type)) + ' · ' + esc(actionLabel(item.action)) + ' (nháp #' + esc(draft.id) + ')' + '">Từ chối</button></div>'
        : '') + '</article>';
  }

  function loadQueue(root) {
    var host = $('mgrQueueList');
    if (!host) return;
    host.innerHTML = '<p class="mgr-muted">Đang tải hàng đợi duyệt…</p>';
    api('/admin/review-queue').then(function (data) {
      state.queue = (data && data.items) || data || [];
      if (!state.queue.length) {
        host.innerHTML = '<p class="mgr-muted">Không có nháp nào chờ duyệt.</p>';
        return;
      }
      host.innerHTML = state.queue.map(function (draft) {
        var items = draft.items || [];
        var doneCount = items.filter(function (it) {
          return ['published', 'approved_applied', 'rejected'].indexOf(it.status) >= 0;
        }).length;
        return '<section style="margin-bottom:18px"><div class="mgr-row" style="justify-content:space-between">' +
          '<h3 style="font-weight:700;margin:0">Nháp #' + esc(draft.id) + ' · ' + esc(draft.owner_name || 'Manager') + '</h3>' +
          '<span class="mgr-status">Đã xử lý ' + doneCount + '/' + items.length + ' mục</span></div>' +
          '<div class="mgr-grid" style="margin-top:10px">' +
          items.map(function (it) { return queueItemHTML(draft, it); }).join('') + '</div></section>';
      }).join('');
      host.querySelectorAll('[data-review]').forEach(function (btn) {
        btn.addEventListener('click', function () {
          var action = btn.dataset.review;
          var commentEl = $('mgrComment-' + btn.dataset.item);
          var comment = commentEl ? commentEl.value.trim() : '';
          if (action !== 'approve' && !comment) {
            live(root, 'Yêu cầu sửa/từ chối bắt buộc có nhận xét.', true);
            if (commentEl) commentEl.focus();
            return;
          }
          ensureSensitive(root).then(function (ok) {
            if (!ok) return;
            btn.disabled = true;
            api('/admin/drafts/' + btn.dataset.draft + '/items/' + btn.dataset.item + '/' + action,
              { method: 'POST', body: { comment: comment } })
              .then(function () {
                live(root, action === 'approve' ? 'Đã duyệt và xuất bản mục.' :
                  action === 'reject' ? 'Đã từ chối mục kèm nhận xét.' : 'Đã yêu cầu Manager sửa lại.');
                loadQueue(root);
              })
              .catch(function (err) { live(root, errText(err, 'Chưa xử lý được mục.'), true); btn.disabled = false; });
          });
        });
      });
    }).catch(function (err) {
      host.innerHTML = '<p class="mgr-muted">' + esc(errText(err, 'Chưa tải được hàng đợi duyệt.')) + '</p>';
    });
  }

  function loadGrant(root) {
    var host = $('mgrGrantList');
    if (!host) return;
    host.innerHTML = '<p class="mgr-muted">Đang tải danh sách tài khoản…</p>';
    window.MarubatsuAuth.adminListUsers(0, 100).then(function (data) {
      state.users = (data && data.items) || data || [];
      host.innerHTML = '<div class="mgr-grid">' + state.users.map(function (u) {
        var isSelf = state.user && String(u.id) === String(state.user.id);
        return '<article class="mgr-item"><div class="mgr-row" style="justify-content:space-between">' +
          '<span><strong>' + esc(u.name || u.username || ('#' + u.id)) + '</strong> · ' +
          '<span class="mgr-status">' + esc(u.role === 'manager' ? 'Manager' : u.role === 'admin' ? 'Admin' : 'Người học') + '</span></span>' +
          (u.role === 'admin' || isSelf
            ? '<span class="mgr-muted">' + (isSelf ? 'Không tự đổi vai trò của mình' : 'Admin không hạ qua luồng Manager') + '</span>'
            : '<button class="mgr-btn" type="button" data-grant="' + esc(u.id) + '" data-action="' +
              (u.role === 'manager' ? 'revoke' : 'grant') + '">' +
              (u.role === 'manager' ? 'Thu hồi Manager' : 'Cấp Manager') + '</button>') +
          '</div></article>';
      }).join('') + '</div>';
      host.querySelectorAll('[data-grant]').forEach(function (btn) {
        btn.addEventListener('click', function () {
          var reasonEl = $('mgrGrantReason');
          var reason = reasonEl ? reasonEl.value.trim() : '';
          if (!reason) {
            live(root, 'Cấp/thu hồi Manager bắt buộc có lý do.', true);
            if (reasonEl) reasonEl.focus();
            return;
          }
          ensureSensitive(root).then(function (ok) {
            if (!ok) return;
            btn.disabled = true;
            api('/auth/admin/users/' + btn.dataset.grant + '/manager-role',
              { method: 'POST', body: { action: btn.dataset.action, reason: reason } })
              .then(function () {
                live(root, btn.dataset.action === 'grant' ? 'Đã cấp quyền Manager.' : 'Đã thu hồi quyền Manager; phiên quản lý và máy tin cậy của người đó bị hủy ngay.');
                loadGrant(root);
              })
              .catch(function (err) { live(root, errText(err, 'Chưa đổi được vai trò.'), true); btn.disabled = false; });
          });
        });
      });
    }).catch(function (err) {
      host.innerHTML = '<p class="mgr-muted">' + esc(errText(err, 'Chưa tải được danh sách tài khoản.')) + '</p>';
    });
  }

  function loadTrustedDevices(root) {
    var host = $('mgrDeviceList');
    if (!host) return;
    api('/admin/trusted-devices').then(function (data) {
      var devices = (data && data.items) || data || [];
      host.innerHTML = devices.length
        ? '<div class="mgr-grid">' + devices.map(function (d) {
            return '<article class="mgr-item"><div class="mgr-row" style="justify-content:space-between">' +
              '<span><strong>' + esc(d.device_label || 'Máy tin cậy') + '</strong>' +
              (d.is_current ? ' · máy hiện tại' : '') +
              '<br><span class="mgr-muted">Dùng gần nhất: ' + esc(d.last_used_at || '—') + '</span></span>' +
              '<button class="mgr-btn mgr-btn-danger" type="button" data-revoke-device="' + esc(d.id) + '">Thu hồi máy</button></div></article>';
          }).join('') + '</div>' +
          '<div class="mgr-row" style="margin-top:12px"><button class="mgr-btn mgr-btn-danger" type="button" id="mgrRevokeAllDevices">Thu hồi tất cả máy tin cậy</button></div>'
        : '<p class="mgr-muted">Chưa có máy tin cậy nào.</p>';
      host.querySelectorAll('[data-revoke-device]').forEach(function (btn) {
        btn.addEventListener('click', function () {
          api('/admin/trusted-devices/' + btn.dataset.revokeDevice, { method: 'DELETE' })
            .then(function () { live(root, 'Đã thu hồi máy tin cậy.'); loadTrustedDevices(root); })
            .catch(function (err) { live(root, errText(err, 'Chưa thu hồi được máy.'), true); });
        });
      });
      var all = $('mgrRevokeAllDevices');
      if (all) all.addEventListener('click', function () {
        api('/admin/trusted-devices', { method: 'DELETE' })
          .then(function () { live(root, 'Đã thu hồi tất cả máy tin cậy.'); loadTrustedDevices(root); })
          .catch(function (err) { live(root, errText(err, 'Chưa thu hồi được máy.'), true); });
      });
    }).catch(function () {
      host.innerHTML = '<p class="mgr-muted">Chưa tải được danh sách máy tin cậy.</p>';
    });
  }

  function renderAdminExtra(root) {
    var tabs = [
      { id: 'review', label: 'Chờ duyệt' },
      { id: 'announcements', label: 'Thông báo' },
      { id: 'grant', label: 'Cấp/thu hồi Manager' },
      { id: 'devices', label: 'Máy tin cậy' }
    ];
    if (!state.activeTab || !tabs.some(function (t) { return t.id === state.activeTab; })) {
      state.activeTab = 'review';
    }
    root.innerHTML =
      '<section class="mgr-card" aria-labelledby="mgrAdminTitle">' +
      '<div class="mgr-row" style="justify-content:space-between"><h2 id="mgrAdminTitle" style="font-size:20px;font-weight:700;margin:0">Duyệt nháp Manager</h2>' +
      '<span class="mgr-badge">Admin</span></div>' +
      '<p class="mgr-muted mgr-scope-note">Duyệt/từ chối/yêu cầu sửa từng mục, không duyệt tất cả. Admin sửa nội dung ở các tab dưới áp dụng thẳng và ghi nhật ký.</p>' +
      '<div class="mgr-tabs" role="tablist" aria-label="Duyệt nháp và vai trò Manager" style="margin:14px 0">' +
      tabs.map(function (t) {
        var on = t.id === state.activeTab;
        return '<button type="button" role="tab" id="mgrTab-' + t.id + '" data-mgr-tab="' + t.id +
          '" aria-selected="' + on + '" aria-controls="mgrPanel" tabindex="' + (on ? '0' : '-1') +
          '" class="mgr-tab">' + esc(t.label) + '</button>';
      }).join('') + '</div>' +
      '<div id="mgrPanel" role="tabpanel" aria-labelledby="mgrTab-' + state.activeTab + '" tabindex="0">' +
      (state.activeTab === 'review' ? '<div id="mgrQueueList"></div>'
        : state.activeTab === 'announcements' ? '<div id="mgrAnnouncementsRoot"></div>'
        : state.activeTab === 'grant'
          ? '<div style="margin-bottom:12px"><label class="mgr-label" for="mgrGrantReason">Lý do cấp/thu hồi (bắt buộc)</label>' +
            '<input class="mgr-input" id="mgrGrantReason" autocomplete="off" placeholder="Ví dụ: phụ trách nội dung A2-1"></div><div id="mgrGrantList"></div>'
          : '<div id="mgrDeviceList"></div>') +
      '</div><p class="mgr-live" aria-live="polite"></p></section>';
    bindTabs(root, tabs, function () { renderAdminExtra(root); });
    if (state.activeTab === 'review') loadQueue(root);
    if (state.activeTab === 'announcements') mountAnnouncements(root);
    if (state.activeTab === 'grant') loadGrant(root);
    if (state.activeTab === 'devices') loadTrustedDevices(root);
  }

  /* Cong vao trang Admin: tra Promise<boolean> duoc vao khu quan ly.
   * Manager: render UI rieng, khong mo adminBox cu. Admin: step-up
   * truoc khi mo adminBox; Backend chua co /admin/session (404) thi
   * giu luong Admin cu + thong bao, khong khoa Admin hien tai. */
  function gate(user) {
    injectStyle();
    var root = $('managerAdminRoot');
    state.user = user;
    state.role = (user && user.role) || 'user';
    if (state.role === 'manager') {
      var h1 = document.querySelector('main h1');
      var sub = document.getElementById('adminPageSubtitle');
      if (h1) h1.textContent = 'Quản lý nội dung';
      if (sub) sub.textContent = 'Soạn bản nháp từ vựng, ngữ pháp, kiến thức nền, Kanji và trả lời góp ý. Admin duyệt mới xuất bản.';
      document.title = 'Marubatsu · Quản lý nội dung';
    }
    if (!root || (state.role !== 'manager' && state.role !== 'admin')) {
      return Promise.resolve(false);
    }
    return api('/admin/session').then(function (session) {
      state.session = session || {};
      if (state.session.step_up_required) {
        return new Promise(function (resolve) {
          renderGate(root, function () {
            if (state.role === 'manager') renderManager(root);
            else renderAdminExtra(root);
            resolve(true);
          });
        });
      }
      if (state.role === 'manager') renderManager(root);
      else renderAdminExtra(root);
      return true;
    }).catch(function (err) {
      if (err && err.status === 404) {
        state.legacy = true;
        root.innerHTML = '<section class="mgr-card"><p><span class="mgr-badge">' +
          esc(state.role === 'admin' ? 'Admin' : 'Manager') + '</span></p>' +
          '<p class="mgr-muted" style="margin-top:10px">' +
          (state.role === 'admin'
            ? 'Máy chủ chưa bật phiên quản lý 2FA/nháp Manager; khu Admin hiện tại vẫn dùng như cũ.'
            : 'Máy chủ chưa bật quyền Manager; khu quản lý nội dung sẽ mở khi Backend sẵn sàng.') +
          '</p></section>';
        return state.role === 'admin';
      }
      if (err && err.status === 403) {
        root.innerHTML = '<section class="mgr-card"><p><strong>Bạn không có quyền quản lý nội dung.</strong></p>' +
          '<p class="mgr-muted">Quyền có thể đã bị thu hồi. <a href="/profile">Về hồ sơ</a> hoặc tiếp tục học.</p></section>';
        return false;
      }
      root.innerHTML = '<section class="mgr-card"><p class="mgr-muted">' +
        esc(errText(err, 'Chưa kiểm tra được phiên quản lý.')) + '</p></section>';
      return state.role === 'admin';
    });
  }

  window.MarubatsuManagerAdmin = {
    gate: gate,
    MAX_ITEMS: MAX_ITEMS,
    _state: state
  };
})();
