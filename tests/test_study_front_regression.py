"""Regression: mat truoc chi cach viet, Minimal an dap an, hang cham tren vung viet.

Goc loi: PR #281 (2c14cde) ep meaningShown=true khi Minimal + dua hang
cham xuong duoi vung viet; PR #283 bo luoi hai cot nhung khong khoi
phuc hai diem nay. Test cu ma hoa sai spec (assert meaningShown=
minimalMode, grade row below mainGrid) nen khong bat duoc.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
]


def _texts():
    return [(f, f.read_text(encoding="utf-8")) for f in FILES]


def test_minimal_does_not_auto_show_answer():
    for f, s in _texts():
        assert "meaningShown = minimalMode" not in s, f
        assert "if (minimalMode && curWord()) { meaningShown = true" not in s, f
        assert "meaningShown = false;" in s, f


def test_front_scrubs_romaji_meaning_and_single_reading_copy():
    for f, s in _texts():
        assert 'romaEl.textContent = "…";' in s, f
        assert 'meanEl.textContent = "…";' in s, f
        assert s.count('class="copy-btn') == 1, f
        # Copy luon hien: mat truoc copy cach viet (khong lo dap an),
        # hien dap an moi copy cach doc; khong copy romaji/nghia.
        assert 'data-copy-field="written"' in s, f
        assert 'copyBtn.dataset.copyField = formShown ? "reading" : "written";' in s, f
        for field in ("romaji", "meaning"):
            assert f'data-copy-field="{field}"' not in s, (f, field)
        assert "answerReading" not in s, f  # cach doc thay the, khong ca hai


def test_grade_row_between_reading_card_and_writing():
    for f, s in _texts():
        face = s.index('id="wordFace"')
        grade = s.index('id="studyButtonRow"')
        write = s.index('id="writeCol"')
        assert face < grade < write, f
        assert "body.study-minimal #studyButtonRow { display: none" not in s, f


def test_front_written_form_keeps_kanji_never_reading_fallback():
    """Production 11/12: mat truoc thieu kanji (hien kana cach doc).

    Mat truoc phai la written_form day du; thieu written_form thi …
    chu tuyet doi khong fallback reading. Chi khi hien dap an cach
    doc kana moi thay the o hang chinh.
    """
    for f, s in _texts():
        assert "function frontWrittenForm(w)" in s, f
        assert "function revealedReadingForm(w)" in s, f
        assert "wf.textContent = frontWrittenForm(w)" in s, f
        assert "wf.textContent = w.written_form" not in s, f
        assert "var reading = w.reading" not in s, f


def test_cache_delta_preserves_written_form_and_sw_bumped():
    offline = (ROOT / "frontend/assets/offline-data.js").read_text(encoding="utf-8")
    assert "written_form" in offline and "merged[f] = it[f]" in offline
    assert "prev[f]" in offline  # delta thieu/rong khong ghi de mat kanji
    gen_sw = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
    assert "CACHE = 'marubatsu-__BUILD__'" in gen_sw  # CACHE tu dong, prod khong ket shell cu


def test_front_word_centered_horizontally():
    """Mat truoc can giua ngang moi che do; tu dai xuong hang van giua."""
    for f, s in _texts():
        assert "grid-template-columns: minmax(0,1fr) fit-content(100%) minmax(0,1fr);" in s, f
        assert ".word-form-row #wordForm { grid-column: 2; justify-self: center;" in s, f
        assert "overflow-wrap: anywhere; text-align: center; }" in s, f
        assert "text-align: center; }" in s, f


def test_next_word_always_visible_clickable_before_grade():
    """Chu tich bo hide 11/12 23:57: Tu tiep theo luon hien, bam
    duoc chua cham; Da thuoc tu sang, Chua/50-50/Quen o lai."""
    for f, s in _texts():
        assert "next-visible" not in s, f
        assert "#nextWord { flex: none; height: 34px; padding: 0 12px; font-size: 13.5px; }" in s, f
        assert "nx.disabled = !curWord() || curIdx >= words.length - 1" in s, f
        assert "scheduleGradeAdvance(w, grade)" in s, f
        assert "cancelGradeAdvance()" in s, f


def test_one_queue_path_for_one_or_many_lessons():
    """Chon/doi Hang doi ap ngay cho 1/nhieu bai; nut Hoc cac bai da
    chon luon hien (disabled khi 0 bai/con 0), khong Thu tu hoc,
    khong loc Da thuoc/50-50."""
    for f, s in _texts():
        assert "Học các bài đã chọn" in s, f
        assert "Thứ tự học" not in s, f
        assert 'id="multiSelectStart"' in s, f
        assert 'id="multiSelectBar"' in s, f
        assert 'id="multiSelectToggle"' in s, f
        assert 'startBtn.disabled = !selectedLessonIds.length || remain === 0 || remain === "…"' in s, f
        assert 'bar.classList.remove("hidden")' in s, f
        assert 'id="deckModeGroup"' not in s, f
        assert 'data-deck-filter="half"' not in s, f
        assert 'data-deck-filter="known"' not in s, f
        for value in ("default", "all", "unlearned", "unknown", "due"):
            assert f'data-deck-filter="{value}"' in s, (f, value)
        # Nhan Hang doi: Tuan tu/Ngau nhien/Chua hoc/Chua thuoc/Den han,
        # filter value giu nguyen; mac dinh ban dau (chua state) Ngau nhien.
        assert ('id="deckFilterLabel" class="dropdown-label">Ngẫu nhiên</span>' in s
                or "label='Ngẫu nhiên'" in s), f
        assert 'aria-label="Hàng đợi: Ngẫu nhiên"' in s, f
        assert 'data-value="Tuần tự" data-deck-filter="default">Tuần tự</button>' in s, f
        assert 'data-value="Ngẫu nhiên" data-deck-filter="all">Ngẫu nhiên</button>' in s, f
        assert 'data-value="Chưa học" data-deck-filter="unlearned">Chưa học</button>' in s, f
        assert 'data-value="Chưa thuộc" data-deck-filter="unknown">Chưa thuộc</button>' in s, f
        assert 'data-value="Đến hạn" data-deck-filter="due">Đến hạn</button>' in s, f
        assert "Hàng đợi: Mặc định" not in s, f
        assert 'data-value="Tất cả" data-deck-filter="all"' not in s, f
        assert 'var deckMode = "random";' in s, f
        assert 'var deckFilter = "all";' in s, f
        assert '{ default: "Tuần tự", all: "Ngẫu nhiên", unlearned: "Chưa học", unknown: "Chưa thuộc", due: "Đến hạn" }' in s, f
        assert "Ngẫu nhiên (mặc định ban đầu) và Tuần tự cùng một tập:" in s, f
        assert 'if (f === "default" || f === "all") return !e || !entryEverKnown(e) || statsEntryDue(e);' in s, f
        assert 'if (f === "all") return true;' not in s, f
        # State cu: normalize fallback khong doi (all+sequential -> Tuan tu),
        # reload giu deck_order/vi tri qua reorderDeckByIds.
        assert 'if (v === "all") return legacyMode === "random" ? "all" : "default";' in s, f
        assert "reorderDeckByIds(target.deck_order);" in s, f
        # Fresh Ngau nhien: ghi deck_order local ngay lan dau (updated_at
        # null) + reconcile catalog xep lai theo deck_order da luu.
        assert "if (!target && curWord()) persistRestoredPositionLocal(null);" in s, f
        assert "var savedOrder = studyState && Array.isArray(studyState.deck_order)" in s, f
        assert "queuePartial && target && Array.isArray(target.deck_order)" in s, f
        assert "function applyQueue(opts)" in s, f
        assert "return applyQueue();" in s, f  # toggle/range/clear
        assert 'deckFilter = ["default", "all", "unlearned", "unknown", "due"]' in s, f
        assert "selected_lesson_ids: selectedLessonIds.slice()" in s, f
        assert "queue_empty: selectedLessonIds.length === 0" in s, f
        assert 'if (f === "unknown") return e.mastery_level === "unknown";' in s, f
        assert "words = shuffledWordsForLesson(ls.id)" not in s, f
    sync = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")
    assert "function normalizeDeckFilter(value, legacyMode)" in sync
    assert "queue_empty" in sync


def test_grade_next_counter_denominator_and_empty_queue():
    """Cham Da thuoc -> Tu tiep theo chi sang 1 tu, mau so giam ngay
    (khong doi reload); hang doi rong an the, khong the …; so dem tai
    dau dung snapshot + reconcile catalog nen ke ca da tuong tac."""
    for f, s in _texts():
        assert 'id="studyEmpty"' in s, f
        assert 'id="studyCard" class="hidden ' in s, f
        assert "function noteGradedQueueMembership(w)" in s, f
        assert "function advanceFromKnownGrade()" in s, f
        assert "if (pendingGradeAdvance) { advanceFromKnownGrade(); return; }" in s, f
        assert "var removed = removePendingExcludedCurrent();" in s, f
        assert "queueCountSnapshot = Math.max(0, queueCountSnapshot - 1)" in s, f
        assert "selected_word_count: selectedCountSnapshot" in s, f
        assert "queue_word_count: queueCountSnapshot" in s, f
        assert "function reconcileQueueAfterCatalog()" in s, f
        assert "if (reconcileQueueAfterCatalog()) return Promise.resolve(true);" in s, f
        assert "placeDeckFilterDropdown(true)" in s, f
        assert 'wf0.textContent = "…"' not in s, f


def test_selected_lessons_button_only_scrolls_to_study_card():
    """Chu tich 12/12 06:40: Hoc cac bai da chon chi cuon muot toi
    the hoc; khong loc/tao hang doi/doi chon-loc/tien do/tu hien tai."""
    for f, s in _texts():
        i = s.index('var msStart = $("multiSelectStart");')
        handler = s[i:s.index("});", i)]
        assert "scrollStudyCardIntoView();" in handler, f
        for forbidden in ("applyQueue(", "setDeckFilter(", "clearLessonSelection(",
                          "renderWord(", "saveStudyState(", "loadUserInteracted ="):
            assert forbidden not in handler, (f, forbidden)
        assert "cuộn nhanh tới thẻ học" in s, f
        assert "bắt đầu từ đầu hàng đợi" not in s, f


def test_grade_next_click_crossing_auto_advance_does_not_skip_word():
    """QA live 12/12 sau #299 van nhay bo tu ke tiep 2/2 lan: click Tu
    tiep theo khoi phat trong 900ms cho tu chuyen nhung dang ky sau khi
    timer da sang tu moi thi handler cu ap len tu moi, nhay them 1 tu.
    Chong lap: pointerdown/keydown dung timer giu pending cho click tieu
    thu dung 1 luot; click dang ky muon trong 700ms sau tu chuyen bi bo
    qua; bam lai sau cua so van sang tu binh thuong.
    QA310 sau #307 (deploy #310) van nhay bo 毎日: cua so 700ms qua
    ngan so voi do tre live/cuon muot va tinh theo luc handler chay.
    Goc con lai: cua so 1500ms tinh theo moc BAT DAU bam
    (event.timeStamp cua pointerdown/keydown, cung dong ho
    performance.now voi moc tu chuyen); tu chuyen khong cuon muot
    lam nut Tiep di chuyen duoi con tro."""
    for f, s in _texts():
        assert "function holdGradeAdvanceForNextPress(e)" in s, f
        assert "function releaseGradeAdvanceHold()" in s, f
        assert "function armGradeAdvanceTimer()" in s, f
        assert 'nx.addEventListener("pointerdown", holdGradeAdvanceForNextPress)' in s, f
        assert 'nx.addEventListener("pointercancel", releaseGradeAdvanceHold)' in s, f
        # QA314: pointerleave khong duoc xoa moc bam/hen lai timer
        assert 'nx.addEventListener("pointerleave", releaseGradeAdvanceHold)' not in s, f
        assert 'window.addEventListener("pointerup"' in s, f
        # QA314 goc con lai: hang cham an bang display:none lam nut
        # Tiep nhay trai 123px (390) / 105px (768) trong 900ms cho
        # roi nhay lai; bam vao vi tri cu roi vao nut Da thuoc cua
        # tu moi -> tu chuyen tiep, nhay bo tu ke. An phai giu cho.
        assert "#gradeRow.hidden { visibility: hidden; pointer-events: none; }" in s, f
        assert "#gradeRow.hidden { display: none; }" not in s, f
        # Bam bat dau truoc tu chuyen: bo qua bat ke click tre bao lau
        assert "if (pressStartedAt && pressStartedAt <= lastKnownAdvanceAt) return;" in s, f
        assert "clickAt - pressStartedAt < 3000" not in s, f
        assert "var NEXT_AFTER_KNOWN_GRACE_MS = 1500;" in s, f
        assert "nextPressStartedAt = (e && e.timeStamp) || performance.now();" in s, f
        assert "lastKnownAdvanceAt = performance.now();" in s, f
        assert "if (intentAt - lastKnownAdvanceAt < NEXT_AFTER_KNOWN_GRACE_MS) return;" in s, f
        assert "scrollStudyCardIntoView(true);" in s, f
        assert "onlyIfOffscreen" in s, f
        # thu tu handler: tieu thu pending truoc, cua so chong nhay sau
        i = s.index('nx.addEventListener("click"')
        handler = s[i:i + 1600]
        assert handler.index("pendingGradeAdvance") < handler.index("lastKnownAdvanceAt"), f


def test_answer_panel_centered_and_copy_does_not_push_reading():
    """Chu tich 12/12: chua thay can giua o #answerPanel. Trinh tu:
    mat truoc (placeholder …) -> hien dap an (romaji/NGHIA/nghia +
    nut copy cach doc) -> an lai, desktop/mobile sang/toi Minimal
    bat/tat, tu ngan/dai: panel/romaji/nhan/nghia/placeholder deu
    can giua, cach doc dung tam khong bi nut copy day, khong nhay.
    Goc cu: panel chi can giua trong Minimal; hang chinh flex center
    gom ca nut copy nen chu lech tam khi hien dap an."""
    for f, s in _texts():
        assert "#answerPanel { display: grid;" in s, f
        assert "text-align: center; justify-items: center; }" in s, f
        assert ".answer-romaji-row, .answer-meaning-row {" in s, f
        assert "justify-content: center;\n    gap: 8px; min-width: 0; width: 100%; text-align: center; }" in s, f
        assert "align-items: center;\n    min-width: 0; width: 100%; text-align: center; }" in s, f
        assert "#answerRomaji { overflow-wrap: anywhere; min-width: 0; text-align: center; }" in s, f
        assert "#answerMeaning { overflow-wrap: anywhere; text-align: center; }" in s, f
        # Copy/Nghe bong bong tuyet doi goc the, khong nam trong hang
        # chu nen khong day cach doc lech tam; du phong doi xung.
        assert "#cardCornerActions { display: flex;" in s, f  # 15/12 hang tren chu
        assert ".word-form-row { padding: 2px 12px 0; box-sizing: border-box; }" in s, f
        assert ".word-form-row { padding: 0 96px; }" not in s, f
        assert "#cardCornerActions { display: flex; flex-direction: row; flex-wrap: nowrap;" in s, f
        assert "display: flex; align-items: center; justify-content: center;\n    gap: 8px; min-width: 0; }" not in s, f


def test_tablet_768_no_horizontal_overflow():
    """Tran ngang Hoc o tablet 768 (12/12, do Eruda/Playwright VM):
    sidebar ~232px lam the con ~496px nhung ke sach luoi co dinh
    8x80px+gap=696px (docSW 969) va hang cham nhan day du chi gon
    o <=639px nen nut Tu tiep theo day ra ngoai the (right 832).
    Trinh tu: mo Hoc 390/768/1440 sang/toi/Minimal, docSW==vw,
    sach + hang cham nam trong the; ke sach B auto-fill 1fr
    sach max 64px 5:7 moi co, nhan day du nhu cu."""
    for f, s in _texts():
        assert "grid-template-columns: repeat(auto-fill, minmax(min(56px, 100%), 1fr));" in s, f
        assert "aspect-ratio: 5 / 7;" in s, f
        assert "repeat(8, 80px)" not in s, f
        # luoi co dinh 8 cot khong con ap tu 768 (goc tran ngang)
        assert "@media (min-width: 768px){\n    #bookGrid" not in s, f
        # hang cham gon (nhan rut 50-50/Tiep) ap toi tablet 1023
        i = s.index("@media (max-width: 1023px) {")
        block = s[i:i + 1400]
        assert "#studyButtonRow { justify-content: center;" in block, f
        assert ".grade-btn { flex: 1 1 0; min-width: 0;" in block, f
        assert "#nextWord .next-label { display: none; }" in block, f
        assert "#nextWord .next-label-short { display: inline; }" in block, f
        # Khong con FAB gop y de len nut Tu tiep theo (khach footer,
        # dang nhap dropdown profile — chuan main 12/12)
        assert "#feedbackFab" not in s, f


def test_listen_bubble_beside_always_visible_copy():
    """Nghe bong bong canh Copy goc the (12/12). Trinh tu: mat truoc
    Copy/Nghe hien, Copy lay cach viet khong lo dap an -> bam Nghe
    trang thai dang phat ro, mat truoc nguyen -> hien dap an Copy lay
    cach doc -> an lai Copy ve cach viet; Minimal van hien vi cum
    trong #wordFace, hang viet khong con nut Nghe rieng."""
    for f, s in _texts():
        face = s.index('id="wordFace"')
        cluster = s.index('id="cardCornerActions"')
        listen = s.index('id="listenBtn"')
        copy_btn = s.index('id="copyWordBtn"')
        panel = s.index('id="answerPanel"')
        assert face < cluster < listen < copy_btn < panel, f
        # The tren B: row2 nam trong Cai dat the tren, truoc the hoc
        row2 = s[s.index('id="studyToolbarRow2"'):s.index('id="studyCard"')]
        assert 'id="listenBtn"' not in row2, f
        assert s.count('id="listenBtn"') == 1, f
        # vung bam 44px, bong hien thi nho 28px
        assert ".card-bubble-btn { width: 44px; height: 44px;" in s, f
        assert ".card-bubble-btn .bubble-face { width: 28px; height: 28px;" in s, f
        # Copy luon hien o ca hai trang thai, khong an theo shown nua
        assert 'copyBtn.classList.toggle("hidden", !shown)' not in s, f
        assert 'copyBtn.disabled = !shown' not in s, f
        assert 'copyBtn.dataset.copyField = formShown ? "reading" : "written";' in s, f
        # trang thai dang phat ro + reset khi dung/xong/loi
        assert 'id="listenBtn" class="card-bubble-btn" aria-label="Nghe cách đọc" aria-pressed="false"' in s, f
        assert "function setListenPlaying(playing)" in s, f
        assert 'lb.classList.toggle("is-playing", !!playing);' in s, f
        assert "#listenBtn.is-playing .bubble-face" in s, f
        assert "setListenPlaying(true);" in s, f
        assert s.count("setListenPlaying(false);") >= 2, f
        # bam Copy/Nghe khong kich cu chi hien/an dap an cua the
        assert 'e.target.closest(".copy-btn, #listenBtn")' in s, f
        # Minimal an vung viet nhung khong an cum bong bong trong the
        assert "body.study-minimal #cardCornerActions" not in s, f


def test_requeue_countdown_again_half_session_flow():
    """UX 12/12 10:49/10:51/10:56, dung trinh tu: cham Chua/Quen ->
    dap an + thanh 4s -> xep cuoi buoi (tran 3); cham 50-50 -> 3s ->
    chen dau nhom dot da cham trong buoi, chong lap sau 1 tu, FIFO;
    counter mau so khong doi; Tiep qua ngay khong nhay/cham dup;
    doi bai/filter huy hen; thanh 5px mot mau HSL khong gradient,
    giu cho 0px, reduced-motion steps."""
    for f, s in _texts():
        # thanh + chu bao nam duoi nghia, tren hint, trong the
        panel = s.index('id="answerPanel"')
        bar = s.index('id="requeueBarWrap"')
        note = s.index('id="requeueNote"')
        hint = s.index('id="cardFlipHint"')
        assert panel < bar < note < hint, f
        assert "#requeueBarWrap { height: 5px;" in s, f
        assert "border-radius: 999px" in s[s.index("#requeueBarWrap"):s.index("#requeueBarWrap") + 300], f
        assert "#requeueNote { min-height: 18px;" in s, f  # giu cho, gon hon 15/12
        assert 'aria-hidden="true"><div id="requeueBar">' in s, f
        # mot mau HSL noi suy, khong gradient tren thanh
        assert "function requeueBarColor(ratio)" in s, f
        assert "[142, 71, 40]" in s and "[45, 93, 47]" in s and "[0, 72, 51]" in s, f
        bar_css = s[s.index("#requeueBar {"):s.index("#requeueBar {") + 200]
        assert "linear-gradient" not in bar_css, f
        assert "prefers-reduced-motion: reduce" in s, f
        assert "Math.ceil(remaining / 1000)" in s, f  # steps theo giay
        # thoi luong + tran + nhan on lai
        assert 'var durationMs = kind === "half" ? 3000 : 4000;' in s, f
        assert "var SESSION_REQUEUE_MAX = 3;" in s, f
        assert "Đã xếp cuối hàng đợi · tự chuyển sau 4 giây" in s, f
        assert "Sẽ gặp lại sớm trong buổi này · tự chuyển sau 3 giây" in s, f
        assert "Ôn lại trong buổi này · lần " in s, f
        assert "Hết hàng đợi buổi này — còn 1 từ chưa thuộc." in s, f
        assert 'id="studyEmptyReview"' in s and "Ôn lại từ này" in s, f
        # xep cuoi / chen truoc nhom / chong lap sau 1 tu / mot ban duy nhat
        assert "function advanceFromRequeue(pending)" in s, f
        assert "words.splice(curIdx, 1);" in s, f
        assert "insertAt = words.length; // xep cuoi hang doi buoi" in s, f
        assert "insertAt = halfRequeueInsertIndex();" in s, f
        assert "function isSessionGradedBatchWord(w)" in s, f
        assert "isPriorityQueueWord" not in s, f
        # mau so buoi khong doi: Chua/50-50 khong tru membership
        grade = s[s.index('document.querySelectorAll(".grade-btn")'):]
        assert "scheduleRequeueAdvance(w, grade);" in grade, f
        assert grade.index("noteGradedQueueMembership(w);") < grade.index("scheduleRequeueAdvance(w, grade);"), f
        # khoa hang cham + chong cham dup + Tiep tieu thu dung 1 luot
        assert "if (pendingGradeAdvance) return; // dang cho tu chuyen: chong cham dup" in s, f
        assert 'if (pendingGradeAdvance) { advanceFromKnownGrade(); return; }' in s, f
        # doi bai/filter huy hen ngay trong applyQueue
        aq = s[s.index("function applyQueue(opts)"):]
        assert aq.index("cancelGradeAdvance();") < aq.index("var seq = ++queueApplySeq;"), f
        # giu the tam dung, tha chay tiep
        assert "pauseRequeueCountdown();" in s and "resumeRequeueCountdown();" in s, f
        # reload giu dem/nhan/y dinh qua checkpoint JSON, khong schema moi
        assert "session_requeue_counts" in s and "session_review_rounds" in s, f
        assert "session_pending_requeue" in s, f
        assert "scheduleRequeueAdvance(curWord(), opts.restoreTarget.session_pending_requeue.gradeLabel, true);" in s, f


def test_reload_default_does_not_resurrect_known_from_deck_order():
    """Trinh tu: chon 1/nhieu bai Mac dinh -> cham Thuoc -> reload
    ngay trong 900ms; snapshot deck_order cu cua Tat ca + filter
    Mac dinh; ever_known=false nhung mastery known/forgotten.
    Chi tu session Chua/Quen/50-50 chua known moi o lai deck buoi."""
    files = FILES + [ROOT / "frontend/content-only/study.html"]
    for f in files:
        s = f.read_text(encoding="utf-8")
        assert 'return !!e.ever_known || e.mastery_level === "known" || e.mastery_level === "forgotten";' in s, f
        assert "everKnown = entryEverKnown(entry);" in s, f
        assert "deck_order: words.filter(function (w) { return String(w.id) !== String(pendingExcludedWordId); })" in s, f
        aq = s[s.index("function applyQueue(opts)"):]
        assert "target.session_requeue_counts" in aq and "target.session_review_rounds" in aq, f
        assert "target.session_pending_requeue.word_id" in aq, f
        assert "sessionIds[String(w.id)]" in aq, f
        assert '!(e && e.mastery_level === "known")' in aq, f
        assert "if (wanted[String(w.id)] && !inDeck[String(w.id)])" not in aq, f


def test_half_inserts_at_head_of_session_graded_batch_only():
    """50-50 chen dau nhom dot da cham trong buoi, KHONG chen theo tu
    uu tien chua cham sap toi (Chua/Quen/Den han buoi truoc); chua co
    nhom da cham thi cuoi hang; nhieu 50-50 FIFO qua cac 50-50 lien
    tiep o dau nhom; tran 3/counter/Next giu nguyen."""
    for f, s in _texts():
        fn = s[s.index("function isSessionGradedBatchWord(w)"):]
        fn = fn[:fn.index("function saveSessionEndState()")]
        # moc duy nhat: nhan on lai trong buoi (ke ca reload khoi phuc)
        assert "return !!w && !!sessionReviewRounds[String(w.id)];" in fn, f
        # khong xet mastery/due cua tu chua cham sap toi lam moc
        assert "statsEntryDue" not in fn, f
        assert '"unknown"' not in fn and '"forgotten"' not in fn, f
        # chua co nhom -> cuoi hang; FIFO qua 50-50 lien tiep dau nhom
        assert "if (insertAt < 0) return words.length;" in fn, f
        assert "while (insertAt < words.length && isSessionHalfBatchWord(words[insertAt])) insertAt++;" in fn, f
        assert 'e.mastery_level === "half"' in fn, f
        # chong lap ngay + khong vuot cuoi hang
        assert "if (insertAt < curIdx + 1) insertAt = curIdx + 1;" in fn, f
        assert "if (insertAt > words.length) insertAt = words.length;" in fn, f
        # tran 3 + mot ban duy nhat + counter khong tru membership
        assert "var SESSION_REQUEUE_MAX = 3;" in s, f
        assert "words.splice(curIdx, 1);" in s, f
        assert "words.splice(insertAt, 0, w);" in s, f


def test_known_grade_900ms_countdown_bar():
    """Da thuoc: thanh mong dem nguoc trong 900ms cho nghia, mot mau
    HSL xanh->vang->do muot khong gradient, giu cho san (wrap 5px +
    note min-height) nen khong nhay; giu nut Tiep dung ca hen+thanh."""
    for f, s in _texts():
        assert "durationMs: 900, remainingMs: 900" in s, f
        paint = s[s.index("function paintRequeueBar()"):]
        paint = paint[:paint.index("function armGradeAdvanceTimer()")]
        assert 'pending.kind === "known"' not in paint, f
        assert "bar.style.background = requeueBarColor(ratio);" in paint, f
        assert "#requeueBarWrap { height: 5px;" in s, f
        assert "#requeueNote { min-height: 18px;" in s, f
        bar_css = s[s.index("#requeueBar {"):s.index("#requeueBar {") + 200]
        assert "linear-gradient" not in bar_css, f
        # mau moc: xanh 142 -> vang 45 -> do 0, noi suy HSL mot mau
        assert "[142, 71, 40]" in s and "[45, 93, 47]" in s and "[0, 72, 51]" in s, f
        # arm dung remainingMs chung 900/3000/4000, ve thanh moi kind
        arm = s[s.index("function armGradeAdvanceTimer()"):]
        arm = arm[:arm.index("function pauseRequeueCountdown()")]
        assert "var wait = Math.max(0, pending.remainingMs);" in arm, f
        assert 'pending.kind !== "known"' not in arm, f


def test_listen_reveals_answer_then_returns_to_manual():
    """Nghe chi doi #wordForm cach viet -> cach doc trong luc phat;
    romaji/nghia/#answerPanel chi theo manual (meaningShown/
    cardPeeking), khong lo DOM/a11y khi chi Nghe. Phat het/loi/
    dung/doi tu tat listenReveal ve dung manual (da hien san giu
    hien, dang an ve cach viet). Click/hold/press manual doc lap
    giua luc nghe; Copy dung mat #wordForm; Escape ve manual an."""
    for f, s in _texts():
        assert "var listenReveal = false;" in s, f
        assert "function manualAnswerShown() { return meaningShown || cardPeeking; }" in s, f
        assert "function wordFormShown() { return manualAnswerShown() || listenReveal; }" in s, f
        assert "answerShown" not in s, f
        render = s[s.index("function renderReadingLine()"):]
        render = render[:render.index("/* Bam/ban phim")]
        assert "var shown = manualAnswerShown();" in render, f
        assert "var formShown = wordFormShown();" in render, f
        assert 'panel.setAttribute("aria-hidden", shown ? "false" : "true");' in render, f
        assert 'panel.classList.toggle("answer-hidden", !shown);' in render, f
        # Manual an: romaji/nghia bi xoa khoi DOM ke ca dang Nghe;
        # #wordForm la cach doc khi formShown, cach viet khi khong.
        assert 'if (romaEl) romaEl.textContent = "…";' in render, f
        assert 'if (meanEl) meanEl.textContent = "…";' in render, f
        assert "setWordFormText(formShown ? reading : frontWrittenForm(w), !formShown);" in render, f
        # Copy dung mat dang thay: dang Nghe copy cach doc.
        assert 'copyBtn.dataset.copyField = formShown ? "reading" : "written";' in render, f
        # Bat dau phat moi doi #wordForm; het/loi/dung deu tat.
        speak = s[s.index("function speakWord()"):]
        speak = speak[:speak.index("/* ---------- pointer")]
        assert "listenReveal = true;" in speak, f
        assert speak.index("stopSpeaking();") < speak.index("listenReveal = true;"), f
        assert "endListenReveal(); // phat het/loi: tra ve manual truoc do" in speak, f
        stop = s[s.index("function stopSpeaking()"):]
        stop = stop[:stop.index("function speakWord()")]
        assert "endListenReveal(); // dung am: tra ve manual" in stop, f
        # Loi truoc khi phat khong doi #wordForm.
        assert speak.index('done("Không có mạng")') < speak.index("listenReveal = true;"), f
        # Manual doc lap: click phim + bam nhanh chi lat meaningShown,
        # khong tat listenReveal giua luc nghe.
        assert s.count("meaningShown = !meaningShown;") == 2, f
        assert "meaningShown = !(meaningShown || listenReveal);" not in s, f
        # Cham chot hien + doi tu tat listenReveal, het am khong an lai.
        reveal = s[s.index("function revealMeaning()"):]
        reveal = reveal[:reveal.index("var COPY_SVG")]
        assert "listenReveal = false;" in reveal and "meaningShown = true;" in reveal, f
        render_word = s[s.index("function renderWord()"):]
        render_word = render_word[:render_word.index("var w = curWord();", render_word.index("stopSpeaking();"))]
        assert "listenReveal = false;" in render_word, f
        # Escape an ve manual an, het am khong hien lai.
        assert 'if (e.key === "Escape")' in s, f
        assert "meaningShown = false; cardPeeking = false; listenReveal = false;" in s, f
        # Copy/Nghe chan cu chi lat ngay pointerdown (capture).
        assert 'e.target.closest(".copy-btn, #listenBtn")' in s, f

    # pointerleave/cancel con tro khac khong tat peek dang giu (pen/touch)
    for f, s in _texts():
        cancel = s[s.index("function cancelPress(e)"):]
        cancel = cancel[:cancel.index('face.addEventListener("pointercancel"')]
        assert "if (!press || e.pointerId !== press.id) return;" in cancel, f

def test_lesson_characters_only_fetch_on_miss_or_version_change():
    """Cache net du + version khop thi 0 request: truoc day
    getLessonCharacters tra cache roi van fetchNoStore lam moi o nen
    moi lan chon bai/reload cum bai (1 request/bai). Chi miss hoac
    version lech moi fetch, lech ma co etag thi If-None-Match/304."""
    offline = (ROOT / "frontend/assets/offline-data.js").read_text(encoding="utf-8")
    start = offline.index("function getLessonCharacters(lessonId)")
    body = offline[start:offline.index("function clear()", start)]
    assert "entry.version === cur" in body
    assert "return entry.data" in body
    # Khong con fetch nen vo dieu kien khi cache du.
    assert "fetchLessonCharacters(lessonId).catch(function () {});\n        return cached" not in offline
    assert "headers['If-None-Match'] = entry.etag" in offline
    assert "res.status === 304" in offline
    assert "{ data: list, version: cur, etag: etag || null }" in offline
    # loadLessonFirst doc entry moi {data,version,etag} lan mang cu.
    assert "lessonCharacters = lessonCharsList(parts[5]);" in offline


def test_toolbar_row1_without_redundant_lesson_info_span():
    """Span thong tin #lessonLink trung chip bai va chiem cho (390:
    toolbar 101px, 768: 105px) da bo han khoi DOM/JS. Chip bai,
    Hang doi, Minimal, counter/trang thai con du; Minimal dung truoc
    counter de tablet Minimal khong tang chieu cao toolbar. SW bump
    de shell cu khong giu span da bo."""
    files = FILES + [ROOT / "frontend/content-only/study.html"]
    for f in files:
        s = f.read_text(encoding="utf-8")
        assert 'id="lessonLink"' not in s, f
        assert "lessonLink" not in s, f
        assert "linkHomeLesson" not in s, f
        # The tren B (Chu tich chon 03:24 15/12/2026): counter/trang thai
        # o thanh tom tat, chip bai/Hang doi/Minimal trong Cai dat the tren.
        top = s[s.index('id="todayStats"'):s.index('id="studyCard"')]
        for marker in (
            'id="lessonBadge"',
            'id="deckFilterLabel"',
            'id="deckFilterMenu"',
            'id="minimalToggle"',
            'id="wordCounterStatus"',
            'id="wordCounter"',
            'id="gradeStatus"',
        ):
            assert marker in top, (f, marker)
        assert top.index('id="wordCounterStatus"') < top.index('id="studyToolbarRow1"'), f
        assert top.index('id="lessonBadge"') < top.index('id="deckFilterLabel"'), f
        assert top.index('id="deckFilterLabel"') < top.index('id="minimalToggle"'), f
    gen_sw = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
    assert "CACHE = 'marubatsu-__BUILD__'" in gen_sw


def test_queue_dropdown_label_value_only_aria_title_keep_hang_doi():
    """Nut Hang doi chi hien gia tri (Tuan tu/Ngau nhien/...) cho gon
    toolbar; aria-label + tooltip van "Hang doi: <gia tri>", tour giu
    nguyen chu Hang doi. min-width co dinh 122px (gia tri dai nhat
    "Chua thuoc" vua) de doi gia tri khong nhay be rong. SW bump de
    shell cu khong giu tien to da bo."""
    files = FILES + [ROOT / "frontend/content-only/study.html"]
    for f in files:
        s = f.read_text(encoding="utf-8")
        assert ('id="deckFilterLabel" class="dropdown-label">Ngẫu nhiên</span>' in s
                or "label='Ngẫu nhiên'" in s), f
        assert 'aria-label="Hàng đợi: Ngẫu nhiên"' in s, f
        assert 'title="Hàng đợi: Ngẫu nhiên" style="min-width:122px"' in s, f
        assert 'fl.textContent = deckFilterLabel(deckFilter);' in s, f
        assert 'fl.textContent = "Hàng đợi: " + deckFilterLabel(deckFilter);' not in s, f
        assert 'deckBtn.setAttribute("aria-label", "Hàng đợi: " + deckFilterLabel(deckFilter));' in s, f
        assert 'deckBtn.title = "Hàng đợi: " + deckFilterLabel(deckFilter);' in s, f
        assert 'title: "Hàng đợi",' in s, f
        assert "Bài · Hàng đợi · Minimal" not in s, f
        assert "Bài · Minimal" in s, f
    gen_sw = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
    assert "CACHE = 'marubatsu-__BUILD__'" in gen_sw


def test_load_notice_hidden_after_successful_render_fetch200():
    """Watchdog retry/slow chi dung khi chua render. Cache am render
    cham sau watchdog, fetch deu 200, chain con cho modal dong bo:
    render that phai an notice; retry khi the da hien khong khoi dong
    chain/watchdog lai; loi nen thay notice retry cu. Loi that chua
    render van retry, chain xong ma khong render van bao loi."""
    for f, s in _texts():
        assert "function studyRenderVisible()" in s, f
        show = s[s.index("function showLoadNotice(text, retry) {"):]
        show = show[:show.index("function hideLoadNotice()")]
        assert '(kind === "retry" || kind === "slow") && studyRenderVisible()' in show, f
        assert "replaceStaleLoadNotice" in show, f
        mark = s[s.index("function markFirstRenderDone(forceHideNotice) {"):]
        mark = mark[:mark.index("function startLoadWatchdog()")]
        assert "if (!studyRenderVisible()) return false;" in mark, f
        assert 'loadNoticeKind === "retry" || loadNoticeKind === "slow"' in mark, f
        watchdog = s[s.index("function startLoadWatchdog() {"):]
        watchdog = watchdog[:watchdog.index("function warmCacheGroups()")]
        assert watchdog.count("if (studyRenderVisible()) { markFirstRenderDone(); return; }") == 2, f
        assert "firstRenderDone = studyRenderVisible();" in s, f
        assert "firstRenderDone = false;\n    loadCatalogBackgroundDone" not in s, f
        assert "if (studyRenderVisible()) { markFirstRenderDone(); hideLoadNotice(); return; }" in s, f
        assert "if (!markFirstRenderDone(true))" in s, f
        assert "if (!studyRenderVisible()) {\n          firstRenderDone = false;" in s, f
    gen_sw = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
    assert "CACHE = 'marubatsu-__BUILD__'" in gen_sw

def test_study_open_request_dedupe_auth_sync_state():
    """Mo Hoc da dang nhap khong ban request trung:
    auth.js check modal truoc, Study check lai ngay sau phai dung lai
    full da tai (memo 30s theo uid + fingerprint local; loi khong
    memo; syncNow thu cong force kiem tuoi). Reload trong 60s dung
    cache /auth/me, khong revalidate nen moi document. Da co state
    local thi bo /study/states/study rieng vi /sync/full restore da
    chua study_states; chua co state local van goi som, full loi thi
    goi state lam fallback. SW bump de shell cu khong giu asset cu."""
    sync_modal = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")
    assert "var CHECK_MEMO_MS = 30000;" in sync_modal
    assert "function checkFingerprint(uid)" in sync_modal
    for key in ("GRADE_CACHE_KEY", "STATE_CACHE_KEY", "GRADE_CACHE_OWNER_KEY",
                "SYNC_CHOICE_KEY_PREFIX + uid", "SYNC_PENDING_KEY_PREFIX + uid"):
        assert key in sync_modal[sync_modal.index("function checkFingerprint(uid)"):], key
    assert "function check(opts)" in sync_modal
    assert "!opts.force && lastCheckMemo" in sync_modal
    assert "Date.now() - lastCheckMemo.at < CHECK_MEMO_MS" in sync_modal
    assert "lastCheckMemo.fingerprint === checkFingerprint(uid)" in sync_modal
    assert "checkUid && r && !r.fullFailed" in sync_modal
    assert 'r.reason !== "error" && r.reason !== "no-full"' in sync_modal
    assert "return check({ force: true })" in sync_modal

    auth = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")
    assert "var KEY_ME_VALIDATED_AT = 'marubatsu-me-validated-at-v1';" in auth
    assert "var ME_REVALIDATE_MS = 60000;" in auth
    assert "Date.now() - readMeValidatedAt() >= ME_REVALIDATE_MS" in auth
    assert "markMeRevalidateAttempt();" in auth
    clear = auth[auth.index("function clearMeCache()"):]
    clear = clear[:clear.index("function invalidateMe()")]
    assert "localStorage.removeItem(KEY_ME_VALIDATED_AT)" in clear

    for f, s in _texts():
        assert "var studyStateBackgroundRequested = false;" in s, f
        assert "function fetchStudyStateBackground(warmP, force)" in s, f
        assert "if (!force && localTarget && (localTarget.lesson_id || localTarget.queue_empty))" in s, f
        assert "studyStateBackgroundRequested = true;" in s, f
        assert "fetchStudyStateBackground(Promise.resolve(true), true);" in s, f
        assert "fullUnavailable && !studyStateBackgroundRequested" in s, f
    gen_sw = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
    assert "CACHE = 'marubatsu-__BUILD__'" in gen_sw

def test_flip_hint_permanent_no_flip_button():
    """Hint lat the thuong truc, khong nut Lat lai phia duoi (Chu tich 11/12).

    Ban cu an hint sau lan dung dau (localStorage) + nut #flipReading;
    chuan tien hoa: hint luon hien khi co tu, chi cu chi giu/bam tren the.
    Chu tich 15/12 bo sung nut x tat vinh vien: chi an khi nguoi dung
    tu bam x (localStorage dismissed), khong tu an sau cu chi.
    """
    for f, s in _texts():
        assert 'id="flipReading"' not in s, f
        assert 'id="flipRow"' not in s, f
        assert '<span id="cardFlipHintText">Giữ thẻ để xem nhanh' in s, f
        assert 'id="cardFlipHintDismiss"' in s, f
        assert 'h.classList.toggle("hidden", !curWord() || cardFlipHintDismissed());' in s, f
        assert "function markCardFlipHintSeen() { showCardFlipHint(); }" in s, f

def test_hold_peek_quick_tap_flip_gesture():
    """Giu the xem tam, tha sau giu lau ve mat nen; bam nhanh lat chot.

    Khoa cu chi goc holdflip ban tien hoa: pointerdown bat cardPeeking,
    pointerup <300ms dao meaningShown, giu lau khong dao, vuot >12px/
    pointercancel/leave huy peek, doi tu giua cu chi khong lat tu moi.
    """
    for f, s in _texts():
        gesture = s[s.index("function bindCardFlipGesture()"):]
        gesture = gesture[:gesture.index("function setGradeStatus")]
        assert 'face.addEventListener("pointerdown"' in gesture, f
        assert "cardPeeking = true;" in gesture, f
        assert "var quick = Date.now() - p.t < 300;" in gesture, f
        assert "if (!p.cancelled && quick && curWord() === p.word)" in gesture, f
        assert "meaningShown = !meaningShown;" in gesture, f
        assert "dx * dx + dy * dy > 144" in gesture, f
        assert 'face.addEventListener("pointercancel", cancelPress);' in gesture, f
        assert 'face.addEventListener("pointerleave", cancelPress);' in gesture, f
        assert "bindCardFlipGesture(); // giu xem / bam nhanh lat the tren khoi tu" in s, f

def test_known_before_due_does_not_increment_reps():
    """Cham Thuoc truoc han khong cong reps, dung han moi cong (11/12).

    Khoa localGradeResult khop backend: known + chua den han giu nguyen
    reps, trang thai van known; known da den han thi reps + 1.
    """
    # Logic cham dung chung assets/fsrs-grade.js (modal mini Tra cuu
    # 15/12/2026); trang Hoc delegating kem statsEntryDue cua minh.
    for f, s in _texts():
        assert "MarubatsuGrade.localGradeResult" in s, f
        assert "statsEntryDue(existing)" in s, f
    js = (ROOT / "frontend/assets/fsrs-grade.js").read_text(encoding="utf-8")
    fn = js[js.index("function localGradeResult"):]
    fn = fn[:fn.index("function fsrsD0")]
    assert 'reps = (existing.mastery_level === "known" && !due)' in fn
    assert "? existing.reps : existing.reps + 1;" in fn
    assert 'mastery = "known";' in fn

def test_known_due_grade_status_label():
    """Known den han hien "Den han" xanh troi A (Chu tich 14/12 20:32-20:33).

    Vi du 試験勉強 known stability 0,28 cham 12/12 15:24, den han
    13/12 15:24: restoreGradeStatus phai xet statsEntryDue(entry).
    Known chua den han giu "Da thuoc"; forgotten/half/unknown giu nhan
    cu; khong doi hang doi/FSRS. Den han xanh troi rieng, Da thuoc xanh la.
    """
    for f, s in _texts():
        status = s[s.index("function setGradeStatus"):]
        status = status[:status.index("function setGradeLabel")]
        assert 'label === "Đến hạn" ? "due"' in status, f
        assert 'label === "Đã thuộc" ? "good"' in status, f
        assert "Đã thuộc · Đến hạn" not in s, f
        assert ".grade-status--due { background-color: #E0F2FE; color: #075985; }" in s, f
        assert ".dark .grade-status--due { background-color: #082F49; color: #7DD3FC; }" in s, f
        restore = s[s.index("function restoreGradeStatus"):]
        restore = restore[:restore.index("function resetGradeUI")]
        assert 'm === "known" ? (statsEntryDue(entry) ? "Đến hạn" : "Đã thuộc")' in restore, f
        assert ': m === "forgotten" ? "Quên"' in restore, f
        assert ': m === "half" ? (statsEntryDue(entry) ? "Thuộc 50-50 · Đến hạn" : "Thuộc 50-50")' in restore, f
        assert ': m === "unknown" ? (statsEntryDue(entry) ? "Chưa thuộc · Đến hạn" : "Chưa thuộc")' in restore, f
