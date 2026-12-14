/* Modal dong bo dung chung toan trang (buoc 6, Chu tich 11/12):
 * - auth.js nap file nay tren moi trang, phoi window.MarubatsuSyncModal
 *   {check, syncNow, isOpen, isSyncing}; chi document TOP mo modal
 *   (iframe tab-shell khong mo trung), chong mo trung bang pending.
 * - Chinh sach may tin cay (Chu tich 12/12 18:03): may chua tin cay
 *   LUON hien modal khi tien do local chua gan tai khoan; chi tu dong
 *   bo (khong modal) khi nguoi dung da chon "Day la may cua toi" cho
 *   DUNG tai khoan do (marubatsu-trusted-device-v1:<uid>). Local state
 *   gan account id (owner user:<uid>) sau lan chon dau; tai khoan khac
 *   khong tu gop. Sua database/catalog (catalog-updated) KHONG kich
 *   hoat modal. Dang xuat may chung (chua tin cay) xoa cache tai khoan
 *   (auth.js); may tin cay giu cache gan dung tai khoan.
 * - 3 lua chon: Dong bo (1 POST /sync/push mode=merge progress+states,
 *   KHONG custom_words), Khong dong bo (thay cache local bang /sync/full
 *   da tai, khong push), Dang xuat (auth logout hien co, khong push,
 *   khong ghi flag, giu du lieu local khach).
 * - Loi merge: giu modal + du lieu, thu lai duoc.
 * - syncNow() (profile dropdown): can chon thi mo modal; khong can thi
 *   day tien do ro rang kem toast. Trang Hoc goi syncNow({skipCheck:true})
 *   sau check() de khong fetch full lai; chan cham/sync khi modal mo qua
 *   isOpen() + su kien marubatsu:sync-modal-resolved.
 * Du lieu doc/ghi thang localStorage dung chung (grade/state cache) nen
 * moi tab cung mot nguon; trang Hoc lang nghe su kien de nap lai cache. */
(function () {
  "use strict";
  if (window.MarubatsuSyncModal && window.MarubatsuSyncModal.__real) return;

  var STATE_CACHE_KEY = "marubatsu-study-state-v1";
  var GRADE_CACHE_KEY = "marubatsu-grade-cache-v1";
  var GRADE_CACHE_OWNER_KEY = "marubatsu-grade-cache-owner-v1"; // "guest" | "user:<id>"; vang = cache cu nhu guest
  var SYNC_CHOICE_KEY_PREFIX = "marubatsu-sync-choice-v1:";
  var TRUSTED_DEVICE_KEY_PREFIX = "marubatsu-trusted-device-v1:";
  /* Dau "da xac dinh can chon, chua chon": check() sau (chuyen tab/tai
   * lai) hien modal ngay khong fetch /sync/full lai — endpoint nay bi
   * gioi han 10 lan/phut/user, fetch moi tab de cham 429 roi modal
   * khong hien (live FAIL 11/12 18:05). Xoa khi chon Dong bo/Khong
   * dong bo; Dang xuat giu dau de dang nhap lai hien ngay. */
  var SYNC_PENDING_KEY_PREFIX = "marubatsu-sync-pending-v1:";
  var STUDY_SCOPE = "study";
  var LAST_SYNC_KEY = "marubatsu-last-sync-at"; // auth.js doc de hien dropdown
  /* Moc updated_at cua study state da sync thanh cong, theo tai khoan
   * (push chi thay doi 13/12): state khong moi hon moc nay thi khong
   * gui lai trong sync thuong. Merge lan dau van gui du. */
  var STATE_PUSHED_KEY_PREFIX = "marubatsu-state-pushed-at-v1:";

  var els = null;          // {overlay, btnSync, btnSkip, btnLogout, busy, error, toast}
  var pending = null;      // {uid, full, resolve} khi modal dang mo
  var checkPromise = null; // check() dang chay (chong mo trung)
  var syncInFlight = false;
  /* auth.js tu check() khi mo trang, Study check() lai ngay sau do.
   * Giu ket qua thanh cong 30s theo dung uid + fingerprint du lieu
   * local de lan hai dung lai full, khong tai /sync/full trung. Du
   * lieu local/flag/pending doi hoac syncNow thu cong (force) thi
   * kiem tuoi lai; loi khong memo de con duong thu lai. */
  var CHECK_MEMO_MS = 30000;
  var lastCheckMemo = null; // {uid, fingerprint, at, result}

  function lsGet(k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { window.localStorage.setItem(k, v); } catch (e) {} }
  function readJson(k, fallback) {
    try { var v = JSON.parse(lsGet(k) || "null"); return (v && typeof v === "object") ? v : fallback; }
    catch (e) { return fallback; }
  }
  function readGradeCache() { return readJson(GRADE_CACHE_KEY, {}); }
  function readStudyState() { return readJson(STATE_CACHE_KEY, null); }
  function writeCaches(gradeCache, studyState, uid) {
    lsSet(GRADE_CACHE_KEY, JSON.stringify(gradeCache || {}));
    lsSet(STATE_CACHE_KEY, JSON.stringify(studyState || null));
    if (uid) lsSet(GRADE_CACHE_OWNER_KEY, "user:" + uid);
  }
  function cacheOwner() { return lsGet(GRADE_CACHE_OWNER_KEY) || null; }
  function ownerMismatch(uid) {
    var owner = cacheOwner();
    return !!(owner && owner.indexOf("user:") === 0 && owner !== "user:" + uid);
  }
  function checkFingerprint(uid) {
    return [
      uid || "",
      lsGet(GRADE_CACHE_KEY) || "",
      lsGet(STATE_CACHE_KEY) || "",
      lsGet(GRADE_CACHE_OWNER_KEY) || "",
      uid ? (lsGet(SYNC_CHOICE_KEY_PREFIX + uid) || "") : "",
      uid ? (lsGet(SYNC_PENDING_KEY_PREFIX + uid) || "") : ""
    ].join("\n");
  }
  function emit(name, detail) {
    try {
      var ev;
      if (typeof window.CustomEvent === "function") ev = new window.CustomEvent(name, { detail: detail || {} });
      else { ev = document.createEvent("Event"); ev.initEvent(name, false, false); ev.detail = detail || {}; }
      window.dispatchEvent(ev);
    } catch (e) {}
  }
  /* Moi duong dong bo THANH CONG (tu dong nen/may tin cay/modal/thu
   * cong) deu ghi moc + phat su kien de dropdown profile cap nhat ngay,
   * khong can reload (Chu tich 09:25 13/12). */
  function markLastSync() {
    var at = Date.now();
    lsSet(LAST_SYNC_KEY, String(at));
    emit("marubatsu:last-sync", { at: at });
  }
  function apiBase() {
    return window.location && window.location.port === "3000"
      ? window.location.protocol + "//" + window.location.hostname + ":8000" : "";
  }
  function authedApi(path, opts) {
    if (window.MarubatsuAuth && window.MarubatsuAuth.api) return window.MarubatsuAuth.api(path, opts || {});
    var method = (opts && opts.method) || "GET";
    return fetch(apiBase() + path, {
      method: method, headers: { "Content-Type": "application/json" },
      body: (opts && opts.body) ? JSON.stringify(opts.body) : undefined
    }).then(function (res) {
      if (res.status === 204) return null;
      return res.json().catch(function () { return {}; }).then(function (data) {
        if (!res.ok) { var err = new Error("API " + res.status); err.status = res.status; err.data = data; throw err; }
        return data;
      });
    });
  }
  function currentUser() {
    if (!window.MarubatsuAuth || !window.MarubatsuAuth.currentUser) return Promise.resolve(null);
    return window.MarubatsuAuth.currentUser().catch(function () { return null; });
  }
  function withTimeout(promise, ms) {
    return Promise.race([promise, new Promise(function (_, reject) {
      setTimeout(function () { reject(new Error("timeout " + ms + "ms")); }, ms);
    })]);
  }
  function normalizeDeckFilter(value, legacyMode) {
    if (["default", "due", "unknown", "unlearned"].indexOf(value) >= 0) return value;
    if (value === "all") return legacyMode === "random" ? "all" : "default";
    return "default";
  }
  function deckModeForFilter(filter) { return filter === "all" ? "random" : "sequential"; }
  function normalizeStateRow(row) {
    if (!row) return null;
    var cp = row.checkpoint || {};
    var queueEmpty = row.queue_empty === true || cp.queue_empty === true;
    var deckFilter = normalizeDeckFilter(row.deck_filter || cp.deck_filter || cp.filter || row.filter,
      row.deck_mode || cp.deck_mode || cp.mode || row.mode);
    return {
      course_id: row.current_course_id || cp.course_id || row.course_id || null,
      lesson_id: row.current_lesson_id || cp.lesson_id || row.lesson_id || null,
      word_id: row.current_word_id || cp.word_id || row.word_id || null,
      word_index: (typeof cp.word_index === "number") ? cp.word_index
        : (typeof row.word_index === "number" ? row.word_index : 0),
      deck_order: Array.isArray(cp.deck_order) ? cp.deck_order
        : (Array.isArray(row.deck_order) ? row.deck_order : null),
      selected_lesson_ids: queueEmpty ? [] : ((Array.isArray(row.selected_lesson_ids) && row.selected_lesson_ids.length)
        ? row.selected_lesson_ids.filter(function (id) { return !!id; })
        : (Array.isArray(cp.selected_lesson_ids) ? cp.selected_lesson_ids.filter(function (id) { return !!id; }) : [])),
      deck_mode: deckModeForFilter(deckFilter),
      deck_filter: deckFilter,
      queue_empty: queueEmpty,
      study_tour_seen_at: row.study_tour_seen_at || cp.study_tour_seen_at || null,
      minimal_mode: row.minimal_mode === true || cp.minimal_mode === true,
      write_mode: row.write_mode || "guide",
      updated_at: row.updated_at || null
    };
  }
  function mergeServerProgress(gradeCache, serverProgress) {
    (serverProgress || []).forEach(function (row) {
      var key = row.custom_word_id ? ("c:" + row.custom_word_id) : (row.word_id ? ("w:" + row.word_id) : null);
      if (!key) return;
      var local = gradeCache[key];
      if (!local || (row.last_marked_at && (!local.last_marked_at || row.last_marked_at > local.last_marked_at))) {
        gradeCache[key] = {
          word_id: row.word_id || null, custom_word_id: row.custom_word_id || null,
          mastery_level: row.mastery_level, last_marked_at: row.last_marked_at,
          reps: row.reps, difficulty: row.difficulty, stability: row.stability,
          ever_known: row.ever_known, grade: undefined, pushed: true
        };
      }
    });
    return gradeCache;
  }
  function applyFullToLocal(full, keepLocalStateIfMissing, uid) {
    /* Cache tu tao dung chung Study/Lookup: co full thi ghi lai de
     * cac lan vao trang sau doc local, khong tai full/custom lai. */
    if (Array.isArray(full.custom_words)) {
      lsSet("marubatsu-custom-cache-v1", JSON.stringify({
        owner: uid ? "user:" + uid : (cacheOwner() || ""),
        custom_words: full.custom_words, savedAt: new Date().toISOString()
      }));
    }
    var gradeCache = mergeServerProgress({}, full.progress);
    var studyState = readStudyState();
    var srv = (full.study_states || []).filter(function (s) { return s.scope_key === STUDY_SCOPE; })[0];
    if (srv) studyState = normalizeStateRow(srv);
    else if (!keepLocalStateIfMissing) studyState = null;
    writeCaches(gradeCache, studyState, uid);
  }
  function getFlag(uid) {
    if (!uid) return null;
    var v = readJson(SYNC_CHOICE_KEY_PREFIX + uid, null);
    return (v && typeof v === "object") ? v : null;
  }
  function isTrustedDevice(uid) {
    if (!uid) return false;
    var v = readJson(TRUSTED_DEVICE_KEY_PREFIX + uid, null);
    return !!(v && v.trusted === true);
  }
  function setTrustedDevice(uid, trusted) {
    if (!uid) return;
    if (trusted) lsSet(TRUSTED_DEVICE_KEY_PREFIX + uid,
      JSON.stringify({ trusted: true, at: new Date().toISOString() }));
    else { try { window.localStorage.removeItem(TRUSTED_DEVICE_KEY_PREFIX + uid); } catch (e) {} }
  }
  function localAttachedTo(uid) { return cacheOwner() === "user:" + uid; }
  function setFlag(uid, choice) {
    if (!uid) return;
    lsSet(SYNC_CHOICE_KEY_PREFIX + uid, JSON.stringify({ choice: choice, at: new Date().toISOString() }));
  }
  function hasPendingMark(uid) { return !!uid && !!lsGet(SYNC_PENDING_KEY_PREFIX + uid); }
  function setPendingMark(uid) { if (uid) lsSet(SYNC_PENDING_KEY_PREFIX + uid, new Date().toISOString()); }
  function clearPendingMark(uid) {
    if (!uid) return;
    try { window.localStorage.removeItem(SYNC_PENDING_KEY_PREFIX + uid); } catch (e) {}
  }
  function statePushedAt(uid) {
    if (!uid) return null;
    var v = lsGet(STATE_PUSHED_KEY_PREFIX + uid);
    return (v && !isNaN(Date.parse(v))) ? v : null;
  }
  function markStatePushed(uid, updatedAt) {
    if (!uid || !updatedAt || isNaN(Date.parse(updatedAt))) return;
    var cur = statePushedAt(uid);
    if (!cur || Date.parse(updatedAt) > Date.parse(cur)) {
      lsSet(STATE_PUSHED_KEY_PREFIX + uid, updatedAt);
    }
  }
  function hasLocalUserData(gradeCache, studyState) {
    return Object.keys(gradeCache).length > 0 || !!studyState;
  }
  function hasNewLocalDataSince(flag, gradeCache) {
    if (!flag || !flag.at) return true;
    var at = Date.parse(flag.at) || 0, newest = 0;
    Object.keys(gradeCache).forEach(function (k) {
      var t = Date.parse((gradeCache[k] && gradeCache[k].last_marked_at) || 0) || 0;
      if (t > newest) newest = t;
    });
    if (newest > at) return true;
    // Dong pushed=false nhung cham truoc luc chon da nam trong lan chon do
    // (merge loi thi flag khong ghi) -> khong hoi lai chi vi co pushed=false.
    return false;
  }
  function findUnsyncedVsFull(full, gradeCache) {
    var dbProgress = {};
    (full.progress || []).forEach(function (row) {
      var key = row.custom_word_id ? ("c:" + row.custom_word_id) : (row.word_id ? ("w:" + row.word_id) : null);
      if (key) dbProgress[key] = row;
    });
    return Object.keys(gradeCache).some(function (k) {
      var e = gradeCache[k];
      if (!e) return false;
      if (e.pushed === false) return true;
      var db = dbProgress[k];
      if (!db) return true;
      return (Date.parse(e.last_marked_at || 0) || 0) > (Date.parse(db.last_marked_at || 0) || 0);
    });
  }
  function progressPushItem(e, nowIso) {
    if (!e) return null;
    if (["known", "half", "unknown", "forgotten"].indexOf(e.mastery_level) < 0) return null;
    var item = {
      word_id: e.custom_word_id ? null : (e.word_id || null),
      custom_word_id: e.custom_word_id || null,
      mastery_level: e.mastery_level,
      last_marked_at: (e.last_marked_at && !isNaN(Date.parse(e.last_marked_at))) ? e.last_marked_at : nowIso,
      reps: (typeof e.reps === "number" && e.reps >= 0) ? e.reps : 0,
      difficulty: (typeof e.difficulty === "number" && e.difficulty >= 0 && e.difficulty <= 10) ? e.difficulty : null,
      stability: (typeof e.stability === "number" && e.stability >= 0) ? e.stability : null,
      ever_known: !!e.ever_known,
      grade: e.grade || null,
      client_event_id: e.client_event_id || null
    };
    if (!item.word_id && !item.custom_word_id) return null;
    return item;
  }
  function statesPushItems(studyState, nowIso) {
    if (!studyState) return [];
    var deckFilter = normalizeDeckFilter(studyState.deck_filter || studyState.filter, studyState.deck_mode || studyState.mode);
    var deckMode = deckModeForFilter(deckFilter);
    return [{
      scope_key: STUDY_SCOPE,
      current_word_id: studyState.word_id || null,
      current_course_id: studyState.course_id || null,
      current_lesson_id: studyState.lesson_id || null,
      selected_lesson_ids: Array.isArray(studyState.selected_lesson_ids) ? studyState.selected_lesson_ids : [],
      deck_mode: deckMode,
      deck_filter: deckFilter,
      minimal_mode: studyState.minimal_mode === true,
      checkpoint: { course_id: studyState.course_id, lesson_id: studyState.lesson_id, word_id: studyState.word_id, word_index: studyState.word_index, deck_order: studyState.deck_order || null, selected_lesson_ids: Array.isArray(studyState.selected_lesson_ids) ? studyState.selected_lesson_ids : [], deck_mode: deckMode, mode: deckMode, deck_filter: deckFilter, filter: deckFilter, study_tour_seen_at: studyState.study_tour_seen_at || null, guide_seen: !!studyState.study_tour_seen_at, minimal_mode: studyState.minimal_mode === true, queue_empty: studyState.queue_empty === true },
      write_mode: studyState.write_mode || "guide",
      sound_on: (typeof studyState.sound_on === "boolean") ? studyState.sound_on : undefined,
      sound_volume: undefined,
      updated_at: (studyState.updated_at && !isNaN(Date.parse(studyState.updated_at))) ? studyState.updated_at : nowIso
    }];
  }
  /* Push chi thay doi (Chu tich duyet 13/12): sync thuong (nut/timer)
   * chi gui dong pushed=false + state moi hon moc da sync; khong co
   * gi moi thi body rong -> pushNow khong goi request. Merge lan dau
   * dang nhap (modal/may tin cay) van gui TOAN BO de gop dung luat
   * theo truong va thay cache bang ban server. */
  function buildPushBody(mode, gradeCache, studyState, uid) {
    var nowIso = new Date().toISOString(), progress = [], sent = [];
    var mergeAll = mode === "merge";
    Object.keys(gradeCache).forEach(function (k) {
      if (!mergeAll && gradeCache[k].pushed !== false) return;
      var item = progressPushItem(gradeCache[k], nowIso);
      if (!item) return;
      progress.push(item);
      sent.push({ key: k, last_marked_at: item.last_marked_at, wasUnpushed: gradeCache[k].pushed === false });
    });
    var states = [];
    if (studyState) {
      var pushedAt = statePushedAt(uid);
      var stateTs = Date.parse(studyState.updated_at || 0) || 0;
      if (mergeAll || !pushedAt || stateTs > Date.parse(pushedAt)) {
        states = statesPushItems(studyState, nowIso);
      }
    }
    var body = { progress: progress, states: states };
    if (mode) body.mode = mode;
    return { body: body, sent: sent,
      sentStateUpdatedAt: states.length ? states[0].updated_at : null };
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  function buildModal() {
    if (els) return els;
    var overlay = el("div", "hidden fixed inset-0 z-[100] flex items-center justify-center p-4");
    overlay.id = "syncModal";
    overlay.style.position = "fixed"; overlay.style.top = "0"; overlay.style.left = "0";
    overlay.style.right = "0"; overlay.style.bottom = "0"; overlay.style.zIndex = "100";
    overlay.style.alignItems = "center"; overlay.style.justifyContent = "center";
    overlay.style.padding = "16px"; overlay.style.boxSizing = "border-box";
    overlay.setAttribute("role", "dialog"); overlay.setAttribute("aria-modal", "true");
    var backdrop = el("div", "absolute inset-0 bg-black/50");
    backdrop.id = "syncModalBackdrop";
    var card = el("div", "relative w-full max-w-lg rounded-2xl bg-white dark:bg-[#1C1C1E] border border-[#EDEDED] dark:border-[#262626] shadow-xl p-5 md:p-6");
    card.id = "syncModalCard";
    card.style.position = "relative"; card.style.width = "100%"; card.style.maxWidth = "512px";
    card.style.margin = "auto"; card.style.maxHeight = "calc(100vh - 32px)";
    card.style.overflowY = "auto"; card.style.boxSizing = "border-box";
    var q = el("p", "text-[17px] md:text-lg font-bold text-[#111827] dark:text-white",
      "Bạn có muốn đồng bộ tiến độ học trên máy này vào tài khoản không?");
    q.id = "syncModalQuestion";
    var list = el("div", "mt-4 flex flex-col gap-3");
    function choiceBtn(id, cls, label, descId, desc) {
      var b = el("button", cls); b.id = id; b.setAttribute("type", "button");
      var l = el("span", "block text-[15px] font-bold text-[#111827] dark:text-white", label);
      var d = el("span", "block mt-1 text-sm text-[#374151] dark:text-[#D1D5DB]", desc);
      d.id = descId;
      b.appendChild(l); b.appendChild(d);
      return b;
    }
    var btnSync = choiceBtn("syncModalChoiceSync",
      "w-full text-left rounded-xl border-2 border-brand dark:border-brand-bright bg-brand-soft/40 dark:bg-[#2A3448]/40 px-4 py-3 hover:brightness-105",
      "Đồng bộ", "syncModalChoiceSyncDesc",
      "Dữ liệu trên máy và trên tài khoản sẽ được gộp lại với nhau. Với mỗi từ, lần chấm mới nhất sẽ quyết định trạng thái thuộc hay chưa thuộc, và dấu đã từng thuộc luôn được giữ. Vị trí học mới nhất được giữ lại, từ tự tạo đã có trên tài khoản vẫn còn nguyên.");
    var btnSkip = choiceBtn("syncModalChoiceSkip",
      "w-full text-left rounded-xl border border-[#D1D5DB] dark:border-[#3A3A3A] px-4 py-3 hover:bg-[#F1F3F5] dark:hover:bg-[#262626]",
      "Không đồng bộ", "syncModalChoiceSkipDesc",
      "Coi như máy này chưa có gì — tiến độ học trên tài khoản sẽ được tải về thay cho tiến độ trên trình duyệt này. Tiến độ học trên máy này sẽ mất.");
    var btnLogout = choiceBtn("syncModalChoiceLogout",
      "w-full text-left rounded-xl border border-[#D1D5DB] dark:border-[#3A3A3A] px-4 py-3 hover:bg-[#F1F3F5] dark:hover:bg-[#262626]",
      "Đăng xuất", "syncModalChoiceLogoutDesc",
      "Đăng xuất khỏi tài khoản trên máy này. Tiến độ học trên máy vẫn được giữ nguyên như lúc chưa đăng nhập.");
    var trustLabel = el("label", "mt-4 flex items-start gap-2 text-sm text-[#374151] dark:text-[#D1D5DB]");
    var trustBox = document.createElement("input");
    trustBox.id = "syncModalTrustDevice"; trustBox.setAttribute("type", "checkbox");
    trustBox.className = "mt-0.5";
    var trustText = el("span", null,
      "Đây là máy của tôi — lần sau tự đồng bộ cho tài khoản này, không hỏi lại. Không chọn nếu là máy chung.");
    trustLabel.appendChild(trustBox); trustLabel.appendChild(trustText);
    var busy = el("p", "hidden mt-3 text-sm text-[#6B7280] dark:text-[#9CA3AF]", "Đang đồng bộ…");
    busy.id = "syncModalBusy";
    var err = el("p", "hidden mt-3 text-sm text-red-600 dark:text-red-400");
    err.id = "syncModalError";
    list.appendChild(btnSync); list.appendChild(btnSkip); list.appendChild(btnLogout);
    card.appendChild(q); card.appendChild(list); card.appendChild(trustLabel); card.appendChild(busy); card.appendChild(err);
    overlay.appendChild(backdrop); overlay.appendChild(card);
    document.body.appendChild(overlay);
    var toast = el("div", "hidden fixed bottom-5 left-1/2 -translate-x-1/2 z-[101] rounded-full bg-[#111827] dark:bg-white text-white dark:text-[#111827] text-sm font-semibold px-4 py-2 shadow-lg");
    toast.id = "syncToast";
    toast.style.position = "fixed"; toast.style.zIndex = "101";
    document.body.appendChild(toast);
    btnSync.addEventListener("click", function () { chooseMerge(); });
    btnSkip.addEventListener("click", function () { chooseSkip(); });
    btnLogout.addEventListener("click", function () { chooseLogout(); });
    els = { overlay: overlay, card: card, question: q, btnSync: btnSync, btnSkip: btnSkip,
      btnLogout: btnLogout, trustBox: trustBox, busy: busy, error: err, toast: toast };
    return els;
  }
  function isOpen() {
    return !!pending && !!els && !els.overlay.classList.contains("hidden");
  }
  function showToast(text) {
    var m = buildModal();
    m.toast.textContent = text;
    m.toast.classList.remove("hidden");
    setTimeout(function () { m.toast.classList.add("hidden"); }, 5000);
  }
  function setBusy(busy, text) {
    var m = els; if (!m) return;
    m.btnSync.disabled = !!busy; m.btnSkip.disabled = !!busy; m.btnLogout.disabled = !!busy;
    if (busy) {
      if (text) m.busy.textContent = text;
      m.busy.classList.remove("hidden");
      m.error.classList.add("hidden"); m.error.textContent = "";
    } else m.busy.classList.add("hidden");
  }
  function closeModal() {
    if (!els) return;
    els.overlay.classList.add("hidden");
    els.overlay.style.display = "none";
    setBusy(false);
  }
  function resolvePending(choice, full) {
    var p = pending; pending = null;
    closeModal();
    emit("marubatsu:sync-modal-resolved", { choice: choice, full: full || null });
    if (p) p.resolve({ shown: true, choice: choice, full: full || null });
  }
  function chooseMerge() {
    var p = pending; if (!p) return;
    if (syncInFlight) {
      var m = buildModal();
      m.error.textContent = "Đang đồng bộ nền, vui lòng đợi rồi thử lại.";
      m.error.classList.remove("hidden");
      return;
    }
    syncInFlight = true;
    setBusy(true, "Đang đồng bộ…");
    var built = buildPushBody("merge", readGradeCache(), readStudyState(), p.uid);
    authedApi("/sync/push", { method: "POST", body: built.body, syncVersionCheck: true }).then(function (merged) {
      if (!merged) throw new Error("empty merge response");
      applyFullToLocal(merged, true, p.uid);
      markStatePushed(p.uid, built.sentStateUpdatedAt);
      if (els && els.trustBox) setTrustedDevice(p.uid, !!els.trustBox.checked);
      setFlag(p.uid, "synced");
      clearPendingMark(p.uid);
      markLastSync();
      syncInFlight = false;
      showToast("Đã đồng bộ tiến độ trên máy vào tài khoản");
      resolvePending("synced", merged);
    }).catch(function (err) {
      console.warn("[sync-modal] modal dong bo that bai (giu modal de thu lai):", err);
      syncInFlight = false;
      setBusy(false);
      els.error.textContent = "Đồng bộ thất bại, vui lòng thử lại. Dữ liệu trên máy vẫn còn.";
      els.error.classList.remove("hidden");
    });
  }
  function chooseSkip() {
    var p = pending; if (!p) return;
    if (p.full) {
      applyFullToLocal(p.full, false, p.uid);
      if (els && els.trustBox) setTrustedDevice(p.uid, !!els.trustBox.checked);
      setFlag(p.uid, "skipped");
      clearPendingMark(p.uid);
      resolvePending("skipped", p.full);
      return;
    }
    /* Modal hien tu dau pending (khong fetch full luc check): chi khi
     * nguoi dung chon Khong dong bo moi tai full de thay cache local.
     * Loi thi giu modal + du lieu de thu lai. */
    if (syncInFlight) return;
    syncInFlight = true;
    setBusy(true, "Đang tải dữ liệu trên tài khoản…");
    withTimeout(authedApi("/sync/full"), 10000).then(function (full) {
      if (!full) throw new Error("empty full response");
      syncInFlight = false;
      applyFullToLocal(full, false, p.uid);
      if (els && els.trustBox) setTrustedDevice(p.uid, !!els.trustBox.checked);
      setFlag(p.uid, "skipped");
      clearPendingMark(p.uid);
      resolvePending("skipped", full);
    }).catch(function (err) {
      console.warn("[sync-modal] tai full khi Khong dong bo that bai (giu modal):", err);
      syncInFlight = false;
      setBusy(false);
      els.error.textContent = "Chưa tải được dữ liệu trên tài khoản, vui lòng thử lại. Dữ liệu trên máy vẫn còn.";
      els.error.classList.remove("hidden");
    });
  }
  function chooseLogout() {
    var p = pending; if (!p) return;
    setBusy(true, "Đang đăng xuất…");
    var done = function () {
      // Cap nhat avatar/menu ngay (khong cho tai lai trang moi het trang thai dang nhap).
      try {
        if (window.MarubatsuAuth && typeof window.MarubatsuAuth.updateAuthArea === "function") {
          window.MarubatsuAuth.updateAuthArea();
        }
      } catch (e) {}
      resolvePending("logout", null);
    };
    if (window.MarubatsuAuth && window.MarubatsuAuth.logout) {
      window.MarubatsuAuth.logout().then(done).catch(done);
    } else done();
  }
  function showModal(uid, full) {
    var m = buildModal();
    m.error.classList.add("hidden"); m.error.textContent = "";
    m.busy.classList.add("hidden");
    m.btnSync.disabled = false; m.btnSkip.disabled = false; m.btnLogout.disabled = false;
    if (m.trustBox) m.trustBox.checked = isTrustedDevice(uid);
    m.overlay.classList.remove("hidden");
    m.overlay.style.display = "flex";
    return new Promise(function (resolve) { pending = { uid: uid, full: full, resolve: resolve }; });
  }

  function check(opts) {
    opts = opts || {};
    if (window !== window.top) return Promise.resolve({ shown: false, reason: "iframe" });
    if (pending) return new Promise(function (resolve) {
      var prev = pending.resolve;
      pending.resolve = function (r) { prev(r); resolve(r); };
    });
    if (checkPromise) return checkPromise;
    var checkUid = null;
    checkPromise = currentUser().then(function (user) {
      if (!user) return { shown: false, reason: "guest" };
      var uid = user.id || user.user_id || user.email || null;
      checkUid = uid;
      if (!uid) return { shown: false, reason: "no-uid" };
      if (!opts.force && lastCheckMemo && lastCheckMemo.uid === uid &&
          Date.now() - lastCheckMemo.at < CHECK_MEMO_MS &&
          lastCheckMemo.fingerprint === checkFingerprint(uid)) {
        return lastCheckMemo.result;
      }
      if (ownerMismatch(uid)) {
        /* Cache cua tai khoan truoc tren may chung: khong hoi/khong day
         * vao tai khoan nay, thay bang du lieu server cua tai khoan nay. */
        return withTimeout(authedApi("/sync/full"), 10000).then(function (full) {
          if (full) applyFullToLocal(full, false, uid);
          return { shown: false, reason: "owner-mismatch", full: full || null };
        }).catch(function () { return { shown: false, reason: "error", fullFailed: true }; });
      }
      var gradeCache = readGradeCache(), studyState = readStudyState();
      if (!hasLocalUserData(gradeCache, studyState)) { clearPendingMark(uid); lsSet(GRADE_CACHE_OWNER_KEY, "user:" + uid); return { shown: false, reason: "empty" }; }
      if (!localAttachedTo(uid) && isTrustedDevice(uid)) {
        /* May cua toi + dung tai khoan: tu gop tien do local chua gan,
         * khong modal. Loi thi giu du lieu, lan check sau thu lai. */
        if (syncInFlight) return { shown: false, reason: "syncing" };
        syncInFlight = true;
        var builtTrusted = buildPushBody("merge", gradeCache, studyState, uid);
        return authedApi("/sync/push", { method: "POST", body: builtTrusted.body, syncVersionCheck: true }).then(function (merged) {
          syncInFlight = false;
          if (merged) applyFullToLocal(merged, true, uid);
          markStatePushed(uid, builtTrusted.sentStateUpdatedAt);
          setFlag(uid, "synced"); clearPendingMark(uid);
          markLastSync();
          return { shown: false, reason: "trusted-auto-sync", full: merged || null };
        }).catch(function (err) {
          syncInFlight = false;
          console.warn("[sync-modal] tu dong bo may tin cay that bai:", err);
          return { shown: false, reason: "error", fullFailed: true };
        });
      }
      /* Da gan dung tai khoan: tien do local la hang doi cua tai khoan
       * do, cham tiep sau lan chon truoc la binh thuong — KHONG tai
       * /sync/full de doi chieu moi lan mo trang (Chu tich bao 09:39
       * 14/12: flag.at khong cap nhat sau khi cham/sync thuong nen
       * hasNewLocalDataSince luon dung, full tai lai mai). Dong chua
       * day (pushed=false) da biet o local; push chi thay doi o nut
       * Dong bo/timer 5 phut, pull catalog theo version/delta o
       * MarubatsuCache. Modal chi cho local CHUA gan tai khoan. */
      if (localAttachedTo(uid)) { clearPendingMark(uid); return { shown: false, reason: "already-attached" }; }
      /* May chua tin cay + local chua gan tai khoan: LUON modal, ke ca
       * da chon lan truoc/da trung DB — chi chon trong modal (gan owner)
       * hoac danh dau may tin cay moi het hoi. */
      /* Da xac dinh can chon o lan check truoc va chua chon: hien modal
       * ngay, KHONG fetch /sync/full lai (rate-limit 10/phut). Khong
       * dong bo se tu tai full luc chon; Dong bo khong can full. */
      if (hasPendingMark(uid)) return showModal(uid, null);
      return withTimeout(authedApi("/sync/full"), 10000).then(function (full) {
        if (!full) return { shown: false, reason: "no-full" };
        if (localAttachedTo(uid) && !findUnsyncedVsFull(full, readGradeCache())) { clearPendingMark(uid); return { shown: false, reason: "already-synced", full: full }; }
        setPendingMark(uid);
        return showModal(uid, full);
      }).catch(function (err) {
        console.warn("[sync-modal] kiem tra modal that bai (bo qua modal):", err);
        return { shown: false, reason: "error", fullFailed: true };
      });
    }).catch(function () { return { shown: false, reason: "error", fullFailed: true }; })
      .then(function (r) {
        checkPromise = null;
        if (checkUid && r && !r.shown && !r.fullFailed &&
            r.reason !== "error" && r.reason !== "no-full") {
          lastCheckMemo = {
            uid: checkUid,
            fingerprint: checkFingerprint(checkUid),
            at: Date.now(),
            result: r
          };
        }
        return r;
      });
    return checkPromise;
  }

  /* Nhom luoi kanji/foundations chi cap nhat tren duong sync (nut
   * Dong bo/timer 5 phut): kiem /sync/version, version nhom lech moi
   * tai lai dung nhom do. Chay nen, loi giu cache cu, khong chan sync
   * tien do. Guest khong qua day (sync can dang nhap) — ban cache van
   * dung duoc, cap nhat khi checkVersion cua Kho chay. */
  function refreshLazyCatalog() {
    try {
      var c = window.MarubatsuCache;
      if (c && c.refreshLazyGroups) c.refreshLazyGroups().catch(function () {});
    } catch (e) {}
  }

  function pushNow(opts) {
    if (isOpen()) {
      showToast("Đang chờ bạn chọn đồng bộ tiến độ trên máy này.");
      return Promise.resolve({ pushed: 0, skipped422: 0, loggedIn: true, skipped: true, modal: true });
    }
    if (syncInFlight) {
      if (opts.notify !== false) showToast("Đang đồng bộ nền…");
      return Promise.resolve({ pushed: 0, skipped422: 0, loggedIn: true, skipped: true });
    }
    syncInFlight = true;
    return currentUser().then(function (user) {
      if (!user) return { pushed: 0, skipped422: 0, loggedIn: false };
      var uid = user.id || user.user_id || user.email || null;
      if (uid && ownerMismatch(uid)) {
        return authedApi("/sync/full").then(function (full) {
          if (full) applyFullToLocal(full, false, uid);
          return { pushed: 0, skipped422: 0, loggedIn: true, skipped: true, ownerMismatch: true };
        });
      }
      var gradeCache = readGradeCache(), studyState = readStudyState();
      if (uid && !localAttachedTo(uid) && hasLocalUserData(gradeCache, studyState)
          && !isTrustedDevice(uid)) {
        /* Chua gan tai khoan + may chua tin cay: khong tu day (ke ca
         * syncNow skipCheck sau cham); phai qua modal chon truoc. */
        return { pushed: 0, skipped422: 0, loggedIn: true, skipped: true, modal: true, reason: "untrusted-unattached" };
      }
      var built = buildPushBody(null, gradeCache, studyState, uid);
      if (!built.body.progress.length && !built.body.states.length) {
        markLastSync();
        refreshLazyCatalog();
        if (opts.notify) showToast("Đã đồng bộ");
        return { pushed: 0, skipped422: 0, loggedIn: true };
      }
      return authedApi("/sync/push?slim=1", { method: "POST", body: built.body, syncVersionCheck: true }).then(function (full) {
        if (full) {
          mergeServerProgress(gradeCache, full.progress);
          var srv = (full.study_states || []).filter(function (s) { return s.scope_key === STUDY_SCOPE; })[0];
          if (srv) {
            var t = normalizeStateRow(srv);
            var lTs = Date.parse((studyState && studyState.updated_at) || 0) || 0;
            var sTs = Date.parse(t.updated_at || 0) || 0;
            if (sTs >= lTs) studyState = t;
          }
          built.sent.forEach(function (s) {
            var cur = gradeCache[s.key];
            if (cur && cur.last_marked_at === s.last_marked_at) cur.pushed = true;
          });
          writeCaches(gradeCache, studyState, uid);
        }
        markStatePushed(uid, built.sentStateUpdatedAt);
        if (studyState) markStatePushed(uid, studyState.updated_at);
        var pushedN = built.sent.filter(function (s) { return s.wasUnpushed; }).length;
        if (uid) setFlag(uid, "synced");
        markLastSync();
        refreshLazyCatalog();
        if (opts.notify) showToast("Đã đồng bộ");
        emit("marubatsu:sync-now-done", { pushed: pushedN });
        return { pushed: pushedN, skipped422: 0, loggedIn: true };
      }).catch(function (err) {
        console.warn("[sync-modal] Sync /sync/push that bai (giu cache):", err);
        if (!opts.quiet) showToast("Chưa đồng bộ được tiến độ, sẽ thử lại sau.");
        emit("marubatsu:sync-now-done", { pushed: 0, error: true });
        return { pushed: 0, skipped422: (err && err.status === 422) ? 1 : 0, loggedIn: true };
      });
    }).then(function (res) { syncInFlight = false; return res; })
      .catch(function () { syncInFlight = false; return { pushed: 0, skipped422: 0, loggedIn: false }; });
  }
  function syncNow(opts) {
    opts = opts || {};
    if (opts.skipCheck) return pushNow(opts);
    return check({ force: true }).then(function (r) {
      if (r && r.fullFailed) {
        // Chua xac dinh duoc co can chon dong bo hay khong (/sync/full loi):
        // KHONG push truoc khi nguoi dung chon; thu lai sau (tab/tai lai/profile).
        if (opts.notify) showToast("Chưa kiểm tra được dữ liệu trên tài khoản, sẽ thử lại sau.");
        return { pushed: 0, skipped422: 0, loggedIn: true, skipped: true, fullFailed: true };
      }
      if (r && r.shown) {
        return { pushed: 0, skipped422: 0, loggedIn: true, skipped: true, modal: true, choice: r.choice };
      }
      return pushNow(opts);
    });
  }

  /* Tu dong bo lai khi co mang (Chu tich 09:32 13/12): push loi mang
   * giu pushed=false; su kien online kich hoat push lai ngay, khong cho
   * trigger sau (cham tiep/bam Dong bo/tai lai). CHI ca dung chu
   * (cache gan dung tai khoan) hoac may tin cay dung tai khoan; khach,
   * pending cho chon, may chua tin cay + local chua gan, cache tai
   * khoan khac: tuyet doi khong tu push (pushNow cung chan lai cac ca
   * nay, guard o day tranh ca fetch /sync/full thay cache). */
  function hasUnpushed() {
    var gradeCache = readGradeCache();
    return Object.keys(gradeCache).some(function (k) {
      return gradeCache[k] && gradeCache[k].pushed === false;
    });
  }
  var onlineRetryTimer = null;
  function retryOnOnline() {
    if (window !== window.top) return;
    if (onlineRetryTimer) clearTimeout(onlineRetryTimer);
    onlineRetryTimer = setTimeout(function () {
      onlineRetryTimer = null;
      if (pending || isOpen() || syncInFlight || !hasUnpushed()) return;
      currentUser().then(function (user) {
        if (!user) return;
        var uid = user.id || user.user_id || user.email || null;
        if (!uid || ownerMismatch(uid) || hasPendingMark(uid)) return;
        if (!localAttachedTo(uid) && !isTrustedDevice(uid)) return;
        if (pending || isOpen() || syncInFlight || !hasUnpushed()) return;
        syncNow({ skipCheck: true, notify: false, quiet: true });
      }).catch(function () {});
    }, 300);
  }
  /* Chot 13/12: co mang lai khong tu sync; chi nut Dong bo / 5 phut. */

  window.MarubatsuSyncModal = {
    __real: true,
    check: check,
    syncNow: syncNow,
    isOpen: isOpen,
    isSyncing: function () { return syncInFlight; },
    isTrustedDevice: isTrustedDevice,
    setTrustedDevice: setTrustedDevice
  };
})();
