"""Tombstone RAM cho từ Kho bị xóa hẳn (Q3, anh duyệt 11/12 00:34:52).

Lỗ hổng đã biết (đợt audit `edited_at`, PR #13): xóa hẳn từ Kho không
để lại tín hiệu delta — version nhóm words không nhích (không còn dòng
để đóng dấu), delta không có id trong `words` lẫn `deleted_word_ids`
→ client không biết từ đã mất (chỉ `count` giảm). Q3 làm cả 2 cách:
(a) client đối chiếu `count` trong `versions` rồi tải lại full khi
lệch (phía frontend — `count` đã đúng sẵn ở backend, xem
`catalog_versions.py`); (b) tombstone RAM ở đây: khi xóa hẳn 1 từ,
giữ lại id + thời điểm xóa trong RAM để delta trả id đó trong
`deleted_word_ids` như xóa mềm.

Giới hạn (ghi rõ, không giấu): tập này chỉ sống trong RAM tiến
trình — sau restart/deploy lại, tập trống; client nào có `last_sync`
cũ hơn thời điểm xóa sẽ không thấy id trong delta nữa. Hướng (a)
đối chiếu `count` là lưới cuối cho trường hợp đó. Vì vậy tombstone
RAM KHÔNG thay thế hướng (a) — làm cả hai.

Vì Uvicorn chạy 1 worker + Koyeb chạy 1 instance (đã chốt cho
rate-limit in-memory), tập ở mức module là toàn cục — đủ cho Q3
này. KHÔNG dùng Redis, KHÔNG dùng bảng tombstone trong DB (hướng
(c) đã không được chọn).
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

# id từ Kho đã xóa hẳn -> thời điểm xóa (UTC). Chỉ sống trong RAM.
_HARD_DELETED: dict[UUID, datetime] = {}


def record_hard_deleted(
    word_id: UUID, deleted_at: datetime | None = None
) -> None:
    """Ghi id từ Kho vừa xóa hẳn + thời điểm xóa.

    Chỉ gọi SAU KHI DB xóa thành công (xem `_hard_delete_word_rows`
    trong `words.py`) — không ghi khi xóa lỗi.
    """
    _HARD_DELETED[word_id] = deleted_at or datetime.now(timezone.utc)


def hard_deleted_since(since: datetime) -> list[UUID]:
    """Id từ Kho bị xóa hẳn tại/thời điểm `since` trở đi.

    Dùng `>=` như `_word_changed` cho xóa mềm (không bỏ sót lần xóa
    trùng đúng mốc) — delta trả các id này trong `deleted_word_ids`.
    """
    return [
        word_id
        for word_id, deleted_at in _HARD_DELETED.items()
        if deleted_at >= since
    ]


def clear_hard_deleted() -> None:
    """Xóa sạch tập tombstone — CHỈ dùng cho test (conftest reset
    trước/sau mỗi test để tombstone test này không rò sang test khác)
    và khi cần reset tiến trình. Không gọi trong code chạy thật."""
    _HARD_DELETED.clear()
