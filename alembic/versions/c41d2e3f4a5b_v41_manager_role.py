"""V41 role Manager — nháp duyệt, TOTP step-up, máy tin cậy.

Chủ tịch duyệt mock 12:59 15/12/2026 "code luôn": một role chính
user/manager/admin; Manager tạo nháp bốn loại nội dung, Admin
duyệt từng mục mới đăng; góp ý Manager không email, khách
anonymous phản hồi chỉ lưu nội bộ. Secret TOTP mã hóa, token
phiên/máy tin cậy/recovery chỉ hash. Trigger audit 7 bảng mới +
mở rộng che cột ciphertext (pending_ciphertext không khớp regex
V32). Rollback code giữ bảng/dữ liệu, không downgrade production.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c41d2e3f4a5b"
down_revision = "e43a0b1c2d3e"
branch_labels = None
depends_on = None

# Khớp app/audit_retention.py sau V41 (regression khóa): nháp
# nội dung 730 ngày, thông báo 365, TOTP/phiên/máy tin cậy 90.
GROUPS = {
    "progress_refresh_90d": (90, (
        "learning_progress", "grade_history", "user_study_state",
        "refresh_tokens", "ranking_events",
        "ranking_league_members", "abuse_alerts", "user_totp_credentials",
        "totp_recovery_codes", "management_sessions",
        "trusted_devices",
    )),
    "account_feedback_365d": (365, (
        "users", "user_consents", "custom_words", "feedbacks",
        "manager_notifications",
    )),
    "content_730d": (730, (
        "courses", "lessons", "words", "word_occurrences",
        "grammar_points", "grammar_sources", "grammar_examples",
        "grammar_tags", "grammar_point_tags",
        "grammar_point_relations", "written_characters", "kanji",
        "grammar_foundations", "lesson_kanji", "word_kanji",
        "word_characters", "foundation_grammar_points",
        "chatbot_prompt_versions", "content_drafts",
        "content_draft_items",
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


_NEW_TABLES = (
    "content_drafts", "content_draft_items",
    "user_totp_credentials", "totp_recovery_codes",
    "management_sessions", "trusted_devices",
    "manager_notifications",
)
_PK = {
    "content_drafts": "id", "content_draft_items": "id",
    "user_totp_credentials": "user_id",
    "totp_recovery_codes": "id", "management_sessions": "id",
    "trusted_devices": "id", "manager_notifications": "id",
}

_REDACT_SQL = r"""
CREATE OR REPLACE FUNCTION public.db_audit_redact(p jsonb)
RETURNS jsonb LANGUAGE plpgsql IMMUTABLE AS $fn$
DECLARE
    k text; v jsonb; out_j jsonb := '{}'::jsonb; s text;
BEGIN
    IF p IS NULL THEN RETURN NULL; END IF;
    FOR k, v IN SELECT * FROM jsonb_each(p) LOOP
        IF k ~* '(password|token|secret|hash|authorization|api[_-]?key|private|ciphertext)' THEN
            out_j := out_j || jsonb_build_object(k, '[redacted]');
        ELSIF k = 'email' AND jsonb_typeof(v) = 'string' THEN
            s := v #>> '{}';
            out_j := out_j || jsonb_build_object(k,
                left(split_part(s, '@', 1), 1) || '***@'
                || split_part(s, '@', 2));
        ELSIF jsonb_typeof(v) = 'string' AND length(v #>> '{}') > 2000 THEN
            out_j := out_j || jsonb_build_object(k, jsonb_build_object(
                '_truncated', true,
                'length', length(v #>> '{}'),
                'head', left(v #>> '{}', 500)));
        ELSIF jsonb_typeof(v) IN ('object', 'array')
              AND length(v::text) > 4000 THEN
            out_j := out_j || jsonb_build_object(k, jsonb_build_object(
                '_truncated', true, 'length', length(v::text)));
        ELSE
            out_j := out_j || jsonb_build_object(k, v);
        END IF;
    END LOOP;
    RETURN out_j;
END
$fn$;
"""


def _uuid_pk():
    return sa.Column(
        "id", postgresql.UUID(as_uuid=True), primary_key=True,
        server_default=sa.text("gen_random_uuid()"),
    )


def _ts(name, nullable=False):
    return sa.Column(
        name, sa.DateTime(timezone=True), nullable=nullable,
        server_default=sa.func.now() if not nullable else None,
    )


def upgrade() -> None:
    # Role Manager + optimistic locking chuyển role.
    op.execute(
        "ALTER TABLE public.users DROP CONSTRAINT ck_users_role"
    )
    op.execute(
        "ALTER TABLE public.users ADD CONSTRAINT ck_users_role "
        "CHECK (role IN ('user', 'manager', 'admin'))"
    )
    op.add_column(
        "users",
        sa.Column(
            "role_version", sa.Integer(), nullable=False,
            server_default=sa.text("1"),
        ),
    )
    # Góp ý: tác giả/visibility/mốc sửa-thu hồi phản hồi.
    op.add_column(
        "feedbacks",
        sa.Column(
            "reply_author_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "feedbacks", sa.Column("reply_visibility", sa.String(20))
    )
    op.add_column(
        "feedbacks",
        sa.Column("reply_updated_at", sa.DateTime(timezone=True)),
    )
    op.add_column(
        "feedbacks",
        sa.Column("reply_withdrawn_at", sa.DateTime(timezone=True)),
    )
    op.create_check_constraint(
        "ck_feedbacks_reply_visibility", "feedbacks",
        "reply_visibility IS NULL OR reply_visibility IN "
        "('internal', 'sender')",
    )

    op.create_table(
        "content_drafts", _uuid_pk(),
        sa.Column(
            "owner_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(200), nullable=False),
        _ts("created_at"), _ts("updated_at"),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "ix_content_drafts_owner_created", "content_drafts",
        ["owner_id", "created_at"],
    )
    op.create_index(
        "ix_content_drafts_created", "content_drafts", ["created_at"]
    )
    op.create_table(
        "content_draft_items", _uuid_pk(),
        sa.Column(
            "draft_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("content_drafts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(20), nullable=False),
        sa.Column("operation", sa.String(20), nullable=False),
        sa.Column("target_id", sa.String(64)),
        sa.Column(
            "payload", postgresql.JSONB(), nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "status", sa.String(30), nullable=False,
            server_default=sa.text("'draft'"),
        ),
        sa.Column("base_hash", sa.String(64)),
        sa.Column("base_snapshot", postgresql.JSONB()),
        sa.Column(
            "depends_on_item_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "content_draft_items.id", ondelete="SET NULL"
            ),
        ),
        sa.Column("review_reason", sa.Text()),
        sa.Column(
            "reviewed_by_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("applied_target_id", sa.String(64)),
        sa.Column(
            "version", sa.Integer(), nullable=False,
            server_default=sa.text("1"),
        ),
        _ts("created_at"), _ts("updated_at"),
        sa.CheckConstraint(
            "content_type IN "
            "('vocabulary','grammar','foundation','kanji')",
            name="ck_draft_items_content_type",
        ),
        sa.CheckConstraint(
            "operation IN "
            "('create','update','soft_delete','restore')",
            name="ck_draft_items_operation",
        ),
        sa.CheckConstraint(
            "status IN ('draft','pending_review',"
            "'changes_requested','approved_applied','rejected',"
            "'cancelled','expired','conflict')",
            name="ck_draft_items_status",
        ),
    )
    op.create_index(
        "ix_draft_items_draft_status", "content_draft_items",
        ["draft_id", "status"],
    )
    op.create_index(
        "ix_draft_items_target", "content_draft_items",
        ["content_type", "target_id", "status"],
    )
    op.create_table(
        "user_totp_credentials",
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("secret_ciphertext", sa.Text()),
        sa.Column("pending_ciphertext", sa.Text()),
        sa.Column("pending_expires_at", sa.DateTime(timezone=True)),
        sa.Column("enabled_at", sa.DateTime(timezone=True)),
        sa.Column("last_used_step", sa.BigInteger()),
        sa.Column(
            "failed_attempts", sa.Integer(), nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        _ts("created_at"), _ts("updated_at"),
    )
    op.create_table(
        "totp_recovery_codes", _uuid_pk(),
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code_hash", sa.String(64), unique=True,
                  nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        _ts("created_at"),
    )
    op.create_index(
        "ix_totp_recovery_user", "totp_recovery_codes", ["user_id"]
    )
    op.create_table(
        "management_sessions", _uuid_pk(),
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), unique=True,
                  nullable=False),
        sa.Column("role_snapshot", sa.String(10), nullable=False),
        sa.Column("last_step_up_at", sa.DateTime(timezone=True)),
        sa.Column(
            "via_trusted_device", sa.Boolean(), nullable=False,
            server_default=sa.false(),
        ),
        _ts("created_at"), _ts("last_activity_at"),
        sa.Column(
            "absolute_expires_at", sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "ix_mgmt_sessions_user", "management_sessions", ["user_id"]
    )
    op.create_table(
        "trusted_devices", _uuid_pk(),
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), unique=True,
                  nullable=False),
        sa.Column("previous_token_hash", sa.String(64)),
        sa.Column(
            "previous_valid_until", sa.DateTime(timezone=True)
        ),
        sa.Column("device_label", sa.String(100)),
        sa.Column("role_at_grant", sa.String(10), nullable=False),
        _ts("created_at"),
        sa.Column("last_used_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("revoke_reason", sa.String(100)),
    )
    op.create_index(
        "ix_trusted_devices_user", "trusted_devices", ["user_id"]
    )
    op.create_table(
        "manager_notifications", _uuid_pk(),
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(60), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text()),
        sa.Column("target_type", sa.String(50)),
        sa.Column("target_id", sa.String(64)),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        _ts("created_at"),
    )
    op.create_index(
        "ix_manager_notifications_user_created",
        "manager_notifications", ["user_id", "created_at"],
    )

    # Che ciphertext trong db_audit_log + trigger 7 bảng mới.
    op.execute(_REDACT_SQL)
    for table in _NEW_TABLES:
        op.execute(
            f"CREATE TRIGGER trg_db_audit_{table} "
            f"AFTER INSERT OR UPDATE OR DELETE ON public.{table} "
            f"FOR EACH ROW EXECUTE FUNCTION "
            f"public.db_audit_trigger('{_PK[table]}')"
        )
    op.execute(_prune_sql())
    op.execute(
        "REVOKE ALL ON FUNCTION "
        "public.db_audit_prune_grouped(boolean, text[], int) "
        "FROM PUBLIC"
    )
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
        """
    )

def downgrade() -> None:
    # Chỉ dùng khi chưa có user role=manager (guard dữ liệu);
    # rollback production giữ bảng, không downgrade.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM public.users
                       WHERE role = 'manager') THEN
                RAISE EXCEPTION
                    'con user manager, khong downgrade V41';
            END IF;
        END $$;
        """
    )
    for table in reversed(_NEW_TABLES):
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_db_audit_{table} "
            f"ON public.{table}"
        )
        op.drop_table(table)
    op.drop_constraint(
        "ck_feedbacks_reply_visibility", "feedbacks",
        type_="check",
    )
    for column in (
        "reply_withdrawn_at", "reply_updated_at",
        "reply_visibility", "reply_author_id",
    ):
        op.drop_column("feedbacks", column)
    op.drop_column("users", "role_version")
    op.execute(
        "ALTER TABLE public.users DROP CONSTRAINT ck_users_role"
    )
    op.execute(
        "ALTER TABLE public.users ADD CONSTRAINT ck_users_role "
        "CHECK (role IN ('user', 'admin'))"
    )
