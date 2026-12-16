/* Huong dan nhap mon 6 buoc (Chu tich duyet 15/12/2026, vi tri B).
   Chi hien thi + nho da xem/bo qua tren may; khong API/DB/tien do. */
(function () {
  "use strict";
  /* Tab-shell bo qua script ngoai da nap; neu script chay lai (doi hash)
     thi chi refresh, khong tao overlay/listener trung. */
  if (window.MarubatsuBeginnerGuide) { window.MarubatsuBeginnerGuide.refresh(); return; }
  var KEY = "marubatsu-beginner-guide-v1";
  var STEPS = [
    { title: "Ba loại chữ", html: "<p>Cùng từ <b>trường học</b> có thể viết ba cách:</p><ul><li><span lang=\"ja\" class=\"bg-jp\">がっこう</span> <b>Hiragana</b> — chữ phiên âm mềm, dùng cho từ gốc Nhật và ngữ pháp.</li><li><span lang=\"ja\" class=\"bg-jp\">ガッコウ</span> <b>Katakana</b> — chữ phiên âm cứng, thường dùng cho từ nước ngoài và tên riêng.</li><li><span lang=\"ja\" class=\"bg-jp\">学校</span> <b>Kanji</b> — mỗi chữ có nghĩa: <span lang=\"ja\">学</span> là học, <span lang=\"ja\">校</span> là trường.</li></ul>" },
    { title: "Chữ gạch vàng bấm được", html: "<p><span lang=\"ja\" class=\"bg-jp\">学校</span> gồm <span lang=\"ja\" class=\"bg-jp\">学</span> “học” và <span lang=\"ja\" class=\"bg-jp\">校</span> “trường”. Mỗi chữ kanji có nghĩa riêng, nên bạn bấm từng chữ để xem nghĩa, cách đọc và thứ tự nét.</p><p><span lang=\"ja\" class=\"bg-jp\">がっこう</span> chỉ ghi lại âm đọc. Từng chữ kana không có nghĩa riêng nên không bấm riêng; muốn xem nghĩa cả từ, bạn lật thẻ.</p>" },
    { title: "Lật thẻ để xem đáp án", html: "<p>Mặt trước là cách viết, ví dụ <span lang=\"ja\" class=\"bg-jp\">学校</span>. Chạm vào thẻ để lật xem cách đọc <span lang=\"ja\">がっこう</span>, romaji <b>gakkou</b> và nghĩa <b>trường học</b>.</p><p>Nút Nghe đọc từ cho bạn nghe, nút Sao chép chép cách viết hoặc cách đọc.</p>" },
    { title: "Chấm mức nhớ của bạn", html: "<ul><li><span class=\"bg-dot bg-known\"></span><b>Đã thuộc</b> — nhớ chắc.</li><li><span class=\"bg-dot bg-half\"></span><b>Thuộc 50-50</b> — nhớ mang máng.</li><li><span class=\"bg-dot bg-unknown\"></span><b>Chưa thuộc</b> — chưa nhớ.</li><li><span class=\"bg-dot bg-forgotten\"></span><b>Quên</b> — từng thuộc nhưng giờ quên.</li></ul><p>Chấm màu ở góc trái thẻ cho biết trạng thái; chi tiết nằm ở thẻ trên.</p>" },
    { title: "“Đến hạn” là gì?", html: "<p>“Đến hạn” là ngày Marubatsu hẹn bạn ôn lại một từ, đúng lúc trí nhớ bắt đầu phai nhưng chưa quên hẳn.</p><p>Mới học thì nhiều từ đến hạn là bình thường. Bạn không cần xử lý hết trong một lần. Dòng “Cách xếp lịch ôn” dưới thẻ chi tiết giải thích thêm.</p>" },
    { title: "Luyện viết từng chữ", html: "<p>Dưới thẻ học là lưới ô để viết tay từng chữ. Bạn có thể viết theo thứ tự nét hoặc viết tự do; cài đặt nằm ở mục Cài đặt của thẻ trên.</p><p>Luyện viết không bắt buộc, nhưng viết tay giúp nhớ mặt chữ lâu hơn. Sẵn sàng rồi, bắt đầu học nhé!</p>" }
  ];
  function lsGet(k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { window.localStorage.setItem(k, v); } catch (e) {} }
  function seen() { return !!lsGet(KEY); }
  function markSeen() { lsSet(KEY, new Date().toISOString()); refreshFirstCard(); }
  function hasProgress() {
    try {
      var g = JSON.parse(lsGet("marubatsu-grade-cache-v1") || "null");
      if (g && typeof g === "object" && Object.keys(g).length) return true;
      var s = JSON.parse(lsGet("marubatsu-study-state-v1") || "null");
      var cp = (s && s.checkpoint) || {};
      return !!((s && (s.lesson_id || s.current_lesson_id)) || cp.lesson_id ||
        ((s && s.selected_lesson_ids) || cp.selected_lesson_ids || []).length);
    } catch (e) { return false; }
  }
  var style = document.createElement("style");
  style.textContent = [
    ".bg-open-link{display:inline-flex;align-items:center;min-height:44px;margin-top:6px;font-size:14px;font-weight:600;color:var(--brand,#2F4B7C);text-decoration:underline;text-underline-offset:3px;background:none;border:0;cursor:pointer;padding:6px 2px}",
    ".dark .bg-open-link{color:#8AA6D6}",
    "#beginnerFirstCard{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;border:1px solid #EDEDED;border-radius:16px;background:#EEF2F8;padding:10px 14px;margin-bottom:12px}",
    /* display:flex/inline-flex o tren thang [hidden]{display:none} cua
       app.css (ID/class > attribute) nen phai khoa lai: hidden la an that,
       margin-top lay tu space-y cua main (16px mobile/20px tu 768px). */
    "#beginnerFirstCard[hidden],.bg-open-link[hidden]{display:none}",
    ".dark #beginnerFirstCard{background:#26344D;border-color:#262626}",
    "#beginnerFirstCard p{flex:1 1 180px;font-size:14px;line-height:1.5;margin:0}",
    "#beginnerFirstCard button{min-height:44px;border-radius:10px;padding:8px 14px;font-size:14px;font-weight:600;cursor:pointer}",
    "#beginnerFirstOpen{background:#2F4B7C;color:#fff;border:0}",
    "#beginnerFirstSkip{background:transparent;border:1px solid #D1D5DB;color:inherit}",
    ".dark #beginnerFirstSkip{border-color:#3A3A3A}",
    "#beginnerGuideOverlay{position:fixed;inset:0;z-index:96;background:rgba(15,23,42,.55);display:flex;align-items:flex-end;justify-content:center}",
    "#beginnerGuideOverlay[hidden]{display:none}",
    "#beginnerGuideDialog{background:#fff;color:#1A1A1A;width:100%;max-height:88dvh;overflow:auto;border-radius:20px 20px 0 0;padding:20px 20px calc(16px + env(safe-area-inset-bottom))}",
    ".dark #beginnerGuideDialog{background:#1C1C1E;color:#F5F5F5}",
    "@media(min-width:768px){#beginnerGuideOverlay{align-items:center;padding:24px}#beginnerGuideDialog{width:min(560px,100%);border-radius:20px;max-height:86dvh}}",
    ".bg-head{display:flex;align-items:flex-start;gap:12px}.bg-head div{flex:1}",
    "#beginnerGuideStepLabel{font-size:12.5px;font-weight:700;color:#15803D;margin:0}.dark #beginnerGuideStepLabel{color:#4ADE80}",
    "#beginnerGuideTitle{font-size:20px;font-weight:800;margin:2px 0 0}",
    "#beginnerGuideClose{width:44px;height:44px;flex:none;border:0;border-radius:999px;background:transparent;color:inherit;font-size:18px;cursor:pointer}",
    "#beginnerGuideBody{font-size:15px;line-height:1.65;margin-top:12px}",
    "#beginnerGuideBody p{margin:0 0 10px}#beginnerGuideBody ul{margin:0 0 10px;padding-left:20px}#beginnerGuideBody li{margin:6px 0}",
    ".bg-jp{font-family:'Klee One','Noto Sans JP',sans-serif;font-weight:600;font-size:1.15em}",
    ".bg-dot{display:inline-block;width:10px;height:10px;border-radius:999px;margin-right:8px;vertical-align:baseline}",
    ".bg-known{background:#16A34A}.bg-half{background:#EAB308}.bg-unknown{background:#C93A1D}.bg-forgotten{background:#9333EA}",
    "#beginnerGuideDots{display:flex;gap:6px;margin-top:14px}",
    "#beginnerGuideDots i{width:8px;height:8px;border-radius:999px;background:#D1D5DB}",
    "#beginnerGuideDots i.on{background:#2F4B7C}.dark #beginnerGuideDots i.on{background:#8AA6D6}",
    ".bg-btns{display:flex;align-items:center;gap:8px;margin-top:16px}",
    ".bg-btns button{min-height:44px;border-radius:10px;padding:8px 16px;font-size:14px;font-weight:600;cursor:pointer}",
    "#beginnerGuideSkip{background:none;border:0;color:#6B7280}.dark #beginnerGuideSkip{color:#9CA3AF}",
    "#beginnerGuideBack{background:transparent;border:1px solid #D1D5DB;color:inherit}.dark #beginnerGuideBack{border-color:#3A3A3A}",
    "#beginnerGuideBack:disabled{opacity:.35}",
    "#beginnerGuideNext{background:#2F4B7C;color:#fff;border:0;margin-left:auto}",
    "#beginnerGuideOverlay button:focus-visible,#beginnerFirstCard button:focus-visible,.bg-open-link:focus-visible{outline:3px solid #7FA3D8;outline-offset:2px}",
    "@media (prefers-reduced-motion: reduce){#beginnerGuideOverlay *{animation:none !important;transition:none !important}}"
  ].join("\n");
  document.head.appendChild(style);

  var overlay = document.createElement("div");
  overlay.id = "beginnerGuideOverlay"; overlay.hidden = true;
  overlay.innerHTML = "<section id=\"beginnerGuideDialog\" role=\"dialog\" aria-modal=\"true\" aria-labelledby=\"beginnerGuideTitle\" aria-describedby=\"beginnerGuideStepLabel beginnerGuideBody\">" +
    "<div class=\"bg-head\"><div><p id=\"beginnerGuideStepLabel\">Bước 1/6</p><h2 id=\"beginnerGuideTitle\"></h2></div>" +
    "<button type=\"button\" id=\"beginnerGuideClose\" aria-label=\"Đóng hướng dẫn nhập môn\">✕</button></div>" +
    "<div id=\"beginnerGuideBody\"></div><div id=\"beginnerGuideDots\" aria-hidden=\"true\"></div>" +
    "<p id=\"beginnerGuideLive\" role=\"status\" aria-live=\"polite\" style=\"position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)\"></p>" +
    "<div class=\"bg-btns\"><button type=\"button\" id=\"beginnerGuideSkip\">Bỏ qua</button>" +
    "<button type=\"button\" id=\"beginnerGuideBack\">Quay lại</button>" +
    "<button type=\"button\" id=\"beginnerGuideNext\">Tiếp theo</button></div></section>";
  document.body.appendChild(overlay);
  var step = 0, returnFocus = null, prevOverflow = "";
  function $(id) { return document.getElementById(id); }
  function render() {
    var s = STEPS[step];
    $("beginnerGuideStepLabel").textContent = "Bước " + (step + 1) + "/6";
    $("beginnerGuideTitle").textContent = s.title;
    $("beginnerGuideBody").innerHTML = s.html;
    $("beginnerGuideBack").disabled = step === 0;
    $("beginnerGuideNext").textContent = step === STEPS.length - 1 ? "Bắt đầu học" : "Tiếp theo";
    var dots = $("beginnerGuideDots"); dots.innerHTML = "";
    STEPS.forEach(function (_, i) { var d = document.createElement("i"); if (i === step) d.className = "on"; dots.appendChild(d); });
    $("beginnerGuideLive").textContent = "Bước " + (step + 1) + "/6: " + s.title;
  }
  function openGuide(from) {
    returnFocus = from || document.activeElement;
    step = 0; render(); overlay.hidden = false;
    prevOverflow = document.body.style.overflow; document.body.style.overflow = "hidden";
    $("beginnerGuideNext").focus();
  }
  function closeGuide(mark) {
    overlay.hidden = true; document.body.style.overflow = prevOverflow;
    if (mark) markSeen();
    if (returnFocus && document.contains(returnFocus)) returnFocus.focus();
  }
  $("beginnerGuideNext").addEventListener("click", function () {
    if (step < STEPS.length - 1) { step++; render(); $("beginnerGuideNext").focus(); }
    else closeGuide(true);
  });
  $("beginnerGuideBack").addEventListener("click", function () {
    if (step > 0) { step--; render(); if (step === 0) $("beginnerGuideNext").focus(); }
  });
  $("beginnerGuideSkip").addEventListener("click", function () { closeGuide(true); });
  $("beginnerGuideClose").addEventListener("click", function () { closeGuide(true); });
  overlay.addEventListener("click", function (e) { if (e.target === overlay) closeGuide(true); });
  /* WCAG 2.1.2: nghe o document — focus roi ra BODY (bam vung trong
   * card) thi Escape van dong duoc, Tab keo vao lai dialog. */
  document.addEventListener("keydown", function (e) {
    if (overlay.hidden) return;
    if (e.key === "Escape") { e.preventDefault(); closeGuide(true); return; }
    if (e.key !== "Tab") return;
    var btns = Array.prototype.filter.call(overlay.querySelectorAll("button:not(:disabled)"), function (b) { return b.offsetParent !== null; });
    if (!btns.length) return;
    var first = btns[0], last = btns[btns.length - 1];
    if (e.shiftKey && (document.activeElement === first || !overlay.contains(document.activeElement))) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && (document.activeElement === last || !overlay.contains(document.activeElement))) { e.preventDefault(); first.focus(); }
  });
  function refreshFirstCard() {
    var card = $("beginnerFirstCard");
    if (card) card.hidden = seen() || hasProgress();
    var home = $("beginnerHomeOpen");
    if (home) home.hidden = hasProgress();
  }
  /* Delegation tren document: tab-shell thay #content va bo qua script
     ngoai da nap, nen nut trong fragment moi (Bo qua/Xem huong dan/Xem
     lai) khong co listener gan truc tiep. Nghe click o document thi nut
     nao xuat hien sau cung bam duoc, khong gan trung. */
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var openBtn = t.closest("[data-beginner-guide-open]");
    if (openBtn) { openGuide(openBtn); return; }
    if (t.closest("#beginnerFirstSkip")) {
      markSeen();
      var info = $("topInfoBtn"); if (info) info.focus();
    }
  });
  /* Chuyen tab xong fragment moi gan vao: tinh lai hien/an theo seen/
     tien do (script khong chay lai do tab-shell bo qua src da nap). */
  window.addEventListener("marubatsu:view-shown", refreshFirstCard);
  refreshFirstCard();
  window.MarubatsuBeginnerGuide = { open: openGuide, seen: seen, refresh: refreshFirstCard };
})();
