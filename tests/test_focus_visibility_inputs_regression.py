"""Focus ban phim phai nhin thay o cac o nhap tat outline mac dinh.

Ra focus visibility 16/12/2026 (Tab qua 22 trang, 812 diem dung):
hai cho tat outline ma khong co dau hieu thay the, chi con con tro nhap
lieu — nguoi dung ban phim/khiem thi kho biet dang o o nao:
- 3 o nhap giay ke dong Ghi chep (.paper-lines input:focus outline none,
  nen trong suot, khong vien).
- O tim Kien thuc nen nam trong label bao ngoai, input outline-none,
  label khong co focus-within.
Cac o tim kiem khac (Tra cuu/Ngu phap/Kanji) deu doi mau vien khi focus.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADD = (ROOT / "frontend/src/content/add-words/index.html").read_text(encoding="utf-8")
FOUND = (ROOT / "frontend/src/content/foundations/index.html").read_text(encoding="utf-8")
ADD_GEN = (ROOT / "frontend/bo-sung-tu-vung.html").read_text(encoding="utf-8")
FOUND_GEN = (ROOT / "frontend/kien-thuc-nen.html").read_text(encoding="utf-8")


def _paper_focus_rule(text):
    m = re.search(r"\.paper-lines input:focus\s*\{([^}]*)\}", text)
    assert m, "thieu rule .paper-lines input:focus"
    return m.group(1)


def test_paper_lines_focus_has_visible_indicator():
    for text in (ADD, ADD_GEN):
        rule = _paper_focus_rule(text)
        # Khong chi tat outline: phai co gach duoi/nang nen ro rang.
        assert "box-shadow" in rule or "background" in rule, rule


def test_foundations_search_wrapper_shows_focus():
    for text in (FOUND, FOUND_GEN):
        m = re.search(r'<label class="([^"]*)">\s*<svg[^>]*>.*?</svg>\s*'
                      r'<input id="foundationsSearch"', text, re.S)
        assert m, "thieu label bao foundationsSearch"
        assert "foundations-search" in m.group(1), m.group(1)
        rule = re.search(r"\.foundations-search:focus-within\s*\{([^}]*)\}", text)
        assert rule and "border-color" in rule.group(1), "thieu focus-within"
