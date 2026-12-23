/* Modal Kanji dung chung mot ban (Chu tich 10:37 13/12/2026):
 * bam chu kanji o the hoc tu vung va bam chu o trang Kanji cung mo
 * MOT modal (#kanjiModal, partial src/partials/kanji-modal.html) +
 * MOT module nay. Khac nhau duy nhat la ngu canh truyen vao
 * (context/siblings), khong fork giao dien/logic.
 *
 * Du lieu: nghia/Han-Viet/On/Kun tu GET /catalog/kanji (bang kanji,
 * khong kem stroke_data); net viet tu GET /catalog/characters/{ch}
 * (bang written_characters) khi chua co. Dataset kanji tai mot lan,
 * cache theo chu trong phien; chu khong co trong dataset = khong co
 * du lieu -> the hoc khong dung div bam duoc cho chu do, du lieu bo
 * sung sau tu co (khong sua code the).
 *
 * API:
 *   MarubatsuKanjiModal.ensureLoaded() -> Promise<dataset san sang>
 *   MarubatsuKanjiModal.has(char) -> bool (chi dung sau ensureLoaded)
 *   MarubatsuKanjiModal.get(char) -> item chuan hoa | null
 *   MarubatsuKanjiModal.open(char, {context, siblings, data, returnFocusTo})
 *   MarubatsuKanjiModal.close()
 */
(function () {
  "use strict";
  if (window.MarubatsuKanjiModal) return;

  var API_BASE = window.location.port === "3000"
    ? "http://" + window.location.hostname + ":8000"
    : "";

  var dataset = null;        // Map char -> item chuan hoa
  var datasetPromise = null;
  var strokeCache = {};      // char -> [path...] | null
  var strokeLoading = {};    // char -> true khi dang tai net
  var strokeExpanded = false;
  var current = null;        // {char, context, siblings, returnFocusTo}
  var currentItem = null;
  var bound = false;
  var previousOverflow = null;
  var previousHtmlOverflow = null;
  var backdropPress = null; // A124: vuot tren backdrop khong dong modal

  function normalizeReading(v) {
    if (!v) return "";
    if (Array.isArray(v)) return v.filter(Boolean).join(" · ");
    return String(v).replace(/[,;]\s*/g, " · ").trim();
  }
  /* Chuan hoa mot cho: item /catalog/kanji (character/on_reading/...)
   * va item danh sach trang Kanji (kanji/onyomi/hanviet/...) ve cung
   * mot dang. Thieu truong de rong, hien "—" khi render, khong bia. */
  function normalize(item) {
    if (!item) return null;
    var ch = item.character || item.kanji || "";
    if (!ch) return null;
    var paths = null;
    if (item.stroke_data && Array.isArray(item.stroke_data.p)) paths = item.stroke_data.p;
    else if (Array.isArray(item.strokePaths)) paths = item.strokePaths;
    var strokes = parseInt(item.stroke_count, 10);
    if (isNaN(strokes) || strokes <= 0) strokes = parseInt(item.strokes, 10);
    if (isNaN(strokes) || strokes <= 0) strokes = paths ? paths.length : 0;
    return {
      character: ch,
      hanViet: (item.han_viet && item.han_viet !== "None") ? item.han_viet : (item.hanviet || ""),
      hanVietMeaning: item.han_viet_meaning || item.hanVietMeaning || "",
      meaning: item.meaning || "",
      on: normalizeReading(item.on_reading || item.onyomi),
      kun: normalizeReading(item.kun_reading || item.kunyomi),
      strokes: strokes || 0,
      strokePaths: paths
    };
  }

  function ensureLoaded() {
    if (dataset) return Promise.resolve(dataset);
    if (datasetPromise) return datasetPromise;
    var collected = [];
    function fetchPage(offset) {
      return fetch(API_BASE + "/catalog/kanji?limit=1000&offset=" + offset,
                   { cache: "no-cache" })
        .then(function (r) {
          if (!r.ok) throw new Error("HTTP " + r.status);
          var total = parseInt(r.headers.get("X-Total-Count"), 10);
          return r.json().then(function (data) {
            var items = Array.isArray(data) ? data : (data && data.items) || [];
            collected = collected.concat(items);
            if (items.length && !isNaN(total) && collected.length < total) {
              return fetchPage(collected.length);
            }
            return collected;
          });
        });
    }
    datasetPromise = fetchPage(0).then(function (items) {
      dataset = {};
      items.forEach(function (item) {
        var n = normalize(item);
        if (n) dataset[n.character] = n;
      });
      return dataset;
    }).catch(function () {
      /* Loi mang: dataset rong, the hoc giu chu thuong (khong div
       * bam), lan sau ensureLoaded thu lai. */
      datasetPromise = null;
      return {};
    });
    return datasetPromise;
  }

  function has(ch) { return !!(dataset && dataset[ch]); }
  function get(ch) { return (dataset && dataset[ch]) || null; }

  function el(id) { return document.getElementById(id); }

  function setRow(id, label, value, jpValue) {
    var row = el(id);
    if (!row) return;
    row.textContent = "";
    row.dataset.copyValue = value || "";
    var lab = document.createElement("span");
    lab.className = "text-gray-400 dark:text-gray-500";
    lab.textContent = label + ": ";
    row.appendChild(lab);
    if (jpValue) {
      var val = document.createElement("span");
      val.className = "font-jp";
      val.textContent = value || "—";
      row.appendChild(val);
    } else {
      row.appendChild(document.createTextNode(value || "—"));
    }
  }

  var copyToastTimer = null;
  function showKanjiCopyToast() {
    var toast = el("kanjiCopyToast");
    if (!toast) return;
    if (window.MarubatsuNotify) {
      window.MarubatsuNotify.show(toast);
      window.MarubatsuNotify.enhance(toast, {
        pill: true, label: "đã sao chép",
        onDismiss: function () {
          clearTimeout(copyToastTimer);
          if (window.MarubatsuNotify) window.MarubatsuNotify.cancelAutoHide(toast);
          toast.classList.add("hidden");
        }
      });
    } else {
      toast.classList.remove("hidden");
    }
    clearTimeout(copyToastTimer);
    if (window.MarubatsuNotify && window.MarubatsuNotify.autoHide) {
      window.MarubatsuNotify.autoHide(toast, 1400, function () {
        toast.classList.add("hidden");
      });
    } else {
      copyToastTimer = setTimeout(function () { toast.classList.add("hidden"); }, 1400);
    }
  }
  function copyKanjiField(btn) {
    var target = el(btn.dataset.kanjiCopyTarget);
    var text = target ? String(target.dataset.copyValue || target.textContent || "").trim() : "";
    if (!text || text === "—") return;
    function fallback() {
      var ta = document.createElement("textarea");
      ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      try { if (document.execCommand("copy")) showKanjiCopyToast(); } catch (err) {}
      ta.remove();
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(showKanjiCopyToast).catch(fallback);
    } else fallback();
  }
  function syncCopyButtons() {
    document.querySelectorAll(".kanji-copy-btn").forEach(function (btn) {
      var target = el(btn.dataset.kanjiCopyTarget);
      var text = target ? String(target.dataset.copyValue || "").trim() : "";
      btn.disabled = !text;
      btn.style.opacity = text ? "" : ".35";
    });
  }

  function setStrokeExpanded(expanded) {
    strokeExpanded = !!expanded;
    var toggle = el("kanjiStrokeToggle"), panel = el("kanjiStrokePanel"),
        label = el("kanjiStrokeToggleLabel"), chevron = el("kanjiStrokeChevron");
    if (toggle) toggle.setAttribute("aria-expanded", strokeExpanded ? "true" : "false");
    if (panel) panel.classList.toggle("hidden", !strokeExpanded);
    if (label) label.textContent = strokeExpanded ? "Thu gọn" : "Mở rộng";
    if (chevron) chevron.style.transform = strokeExpanded ? "rotate(180deg)" : "";
  }

  function drawStrokes(ch, paths) {
    var holder = el("kanjiStrokeSvg"), note = el("kanjiStrokeNote");
    if (!holder) return;
    if (!paths || !paths.length) {
      holder.innerHTML = "";
      if (note) note.textContent = "Chưa có dữ liệu thứ tự nét.";
      return;
    }
    var svg = '<svg viewBox="0 0 109 109" class="w-full h-full" role="img" aria-label="Thứ tự nét ' + ch + '" focusable="false">';
    paths.forEach(function (dAttr, i) {
      svg += '<path d="' + dAttr + '" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" opacity="' + (0.35 + 0.65 * (i + 1) / paths.length) + '"/>';
    });
    svg += "</svg>";
    holder.innerHTML = svg;
    if (note) note.textContent = paths.length + " nét · nét đậm dần theo thứ tự viết";
  }

  /* Mac dinh thu gon moi lan mo modal/chuyen chu de modal gon khi
   * nghia dai; chi tai/ve net khi nguoi dung bam mo rong. */
  function resetStroke(item) {
    currentItem = item;
    setStrokeExpanded(false);
    var box = el("kanjiStrokeBox"), holder = el("kanjiStrokeSvg"),
        note = el("kanjiStrokeNote");
    if (holder) holder.innerHTML = "";
    if (note) note.textContent = "";
    if (!box) return;
    var hasStrokeInfo = !!(item && (item.strokes > 0 ||
      (item.strokePaths && item.strokePaths.length)));
    box.classList.toggle("hidden", !hasStrokeInfo);
  }

  function loadStrokes(item) {
    var ch = item.character;
    if (item.strokePaths && item.strokePaths.length) {
      strokeCache[ch] = item.strokePaths;
      drawStrokes(ch, item.strokePaths);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(strokeCache, ch)) {
      drawStrokes(ch, strokeCache[ch]);
      return;
    }
    var note = el("kanjiStrokeNote");
    if (note) note.textContent = "Đang tải thứ tự nét…";
    if (strokeLoading[ch]) return;
    strokeLoading[ch] = true;
    /* Net qua kho character dung chung cache-first (co cache 0 GET,
       miss moi tai 1 chu roi luu); chua co offline-data thi fetch thang. */
    var cache = window.MarubatsuCache;
    var load = (cache && cache.getCharacter)
      ? cache.getCharacter(ch)
      : fetch(API_BASE + "/catalog/characters/" + encodeURIComponent(ch),
              { cache: "no-cache" })
          .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); });
    load
      .then(function (d) {
        var sd = d && d.stroke_data;
        strokeCache[ch] = (sd && Array.isArray(sd.p) && sd.p.length) ? sd.p : null;
        if (current && current.char === ch) drawStrokes(ch, strokeCache[ch]);
      })
      .catch(function () {
        strokeCache[ch] = null;
        if (current && current.char === ch) drawStrokes(ch, null);
      })
      .then(function () { delete strokeLoading[ch]; });
  }

  function renderSiblings() {
    var wrap = el("kanjiModalSiblings");
    if (!wrap) return;
    wrap.innerHTML = "";
    var sibs = (current && current.siblings) || [];
    if (!sibs.length) { wrap.classList.add("hidden"); return; }
    wrap.classList.remove("hidden");
    sibs.forEach(function (ch) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "kanji-modal-sibling font-jp";
      b.textContent = ch;
      b.setAttribute("aria-label", "Xem chữ " + ch);
      if (ch === current.char) b.setAttribute("aria-current", "true");
      b.style.cssText = "min-width:44px;min-height:44px;padding:6px 10px;border-radius:10px;" +
        "border:1px solid " + (ch === current.char ? "#D97706" : "rgba(128,128,128,.35)") + ";" +
        "font-size:20px;font-weight:600;background:" +
        (ch === current.char ? "rgba(217,119,6,.12)" : "transparent") + ";cursor:pointer";
      b.addEventListener("click", function () {
        open(ch, {
          context: current.context,
          siblings: current.siblings,
          returnFocusTo: current.returnFocusTo,
          focusSiblingAfterOpen: true
        });
      });
      wrap.appendChild(b);
    });
  }

  function fill(item) {
    var charEl = el("kanjiModalChar");
    charEl.textContent = item.character;
    charEl.dataset.copyValue = item.character || "";
    setRow("kanjiModalHanViet", "Hán-Việt", item.hanViet);
    setRow("kanjiModalMeaning", "Nghĩa", item.meaning);
    var hvRow = el("kanjiModalHanVietMeaning");
    var hvWrap = el("kanjiModalHanVietMeaningRow");
    if (hvWrap) hvWrap.classList.toggle("hidden", !item.hanVietMeaning);
    if (hvRow) {
      hvRow.classList.toggle("hidden", !item.hanVietMeaning);
      setRow("kanjiModalHanVietMeaning", "Nghĩa Hán-Việt", item.hanVietMeaning || "");
    }
    setRow("kanjiModalOn", "Âm On", item.on, true);
    setRow("kanjiModalKun", "Âm Kun", item.kun, true);
    var meta = el("kanjiModalMeta");
    if (meta) meta.textContent = item.strokes ? item.strokes + " nét" : "";
    var ctx = el("kanjiModalContext");
    if (ctx) {
      ctx.textContent = (current && current.context) || "";
      ctx.classList.toggle("hidden", !(current && current.context));
    }
    syncCopyButtons();
    renderSiblings();
    resetStroke(item);
  }

  function focusableInKanjiModal() {
    var modal = el("kanjiModal");
    if (!modal) return [];
    return Array.prototype.slice.call(modal.querySelectorAll(
      'button:not([disabled]), [href], input:not([disabled]), ' +
      'select:not([disabled]), textarea:not([disabled]), ' +
      '[tabindex]:not([tabindex="-1"])'
    )).filter(function (node) {
      return !node.hidden && node.offsetParent !== null;
    });
  }

  /* Modal la aria-modal: Tab/Shift+Tab phai vong trong modal, khong
   * thoat ra the hoc/danh sach phia sau (nguoi khiem thi dung ban phim). */
  function trapKanjiModalTab(e) {
    var items = focusableInKanjiModal();
    if (!items.length) { e.preventDefault(); return; }
    var first = items[0], last = items[items.length - 1];
    var active = document.activeElement;
    if (e.shiftKey && (active === first || items.indexOf(active) === -1)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && (active === last || items.indexOf(active) === -1)) {
      e.preventDefault();
      first.focus();
    }
  }

  function focusCurrentSibling() {
    var wrap = el("kanjiModalSiblings");
    if (!wrap) return false;
    var btn = wrap.querySelector('[aria-current="true"]');
    if (!btn) return false;
    btn.focus();
    return true;
  }

  function bindOnce() {
    if (bound) return;
    bound = true;
    var closeBtn = el("kanjiModalClose"), backdrop = el("kanjiModalBackdrop"),
        strokeToggle = el("kanjiStrokeToggle");
    if (closeBtn) closeBtn.addEventListener("click", close);
    document.querySelectorAll(".kanji-copy-btn").forEach(function (btn) {
      btn.addEventListener("click", function () { copyKanjiField(btn); });
    });
    if (backdrop) {
      backdrop.style.touchAction = "none";
      backdrop.addEventListener("touchmove", function (e) {
        if (current) e.preventDefault(); // khoa vuot cuon trang sau modal
      }, { passive: false });
      backdrop.addEventListener("pointerdown", function (e) {
        backdropPress = { x: e.clientX || 0, y: e.clientY || 0 };
      });
      backdrop.addEventListener("click", function (e) {
        /* Vuot tay tren backdrop roi tha: click sau vuot khong duoc
           dong modal (loi mat modal sau khi luot). Chi bam that
           (di chuyen <=10px) moi dong. */
        if (backdropPress) {
          var dx = (e.clientX || 0) - backdropPress.x;
          var dy = (e.clientY || 0) - backdropPress.y;
          backdropPress = null;
          if (dx * dx + dy * dy > 100) return;
        }
        close();
      });
    }
    var modalEl = el("kanjiModal");
    if (modalEl) {
      modalEl.addEventListener("wheel", function (e) {
        if (current && e.target === backdrop) e.preventDefault();
      }, { passive: false });
    }
    if (strokeToggle) strokeToggle.addEventListener("click", function () {
      if (!currentItem) return;
      setStrokeExpanded(!strokeExpanded);
      if (strokeExpanded) loadStrokes(currentItem);
    });
    document.addEventListener("keydown", function (e) {
      if (!current) return;
      if (e.key === "Escape") close();
      else if (e.key === "Tab") trapKanjiModalTab(e);
    });
  }

  function open(ch, opts) {
    opts = opts || {};
    var modal = el("kanjiModal");
    if (!modal || !ch) return Promise.resolve(false);
    bindOnce();
    var wasOpen = !!current;
    var previousReturnFocus = wasOpen ? current.returnFocusTo : null;
    current = {
      char: ch,
      context: opts.context || "",
      siblings: Array.isArray(opts.siblings) ? opts.siblings.slice() : [],
      returnFocusTo: opts.returnFocusTo || previousReturnFocus ||
        document.activeElement || null,
      focusSiblingAfterOpen: !!opts.focusSiblingAfterOpen
    };
    if (!wasOpen) {
      previousOverflow = document.body.style.overflow;
      previousHtmlOverflow = document.documentElement.style.overflow;
    }
    document.body.style.overflow = "hidden";
    document.documentElement.style.overflow = "hidden";
    var item = normalize(opts.data) || get(ch);
    modal.classList.remove("hidden");
    modal.classList.add("flex");
    if (item) {
      fill(item);
      if (!(current.focusSiblingAfterOpen && focusCurrentSibling())) {
        var closeBtn = el("kanjiModalClose");
        if (closeBtn) closeBtn.focus();
      }
      return Promise.resolve(true);
    }
    var closeBtn = el("kanjiModalClose");
    if (closeBtn) closeBtn.focus();
    /* Chua co dataset (vd trang Kanji truyen data san thi khong vao
       day): hien chu ngay, tai dataset roi dien; khong co du lieu
       thi dong lai, khong bia nghia. */
    fill({ character: ch, hanViet: "", hanVietMeaning: "", meaning: "",
           on: "", kun: "", strokes: 0, strokePaths: null });
    return ensureLoaded().then(function () {
      if (!current || current.char !== ch) return false;
      var loaded = get(ch);
      if (!loaded) { close(); return false; }
      fill(loaded);
      if (current.focusSiblingAfterOpen) focusCurrentSibling();
      return true;
    });
  }

  function close() {
    var modal = el("kanjiModal");
    if (modal) {
      modal.classList.add("hidden");
      modal.classList.remove("flex");
    }
    var back = current && current.returnFocusTo;
    current = null;
    currentItem = null;
    if (previousOverflow !== null) {
      document.body.style.overflow = previousOverflow;
      previousOverflow = null;
    }
    if (previousHtmlOverflow !== null) {
      document.documentElement.style.overflow = previousHtmlOverflow;
      previousHtmlOverflow = null;
    }
    backdropPress = null;
    setStrokeExpanded(false);
    if (back && back.focus && document.contains(back)) back.focus();
  }

  window.MarubatsuKanjiModal = {
    ensureLoaded: ensureLoaded,
    has: has,
    get: get,
    open: open,
    close: close
  };
})();
