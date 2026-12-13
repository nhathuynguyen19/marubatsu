"""Regression chatbot gon dep (Chu tich 23:54 13/12/2026).

Khoa exact-sequence giao dien: nut cai dat chi bieu tuong banh rang
(khong chu, khong khung vuong), input la textarea tu gian theo hang
(Enter gui, Shift+Enter xuong hang, gui xong thu lai), tra loi xong
tu keo danh sach ve cuoi, tablet/desktop bong bong mat khi mo khung
sat goc phai duoi + bam X/bam ngoai/Escape dong hien bong bong lai
khong animation, mobile man hinh chat toan man hinh tran mep tren
tabbar khong khung div van co icon setting.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")
PAGE = (ROOT / "frontend/src/content/chatbot/index.html").read_text(
    encoding="utf-8")


def test_settings_button_icon_only_no_text_no_square_frame():
    assert "el('button', 'mb-icon-btn')" in JS
    assert "gearIcon()" in JS
    assert "settingsBtn.setAttribute('aria-label', 'Cài đặt chatbot')" in JS
    # Khong con nut chu "Cai dat"/"Dong cai dat" dang textContent.
    assert "settingsBtn.textContent" not in JS
    assert "'mb-btn ghost', 'Cài đặt'" not in JS
    # Tron, trong suot, khong vien/khung vuong; mo moi co nen tron mem.
    assert ".mb-icon-btn{width:40px;height:40px" in JS
    assert "border:none;border-radius:999px;background:transparent" in JS
    assert '.mb-icon-btn[aria-expanded="true"]{background:#EEF2F8' in JS


def test_textarea_autogrow_enter_shift_enter_reset():
    assert "el('textarea', 'mb-chat-input')" in JS
    assert "input.rows = 1" in JS
    assert "function autoGrowInput()" in JS
    assert "Math.min(els.input.scrollHeight, 128)" in JS
    assert "input.addEventListener('input', autoGrowInput)" in JS
    assert "e.key === 'Enter' && !e.shiftKey && !e.isComposing" in JS
    # Gui xong xoa + thu ve 1 hang.
    assert "input.value = '';\n      autoGrowInput();" in JS
    assert "resize:none;overflow-y:hidden;min-height:45px;max-height:128px" in JS


def test_reply_done_scrolls_to_bottom_all_paths():
    assert "function scrollMsgsBottom()" in JS
    assert "requestAnimationFrame(go)" in JS
    # Them tin, dan chung, thay noi dung "dang tim" bang cau tra loi
    # dai hon o moi duong (template/model/loi/khong khop) deu keo cuoi.
    assert JS.count("scrollMsgsBottom();") >= 8
    assert "thinking.textContent = templateAnswer(hits, question, index);\n          scrollMsgsBottom();" in JS
    assert "appendCites(thinking, cites, answer);\n            scrollMsgsBottom();" in JS


def test_bubble_hides_panel_corner_no_animation_outside_close():
    # Khung sat goc phai duoi, day trung day bong bong cu.
    assert "#mbChatPanel.mb-chat-float{position:fixed;right:24px;bottom:24px" in JS
    assert "bottom:92px" not in JS
    assert "#mbChatPanel,#mbChatBubble{transition:none;animation:none}" in JS
    # Mo thi bong bong mat, dong hien lai.
    assert "els.bubble.hidden = floating && floatOpen;" in JS
    assert "#mbChatBubble[hidden]{display:none!important}" in JS
    assert "bubble.addEventListener('click', function () { setFloatOpen(true, true); });" in JS
    # Bam ngoai + Escape + nut X deu dong.
    assert "document.addEventListener('pointerdown'" in JS
    assert "!panel.contains(e.target) && !bubble.contains(e.target)" in JS
    assert "e.key === 'Escape' && floatOpen" in JS
    assert "closeBtn.addEventListener('click', function () { setFloatOpen(false, true); });" in JS


def test_mobile_fullscreen_chat_no_frame_icon_setting():
    # Panel mobile tran mep: cao het mount, khong vien/bo goc.
    assert "@media(max-width:767px){#mbChatPanel{height:100%;min-height:0;border:none;border-radius:0}}" in JS
    # Trang /chatbot mobile: an header/footer/tieu de/ghi chu, main
    # toan man hinh tren tabbar, mount cao 100%.
    assert "@media (max-width: 767px)" in PAGE
    assert "header, footer { display: none !important; }" in PAGE
    assert "height: calc(100dvh - 66px)" in PAGE
    assert ".mb-chat-page > :not(#mbChatMount) { display: none !important; }" in PAGE
    assert "#mbChatMount { margin: 0 !important; height: 100%; }" in PAGE
    # Icon setting dung chung mot panel nen mobile van co; nut dong chi
    # hien o panel noi >=768 (mobile toan man hinh khong nut X).
    assert ".mb-chat-close{display:none}" in JS
    assert "#mbChatPanel.mb-chat-float .mb-chat-close{display:grid" in JS
