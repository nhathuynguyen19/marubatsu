"""Vung cham phai dat toi thieu 44px o cac dieu khien dung rieng.

Ra touch target 16/12/2026 (22 trang, 390x844 + 1440x900, 1129 luot
quan sat): cac cho duoi 24px (WCAG 2.5.8 AA) hoac nut icon nho hon 44px
ma khong co vung cham mo rong:
- 3 link footer (Gioi thieu/Chinh sach/Dieu khoan) cao 20px.
- summary FAQ + muc luc bai trang Gioi thieu cao 20-23px.
- nut dong goi y chon nhieu (#multiSelectHintClose) 19x20px.
- link Quen mat khau cao 20px; nut hien mat khau 32x32px.
Link trong cau van (KanjiVG/CC BY-SA/email) duoc mien theo WCAG.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(p):
    return (ROOT / p).read_text(encoding="utf-8")


FOOTER = _read("frontend/src/partials/footer.html")
GT = _read("frontend/src/content/gioi-thieu/index.html")
STUDY = _read("frontend/src/content/study/index.html")
LOGIN = _read("frontend/src/content/login/index.html")
HOME_GEN = _read("frontend/home.html")
GT_GEN = _read("frontend/gioi-thieu.html")
STUDY_GEN = _read("frontend/index.html")
LOGIN_GEN = _read("frontend/dang-nhap.html")


def test_footer_links_min_height_44():
    for text in (FOOTER, HOME_GEN):
        for href in ("/gioi-thieu", "/privacy-policy", "/terms-of-use"):
            m = re.search(r'<a[^>]*href="' + href + r'"[^>]*>', text)
            assert m, href
            assert "min-height:44px" in m.group(0), (href, m.group(0))


def test_gioi_thieu_summary_min_height_44():
    for text in (GT, GT_GEN):
        for sel in (r"details\.qa summary\{([^}]*)\}",
                    r"details\.lessons summary\{([^}]*)\}"):
            m = re.search(sel, text)
            assert m, sel
            assert "min-height:44px" in m.group(1), m.group(1)


def test_multi_select_hint_close_44():
    for text in (STUDY, STUDY_GEN):
        m = re.search(r"#multiSelectHintClose \{([^}]*)\}", text)
        assert m
        assert "min-width: 44px" in m.group(1), m.group(1)
        assert "min-height: 44px" in m.group(1), m.group(1)


def test_login_forgot_and_toggle_44():
    for text in (LOGIN, LOGIN_GEN):
        m = re.search(r'<a href="/forgot-password"[^>]*>', text)
        assert m and "min-height:44px" in m.group(0), m.group(0) if m else None
        m = re.search(r'id="togglePassword"[^>]*>', text)
        assert m and "width:44px;height:44px" in m.group(0), m.group(0) if m else None
