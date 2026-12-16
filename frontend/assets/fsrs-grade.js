/* MarubatsuGrade — logic chấm + FSRS-5 DÙNG CHUNG thẻ học chính (trang Học)
 * và modal học mini tại chỗ trong Tra cứu (Chủ tịch chọn A + đường cong
 * quên 10:30 15/12/2026). Một nguồn duy nhất, không chép logic riêng:
 * mastery/reps/ever_known cục bộ giống máy trạng thái server
 * (grading.py _transition), FSRS-5 19 tham số mặc định, mục tiêu nhớ
 * 90% (Rd=0.9), interval = round(S) kẹp [1, 36500], không fuzz.
 * Lặp cùng mức TRƯỚC HẠN (known+Thuộc, forgotten/unknown+Quên/
 * Chưa thuộc, half+50-50) KHÔNG cộng reps và KHÔNG đổi lịch:
 * difficulty/stability/last_marked_at/due giữ nguyên (bug Chủ tịch
 * báo 13:21 Thuộc lặp + 22:09 15/12/2026 spam Quên). Đổi mức thật
 * và chấm đúng hạn mới áp FSRS mới. Quên lần đầu đặt reps về 0.
 * hard + ever_known:
 * server từ chối 422 nhưng cache vẫn giữ mức chấm (local-first). */
(function () {
  if (window.MarubatsuGrade) return;
  var GRADE_API = { "Chưa thuộc": "again", "Quên": "again", "Thuộc 50-50": "hard", "Đã thuộc": "good", "Thuộc": "good" };
  var MASTERY_BY_GRADE = { again: "unknown", hard: "half", good: "known" };
  var FSRS_W = [0.40255, 1.18385, 3.173, 15.69105, 7.1949, 0.5345, 1.4604, 0.0046, 1.54575, 0.1192, 1.01925, 1.9395, 0.11, 0.29605, 2.2698, 0.2315, 2.9898, 0.51655, 0.6621];
  var FSRS_GRADE_NUM = { again: 1, hard: 2, good: 3 };

  function fsrsInterval(S) {
    var s = parseFloat(S);
    if (!(s > 0)) return 1;
    return Math.max(1, Math.min(36500, Math.round(s)));
  }
  function fsrsDueAt(e) {
    if (window.MarubatsuDue && window.MarubatsuDue.dueAt) {
      return window.MarubatsuDue.dueAt(e);
    }
    if (!e || !e.last_marked_at) return null;
    var t = Date.parse(e.last_marked_at);
    if (!t) return null;
    return t + fsrsInterval(e.stability) * 86400000;
  }
  function fsrsRetrievability(stability, elapsedDays) {
    var s = parseFloat(stability), t = parseFloat(elapsedDays);
    if (!(s > 0)) return 0;
    if (!(t > 0)) return 1;
    return Math.pow(1 + (19 / 81) * t / s, -0.5);
  }
  function entryDue(e, nowMs) {
    if (window.MarubatsuDue && window.MarubatsuDue.entryDue) {
      return window.MarubatsuDue.entryDue(e, nowMs);
    }
    var due = fsrsDueAt(e);
    return due === null || (typeof nowMs === "number" ? nowMs : Date.now()) >= due;
  }
  /* Lặp cùng mức khi chưa tới hạn: không phải ôn/học lại thật, lịch
   * phải đứng yên. Đổi mức thật (known->Quên, forgotten->Thuộc,
   * unknown->50-50/Thuộc, half->Thuộc/Chưa thuộc) vẫn áp. Khớp
   * is_repeat_grade_before_due phía server (backend là chốt). */
  var REPEAT_MASTERY = { good: ["known"], again: ["forgotten", "unknown"],
    hard: ["half"] };
  function isRepeatBeforeDue(existing, gradeLabel, nowMs) {
    var g = GRADE_API[gradeLabel] || gradeLabel;
    return !!existing &&
      (REPEAT_MASTERY[g] || []).indexOf(existing.mastery_level) >= 0 &&
      typeof existing.stability === "number" && existing.stability > 0 &&
      typeof existing.difficulty === "number" &&
      !!existing.last_marked_at && !entryDue(existing, nowMs);
  }
  function isKnownBeforeDue(existing, gradeLabel, nowMs) {
    var g = GRADE_API[gradeLabel] || gradeLabel;
    return g === "good" && isRepeatBeforeDue(existing, gradeLabel, nowMs);
  }
  /* Spam đổi mức luân phiên trước hạn (22:33-22:34 15/12/2026):
   * Thuộc<->Quên, Chưa thuộc<->50-50 lật qua lật lại. Trong cửa sổ
   * phiên 15 phút đã có >= 2 lần đổi mức thật (grade_transitions
   * trong cache entry) mà bấm quay lại mức của lần đổi gần nhất
   * thì khóa lịch như lặp cùng mức. Lapse đầu, học lại/sửa nhầm
   * lần đầu, tiến bộ một chiều vẫn áp; hết cửa sổ/đến hạn mở.
   * Khớp is_alternating_grade_before_due phía server (chốt). */
  var GRADE_FLIP_WINDOW_MS = 15 * 60 * 1000;
  function gradeTransitionsOf(existing, nowMs) {
    var rows = (existing && existing.grade_transitions) || [];
    var now = (typeof nowMs === "number") ? nowMs : Date.now();
    return rows.filter(function (r) {
      return r && r.before && r.after && r.before !== r.after &&
        typeof r.at === "number" &&
        r.at > now - GRADE_FLIP_WINDOW_MS && r.at <= now;
    });
  }
  function isAlternatingBeforeDue(existing, gradeLabel, nowMs) {
    if (!existing || entryDue(existing, nowMs)) return false;
    var calc = localGradeResult(gradeLabel, existing, false);
    if (!calc || calc.mastery === existing.mastery_level) return false;
    var rows = gradeTransitionsOf(existing, nowMs);
    if (rows.length < 2) return false;
    var prev = rows[rows.length - 2], last = rows[rows.length - 1];
    /* Chỉ khóa lật qua lật lại cùng một cặp mức; chuỗi học thật
     * unknown->known->forgotten->known vẫn áp, lật tiếp mới khóa. */
    var pureFlipFlop = prev.before === last.after &&
      prev.after === last.before;
    return pureFlipFlop && last.before === calc.mastery;
  }
  /* Luat moi 16/12/2026: co tien do chua toi han thi MOI nut
   * cham bi chan; sua nham bang rollback lan moi nhat. */
  function isBeforeDue(existing, nowMs) {
    return !!existing && !!existing.last_marked_at &&
      !entryDue(existing, nowMs);
  }
  function everKnownOf(existing) {
    return existing ? (!!existing.ever_known ||
      existing.mastery_level === "known" ||
      existing.mastery_level === "forgotten") : false;
  }
  function localGradeResult(gradeLabel, existing, isDue) {
    var g = GRADE_API[gradeLabel] || gradeLabel;
    if (g !== "again" && g !== "hard" && g !== "good") return null;
    var everKnown = everKnownOf(existing);
    var mastery, reps;
    if (!existing) {
      mastery = MASTERY_BY_GRADE[g];
      reps = (g === "again" ? 0 : 1);
      everKnown = (g === "good");
    } else if (everKnown) {
      if (g === "again") { mastery = "forgotten"; reps = 0; }
      else if (g === "hard") { mastery = "half"; reps = existing.reps + 1; }
      else {
        mastery = "known";
        var due = (typeof isDue === "boolean") ? isDue : entryDue(existing);
        reps = (existing.mastery_level === "known" && !due)
          ? existing.reps : existing.reps + 1;
      }
    } else {
      mastery = MASTERY_BY_GRADE[g];
      var due2 = (typeof isDue === "boolean") ? isDue : entryDue(existing);
      reps = (g === "again" ? 0
        : (existing.mastery_level === "half" && g === "hard" && !due2)
          ? existing.reps : existing.reps + 1);
      if (g === "good") everKnown = true;
    }
    return { grade: g, mastery: mastery, reps: reps, everKnown: everKnown };
  }
  function fsrsD0(g) {
    return Math.min(10, Math.max(1, FSRS_W[4] - Math.exp(FSRS_W[5] * (g - 1)) + 1));
  }
  function fsrsNext(existing, gradeLabel, nowMs) {
    var grade = GRADE_API[gradeLabel] || gradeLabel;
    if (grade !== "again" && grade !== "hard" && grade !== "good") return null;
    if (isRepeatBeforeDue(existing, grade, nowMs) ||
        isAlternatingBeforeDue(existing, grade, nowMs)) {
      return { difficulty: existing.difficulty,
        stability: existing.stability,
        intervalDays: fsrsInterval(existing.stability),
        scheduleUnchanged: true };
    }
    var w = FSRS_W, g = FSRS_GRADE_NUM[grade];
    if (!existing || typeof existing.stability !== "number" ||
        typeof existing.difficulty !== "number") {
      var s0 = Math.max(w[g - 1], 0.1);
      return { difficulty: fsrsD0(g), stability: s0, intervalDays: fsrsInterval(s0) };
    }
    var D = existing.difficulty, S = existing.stability;
    var elapsedMs = (nowMs || Date.now()) - Date.parse(existing.last_marked_at || 0);
    var t = isNaN(elapsedMs) ? 1 : elapsedMs / 86400000;
    var dPrime = D + (-w[6] * (g - 3)) * (10 - D) / 9;
    var dNext = Math.min(10, Math.max(1, w[7] * fsrsD0(4) + (1 - w[7]) * dPrime));
    var sNext;
    if (t < 1) {
      sNext = S * Math.exp(w[17] * (g - 3 + w[18]));
      if (g >= 2) sNext = Math.max(sNext, S);
    } else {
      var R = Math.pow(1 + (19 / 81) * t / S, -0.5);
      if (grade === "again") {
        var sF = w[11] * Math.pow(D, -w[12]) * (Math.pow(S + 1, w[13]) - 1) *
          Math.exp(w[14] * (1 - R));
        sNext = Math.min(sF, S);
      } else {
        var h = grade === "hard" ? w[15] : 1;
        sNext = S * (1 + Math.exp(w[8]) * (11 - D) * Math.pow(S, -w[9]) *
          (Math.exp(w[10] * (1 - R)) - 1) * h);
      }
    }
    return { difficulty: dNext, stability: sNext, intervalDays: fsrsInterval(sNext) };
  }
  /* Ghi một lần chấm vào gradeCache dùng chung (local-first, pushed=false
   * để Sync đẩy sau kèm grade/client_event_id/source). Trả entry mới
   * hoặc null nếu mức chấm không hợp lệ. */
  function applyToCache(cache, kind, gradeLabel, source, nowMs) {
    if (!cache || !kind || !kind.id) return null;
    var key = (kind.kind === "custom" ? "c:" : "w:") + kind.id;
    var existing = cache[key] || null;
    var now = (typeof nowMs === "number") ? nowMs : Date.now();
    /* Truoc han: no-op toan phan, khong event/pending/session. */
    if (isBeforeDue(existing, now)) return null;
    var calc = localGradeResult(gradeLabel, existing,
      existing ? entryDue(existing, now) : undefined);
    if (!calc) return null;
    /* Anchor due_at khi cham den han muon. */
    var anchorMs = existing ? fsrsDueAt(existing) : now;
    if (!anchorMs) anchorMs = now;
    var fsrs = fsrsNext(existing, gradeLabel, anchorMs);
    if (!fsrs) return null;
    var prevSnapshot = existing ? {
      mastery_level: existing.mastery_level,
      last_marked_at: existing.last_marked_at,
      reps: existing.reps, difficulty: existing.difficulty,
      stability: existing.stability,
      ever_known: everKnownOf(existing),
      grade: existing.grade || null,
      client_event_id: existing.client_event_id || null,
      graded_at: existing.graded_at || null,
      anchor_at: existing.anchor_at || null,
      pushed: existing.pushed !== false
    } : null;
    var entry = {
      word_id: kind.kind === "custom" ? null : kind.id,
      custom_word_id: kind.kind === "custom" ? kind.id : null,
      mastery_level: calc.mastery,
      last_marked_at: new Date(anchorMs).toISOString(),
      anchor_at: new Date(anchorMs).toISOString(),
      graded_at: new Date(now).toISOString(),
      prev_snapshot: prevSnapshot,
      reps: calc.reps,
      difficulty: fsrs.difficulty, stability: fsrs.stability,
      ever_known: calc.everKnown,
      grade: calc.grade, pushed: false,
      source: source || "study_card",
      schedule_unchanged: false,
      client_event_id: (window.crypto && crypto.randomUUID)
        ? crypto.randomUUID() : (Date.now() + "-" + Math.random())
    };
    cache[key] = entry;
    return entry;
  }
  /* Rollback lan moi nhat trong cache: chua cham -> xoa entry;
   * den han -> khoi phuc prev_snapshot (da qua han, bam lai ngay).
   * Tra {entry|null, expected_client_event_id, rollback_event_id,
   * was_pushed} hoac null neu khong co lan cham de huy. Lan cham
   * chua sync (pushed=false) triet tieu local, khong gui server. */
  function rollbackCache(cache, kind) {
    if (!cache || !kind || !kind.id) return null;
    var key = (kind.kind === "custom" ? "c:" : "w:") + kind.id;
    var existing = cache[key] || null;
    if (!existing || !existing.client_event_id) return null;
    if (!("prev_snapshot" in existing)) return null;
    var expected = existing.client_event_id;
    var wasPushed = existing.pushed !== false;
    var prev = existing.prev_snapshot;
    var restored = null;
    if (prev) {
      restored = {
        word_id: kind.kind === "custom" ? null : kind.id,
        custom_word_id: kind.kind === "custom" ? kind.id : null,
        mastery_level: prev.mastery_level,
        last_marked_at: prev.last_marked_at,
        anchor_at: prev.anchor_at || prev.last_marked_at,
        graded_at: prev.graded_at,
        reps: prev.reps, difficulty: prev.difficulty,
        stability: prev.stability, ever_known: prev.ever_known,
        grade: prev.grade, client_event_id: prev.client_event_id,
        prev_snapshot: null, pushed: true,
        source: existing.source || "study_card"
      };
      cache[key] = restored;
    } else {
      delete cache[key];
    }
    return { entry: restored,
      expected_client_event_id: expected,
      rollback_event_id: (window.crypto && crypto.randomUUID)
        ? crypto.randomUUID() : (Date.now() + "-" + Math.random()),
      was_pushed: wasPushed };
  }

  /* Đoạn đường cong quên cho modal mini Tra cứu.
   * Luật biểu đồ (Chủ tịch bổ sung 10:32 15/12/2026):
   * - Lần chấm đầu: chưa chấm -> [] (trạng thái trống, không bịa quá
   *   khứ); chấm lần đầu xong chỉ có đoạn hiện tại bắt đầu hôm nay +
   *   dự kiến, không đoạn quá khứ nào.
   * - Quên (again khi đã từng thuộc): reps về 0 (localGradeResult) nhưng
   *   biểu đồ GIỮ toàn bộ đoạn quá khứ từ lịch sử chấm; đoạn hiện tại
   *   tính lại theo difficulty/stability mới sau Quên và dự kiến tính
   *   lại từ đó — không xóa/làm lại quá khứ.
   * - Quá khứ chỉ từ history thật (grade_history khi đã live hoặc sự
   *   kiện vừa chấm trong phiên); không có history thì chỉ hiện tại +
   *   dự kiến. Dự kiến: ôn Đã thuộc đúng hạn liên tiếp (FSRS good). */
  function curveSegments(entry, history, nowMs) {
    var now = nowMs || Date.now();
    var rows = (history || []).filter(function (h) {
      return h && h.graded_at && !isNaN(Date.parse(h.graded_at)) &&
        typeof h.stability_after === "number" && h.stability_after > 0;
    }).slice().sort(function (a, b) {
      return Date.parse(a.graded_at) - Date.parse(b.graded_at);
    });
    var cur = entry || null;
    if (!cur && rows.length) {
      var last = rows[rows.length - 1];
      cur = { difficulty: last.difficulty_after, stability: last.stability_after,
        last_marked_at: last.graded_at, reps: last.reps_after,
        mastery_level: last.mastery_after };
    }
    if (!cur || !cur.last_marked_at ||
        typeof cur.stability !== "number" || !(cur.stability > 0)) return [];
    var segments = [];
    for (var i = 0; i + 1 < rows.length; i++) {
      segments.push({ kind: "past",
        start: Date.parse(rows[i].graded_at),
        end: Date.parse(rows[i + 1].graded_at),
        stability: rows[i].stability_after,
        retrievabilityAtDue: fsrsRetrievability(rows[i].stability_after,
          (Date.parse(rows[i + 1].graded_at) -
            Date.parse(rows[i].graded_at)) / 86400000),
        grade: rows[i].grade || null,
        repsAfter: (typeof rows[i].reps_after === "number") ? rows[i].reps_after : null });
    }
    var curStart = Date.parse(cur.last_marked_at);
    var curInterval = fsrsInterval(cur.stability);
    var due = curStart + curInterval * 86400000;
    segments.push({ kind: "current", start: curStart, end: due,
      renderEnd: Math.max(due, now),
      stability: cur.stability, intervalDays: curInterval,
      retrievabilityAtDue: fsrsRetrievability(cur.stability, curInterval),
      grade: cur.grade || (rows.length ? rows[rows.length - 1].grade : null),
      repsAfter: (typeof cur.reps === "number") ? cur.reps : null,
      firstGrade: rows.length <= 1 && Math.abs(now - curStart) < 86400000 });
    var sim = { difficulty: cur.difficulty, stability: cur.stability,
      last_marked_at: new Date(curStart).toISOString() };
    /* Qua han: du kien tinh tu luc on gia dinh bay gio, khong ve
     * nhu da on dung han trong qua khu va reset R truoc now. */
    var simStart = Math.max(due, now);
    for (var k = 0; k < 3; k++) {
      var nxt = fsrsNext(sim, "good", simStart);
      if (!nxt) break;
      var iv = fsrsInterval(nxt.stability);
      segments.push({ kind: "projected", start: simStart,
        end: simStart + iv * 86400000, stability: nxt.stability,
        intervalDays: iv,
        retrievabilityAtDue: fsrsRetrievability(nxt.stability, iv),
        grade: "good", repsAfter: null });
      sim = { difficulty: nxt.difficulty, stability: nxt.stability,
        last_marked_at: new Date(simStart).toISOString() };
      simStart = simStart + iv * 86400000;
    }
    return segments;
  }
  window.MarubatsuGrade = {
    GRADE_API: GRADE_API,
    entryDue: entryDue,
    isKnownBeforeDue: isKnownBeforeDue,
    isRepeatBeforeDue: isRepeatBeforeDue,
    isAlternatingBeforeDue: isAlternatingBeforeDue,
    everKnownOf: everKnownOf,
    localGradeResult: localGradeResult,
    fsrsNext: fsrsNext,
    fsrsInterval: fsrsInterval,
    fsrsDueAt: fsrsDueAt,
    fsrsRetrievability: fsrsRetrievability,
    applyToCache: applyToCache,
    isBeforeDue: isBeforeDue,
    rollbackCache: rollbackCache,
    curveSegments: curveSegments
  };
})();
