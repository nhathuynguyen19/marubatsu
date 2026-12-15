"""V40 grade_history — lịch sử chấm lưu hết.

Chủ tịch quyết 15/12/2026: "Lưu hết lịch sử chấm, xóa khi xóa
tài khoản". Bảng append-only mỗi lần chấm một dòng gọn; không
prune 90 ngày (audit chi tiết của bảng này vẫn prune 90 ngày
như nhóm tiến độ). FK users CASCADE (xóa tài khoản xóa theo),
words/custom_words SET NULL + snapshot khi xóa cứng đích.
Trigger db_audit như mọi bảng nghiệp vụ; revoke role thừa.
Downgrade bỏ bảng (mất lịch sử đã ghi — chỉ dùng khi rollback
có sao lưu, packet deploy ghi rõ giữ bảng khi rollback code).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b40c1d2e3f4a"
down_revision = "a39b0c1d2e3f"
branch_labels = None
depends_on = None

# Khớp app/audit_retention.py sau V40 (regression khóa): audit
# của grade_history thuộc nhóm tiến độ 90 ngày; bản thân bảng
# grade_history không bị prune.
GROUPS = {
    "progress_refresh_90d": (90, (
        "learning_progress", "grade_history", "user_study_state",
        "refresh_tokens", "ranking_events",
        "ranking_league_members", "abuse_alerts",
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
        "chatbot_prompt_versions",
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


def _prune_sql() -> str:
    return f"""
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
    op.create_table(
        "grade_history",
        sa.Column(
            "id", postgresql.UUID(as_uuid=True), primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "word_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("words.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "custom_word_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("custom_words.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("written_form_snapshot", sa.String(50),
                  nullable=False),
        sa.Column("reading_snapshot", sa.String(50), nullable=False),
        sa.Column("grade", sa.String(10), nullable=False),
        sa.Column("mastery_before", sa.String(10), nullable=True),
        sa.Column("mastery_after", sa.String(10), nullable=False),
        sa.Column("difficulty_before", sa.Numeric(4, 2),
                  nullable=True),
        sa.Column("difficulty_after", sa.Numeric(4, 2),
                  nullable=True),
        sa.Column("stability_before", sa.Numeric(8, 2),
                  nullable=True),
        sa.Column("stability_after", sa.Numeric(8, 2), nullable=True),
        sa.Column("reps_before", sa.Integer(), nullable=True),
        sa.Column("reps_after", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("client_event_id", sa.String(100), nullable=True),
        sa.Column("graded_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "user_id", "client_event_id",
            name="uq_grade_history_user_event",
        ),
        sa.CheckConstraint(
            "grade IN ('again', 'hard', 'good')",
            name="ck_grade_history_grade",
        ),
        sa.CheckConstraint(
            "mastery_before IS NULL OR mastery_before IN "
            "('known', 'half', 'unknown', 'forgotten')",
            name="ck_grade_history_mastery_before",
        ),
        sa.CheckConstraint(
            "mastery_after IN "
            "('known', 'half', 'unknown', 'forgotten')",
            name="ck_grade_history_mastery_after",
        ),
        sa.CheckConstraint(
            "source IN ('study_card', 'lookup_mini_modal', 'sync')",
            name="ck_grade_history_source",
        ),
        sa.CheckConstraint(
            "NOT (word_id IS NOT NULL "
            "AND custom_word_id IS NOT NULL)",
            name="ck_grade_history_one_target",
        ),
    )
    op.create_index(
        "ix_grade_history_user_graded", "grade_history",
        ["user_id", "graded_at"],
    )
    op.create_index(
        "ix_grade_history_user_word_graded", "grade_history",
        ["user_id", "word_id", "graded_at"],
    )
    op.create_index(
        "ix_grade_history_user_custom_graded", "grade_history",
        ["user_id", "custom_word_id", "graded_at"],
    )
    # Audit mọi ghi như các bảng nghiệp vụ (V32).
    op.execute(
        "CREATE TRIGGER trg_db_audit_grade_history "
        "AFTER INSERT OR UPDATE OR DELETE ON public.grade_history "
        "FOR EACH ROW EXECUTE FUNCTION "
        "public.db_audit_trigger('id')"
    )
    # Phân loại audit grade_history vào nhóm tiến độ 90 ngày.
    op.execute(_prune_sql())
    op.execute(
        "REVOKE ALL ON FUNCTION "
        "public.db_audit_prune_grouped(boolean, text[], int) "
        "FROM PUBLIC"
    )
    # Thu hồi quyền thừa của role Supabase mặc định nếu tồn tại
    # (mẫu V38): chỉ backend qua DATABASE_URL mới đọc/ghi.
    op.execute(
        """
        DO $$
        DECLARE r text;
        BEGIN
            FOREACH r IN ARRAY ARRAY[
                'anon', 'authenticated', 'service_role',
                'feedback_reader'
            ] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles
                           WHERE rolname = r) THEN
                    EXECUTE format(
                        'REVOKE ALL ON public.grade_history '
                        'FROM %I', r);
                END IF;
            END LOOP;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS trg_db_audit_grade_history "
        "ON public.grade_history"
    )
    op.drop_index(
        "ix_grade_history_user_custom_graded",
        table_name="grade_history",
    )
    op.drop_index(
        "ix_grade_history_user_word_graded",
        table_name="grade_history",
    )
    op.drop_index(
        "ix_grade_history_user_graded", table_name="grade_history"
    )
    op.drop_table("grade_history")
