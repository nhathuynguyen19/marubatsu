"""Protocol nhóm người dùng & học tập — Database v2 §3.2.

Bảng: users, custom_words, refresh_tokens, learning_progress,
user_study_state, feedbacks (V4). Mọi protocol đều kế thừa ``EntityRepository[T]``
nên đã có sẵn CRUD chung + nạp kèm + thêm loạt (xem common.py).
"""

from uuid import UUID

from app.models import (
    CustomWord,
    Feedback,
    GradeHistory,
    LearningProgress,
    RefreshToken,
    User,
    UserConsent,
    UserStudyState,
)
from .common import EntityRepository


class UserConsentRepository(EntityRepository[UserConsent]):
    """Bằng chứng đồng ý khi đăng ký — audit pháp lý (lỗi đỏ).

    Một dòng / một lần đồng ý: ai (user_id), thời điểm (consented_at),
    mục đích (purpose), phiên bản chính sách (policy_version). Không
    có cột cờ nên ``delete`` ở đây xóa vật lý dòng (như progress).
    """

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[UserConsent]:
        """Mọi lần đồng ý của một user (mới nhất xếp sau — theo thứ
        tự khóa chính; gọi nhiều lần khi chính sách đổi phiên bản)."""
        ...

    async def delete_by_user(self, user_id: UUID) -> int:
        """Xóa hết bằng chứng đồng ý của một user (tự xóa tài khoản)
        — trả về số dòng đã xóa. DB cũng có ON DELETE CASCADE nhưng
        service xóa tường minh trước khi xóa user: ORM sẽ đặt
        ``user_id`` của dòng consent đã nạp thành NULL khi user bị
        xóa, mà cột này NOT NULL nên lỗi FK (xem
        ``delete_own_account``)."""
        ...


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

    async def get_by_username(
        self,
        username: str,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> User | None:
        """Tìm user theo username, không phân biệt hoa thường
        (V14: UNIQUE lower(username) ở DB)."""
        ...

    async def ranking(
        self, limit: int = 100, include_user_id=None
    ) -> list[dict]:
        """Xếp hạng tiến độ thật: words = số từ mastery known,
        times = tổng reps; sắp words giảm, times giảm, username
        tăng. Chỉ user chưa xóa, đang kích hoạt."""
        ...

    async def get_by_reset_token_hash(
        self, token_hash: str, *, for_update: bool = False
    ) -> User | None:
        """Tìm user theo hash token đặt lại mật khẩu (cột
        ``reset_password_token_hash`` — tra cứu được vì SHA-256 là
        hàm xác định, §7.7/§7.8). ``for_update=True`` khóa dòng
        FOR UPDATE + nạp trạng thái mới nhất: lượt dùng link thua
        race chờ người thắng commit rồi tra lại không thấy hash
        (đã xóa) nên bị từ chối — link chỉ dùng được một lần."""
        ...

    async def list_admins_for_update(self) -> list[User]:
        """Mọi admin chưa xóa (kể cả bị khóa), khóa dòng FOR UPDATE
        theo thứ tự id + nạp trạng thái mới nhất. Đường làm giảm
        số admin (xóa/hạ vai/khóa) khóa tập này trước khi kiểm
        "còn admin khác không": hai Admin cuối chạy song song thì
        lượt sau chờ người thắng commit rồi kiểm trên trạng thái
        thật, không cùng qua để hệ thống còn 0 admin."""
        ...


class CustomWordRepository(EntityRepository[CustomWord]):
    """Từ tự tạo của mỗi user — model riêng, KHÔNG FK tới words."""

    async def lock_create(self, user_id: UUID) -> None:
        """Khóa tuần tự hóa tạo từ tự tạo của một user trong transaction.

        Trần tổng custom/user đếm dòng rồi mới insert: không khóa
        thì hai lượt song song tạo hai cặp khác nhau ở mốc trần-1
        cùng thấy chưa chạm trần và cùng qua. Khóa theo user để
        lượt thua đếm lại sau khi người thắng commit.
        """
        ...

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

    async def list_by_word_id(
        self,
        word_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[CustomWord]:
        """Mọi custom đang link tới từ Kho này (kể cả đã xóa mềm khi
        include_deleted) — đếm/unlink trước hard-delete từ Kho."""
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

    async def list_by_pair(
        self,
        written_form: str,
        reading: str,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[CustomWord]:
        """Mọi từ tự tạo (mọi user, đang hiện) trùng cặp mặt chữ/
        cách đọc — convert-matching Đ18 không quét toàn bảng
        custom_words (audit đợt 7)."""
        ...


class RefreshTokenRepository(EntityRepository[RefreshToken]):
    """Phiên đăng nhập — refresh token, 1 dòng / máy-trình duyệt (Đ8).

    Chỉ lưu HASH (SHA-256 hex), không lưu token gốc. Xoay token chỉ
    đổi dòng của máy đó; đăng xuất mọi máy = xóa hết dòng của user.
    """

    async def get_by_token_hash(
        self, token_hash: str
    ) -> RefreshToken | None:
        """Tìm dòng refresh token theo hash (UNIQUE(token_hash))."""
        ...

    async def get_by_previous_token_hash(
        self, token_hash: str
    ) -> RefreshToken | None:
        """Tìm dòng theo hash của token vừa bị thay thế (grace period).

        Dùng cho refresh mang mã cũ trong 60 giây sau khi xoay.
        """
        ...

    async def get_by_token_hash_with_user(
        self, token_hash: str
    ) -> tuple[RefreshToken, User | None] | None:
        """Dòng refresh + user của nó trong 1 query JOIN (refresh
        bớt 1 vòng DB xa); khóa FOR UPDATE chỉ dòng refresh. User
        đã xóa mềm trả None như get_by_id mặc định, user bị khóa
        vẫn trả để service báo account_locked."""
        ...

    async def get_by_previous_token_hash_with_user(
        self, token_hash: str
    ) -> tuple[RefreshToken, User | None] | None:
        """Như get_by_token_hash_with_user nhưng theo hash grace."""
        ...

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[RefreshToken]:
        """Mọi phiên đăng nhập của một user (mọi máy-trình duyệt)."""
        ...

    async def delete_by_user(self, user_id: UUID) -> int:
        """Xóa hết phiên của một user (đăng xuất mọi máy) — trả về số dòng đã xóa."""
        ...


class LearningProgressRepository(EntityRepository[LearningProgress]):
    """Tiến độ ôn theo FSRS đơn giản hóa — KHÔNG có cột cờ.

    Không có dòng đã nghĩa là "chưa đánh dấu"; reset tiến độ LÀ
    xóa vật lý dòng (``delete`` ở đây xóa thật, xem §3.7).
    Chỉ một trong hai FK khác NULL (CHECK ck_one_target).
    """

    async def get_by_user_word(
        self, user_id: UUID, word_id: UUID, *, for_update: bool = False
    ) -> LearningProgress | None:
        """Tiến độ của user trên một từ Kho (UNIQUE(user_id, word_id))."""
        ...

    async def get_by_user_custom_word(
        self, user_id: UUID, custom_word_id: UUID,
        *, for_update: bool = False
    ) -> LearningProgress | None:
        """Tiến độ của user trên một từ tự tạo
        (UNIQUE(user_id, custom_word_id))."""
        ...

    async def list_by_word(
        self,
        word_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[LearningProgress]:
        """Mọi tiến độ trên một từ Kho (mọi user) — đếm trước
        hard-delete, phá hủy progress phải xác nhận riêng."""
        ...

    async def list_by_user_targets(
        self,
        user_id: UUID,
        *,
        word_ids: list[UUID],
        custom_word_ids: list[UUID],
    ) -> list[LearningProgress]:
        """Tiến độ của user trên các đích cho trước trong 1 query
        (sync push theo lô). Hai danh sách đều rỗng trả []."""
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

    async def delete_by_user(self, user_id: UUID) -> int:
        """Xóa hết tiến độ của một user (tự xóa tài khoản) — trả về
        số dòng đã xóa."""
        ...


class UserStudyStateRepository(EntityRepository[UserStudyState]):
    """Vị trí đang học + tùy chọn, đồng bộ theo tài khoản.

    Khóa chính tổ hợp (user_id, scope_key) — KHÔNG có cột id riêng.
    Không có dòng = trạng thái mới; reset LÀ xóa vật lý dòng.
    """

    async def lock_create(self, user_id: UUID) -> None:
        """Khóa tuần tự hóa tạo scope trạng thái mới của một user.

        Trần số scope/user đếm dòng rồi mới insert scope mới:
        không khóa thì hai lượt song song tạo hai scope khác nhau
        ở mốc trần-1 cùng qua (checkpoint mỗi scope tới 128k ký
        tự). Khóa theo user để lượt thua đếm lại sau khi người
        thắng commit; scope đã có cập nhật không qua khóa này.
        """
        ...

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

    async def list_by_current_word(
        self, word_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[UserStudyState]:
        """Mọi trạng thái học đang trỏ `current_word_id` tới từ này
        (mọi user, mọi phạm vi). Dùng khi xóa hẳn từ Kho (phương án (b),
        điểm lưu ý 2/4): gỡ vị trí đang học trước để FK không chặn
        lệnh xóa."""
        ...

    async def count_word_refs(
        self, word_id: UUID
    ) -> tuple[int, int]:
        """(số state current_word_id trỏ tới từ, số state checkpoint
        id trỏ tới từ) — đếm bằng query, không quét toàn bảng
        study_states khi xem ảnh hưởng xóa hẳn (audit đợt 7)."""
        ...

    async def upsert(self, state: UserStudyState) -> UserStudyState:
        """Ghi trạng thái học: có rồi thì cập nhật, chưa có thì thêm.
        Dùng cho checkpoint/vị trí đang học (ghi đè toàn bộ dòng)."""
        ...

    async def delete_by_user(self, user_id: UUID) -> int:
        """Xóa hết trạng thái học của một user (tự xóa tài khoản) —
        trả về số dòng đã xóa."""
        ...



class FeedbackRepository(EntityRepository[Feedback]):
    """Phản hồi của user gửi cho admin (bảng feedbacks, V4 10/12).

    KHÔNG có cột cờ: xóa feedback là xóa vật lý (theo §3.7).
    user_id NULL được — feedback còn lại khi tài khoản bị xóa vật lý
    (FK ON DELETE SET NULL). Mọi danh sách đều mới nhất trước.
    """

    async def lock_create(self, user_id: UUID) -> None:
        """Khóa tuần tự hóa tạo góp ý của một user trong transaction.

        Dedupe trùng hệt + trần 10/giờ đọc danh sách gần đây rồi
        mới insert: không khóa thì hai lượt song song cùng thấy
        bản chụp cũ và cùng qua. Khóa theo user để lượt thua đọc
        lại sau khi người thắng commit.
        """
        ...

    async def list_by_user(
        self, user_id: UUID, *, offset: int = 0, limit: int = 100
    ) -> list[Feedback]:
        """Feedback của một user, mới nhất trước."""
        ...

    async def list_by_status(
        self, status: str, *, offset: int = 0, limit: int = 100
    ) -> list[Feedback]:
        """Feedback theo trạng thái, mới nhất trước (hàng đợi admin)."""
        ...

    async def count_by_status(self, status: str) -> int:
        """Đếm feedback theo trạng thái (vd số 'new' chờ xử lý)."""
        ...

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
        """Danh sách admin: mới nhất trước, lọc tùy chọn theo
        status/type/user_id (bộ lọc nào None thì bỏ qua)."""
        ...


class GradeHistoryRepository(EntityRepository[GradeHistory]):
    """Lịch sử chấm append-only, lưu hết tới khi xóa tài khoản.

    Chống trùng theo (user_id, client_event_id); chỉ chủ tài
    khoản đọc lịch sử của mình qua list_by_user.
    """

    async def has_event(
        self, user_id: UUID, client_event_id: str
    ) -> bool:
        """Sự kiện chấm này đã ghi lịch sử chưa (retry/sync lại)."""
        ...

    async def add_if_absent(self, row: GradeHistory) -> bool:
        """Thêm dòng lịch sử; trùng client_event_id thì bỏ qua,
        trả False. Không commit (service commit cùng tiến độ)."""
        ...

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 100,
        word_id: UUID | None = None,
        custom_word_id: UUID | None = None,
    ) -> list[GradeHistory]:
        """Lịch sử của đúng một user, mới nhất trước."""
        ...

    async def delete_by_user(self, user_id: UUID) -> int:
        """Xóa hết lịch sử của một user (tự xóa tài khoản)."""
        ...

    async def latest_for_target(
        self, user_id: UUID, *, word_id: UUID | None = None,
        custom_word_id: UUID | None = None,
        for_update: bool = False, include_void: bool = False,
    ) -> GradeHistory | None:
        """Dong cham moi nhat cua dung dich (rollback)."""
        ...

    async def get_by_event(
        self, user_id: UUID, client_event_id: str
    ) -> GradeHistory | None:
        ...

    async def get_by_rollback_event(
        self, user_id: UUID, rollback_event_id: str
    ) -> GradeHistory | None:
        ...


__all__ = [
    "CustomWordRepository",
    "FeedbackRepository",
    "GradeHistoryRepository",
    "LearningProgressRepository",
    "RefreshTokenRepository",
    "UserConsentRepository",
    "UserRepository",
    "UserStudyStateRepository",
]
