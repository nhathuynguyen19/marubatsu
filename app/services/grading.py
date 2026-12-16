"""GradingService — lưu kết quả chấm — Marubatsu (Phần 3 §3).

Chia việc theo §1.1 (ràng buộc "không dồn tải lên DB"):
- Trình duyệt tính FSRS (difficulty / stability) bằng JS rồi gửi lên;
  server KHÔNG tính FSRS, chỉ lưu đúng các số trình duyệt gửi.
- Máy trạng thái (§3.2) + luật từ chối (§3.4) chạy Ở SERVER, không
  tin số trình duyệt gửi cho 3 trường này: `mastery_level`, `reps`,
  `ever_known` luôn do service suy ra từ dòng cũ + mức chấm.

Bảng chuyển trạng thái (§3.2):
- Chưa chấm: Again → unknown/reps 0; Hard → half/reps 1;
  Good → known/reps 1, everKnown=true.
- everKnown=false: Again → unknown/reps 0; Hard → half/reps+1;
  Good → known/reps+1, everKnown=true.
- everKnown=true: Again → forgotten/reps 0 (lapse, L26);
  Good → known/reps+1; Hard → TỪ CHỐI (§3.4, nút 50-50 ẩn hẳn
  với từ đã từng thuộc).

Mọi thay đổi tiến độ đi qua service này (§1). Reset tiến độ = xóa
vật lý dòng (không có dòng nghĩa là "chưa đánh dấu").
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Protocol
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CustomWord, GradeHistory, LearningProgress, Word
from app.repositories.protocols import (
    CustomWordRepository,
    GradeHistoryRepository,
    LearningProgressRepository,
    WordRepository,
)
from .common import (
    GRADES,
    Grade,
    MasteryLevel,
    ServiceBase,
    clamp_client_fsrs,
    fsrs_due_at,
    is_grade_before_due,
)
from .ranking import RankingRecorder, clean_client_event_id
from .ranking_cache import invalidate_ranking_cache
from .audit import add_audit_in_tx
from .errors import (
    ForbiddenError,
    GradeBeforeDueError,
    GradeRollbackConflictError,
    GradingRejectedError,
    NotFoundError,
    ValidationError,
)

_log = logging.getLogger("marubatsu.grading")


class GradingService(Protocol):
    """Nhận mức chấm, cập nhật tiến độ (FSRS đơn giản hóa, §3)."""

    async def grade_word(
        self,
        *,
        user_id: UUID,
        word_id: UUID,
        grade: Grade,
        difficulty: float,
        stability: float,
        now: datetime | None = None,
        client_event_id: str | None = None,
        source: str = "study_card",
    ) -> LearningProgress:
        """Chấm một từ Kho. `difficulty`/`stability` là số trình duyệt
        đã tính theo FSRS (§2.5); service kiểm tra khoảng rồi lưu."""
        ...

    async def grade_custom_word(
        self,
        *,
        user_id: UUID,
        custom_word_id: UUID,
        grade: Grade,
        difficulty: float,
        stability: float,
        now: datetime | None = None,
        client_event_id: str | None = None,
        source: str = "study_card",
    ) -> LearningProgress:
        """Chấm một từ tự tạo (luật chấm giống hệt từ Kho)."""
        ...

    async def rollback_grade(
        self, *, user_id: UUID, word_id: UUID | None = None,
        custom_word_id: UUID | None = None,
        expected_client_event_id: str | None = None,
        rollback_event_id: str,
        now: datetime | None = None,
    ) -> LearningProgress | None:
        """Huy lan cham moi nhat; None = ve chua cham."""
        ...

    async def list_grade_history(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        word_id: UUID | None = None,
        custom_word_id: UUID | None = None,
    ) -> list[GradeHistory]:
        """Lịch sử chấm của chính user, mới nhất trước."""
        ...

    async def get_progress(
        self, user_id: UUID, word_id: UUID
    ) -> LearningProgress | None:
        """Tiến độ của user trên một từ Kho (None = chưa chấm)."""
        ...

    async def get_custom_word_progress(
        self, user_id: UUID, custom_word_id: UUID
    ) -> LearningProgress | None:
        """Tiến độ của user trên một từ tự tạo."""
        ...

    async def reset_progress(self, *, user_id: UUID, word_id: UUID) -> None:
        """Xóa tiến độ một từ Kho (về trạng thái chưa chấm)."""
        ...

    async def reset_custom_word_progress(
        self, *, user_id: UUID, custom_word_id: UUID
    ) -> None:
        """Xóa tiến độ một từ tự tạo."""
        ...


class DefaultGradingService(ServiceBase):
    """Bản cài đặt duy nhất — máy trạng thái §3.2 chạy ở đây."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        progress: LearningProgressRepository,
        words: WordRepository,
        custom_words: CustomWordRepository,
        ranking: RankingRecorder | None = None,
        grade_history: GradeHistoryRepository | None = None,
    ) -> None:
        super().__init__(session)
        self._progress = progress
        self._words = words
        self._custom_words = custom_words
        self._ranking = ranking
        self._grade_history = grade_history

    # -- API ----------------------------------------------------------

    async def grade_word(
        self,
        *,
        user_id: UUID,
        word_id: UUID,
        grade: Grade,
        difficulty: float,
        stability: float,
        now: datetime | None = None,
        client_event_id: str | None = None,
        source: str = "study_card",
    ) -> LearningProgress:
        # Race chấm lần đầu / cùng client_event_id: chưa có dòng
        # tiến độ thì for_update không khóa được gì, hai máy cùng
        # insert -> người thua IntegrityError. _grade đã rollback;
        # thử lại đúng một lần, đọc lại dòng người thắng để dedupe
        # event / chống spam trước hạn quyết như đường thường.
        for attempt in range(2):
            word = await self._words.get_by_id(word_id)
            if word is None:
                raise NotFoundError(f"không có từ Kho {word_id}")
            existing = await self._progress.get_by_user_word(
                user_id, word_id, for_update=True
            )
            try:
                return await self._grade(
                    user_id=user_id,
                    existing=existing,
                    grade=grade,
                    difficulty=difficulty,
                    stability=stability,
                    now=now,
                    word_id=word_id,
                    word_deleted=bool(getattr(word, "is_deleted", False)),
                    client_event_id=client_event_id,
                    source=source,
                    written_form_snapshot=word.written_form,
                    reading_snapshot=word.reading,
            )
            except IntegrityError:
                if attempt == 1:
                    raise

    async def grade_custom_word(
        self,
        *,
        user_id: UUID,
        custom_word_id: UUID,
        grade: Grade,
        difficulty: float,
        stability: float,
        now: datetime | None = None,
        client_event_id: str | None = None,
        source: str = "study_card",
    ) -> LearningProgress:
        # Race như grade_word: thử lại một lần sau IntegrityError.
        for attempt in range(2):
            custom = await self._custom_words.get_by_id(custom_word_id)
            if custom is None:
                raise NotFoundError(
                    f"không có từ tự tạo {custom_word_id}"
                )
            if custom.user_id != user_id:
                raise ForbiddenError("từ tự tạo này không phải của user")
            existing = await self._progress.get_by_user_custom_word(
                user_id, custom_word_id, for_update=True
            )
            try:
                return await self._grade(
                    user_id=user_id,
                    existing=existing,
                    grade=grade,
                    difficulty=difficulty,
                    stability=stability,
                    now=now,
                    custom_word_id=custom_word_id,
                    client_event_id=client_event_id,
                    source=source,
                    written_form_snapshot=custom.written_form,
                    reading_snapshot=custom.reading,
            )
            except IntegrityError:
                if attempt == 1:
                    raise

    async def rollback_grade(
        self, *, user_id, word_id=None, custom_word_id=None,
        expected_client_event_id=None, rollback_event_id, now=None,
    ):
        """Huy dung lan cham moi nhat cua tu (mot buoc).

        expected_client_event_id la lan cham client dang thay;
        may khac da cham moi hon/da rollback -> 409 xung dot,
        khong ghi de. Retry cung rollback_event_id idempotent.
        Chua cham -> xoa progress ve chua cham. Den han -> khoi
        phuc snapshot before da qua han, bam lai ngay anchor due cu.
        """
        at = now or datetime.now(timezone.utc)
        rollback_event_id = clean_client_event_id(rollback_event_id)
        expected = clean_client_event_id(expected_client_event_id)
        if not rollback_event_id:
            raise ValidationError("thieu rollback_event_id")
        if (word_id is None) == (custom_word_id is None):
            raise ValidationError("rollback can dung mot dich")
        try:
            if self._grade_history is None:
                raise GradeRollbackConflictError()
            done = await self._grade_history.get_by_rollback_event(
                user_id, rollback_event_id)
            if done is not None:
                if word_id is not None:
                    return await self._progress.get_by_user_word(
                        user_id, word_id)
                return await self._progress.get_by_user_custom_word(
                    user_id, custom_word_id)
            if word_id is not None:
                existing = await self._progress.get_by_user_word(
                    user_id, word_id, for_update=True)
            else:
                existing = await self._progress.get_by_user_custom_word(
                    user_id, custom_word_id, for_update=True)
            latest = await self._grade_history.latest_for_target(
                user_id, word_id=word_id,
                custom_word_id=custom_word_id, for_update=True,
                include_void=True)
            if (latest is None or existing is None
                    or latest.rolled_back_at is not None):
                # Lan moi nhat da rollback: phai cham moi truoc,
                # khong lui chuoi ve moc cu hon.
                raise GradeRollbackConflictError()
            if expected and latest.client_event_id != expected:
                raise GradeRollbackConflictError()
            if latest.mastery_before is None:
                # Lan cham dau tien: ve chua cham.
                await self._progress.hard_delete(existing)
                restored = None
            else:
                if (latest.last_marked_before is None
                        or latest.ever_known_before is None):
                    # Dong cu thieu snapshot: khong doan.
                    raise GradeRollbackConflictError()
                existing.mastery_level = latest.mastery_before
                existing.reps = latest.reps_before
                existing.difficulty = latest.difficulty_before
                existing.stability = latest.stability_before
                existing.ever_known = latest.ever_known_before
                existing.last_marked_at = latest.last_marked_before
                existing.updated_at = at
                restored = await self._progress.update(existing)
            latest.rolled_back_at = at
            latest.rollback_event_id = rollback_event_id
            if (word_id is not None and self._ranking is not None
                    and hasattr(self._ranking, "record_rollback")):
                await self._ranking.record_rollback(
                    user_id=user_id, word_id=word_id,
                    points=getattr(latest, "ranking_points", 0) or 0,
                    graded_at=latest.graded_at,
                    rollback_event_id=rollback_event_id)
            add_audit_in_tx(
                self._session, actor_id=user_id,
                action="grade_rollback", target_type="grade_history",
                target_id=str(latest.id),
                summary={"client_event_id": latest.client_event_id,
                         "rollback_event_id": rollback_event_id})
            await self._commit()
            invalidate_ranking_cache()
            return restored
        except Exception:
            await self._rollback()
            raise

    async def list_grade_history(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        word_id: UUID | None = None,
        custom_word_id: UUID | None = None,
    ) -> list[GradeHistory]:
        if self._grade_history is None:
            return []
        return await self._grade_history.list_by_user(
            user_id, offset=offset, limit=limit,
            word_id=word_id, custom_word_id=custom_word_id,
        )

    async def get_progress(
        self, user_id: UUID, word_id: UUID
    ) -> LearningProgress | None:
        return await self._progress.get_by_user_word(user_id, word_id)

    async def get_custom_word_progress(
        self, user_id: UUID, custom_word_id: UUID
    ) -> LearningProgress | None:
        return await self._progress.get_by_user_custom_word(
            user_id, custom_word_id
        )

    async def reset_progress(self, *, user_id: UUID, word_id: UUID) -> None:
        try:
            row = await self._progress.get_by_user_word(user_id, word_id)
            if row is not None:
                await self._progress.hard_delete(row)
            await self._commit()
            invalidate_ranking_cache()
        except Exception:
            await self._rollback()
            raise

    async def reset_custom_word_progress(
        self, *, user_id: UUID, custom_word_id: UUID
    ) -> None:
        try:
            row = await self._progress.get_by_user_custom_word(
                user_id, custom_word_id
            )
            if row is not None:
                await self._progress.hard_delete(row)
            await self._commit()
            invalidate_ranking_cache()
        except Exception:
            await self._rollback()
            raise

    # -- Máy trạng thái (§3.2) ----------------------------------------

    async def _grade(
        self,
        *,
        user_id: UUID,
        existing: LearningProgress | None,
        grade: Grade,
        difficulty: float,
        stability: float,
        now: datetime | None,
        word_id: UUID | None = None,
        custom_word_id: UUID | None = None,
        word_deleted: bool = False,
        client_event_id: str | None = None,
        source: str = "study_card",
        written_form_snapshot: str = "",
        reading_snapshot: str = "",
    ) -> LearningProgress:
        marked_at = now or datetime.now(timezone.utc)
        # Khóa dedupe chuẩn hóa như ranking/sync: thừa khoảng
        # trắng hai đầu vẫn là cùng một sự kiện retry, toàn
        # khoảng trắng coi như không gửi id.
        client_event_id = clean_client_event_id(client_event_id)
        try:
            self._validate_inputs(grade, difficulty, stability)
            if source not in ("study_card", "lookup_mini_modal"):
                raise ValidationError(
                    f"nguồn chấm không hợp lệ: {source!r}"
                )
            if (
                client_event_id
                and existing is not None
                and (
                    (
                        self._grade_history is not None
                        and await self._grade_history.has_event(
                            user_id, client_event_id
                        )
                    )
                    or (
                        word_id is not None
                        and not word_deleted
                        and self._ranking is not None
                        and await self._ranking.has_grade_event(
                            user_id, client_event_id
                        )
                    )
                )
            ):
                # Retry cùng client_event_id (response lần đầu mất):
                # điểm đã dedupe, tiến độ cũng không áp lần hai —
                # reps/last_marked_at/FSRS giữ nguyên lần chấm thật.
                return existing
            ever_known = existing.ever_known if existing is not None else False
            prev_mastery = existing.mastery_level if existing else None
            prev_ever = existing.ever_known if existing else False
            prev_marked = existing.last_marked_at if existing else None
            prev_difficulty = (
                float(existing.difficulty)
                if existing is not None
                and existing.difficulty is not None else None
            )
            prev_stability = (
                float(existing.stability)
                if existing is not None
                and existing.stability is not None else None
            )
            prev_reps = existing.reps if existing is not None else 0
            # Luat moi 16/12/2026: truoc han MOI muc cham bi chan
            # (ke ca doi muc/sua nham lan dau), khong ghi history/
            # ranking, khong doi updated_at. Duong sua nham la
            # rollback lan moi nhat. Retry cung event da xu ly tren.
            if existing is not None and is_grade_before_due(
                last_marked_at=existing.last_marked_at,
                stability=existing.stability, at=marked_at,
            ):
                raise GradeBeforeDueError(fsrs_due_at(
                    existing.last_marked_at, existing.stability))
            if grade == "hard" and ever_known:
                raise GradingRejectedError(
                    "từ đã từng thuộc không chấm được 50-50"
                )
            # Anchor: cham den han muon lay due_at lam moc hieu luc,
            # khong lay luc bam muon keo lich; graded_at giu gio that.
            anchor_at = (
                fsrs_due_at(prev_marked, prev_stability)
                if existing is not None else marked_at
            )
            mastery, reps, ever_known = self._transition(
                existing=existing, grade=grade
            )
            elapsed_days = (
                (anchor_at - prev_marked).total_seconds() / 86400
                if prev_marked is not None else None
            )
            difficulty, stability = clamp_client_fsrs(
                prev_difficulty, prev_stability, elapsed_days,
                grade, difficulty, stability,
            )
            if existing is None:
                row = LearningProgress(
                    user_id=user_id,
                    word_id=word_id,
                    custom_word_id=custom_word_id,
                    mastery_level=mastery,
                    last_marked_at=anchor_at,
                    reps=reps,
                    difficulty=difficulty,
                    stability=stability,
                    ever_known=ever_known,
                    updated_at=datetime.now(timezone.utc),
                )
                row = await self._progress.add(row)
            else:
                existing.mastery_level = mastery
                existing.last_marked_at = anchor_at
                existing.reps = reps
                existing.difficulty = difficulty
                existing.stability = stability
                existing.ever_known = ever_known
                existing.updated_at = datetime.now(timezone.utc)
                row = await self._progress.update(existing)
            ranking_points = 0
            if word_id is not None and not word_deleted:
                if self._ranking is None:
                    _log.error(
                        "ranking_alert grade eligible=1 "
                        "recorder_missing=1 points_not_recorded=1"
                    )
                else:
                    ranking_points = await self._ranking.record_grade(
                        user_id=user_id, word_id=word_id, grade=grade,
                        existing_mastery=prev_mastery,
                        ever_known=prev_ever,
                        last_marked_at=prev_marked, now=marked_at,
                        client_event_id=client_event_id,
                    ) or 0
            if self._grade_history is not None:
                await self._grade_history.add_if_absent(GradeHistory(
                    user_id=user_id, word_id=word_id,
                    custom_word_id=custom_word_id,
                    written_form_snapshot=written_form_snapshot,
                    reading_snapshot=reading_snapshot, grade=grade,
                    mastery_before=prev_mastery, mastery_after=mastery,
                    difficulty_before=prev_difficulty,
                    difficulty_after=difficulty,
                    stability_before=prev_stability,
                    stability_after=stability,
                    reps_before=prev_reps, reps_after=reps,
                    source=source, client_event_id=client_event_id,
                    graded_at=marked_at, anchor_at=anchor_at,
                    last_marked_before=prev_marked,
                    ever_known_before=(
                        prev_ever if existing is not None else None),
                    ranking_points=int(ranking_points),
                ))
            await self._commit()
            invalidate_ranking_cache()
            return row
        except Exception:
            await self._rollback()
            raise

    @staticmethod
    def _validate_inputs(
        grade: Grade, difficulty: float, stability: float
    ) -> None:
        if grade not in GRADES:
            raise ValidationError(f"mức chấm không hợp lệ: {grade!r}")
        if not 1.0 <= difficulty <= 10.0:
            raise ValidationError(
                f"difficulty phải trong [1, 10], nhận {difficulty}"
            )
        if not stability > 0:
            raise ValidationError(
                f"stability phải > 0, nhận {stability}"
            )

    @staticmethod
    def _transition(
        *, existing: LearningProgress | None, grade: Grade
    ) -> tuple[MasteryLevel, int, bool]:
        """Bảng chuyển trạng thái §3.2 → (mastery_level, reps, ever_known)."""
        if existing is None:
            mastery: MasteryLevel = {
                "again": "unknown",
                "hard": "half",
                "good": "known",
            }[grade]
            return mastery, (0 if grade == "again" else 1), grade == "good"
        if existing.ever_known:
            # Đã từng thuộc: Again → forgotten (lapse L26); Good → known.
            # Hard đã bị từ chối ở trên, không tới được đây.
            if grade == "again":
                return "forgotten", 0, True
            return "known", existing.reps + 1, True
        mastery = {
            "again": "unknown",
            "hard": "half",
            "good": "known",
        }[grade]
        reps = 0 if grade == "again" else existing.reps + 1
        return mastery, reps, grade == "good"
