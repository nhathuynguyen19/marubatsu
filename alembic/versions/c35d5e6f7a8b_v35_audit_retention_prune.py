"""V35 prune audit theo nhóm thời hạn lưu (Chủ tịch chốt 14/12/2026).

Tiến độ/refresh 90 ngày, tài khoản/góp ý 365 ngày, Kho/nội dung
730 ngày, admin_audit_log 730 ngày (chi tiết phân loại + lý do
ranking/abuse/custom_words: app/audit_retention.py — regression
khóa hai nơi khớp nhau và phủ mọi bảng nghiệp vụ).

Hàm public.db_audit_prune_grouped(p_dry_run, p_exclude_tables,
p_batch_size):
- mặc định dry-run (chỉ đếm, không xóa);
- chỉ xóa dòng db_audit_log/admin_audit_log quá hạn theo
  created_at của dòng nhật ký, xóa theo lô để tránh khóa dài;
- bảng audit chưa phân loại không bao giờ bị xóa, báo riêng
  group 'unclassified_kept';
- p_exclude_tables = legal hold khi điều tra/sự cố;
- REVOKE khỏi PUBLIC như db_audit_prune V32 (chỉ chủ DB chạy).
Migration không đặt lịch chạy; lịch prune chờ Thư ký xác nhận.
Downgrade chỉ gỡ hàm, không đụng dữ liệu nhật ký.
"""

from alembic import op

revision = "c35d5e6f7a8b"
down_revision = "b34c5d6e7f8a"
branch_labels = None
depends_on = None

# Khớp app/audit_retention.py (regression khóa bằng nhau).
GROUPS = {
    "progress_refresh_90d": (90, (
        "learning_progress", "user_study_state", "refresh_tokens",
        "ranking_events", "ranking_league_members", "abuse_alerts",
    )),
    "account_feedback_365d": (365, (
        "users", "user_consents", "custom_words", "feedbacks",
    )),
    "content_730d": (730, (
        "courses", "lessons", "words", "word_occurrences",
        "grammar_points", "grammar_sources", "grammar_examples",
        "grammar_tags", "grammar_point_tags",
        "grammar_point_relations", "written_characters", "kanji",
        "grammar_foundations", "lesson_kanji", "word_kanji",
        "word_characters", "foundation_grammar_points",
    )),
}
ADMIN_AUDIT_RETENTION_DAYS = 730


def _values_sql() -> str:
    rows = []
    for name, (days, tables) in GROUPS.items():
        arr = ", ".join(f"'{t}'" for t in tables)
        rows.append(f"('{name}', {days}, ARRAY[{arr}])")
    return ",\n            ".join(rows)


def _all_tables_sql() -> str:
    tables = [t for _d, ts in GROUPS.values() for t in ts]
    return ", ".join(f"'{t}'" for t in tables)


_FUNCTION_SQL = f"""
CREATE OR REPLACE FUNCTION public.db_audit_prune_grouped(
    p_dry_run boolean DEFAULT true,
    p_exclude_tables text[] DEFAULT NULL,
    p_batch_size int DEFAULT 10000)
RETURNS TABLE(group_name text, retention_days int, affected bigint)
LANGUAGE plpgsql AS $fn$
DECLARE
    g record;
    n bigint;
    total bigint;
BEGIN
    IF p_dry_run IS NULL THEN
        RAISE EXCEPTION 'p_dry_run khong duoc NULL';
    END IF;
    IF p_batch_size IS NULL OR p_batch_size < 1
       OR p_batch_size > 100000 THEN
        RAISE EXCEPTION 'p_batch_size phai trong 1..100000';
    END IF;
    IF NOT p_dry_run THEN
        PERFORM set_config('app.audit_maintenance', 'on', true);
    END IF;

    FOR g IN
        SELECT * FROM (VALUES
            {_values_sql()}
        ) AS v(name, days, tables)
    LOOP
        IF p_dry_run THEN
            SELECT count(*) INTO total
            FROM public.db_audit_log
            WHERE table_name = ANY (g.tables)
              AND (p_exclude_tables IS NULL
                   OR NOT (table_name = ANY (p_exclude_tables)))
              AND created_at < now() - make_interval(days => g.days);
        ELSE
            total := 0;
            LOOP
                DELETE FROM public.db_audit_log
                WHERE seq IN (
                    SELECT seq FROM public.db_audit_log
                    WHERE table_name = ANY (g.tables)
                      AND (p_exclude_tables IS NULL
                           OR NOT (table_name
                                   = ANY (p_exclude_tables)))
                      AND created_at
                          < now() - make_interval(days => g.days)
                    ORDER BY seq
                    LIMIT p_batch_size
                );
                GET DIAGNOSTICS n = ROW_COUNT;
                total := total + n;
                EXIT WHEN n < p_batch_size;
            END LOOP;
        END IF;
        group_name := g.name;
        retention_days := g.days;
        affected := total;
        RETURN NEXT;
    END LOOP;

    -- admin_audit_log: nhật ký quản trị, 730 ngày.
    IF p_exclude_tables IS NOT NULL
       AND 'admin_audit_log' = ANY (p_exclude_tables) THEN
        total := 0;
    ELSIF p_dry_run THEN
        SELECT count(*) INTO total
        FROM public.admin_audit_log
        WHERE created_at
            < now() - make_interval(
                days => {ADMIN_AUDIT_RETENTION_DAYS});
    ELSE
        total := 0;
        LOOP
            DELETE FROM public.admin_audit_log
            WHERE id IN (
                SELECT id FROM public.admin_audit_log
                WHERE created_at
                    < now() - make_interval(
                        days => {ADMIN_AUDIT_RETENTION_DAYS})
                ORDER BY created_at
                LIMIT p_batch_size
            );
            GET DIAGNOSTICS n = ROW_COUNT;
            total := total + n;
            EXIT WHEN n < p_batch_size;
        END LOOP;
    END IF;
    group_name := 'admin_audit_730d';
    retention_days := {ADMIN_AUDIT_RETENTION_DAYS};
    affected := total;
    RETURN NEXT;

    -- Bảng chưa phân loại: không bao giờ xóa, chỉ báo số dòng giữ.
    SELECT count(*) INTO total
    FROM public.db_audit_log
    WHERE NOT (table_name = ANY (ARRAY[{_all_tables_sql()}]));
    group_name := 'unclassified_kept';
    retention_days := 0;
    affected := total;
    RETURN NEXT;
END
$fn$;
"""


def upgrade() -> None:
    op.execute(_FUNCTION_SQL)
    op.execute(
        "REVOKE ALL ON FUNCTION "
        "public.db_audit_prune_grouped(boolean, text[], int) "
        "FROM PUBLIC"
    )


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS "
        "public.db_audit_prune_grouped(boolean, text[], int)"
    )
