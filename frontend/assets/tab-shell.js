/* Marubatsu — Shell dùng chung, chuyển tab thay #content (12/12).
 *
 * Kiến trúc (Chủ tịch chốt 12/12): một layout dùng chung nạp 1 lần,
 * mỗi view một file content-only (frontend/content-only/<slug>.html,
 * sinh bởi tools/build-pages.py), chuyển tab chỉ thay dữ liệu trong
 * section #content — bỏ iframe + layout lặp từng tab.
 *
 * Cách hoạt động:
 * 1. View đầu tiên là tài liệu đang mở (HTML đầy đủ, SEO/truy cập
 *    trực tiếp giữ nguyên); node #content của nó được cache.
 * 2. Bấm tab khác lần đầu: fetch content-only, gắn vào #content,
 *    chạy script của trang (script ngoài đã nạp thì bỏ qua, script
 *    inline chạy tại chỗ), phát DOMContentLoaded tổng hợp để script
 *    trang khởi tạo như lúc tải trang, rồi marubatsu:view-shown.
 * 3. Quay lại tab đã mở: gắn lại node đã cache (giữ trạng thái,
 *    không chạy lại script), chỉ phát marubatsu:view-shown.
 * 4. URL/title đổi bằng pushState ngay khi bấm; Back/Forward chuyển
 *    tab theo URL. Fetch lỗi thật: điều hướng thường; fetch còn chạy
 *    thì không tự fallback theo timeout (tránh cancelled mạng chậm).
 * Cache: content-only HTML no-cache + SW precache/manifest như trang
 * thường, asset hash immutable giữ nguyên.
 */
(function () {
  'use strict';

  var VIEWS = [
    '/', '/study', '/grammar', '/foundations', '/kanji', '/ranking',
    '/lookup', '/add-words', '/kana', '/chatbot', '/admin', '/profile'
  ];
  var SLUGS = {
    '/': 'home', '/study': 'study', '/grammar': 'grammar',
    '/foundations': 'foundations', '/kanji': 'kanji',
    '/ranking': 'ranking', '/lookup': 'lookup',
    '/add-words': 'add-words', '/kana': 'kana', '/chatbot': 'chatbot', '/admin': 'admin',
    '/profile': 'profile'
  };
  var LEGACY = {
    '/home': '/', '/home.html': '/',
    '/ngu-phap': '/grammar', '/ngu-phap.html': '/grammar',
    '/kien-thuc-nen': '/foundations', '/kien-thuc-nen.html': '/foundations',
    '/tra-cuu': '/lookup', '/tra-cuu.html': '/lookup',
    '/bo-sung-tu-vung': '/add-words', '/bo-sung-tu-vung.html': '/add-words',
    '/bang-chu-cai': '/kana', '/bang-chu-cai.html': '/kana',
    '/index.html': '/study', '/index': '/study',
    '/ho-so': '/profile', '/ho-so.html': '/profile'
  };
  var TITLES = {
    '/': 'Marubatsu — Học tiếng Nhật mỗi ngày',
    '/study': 'Marubatsu · Học từ vựng',
    '/grammar': 'Marubatsu · Ngữ pháp',
    '/foundations': 'Marubatsu · Kiến thức nền',
    '/kanji': 'Marubatsu · Kanji',
    '/ranking': 'Marubatsu · Xếp hạng',
    '/lookup': 'Marubatsu · Tra cứu',
    '/add-words': 'Marubatsu · Ghi chép từ vựng',
    '/kana': 'Marubatsu · Bảng chữ cái',
    '/chatbot': 'Marubatsu · Chatbot',
    '/admin': 'Marubatsu · Quản trị',
    '/profile': 'Marubatsu · Hồ sơ'
  };
  /* page_id theo data-nav trong sidebar/bottomnav (khop build-pages). */
  var PAGE_IDS = {
    '/': 'home', '/study': 'vocab', '/grammar': 'grammar',
    '/foundations': 'foundations', '/kanji': 'kanji',
    '/ranking': 'ranking', '/lookup': 'lookup',
    '/add-words': 'add-words', '/kana': 'kana', '/chatbot': 'chatbot', '/admin': 'admin',
    '/profile': 'profile'
  };
  var STUDY_GROUP = ['vocab', 'grammar', 'foundations', 'kanji', 'kana'];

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
    /* Deep link co query/hash (vd citation chatbot /lookup?q=..&word=..,
     * /grammar?id=..): KHONG chan thanh chuyen tab, de dieu huong day du
     * giu nguyen query cho trang dich doc va mo dung muc. */
    if (url.search || url.hash) return null;
    var path = normalize(url.pathname);
    return VIEWS.indexOf(path) !== -1 ? path : null;
  }

  function plainClick(e) {
    return e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey;
  }

  var current = normalize(window.location.pathname);
  if (VIEWS.indexOf(current) === -1) return;
  var contentEl = document.getElementById('content');
  if (!contentEl) return; /* layout cu chua co #content: dieu huong thuong */

  if (window.location.pathname !== current) {
    try {
      history.replaceState({ view: current }, '',
        current + window.location.search + window.location.hash);
    } catch (e) {}
  }

  var shownView = current;
  /* View co node dang nam trong #content. Khac shownView trong luc
     fetch/executeScripts chua xong: detach phai cache theo attachedView,
     khong theo shownView cu (chuyen tab nhanh ghi de cache view khac ->
     Tra cuu/Xep hang thieu noi dung, QA331). */
  var attachedView = current;
  var pendingView = null; /* view dang fetch, chua gan vao #content */
  var goSeq = 0;
  var scrollY = {};
  /* A127: nho URL day du (kem tham so trang thai ?q=&course=...) cua
   * tung view; quay lai tab thi khoi phuc dung URL do thay vi duong
   * dan tran lam mat trang thai tren thanh dia chi. */
  var urlByView = {};
  urlByView[current] = current + window.location.search +
    window.location.hash;
  var cache = {};        /* path -> DocumentFragment node da tach */
  var prebuilt = {};     /* path -> fragment dung san luc ranh, CHUA chay script */
  var prefetching = {};
  var loadedSrcs = {};   /* src script ngoai da nap */
  Array.prototype.forEach.call(
    document.querySelectorAll('script[src]'),
    function (s) { loadedSrcs[s.src] = true; });

  var loadingEl = null;
  (function injectStyle() {
    var st = document.createElement('style');
    st.textContent = '@keyframes tab-spin{to{transform:rotate(360deg);}}' +
      '@media (prefers-reduced-motion: reduce){#tab-loading span{animation:none!important}}';
    document.head.appendChild(st);
  })();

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

  function setTitle(path) {
    /* Manager o /admin: gate doi h1 + title thanh "Quan ly noi dung".
       Roi tab roi quay lai (attach) khong duoc ghi de thanh "Quan tri"
       cua Admin trong khi h1 dang hien van la Quan ly noi dung. */
    if (path === '/admin' && contentEl) {
      var h1 = contentEl.querySelector('h1');
      if (h1 && h1.textContent.trim() === 'Quản lý nội dung') {
        document.title = 'Marubatsu · Quản lý nội dung';
        return;
      }
    }
    if (TITLES[path]) document.title = TITLES[path];
  }

  function syncUrlTitle(path, push) {
    setTitle(path);
    if (push && normalize(window.location.pathname) !== path) {
      try {
        history.pushState({ view: path }, '', urlByView[path] || path);
      } catch (e) {}
    }
  }

  /* Cap nhat muc active sidebar/bottomnav theo view (class giong
     mark_nav luc build; chi doi lop idle/active da biet). */
  var NAV_IDLE = ['text-[#374151]', 'dark:text-[#D1D5DB]', 'hover:bg-[#F1F3F5]',
    'dark:hover:bg-[#1F1F1F]', 'text-sm'];
  var NAV_ACTIVE = ['bg-[#DCE4F0]', 'dark:bg-[#33415E]', 'text-brand',
    'dark:text-white', 'font-semibold', 'text-sm'];
  var NAV_PARENT = ['bg-brand-soft', 'dark:bg-[#2A3448]', 'text-brand',
    'dark:text-[#B9C8E2]', 'font-semibold', 'text-sm'];
  /* Bottomnav mobile dung bo lop rieng BNAV_IDLE/BNAV_ACTIVE luc build
     (tools/build-pages.py). Layout dung yen khi thay #content nen phai
     tu go/gan lai ca hai bo, khong chi doi aria-current; neu khong
     highlight ket o tab cua trang tai dau tien. */
  var BNAV_IDLE = ['text-gray-500', 'dark:text-gray-400'];
  var BNAV_ACTIVE = ['bg-[#E3E9F2]', 'dark:bg-[#2F4B7C]',
    'text-[#2F4B7C]', 'dark:text-white', 'font-semibold'];
  function swapClasses(el, remove, add) {
    remove.forEach(function (c) { el.classList.remove(c); });
    add.forEach(function (c) { el.classList.add(c); });
  }
  function syncNav(path) {
    var pageId = PAGE_IDS[path];
    document.querySelectorAll('[data-nav],[data-footer-nav]')
      .forEach(function (el) {
      var nav = el.getAttribute('data-nav') ||
        el.getAttribute('data-footer-nav');
      var active = nav === pageId ||
        (nav === 'study-parent' && STUDY_GROUP.indexOf(pageId) !== -1);
      if (el.classList.contains('bottom-nav-item')) {
        swapClasses(el, BNAV_IDLE.concat(BNAV_ACTIVE),
          active ? BNAV_ACTIVE : BNAV_IDLE);
        var label = el.querySelector('span');
        if (label) label.classList.toggle('font-medium', !active);
      } else if (el.classList.contains('side-nav-item')) {
        swapClasses(el, NAV_IDLE.concat(NAV_ACTIVE, NAV_PARENT),
          active ? (nav === 'study-parent' ? NAV_PARENT : NAV_ACTIVE)
                 : NAV_IDLE);
      } else {
        /* Link footer Chatbot/Ho so + logo mobile Trang chu: dau vi tri
           thi giac dam/gach chan thuong truc khi dang o trang do. */
        el.classList.toggle('font-semibold', active);
        el.classList.toggle('underline', active);
      }
      /* WCAG 2.4.8: nut cha Hoc chi la nhom hien tai ("true"), muc
         dung trang moi la "page" — truoc day ca hai cung "page". */
      if (active) {
        el.setAttribute('aria-current',
          nav === 'study-parent' ? 'true' : 'page');
      } else el.removeAttribute('aria-current');
    });
  }

  function notifyShown(path) {
    try {
      window.dispatchEvent(new CustomEvent('marubatsu:view-shown',
        { detail: { view: path } }));
    } catch (e) {}
  }

  /* Chay script trong fragment: script ngoai chua nap thi nap tuan tu,
     script inline thay bang the moi de trinh duyet thuc thi. */
  function executeScripts(container, seq) {
    var scripts = Array.prototype.slice.call(
      container.querySelectorAll('script'));
    var chain = Promise.resolve();
    scripts.forEach(function (old) {
      chain = chain.then(function () {
        /* Da roi view nay (seq cu) hoac node da tach: bo qua script con
           lai cua view cu, khong replaceChild tren parent null. Day la
           dieu huong cu, khong phai loi that cua view dang hien. */
        if (seq !== goSeq || !old.parentNode) return null;
        if (old.src) {
          if (loadedSrcs[old.src]) { old.remove(); return null; }
          loadedSrcs[old.src] = true;
          return new Promise(function (resolve) {
            var s = document.createElement('script');
            s.src = old.src;
            s.async = false;
            s.onload = resolve;
            s.onerror = resolve;
            old.parentNode.replaceChild(s, old);
          });
        }
        var s = document.createElement('script');
        s.textContent = old.textContent;
        old.parentNode.replaceChild(s, old);
        return null;
      });
    });
    return chain;
  }

  function detachCurrent() {
    var frag = document.createDocumentFragment();
    while (contentEl.firstChild) frag.appendChild(contentEl.firstChild);
    cache[attachedView] = frag;
  }

  function attach(path, frag) {
    contentEl.appendChild(frag);
    attachedView = path;
    shownView = path;
    syncNav(path);
    setTitle(path);
    window.scrollTo(0, scrollY[path] || 0);
    notifyShown(path);
  }

  /* Gan fragment chua khoi tao + chay script trang (load trang lan
     dau cua view do). Dung chung cho fetch thuong va DOM dung san. */
  function activate(path, frag, seq) {
    detachCurrent();
    contentEl.appendChild(frag);
    attachedView = path;
    shownView = path;
    if (pendingView === path) pendingView = null;
    return executeScripts(contentEl, seq).then(function () {
      if (seq !== goSeq || attachedView !== path) return;
      try {
        document.dispatchEvent(new Event('DOMContentLoaded',
          { bubbles: true }));
      } catch (e) {}
      hideLoading();
      shownView = path;
      syncNav(path);
      setTitle(path);
      window.scrollTo(0, scrollY[path] || 0);
      notifyShown(path);
    });
  }

  /* Dung san DOM luc ranh (Chu tich chot 13/12): chi fetch/parse HTML
     tinh ranking+lookup, KHONG chay script trang, KHONG GET du lieu
     truoc khi nguoi dung vao view do. Bam tab la gan ngay. */
  function canPrefetch() {
    try {
      var c = navigator.connection;
      if (c && (c.saveData || /2g/.test(c.effectiveType || ''))) return false;
    } catch (e) {}
    return true;
  }
  /* Mot fetch content duy nhat cho hover/prefetch + click go(): truoc
     day hover va click cung fetch study.html/home.html hai lan song
     song, mang cham thi timeout go() chuyen trang day du va trinh
     duyet huy (cancelled) ca hai body dang tai (#529/#547).
     A124: KHONG doc Cache API truc tiep nua — doc thang long cache
     bo qua SW checkManifest lam tab cu giu content truoc deploy
     (nut huong dan chet). Fetch qua SW: SW kiem manifest roi tra
     long cache da cap nhat; khong SW thi no-store lay ban tuoi.
     Van chia se promise dang chay. */
  var contentInflight = {};
  function fetchContentHtml(path) {
    if (contentInflight[path]) return contentInflight[path];
    var url = '/content-only/' + SLUGS[path] + '.html';
    var promise = fetch(url, { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) {
        if (!r.ok) throw new Error('http ' + r.status);
        return r.text();
      });
    contentInflight[path] = promise;
    var clear = function () {
      if (contentInflight[path] === promise) delete contentInflight[path];
    };
    promise.then(clear, clear);
    return promise;
  }
  function prefetchView(path) {
    if (path === shownView || cache[path] || prebuilt[path] ||
        prefetching[path] || !canPrefetch()) return;
    prefetching[path] = true;
    fetchContentHtml(path).then(function (html) {
        var tpl = document.createElement('template');
        tpl.innerHTML = html;
        if (!cache[path] && path !== shownView) prebuilt[path] = tpl.content;
      }).catch(function () {}).then(function () {
        delete prefetching[path];
      });
  }
  function schedulePrefetch() {
    var run = function () {
      ['/ranking', '/lookup'].forEach(prefetchView);
    };
    if (window.requestIdleCallback) {
      window.requestIdleCallback(run, { timeout: 3000 });
    } else setTimeout(run, 1500);
  }

  function goInternal(path, push) {
    if (VIEWS.indexOf(path) === -1) return;
    if (path === shownView) {
      /* Dang fetch view khac ma bam lai view hien tai: huy dieu huong
         dang cho, khong de fetch cu gan de len sau do (ket tab cu). */
      if (pendingView && pendingView !== path) {
        goSeq++;
        pendingView = null;
        hideLoading();
        syncUrlTitle(path, push);
      }
      return;
    }
    var seq = ++goSeq;
    pendingView = null;
    urlByView[shownView] = normalize(window.location.pathname) +
      window.location.search + window.location.hash;
    syncUrlTitle(path, push);
    scrollY[shownView] = window.scrollY || 0;

    if (cache[path]) {
      hideLoading();
      detachCurrent();
      attach(path, cache[path]);
      delete cache[path];
      return;
    }

    if (prebuilt[path]) {
      var fragReady = prebuilt[path];
      delete prebuilt[path];
      hideLoading();
      activate(path, fragReady, seq);
      return;
    }

    pendingView = path;
    showLoading();
    /* Khong fallback theo timeout khi fetch con chay: bat ky moc nao
       (5s cu, 15s sau rollback #547) cung lam location.assign huy
       body dang tai tren mang cham hon moc do -> failed/cancelled
       du server tra 200. Sau 15s chi doi nhan bao mang cham, van cho
       dung fetch do; chi fallback khi fetch loi that. Hover/prefetch
       dang chay thi dung chung promise, khong fetch lan hai. */
    setTimeout(function () {
      if (seq === goSeq && pendingView === path && loadingEl) {
        loadingEl.lastChild.textContent = 'Mạng chậm, vẫn đang tải…';
      }
    }, 15000);
    fetchContentHtml(path).then(function (html) {
      var tpl = document.createElement('template');
      tpl.innerHTML = html;
      if (seq !== goSeq) {
        /* Chuyen tab nhanh khi fetch dang chay: giu DOM dung san de
           lan bam lai khong fetch lai cung content. */
        if (!cache[path] && !prebuilt[path] && path !== shownView) {
          prebuilt[path] = tpl.content;
        }
        return;
      }
      return activate(path, tpl.content, seq);
    }).catch(function () {
      if (seq !== goSeq) return;
      pendingView = null;
      hideLoading();
      window.location.assign(path);
    });
  }

  /* A124: truoc khi chuyen tab, kiem manifest (throttle 15s o
     sw-register). Version doi thi sw-register ep tai lai 1 lan,
     khong gan DOM/content cu cua phien truoc deploy. Kiem loi/
     mat mang thi di tiep nhu cu (offline van dung long cache). */
  function go(path, push) {
    if (VIEWS.indexOf(path) === -1 || path === shownView ||
        !window.MarubatsuManifestRecheck) {
      goInternal(path, push);
      return;
    }
    var seq = ++goSeq;
    pendingView = path;
    showLoading();
    window.MarubatsuManifestRecheck(false).then(function (changed) {
      if (changed) return; /* dang tai lai ban moi */
      if (seq !== goSeq) return;
      pendingView = null;
      hideLoading();
      goInternal(path, push);
    }).catch(function () {
      if (seq !== goSeq) return;
      pendingView = null;
      hideLoading();
      goInternal(path, push);
    });
  }

  /* Mobile bam Chatbot ma chatbot.js chua chay (tai loi, cache lech
     ban cu, tab mo tu truoc deploy): handler capture cua chatbot.js
     khong chan duoc, shell ma go('/chatbot') thi content mount rong
     -> trang trang khong modal (Chu tich bao 13:43 14/12). Guard:
     khong chuyen view, tai lai chatbot.js (cache-bust retry) roi mo
     modal; tai lai van loi thi dieu huong day du /chatbot lay ban
     HTML/asset tuoi, deep link tu mo modal. */
  var chatbotRetryLoading = false;
  function openChatbotMobileGuard() {
    if (window.MarubatsuChatbot &&
        typeof window.MarubatsuChatbot.openMobileModal === 'function') {
      if (window.MarubatsuChatbot.isOpen &&
          window.MarubatsuChatbot.isOpen()) {
        window.MarubatsuChatbot.requestCloseChat();
      } else {
        window.MarubatsuChatbot.openMobileModal(true);
      }
      return;
    }
    if (chatbotRetryLoading) return;
    var tag = document.querySelector('script[src*="chatbot"]');
    var src = tag && tag.getAttribute('src');
    if (!src) {
      window.location.assign('/chatbot');
      return;
    }
    chatbotRetryLoading = true;
    var retry = document.createElement('script');
    retry.src = src + (src.indexOf('?') === -1 ? '?' : '&') +
      'retry=' + Date.now();
    retry.onload = function () {
      chatbotRetryLoading = false;
      if (window.MarubatsuChatbot &&
          typeof window.MarubatsuChatbot.openMobileModal === 'function') {
        window.MarubatsuChatbot.openMobileModal(true);
      } else {
        window.location.assign('/chatbot');
      }
    };
    retry.onerror = function () {
      chatbotRetryLoading = false;
      window.location.assign('/chatbot');
    };
    document.body.appendChild(retry);
  }

  document.addEventListener('click', function (e) {
    if (e.defaultPrevented || !plainClick(e)) return;
    var target = e.target && e.target.closest
      ? e.target.closest('a[href]') : null;
    var path = isTabLink(target);
    if (!path) return;
    e.preventDefault();
    if (path === '/chatbot' &&
        !(window.matchMedia &&
          window.matchMedia('(min-width: 768px)').matches)) {
      openChatbotMobileGuard();
      return;
    }
    go(path, true);
  });

  ['mouseover', 'touchstart'].forEach(function (ev) {
    document.addEventListener(ev, function (e) {
      var target = e.target && e.target.closest
        ? e.target.closest('a[href]') : null;
      var path = isTabLink(target);
      if (path === '/ranking' || path === '/lookup') prefetchView(path);
    }, { passive: true });
  });

  window.addEventListener('popstate', function () {
    var path = normalize(window.location.pathname);
    if (VIEWS.indexOf(path) !== -1 && path !== shownView) go(path, false);
  });

  /* A127: cuon trang tung view luu sessionStorage de reload/quay lai
   * van dung vi tri (trong phien shell da co scrollY bo nho). Khong
   * khoi phuc khi co hash neo. */
  var SCROLL_KEY = 'marubatsu-ui-scroll-v1:';
  var scrollSaveTimer = null;
  function saveScroll() {
    try {
      sessionStorage.setItem(SCROLL_KEY + shownView,
        String(window.scrollY || 0));
    } catch (e) {}
  }
  window.addEventListener('scroll', function () {
    if (scrollSaveTimer) return;
    scrollSaveTimer = setTimeout(function () {
      scrollSaveTimer = null; saveScroll();
    }, 250);
  }, { passive: true });
  window.addEventListener('pagehide', saveScroll);
  if (!window.location.hash) {
    try {
      var savedScroll = parseInt(
        sessionStorage.getItem(SCROLL_KEY + current), 10);
      if (savedScroll > 0) {
        scrollY[current] = savedScroll;
        window.addEventListener('load', function () {
          setTimeout(function () {
            if (shownView === current) window.scrollTo(0, savedScroll);
          }, 350);
        });
      }
    } catch (e) {}
  }

  syncNav(current);
  setTitle(current);
  schedulePrefetch();
  window.__marubatsuShell = {
    go: go,
    currentView: function () { return shownView; }
  };
})();
