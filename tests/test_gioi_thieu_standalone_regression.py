"""/gioi-thieu standalone (Chu tich duyet mock A 14:57 13/12/2026).

Khoa exact-sequence: generated gioi-thieu khong sidebar/tabbar mobile/
collapseBtn, co header landing (logo/Dang nhap #authArea/CTA Hoc thu/
muc luc anchor/doi sang-toi), modal Gop y tach partial rieng van co,
counts dong data-count + auth.js + offline-data.js, footer khong trung
link Gioi thieu trong chinh trang; trang app khac giu khung chung va
footer co link Gioi thieu (Chu tich bo sung 14:47).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GT = (ROOT / "frontend/gioi-thieu.html").read_text(encoding="utf-8")
HOME = (ROOT / "frontend/home.html").read_text(encoding="utf-8")
STUDY = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
BUILD = (ROOT / "tools/build-pages.py").read_text(encoding="utf-8")


def test_gioi_thieu_no_app_chrome():
    assert '<aside id="sidebar"' not in GT
    assert 'id="collapseBtn"' not in GT
    assert 'md:hidden fixed bottom-0' not in GT
    assert 'data-nav=' not in GT
    assert "STANDALONE_PAGES = {'gioi-thieu'}" in BUILD
    assert "layout-landing.html" in BUILD


def test_gioi_thieu_landing_header_modal_auth_counts():
    assert 'aria-label="Mục lục trang giới thiệu"' in GT
    for anchor in ('#loi-ich', '#khoa-hoc', '#can-do', '#faq'):
        assert f'href="{anchor}"' in GT
    assert 'id="themeToggleMobile"' in GT
    assert 'id="authArea"' in GT and 'href="/login"' in GT
    assert 'href="/study"' in GT and "Học thử" in GT
    assert GT.count('id="feedbackModal"') == 1
    assert 'id="feedbackFooterBtn"' in GT
    assert "assets/auth." in GT and "assets/offline-data." in GT
    assert GT.count("data-count=") >= 14
    # Bo dem tabbar 3 cho
    assert "pb-24" not in GT
    assert "padding-bottom:72px" not in GT


def test_footer_gioi_thieu_link_app_pages_not_landing():
    for page in (HOME, STUDY):
        assert page.count('id="footerGioiThieuLink"') == 1
        assert 'href="/gioi-thieu"' in page
        # Trang app giu khung chung + modal sau sidebar
        assert '<aside id="sidebar"' in page
        assert 'md:hidden fixed bottom-0' in page
        assert page.count('id="feedbackModal"') == 1
    assert 'id="footerGioiThieuLink"' not in GT
