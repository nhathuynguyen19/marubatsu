"""WCAG 1.4.4 Resize Text: chu phong 200% (root font 32px) khong tran
ngang/mat noi dung. Ra 16/12/2026 (Playwright DOM that, du lieu gia):
- Header landing Gioi thieu khong wrap -> tran 161px o 390, 229px o 1440.
- Section Bang chu cai la grid item khong co duoi min-content, chip
  kana nowrap -> tran 91px o 390.
- Link email dai trong Chinh sach/Dieu khoan khong ngat -> tran 158px.
- Hang tay nam chinh cot Ghi chep: nhan shrink-0 + track flex-1 thieu
  min-w-0 -> tran 58px o 390.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP_CSS = (ROOT / "frontend/assets/app.css").read_text(encoding="utf-8")
KANA = (ROOT / "frontend/src/content/kana/index.html").read_text(encoding="utf-8")
ADD = (ROOT / "frontend/src/content/add-words/index.html").read_text(encoding="utf-8")


def test_landing_header_wraps_at_200_percent_text():
    seg = APP_CSS.split("RESIZE-TEXT-START")[1].split("RESIZE-TEXT-END")[0]
    assert ".landing-header-inner" in seg and "flex-wrap: wrap" in seg
    assert ".landing-header-actions" in seg


def test_long_email_links_break():
    seg = APP_CSS.split("RESIZE-TEXT-START")[1].split("RESIZE-TEXT-END")[0]
    assert 'a[href^="mailto:"]' in seg and "overflow-wrap: anywhere" in seg


def test_kana_sections_can_shrink_and_header_wraps():
    assert KANA.count("min-w-0") >= 2
    assert "flex flex-wrap items-center gap-3" in KANA


def test_add_words_grip_row_can_shrink():
    seg = ADD.split("Kéo chỉnh rộng cột")[1].split("Notebook paper")[0]
    assert "flex-wrap" in seg and "min-w-0" in seg
