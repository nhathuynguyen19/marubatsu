"""V42 chuông thông báo — announcements + announcement_reads.

Chủ tịch code ngay 21:07 15/12/2026: Manager chỉ soạn nháp, Admin
duyệt đăng/đăng thẳng, nháp deploy idempotent deploy_ref, khách
đã đọc localStorage, đăng nhập DB. RLS bật + revoke anon/
authenticated/service_role/feedback_reader (không đọc trực tiếp),
trigger db-audit V32 hai bảng, retention announcements 730 ngày,
announcement_reads 365 ngày. Rollback code giữ bảng/dữ liệu/audit,
không downgrade production.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d42e3f4a5b6c"
down_revision = "c41d2e3f4a5b"
branch_labels = None
depends_on = None

GROUPS = {'progress_refresh_90d': (90, ('learning_progress', 'grade_history', 'user_study_state', 'refresh_tokens', 'ranking_events', 'ranking_league_members', 'abuse_alerts', 'user_totp_credentials', 'totp_recovery_codes', 'management_sessions', 'trusted_devices')), 'account_feedback_365d': (365, ('users', 'user_consents', 'custom_words', 'feedbacks', 'manager_notifications', 'announcement_reads')), 'content_730d': (730, ('courses', 'lessons', 'words', 'word_occurrences', 'grammar_points', 'grammar_sources', 'grammar_examples', 'grammar_tags', 'grammar_point_tags', 'grammar_point_relations', 'written_characters', 'kanji', 'grammar_foundations', 'lesson_kanji', 'word_kanji', 'word_characters', 'foundation_grammar_points', 'chatbot_prompt_versions', 'content_drafts', 'content_draft_items', 'announcements'))}
ADMIN_AUDIT_RETENTION_DAYS = 730
_NEW_TABLES = ("announcements", "announcement_reads")
_PK = {"announcements": "id", "announcement_reads": "announcement_id"}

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


def _ts(name, nullable=False):
    return sa.Column(
        name, sa.DateTime(timezone=True), nullable=nullable,
        server_default=sa.func.now() if not nullable else None)


def upgrade() -> None:
    op.create_table(
        "announcements",
        sa.Column("id", postgresql.UUID(as_uuid=True),
                  primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("summary", sa.String(280)),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("version_label", sa.String(60)),
        sa.Column("cta_path", sa.String(300)),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default=sa.text("'draft'")),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default=sa.text("'manual'")),
        sa.Column("deploy_ref", sa.String(120)),
        sa.Column("created_by", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("published_by", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("hidden_at", sa.DateTime(timezone=True)),
        sa.Column("discarded_at", sa.DateTime(timezone=True)),
        sa.Column("revision", sa.Integer(), nullable=False,
                  server_default=sa.text("1")),
        _ts("created_at"), _ts("updated_at"),
        sa.CheckConstraint(
            "category IN ('feature','fix','version')",
            name="ck_announcements_category"),
        sa.CheckConstraint(
            "status IN ('draft','published','hidden','discarded')",
            name="ck_announcements_status"),
        sa.CheckConstraint(
            "source IN ('manual','deploy')",
            name="ck_announcements_source"),
    )
    op.create_index("ix_announcements_status_published",
                    "announcements", ["status", "published_at"])
    op.create_index("ix_announcements_created", "announcements",
                    ["created_at"])
    op.execute(
        "CREATE UNIQUE INDEX uq_announcements_deploy_ref "
        "ON public.announcements (deploy_ref) "
        "WHERE deploy_ref IS NOT NULL")
    op.create_table(
        "announcement_reads",
        sa.Column("user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("announcement_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("announcements.id",
                                ondelete="CASCADE"),
                  primary_key=True),
        _ts("read_at"),
    )
    op.create_index("ix_announcement_reads_announcement",
                    "announcement_reads", ["announcement_id"])
    for table in _NEW_TABLES:
        op.execute(
            f"ALTER TABLE public.{table} "
            "ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE TRIGGER trg_db_audit_{table} "
            f"AFTER INSERT OR UPDATE OR DELETE ON public.{table} "
            f"FOR EACH ROW EXECUTE FUNCTION "
            f"public.db_audit_trigger('{_PK[table]}')")
    op.execute(_prune_sql())
    op.execute(
        "REVOKE ALL ON FUNCTION "
        "public.db_audit_prune_grouped(boolean, text[], int) "
        "FROM PUBLIC")
    revoke_tables = ", ".join(f"public.{t}" for t in _NEW_TABLES)
    op.execute(
        f"""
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
                        'REVOKE ALL ON {revoke_tables} FROM %I', r);
                END IF;
            END LOOP;
        END $$;
        """)


def downgrade() -> None:
    # Rollback production giữ bảng/dữ liệu/audit, không downgrade;
    # downgrade chỉ cho môi trường chưa có thông báo thật.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM public.announcements) THEN
                RAISE EXCEPTION
                    'con announcements, khong downgrade V42';
            END IF;
        END $$;
        """)
    for table in reversed(_NEW_TABLES):
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_db_audit_{table} "
            f"ON public.{table}")
        op.drop_table(table)
