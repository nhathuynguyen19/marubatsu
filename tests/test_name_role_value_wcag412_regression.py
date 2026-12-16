"""WCAG 4.1.2 Name, Role, Value: trang thai nhin thay phai doc duoc
bang cong nghe ho tro (aria-pressed/expanded/current + ten dung trang thai).

Ra 16/12/2026 thay: nut che do viet (Theo net/Tu do) chon chi bang class
.active; nut thu gon sidebar ten luon "Thu gon sidebar" khong aria-expanded;
nut theme/am viet khong aria-pressed; phan trang Ghi chep/Admin trang hien
tai khong aria-current (Tra cuu da co); nut sua tu thanh Luu nhung
aria-label van "Chinh sua tu nay"; sach dang hoc/da chon nhieu va phien
chatbot dang mo khong aria-current/pressed.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")
ADD = (ROOT / "frontend/src/content/add-words/index.html").read_text(encoding="utf-8")
ADMIN = (ROOT / "frontend/src/content/admin/index.html").read_text(encoding="utf-8")
LAYOUT = (ROOT / "frontend/assets/layout.js").read_text(encoding="utf-8")
HEADER = (ROOT / "frontend/src/partials/header.html").read_text(encoding="utf-8")
CHATBOT = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def test_write_mode_and_sound_toggle_pressed_state():
    assert 'id="modeStroke"' in STUDY and 'aria-pressed="true"' in STUDY.split('id="modeStroke"')[1][:300]
    assert 'id="modeFree"' in STUDY and 'aria-pressed="false"' in STUDY.split('id="modeFree"')[1][:300]
    seg = STUDY.split("function setWriteMode(mode)")[1].split("var wgrid")[0]
    assert 'setAttribute("aria-pressed"' in seg
    assert 'id="soundToggle"' in STUDY and 'aria-pressed=' in STUDY.split('id="soundToggle"')[1][:400]
    seg = STUDY.split("function syncSoundUI()")[1].split("st.addEventListener")[0]
    assert 'setAttribute("aria-pressed"' in seg


def test_theme_and_sidebar_collapse_state():
    # syncThemeUI dong bo aria-pressed cho ca nut sidebar + mobile/landing.
    seg = LAYOUT.split("function syncThemeUI()")[1].split("function toggleTheme()")[0]
    assert "themeToggle" in seg and "themeToggleMobile" in seg
    assert "aria-pressed" in seg
    # Nut thu gon: aria-expanded + ten doi theo trang thai, ke ca khi
    # khoi phuc tu localStorage / dong bo tu tai khoan.
    assert 'id="collapseBtn"' in HEADER and 'aria-expanded="true"' in HEADER.split('id="collapseBtn"')[1][:500]
    seg = LAYOUT.split("var applySidebarCollapsed")[1].split("try {")[0]
    assert "aria-expanded" in seg and "Mở rộng sidebar" in seg and "Thu gọn sidebar" in seg


def test_pagination_current_page_announced():
    for src in (ADD, ADMIN):
        seg = src.split("function pageButton(")[1].split("return b;")[0]
        assert "aria-current" in seg and "'page'" in seg


def test_row_edit_button_name_follows_state():
    seg = ADD.split("function startEdit(row){")[1].split("spans.forEach")[0]
    assert "aria-label" in seg and "Lưu" in seg
    seg = ADD.split("function finishEdit(row){")[1].split("editingRow = null;")[0]
    assert "aria-label" in seg and "Chỉnh sửa từ này" in seg


def test_bookshelf_and_chatbot_session_current_state():
    seg = STUDY.split("function renderBookshelf()")[1].split("b.addEventListener")[0]
    assert 'setAttribute("aria-current", "true")' in seg
    assert 'setAttribute("aria-pressed"' in seg
    seg = CHATBOT.split("var mainBtn = el('button', 'mb-sess-main')")[1].split("row.appendChild(mainBtn)")[0]
    assert "aria-current" in seg and "currentSessionId" in seg
