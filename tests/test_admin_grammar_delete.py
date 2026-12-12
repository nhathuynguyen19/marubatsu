"""Regression Admin Ngữ pháp: đường /catalog/kho/grammar, xóa mềm
DELETE + khôi phục PATCH is_deleted=false (lỗi live 12/12: frontend
gọi /kho/grammar thiếu /catalog -> 405, backend không có DELETE,
schema Patch chưa nhận is_deleted nên không khôi phục được).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.schemas import GrammarPointOut, GrammarPointPatch
from app.services.errors import NotFoundError
from tests.world import run, seed_basic

ROOT = Path(__file__).resolve().parents[1]


def _create(w):
    return run(
        w.catalog.create_grammar_point(
            lesson_id=w.lesson_a1_l1.id,
            title="〜たい",
            pattern="Vたい",
            usage="muốn làm",
            examples=[],
        )
    )


def test_admin_grammar_create_edit_delete_restore():
    w = seed_basic()
    point = _create(w)
    assert point.is_deleted is False

    edited = run(
        w.catalog.update_grammar_point(point.id, title="〜たいです")
    )
    assert edited.title == "〜たいです"

    deleted = run(w.catalog.delete_grammar_point(point.id))
    assert deleted.is_deleted is True
    # Xóa mềm: không còn trong danh sách công khai.
    rows = run(w.catalog.list_grammar_by_course())
    assert all(r.id != point.id for r in rows)
    # Xóa lại -> 404 như foundations.
    with pytest.raises(NotFoundError):
        run(w.catalog.delete_grammar_point(point.id))

    restored = run(
        w.catalog.update_grammar_point(point.id, is_deleted=False)
    )
    assert restored.is_deleted is False
    rows = run(w.catalog.list_grammar_by_course())
    assert any(r.id == point.id for r in rows)


def test_delete_grammar_not_found():
    w = seed_basic()
    with pytest.raises(NotFoundError):
        run(w.catalog.delete_grammar_point("g-khong-co"))


def test_grammar_patch_schema_accepts_is_deleted():
    body = GrammarPointPatch(is_deleted=False)
    assert body.model_dump(exclude_unset=True) == {"is_deleted": False}
    assert "is_deleted" in GrammarPointOut.model_fields


def test_grammar_admin_routes_under_catalog_prefix():
    from app.routers.catalog import router

    routes = {
        (method, route.path)
        for route in router.routes
        for method in (route.methods or set())
    }
    assert ("POST", "/catalog/kho/grammar") in routes
    assert ("PATCH", "/catalog/kho/grammar/{grammar_point_id}") in routes
    assert ("DELETE", "/catalog/kho/grammar/{grammar_point_id}") in routes


def test_frontend_admin_grammar_calls_catalog_prefix():
    auth = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")
    assert "api('/catalog/kho/grammar'" in auth
    assert "api('/catalog/kho/grammar/' + grammarId, { method: 'PATCH'" in auth
    assert "api('/catalog/kho/grammar/' + grammarId, { method: 'DELETE' })" in auth
    assert "api('/kho/grammar" not in auth
