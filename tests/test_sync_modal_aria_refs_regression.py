"""Modal dong bo: aria-labelledby/describedby khong treo khi chua mo.

Overlay duoc dung san luc tai trang (buildUI) nhung tieu de/mo ta chi
render khi mo modal (renderStep1/2). Gan hai thuoc tinh ngay trong
buildUI lam tham chieu tro toi ID chua ton tai o trang thai an ban dau
(ra DOM that 16/12/2026: 17 trang deu treo syncModalTitle/syncModalDesc).
Chi gan thuoc tinh khi render buoc, luc phan tu dich da co trong DOM.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
SYNC = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")


def _fn_body(name):
    m = re.search(rf"function {name}\(\) \{{", SYNC)
    assert m, f"thieu {name}"
    start = m.end()
    depth = 1
    i = start
    while depth:
        if SYNC[i] == "{":
            depth += 1
        elif SYNC[i] == "}":
            depth -= 1
        i += 1
    return SYNC[start:i - 1]


def test_build_ui_does_not_dangle_aria_refs_before_render():
    body = _fn_body("buildUI")
    assert 'setAttribute("aria-labelledby", "syncModalTitle")' not in body
    assert 'setAttribute("aria-describedby", "syncModalDesc")' not in body
    # Van la dialog modal dung nghia.
    assert 'overlay.setAttribute("role", "dialog")' in body
    assert 'overlay.setAttribute("aria-modal", "true")' in body


def test_render_steps_attach_labelledby_with_existing_title():
    for step in ("renderStep1", "renderStep2"):
        body = _fn_body(step)
        assert 'modalTitle(' in body
        assert 'setAttribute("aria-labelledby", "syncModalTitle")' in body
    # describedby theo tung buoc giu nguyen: desc buoc 1/gop, danger loai bo.
    assert SYNC.count('desc.id = "syncModalDesc"') >= 2
    assert 'setAttribute("aria-describedby", "syncModalDesc")' in SYNC
    assert 'setAttribute("aria-describedby", "syncModalDanger")' in SYNC


def test_generated_hash_asset_matches_source_fix():
    gen = list((ROOT / "frontend/assets").glob("sync-modal.*.js"))
    assert gen, "thieu generated sync-modal hash"
    for p in gen:
        text = p.read_text(encoding="utf-8")
        assert text.count('setAttribute("aria-labelledby", "syncModalTitle")') >= 2
