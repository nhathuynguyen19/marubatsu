/* Marubatsu — Tab shell: tải lười (lazy) các tab + chuyển tab không nháy.
 *
 * Cách hoạt động (theo yêu cầu, sửa 11/12 — bỏ tải trước):
 * 1. Mở 1 đường dẫn: trình duyệt tải view đó trước (chính là tài liệu đang
 *    mở), dữ liệu của trang đó (đang nhúng sẵn trong HTML) có trước.
 * 2. KHÔNG tải trước các tab khác lúc mở trang (trước đây tạo 8 iframe ẩn
 *    cùng tải — vừa nhân bản gọi API, vừa gây nháy khi chuyển tab từ home).
 *    Iframe của 1 tab chỉ tạo khi bấm tab đó lần đầu (lazy); lúc chờ thì
 *    hiện trạng thái đang tải, giữ nguyên khung shell (sidebar) — không
 *    nháy trắng toàn màn hình.
 * 3. Chuyển tab: KHÔNG gọi endpoint, KHÔNG tải lại trang khi view đã sẵn
 *    sàng — chỉ hiện view đã tải (iframe đã load xong, hoặc tài liệu hiện
 *    tại khi quay về tab gốc). URL đổi bằng history.pushState; nút
 *    Back/Forward của trình duyệt cũng chuyển tab theo cùng cách, không
 *    tải lại.
 * 4. Fallback: nếu JS tắt hoặc iframe tải lỗi/quá 5s thì link điều hướng
 *    bình thường, không kẹt.
 *
 * Vì sao dùng iframe thay vì thay nội dung trong trang: các trang hiện
 * tại chưa thống nhất markup (sidebar 2 họ class side-* / sb-*, config
 * Tailwind brand / maru khác nhau, script riêng từng trang). Thay nội
 * dung sẽ vỡ style và gắn trùng event (vd toggle theme bấm 1 lần thành
 * 2 lần). Mỗi view giữ nguyên tài liệu riêng của nó thì không đụng nhau.
 *
 * MỐC NỐI API (sau này): hiện dữ liệu mỗi view nhúng sẵn trong HTML nên
 * tải view = tải dữ liệu của view đó. Khi nối API, thêm bước tải dữ liệu
 * của view vào trong preload() — cùng lượt với tải view, trước khi đánh
 * dấu view sẵn sàng — không cần sửa chỗ khác.
 */
(function () {
  'use strict';

  /* Các view theo thứ tự sidebar. Học có 5 view con.
     Đường dẫn là route sạch, tên tiếng Anh (không đuôi .html).
     Trang chủ (/) cũng là 1 view tab-shell (anh chốt 11/12): chuyển sang
     Home mượt như các tab khác, không tải lại trang. */
  var VIEWS = [
    '/',                  // Trang chủ
    '/study',             // Học — Từ vựng
    '/grammar',           // Học — Ngữ pháp
    '/foundations',       // Học — Kiến thức nền
    '/kanji',             // Học — Kanji
    '/ranking',           // Học — Xếp hạng
    '/lookup',            // Tra cứu
    '/add-words',         // Ghi chép từ vựng
    '/kana',              // Bảng chữ cái
    '/admin'              // Quản trị (admin): iframe giu song nhu tab khac,
                          // khong tai lai trang moi lan chuyen tab
  ];

  /* Đường dẫn cũ (tiếng Việt, có hoặc không có .html) -> route tiếng Anh mới. */
  var LEGACY = {
    '/home': '/',
 '/home.html': '/',
    '/ngu-phap': '/grammar', '/ngu-phap.html': '/grammar',
    '/kien-thuc-nen': '/foundations', '/kien-thuc-nen.html': '/foundations',
    '/tra-cuu': '/lookup', '/tra-cuu.html': '/lookup',
    '/bo-sung-tu-vung': '/add-words', '/bo-sung-tu-vung.html': '/add-words',
    '/bang-chu-cai': '/kana', '/bang-chu-cai.html': '/kana',
    '/index.html': '/study', '/index': '/study'
  };

  function normalize(path) {
    var p = (path || '').split('?')[0].split('#')[0];
    if (p.length > 1) p = p.replace(/\/+$/, '');
    if (p === '') return '/';
    if (Object.prototype.hasOwnProperty.call(LEGACY, p)) return LEGACY[p];
    return p;
  }

  function isTabLink(a) {
    if (!a) return null;
    var href = a.getAttribute('href');
    if (!href || href.charAt(0) === '#') return null;
    var url;
    try { url = new URL(href, window.location.href); } catch (e) { return null; }
    if (url.origin !== window.location.origin) return null;
    var path = normalize(url.pathname);
    return VIEWS.indexOf(path) !== -1 ? path : null;
  }

  function plainClick(e) {
    return e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey;
  }

  /* ============ CHẾ ĐỘ KHUNG (iframe): chuyển tiếp click lên shell cha ============ */
  /* Tài liệu này đang nằm trong iframe của 1 tab khác: không tự tạo iframe
     con (tránh lồng nhau), chỉ chuyển tiếp click sang shell ở tài liệu gốc. */
  if (window.self !== window.top) {
    document.addEventListener('click', function (e) {
      if (e.defaultPrevented || !plainClick(e)) return;
      var target = e.target && e.target.closest ? e.target.closest('a[href]') : null;
      var path = isTabLink(target);
      if (!path) return;
      var shell = null;
      try { shell = window.top.__marubatsuShell; } catch (err) { shell = null; }
      if (shell && shell.go) {
        e.preventDefault();
        shell.go(path, true);
      }
      /* Không có shell ở trên: để link điều hướng bình thường. */
    });
    return;
  }

  /* ============ CHẾ ĐỘ SHELL (tài liệu gốc) ============ */
  var current = normalize(window.location.pathname);
  if (VIEWS.indexOf(current) === -1) return; /* Không phải trang tab: không làm gì. */

  var shownView = current;          /* view đang hiển thị */
  /* Mo bang duong dan cu (vd /index.html, /tra-cuu): chuan hoa URL +
     tieu de ve route moi ngay, khong de URL cu lech noi dung. */
  if (window.location.pathname !== current) {
    try { history.replaceState({ view: current }, '', current + window.location.search + window.location.hash); } catch (e) {}
  }
  var goSeq = 0;                    /* tang moi lan go() chay; callback cu
                                       (seq cu hon) bi bo qua — tranh truong
                                       hop bam nhanh 2 tab: tab bam truoc tai
                                       xong sau lai hien de len tab bam sau
                                       (vd bam Tu vung roi bam Kien thuc nen,
                                       nhung iframe Kien thuc nen tai xong
                                       sau lai hien de len Tu vung). */
  var homeTitle = document.title;   /* tiêu đề gốc của tài liệu này */
  /* Tieu de chuan theo view (Kaito bao 11/12 URL/tieu de lech): khong
     phu thuoc title cua iframe (co the trong/cu do cache SW sau deploy)
     — URL va tieu de luon khop view dang chon, ke ca luc iframe dang tai. */
  var TITLES = {
    '/': 'Marubatsu — Học tiếng Nhật mỗi ngày',
    '/study': 'Học — Từ vựng · Marubatsu',
    '/grammar': 'Học — Ngữ pháp · Marubatsu',
    '/foundations': 'Học — Kiến thức nền · Marubatsu',
    '/kanji': 'Kanji · Marubatsu',
    '/ranking': 'Xếp hạng · Marubatsu',
    '/lookup': 'Tra cứu · Marubatsu',
    '/add-words': 'Ghi chép từ vựng · Marubatsu',
    '/kana': 'Bảng chữ cái · Marubatsu',
    '/admin': 'Quản trị · Marubatsu'
  };
  var frames = {};                  /* path -> { iframe, state, waiters } */
  var scrollY = {};                 /* path -> vị trí cuộn đã lưu */
  var container = null;
  var loadingEl = null;             /* thẻ trạng thái đang tải (hiện lúc chờ iframe) */

  /* CSS ẩn nội dung gốc khi đang hiện 1 iframe (khung iframe không bị ẩn
     vì nó không có class flex và không phải thẻ nav/footer). */
  (function injectStyle() {
    var st = document.createElement('style');
    st.textContent =
      'body.showing-frame > div.flex{display:none !important;}' +
      'body.showing-frame > nav{display:none !important;}' +
      'body.showing-frame > footer{display:none !important;}' +
      '@keyframes tab-spin{to{transform:rotate(360deg);}}';
    document.head.appendChild(st);
  })();

  /* Trạng thái đang tải (sửa 11/12): hiện lúc chờ iframe tab mới tải xong.
   * Chỉ là 1 thẻ nhỏ ở giữa màn hình — trang hiện tại (kể cả sidebar)
   * vẫn nguyên phía sau, không nháy trắng toàn màn hình. Ẩn khi iframe
   * đã sẵn sàng (chuyển tab ngay) hoặc khi quay về view gốc / điều hướng
   * thường. */
  function showLoading() {
    if (loadingEl) return;
    loadingEl = document.createElement('div');
    loadingEl.id = 'tab-loading';
    loadingEl.setAttribute('role', 'status');
    loadingEl.setAttribute('aria-live', 'polite');
    var dark = document.documentElement.classList.contains('dark');
    loadingEl.style.cssText = 'position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);' +
      'z-index:60;display:flex;align-items:center;gap:10px;padding:12px 18px;' +
      'border-radius:12px;font-size:14px;font-weight:600;box-shadow:0 8px 30px rgba(0,0,0,0.18);' +
      'background:' + (dark ? '#1F2937' : '#FFFFFF') + ';' +
      'color:' + (dark ? '#F9FAFB' : '#1F2937') + ';';
    var spin = document.createElement('span');
    spin.setAttribute('aria-hidden', 'true');
    spin.style.cssText = 'width:18px;height:18px;border:2px solid #2F4B7C;' +
      'border-top-color:transparent;border-radius:50%;display:inline-block;' +
      'animation:tab-spin 0.8s linear infinite;';
    loadingEl.appendChild(spin);
    loadingEl.appendChild(document.createTextNode('Đang tải…'));
    document.body.appendChild(loadingEl);
  }

  function hideLoading() {
    if (!loadingEl) return;
    try { loadingEl.remove(); } catch (e) {}
    loadingEl = null;
  }

  function ensureContainer() {
    if (container) return container;
    container = document.createElement('div');
    container.id = 'tab-frames';
    container.setAttribute('aria-hidden', 'true');
    var dark = document.documentElement.classList.contains('dark');
    container.style.cssText = 'position:fixed;inset:0;display:none;z-index:40;background:' +
      (dark ? '#0F0F0F' : '#F8F9FA') + ';';
    document.body.appendChild(container);
    return container;
  }

  function onFrameDone(path, ok) {
    var rec = frames[path];
    if (!rec || rec.state !== 'loading') return;
    rec.state = ok ? 'ready' : 'error';
    var w = rec.waiters; rec.waiters = [];
    w.forEach(function (fn) { fn(ok); });
  }

  /* Tạo iframe cho 1 view khi cần (lười — chỉ gọi khi bấm tab lần đầu,
   * không tạo trước lúc mở trang). Iframe tải nền; xong thì đánh dấu sẵn
   * sàng qua onFrameDone. */
  function preload(path) {
    if (path === current || frames[path]) return;
    var rec = { iframe: null, state: 'loading', waiters: [] };
    var f = document.createElement('iframe');
    f.src = path;
    f.title = path;
    f.setAttribute('tabindex', '-1');
    f.style.cssText = 'display:none;width:100%;height:100%;border:0;';
    f.addEventListener('load', function () { onFrameDone(path, true); });
    f.addEventListener('error', function () { onFrameDone(path, false); });
    rec.iframe = f;
    frames[path] = rec;
    ensureContainer().appendChild(f);
    /* Kẹt quá 15s thì coi như lỗi để lần sau điều hướng thường. */
    setTimeout(function () { onFrameDone(path, false); }, 15000);
  }

  /* Đợi view sẵn sàng rồi gọi cb(ok). Tối đa 5s khi bấm tab. */
  function whenReady(path, cb) {
    var rec = frames[path];
    if (!rec) { preload(path); rec = frames[path]; }
    if (rec.state === 'ready') { cb(true); return; }
    if (rec.state === 'error') { cb(false); return; }
    rec.waiters.push(cb);
    setTimeout(function () {
      if (rec.state === 'loading') {
        var i = rec.waiters.indexOf(cb);
        if (i !== -1) rec.waiters.splice(i, 1);
        cb(false);
      }
    }, 5000);
  }

  function getScroll(path) {
    try {
      if (path === current) return window.scrollY || 0;
      var rec = frames[path];
      return rec && rec.iframe.contentWindow ? (rec.iframe.contentWindow.scrollY || 0) : 0;
    } catch (e) { return 0; }
  }

  function setScroll(path, y) {
    try {
      if (path === current) { window.scrollTo(0, y); return; }
      var rec = frames[path];
      if (rec && rec.iframe.contentWindow) rec.iframe.contentWindow.scrollTo(0, y);
    } catch (e) { /* khác origin thì bỏ qua */ }
  }

  function setTitle(path) {
    if (TITLES[path]) { document.title = TITLES[path]; return; }
    try {
      if (path === current) { document.title = homeTitle; return; }
      var rec = frames[path];
      var t = rec && rec.iframe.contentDocument ? rec.iframe.contentDocument.title : '';
      if (t) document.title = t;
    } catch (e) { /* khác origin thì bỏ qua */ }
  }
  /* URL + tieu de khop view ngay khi bam tab (khong doi iframe tai xong
     moi doi — luc cho tai URL/tieu de cu lech voi view dang chon). */
  function syncUrlTitle(path, push) {
    setTitle(path);
    if (push && normalize(window.location.pathname) !== path) {
      try { history.pushState({ view: path }, '', path); } catch (e) {}
    }
  }

  /* Hiện view đã tải trước (không fetch, không tải lại). */
  function showView(path) {
    scrollY[shownView] = getScroll(shownView); /* lưu vị trí cuộn view cũ */
    if (path === current) {
      if (container) container.style.display = 'none';
      document.body.classList.remove('showing-frame');
      Object.keys(frames).forEach(function (p) { frames[p].iframe.style.display = 'none'; });
    } else {
      ensureContainer().style.display = 'block';
      document.body.classList.add('showing-frame');
      Object.keys(frames).forEach(function (p) {
        frames[p].iframe.style.display = (p === path) ? 'block' : 'none';
      });
    }
    shownView = path;
    setScroll(path, scrollY[path] || 0);
    setTitle(path);
    /* Bao cho view vua hien biet no duoc kich hoat — de trang tu tai lai
     * du lieu neu lan tai luc preload that bai (vd API chet/cham luc mo
     * trang: iframe ket o trang thai loi/trong, chuyen tab toi khong tu
     * khoi phuc, chi reload moi tai lai). Su kien rieng, khong dung
     * DOMContentLoaded (phat lai su kien do se khoi tao lai ca trang).
     * Trang nao can thi nghe 'marubatsu:view-shown' tren window cua no
     * va tu quyet dinh co tai lai khong (vd chi tai khi chua co du lieu). */
    notifyShown(path);
  }

  /* Phat su kien kich hoat cho view vua hien: iframe thi phat tren window
   * cua iframe; quay ve view goc (tai lieu top) thi phat tren window top. */
  function notifyShown(path) {
    try {
      var w = window;
      if (path !== current) {
        var rec = frames[path];
        if (rec && rec.iframe && rec.iframe.contentWindow) w = rec.iframe.contentWindow;
        else return;
      }
      var ev;
      if (typeof w.CustomEvent === 'function') {
        ev = new w.CustomEvent('marubatsu:view-shown', { detail: { view: path } });
      } else {
        ev = w.document.createEvent('CustomEvent');
        ev.initCustomEvent('marubatsu:view-shown', false, false, { view: path });
      }
      w.dispatchEvent(ev);
    } catch (e) { /* khac origin hoac iframe chua san sang thi bo qua */ }
  }

  /* Chuyển tab: view sẵn sàng thì hiện ngay; chưa xong thì hiện trạng
     thái đang tải rồi đợi nó tải (iframe tạo lười lúc bấm lần đầu) — quá
     5s hoặc lỗi thì điều hướng thường. */
  function go(path, push) {
    if (VIEWS.indexOf(path) === -1) return;
    if (path === shownView) return;
    var seq = ++goSeq;
    syncUrlTitle(path, push);
    if (path === current) {
      hideLoading();
      showView(path);
      return;
    }
    /* Iframe đã sẵn sàng thì hiện ngay, không hiện trạng thái tải. */
    var rec0 = frames[path];
    if (rec0 && rec0.state === 'ready') {
      hideLoading();
      showView(path);
      return;
    }
    showLoading();
    whenReady(path, function (ok) {
      if (seq !== goSeq) return; /* da co lenh chuyen tab moi hon: bo qua callback cu */
      hideLoading();
      if (!ok) { window.location.assign(path); return; }
      showView(path);
      syncUrlTitle(path, push);
    });
  }

  /* Bấm link tab: chặn điều hướng, chuyển sang view đã tải trước. */
  document.addEventListener('click', function (e) {
    if (e.defaultPrevented || !plainClick(e)) return;
    var target = e.target && e.target.closest ? e.target.closest('a[href]') : null;
    var path = isTabLink(target);
    if (!path) return;
    e.preventDefault();
    go(path, true);
  });

  /* Nút Back/Forward: chuyển tab theo URL, không tải lại. */
  window.addEventListener('popstate', function () {
    var path = normalize(window.location.pathname);
    if (VIEWS.indexOf(path) !== -1 && path !== shownView) go(path, false);
  });

  /* Cho iframe con gọi lên. */
  setTitle(current);
  window.__marubatsuShell = { go: go, currentView: function () { return shownView; } };
  /* Không tải trước iframe lúc mở trang (sửa 11/12): iframe chỉ tạo khi
   * bấm tab lần đầu (lazy, qua whenReady -> preload). */
})();
