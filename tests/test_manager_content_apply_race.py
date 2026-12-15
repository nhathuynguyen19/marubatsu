"""Regression race áp dụng nháp Manager/Admin sửa thẳng.

Cùng lớp bug race IntegrityError #943-#956 (16/12/2026):
``ManagerContentService.apply`` chạy trong savepoint của caller
(duyệt mục nháp/Admin sửa thẳng, ``manager_defer_commit``) nên
retry ở service con (từ Kho/ngữ pháp/kiến thức nền) ném lại thay
vì rollback toàn cục. Riêng tạo từ Kho/Kanji ở đây kiểm trùng
trước rồi insert+flush: hai Admin duyệt hai nháp cùng mặt chữ
song song thì người thua ném IntegrityError thô -> 500, thay vì
ValidationError trùng như đường kiểm trước.

Mô phỏng race không cần Postgres: kiểm trước thấy trống, tới
flush thì "người thắng" đã commit và ném IntegrityError đúng
constraint thật; lần thử lại phải thấy dòng người thắng.
"""

from __future__ import annotations

import uuid
from collections import deque
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from app.services.errors import ValidationError
from app.services.manager_content import ManagerContentService
from tests.world import run

LESSON_ID = uuid.uuid4()


def _integrity_error(constraint: str) -> IntegrityError:
    orig = Exception(
        "duplicate key value violates unique constraint "
        f'"{constraint}"'
    )
    orig.constraint_name = constraint
    return IntegrityError("INSERT ...", {}, orig)


class FakeSession:
    """scalar theo hàng đợi; flush thua race theo số lần dặn."""

    def __init__(self, scalar_queue, *, flush_failures=1,
                 constraint="uq_words_written_reading"):
        self.scalar_queue = deque(scalar_queue)
        self.flush_failures = flush_failures
        self.constraint = constraint
        self.added = []
        self.flush_calls = 0
        self.nested_entries = 0
        self.nested_rollbacks = 0
        self.info = {"manager_defer_commit": True}

    async def get(self, _model, _pk):
        return SimpleNamespace(id=LESSON_ID)

    async def scalar(self, _stmt):
        return self.scalar_queue.popleft()

    def add(self, row):
        self.added.append(row)

    async def flush(self):
        self.flush_calls += 1
        if self.flush_calls <= self.flush_failures:
            raise _integrity_error(self.constraint)

    @asynccontextmanager
    async def begin_nested(self):
        self.nested_entries += 1
        try:
            yield
        except Exception:
            self.nested_rollbacks += 1
            raise


def _service(session) -> ManagerContentService:
    return ManagerContentService(
        session, words=SimpleNamespace(), catalog=SimpleNamespace()
    )


def test_create_word_loses_race_returns_duplicate_validation():
    winner = SimpleNamespace(is_deleted=False)
    session = FakeSession([None, winner])
    with pytest.raises(ValidationError) as excinfo:
        run(_service(session).apply(
            "vocabulary", "create", None,
            {"lesson_id": str(LESSON_ID), "written_form": "猫",
             "reading": "ねこ", "meaning": "mèo"},
        ))
    assert excinfo.value.reason == "word_duplicate_kho"
    # Thử lại đúng một lần trong savepoint trong; lần hai kiểm
    # trùng thấy người thắng nên không insert dòng thứ hai.
    assert session.nested_entries == 2
    # Savepoint lần hai cũng rollback khi ValidationError nổi
    # lên caller; không có ghi nào lọt ra ngoài.
    assert session.nested_rollbacks == 2
    assert len(session.added) == 1


def test_create_kanji_loses_race_returns_duplicate_validation():
    winner = SimpleNamespace(is_deleted=True)
    session = FakeSession(
        [None, winner], constraint="kanji_character_key"
    )
    with pytest.raises(ValidationError) as excinfo:
        run(_service(session).apply(
            "kanji", "create", None, {"character": "猫"},
        ))
    assert excinfo.value.reason == "kanji_duplicate"
    assert "xóa mềm" in str(excinfo.value)
    assert session.nested_entries == 2
    # Savepoint lần hai cũng rollback khi ValidationError nổi
    # lên caller; không có ghi nào lọt ra ngoài.
    assert session.nested_rollbacks == 2
    assert len(session.added) == 1


def test_persistent_integrity_error_reraises_after_one_retry():
    session = FakeSession(
        [None, None], flush_failures=99,
    )
    with pytest.raises(IntegrityError):
        run(_service(session).apply(
            "vocabulary", "create", None,
            {"lesson_id": str(LESSON_ID), "written_form": "猫",
             "reading": "ねこ", "meaning": "mèo"},
        ))
    # Đúng một lần thử lại, không lặp vô hạn, không nuốt lỗi lạ.
    assert session.nested_entries == 2
    assert session.nested_rollbacks == 2
    assert session.flush_calls == 2
