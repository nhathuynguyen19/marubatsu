/* Marubatsu — danh dau ngon ngu cho doan tieng Nhat trong giao dien
 * tieng Viet (WCAG 3.1.2 Language of Parts), de trinh doc man hinh
 * doi giong doc dung kana/kanji thay vi doc theo tieng Viet.
 *
 * Ra DOM khach 16/12/2026: 152 doan chu Nhat hien hinh, chi 93 co
 * lang="ja", 59 thieu; noi dung dong (the hoc, tra cuu, ngu phap,
 * kanji, kien thuc nen, chatbot) cung chua duoc danh dau. Helper nay
 * boc dung cum kana/kanji trong text node bang <span lang="ja">,
 * ke ca cau tron Viet-Nhat va noi dung them vao sau (MutationObserver).
 * Khong doi text, khong them CSS/layout, khong cham input/textarea/
 * select/code/script/style/svg/aria-hidden/contenteditable va vung
 * da co lang rieng.
 */
(function () {
  'use strict';
  if (window.MarubatsuJapaneseLang) return;

  var JP_RUN = /[\u3040-\u30ff\u3400-\u9fff々〆ヵヶ]+(?:[、。！？：；「」『』（）]+[\u3040-\u30ff\u3400-\u9fff々〆ヵヶ]+)*[、。！？]?/g;
  var SKIP_SELECTOR =
    'script,style,textarea,input,select,option,code,pre,svg';

  function hasOwnLanguage(el) {
    var node = el;
    while (node && node !== document.body &&
           node !== document.documentElement) {
      if (node.getAttribute && node.getAttribute('lang')) return true;
      node = node.parentElement;
    }
    return false;
  }

  function shouldSkip(textNode) {
    var el = textNode.parentElement;
    if (!el) return true;
    if (el.closest(SKIP_SELECTOR)) return true;
    if (el.closest('[aria-hidden="true"]')) return true;
    if (el.isContentEditable) return true;
    /* closest('[lang]') luon gap <html lang="vi">; chi bo qua khi
     * mot phan tu ben trong body da khai bao ngon ngu rieng. */
    if (el.closest('[lang]') !== document.documentElement &&
        hasOwnLanguage(el)) return true;
    return false;
  }

  function wrapTextNode(node) {
    var text = node.nodeValue || '';
    JP_RUN.lastIndex = 0;
    if (!JP_RUN.test(text)) return 0;
    JP_RUN.lastIndex = 0;

    var fragment = document.createDocumentFragment();
    var last = 0;
    var match;
    var wrapped = 0;
    while ((match = JP_RUN.exec(text)) !== null) {
      if (match.index > last) {
        fragment.appendChild(
          document.createTextNode(text.slice(last, match.index)));
      }
      var span = document.createElement('span');
      span.lang = 'ja';
      span.setAttribute('data-mb-japanese-lang', '');
      span.textContent = match[0];
      fragment.appendChild(span);
      last = match.index + match[0].length;
      wrapped++;
      if (!match[0].length) JP_RUN.lastIndex++;
    }
    if (last < text.length) {
      fragment.appendChild(document.createTextNode(text.slice(last)));
    }
    if (wrapped && node.parentNode) {
      node.parentNode.replaceChild(fragment, node);
    }
    return wrapped;
  }

  function scan(root) {
    var scope = root || document.body;
    if (!scope) return 0;
    if (scope.nodeType === 3) {
      return shouldSkip(scope) ? 0 : wrapTextNode(scope);
    }
    if (scope.nodeType !== 1 && scope !== document) return 0;

    var nodes = [];
    var walker = document.createTreeWalker(
      scope === document ? document.body : scope,
      NodeFilter.SHOW_TEXT);
    var node;
    while ((node = walker.nextNode())) {
      if (!shouldSkip(node)) nodes.push(node);
    }
    var wrapped = 0;
    nodes.forEach(function (textNode) {
      if (textNode.isConnected) wrapped += wrapTextNode(textNode);
    });
    return wrapped;
  }

  var dirtyRoots = [];
  var scanQueued = false;
  function queueScan(root) {
    if (root) dirtyRoots.push(root);
    if (scanQueued) return;
    scanQueued = true;
    setTimeout(function () {
      scanQueued = false;
      var roots = dirtyRoots;
      dirtyRoots = [];
      if (!roots.length) {
        scan(document.body);
        return;
      }
      roots.forEach(function (item) {
        if (item && (item.isConnected || item.nodeType === 3)) scan(item);
      });
    }, 0);
  }

  function init() {
    scan(document.body);
    if (!window.MutationObserver || !document.body) return;
    var observer = new MutationObserver(function (mutations) {
      mutations.forEach(function (mutation) {
        if (mutation.type === 'characterData') {
          queueScan(mutation.target);
          return;
        }
        mutation.addedNodes.forEach(function (added) {
          if (added.nodeType === 1 &&
              added.hasAttribute('data-mb-japanese-lang')) return;
          queueScan(added);
        });
      });
    });
    observer.observe(document.body, {
      childList: true,
      subtree: true,
      characterData: true
    });
  }

  window.MarubatsuJapaneseLang = { scan: scan };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
