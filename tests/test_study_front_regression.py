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
        assert 'copyBtn.dataset.copyField = shown ? "reading" : "written";' in s, f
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
    assert "CACHE = 'marubatsu-v12'" in gen_sw  # prod khong ket shell cu


def test_front_word_centered_horizontally():
    """Mat truoc can giua ngang moi che do; tu dai xuong hang van giua."""
    for f, s in _texts():
        assert "grid-template-columns: minmax(0,1fr) minmax(0,auto) minmax(0,1fr);" in s, f
        assert ".word-form-row #wordForm { grid-column: 2; justify-self: center; }" in s, f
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
        assert 'id="multiSelectBar" class="flex flex-wrap' in s, f
        assert 'startBtn.disabled = !selectedLessonIds.length || remain === 0 || remain === "…"' in s, f
        assert 'bar.classList.remove("hidden")' in s, f
        assert 'id="deckModeGroup"' not in s, f
        assert 'data-deck-filter="half"' not in s, f
        assert 'data-deck-filter="known"' not in s, f
        for value in ("default", "all", "unlearned", "unknown", "due"):
            assert f'data-deck-filter="{value}"' in s, (f, value)
        assert "Hàng đợi: Mặc định" in s, f
        assert "function applyQueue(opts)" in s, f
        assert "return applyQueue();" in s, f  # toggle/range/clear
        assert 'deckFilter = ["default", "all", "unlearned", "unknown", "due"]' in s, f
        assert "selected_lesson_ids: selectedLessonIds.slice()" in s, f
        assert "queue_empty: selectedLessonIds.length === 0" in s, f
        assert 'if (f === "default") return !e || !entryEverKnown(e) || statsEntryDue(e);' in s, f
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
        assert "#cardCornerActions { position: absolute; top: 0; right: 0;" in s, f
        assert ".word-form-row { padding-left: 96px; padding-right: 96px; }" in s, f
        assert "#cardCornerActions { flex-direction: column; }" in s, f
        assert "display: flex; align-items: center; justify-content: center;\n    gap: 8px; min-width: 0; }" not in s, f


def test_tablet_768_no_horizontal_overflow():
    """Tran ngang Hoc o tablet 768 (12/12, do Eruda/Playwright VM):
    sidebar ~232px lam the con ~496px nhung ke sach luoi co dinh
    8x80px+gap=696px (docSW 969) va hang cham nhan day du chi gon
    o <=639px nen nut Tu tiep theo day ra ngoai the (right 832).
    Trinh tu: mo Hoc 390/768/1440 sang/toi/Minimal, docSW==vw,
    sach + hang cham nam trong the; desktop >=1024 giu luoi 8x80px
    va nhan day du nhu cu."""
    for f, s in _texts():
        assert "@media (min-width: 768px) and (max-width: 1023px){" in s, f
        assert "grid-template-columns: repeat(auto-fill, minmax(64px, 80px));" in s, f
        assert "#bookGrid .book { width: 100%; }" in s, f
        assert "@media (min-width: 1024px){" in s, f
        assert "#bookGrid { grid-template-columns: repeat(8, 80px); justify-content: start; }" in s, f
        # luoi co dinh 8 cot khong con ap tu 768 (goc tran ngang)
        assert "@media (min-width: 768px){\n    #bookGrid" not in s, f
        # hang cham gon (nhan rut 50-50/Tiep) ap toi tablet 1023
        i = s.index("@media (max-width: 1023px) {")
        block = s[i:i + 1400]
        assert "#studyButtonRow { justify-content: center;" in block, f
        assert ".grade-btn { flex: 1 1 0; min-width: 0;" in block, f
        assert "#nextWord .next-label { display: none; }" in block, f
        assert "#nextWord .next-label-short { display: inline; }" in block, f
        # tab gop y doc sat mep phai: Study khong con override FAB tron 48px
        # goc duoi phai (tung che nut "Tu tiep theo" khi cuon hang cham xuong)
        assert "#feedbackFab { width: 48px !important" not in s, f
        assert "bottom: 84px !important" not in s, f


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
        row2 = s[s.index('id="studyToolbarRow2"'):s.index('id="writeGrid"')]
        assert 'id="listenBtn"' not in row2, f
        assert s.count('id="listenBtn"') == 1, f
        # vung bam 44px, bong hien thi nho 36px
        assert ".card-bubble-btn { width: 44px; height: 44px;" in s, f
        assert ".card-bubble-btn .bubble-face { width: 36px; height: 36px;" in s, f
        # Copy luon hien o ca hai trang thai, khong an theo shown nua
        assert 'copyBtn.classList.toggle("hidden", !shown)' not in s, f
        assert 'copyBtn.disabled = !shown' not in s, f
        assert 'copyBtn.dataset.copyField = shown ? "reading" : "written";' in s, f
        # trang thai dang phat ro + reset khi dung/xong/loi
        assert 'id="listenBtn" class="card-bubble-btn" aria-label="Nghe cách đọc của từ này" aria-pressed="false"' in s, f
        assert "function setListenPlaying(playing)" in s, f
        assert 'lb.classList.toggle("is-playing", !!playing);' in s, f
        assert "#listenBtn.is-playing .bubble-face" in s, f
        assert "setListenPlaying(true);" in s, f
        assert s.count("setListenPlaying(false);") >= 2, f
        # bam Copy/Nghe khong kich cu chi hien/an dap an cua the
        assert 'e.target.closest(".copy-btn, #listenBtn")' in s, f
        # Minimal an vung viet nhung khong an cum bong bong trong the
        assert "body.study-minimal #cardCornerActions" not in s, f
def test_feedback_vertical_tab_bubble_never_covers_next():
    """Feedback mobile la tab doc hep sat mep phai, cham mo bong bong,
    cham ngoai dong; khong con FAB tron de len nut Tu tiep theo."""
    bottomnav = (ROOT / "frontend/src/partials/bottomnav.html").read_text(encoding="utf-8")
    layout = (ROOT / "frontend/assets/layout.js").read_text(encoding="utf-8")
    generated = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
    for marker in ('id="feedbackFab"', 'id="feedbackBubble"'):
        assert marker in generated, marker
    # tab sat duoi phai: flush mep phai, hep 20px (nut Next cach mep ~29px),
    # chi dau "<" khong chu, chi bo goc trai, chi mobile
    i = bottomnav.index('id="feedbackFab"')
    tab = bottomnav[i:i + 900]
    assert "right:0" in tab and "width:20px" in tab, tab
    assert "bottom:72px" in tab, tab  # sat tren thanh tab duoi, cung hang bong bong
    assert "border-radius:12px 0 0 12px" in tab, tab  # chi bo trai
    assert 'id="feedbackFabChevron"' in tab and "Góp ý</span>" not in tab, tab
    # icon mui ten that net mem, canh phai vuong sat mep, khong ky tu <
    assert 'd="M19 12H5"' in tab and 'd="m11 18-6-6 6-6"' in tab, tab
    assert 'stroke-width="2.2"' in tab, tab
    assert "md:hidden" in tab, tab
    assert 'aria-expanded="false"' in tab and 'aria-controls="feedbackBubble"' in tab, tab
    assert "rounded-full" not in tab and "bottom-[78px]" not in bottomnav
    # bong bong chi icon chat tron ngang hang tab, an mac dinh, khong chu
    j = bottomnav.index('id="feedbackBubble"')
    bubble = bottomnav[j:j + 700]
    assert 'class="hidden md:hidden"' in bubble
    assert "border-radius:50%" in bubble and "width:40px" in bubble, bubble
    assert "width:52px;height:52px" in bubble, bubble  # vung cham du lon
    assert "Viết góp ý</button>" not in bottomnav
    # layout: cham tab toggle bong bong (khong mo thang modal), cham ngoai/Esc dong
    assert "toggleBubble" in layout and "closeBubble" in layout
    assert "if (fab) fab.addEventListener('click', open);" not in layout
    assert "bubble.contains(e.target)" in layout
    assert "fab.setAttribute('aria-expanded'" in layout
    # mo bong bong thi an tab, bam icon mo modal, tu ne Next khi cuon
    assert "fab.style.visibility = 'hidden'" in layout
    assert "placeBubble" in layout and "nextWord" in layout
    assert "addEventListener('scroll', placeBubble" in layout
