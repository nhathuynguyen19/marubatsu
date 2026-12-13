"""Regression: gach kanji mobile + tu vua mot dong (12:13 13/12).

Anh Chu tich: 申し込みます o mobile tha 3 dong du con thua ngang,
chu kanji bam mo modal khong thay gach chan nhu may tinh.
Nguyen nhan: text-decoration tren inline-flex button khong ve tren
iOS/touch; .word-form-row du phong doi xung lon hai ben ep cot chu
hep. Khoa: gach ::after border-bottom, hang tu dung gan het be
ngang o man hep/vua, fitWordForm tu co font vua mot dong.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")


def test_kanji_underline_painted_by_pseudo_element():
    # Khong phu thuoc text-decoration cua inline-flex button nua.
    assert ".kanji-char-btn::after" in STUDY
    assert "border-bottom: 3px dotted #D97706" in STUDY
    assert ".dark .kanji-char-btn::after" in STUDY
    assert "text-decoration: underline dotted" not in STUDY
    # Vung cham van >= 44px, chi chu co du lieu moi thanh button.
    assert "min-width: max(44px, 1em)" in STUDY
    assert "min-height: 44px" in STUDY
    assert "KM.has(ch)" in STUDY


def test_word_row_uses_full_width_below_corner_on_narrow():
    # Man hep/vua: hang tu xuong duoi cum Nghe/Copy, padding ngang nho.
    assert ".word-form-row { padding: 48px 12px 0;" in STUDY
    # Khong con du phong doi xung 110px/48px ep tu xuong dong doc.
    assert "padding-left: 110px" not in STUDY
    assert "padding-left: 48px" not in STUDY
    # Desktop giu du phong doi xung, cum nut mot hang ngang moi co.
    assert ".word-form-row { padding: 0 96px; }" in STUDY
    assert "#cardCornerActions { flex-direction: row; flex-wrap: nowrap; }" in STUDY
    assert "flex-direction: column" not in STUDY.split("#cardCornerActions")[1].split("}")[0]


def test_fit_word_form_shrinks_to_one_line():
    assert "function fitWordForm()" in STUDY
    # Do nowrap theo be rong hang that, co dan, san doc duoc 22px.
    assert 'wf.style.whiteSpace = "nowrap"' in STUDY
    assert "size < 22" in STUDY
    assert 'wf.style.fontSize = "22px"' in STUDY
    # Chay moi lan doi mat chu + khi doi be rong/font tai xong.
    assert STUDY.count("fitWordForm();") >= 3
    assert 'window.addEventListener("resize"' in STUDY
    assert "document.fonts.ready" in STUDY
    # Xuong dong can doi khi that dai, giu can giua.
    assert "text-wrap: balance" in STUDY
