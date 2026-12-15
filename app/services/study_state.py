"""StudyStateService — vị trí đang học + tùy chọn — Marubatsu (Phần 3 §4.6).

`user_study_state`: PK (user_id, scope_key); không có dòng nghĩa là
trạng thái mới; reset = xóa vật lý dòng. `current_idx` đã bỏ —
resume bằng `current_word_id` + `checkpoint` (§4.6).

Mở lại phạm vi: tìm `current_word_id` trong deck mới — thấy thì bắt
đầu từ đó, không thấy thì bắt đầu từ đầu deck (luật này ở trình duyệt
khi xây deck, §4.4 — service chỉ lưu/trả trạng thái).
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import MAX_STUDY_STATE_SCOPES_PER_USER
from app.models import UserStudyState
from app.repositories.protocols import (
    CourseRepository,
    LessonRepository,
    UserStudyStateRepository,
)
from .common import ServiceBase, atomic, strip_format_chars
from .errors import NotFoundError, ValidationError

# Sentinel phân biệt "không truyền" với "truyền None (= xóa giá trị)".
_UNSET: object = object()


def clean_scope_key(scope_key: str) -> str:
    """Chuẩn hóa scope_key: loại ký tự Cf + cắt khoảng trắng
    hai đầu, chặn trống.

    PK là (user_id, scope_key) nên " study " và "study" là hai
    dòng riêng, hai máy lệch vị trí học/checkpoint; scope_key
    toàn khoảng trắng truthy nên lọt thành dòng rác. Ký tự
    định dạng vô hình/bidi (category Cf: U+200B, U+FEFF,
    U+202E...) cũng vậy: "study\\ufeff" nhìn giống hệt "study"
    nhưng là dòng riêng, scope_key toàn Cf qua kiểm trống.
    Khoảng trắng bên trong giữ nguyên (vẫn là scope khác).
    """
    cleaned = strip_format_chars(scope_key or "").strip()
    if not cleaned:
        raise ValidationError("mỗi trạng thái phải có scope_key")
    return cleaned


class StudyStateService(Protocol):
    """Vị trí đang học + tùy chọn, đồng bộ theo tài khoản (§4.6)."""

    async def get_state(
        self, user_id: UUID, scope_key: str
    ) -> UserStudyState | None:
        """Trạng thái học của user trong một phạm vi (None = chưa có)."""
        ...

    async def list_states(
        self, user_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[UserStudyState]:
        """Mọi trạng thái học của một user (mọi phạm vi)."""
        ...

    async def save_state(
        self,
        user_id: UUID,
        scope_key: str,
        *,
        current_word_id: UUID | None | object = _UNSET,
        current_course_id: UUID | None | object = _UNSET,
        current_lesson_id: UUID | None | object = _UNSET,
        grammar_course_id: UUID | None | object = _UNSET,
        grammar_lesson_id: UUID | None | object = _UNSET,
        sidebar_is_collapsed: bool | None | object = _UNSET,
        guide_seen: bool | None | object = _UNSET,
        selected_lesson_ids: list | None | object = _UNSET,
        checkpoint: dict | None | object = _UNSET,
        write_mode: str | None | object = _UNSET,
        sound_on: bool | None | object = _UNSET,
        sound_volume: float | None | object = _UNSET,
    ) -> UserStudyState:
        """Ghi trạng thái học: chỉ đổi các trường được truyền (truyền
        None nghĩa là xóa giá trị đó); chưa có dòng thì tạo mới."""
        ...

    async def reset_state(self, user_id: UUID, scope_key: str) -> None:
        """Xóa trạng thái một phạm vi (về trạng thái mới)."""
        ...


class DefaultStudyStateService(ServiceBase):
    """Bản cài đặt duy nhất — upsert qua repository."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        study_states: UserStudyStateRepository,
        courses: CourseRepository | None = None,
        lessons: LessonRepository | None = None,
    ) -> None:
        super().__init__(session)
        self._study_states = study_states
        # Kiểm tồn tại khóa/bài cho 4 cột FK trước khi ghi (None =
        # không kiểm, giữ hành vi cũ cho test dựng service tối thiểu).
        self._courses = courses
        self._lessons = lessons

    async def _null_missing_fk(self, field: str, value):
        """Id khóa/bài không còn dòng nào trong DB -> None.

        current/grammar course/lesson là FK: máy cũ cache còn id
        khóa/bài đã xóa HẲN gửi lên thì FK violation 500. Null như
        ON DELETE SET NULL lúc Admin xóa. Dòng còn (kể cả xóa mềm/
        tắt) thì FK thỏa, giữ id để restore resume đúng.
        """
        if value is _UNSET or value is None:
            return value
        repo = self._courses if field.endswith("course_id") else self._lessons
        if repo is None:
            return value
        row = await repo.get_by_id(
            value, include_deleted=True, include_inactive=True
        )
        return value if row is not None else None

    async def get_state(
        self, user_id: UUID, scope_key: str
    ) -> UserStudyState | None:
        return await self._study_states.get_by_user_scope(
            user_id, clean_scope_key(scope_key)
        )

    async def list_states(
        self, user_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[UserStudyState]:
        return await self._study_states.list_by_user(
            user_id, offset=offset, limit=limit
        )

    @atomic
    async def save_state(
        self, user_id: UUID, scope_key: str, **kwargs
    ) -> UserStudyState:
        # Race lưu lần đầu scope mới: kiểm trước trống, hai máy
        # cùng insert PK (user_id, scope_key) -> người thua
        # IntegrityError. Rollback rồi thử lại đúng một lần: lần
        # hai thấy dòng người thắng, áp trường đã gửi lên đó như
        # đường cập nhật thường. Trong savepoint Manager
        # (manager_defer_commit) ném lại cho caller quyết, không
        # rollback toàn cục. Lần hai vẫn lỗi thì ném tiếp.
        for attempt in range(2):
            try:
                return await self._save_state_once(
                    user_id, scope_key, **kwargs
                )
            except IntegrityError:
                defer = bool(
                    getattr(self._session, "info", {}).get(
                        "manager_defer_commit"
                    )
                )
                if attempt == 1 or defer:
                    raise
                await self._rollback()

    async def _save_state_once(
        self,
        user_id: UUID,
        scope_key: str,
        *,
        current_word_id: UUID | None | object = _UNSET,
        current_course_id: UUID | None | object = _UNSET,
        current_lesson_id: UUID | None | object = _UNSET,
        grammar_course_id: UUID | None | object = _UNSET,
        grammar_lesson_id: UUID | None | object = _UNSET,
        sidebar_is_collapsed: bool | None | object = _UNSET,
        guide_seen: bool | None | object = _UNSET,
        selected_lesson_ids: list | None | object = _UNSET,
        checkpoint: dict | None | object = _UNSET,
        write_mode: str | None | object = _UNSET,
        sound_on: bool | None | object = _UNSET,
        sound_volume: float | None | object = _UNSET,
    ) -> UserStudyState:
        scope_key = clean_scope_key(scope_key)
        if write_mode is not _UNSET and write_mode not in (
            None,
            "guide",
            "free",
        ):
            raise ValidationError(
                f"write_mode phải là 'guide' hoặc 'free', nhận {write_mode!r}"
            )
        if (
            sound_volume is not _UNSET
            and sound_volume is not None
            and not 0.0 <= sound_volume <= 1.0
        ):
            raise ValidationError(
                f"sound_volume phải trong [0, 1], nhận {sound_volume}"
            )
        if checkpoint is not _UNSET and checkpoint is not None:
            if not isinstance(checkpoint, dict):
                raise ValidationError("checkpoint phải là dict")
            # Client cũ chỉ gửi checkpoint: suy khóa/bài đang học
            # từ checkpoint để cột V15 luôn có dữ liệu tải trước.
            for field, key in (
                ("current_course_id", "course_id"),
                ("current_lesson_id", "lesson_id"),
            ):
                if locals()[field] is _UNSET and checkpoint.get(key):
                    try:
                        parsed = UUID(str(checkpoint[key]))
                    except (ValueError, TypeError):
                        continue
                    if field == "current_course_id":
                        current_course_id = parsed
                    else:
                        current_lesson_id = parsed
        if (
            guide_seen is not _UNSET
            and guide_seen is not None
            and isinstance(checkpoint, dict)
        ):
            # guide_seen không có cột riêng: gộp vào checkpoint JSON
            # (client cũng gửi bản trong checkpoint; cấp trên thắng).
            # Không gửi checkpoint thì để nhánh dưới gộp vào bản cũ,
            # tránh ghi đè mất checkpoint đang lưu.
            checkpoint = {**checkpoint, "guide_seen": bool(guide_seen)}
        # Id khóa/bài đã xóa hẳn (cache máy cũ) -> None, tránh FK 500.
        current_course_id = await self._null_missing_fk(
            "current_course_id", current_course_id
        )
        current_lesson_id = await self._null_missing_fk(
            "current_lesson_id", current_lesson_id
        )
        grammar_course_id = await self._null_missing_fk(
            "grammar_course_id", grammar_course_id
        )
        grammar_lesson_id = await self._null_missing_fk(
            "grammar_lesson_id", grammar_lesson_id
        )
        existing = await self._study_states.get_by_user_scope(
            user_id, scope_key
        )
        if existing is None:
            # Race né trần: khóa tạo theo user rồi tra lại — lượt
            # thua thấy scope người thắng vừa tạo (cập nhật lên đó)
            # hoặc đếm trần sau khi người thắng commit. Scope đã có
            # từ đầu không qua khóa, học thật không bị tuần tự hóa.
            await self._study_states.lock_create(user_id)
            existing = await self._study_states.get_by_user_scope(
                user_id, scope_key
            )
        if existing is None:
            # Audit đợt 4: trần số scope/user — scope_key tùy ý +
            # checkpoint tới 128k ký tự/scope phình DB vô hạn.
            # Scope đã có cập nhật bình thường, không khóa oan.
            rows = await self._study_states.list_by_user(
                user_id, limit=MAX_STUDY_STATE_SCOPES_PER_USER
            )
            if len(rows) >= MAX_STUDY_STATE_SCOPES_PER_USER:
                raise ValidationError(
                    "Bạn đã đạt giới hạn "
                    f"{MAX_STUDY_STATE_SCOPES_PER_USER} phạm vi "
                    "trạng thái học."
                )
        if existing is None:
            state = UserStudyState(
                user_id=user_id,
                scope_key=scope_key,
                current_word_id=(
                    current_word_id
                    if current_word_id is not _UNSET
                    else None
                ),
                current_course_id=(
                    current_course_id
                    if current_course_id is not _UNSET
                    else None
                ),
                current_lesson_id=(
                    current_lesson_id
                    if current_lesson_id is not _UNSET
                    else None
                ),
                grammar_course_id=(
                    grammar_course_id
                    if grammar_course_id is not _UNSET
                    else None
                ),
                grammar_lesson_id=(
                    grammar_lesson_id
                    if grammar_lesson_id is not _UNSET
                    else None
                ),
                # Cot NOT NULL (V19): chua truyen/None khi tao dong moi
                # thi mac dinh mo (False), khong ghi explicit None.
                sidebar_is_collapsed=(
                    bool(sidebar_is_collapsed)
                    if sidebar_is_collapsed is not _UNSET
                    else False
                ),
                selected_lesson_ids=(
                    [str(x) for x in selected_lesson_ids]
                    if selected_lesson_ids not in (_UNSET, None)
                    else None
                ),
                checkpoint=(
                    checkpoint
                    if checkpoint is not _UNSET
                    else (
                        {"guide_seen": bool(guide_seen)}
                        if guide_seen is not _UNSET
                        and guide_seen is not None
                        else None
                    )
                ),
                write_mode=(
                    write_mode if write_mode is not _UNSET else None
                ),
                sound_on=(sound_on if sound_on is not _UNSET else None),
                sound_volume=(
                    sound_volume if sound_volume is not _UNSET else None
                ),
            )
        else:
            state = existing
            if current_word_id is not _UNSET:
                state.current_word_id = current_word_id
            if current_course_id is not _UNSET:
                state.current_course_id = current_course_id
            if current_lesson_id is not _UNSET:
                state.current_lesson_id = current_lesson_id
            if grammar_course_id is not _UNSET:
                state.grammar_course_id = grammar_course_id
            if grammar_lesson_id is not _UNSET:
                state.grammar_lesson_id = grammar_lesson_id
            if sidebar_is_collapsed is not _UNSET and sidebar_is_collapsed is not None:
                state.sidebar_is_collapsed = sidebar_is_collapsed
            if selected_lesson_ids is not _UNSET:
                state.selected_lesson_ids = (
                    [str(x) for x in selected_lesson_ids]
                    if selected_lesson_ids is not None
                    else None
                )
            if checkpoint is not _UNSET:
                state.checkpoint = checkpoint
            elif guide_seen is not _UNSET and guide_seen is not None:
                merged = dict(state.checkpoint or {})
                merged["guide_seen"] = bool(guide_seen)
                state.checkpoint = merged
            if write_mode is not _UNSET:
                state.write_mode = write_mode
            if sound_on is not _UNSET:
                state.sound_on = sound_on
            if sound_volume is not _UNSET:
                state.sound_volume = sound_volume
        return await self._study_states.upsert(state)

    @atomic
    async def reset_state(self, user_id: UUID, scope_key: str) -> None:
        scope_key = clean_scope_key(scope_key)
        state = await self._study_states.get_by_user_scope(
            user_id, scope_key
        )
        if state is None:
            raise NotFoundError(
                f"không có trạng thái học {user_id} / {scope_key}"
            )
        await self._study_states.hard_delete(state)
