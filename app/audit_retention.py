"""Thời hạn lưu audit theo nhóm — Chủ tịch chốt 14/12/2026.

Chỉ prune dòng nhật ký (``db_audit_log`` theo ``table_name`` của
bảng được audit, và ``admin_audit_log``), tuyệt đối không xóa dữ
liệu nghiệp vụ. Mốc tính là ``created_at`` của dòng audit (thời
điểm ghi nhật ký); 1 năm = 365 ngày, 2 năm = 730 ngày.

Nhóm (quyết định 07:20 14/12/2026):
- tiến độ/refresh: 90 ngày. Xếp cùng nhóm theo tính chất:
  ``ranking_events``/``ranking_league_members`` (tiến độ điểm,
  league theo tuần) và ``abuse_alerts`` (bản ghi gốc đã tự xóa
  quá 90 ngày, nhật ký của nó chứa băm IP nên không giữ lâu hơn).
- tài khoản/góp ý: 365 ngày (gồm ``custom_words`` — dữ liệu
  người dùng, theo packet audit-crud-database.md mục 6).
- Kho/nội dung: 730 ngày. ``admin_audit_log`` (nhật ký quản trị)
  cũng 730 ngày theo packet mục 6.

Bảng audit chưa phân loại (bảng mới gắn trigger sau này) KHÔNG bị
prune — hàm DB báo riêng ``unclassified_kept`` để đội phân loại
trước; regression khóa mọi bảng hiện tại đều đã phân loại.

Lịch chạy chưa được xác nhận: module/script mặc định dry-run,
chỉ xóa khi gọi tường minh ``dry_run=False`` (script cần thêm
biến xác nhận). Ngoại lệ điều tra/sự cố: truyền
``exclude_tables`` để giữ nguyên nhóm/bảng liên quan, hoặc không
chạy prune trong thời gian điều tra (legal hold thủ công).
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# group_name -> (retention_days, tables)
AUDIT_RETENTION_GROUPS: dict[str, tuple[int, tuple[str, ...]]] = {
    "progress_refresh_90d": (90, (
        "learning_progress",
        "grade_history",
        "user_study_state",
        "refresh_tokens",
        "ranking_events",
        "ranking_league_members",
        "abuse_alerts",
        # V41 Manager: phiên/máy tin cậy/TOTP là dữ liệu bảo mật
        # ngắn hạn, audit của chúng không giữ lâu hơn phiên.
        "user_totp_credentials",
        "totp_recovery_codes",
        "management_sessions",
        "trusted_devices",
    )),
    "account_feedback_365d": (365, (
        "users",
        "user_consents",
        "custom_words",
        "feedbacks",
        "manager_notifications",
        # V42: trạng thái đã đọc theo tài khoản.
        "announcement_reads",
    )),
    "content_730d": (730, (
        "courses",
        "lessons",
        "words",
        "word_occurrences",
        "grammar_points",
        "grammar_sources",
        "grammar_examples",
        "grammar_tags",
        "grammar_point_tags",
        "grammar_point_relations",
        "written_characters",
        "kanji",
        "grammar_foundations",
        "lesson_kanji",
        "word_kanji",
        "word_characters",
        "foundation_grammar_points",
        "chatbot_prompt_versions",
        # V41: nháp nội dung theo nhóm Kho/nội dung 2 năm.
        "content_drafts",
        "content_draft_items",
        # V42: thông báo sản phẩm theo nhóm Kho/nội dung.
        "announcements",
    )),
}

ADMIN_AUDIT_RETENTION_DAYS = 730

ALL_AUDITED_TABLES: frozenset[str] = frozenset(
    table
    for _days, tables in AUDIT_RETENTION_GROUPS.values()
    for table in tables
)


def retention_days_for(table_name: str) -> int | None:
    """Số ngày lưu audit của một bảng; None nếu chưa phân loại."""
    if table_name == "admin_audit_log":
        return ADMIN_AUDIT_RETENTION_DAYS
    for days, tables in AUDIT_RETENTION_GROUPS.values():
        if table_name in tables:
            return days
    return None


async def prune_audit(
    session: AsyncSession,
    *,
    dry_run: bool = True,
    exclude_tables: tuple[str, ...] = (),
    batch_size: int = 10_000,
) -> list[dict]:
    """Prune audit theo nhóm qua hàm DB V35 (mặc định dry-run).

    Trả về một dòng cho mỗi nhóm: ``group_name``,
    ``retention_days``, ``affected`` (số dòng sẽ xóa khi dry-run,
    số dòng đã xóa khi apply). Dòng ``unclassified_kept`` là số
    dòng audit của bảng chưa phân loại — luôn được giữ.
    Không commit: caller quyết định transaction.
    """
    rows = (await session.execute(
        text(
            "SELECT group_name, retention_days, affected "
            "FROM public.db_audit_prune_grouped("
            ":dry_run, :exclude_tables, :batch_size)"
        ),
        {
            "dry_run": dry_run,
            "exclude_tables": list(exclude_tables) or None,
            "batch_size": batch_size,
        },
    )).mappings().all()
    return [dict(row) for row in rows]
