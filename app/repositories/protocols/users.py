"""Protocol nhóm người dùng & học tập — Database v2 §3.2.

Bảng: users, custom_words, word_overrides, learning_progress,
user_study_state. Mọi protocol đều kế thừa ``EntityRepository[T]``
nên đã có sẵn CRUD chung + nạp kèm + thêm loạt (xem common.py).
"""

from uuid import UUID

from app.models import (
    CustomWord,
    LearningProgress,
    User,
    UserStudyState,
    WordOverride,
)
from .common import EntityRepository


class UserRepository(EntityRepository[User]):
    """Tài khoản trong app (đăng nhập bằng email, xem §4.1)."""

    async def get_by_email(
        self,
        email: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> User | None:
        """Tìm user theo email (UNIQUE — khóa đăng nhập)."""
        ...

    async def get_by_refresh_token_hash(
        self,
        token_hash: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> User | None:
        """Tìm user theo hash của refresh token (cột có index riêng)."""
        ...


class CustomWordRepository(EntityRepository[CustomWord]):
    """Từ tự tạo của mỗi user — model riêng, KHÔNG FK tới words."""

    async def get_by_user_pair(
        self,
        user_id: UUID,
        written_form: str,
        reading: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> CustomWord | None:
        """Tìm từ tự tạo theo cặp (user, mặt chữ, cách đọc) —
        UNIQUE(user_id, written_form, reading)."""
        ...

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[CustomWord]:
        """Mọi từ tự tạo của một user."""
        ...

    async def list_by_lesson(
        self,
        lesson_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[CustomWord]:
        """Từ tự tạo gắn với một bài học."""
        ...


class WordOverrideRepository(EntityRepository[WordOverride]):
    """Bản sửa của user trên từ Kho — tối đa 1 bản / user / từ.

    Bảng này CHỈ có ``is_activated`` (không có ``is_deleted``):
    đọc mặc định lọc ``is_activated = true``; Reset đặt false,
    KHÔNG bao giờ xóa dòng (xem §3.7).
    """

    async def get_by_user_word(
        self,
        user_id: UUID,
        word_id: UUID,
        *,
        include_inactive: bool = False,
    ) -> WordOverride | None:
        """Bản sửa của user trên một từ Kho (UNIQUE(user_id, word_id))."""
        ...

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        include_inactive: bool = False,
    ) -> list[WordOverride]:
        """Mọi bản sửa đang bật của một user."""
        ...

    async def list_by_word(
        self,
        word_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        include_inactive: bool = False,
    ) -> list[WordOverride]:
        """Mọi bản sửa (của các user khác nhau) trên một từ Kho."""
        ...


class LearningProgressRepository(EntityRepository[LearningProgress]):
    """Tiến độ ôn theo FSRS đơn giản hóa — KHÔNG có cột cờ.

    Không có dòng đã nghĩa là "chưa đánh dấu"; reset tiến độ LÀ
    xóa vật lý dòng (``delete`` ở đây xóa thật, xem §3.7).
    Chỉ một trong hai FK khác NULL (CHECK ck_one_target).
    """

    async def get_by_user_word(
        self, user_id: UUID, word_id: UUID
    ) -> LearningProgress | None:
        """Tiến độ của user trên một từ Kho (UNIQUE(user_id, word_id))."""
        ...

    async def get_by_user_custom_word(
        self, user_id: UUID, custom_word_id: UUID
    ) -> LearningProgress | None:
        """Tiến độ của user trên một từ tự tạo
        (UNIQUE(user_id, custom_word_id))."""
        ...

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        mastery_level: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[LearningProgress]:
        """Mọi tiến độ của một user; lọc thêm theo ``mastery_level``
        ('known' | 'half' | 'unknown' | 'forgotten') nếu truyền."""
        ...


class UserStudyStateRepository(EntityRepository[UserStudyState]):
    """Vị trí đang học + tùy chọn, đồng bộ theo tài khoản.

    Khóa chính tổ hợp (user_id, scope_key) — KHÔNG có cột id riêng.
    Không có dòng = trạng thái mới; reset LÀ xóa vật lý dòng.
    """

    async def get_by_user_scope(
        self, user_id: UUID, scope_key: str
    ) -> UserStudyState | None:
        """Trạng thái học của user trong một phạm vi (vd 'lesson:<id>')."""
        ...

    async def list_by_user(
        self, user_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[UserStudyState]:
        """Mọi trạng thái học của một user (mọi phạm vi)."""
        ...

    async def upsert(self, state: UserStudyState) -> UserStudyState:
        """Ghi trạng thái học: có rồi thì cập nhật, chưa có thì thêm.
        Dùng cho checkpoint/vị trí đang học (ghi đè toàn bộ dòng)."""
        ...


__all__ = [
    "CustomWordRepository",
    "LearningProgressRepository",
    "UserRepository",
    "UserStudyStateRepository",
    "WordOverrideRepository",
]
