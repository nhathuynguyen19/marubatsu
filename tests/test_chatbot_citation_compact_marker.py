"""Dan chung chatbot gon (Chu tich 11:30 14/12/2026).

Exact-sequence: cau tra loi trich [n] -> chi marker so nho inline,
khong khoi DẪN CHỨNG chi tiet hien san duoi cau tra loi; hover/focus
hien chi tiet noi (nhan + mo ta), mobile tap dau chi hien mo ta,
tap hai mo dung dich, bam ngoai/Escape dong tooltip. Duong template
khong [n] inline -> hang marker gon, van khong khoi chi tiet.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def test_no_detailed_citation_block_rendered():
    # Khong tieu de khoi, khong dong chi tiet, khong CSS khoi cu.
    assert "DẪN CHỨNG" not in SRC
    assert "mb-citations" not in SRC
    assert "mb-cite-row" not in SRC
    assert "buildCites" not in SRC


def test_only_small_number_markers_kept():
    # Marker so nho 18px + hang marker gon cho duong khong [n] inline.
    assert "min-width:18px;height:18px" in SRC
    assert ".mb-cite-markers{display:inline-flex" in SRC
    assert "function buildCiteMarkers(cites)" in SRC
    assert "wrap.appendChild(citeMarker(c))" in SRC
    # addMsg + appendCites (template) deu dung hang marker gon.
    assert SRC.count("buildCiteMarkers(cites)") == 3  # dinh nghia + 2 noi goi


def test_cited_answer_gets_no_extra_block_below():
    # appendCites: cau tra loi co [n] -> marker inline da render,
    # khong gan them gi ben duoi.
    append = SRC[SRC.index("function appendCites"):]
    append = append[:append.index("function renderSettings")]
    assert "if (answer) {" in append
    assert "return;" in append.split("} else {")[0]
    assert "buildCiteMarkers(cites)" in append


def test_hover_tap_detail_and_click_target():
    # Tooltip noi gom nhan + mo ta, hover/focus/tip-open hien.
    assert "cite.label + ' — ' + cite.desc" in SRC
    assert ".mb-cite-wrap:hover .mb-cite-tip" in SRC
    assert ".mb-cite-wrap:focus-within .mb-cite-tip" in SRC
    assert ".mb-cite-wrap.tip-open .mb-cite-tip" in SRC
    assert "role', 'tooltip'" in SRC
    # Mobile tap dau chan dieu huong chi mo mo ta, tap hai mo dich;
    # desktop bam mo ngay dung href noi bo cua ban ghi that.
    assert "matchMedia('(hover: none)')" in SRC
    assert "ev.preventDefault()" in SRC
    assert "a.href = cite.href" in SRC
    # Bam ngoai / Escape dong tooltip (thoat roi vao lai sach).
    assert "closeCiteTips(null)" in SRC
    assert "closest('.mb-cite-wrap')" in SRC
