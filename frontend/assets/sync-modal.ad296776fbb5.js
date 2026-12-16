/* Dong bo tien do dung chung toan trang: banner khong chan + modal
 * 2 buoc (Chu tich duyet mock 13/12 05:56, thay modal chan dot ngot):
 * - auth.js nap file nay tren moi trang, phoi window.MarubatsuSyncModal
 *   {check, syncNow, isOpen, isSyncing, getPending, openChoices,
 *   refreshPendingUI}; chi document TOP hien banner/modal.
 * - Chi hoi khi du lieu local chua ro chu (guest/unattached/may chua
 *   tin cay): banner phia tren tabbar + cham vang avatar + the viec
 *   cho trong dropdown profile; "De sau" chi an banner trong phien.
 *   Xem lua chon mo modal buoc 1 radio Gop/Khong dung (cham chi chon)
 *   -> buoc 2 xac nhan rieng (checkbox may cua toi chi o buoc gop;
 *   loai bo co canh bao do). Khong push truoc xac nhan, loi giu
 *   pending + du lieu.
 * - Du lieu gan chac dung tai khoan (owner user:<uid>) hoac may tin
 *   cay dung tai khoan: tu dong bo nen, khong banner/modal. Cache
 *   tai khoan khac khong tu gop, thay bang /sync/full. Sua database/
 *   catalog (catalog-updated) KHONG kich hoat banner/fetch. Dang
 *   xuat may chung xoa cache tai khoan (auth.js); may tin cay giu.
 * - syncNow() (profile): con pending thi mo modal 2 buoc; khong thi
 *   day tien do kem toast. Trang Hoc goi syncNow({skipCheck:true})
 *   sau check(); chan cham khi modal mo qua isOpen() + su kien
 *   marubatsu:sync-modal-resolved. */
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
  /* Da bam Gop tien do = da xac nhan (Chu tich 21:08 14/12): ghi lua
   * chon nay truoc khi dong modal, dong bo chay ngam; loi/reload/
   * chuyen tab khong hoi lai, tu dong bo tiep/thu lai. Xoa khi sync
   * thanh cong. */
  var SYNC_CONFIRMED_KEY_PREFIX = "marubatsu-sync-confirmed-v1:";
  var STUDY_SCOPE = "study";
  var LAST_SYNC_KEY = "marubatsu-last-sync-at"; // auth.js doc de hien dropdown
  /* Moc updated_at cua study state da sync thanh cong, theo tai khoan
   * (push chi thay doi 13/12): state khong moi hon moc nay thi khong
   * gui lai trong sync thuong. Merge lan dau van gui du. */
  var STATE_PUSHED_KEY_PREFIX = "marubatsu-state-pushed-at-v1:";
  /* Watermark pull hai may (15/12): moc server_now lan pull thanh cong
   * gan nhat theo tai khoan. Chua co -> epoch de heal toan bo
   * progress/state/custom may khac mot lan (may cu truoc ban sua). */
  var PULL_AT_KEY_PREFIX = "marubatsu-progress-pull-at-v1:";
  var PULL_EPOCH = "1970-01-01T00:00:00Z";
  /* Heal cache progress bi cat/rong (16/12): watermark pull chi lay
   * phan moi, muc cu mat local khong quay lai. Slim tra
   * progress_total; local it hon server thi pull epoch mot lan.
   * Fingerprint chong heal lap khi lech dem hop le (custom da xoa). */
  var PROGRESS_HEAL_KEY_PREFIX = "marubatsu-progress-heal-v1:";
  /* Sync bi reload do deploy cat ngang (Chu tich bao 11:06 15/12):
   * bam Dong bo -> ensureFresh thay version moi -> location.reload()
   * TRUOC khi /sync/push gui, sync mat lang le, bo loc Den han con
   * du lieu cu. Ghi marker y dinh dong bo TRUOC request; reload giua
   * chung thi marker con, check() sau reload tu dong bo tiep NGAM,
   * khong toast hien hinh (Chu tich chot 14:29 15/12), chi aria-live
   * an; loi that van toast alert. Xoa khi xong/loi da thong bao. */
  var SYNC_RESUME_KEY_PREFIX = "marubatsu-sync-resume-v1:";
  function markSyncResume(uid) {
    if (uid) lsSet(SYNC_RESUME_KEY_PREFIX + uid, String(Date.now()));
  }
  function clearSyncResume(uid) {
    if (!uid) return;
    try { window.localStorage.removeItem(SYNC_RESUME_KEY_PREFIX + uid); } catch (e) {}
  }
  function getSyncResume(uid) {
    return !!(uid && lsGet(SYNC_RESUME_KEY_PREFIX + uid));
  }

  var els = null;          // {banner, bannerDesc, overlay, card, toast}
  var checkPromise = null; // check() dang chay (chong mo trung)
  var syncInFlight = false;
  /* auth.js tu check() khi mo trang, Study check() lai ngay sau do.
   * Giu ket qua thanh cong 30s theo dung uid + fingerprint du lieu
   * local de lan hai dung lai, khong kiem tra trung (#362). Du lieu
   * local/flag/pending/banner doi hoac syncNow thu cong (force) thi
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
      uid ? (lsGet(SYNC_PENDING_KEY_PREFIX + uid) || "") : "",
      uid ? (lsGet(SYNC_CONFIRMED_KEY_PREFIX + uid) || "") : "",
      uid ? (lsGet(SYNC_RESUME_KEY_PREFIX + uid) || "") : "",
      uid ? (lsGet(TRUSTED_DEVICE_KEY_PREFIX + uid) || "") : "",
      uid ? (ssGet(BANNER_DISMISSED_PREFIX + uid) || "") : ""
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
    var timer = null;
    return Promise.race([promise, new Promise(function (_, reject) {
      timer = setTimeout(function () { reject(new Error("timeout " + ms + "ms")); }, ms);
    })]).then(function (v) { clearTimeout(timer); return v; },
      function (e) { clearTimeout(timer); throw e; });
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
      selected_word_count: typeof cp.selected_word_count === "number" ? cp.selected_word_count
        : (typeof row.selected_word_count === "number" ? row.selected_word_count : null),
      queue_word_count: typeof cp.queue_word_count === "number" ? cp.queue_word_count
        : (typeof row.queue_word_count === "number" ? row.queue_word_count : null),
      resume_word_id: cp.resume_word_id || row.resume_word_id || null,
      resume_at_end: cp.resume_at_end === true || row.resume_at_end === true,
      session_requeue_counts: (cp.session_requeue_counts && typeof cp.session_requeue_counts === "object")
        ? cp.session_requeue_counts
        : ((row.session_requeue_counts && typeof row.session_requeue_counts === "object")
          ? row.session_requeue_counts : null),
      session_review_rounds: (cp.session_review_rounds && typeof cp.session_review_rounds === "object")
        ? cp.session_review_rounds
        : ((row.session_review_rounds && typeof row.session_review_rounds === "object")
          ? row.session_review_rounds : null),
      session_pending_requeue: (cp.session_pending_requeue && typeof cp.session_pending_requeue === "object")
        ? cp.session_pending_requeue
        : ((row.session_pending_requeue && typeof row.session_pending_requeue === "object")
          ? row.session_pending_requeue : null),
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
      if (local && local.pending_rollback) return;
      if (!local || (row.last_marked_at && (!local.last_marked_at || row.last_marked_at > local.last_marked_at))) {
        gradeCache[key] = {
          word_id: row.word_id || null, custom_word_id: row.custom_word_id || null,
          mastery_level: row.mastery_level, last_marked_at: row.last_marked_at,
          reps: row.reps, difficulty: row.difficulty, stability: row.stability,
          ever_known: row.ever_known, grade: undefined, pushed: true,
          /* Giữ grade_transitions local: thay entry làm mất dấu
             vết lật mức, khóa spam luân phiên client reset. */
          grade_transitions: (local && local.grade_transitions) || [],
          rollback_before: (local && local.last_marked_at === row.last_marked_at && ("rollback_before" in local))
            ? local.rollback_before : undefined,
          client_event_id: (local && local.last_marked_at === row.last_marked_at)
            ? (local.client_event_id || null) : null,
          anchor_at: row.last_marked_at,
          graded_at: (local && local.last_marked_at === row.last_marked_at)
            ? (local.graded_at || null) : null
        };
      }
    });
    return gradeCache;
  }
  function applyFullToLocal(full, keepLocalStateIfMissing, uid, keepLocalProgress) {
    /* Cache tu tao dung chung Study/Lookup: co full thi ghi lai de
     * cac lan vao trang sau doc local, khong tai full/custom lai. */
    if (Array.isArray(full.custom_words)) {
      lsSet("marubatsu-custom-cache-v1", JSON.stringify({
        owner: uid ? "user:" + uid : (cacheOwner() || ""),
        custom_words: full.custom_words, savedAt: new Date().toISOString()
      }));
    }
    /* Merge/trusted: giu dong local chua day/bi tu choi (local-first),
       server moi hon thang theo last_marked_at; discard/owner-mismatch
       moi thay toan bo bang ban server. */
    var gradeCache = mergeServerProgress(keepLocalProgress ? readGradeCache() : {}, full.progress);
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
  function getConfirmed(uid) {
    if (!uid) return null;
    var v = readJson(SYNC_CONFIRMED_KEY_PREFIX + uid, null);
    return (v && v.choice === "merge") ? v : null;
  }
  function setConfirmed(uid, trusted) {
    if (!uid) return;
    lsSet(SYNC_CONFIRMED_KEY_PREFIX + uid, JSON.stringify(
      { choice: "merge", trusted: !!trusted, at: new Date().toISOString() }));
  }
  function clearConfirmed(uid) {
    if (!uid) return;
    try { window.localStorage.removeItem(SYNC_CONFIRMED_KEY_PREFIX + uid); } catch (e) {}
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
  function pullSince(uid) {
    if (!uid) return PULL_EPOCH;
    var v = lsGet(PULL_AT_KEY_PREFIX + uid);
    return (v && !isNaN(Date.parse(v))) ? v : PULL_EPOCH;
  }
  function markPullAt(uid, serverNow) {
    if (!uid || !serverNow || isNaN(Date.parse(serverNow))) return;
    lsSet(PULL_AT_KEY_PREFIX + uid, serverNow);
  }
  function progressHealMark(uid) {
    return uid ? lsGet(PROGRESS_HEAL_KEY_PREFIX + uid) : null;
  }
  function markProgressHeal(uid, value) {
    if (uid && value) lsSet(PROGRESS_HEAL_KEY_PREFIX + uid, value);
  }
  /* Ap custom pull: upsert tu may khac tao/sua, bo tu da xoa tren
   * server khoi cache + grade (xoa thang ca grade chua push: tu da
   * xoa khong duoc song lai o lan push sau). Chi ap khi cache custom
   * dung chu hoac chua co chu. */
  function applyCustomPull(full, gradeCache, uid) {
    var deleted = Array.isArray(full.deleted_custom_word_ids)
      ? full.deleted_custom_word_ids : [];
    deleted.forEach(function (id) { delete gradeCache["c:" + id]; });
    if (!Array.isArray(full.custom_words) && !deleted.length) return;
    var cur = readJson("marubatsu-custom-cache-v1", null);
    var owner = cur && cur.owner;
    if (owner && uid && owner !== "user:" + uid) return;
    var byId = {};
    ((cur && cur.custom_words) || []).forEach(function (c) {
      if (c && c.id) byId[c.id] = c;
    });
    deleted.forEach(function (id) { delete byId[id]; });
    (full.custom_words || []).forEach(function (c) {
      if (c && c.id && !c.is_deleted) byId[c.id] = c;
    });
    lsSet("marubatsu-custom-cache-v1", JSON.stringify({
      owner: uid ? "user:" + uid : (owner || ""),
      custom_words: Object.keys(byId).map(function (k) { return byId[k]; }),
      savedAt: new Date().toISOString()
    }));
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
      client_event_id: e.client_event_id || null,
      graded_at: (e.graded_at && !isNaN(Date.parse(e.graded_at))) ? e.graded_at : null,
      source: e.source || null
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
      checkpoint: { course_id: studyState.course_id, lesson_id: studyState.lesson_id, word_id: studyState.word_id, word_index: studyState.word_index, resume_word_id: studyState.resume_word_id || null, resume_at_end: studyState.resume_at_end === true, deck_order: studyState.deck_order || null, selected_lesson_ids: Array.isArray(studyState.selected_lesson_ids) ? studyState.selected_lesson_ids : [], deck_mode: deckMode, mode: deckMode, deck_filter: deckFilter, filter: deckFilter, queue_empty: studyState.queue_empty === true, selected_word_count: typeof studyState.selected_word_count === "number" ? studyState.selected_word_count : null, queue_word_count: typeof studyState.queue_word_count === "number" ? studyState.queue_word_count : null, session_requeue_counts: studyState.session_requeue_counts || {}, session_review_rounds: studyState.session_review_rounds || {}, session_pending_requeue: studyState.session_pending_requeue || null, study_tour_seen_at: studyState.study_tour_seen_at || null, guide_seen: !!studyState.study_tour_seen_at, minimal_mode: studyState.minimal_mode === true },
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
  var PENDING_ROLLBACKS_KEY = "marubatsu-pending-rollbacks-v1";
  function pendingRollbacks() {
    var v = readJson(PENDING_ROLLBACKS_KEY, []);
    return Array.isArray(v) ? v : [];
  }
  function queueRollback(item) {
    if (!item || !item.rollback_event_id) return;
    var rows = pendingRollbacks().filter(function (r) {
      return r.rollback_event_id !== item.rollback_event_id;
    });
    rows.push(item);
    lsSet(PENDING_ROLLBACKS_KEY, JSON.stringify(rows.slice(-1000)));
  }
  function clearPendingRollbacks(ids) {
    if (!ids || !ids.length) return;
    var rows = pendingRollbacks().filter(function (r) {
      return ids.indexOf(r.rollback_event_id) < 0;
    });
    lsSet(PENDING_ROLLBACKS_KEY, JSON.stringify(rows));
  }
  function buildPushBody(mode, gradeCache, studyState, uid) {
    var nowIso = new Date().toISOString(), progress = [], sent = [];
    var mergeAll = mode === "merge";
    Object.keys(gradeCache).forEach(function (k) {
      if (gradeCache[k].pending_rollback) return;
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
    var rollbacks = pendingRollbacks();
    Object.keys(gradeCache).forEach(function (k) {
      var e = gradeCache[k];
      if (e && e.pending_rollback &&
          e.pending_rollback.rollback_event_id) {
        rollbacks.push({
          word_id: e.custom_word_id ? null : (e.word_id || null),
          custom_word_id: e.custom_word_id || null,
          expected_client_event_id:
            e.pending_rollback.expected_client_event_id || null,
          rollback_event_id: e.pending_rollback.rollback_event_id });
      }
    });
    var body = { progress: progress, states: states,
      rollbacks: rollbacks };
    if (mode) body.mode = mode;
    return { body: body, sent: sent,
      sentRollbackIds: rollbacks.map(function (r) {
        return r.rollback_event_id; }),
      sentStateUpdatedAt: states.length ? states[0].updated_at : null };
  }

  /* ===== UI banner khong chan + modal 2 buoc (Chu tich duyet mock
   * 13/12 05:56): bang dong bo chi xuat hien khi du lieu local chua ro
   * chu; du lieu gan chac dung tai khoan tu dong bo nen, khong banner.
   * Banner khong cuop thao tac; "De sau" chi an banner trong phien,
   * avatar cham vang + the viec cho trong dropdown profile. Mo modal
   * la hanh dong chu dong; cham phuong an chi chon (radio), nut xac
   * nhan o buoc 2 rieng moi thuc thi. */
  var BANNER_DISMISSED_PREFIX = "marubatsu-sync-banner-dismissed-v1:";
  var pendingChoice = null; // {uid, userName, count, updatedAt, full}
  var modalResolve = null;  // resolve cua openChoices() dang mo
  var modalStep = 1;
  var modalSelected = "merge"; // "merge" | "discard"
  var modalReturnFocus = null; // phan tu co focus truoc khi mo modal
  var modalPrevBodyOverflow = null; // overflow body truoc khi khoa cuon
  var modalScrollLocked = false;
  var modalBusy = false; // dang gui: Escape khong dong giua chung

  function ssGet(k) { try { return window.sessionStorage.getItem(k); } catch (e) { return null; } }
  function ssSet(k, v) { try { window.sessionStorage.setItem(k, v); } catch (e) {} }
  function bannerDismissed(uid) { return !!uid && !!ssGet(BANNER_DISMISSED_PREFIX + uid); }
  function localProgressInfo(gradeCache) {
    var keys = Object.keys(gradeCache), newest = 0;
    keys.forEach(function (k) {
      var t = Date.parse((gradeCache[k] && gradeCache[k].last_marked_at) || 0) || 0;
      if (t > newest) newest = t;
    });
    return { count: keys.length, updatedAt: newest || null };
  }
  function fmtTime(ts) {
    if (!ts) return "";
    var d = new Date(ts);
    function pad(n) { return (n < 10 ? "0" : "") + n; }
    return pad(d.getHours()) + ":" + pad(d.getMinutes()) + " " +
      pad(d.getDate()) + "/" + pad(d.getMonth() + 1) + "/" + d.getFullYear();
  }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  function clearChildren(node) {
    while (node && node.firstChild) node.removeChild(node.firstChild);
  }
  var SYNC_CSS = [
    "#syncBanner{position:fixed;left:12px;right:12px;bottom:calc(84px + env(safe-area-inset-bottom,0px));z-index:90;background:#172A47;color:#fff;border-radius:18px;padding:15px 52px 15px 16px;box-shadow:0 14px 34px rgba(23,42,71,.32);box-sizing:border-box;font-family:inherit}",
    "#syncBanner.hidden{display:none}",
    "#syncBanner .sb-title{font-size:15px;font-weight:800;line-height:1.35}",
    "#syncBanner .sb-desc{margin:5px 0 12px;color:#D7E0EE;font-size:13px;line-height:1.45}",
    "#syncBanner .sb-actions{display:flex;gap:9px}",
    "#syncBanner button{border:0;border-radius:11px;padding:11px 14px;font-weight:800;font-size:14px;cursor:pointer;min-height:44px}",
    "#syncBanner .sb-primary{background:#fff;color:#172A47;flex:1}",
    "#syncBanner .sb-ghost{background:transparent;color:#D7E0EE}",
    "@media(min-width:768px){#syncBanner{left:auto;right:24px;bottom:24px;width:400px;max-width:calc(100vw - 48px)}}",
    "html.dark #syncBanner{background:#1E3355;box-shadow:0 14px 34px rgba(0,0,0,.5)}",
    "#syncPendingDot{position:absolute;right:-1px;top:-1px;width:12px;height:12px;background:#F59E0B;border:2px solid #F8F9FA;border-radius:50%;pointer-events:none;box-sizing:border-box}",
    "html.dark #syncPendingDot{border-color:#111}",
    "#syncPendingCard{margin:10px;background:#FFF7E6;border:1px solid #F5C66B;border-radius:14px;padding:12px;text-align:left}",
    "html.dark #syncPendingCard{background:#33270E;border-color:#8A6A24}",
    "#syncPendingCard .sp-top{display:flex;justify-content:space-between;gap:8px;align-items:flex-start}",
    "#syncPendingCard .sp-title{font-size:14px;font-weight:800;line-height:1.3;color:#111827}",
    "html.dark #syncPendingCard .sp-title{color:#fff}",
    "#syncPendingCard .sp-badge{background:#F59E0B;color:#fff;border-radius:999px;padding:3px 8px;font-size:11px;font-weight:850;white-space:nowrap}",
    "#syncPendingCard .sp-desc{margin:6px 0 10px;color:#6B5A35;font-size:12.5px;line-height:1.4}",
    "html.dark #syncPendingCard .sp-desc{color:#E3C98A}",
    "#syncPendingCard button{width:100%;border:0;background:#172A47;color:#fff;border-radius:10px;padding:11px;font-weight:850;font-size:14px;cursor:pointer;min-height:44px}",
    "#syncModal{position:fixed;top:0;left:0;right:0;bottom:0;z-index:100;display:flex;align-items:flex-end;justify-content:center;box-sizing:border-box}",
    "#syncModal.hidden{display:none}",
    "#syncModalBackdrop{position:absolute;top:0;left:0;right:0;bottom:0;background:rgba(17,24,39,.45)}",
    "#syncModalCard{position:relative;width:100%;max-width:512px;max-height:calc(100vh - 24px);overflow-y:auto;box-sizing:border-box;background:#fff;color:#111827;border-radius:24px 24px 0 0;padding:20px 20px calc(20px + env(safe-area-inset-bottom,0px));box-shadow:0 -18px 45px rgba(0,0,0,.2)}",
    "@media(min-width:768px){#syncModal{align-items:center;padding:16px}#syncModalCard{border-radius:20px}}",
    "html.dark #syncModalCard{background:#1C1C1E;color:#fff}",
    "#syncModalCard h2{font-size:20px;line-height:1.3;margin:0 0 8px;font-weight:850}",
    "#syncModalCard .sm-muted{color:#5B6472;font-size:14px;line-height:1.45}",
    "html.dark #syncModalCard .sm-muted{color:#B6BCC7}",
    "#syncModalCard .sm-summary{background:#F3F6FA;border-radius:14px;padding:12px 14px;font-size:14px;line-height:1.55;margin:16px 0}",
    "html.dark #syncModalCard .sm-summary{background:#26262A}",
    "#syncModalCard .sm-option{display:flex;gap:12px;border:1.5px solid #D9DEE7;border-radius:16px;padding:15px;margin-top:11px;cursor:pointer;align-items:flex-start}",
    "html.dark #syncModalCard .sm-option{border-color:#3A3A3E}",
    "#syncModalCard .sm-option.selected{border-color:#2F4B7C;background:#EEF3FA}",
    "html.dark #syncModalCard .sm-option.selected{border-color:#7FA3D9;background:#232E42}",
    "#syncModalCard .sm-option input{width:20px;height:20px;margin-top:2px;accent-color:#2F4B7C;flex:none}",
    "#syncModalCard .sm-option b{font-size:15px}",
    "#syncModalCard .sm-option p{margin:4px 0 0;color:#5B6472;font-size:13px;line-height:1.45}",
    "html.dark #syncModalCard .sm-option p{color:#B6BCC7}",
    "#syncModalCard .sm-continue{width:100%;margin-top:18px;background:#2F4B7C;color:#fff;border:0;border-radius:14px;padding:15px;font-size:15px;font-weight:850;cursor:pointer;min-height:48px}",
    "#syncModalCard .sm-row{display:flex;gap:10px;margin-top:18px}",
    "#syncModalCard .sm-back{flex:1;background:#EEF1F5;color:#111827;border:0;border-radius:14px;padding:15px;font-weight:800;cursor:pointer;min-height:48px}",
    "html.dark #syncModalCard .sm-back{background:#2C2C30;color:#fff}",
    "#syncModalCard .sm-confirm{flex:1.5;background:#2F4B7C;color:#fff;border:0;border-radius:14px;padding:15px;font-weight:850;cursor:pointer;min-height:48px}",
    "#syncModalCard .sm-confirm.danger{background:#DC2626}",
    "#syncModalCard button:disabled{opacity:.55;cursor:default}",
    "#syncModalCard .sm-link{display:block;width:100%;text-align:center;background:none;border:0;color:#6B7280;font-size:13px;margin-top:14px;text-decoration:underline;cursor:pointer;padding:6px;min-height:44px}",
    "html.dark #syncModalCard .sm-link{color:#9CA3AF}",
    "#syncModalCard .sm-trust{display:flex;gap:11px;align-items:flex-start;background:#F8FAFC;border:1px solid #E5E7EB;border-radius:15px;padding:14px;margin-top:16px;font-size:14px;line-height:1.45;cursor:pointer}",
    "html.dark #syncModalCard .sm-trust{background:#232327;border-color:#333338}",
    "#syncModalCard .sm-trust input{width:20px;height:20px;margin-top:1px;accent-color:#2F4B7C;flex:none}",
    "#syncModalCard .sm-danger{background:#FEF2F2;border:1px solid #FECACA;color:#991B1B;border-radius:14px;padding:13px 14px;font-size:14px;line-height:1.5;margin-top:16px}",
    "html.dark #syncModalCard .sm-danger{background:#3A1414;border-color:#7F1D1D;color:#FCA5A5}",
    "#syncModalBusy{margin-top:14px;font-size:14px;color:#6B7280}",
    "#syncModalError{margin-top:14px;font-size:14px;color:#DC2626;line-height:1.45}",
    "#syncModalBusy.hidden,#syncModalError.hidden{display:none}",
    "#syncToast{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(88px + env(safe-area-inset-bottom,0px));z-index:101;background:#172A47;color:#fff;font-size:12.5px;line-height:1.35;font-weight:600;box-shadow:0 10px 24px rgba(23,42,71,.3);max-width:calc(100vw - 24px);width:max-content;text-align:left}",
    "#syncToast.hidden{display:none}",
    "#syncToast span{flex:1 1 auto;min-width:0;overflow-wrap:anywhere}",
    "#syncToast button:not(.mb-notify-x){position:relative;flex:none;width:max-content;height:28px;min-height:28px;border:0;border-radius:999px;background:#fff;color:#172A47;padding:3px 11px;font-weight:600;font-size:11px;line-height:1.2;white-space:nowrap;cursor:pointer}",
    "#syncToast button:not(.mb-notify-x)::after{content:\"\";position:absolute;inset:-8px -4px}",
    "#syncToast .mb-notify-action{margin-left:2px;height:28px;min-height:28px}",
    "@media(min-width:768px){#syncToast{bottom:28px}}",
    "#syncLiveRegion{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}"
  ].join("\n");
  function ensureStyle() {
    if (document.getElementById && document.getElementById("syncBannerStyle")) return;
    var st = el("style"); st.id = "syncBannerStyle"; st.textContent = SYNC_CSS;
    (document.head || document.body).appendChild(st);
  }
  function buildUI() {
    if (els) return els;
    ensureStyle();
    var banner = el("div", "hidden"); banner.id = "syncBanner";
    banner.setAttribute("role", "status");
    var bTitle = el("div", "sb-title", "Có tiến độ trên máy chưa gắn tài khoản");
    var bDesc = el("p", "sb-desc");
    var bActions = el("div", "sb-actions");
    var bOpen = el("button", "sb-primary", "Xem lựa chọn");
    bOpen.id = "syncBannerOpen"; bOpen.setAttribute("type", "button");
    var bLater = el("button", "sb-ghost", "Để sau");
    bLater.id = "syncBannerLater"; bLater.setAttribute("type", "button");
    bActions.appendChild(bOpen); bActions.appendChild(bLater);
    banner.appendChild(bTitle); banner.appendChild(bDesc); banner.appendChild(bActions);
    document.body.appendChild(banner);
    if (window.MarubatsuNotify) {
      window.MarubatsuNotify.enhance(banner, {
        top: true,
        label: "banner đồng bộ, để sau trong phiên này",
        onDismiss: function () {
          /* X = De sau trong phien, im lang khong sinh toast moi;
           * viec cho con cham vang/the trong profile. */
          dismissBannerSilent();
          refreshPendingUI();
        }
      });
      var bannerClose = banner.querySelector(".mb-notify-x");
      if (bannerClose) bannerClose.id = "syncBannerClose";
    }

    var overlay = el("div", "hidden"); overlay.id = "syncModal";
    overlay.setAttribute("role", "dialog"); overlay.setAttribute("aria-modal", "true");
    /* aria-labelledby/describedby gan khi renderStep1/2, luc tieu de/mo ta
     * da co trong DOM; gan o day thi tham chieu treo o trang thai an. */
    var backdrop = el("div"); backdrop.id = "syncModalBackdrop";
    var card = el("div"); card.id = "syncModalCard";
    overlay.appendChild(backdrop); overlay.appendChild(card);
    document.body.appendChild(overlay);

    var toast = el("div", "hidden"); toast.id = "syncToast";
    document.body.appendChild(toast);
    var liveRegion = el("div"); liveRegion.id = "syncLiveRegion";
    liveRegion.setAttribute("role", "status");
    liveRegion.setAttribute("aria-live", "polite");
    document.body.appendChild(liveRegion);

    bOpen.addEventListener("click", function () { openChoices(); });
    bLater.addEventListener("click", function () { dismissBanner(); });
    backdrop.addEventListener("click", function () { if (!modalBusy) closeChoices("later"); });
    /* WCAG 2.1.2: nghe o document, khong chi overlay — focus co the roi
     * ra BODY (chon radio render lai DOM, bam vung trong card, nut bi
     * disabled luc dang gui); khi do Escape van phai dong duoc va Tab
     * keo focus vao lai modal, khong di sau backdrop. */
    if (document.addEventListener) document.addEventListener("keydown", function (e) {
      if (!isOpen()) return;
      if (e.key === "Escape") {
        if (modalBusy) return;
        e.preventDefault();
        closeChoices("later");
      } else if (e.key === "Tab") {
        trapSyncModalTab(e);
      }
    });
    els = { banner: banner, bannerDesc: bDesc, overlay: overlay, card: card, toast: toast, liveRegion: liveRegion };
    return els;
  }
  function countText() {
    if (!pendingChoice) return "";
    return pendingChoice.count > 0
      ? pendingChoice.count + " từ đã chấm"
      : "tiến độ học trên máy";
  }
  function refreshPendingUI() {
    if (window !== window.top) return;
    var m = buildUI();
    var has = !!pendingChoice && !getConfirmed(pendingChoice.uid);
    if (has && !bannerDismissed(pendingChoice.uid) && !isOpen()) {
      m.bannerDesc.textContent = (pendingChoice.count > 0
        ? pendingChoice.count + " từ đã chấm. "
        : "") + "chưa gộp/xóa dữ liệu.";
      m.banner.classList.remove("hidden");
    } else {
      m.banner.classList.add("hidden");
    }
    /* Cham vang tren avatar + the viec cho tren cung dropdown profile.
     * auth.js render lai menu thi goi refreshPendingUI() de gan lai. */
    var btn = document.getElementById ? document.getElementById("avatarBtn") : null;
    var dot = document.getElementById ? document.getElementById("syncPendingDot") : null;
    if (has && btn && !dot) {
      dot = el("span"); dot.id = "syncPendingDot";
      dot.setAttribute("aria-hidden", "true");
      btn.appendChild(dot);
      btn.setAttribute("aria-label", "Mở menu tài khoản (có việc đồng bộ chưa xử lý)");
    } else if (!has && dot && dot.parentNode) {
      dot.parentNode.removeChild(dot);
    }
    var menu = document.getElementById ? document.getElementById("avatarMenu") : null;
    var cardEl = document.getElementById ? document.getElementById("syncPendingCard") : null;
    if (has && menu && !cardEl) {
      cardEl = el("div"); cardEl.id = "syncPendingCard";
      var top = el("div", "sp-top");
      top.appendChild(el("span", "sp-title", "Cần xác nhận tiến độ trên máy"));
      top.appendChild(el("span", "sp-badge", "Chưa xử lý"));
      var desc = el("p", "sp-desc",
        (pendingChoice.count > 0 ? pendingChoice.count + " từ đã chấm chưa gắn với tài khoản. " : "") +
        "Dữ liệu chưa bị gộp hay xóa.");
      var openBtn = el("button", null, "Xem lựa chọn");
      openBtn.id = "syncPendingOpen"; openBtn.setAttribute("type", "button");
      openBtn.addEventListener("click", function () {
        menu.classList.add("hidden");
        openChoices();
      });
      cardEl.appendChild(top); cardEl.appendChild(desc); cardEl.appendChild(openBtn);
      if (menu.firstChild) menu.insertBefore(cardEl, menu.firstChild);
      else menu.appendChild(cardEl);
      menu.style.width = "320px";
      menu.style.maxWidth = "calc(100vw - 24px)";
    } else if (!has && cardEl && cardEl.parentNode) {
      cardEl.parentNode.removeChild(cardEl);
      if (menu) { menu.style.width = ""; menu.style.maxWidth = ""; }
    }
  }
  function setPendingChoice(info) {
    pendingChoice = info;
    if (info) setPendingMark(info.uid);
    refreshPendingUI();
    emit("marubatsu:sync-pending-changed", { pending: !!info, count: info ? info.count : 0 });
  }
  function clearPendingChoice(uid) {
    if (uid) clearPendingMark(uid);
    pendingChoice = null;
    refreshPendingUI();
    emit("marubatsu:sync-pending-changed", { pending: false, count: 0 });
  }
  function dismissBanner() {
    if (!pendingChoice) return;
    ssSet(BANNER_DISMISSED_PREFIX + pendingChoice.uid, "1");
    refreshPendingUI();
    showToast("Đã để sau");
  }
  function isOpen() {
    return !!els && !els.overlay.classList.contains("hidden");
  }
  var toastTimer = null;
  /* Thong bao dong bo ngam chi cho trinh doc man hinh (aria-live an),
   * khong hien hinh lam phien (Chu tich 14:29 15/12). Xoa roi ghi lai
   * sau mot nhip de trinh doc man hinh doc ca khi trung cau truoc. */
  function announceSync(text) {
    var m = buildUI();
    if (!m.liveRegion) return;
    m.liveRegion.textContent = "";
    setTimeout(function () { m.liveRegion.textContent = text; }, 30);
  }
  function showToast(text, opts) {
    opts = opts || {};
    var m = buildUI();
    clearChildren(m.toast);
    m.toast.appendChild(el("span", null, text));
    m.toast.setAttribute("role", opts.error ? "alert" : "status");
    m.toast.setAttribute("aria-live", opts.error ? "assertive" : "polite");
    if (opts.retryUid) {
      var retry = el("button", "mb-notify-action", "Thử lại");
      retry.id = "syncToastRetry"; retry.setAttribute("type", "button");
      retry.addEventListener("click", function () {
        runConfirmedMerge(opts.retryUid);
      });
      m.toast.appendChild(retry);
    }
    if (window.MarubatsuNotify) {
      window.MarubatsuNotify.show(m.toast);
      window.MarubatsuNotify.enhance(m.toast, {
        pill: true, label: text,
        onDismiss: function () {
          if (toastTimer) clearTimeout(toastTimer);
          toastTimer = null;
          if (window.MarubatsuNotify) window.MarubatsuNotify.cancelAutoHide(m.toast);
          m.toast.classList.add("hidden");
        }
      });
    } else {
      m.toast.classList.remove("hidden");
    }
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = null;
    if (window.MarubatsuNotify) window.MarubatsuNotify.cancelAutoHide(m.toast);
    if (!opts.sticky) {
      /* Toast loi kem Thu lai: tam dung dem nguoc khi hover/focus vao
       * thong bao de nguoi dung ban phim kip toi nut (WCAG 2.2.1). */
      if (window.MarubatsuNotify && window.MarubatsuNotify.autoHide) {
        window.MarubatsuNotify.autoHide(m.toast,
          opts.error ? 12000 : 5000,
          function () { m.toast.classList.add("hidden"); });
      } else {
        toastTimer = setTimeout(function () { m.toast.classList.add("hidden"); },
          opts.error ? 12000 : 5000);
      }
    }
  }
  function modalBusyError(busyText, errorText) {
    var busy = document.getElementById ? document.getElementById("syncModalBusy") : null;
    var err = document.getElementById ? document.getElementById("syncModalError") : null;
    if (busy) {
      if (busyText) { busy.textContent = busyText; busy.classList.remove("hidden"); }
      else busy.classList.add("hidden");
    }
    if (err) {
      if (errorText) { err.textContent = errorText; err.classList.remove("hidden"); }
      else { err.textContent = ""; err.classList.add("hidden"); }
    }
  }
  function setModalDisabled(disabled) {
    modalBusy = !!disabled;
    ["syncModalContinue", "syncModalBack", "syncModalConfirm",
     "syncModalLogout", "syncModalLater", "syncModalTrustDevice"].forEach(function (id) {
      var n = document.getElementById ? document.getElementById(id) : null;
      if (n) n.disabled = !!disabled;
    });
  }
  function trapSyncModalTab(e) {
    var m = buildUI();
    var nodes = m.card.querySelectorAll(
      'button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])');
    var list = [];
    nodes.forEach(function (n) {
      if (n.getClientRects && n.getClientRects().length === 0) return;
      list.push(n);
    });
    if (!list.length) { e.preventDefault(); return; }
    var idx = list.indexOf(document.activeElement);
    if (idx === -1) {
      e.preventDefault();
      (e.shiftKey ? list[list.length - 1] : list[0]).focus();
    } else if (!e.shiftKey && idx === list.length - 1) {
      e.preventDefault(); list[0].focus();
    } else if (e.shiftKey && idx === 0) {
      e.preventDefault(); list[list.length - 1].focus();
    }
  }
  function focusModalTitle() {
    var t = document.getElementById ? document.getElementById("syncModalTitle") : null;
    if (t && t.focus) { try { t.focus(); } catch (e) {} }
  }
  function modalTitle(text) {
    var title = el("h2", null, text);
    title.id = "syncModalTitle";
    title.setAttribute("tabindex", "-1");
    return title;
  }
  function renderStep1() {
    modalStep = 1;
    var m = buildUI(), card = m.card;
    clearChildren(card);
    card.appendChild(modalTitle("Tiến độ trên máy này là của bạn?"));
    m.overlay.setAttribute("aria-labelledby", "syncModalTitle");
    var desc = el("p", "sm-muted",
      "Chọn một phương án. Chưa có dữ liệu nào thay đổi ở bước này.");
    desc.id = "syncModalDesc";
    card.appendChild(desc);
    m.overlay.setAttribute("aria-describedby", "syncModalDesc");
    var summary = el("div", "sm-summary");
    summary.id = "syncModalSummary";
    var line1 = el("div", null, "Trên máy: " + countText() +
      (pendingChoice && pendingChoice.updatedAt
        ? " · cập nhật " + fmtTime(pendingChoice.updatedAt) : ""));
    var line2 = el("div", null, "Tài khoản: " +
      ((pendingChoice && pendingChoice.userName) || "tài khoản đang đăng nhập"));
    summary.appendChild(line1); summary.appendChild(line2);
    card.appendChild(summary);
    function option(value, title, desc) {
      var label = el("label", "sm-option" + (modalSelected === value ? " selected" : ""));
      label.id = value === "merge" ? "syncModalOptionMerge" : "syncModalOptionDiscard";
      var radio = document.createElement("input");
      radio.setAttribute("type", "radio"); radio.setAttribute("name", "syncChoice");
      radio.id = value === "merge" ? "syncModalRadioMerge" : "syncModalRadioDiscard";
      radio.checked = modalSelected === value;
      var body = el("span");
      body.appendChild(el("b", null, title));
      body.appendChild(el("p", null, desc));
      label.appendChild(radio); label.appendChild(body);
      label.addEventListener("click", function () {
        modalSelected = value;
        renderStep1();
        /* Render lai thay DOM: tra focus ve radio vua chon, khong de
         * focus roi ve BODY (Escape/Tab trap mat tac dung, 2.1.2). */
        var radio = document.getElementById
          ? document.getElementById(value === "merge"
              ? "syncModalRadioMerge" : "syncModalRadioDiscard")
          : null;
        if (radio && radio.focus) radio.focus();
      });
      return label;
    }
    card.appendChild(option("merge", "Gộp vào tài khoản",
      "Giữ tiến độ trên máy và trên tài khoản; lần chấm mới nhất quyết định trạng thái."));
    card.appendChild(option("discard", "Không dùng tiến độ trên máy",
      "Dùng dữ liệu tài khoản. Tiến độ local chưa đồng bộ sẽ bị loại bỏ."));
    var cont = el("button", "sm-continue", "Tiếp tục");
    cont.id = "syncModalContinue"; cont.setAttribute("type", "button");
    cont.addEventListener("click", function () { renderStep2(); focusModalTitle(); });
    card.appendChild(cont);
    var later = el("button", "sm-link", "Để sau, chưa thay đổi dữ liệu");
    later.id = "syncModalLater"; later.setAttribute("type", "button");
    later.addEventListener("click", function () { closeChoices("later"); });
    card.appendChild(later);
    var logout = el("button", "sm-link", "Đăng xuất khỏi tài khoản này");
    logout.id = "syncModalLogout"; logout.setAttribute("type", "button");
    logout.addEventListener("click", function () { chooseLogout(); });
    card.appendChild(logout);
    var busy = el("p", "hidden"); busy.id = "syncModalBusy"; busy.setAttribute("aria-live", "polite"); card.appendChild(busy);
    var err = el("p", "hidden"); err.id = "syncModalError"; err.setAttribute("role", "alert"); card.appendChild(err);
  }
  function renderStep2() {
    modalStep = 2;
    var m = buildUI(), card = m.card;
    clearChildren(card);
    if (modalSelected === "merge") {
      card.appendChild(modalTitle(
        pendingChoice && pendingChoice.count > 0
          ? "Gộp " + pendingChoice.count + " từ vào tài khoản?"
          : "Gộp tiến độ trên máy vào tài khoản?"));
      m.overlay.setAttribute("aria-labelledby", "syncModalTitle");
      var desc = el("p", "sm-muted",
        "Tiến độ trên máy sẽ được gắn với tài khoản" +
        (pendingChoice && pendingChoice.userName ? " " + pendingChoice.userName : "") +
        " sau khi gộp. Lần chấm mới nhất quyết định trạng thái từng từ.");
      desc.id = "syncModalDesc";
      card.appendChild(desc);
      m.overlay.setAttribute("aria-describedby", "syncModalDesc");
      var trustLabel = el("label", "sm-trust");
      var trustBox = document.createElement("input");
      trustBox.id = "syncModalTrustDevice"; trustBox.setAttribute("type", "checkbox");
      trustBox.checked = !!(pendingChoice && isTrustedDevice(pendingChoice.uid));
      var trustBody = el("span");
      trustBody.appendChild(el("b", null, "Đây là máy của tôi"));
      trustBody.appendChild(el("p", "sm-muted",
        "Lần sau tự đồng bộ cho tài khoản này, không hỏi lại. Không chọn nếu là máy chung."));
      trustLabel.appendChild(trustBox); trustLabel.appendChild(trustBody);
      card.appendChild(trustLabel);
    } else {
      card.appendChild(modalTitle("Không dùng tiến độ trên máy?"));
      m.overlay.setAttribute("aria-labelledby", "syncModalTitle");
      var danger = el("div", "sm-danger",
        "Cảnh báo: " + countText() + " chưa gắn tài khoản sẽ bị loại bỏ khỏi máy này " +
        "và thay bằng dữ liệu trên tài khoản. Việc này không khôi phục lại được.");
      danger.id = "syncModalDanger";
      card.appendChild(danger);
      m.overlay.setAttribute("aria-describedby", "syncModalDanger");
    }
    var row = el("div", "sm-row");
    var back = el("button", "sm-back", "Quay lại");
    back.id = "syncModalBack"; back.setAttribute("type", "button");
    back.addEventListener("click", function () { renderStep1(); focusModalTitle(); });
    var confirm = el("button", "sm-confirm" + (modalSelected === "discard" ? " danger" : ""),
      modalSelected === "merge" ? "Gộp tiến độ" : "Loại bỏ tiến độ trên máy");
    confirm.id = "syncModalConfirm"; confirm.setAttribute("type", "button");
    confirm.addEventListener("click", function () {
      if (modalSelected === "merge") chooseMerge(); else chooseDiscard();
    });
    row.appendChild(back); row.appendChild(confirm);
    card.appendChild(row);
    var later = el("button", "sm-link", "Để sau, chưa thay đổi dữ liệu");
    later.id = "syncModalLater"; later.setAttribute("type", "button");
    later.addEventListener("click", function () { closeChoices("later"); });
    card.appendChild(later);
    var busy = el("p", "hidden"); busy.id = "syncModalBusy"; busy.setAttribute("aria-live", "polite"); card.appendChild(busy);
    var err = el("p", "hidden"); err.id = "syncModalError"; err.setAttribute("role", "alert"); card.appendChild(err);
  }
  function openChoices() {
    if (!pendingChoice) return Promise.resolve({ shown: false, reason: "no-pending" });
    if (getConfirmed(pendingChoice.uid)) {
      /* Da xac nhan roi: khong hoi lai, dong bo ngam tiep. */
      runConfirmedMerge(pendingChoice.uid);
      return Promise.resolve({ shown: false, reason: "confirmed-syncing" });
    }
    var m = buildUI();
    modalReturnFocus = (document.activeElement && document.activeElement.id)
      ? document.activeElement : null;
    modalSelected = "merge";
    renderStep1();
    if (!modalScrollLocked && document.body && document.body.style) {
      modalPrevBodyOverflow = document.body.style.overflow || "";
      document.body.style.overflow = "hidden";
      modalScrollLocked = true;
    }
    m.overlay.classList.remove("hidden");
    focusModalTitle();
    m.banner.classList.add("hidden");
    m.toast.classList.add("hidden");
    return new Promise(function (resolve) {
      var prev = modalResolve;
      modalResolve = function (r) { if (prev) prev(r); resolve(r); };
    });
  }
  function closeChoices(choice, full) {
    if (els) els.overlay.classList.add("hidden");
    modalBusy = false;
    if (modalScrollLocked && document.body && document.body.style) {
      document.body.style.overflow = modalPrevBodyOverflow;
      modalPrevBodyOverflow = null;
      modalScrollLocked = false;
    }
    /* Tra focus ve noi mo modal (hoac avatar) de Tab tiep tuc dung
     * cho, khong roi ve body sau khi modal dong. */
    var back = modalReturnFocus; modalReturnFocus = null;
    var backVisible = back && back.focus &&
      !(back.getClientRects && back.getClientRects().length === 0) &&
      !(back.closest && (back.closest("#syncBanner") || back.closest("#syncModal")));
    if (!backVisible) {
      back = document.getElementById ? document.getElementById("avatarBtn") : null;
    }
    if (back && back.focus) { try { back.focus(); } catch (e) {} }
    var resolve = modalResolve; modalResolve = null;
    if (choice === "later") dismissBannerSilent();
    refreshPendingUI();
    if (choice !== "later") {
      emit("marubatsu:sync-modal-resolved", { choice: choice, full: full || null });
    }
    if (resolve) resolve({ shown: true, choice: choice, full: full || null });
  }
  function dismissBannerSilent() {
    if (pendingChoice) ssSet(BANNER_DISMISSED_PREFIX + pendingChoice.uid, "1");
  }
  var confirmedRunningUid = null;
  var confirmedRetryTimer = null;
  function runConfirmedMerge(uid) {
    var conf = getConfirmed(uid);
    if (!conf) return Promise.resolve({ shown: false, reason: "no-confirmed" });
    if (confirmedRunningUid === uid) {
      return Promise.resolve({ shown: false, reason: "confirmed-syncing" });
    }
    if (syncInFlight) {
      /* Dang co sync nen khac: cho xong roi chay, khong push trung. */
      showToast("Đang đồng bộ ngầm…");
      if (confirmedRetryTimer) clearTimeout(confirmedRetryTimer);
      confirmedRetryTimer = setTimeout(function () {
        confirmedRetryTimer = null;
        runConfirmedMerge(uid);
      }, 1000);
      return Promise.resolve({ shown: false, reason: "confirmed-syncing" });
    }
    confirmedRunningUid = uid;
    syncInFlight = true;
    showToast("Đang đồng bộ ngầm…");
    var built = buildPushBody("merge", readGradeCache(), readStudyState(), uid);
    return withTimeout(
      authedApi("/sync/push", { method: "POST", body: built.body, syncVersionCheck: true }),
      45000).then(function (merged) {
      if (!merged) throw new Error("empty merge response");
      applyFullToLocal(merged, true, uid, true);
      clearPendingRollbacks(built.sentRollbackIds);
      markStatePushed(uid, built.sentStateUpdatedAt);
      setTrustedDevice(uid, !!conf.trusted);
      setFlag(uid, "synced");
      clearConfirmed(uid);
      syncInFlight = false;
      confirmedRunningUid = null;
      clearPendingChoice(uid);
      markLastSync();
      showToast("Đã đồng bộ vào tài khoản");
      emit("marubatsu:sync-modal-resolved", { choice: "synced", full: merged });
      emit("marubatsu:sync-now-done", { pushed: built.sent.length });
      return { shown: false, reason: "confirmed-synced", full: merged };
    }).catch(function (err) {
      console.warn("[sync-modal] dong bo ngam that bai (giu lua chon + du lieu):", err);
      syncInFlight = false;
      confirmedRunningUid = null;
      /* Giu confirmed + pending mark + du lieu local: reload/chuyen
       * tab tu thu lai, nut Thu lai ngay tren thong bao loi. */
      showToast("Chưa đồng bộ · dữ liệu còn",
        { error: true, sticky: true, retryUid: uid });
      emit("marubatsu:sync-now-done", { pushed: 0, error: true });
      return { shown: false, reason: "confirmed-error", fullFailed: true };
    });
  }
  function chooseMerge() {
    var p = pendingChoice; if (!p) return;
    var box = document.getElementById ? document.getElementById("syncModalTrustDevice") : null;
    var trusted = !!(box && box.checked);
    /* Ghi nhan xac nhan + trusted TRUOC, dong modal ngay, dong bo
     * chay ngam (Chu tich 21:08 14/12): mang cham/treo khong con
     * lam modal do. */
    setConfirmed(p.uid, trusted);
    if (trusted) setTrustedDevice(p.uid, true);
    closeChoices("syncing", null);
    runConfirmedMerge(p.uid);
  }
  function chooseDiscard() {
    var p = pendingChoice; if (!p) return;
    if (syncInFlight) return;
    syncInFlight = true;
    setModalDisabled(true);
    modalBusyError("Đang tải dữ liệu trên tài khoản…", null);
    /* Chi khi xac nhan loai bo moi tai full de thay cache local; loi
     * mang thi giu pending + du lieu de thu lai. Khong luu snapshot
     * tien do bi loai bo: giu lai tren may chung se lam sai muc dich
     * loai bo (du lieu chua ro chu con nam tren may). */
    var fullPromise = p.full ? Promise.resolve(p.full)
      : withTimeout(authedApi("/sync/full"), 10000);
    fullPromise.then(function (full) {
      if (!full) throw new Error("empty full response");
      syncInFlight = false;
      applyFullToLocal(full, false, p.uid);
      setFlag(p.uid, "skipped");
      clearPendingChoice(p.uid);
      showToast("Đã dùng dữ liệu tài khoản");
      closeChoices("skipped", full);
    }).catch(function (err) {
      console.warn("[sync-modal] tai full khi loai bo that bai (giu pending):", err);
      syncInFlight = false;
      setModalDisabled(false);
      modalBusyError(null, "Chưa tải được dữ liệu trên tài khoản, vui lòng thử lại. Dữ liệu trên máy vẫn còn.");
      var confirmBtn = document.getElementById
        ? document.getElementById("syncModalConfirm") : null;
      if (confirmBtn && confirmBtn.focus) confirmBtn.focus();
    });
  }
  function chooseLogout() {
    var p = pendingChoice; if (!p) return;
    setModalDisabled(true);
    modalBusyError("Đang đăng xuất…", null);
    var done = function () {
      pendingChoice = null;
      try {
        if (window.MarubatsuAuth && typeof window.MarubatsuAuth.updateAuthArea === "function") {
          window.MarubatsuAuth.updateAuthArea();
        }
      } catch (e) {}
      closeChoices("logout", null);
    };
    if (window.MarubatsuAuth && window.MarubatsuAuth.logout) {
      window.MarubatsuAuth.logout().then(done).catch(done);
    } else done();
  }

  function autoMerge(uid, gradeCache, studyState, reason) {
    if (syncInFlight) return Promise.resolve({ shown: false, reason: "syncing" });
    syncInFlight = true;
    var built = buildPushBody("merge", gradeCache, studyState, uid);
    return authedApi("/sync/push", { method: "POST", body: built.body, syncVersionCheck: true }).then(function (merged) {
      syncInFlight = false;
      if (merged) applyFullToLocal(merged, true, uid, true);
      clearPendingRollbacks(built.sentRollbackIds);
      markStatePushed(uid, built.sentStateUpdatedAt);
      setFlag(uid, "synced");
      clearPendingChoice(uid);
      markLastSync();
      return { shown: false, reason: reason, full: merged || null };
    }).catch(function (err) {
      syncInFlight = false;
      console.warn("[sync-modal] tu dong bo nen that bai (giu du lieu):", err);
      return { shown: false, reason: "error", fullFailed: true };
    });
  }
  function hasUnpushedLocal(gradeCache, studyState, flag) {
    var any = Object.keys(gradeCache).some(function (k) {
      return gradeCache[k] && gradeCache[k].pushed === false;
    });
    if (any) return true;
    if (studyState && studyState.updated_at) {
      var st = Date.parse(studyState.updated_at) || 0;
      var ft = flag && flag.at ? (Date.parse(flag.at) || 0) : 0;
      if (st > ft) return true;
    }
    return hasNewLocalDataSince(flag, gradeCache);
  }

  function check(opts) {
    opts = opts || {};
    if (window !== window.top) return Promise.resolve({ shown: false, reason: "iframe" });
    if (checkPromise) return checkPromise;
    var checkUid = null;
    checkPromise = currentUser().then(function (user) {
      if (!user) {
        pendingChoice = null;
        refreshPendingUI();
        return { shown: false, reason: "guest" };
      }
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
          clearPendingChoice(uid);
          return { shown: false, reason: "owner-mismatch", full: full || null };
        }).catch(function () { return { shown: false, reason: "error", fullFailed: true }; });
      }
      var gradeCache = readGradeCache(), studyState = readStudyState();
      if (getSyncResume(uid) && !syncInFlight) {
        /* Lan dong bo truoc bi reload (deploy/SW) cat ngang: tu dong
         * bo tiep ngay NGAM, khong toast hien hinh (Chu tich 14:29
         * 15/12), chi aria-live an; loi that pushNow van toast alert.
         * Marker chi ghi sau khi pushNow da qua guard chu du lieu nen
         * khong tu push oan. */
        announceSync("Đang đồng bộ tiếp…");
        pushNow({ notify: false, announceSuccess: true });
        return { shown: false, reason: "resumed-sync" };
      }
      if (!hasLocalUserData(gradeCache, studyState)) {
        clearConfirmed(uid);
        clearPendingChoice(uid);
        lsSet(GRADE_CACHE_OWNER_KEY, "user:" + uid);
        return { shown: false, reason: "empty" };
      }
      /* Da gan dung tai khoan: tien do local la hang doi cua tai khoan
       * do, cham tiep sau lan chon truoc la binh thuong — KHONG tai
       * /sync/full de doi chieu moi lan mo trang va khong tu push
       * ngoai nut Dong bo/timer 5 phut (Chu tich bao 09:39 14/12,
       * #588). Dong chua day (pushed=false) da biet o local; pull
       * catalog theo version/delta o MarubatsuCache. Banner/modal chi
       * cho local CHUA gan tai khoan. */
      if (localAttachedTo(uid)) {
        clearConfirmed(uid);
        clearPendingChoice(uid);
        /* GradeCache rong nhung state/custom con (dang xuat may chua
         * tin cay xoa progress, state/custom sot lai): khong coi la
         * du du lieu local. Heal epoch mot lan; marker + watermark
         * chan lap khi server that su chua co progress. */
        if (!Object.keys(gradeCache).length && !progressHealMark(uid)) {
          return pushNow({ skipCheck: true, notify: false, quiet: true,
                           healEpoch: true }).then(function () {
            return { shown: false, reason: "progress-heal" };
          });
        }
        return { shown: false, reason: "already-attached" };
      }
      if (getConfirmed(uid)) {
        /* Da xac nhan Gop o phien truoc, sync chua xong: khong hoi
         * lai (khong banner/modal), dong bo ngam tiep ngay. */
        var cinfo = localProgressInfo(gradeCache);
        pendingChoice = {
          uid: uid, userName: user.name || user.email || null,
          count: cinfo.count, updatedAt: cinfo.updatedAt, full: null
        };
        refreshPendingUI();
        runConfirmedMerge(uid);
        return { shown: false, pending: false, reason: "confirmed-syncing",
                 count: cinfo.count };
      }
      if (isTrustedDevice(uid)) {
        /* May cua toi + dung tai khoan: tu gop tien do local chua gan. */
        return autoMerge(uid, gradeCache, studyState, "trusted-auto-sync");
      }
      /* Guest/unattached/untrusted: chi hien banner khong chan (khong
       * fetch /sync/full, khong push truoc xac nhan). Pending reload/
       * chuyen tab/dang nhap lai van banner/profile, khong modal. */
      var info = localProgressInfo(gradeCache);
      setPendingChoice({
        uid: uid,
        userName: user.name || user.email || null,
        count: info.count,
        updatedAt: info.updatedAt,
        full: null
      });
      return { shown: false, pending: true, reason: "pending-choice", count: info.count };
    }).catch(function () { return { shown: false, reason: "error", fullFailed: true }; })
      .then(function (r) {
        checkPromise = null;
        if (checkUid && r && !r.fullFailed &&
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
      /* Sync thu cong/timer phai force kiem catalog delta (15/12):
       * Admin sua/xoa tu tren may khac, throttle 60s cua reload lam
       * so catalog lech; delta merge xong phat catalog-updated de
       * Study dung lai so lieu. Loi giu cache cu. */
      if (c && c.loadCatalog) {
        var p = c.loadCatalog({ authed: true, forceCheck: true });
        if (p && p.then) p.then(function (res) {
          if (res && res.changed) emit("marubatsu:catalog-updated", { changed: true });
        }).catch(function () {});
      }
    } catch (e) {}
  }

  var PENDING_ROLLBACKS_KEY = "marubatsu-pending-rollbacks-v1";
  function processPendingRollbacks(gradeCache) {
    var jobs = [];
    try {
      var tomb = JSON.parse(lsGet(PENDING_ROLLBACKS_KEY) || "[]");
      if (Array.isArray(tomb)) jobs = jobs.concat(tomb.map(function (t) {
        return { tombstone: t, body: t };
      }));
    } catch (e) {}
    Object.keys(gradeCache || {}).forEach(function (k) {
      var e = gradeCache[k];
      if (e && e.pending_rollback) jobs.push({ key: k, body: {
        word_id: e.word_id || null, custom_word_id: e.custom_word_id || null,
        expected_client_event_id: e.pending_rollback.expected_client_event_id,
        rollback_event_id: e.pending_rollback.rollback_event_id } });
    });
    if (!jobs.length) return Promise.resolve();
    var chain = Promise.resolve();
    jobs.forEach(function (job) {
      chain = chain.then(function () {
        return authedApi("/study/grade-rollback",
          { method: "POST", body: job.body }).then(function () {
          if (job.key && gradeCache[job.key]) {
            delete gradeCache[job.key].pending_rollback;
            gradeCache[job.key].pushed = true;
          }
          if (job.tombstone) {
            try {
              var cur = JSON.parse(lsGet(PENDING_ROLLBACKS_KEY) || "[]");
              lsSet(PENDING_ROLLBACKS_KEY, JSON.stringify(
                cur.filter(function (t) {
                  return t.rollback_event_id !== job.tombstone.rollback_event_id;
                })));
            } catch (e) {}
          }
        }).catch(function (err) {
          if (err && err.status === 409) {
            /* Xung đột máy khác: bỏ pending, pull ngay sau sẽ tải
             * trạng thái server mới nhất, báo rõ cho người học. */
            if (job.key && gradeCache[job.key]) {
              delete gradeCache[job.key].pending_rollback;
              gradeCache[job.key].pushed = true;
            }
            if (job.tombstone) {
              try {
                var cur2 = JSON.parse(lsGet(PENDING_ROLLBACKS_KEY) || "[]");
                lsSet(PENDING_ROLLBACKS_KEY, JSON.stringify(
                  cur2.filter(function (t) {
                    return t.rollback_event_id !== job.tombstone.rollback_event_id;
                  })));
              } catch (e) {}
            }
            showToast("Từ này đã được chấm ở máy khác — đã tải trạng thái mới nhất", { error: true });
          }
          /* Mất mạng: giữ pending, entry bị loại khỏi push body. */
        });
      });
    });
    return chain;
  }

  function pushNow(opts) {
    if (isOpen()) {
      showToast("Chờ bạn chọn đồng bộ");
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
      if (uid && getConfirmed(uid) && !localAttachedTo(uid)) {
        syncInFlight = false;
        return runConfirmedMerge(uid).then(function () {
          return { pushed: 0, skipped422: 0, loggedIn: true, skipped: true,
                   reason: "confirmed-syncing" };
        });
      }
      if (uid && !localAttachedTo(uid) && hasLocalUserData(gradeCache, studyState)
          && !isTrustedDevice(uid)) {
        /* Chua gan tai khoan + may chua tin cay: khong tu day; phai qua
         * banner/modal 2 buoc xac nhan truoc. */
        clearSyncResume(uid);
        return { pushed: 0, skipped422: 0, loggedIn: true, skipped: true, modal: true, reason: "untrusted-unattached" };
      }
      return processPendingRollbacks(gradeCache).then(function () {
      var built = buildPushBody(null, gradeCache, studyState, uid);
      /* Luon goi slim ke ca khong co gi push (15/12): request nay
       * vua push phan thay doi vua pull progress/state/custom may
       * khac tu watermark. Truoc day body rong thi 0 request nen
       * dien thoai khong bao gio nhan tien do PC da cham. */
      built.body.pull_since = opts.healEpoch ? PULL_EPOCH : pullSince(uid);
      markSyncResume(uid);
      function applySlim(full, sent) {
        if (!full) return;
        mergeServerProgress(gradeCache, full.progress);
        applyCustomPull(full, gradeCache, uid);
        var srv = (full.study_states || []).filter(function (s) { return s.scope_key === STUDY_SCOPE; })[0];
        if (srv) {
          var t = normalizeStateRow(srv);
          var lTs = Date.parse((studyState && studyState.updated_at) || 0) || 0;
          var sTs = Date.parse(t.updated_at || 0) || 0;
          if (sTs >= lTs) studyState = t;
        }
        (sent || []).forEach(function (s) {
          var cur = gradeCache[s.key];
          if (cur && cur.last_marked_at === s.last_marked_at) cur.pushed = true;
        });
        writeCaches(gradeCache, studyState, uid);
        /* Chi tien watermark sau khi ap pull thanh cong. */
        markPullAt(uid, full.server_now);
      }
      return authedApi("/sync/push?slim=1", { method: "POST", body: built.body, syncVersionCheck: true }).then(function (full) {
        applySlim(full, built.sent);
        clearPendingRollbacks(built.sentRollbackIds);
        if (opts.healEpoch && full) {
          markProgressHeal(uid, "empty:" + (full.progress_total || 0));
        }
        /* Cache local thieu muc cu: total server lon hon so muc
         * local sau pull watermark -> pull epoch mot lan heal.
         * Fingerprint theo total+local sau heal chan lap vo han. */
        var total = full && typeof full.progress_total === "number"
          ? full.progress_total : null;
        var localCount = Object.keys(gradeCache).length;
        if (!opts.healEpoch && total !== null && localCount < total &&
            progressHealMark(uid) !== ("total:" + total + ":" + localCount)) {
          return authedApi("/sync/push?slim=1", { method: "POST",
            body: { progress: [], states: [], custom_words: [],
                    pull_since: PULL_EPOCH },
            syncVersionCheck: true }).then(function (healed) {
            applySlim(healed, []);
            markProgressHeal(uid, "total:" + total + ":" +
              Object.keys(gradeCache).length);
          }).catch(function (err) {
            console.warn("[sync-modal] heal progress that bai (giu cache):", err);
          });
        }
        return null;
      }).then(function () {
        markStatePushed(uid, built.sentStateUpdatedAt);
        if (studyState) markStatePushed(uid, studyState.updated_at);
        var pushedN = built.sent.filter(function (s) { return s.wasUnpushed; }).length;
        clearSyncResume(uid);
        if (uid) setFlag(uid, "synced");
        markLastSync();
        refreshLazyCatalog();
        if (opts.notify) showToast("Đã đồng bộ");
        else if (opts.announceSuccess) announceSync("Đã đồng bộ");
        emit("marubatsu:sync-now-done", { pushed: pushedN });
        return { pushed: pushedN, skipped422: 0, loggedIn: true };
      }).catch(function (err) {
        clearSyncResume(uid);
        console.warn("[sync-modal] Sync /sync/push that bai (giu cache):", err);
        if (!opts.quiet) showToast("Chưa đồng bộ được · sẽ thử lại", { error: true });
        emit("marubatsu:sync-now-done", { pushed: 0, error: true });
        return { pushed: 0, skipped422: (err && err.status === 422) ? 1 : 0, loggedIn: true };
      });
      });
    }).then(function (res) { syncInFlight = false; return res; })
      .catch(function () { syncInFlight = false; return { pushed: 0, skipped422: 0, loggedIn: false }; });
  }
  function syncNow(opts) {
    opts = opts || {};
    if (opts.skipCheck) return pushNow(opts);
    return check({ force: true }).then(function (r) {
      if (r && r.fullFailed) {
        if (opts.notify) showToast("Chưa kiểm tra được · sẽ thử lại");
        return { pushed: 0, skipped422: 0, loggedIn: true, skipped: true, fullFailed: true };
      }
      if (r && r.reason === "confirmed-syncing") {
        return { pushed: 0, skipped422: 0, loggedIn: true, skipped: true,
                 reason: "confirmed-syncing" };
      }
      if (r && r.pending) {
        /* Nguoi dung chu dong bam Dong bo trong profile khi con viec
         * cho: mo modal 2 buoc de xac nhan, khong tu push. */
        return openChoices().then(function (res) {
          return { pushed: 0, skipped422: 0, loggedIn: true, skipped: true,
                   modal: true, choice: res && res.choice };
        });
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
    return pendingRollbacks().length > 0 ||
      Object.keys(gradeCache).some(function (k) {
        return gradeCache[k] && gradeCache[k].pushed === false;
      });
  }
  var onlineRetryTimer = null;
  function retryOnOnline() {
    if (window !== window.top) return;
    if (onlineRetryTimer) clearTimeout(onlineRetryTimer);
    onlineRetryTimer = setTimeout(function () {
      onlineRetryTimer = null;
      if (isOpen() || syncInFlight) return;
      currentUser().then(function (user) {
        if (!user) return;
        var uid = user.id || user.user_id || user.email || null;
        if (!uid || ownerMismatch(uid)) return;
        if (getConfirmed(uid)) { runConfirmedMerge(uid); return; }
        if (pendingChoice || !hasUnpushed() || hasPendingMark(uid)) return;
        if (!localAttachedTo(uid) && !isTrustedDevice(uid)) return;
        if (pendingChoice || isOpen() || syncInFlight || !hasUnpushed()) return;
        syncNow({ skipCheck: true, notify: false, quiet: true });
      }).catch(function () {});
    }, 300);
  }
  try { window.addEventListener("online", retryOnOnline); } catch (e) {}

  window.MarubatsuSyncModal = {
    __real: true,
    check: check,
    syncNow: syncNow,
    isOpen: isOpen,
    isSyncing: function () { return syncInFlight; },
    isTrustedDevice: isTrustedDevice,
    setTrustedDevice: setTrustedDevice,
    getPending: function () {
      return (pendingChoice && !getConfirmed(pendingChoice.uid))
        ? { uid: pendingChoice.uid, count: pendingChoice.count, updatedAt: pendingChoice.updatedAt }
        : null;
    },
    openChoices: openChoices,
    queueRollback: queueRollback,
    pendingRollbacks: pendingRollbacks,
    refreshPendingUI: refreshPendingUI
  };
})();
