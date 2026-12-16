"""Bản cài đặt Postgres nhóm người dùng & học tập — Database v2 §3.2."""

from uuid import UUID

from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    CustomWord,
    Feedback,
    GradeHistory,
    LearningProgress,
    RefreshToken,
    User,
    UserConsent,
    UserStudyState,
    Word,
)
from app.repositories.protocols.users import (
    CustomWordRepository,
    FeedbackRepository,
    GradeHistoryRepository,
    LearningProgressRepository,
    RefreshTokenRepository,
    UserConsentRepository,
    UserRepository,
    UserStudyStateRepository,
)
from .common import PostgresEntityRepository


class PostgresUserConsentRepository(
    PostgresEntityRepository[UserConsent], UserConsentRepository
):
    """Bằng chứng đồng ý khi đăng ký — không có cột cờ."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, UserConsent)

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[UserConsent]:
        stmt = (
            select(UserConsent)
            .where(UserConsent.user_id == user_id)
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def delete_by_user(self, user_id: UUID) -> int:
        """Xóa hết bằng chứng đồng ý của user (tự xóa tài khoản)."""
        result = await self._session.execute(
            delete(UserConsent).where(UserConsent.user_id == user_id)
        )
        return result.rowcount


class PostgresUserRepository(
    PostgresEntityRepository[User], UserRepository
):
    """Tài khoản trong app."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, User)

    async def get_by_email(
        self,
        email: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> User | None:
        stmt = select(User).where(User.email == email).where(
            *self._visibility_filters(
                include_deleted=include_deleted,
                include_inactive=include_inactive,
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_by_username(
        self,
        username: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> User | None:
        stmt = (
            select(User)
            .where(func.lower(User.username) == username.lower())
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def ranking(
        self, limit: int = 100, include_user_id=None
    ) -> list[dict]:
        # Business xóa mềm (13/12): progress giữ trong DB để khôi
        # phục, nhưng ranking hiện hành chỉ tính từ Kho đang hiện
        # (custom_word giữ nguyên như cũ).
        # Trọn đời: từ Kho đang hiện + custom đang hiện (custom đã
        # xóa mềm không còn tính, nhất quán business xóa mềm).
        visible_progress = (
            (Word.is_deleted.is_(False))
            | (CustomWord.is_deleted.is_(False))
        )
        known_visible = (
            (LearningProgress.mastery_level == "known")
            & visible_progress
        )
        words = func.count(LearningProgress.id).filter(known_visible)
        times = func.coalesce(
            func.sum(LearningProgress.reps).filter(known_visible),
            0,
        )
        updated_at = func.max(
            LearningProgress.last_marked_at
        ).filter(visible_progress)
        stmt = (
            select(
                User.id,
                User.username,
                User.name,
                User.avatar_url,
                User.ranking_public,
                words.label("words"),
                times.label("times"),
                updated_at.label("updated_at"),
            )
            .outerjoin(
                LearningProgress, LearningProgress.user_id == User.id
            )
            .outerjoin(Word, Word.id == LearningProgress.word_id)
            .outerjoin(
                CustomWord,
                CustomWord.id == LearningProgress.custom_word_id,
            )
            .where(
                User.is_deleted.is_(False),
                User.is_activated.is_not(False),
                # Ẩn tài khoản QA/kiểm thử khỏi xếp hạng thật.
                or_(
                    User.id == include_user_id,
                    (
                        User.ranking_public.is_not(False)
                        & ~User.username.like("qa_%")
                        & ~User.username.like("kiemthu%")
                        & ~User.username.like("testuser%")
                        & ~User.username.like("kanji14%")
                        & ~User.email.like("%@marubatsu.local")
                    ),
                ),
            )
            .group_by(
                User.id, User.username, User.name, User.avatar_url,
                User.ranking_public,
            )
            .order_by(
                words.desc(),
                times.desc(),
                updated_at.asc().nulls_last(),
                User.username.asc(),
            )
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            {
                "user_id": row.id,
                "username": row.username,
                "name": row.name,
                "avatar_url": row.avatar_url,
                "ranking_public": row.ranking_public,
                "words": int(row.words or 0),
                "times": int(row.times or 0),
                "updated_at": row.updated_at,
            }
            for row in rows
        ]

    async def get_by_reset_token_hash(
        self, token_hash: str, *, for_update: bool = False
    ) -> User | None:
        stmt = select(User).where(
            User.reset_password_token_hash == token_hash
        )
        if for_update:
            # Khóa dòng + nạp trạng thái người thắng đã commit:
            # hai lượt dùng cùng link song song thì lượt sau chờ,
            # hash đã bị xóa nên tra lại không thấy dòng.
            stmt = stmt.with_for_update().execution_options(
                populate_existing=True
            )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_admins_for_update(self) -> list[User]:
        # Khóa mọi dòng admin theo thứ tự id (tránh deadlock giữa
        # các lượt cùng khóa tập này) + populate_existing nạp
        # trạng thái người thắng đã commit vào object trong session.
        stmt = (
            select(User)
            .where(User.role == "admin", User.is_deleted.is_(False))
            .order_by(User.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return list((await self._session.execute(stmt)).scalars().all())


class PostgresCustomWordRepository(
    PostgresEntityRepository[CustomWord], CustomWordRepository
):
    """Từ tự tạo của mỗi user."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, CustomWord)

    async def lock_create(self, user_id: UUID) -> None:
        # Khóa giao dịch theo user (như feedback-create): đếm
        # trần custom phải đọc sau khi lượt song song trước commit.
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"custom-word-create:{user_id}"},
        )

    async def get_by_user_pair(
        self,
        user_id: UUID,
        written_form: str,
        reading: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> CustomWord | None:
        stmt = (
            select(CustomWord)
            .where(CustomWord.user_id == user_id)
            .where(CustomWord.written_form == written_form)
            .where(CustomWord.reading == reading)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[CustomWord]:
        stmt = (
            select(CustomWord)
            .where(CustomWord.user_id == user_id)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_word_id(
        self,
        word_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[CustomWord]:
        stmt = (
            select(CustomWord)
            .where(CustomWord.word_id == word_id)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_lesson(
        self,
        lesson_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[CustomWord]:
        stmt = (
            select(CustomWord)
            .where(CustomWord.lesson_id == lesson_id)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_pair(
        self,
        written_form: str,
        reading: str,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[CustomWord]:
        stmt = (
            select(CustomWord)
            .where(CustomWord.written_form == written_form)
            .where(CustomWord.reading == reading)
            .where(*self._visibility_filters())
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())


class PostgresRefreshTokenRepository(
    PostgresEntityRepository[RefreshToken], RefreshTokenRepository
):
    """Phiên đăng nhập — refresh token, 1 dòng / máy-trình duyệt (Đ8)."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, RefreshToken)

    async def get_by_token_hash(
        self, token_hash: str
    ) -> RefreshToken | None:
        # Khóa dòng (FOR UPDATE): 2 refresh cùng lúc xếp hàng — thằng
        # sau thấy lần xoay đã commit rồi thì đi nhánh grace, thay vì
        # đọc snapshot cũ rồi ghi đè làm mất token của thằng trước.
        stmt = (
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update()
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_by_previous_token_hash(
        self, token_hash: str
    ) -> RefreshToken | None:
        stmt = (
            select(RefreshToken)
            .where(
                or_(
                    RefreshToken.previous_token_hash == token_hash,
                    RefreshToken.previous2_token_hash == token_hash,
                    RefreshToken.previous3_token_hash == token_hash,
                )
            )
            .with_for_update()
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def _get_with_user(
        self, condition
    ) -> tuple[RefreshToken, User | None] | None:
        stmt = (
            select(RefreshToken, User)
            .outerjoin(
                User,
                (User.id == RefreshToken.user_id)
                & (User.is_deleted.is_(False)),
            )
            .where(condition)
            .with_for_update(of=RefreshToken)
        )
        row = (await self._session.execute(stmt)).one_or_none()
        return (row[0], row[1]) if row is not None else None

    async def get_by_token_hash_with_user(
        self, token_hash: str
    ) -> tuple[RefreshToken, User | None] | None:
        return await self._get_with_user(
            RefreshToken.token_hash == token_hash
        )

    async def get_by_previous_token_hash_with_user(
        self, token_hash: str
    ) -> tuple[RefreshToken, User | None] | None:
        return await self._get_with_user(
            or_(
                RefreshToken.previous_token_hash == token_hash,
                RefreshToken.previous2_token_hash == token_hash,
                RefreshToken.previous3_token_hash == token_hash,
            )
        )


    async def list_by_user(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[RefreshToken]:
        stmt = (
            select(RefreshToken)
            .where(RefreshToken.user_id == user_id)
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def delete_by_user(self, user_id: UUID) -> int:
        """Xóa hết phiên của user (đăng xuất mọi máy)."""
        result = await self._session.execute(
            delete(RefreshToken).where(RefreshToken.user_id == user_id)
        )
        return result.rowcount


class PostgresLearningProgressRepository(
    PostgresEntityRepository[LearningProgress], LearningProgressRepository
):
    """Tiến độ ôn — không có cột cờ, reset là xóa vật lý dòng."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, LearningProgress)

    async def get_by_user_word(
        self, user_id: UUID, word_id: UUID, *, for_update: bool = False
    ) -> LearningProgress | None:
        stmt = (
            select(LearningProgress)
            .where(LearningProgress.user_id == user_id)
            .where(LearningProgress.word_id == word_id)
        )
        if for_update:
            # Chấm song song cùng từ: khóa dòng tới commit để
            # guard luân phiên/history đọc trạng thái mới nhất.
            stmt = stmt.with_for_update()
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_by_user_custom_word(
        self, user_id: UUID, custom_word_id: UUID,
        *, for_update: bool = False
    ) -> LearningProgress | None:
        stmt = (
            select(LearningProgress)
            .where(LearningProgress.user_id == user_id)
            .where(LearningProgress.custom_word_id == custom_word_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_by_word(
        self,
        word_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[LearningProgress]:
        stmt = (
            select(LearningProgress)
            .where(LearningProgress.word_id == word_id)
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_user_targets(
        self,
        user_id: UUID,
        *,
        word_ids: list[UUID],
        custom_word_ids: list[UUID],
    ) -> list[LearningProgress]:
        conditions = []
        if word_ids:
            conditions.append(LearningProgress.word_id.in_(word_ids))
        if custom_word_ids:
            conditions.append(
                LearningProgress.custom_word_id.in_(custom_word_ids)
            )
        if not conditions:
            return []
        # Push song song cùng từ: khóa giao dịch theo user rồi khóa
        # dòng hiện có, tránh hai giao dịch cùng chèn gây lỗi duy
        # nhất 500 (Giám đốc báo 11/12).
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"sync-progress:{user_id}"},
        )
        stmt = (
            select(LearningProgress)
            .where(LearningProgress.user_id == user_id)
            .where(or_(*conditions))
            .with_for_update()
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        mastery_level: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[LearningProgress]:
        stmt = select(LearningProgress).where(
            LearningProgress.user_id == user_id
        )
        if mastery_level is not None:
            stmt = stmt.where(
                LearningProgress.mastery_level == mastery_level
            )
        stmt = stmt.order_by(*self._pk_order()).offset(offset).limit(limit)
        return list((await self._session.execute(stmt)).scalars().all())

    async def delete_by_user(self, user_id: UUID) -> int:
        """Xóa hết tiến độ của user (tự xóa tài khoản)."""
        result = await self._session.execute(
            delete(LearningProgress).where(
                LearningProgress.user_id == user_id
            )
        )
        return result.rowcount


class PostgresUserStudyStateRepository(
    PostgresEntityRepository[UserStudyState], UserStudyStateRepository
):
    """Trạng thái học — khóa chính tổ hợp (user_id, scope_key)."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, UserStudyState)

    async def lock_create(self, user_id: UUID) -> None:
        # Khóa giao dịch theo user (như feedback-create): đếm
        # trần scope phải đọc sau khi lượt song song trước commit.
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"study-state-create:{user_id}"},
        )

    async def get_by_user_scope(
        self, user_id: UUID, scope_key: str
    ) -> UserStudyState | None:
        stmt = (
            select(UserStudyState)
            .where(UserStudyState.user_id == user_id)
            .where(UserStudyState.scope_key == scope_key)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_by_user(
        self, user_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[UserStudyState]:
        stmt = (
            select(UserStudyState)
            .where(UserStudyState.user_id == user_id)
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_current_word(
        self, word_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[UserStudyState]:
        stmt = (
            select(UserStudyState)
            .where(UserStudyState.current_word_id == word_id)
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def count_word_refs(
        self, word_id: UUID
    ) -> tuple[int, int]:
        current = await self._session.scalar(
            select(func.count())
            .select_from(UserStudyState)
            .where(UserStudyState.current_word_id == word_id)
        )
        checkpoint = await self._session.scalar(
            select(func.count())
            .select_from(UserStudyState)
            .where(
                UserStudyState.checkpoint["id"].astext
                == str(word_id)
            )
        )
        return int(current or 0), int(checkpoint or 0)

    async def upsert(self, state: UserStudyState) -> UserStudyState:
        """Có rồi thì cập nhật toàn bộ trường, chưa có thì thêm."""
        existing = await self.get_by_user_scope(state.user_id, state.scope_key)
        if existing is None:
            return await self.add(state)
        existing.current_word_id = state.current_word_id
        existing.checkpoint = state.checkpoint
        existing.write_mode = state.write_mode
        existing.sound_on = state.sound_on
        existing.sound_volume = state.sound_volume
        await self._session.flush()
        return existing

    async def delete_by_user(self, user_id: UUID) -> int:
        """Xóa hết trạng thái học của user (tự xóa tài khoản)."""
        result = await self._session.execute(
            delete(UserStudyState).where(UserStudyState.user_id == user_id)
        )
        return result.rowcount



class PostgresFeedbackRepository(
    PostgresEntityRepository[Feedback], FeedbackRepository
):
    """Phản hồi của user gửi cho admin (bảng feedbacks, V4)."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Feedback)

    async def lock_create(self, user_id: UUID) -> None:
        # Khóa giao dịch theo user (như sync-progress): dedupe +
        # trần giờ phải đọc sau khi lượt song song trước commit.
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"feedback-create:{user_id}"},
        )

    async def list_by_user(
        self, user_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[Feedback]:
        stmt = (
            select(Feedback)
            .where(Feedback.user_id == user_id)
            .order_by(Feedback.created_at.desc(), Feedback.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_by_status(
        self, status: str, *, offset: int = 0, limit: int = 100
    ) -> list[Feedback]:
        stmt = (
            select(Feedback)
            .where(Feedback.status == status)
            .order_by(Feedback.created_at.desc(), Feedback.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def count_by_status(self, status: str) -> int:
        stmt = (
            select(func.count())
            .select_from(Feedback)
            .where(Feedback.status == status)
        )
        return int((await self._session.execute(stmt)).scalar_one())

    async def list_filtered(
        self,
        *,
        status: str | None = None,
        type: str | None = None,
        user_id: UUID | None = None,
        page: str | None = None,
        context_type: str | None = None,
        context_id: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Feedback]:
        stmt = (
            select(Feedback)
            .order_by(Feedback.created_at.desc(), Feedback.id.desc())
            .offset(offset)
            .limit(limit)
        )
        if status is not None:
            stmt = stmt.where(Feedback.status == status)
        if type is not None:
            stmt = stmt.where(Feedback.type == type)
        if user_id is not None:
            stmt = stmt.where(Feedback.user_id == user_id)
        if page is not None:
            stmt = stmt.where(Feedback.page == page)
        if context_type is not None:
            stmt = stmt.where(Feedback.context_type == context_type)
        if context_id is not None:
            stmt = stmt.where(Feedback.context_id == context_id)
        return list((await self._session.execute(stmt)).scalars().all())


class PostgresGradeHistoryRepository(
    PostgresEntityRepository[GradeHistory], GradeHistoryRepository
):
    """Lịch sử chấm append-only — không sửa/xóa dòng lẻ."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, GradeHistory)

    async def has_event(
        self, user_id: UUID, client_event_id: str
    ) -> bool:
        stmt = select(GradeHistory.id).where(
            GradeHistory.user_id == user_id,
            GradeHistory.client_event_id == client_event_id,
        )
        return (await self._session.execute(stmt)).first() is not None

    async def add_if_absent(self, row: GradeHistory) -> bool:
        if row.client_event_id and await self.has_event(
            row.user_id, row.client_event_id
        ):
            return False
        self._session.add(row)
        await self._session.flush()
        return True

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        word_id: UUID | None = None,
        custom_word_id: UUID | None = None,
    ) -> list[GradeHistory]:
        stmt = (
            select(GradeHistory)
            .where(GradeHistory.user_id == user_id,
                   GradeHistory.rolled_back_at.is_(None))
            .order_by(
                GradeHistory.graded_at.desc(),
                GradeHistory.created_at.desc(),
            )
            .offset(offset)
            .limit(limit)
        )
        if word_id is not None:
            stmt = stmt.where(GradeHistory.word_id == word_id)
        if custom_word_id is not None:
            stmt = stmt.where(
                GradeHistory.custom_word_id == custom_word_id
            )
        return list((await self._session.execute(stmt)).scalars().all())

    async def delete_by_user(self, user_id: UUID) -> int:
        result = await self._session.execute(
            delete(GradeHistory).where(
                GradeHistory.user_id == user_id
            )
        )
        return result.rowcount or 0

    async def latest_for_target(
        self, user_id, *, word_id=None, custom_word_id=None,
        for_update=False, include_void=False,
    ):
        stmt = (
            select(GradeHistory)
            .where(GradeHistory.user_id == user_id)
            .order_by(GradeHistory.graded_at.desc(),
                      GradeHistory.created_at.desc())
            .limit(1)
        )
        if not include_void:
            stmt = stmt.where(GradeHistory.rolled_back_at.is_(None))
        if word_id is not None:
            stmt = stmt.where(GradeHistory.word_id == word_id)
        if custom_word_id is not None:
            stmt = stmt.where(
                GradeHistory.custom_word_id == custom_word_id)
        if for_update:
            stmt = stmt.with_for_update()
        return (await self._session.execute(stmt)).scalars().first()

    async def get_by_event(self, user_id, client_event_id):
        stmt = select(GradeHistory).where(
            GradeHistory.user_id == user_id,
            GradeHistory.client_event_id == client_event_id)
        return (await self._session.execute(stmt)).scalars().first()

    async def get_by_rollback_event(self, user_id, rollback_event_id):
        stmt = select(GradeHistory).where(
            GradeHistory.user_id == user_id,
            GradeHistory.rollback_event_id == rollback_event_id)
        return (await self._session.execute(stmt)).scalars().first()


__all__ = [
    "PostgresCustomWordRepository",
    "PostgresFeedbackRepository",
    "PostgresGradeHistoryRepository",
    "PostgresLearningProgressRepository",
    "PostgresRefreshTokenRepository",
    "PostgresUserConsentRepository",
    "PostgresUserRepository",
    "PostgresUserStudyStateRepository",
]
