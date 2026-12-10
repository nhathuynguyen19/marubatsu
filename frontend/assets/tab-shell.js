/* Marubatsu — Tab shell: tải trước (preload) các tab + chuyển tab tức thì.
 *
 * Cách hoạt động (theo yêu cầu):
 * 1. Mở 1 đường dẫn: trình duyệt tải view đó trước (chính là tài liệu đang
 *    mở), dữ liệu của trang đó (đang nhúng sẵn trong HTML) có trước.
 * 2. Sau đó chạy ngầm: tải trước các tab còn lại, mỗi tab là 1 iframe ẩn,
 *    tải lần lượt, ưu tiên thấp, không chặn trang chính.
 * 3. Chuyển tab: KHÔNG gọi endpoint, KHÔNG tải lại trang — chỉ hiện view
 *    đã tải trước (iframe đã load xong, hoặc tài liệu hiện tại khi quay
 *    về tab gốc). URL đổi bằng history.pushState; nút Back/Forward của
 *    trình duyệt cũng chuyển tab theo cùng cách, không tải lại.
 * 4. Fallback: nếu JS tắt hoặc iframe tải lỗi thì link điều hướng bình
 *    thường, không kẹt.
 *
 * Vì sao dùng iframe thay vì thay nội dung trong trang: 6 trang hiện tại
 * chưa thống nhất markup (sidebar 2 họ class side-* / sb-*, config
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
     Đường dẫn là route sạch, tên tiếng Anh (không đuôi .html). */
  var VIEWS = [
    '/study',             // Học — Từ vựng
    '/grammar',           // Học — Ngữ pháp
    '/foundations',       // Học — Kiến thức nền
    '/kanji',             // Học — Kanji
    '/ranking',           // Học — Xếp hạng
    '/lookup',            // Tra cứu
    '/add-words',         // Bổ sung từ vựng
    '/kana'               // Bảng chữ cái
  ];

  /* Đường dẫn cũ (tiếng Việt, có hoặc không có .html) -> route tiếng Anh mới. */
  var LEGACY = {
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
  var goSeq = 0;                    /* tang moi lan go() chay; callback cu
                                       (seq cu hon) bi bo qua — tranh truong
                                       hop bam nhanh 2 tab: tab bam truoc tai
                                       xong sau lai hien de len tab bam sau
                                       (vd bam Tu vung roi bam Kien thuc nen,
                                       nhung iframe Kien thuc nen tai xong
                                       sau lai hien de len Tu vung). */
  var homeTitle = document.title;   /* tiêu đề gốc của tài liệu này */
  var frames = {};                  /* path -> { iframe, state, waiters } */
  var scrollY = {};                 /* path -> vị trí cuộn đã lưu */
  var container = null;
  var preloadStarted = false;

  /* CSS ẩn nội dung gốc khi đang hiện 1 iframe (khung iframe không bị ẩn
     vì nó không có class flex và không phải thẻ nav/footer). */
  (function injectStyle() {
    var st = document.createElement('style');
    st.textContent =
      'body.showing-frame > div.flex{display:none !important;}' +
      'body.showing-frame > nav{display:none !important;}' +
      'body.showing-frame > footer{display:none !important;}';
    document.head.appendChild(st);
  })();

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

  /* Tải trước 1 view: tạo iframe ẩn, tải nền. */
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
    try {
      if (path === current) { document.title = homeTitle; return; }
      var rec = frames[path];
      var t = rec && rec.iframe.contentDocument ? rec.iframe.contentDocument.title : '';
      if (t) document.title = t;
    } catch (e) { /* khác origin thì bỏ qua */ }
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

  /* Chuyển tab: view sẵn sàng thì hiện ngay; chưa xong thì đợi nó tải
     (fetch đã chạy ngầm từ trước) — quá 5s hoặc lỗi thì điều hướng thường. */
  function go(path, push) {
    if (VIEWS.indexOf(path) === -1) return;
    if (path === shownView) return;
    var seq = ++goSeq;
    if (path === current) {
      showView(path);
      if (push) { try { history.pushState({ view: path }, '', path); } catch (e) {} }
      return;
    }
    whenReady(path, function (ok) {
      if (seq !== goSeq) return; /* da co lenh chuyen tab moi hon: bo qua callback cu */
      if (!ok) { window.location.assign(path); return; }
      showView(path);
      if (push) { try { history.pushState({ view: path }, '', path); } catch (e) {} }
    });
  }

  /* Tải trước lần lượt các tab còn lại, sau khi trang chính xong. */
  function pump(queue) {
    if (!queue.length) return;
    var path = queue.shift();
    preload(path);
    var t0 = Date.now();
    (function wait() {
      var rec = frames[path];
      if (!rec || rec.state !== 'loading' || Date.now() - t0 > 4000) { pump(queue); return; }
      setTimeout(wait, 200);
    })();
  }

  function schedulePreload() {
    if (preloadStarted) return;
    preloadStarted = true;
    var rest = VIEWS.filter(function (p) { return p !== current; });
    var run = function () { pump(rest.slice()); };
    if (window.requestIdleCallback) {
      try { window.requestIdleCallback(run, { timeout: 2000 }); return; } catch (e) {}
    }
    setTimeout(run, 600);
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
  window.__marubatsuShell = { go: go, currentView: function () { return shownView; } };

  if (document.readyState === 'complete') schedulePreload();
  else window.addEventListener('load', schedulePreload);
  setTimeout(schedulePreload, 4000); /* fallback nếu sự kiện load kẹt */
})();
