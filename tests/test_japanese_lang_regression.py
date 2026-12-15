"""Doan tieng Nhat trong giao dien vi phai co lang=ja cho trinh doc
man hinh doi giong doc (WCAG 3.1.2 Language of Parts).

Ra DOM khach 16/12/2026: 152 doan chu Nhat hien hinh, chi 93 co
lang=ja (92 o Bang chu cai + the thu trang chu), 59 thieu; noi dung
dong Hoc/Tra cuu/Ngu phap/Kanji/Kien thuc nen/chatbot con chua hien
trong stub. Helper dung chung boc dung cum kana/kanji trong text node,
ke ca noi dung dong va cau tron Viet-Nhat, khong doi text/layout.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(p):
    return (ROOT / p).read_text(encoding="utf-8")


HELPER = ROOT / "frontend/assets/japanese-lang.js"
LAYOUTS = [
    "frontend/src/layout.html",
    "frontend/src/layout-landing.html",
    "frontend/src/layout-standalone.html",
]
GEN_SW = _read("tools/gen-sw.py")
CI = _read(".github/workflows/ci.yml")


def test_helper_exists_and_wraps_japanese_runs():
    assert HELPER.is_file(), "thieu frontend/assets/japanese-lang.js"
    js = HELPER.read_text(encoding="utf-8")
    for marker in (
        "MarubatsuJapaneseLang",
        "lang = 'ja'",
        "createTreeWalker",
        "MutationObserver",
        "\\u3040-\\u30ff",
        "\\u3400-\\u9fff",
    ):
        assert marker in js, marker


def test_helper_skips_non_content_and_existing_language():
    assert HELPER.is_file(), "thieu frontend/assets/japanese-lang.js"
    js = HELPER.read_text(encoding="utf-8")
    for marker in (
        "script,style,textarea,input,select,option,code,pre,svg",
        "[aria-hidden=\"true\"]",
        "isContentEditable",
        "closest('[lang]')",
        "data-mb-japanese-lang",
    ):
        assert marker in js, marker


def test_all_layouts_load_helper():
    for rel in LAYOUTS:
        assert 'assets/japanese-lang.js' in _read(rel), rel


def test_helper_precached_and_regression_in_ci():
    assert "'assets/japanese-lang.js'" in GEN_SW
    assert "tests/test_japanese_lang_regression.py" in CI
