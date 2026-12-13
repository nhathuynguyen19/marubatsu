"""V32 db_audit_log — audit mọi ghi database bằng trigger Postgres.

Chủ tịch hỏi 13/12/2026: làm thế nào để mọi thao tác CRUD trên DB
đều được log lại (sau vụ 7 từ xóa mềm không rõ người xóa vì
admin_audit_log V30 chỉ phủ foundation/grammar/user/feedback ở
tầng app, không phủ words và không bắt SQL trực tiếp).

Thiết kế: bảng db_audit_log + trigger AFTER INSERT/UPDATE/DELETE
trên 24/25 bảng nghiệp vụ (trừ admin_audit_log để tránh đệ quy;
bảng mới db_audit_log không tự trigger). Ghi cùng transaction:
rollback không để audit mồ côi. Actor/source/request_id/IP/UA lấy
từ transaction-local setting app.audit_* do app/script đặt
(app.audit_context); SQL tay không đặt context vẫn có log với
source='database/unknown' + db_user + txid do Postgres ghi.

Che secret ở trigger: khóa chứa password/token/secret/hash/
authorization/api_key/private -> '[redacted]' (đổi mật khẩu vẫn
thấy diff changed=true, không thấy giá trị); email che một phần;
chuỗi >2000 ký tự cắt ngắn kèm độ dài gốc. Bảng ghi nhiều
(learning_progress, user_study_state, refresh_tokens, users) khi
UPDATE chỉ lưu diff, không lưu before/after đầy đủ để đỡ phình.
Update không đổi gì (OLD=NEW) không ghi log.

Chống sửa/xóa audit: guard trigger chặn UPDATE/DELETE/TRUNCATE
trên db_audit_log và admin_audit_log, trừ phiên bảo trì retention
đặt app.audit_maintenance='on' (hàm db_audit_prune, đã REVOKE
khỏi PUBLIC). Ngoại lệ admin_audit_log: FK actor_id SET NULL khi
xóa user vẫn chạy (chỉ actor_id -> NULL, cột khác nguyên vẹn).
REVOKE ALL khỏi anon/authenticated/service_role/feedback_reader
nếu role tồn tại (Supabase); admin đọc qua API require_admin.

Không backfill lịch sử cũ (không bịa actor cho thay đổi trước
V32). Downgrade xóa bảng audit — chỉ dùng ở dev, production
rollback giữ schema (gỡ trigger nếu cần, giữ dữ liệu log).
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "f32a4b5c6d7e"
down_revision = "e31a2b3c4d5e"
branch_labels = None
depends_on = None

# Bảng gắn trigger -> cột khóa chính (truyền làm TG_ARGV).
# Phân loại: Kho/nội dung, tài khoản, tiến độ (ghi nhiều),
# feedback, hệ thống (refresh_tokens, đã che token_hash).
AUDIT_TABLES = {
    # Kho / nội dung học
    "courses": ("id",),
    "lessons": ("id",),
    "words": ("id",),
    "word_occurrences": ("id",),
    "grammar_points": ("id",),
    "grammar_sources": ("id",),
    "grammar_examples": ("id",),
    "grammar_tags": ("id",),
    "grammar_point_tags": ("grammar_point_id", "grammar_tag_id"),
    "grammar_point_relations": ("grammar_point_id", "related_point_id"),
    "written_characters": ("id",),
    "kanji": ("id",),
    "grammar_foundations": ("id",),
    "lesson_kanji": ("lesson_id", "kanji_id"),
    "word_kanji": ("word_id", "kanji_id"),
    "word_characters": ("word_id", "character_id", "position_in_word"),
    "foundation_grammar_points": ("foundation_id", "grammar_point_id"),
    # Tài khoản / dữ liệu người dùng
    "users": ("id",),
    "user_consents": ("id",),
    "custom_words": ("id",),
    "feedbacks": ("id",),
    # Tiến độ (ghi nhiều — UPDATE chỉ lưu diff)
    "learning_progress": ("id",),
    "user_study_state": ("user_id", "scope_key"),
    # Hệ thống nhạy cảm (token_hash luôn che)
    "refresh_tokens": ("id",),
}

_FUNCTIONS_SQL = [
    r"""CREATE OR REPLACE FUNCTION public.db_audit_redact(p jsonb)
RETURNS jsonb LANGUAGE plpgsql IMMUTABLE AS $fn$
DECLARE
    k text; v jsonb; out_j jsonb := '{}'::jsonb; s text;
BEGIN
    IF p IS NULL THEN RETURN NULL; END IF;
    FOR k, v IN SELECT * FROM jsonb_each(p) LOOP
        IF k ~* '(password|token|secret|hash|authorization|api[_-]?key|private)' THEN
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
$fn$;""",
    r"""CREATE OR REPLACE FUNCTION public.db_audit_diff(old_j jsonb, new_j jsonb)
RETURNS jsonb LANGUAGE plpgsql IMMUTABLE AS $fn$
DECLARE
    k text; out_j jsonb := '{}'::jsonb; ov jsonb; nv jsonb;
BEGIN
    FOR k IN
        SELECT jsonb_object_keys(coalesce(old_j, '{}'::jsonb))
        UNION
        SELECT jsonb_object_keys(coalesce(new_j, '{}'::jsonb))
    LOOP
        ov := old_j -> k;
        nv := new_j -> k;
        IF ov IS DISTINCT FROM nv THEN
            out_j := out_j || jsonb_build_object(k, jsonb_build_object(
                'old', public.db_audit_redact(
                    jsonb_build_object(k, ov)) -> k,
                'new', public.db_audit_redact(
                    jsonb_build_object(k, nv)) -> k,
                'changed', true));
        END IF;
    END LOOP;
    RETURN out_j;
END
$fn$;""",
    r"""CREATE OR REPLACE FUNCTION public.db_audit_trigger()
RETURNS trigger LANGUAGE plpgsql AS $fn$
DECLARE
    old_j jsonb; new_j jsonb; d jsonb;
    pk_j jsonb := '{}'::jsonb; pk_t text := '';
    i int; col text; kind text; actor uuid; src text;
    diff_only boolean;
BEGIN
    old_j := CASE WHEN TG_OP IN ('UPDATE', 'DELETE')
                  THEN to_jsonb(OLD) END;
    new_j := CASE WHEN TG_OP IN ('INSERT', 'UPDATE')
                  THEN to_jsonb(NEW) END;
    -- Update không đổi gì: không ghi log (đỡ nhiễu/phình).
    IF TG_OP = 'UPDATE' AND old_j = new_j THEN
        RETURN NEW;
    END IF;
    kind := lower(TG_OP);
    IF TG_OP = 'UPDATE' AND old_j ? 'is_deleted' THEN
        IF (old_j ->> 'is_deleted') = 'false'
           AND (new_j ->> 'is_deleted') = 'true' THEN
            kind := 'soft_delete';
        ELSIF (old_j ->> 'is_deleted') = 'true'
              AND (new_j ->> 'is_deleted') = 'false' THEN
            kind := 'restore';
        END IF;
    END IF;
    FOR i IN 0 .. TG_NARGS - 1 LOOP
        col := TG_ARGV[i];
        pk_j := pk_j || jsonb_build_object(
            col, coalesce(new_j, old_j) -> col);
        pk_t := pk_t || CASE WHEN i > 0 THEN '|' ELSE '' END
                || coalesce(coalesce(new_j, old_j) ->> col, '');
    END LOOP;
    BEGIN
        actor := nullif(
            current_setting('app.audit_actor_id', true), '')::uuid;
    EXCEPTION WHEN others THEN
        actor := NULL;
    END;
    src := coalesce(
        nullif(current_setting('app.audit_source', true), ''),
        'database/unknown');
    d := CASE WHEN TG_OP = 'UPDATE'
              THEN public.db_audit_diff(old_j, new_j) END;
    -- Bảng ghi nhiều: UPDATE chỉ lưu diff.
    diff_only := TG_OP = 'UPDATE' AND TG_TABLE_NAME IN (
        'learning_progress', 'user_study_state',
        'refresh_tokens', 'users');
    INSERT INTO public.db_audit_log (
        action, change_kind, schema_name, table_name,
        row_pk, row_pk_json, actor_id, actor_role, source,
        request_id, reason, ip, user_agent, db_user, txid,
        before, after, diff, changed_columns
    ) VALUES (
        TG_OP, kind, TG_TABLE_SCHEMA, TG_TABLE_NAME,
        nullif(pk_t, ''), pk_j, actor,
        nullif(current_setting('app.audit_actor_role', true), ''),
        left(src, 100),
        nullif(current_setting('app.audit_request_id', true), ''),
        left(nullif(current_setting('app.audit_reason', true), ''), 500),
        nullif(current_setting('app.audit_ip', true), ''),
        left(nullif(
            current_setting('app.audit_user_agent', true), ''), 300),
        session_user, txid_current(),
        CASE WHEN diff_only THEN NULL
             ELSE public.db_audit_redact(old_j) END,
        CASE WHEN diff_only THEN NULL
             ELSE public.db_audit_redact(new_j) END,
        d,
        CASE WHEN d IS NULL THEN NULL ELSE (
            SELECT string_agg(key, ',' ORDER BY key)
            FROM jsonb_object_keys(d) AS key) END
    );
    RETURN coalesce(NEW, OLD);
END
$fn$;""",
    r"""CREATE OR REPLACE FUNCTION public.db_audit_guard()
RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    IF coalesce(current_setting('app.audit_maintenance', true), '')
       = 'on' THEN
        RETURN coalesce(NEW, OLD);
    END IF;
    -- Ngoại lệ: xóa user -> FK admin_audit_log.actor_id SET NULL.
    IF TG_TABLE_NAME = 'admin_audit_log' AND TG_OP = 'UPDATE'
       AND NEW.actor_id IS NULL
       AND (to_jsonb(OLD) - 'actor_id')
           = (to_jsonb(NEW) - 'actor_id') THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'audit log is append-only (%)', TG_TABLE_NAME
        USING ERRCODE = '42501';
END
$fn$;""",
    r"""CREATE OR REPLACE FUNCTION public.db_audit_guard_truncate()
RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    IF coalesce(current_setting('app.audit_maintenance', true), '')
       = 'on' THEN
        RETURN NULL;
    END IF;
    RAISE EXCEPTION 'audit log is append-only (%)', TG_TABLE_NAME
        USING ERRCODE = '42501';
END
$fn$;

-- Retention: chỉ chủ DB chạy (REVOKE khỏi PUBLIC ở dưới), sàn
-- 30 ngày để tránh xóa nhầm lịch sử ngắn. Lịch chạy/retention
-- từng nhóm do Chủ tịch chốt riêng, migration không tự đặt lịch.""",
    r"""CREATE OR REPLACE FUNCTION public.db_audit_prune(
    p_days int, p_tables text[] DEFAULT NULL)
RETURNS bigint LANGUAGE plpgsql AS $fn$
DECLARE n bigint;
BEGIN
    IF p_days IS NULL OR p_days < 30 THEN
        RAISE EXCEPTION 'retention toi thieu 30 ngay';
    END IF;
    PERFORM set_config('app.audit_maintenance', 'on', true);
    DELETE FROM public.db_audit_log
    WHERE created_at < now() - make_interval(days => p_days)
      AND (p_tables IS NULL OR table_name = ANY (p_tables));
    GET DIAGNOSTICS n = ROW_COUNT;
    RETURN n;
END
$fn$;""",
    r"""REVOKE ALL ON FUNCTION public.db_audit_prune(int, text[]) FROM PUBLIC;""",
]


def upgrade() -> None:
    op.create_table(
        "db_audit_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("seq", sa.BigInteger, sa.Identity(always=True),
                  nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("action", sa.String(10), nullable=False),
        sa.Column("change_kind", sa.String(20), nullable=False),
        sa.Column("schema_name", sa.String(63), nullable=False,
                  server_default="public"),
        sa.Column("table_name", sa.String(63), nullable=False),
        sa.Column("row_pk", sa.String(512), nullable=True),
        sa.Column("row_pk_json", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.String(100), nullable=True),
        sa.Column("source", sa.String(100), nullable=False,
                  server_default="database/unknown"),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("ip", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(300), nullable=True),
        sa.Column("db_user", sa.String(63), nullable=True),
        sa.Column("txid", sa.BigInteger, nullable=True),
        sa.Column("before", postgresql.JSONB, nullable=True),
        sa.Column("after", postgresql.JSONB, nullable=True),
        sa.Column("diff", postgresql.JSONB, nullable=True),
        sa.Column("changed_columns", sa.Text, nullable=True),
    )
    op.create_index("ix_db_audit_created_at", "db_audit_log", ["created_at"])
    op.create_index("ix_db_audit_table_pk", "db_audit_log",
                    ["table_name", "row_pk", "created_at"])
    op.create_index("ix_db_audit_actor", "db_audit_log",
                    ["actor_id", "created_at"])
    op.create_index("ix_db_audit_request", "db_audit_log", ["request_id"])

    for _sql in _FUNCTIONS_SQL:
        op.execute(_sql)

    for table, pk_cols in AUDIT_TABLES.items():
        args = ", ".join(f"'{c}'" for c in pk_cols)
        op.execute(
            f'CREATE TRIGGER trg_db_audit_{table} '
            f'AFTER INSERT OR UPDATE OR DELETE ON public."{table}" '
            f"FOR EACH ROW EXECUTE FUNCTION public.db_audit_trigger({args})"
        )

    for table in ("db_audit_log", "admin_audit_log"):
        op.execute(
            f"CREATE TRIGGER trg_{table}_guard "
            f'BEFORE UPDATE OR DELETE ON public."{table}" '
            "FOR EACH ROW EXECUTE FUNCTION public.db_audit_guard()"
        )
        op.execute(
            f"CREATE TRIGGER trg_{table}_guard_truncate "
            f'BEFORE TRUNCATE ON public."{table}" '
            "FOR EACH STATEMENT "
            "EXECUTE FUNCTION public.db_audit_guard_truncate()"
        )

    # Role Supabase/PostgREST không được đọc/sửa audit qua API dữ
    # liệu; admin đọc qua backend require_admin. Role không tồn
    # tại (DB local/test) thì bỏ qua.
    op.execute(
        """
        DO $do$
        DECLARE r text;
        BEGIN
            FOREACH r IN ARRAY ARRAY[
                'anon', 'authenticated', 'service_role',
                'feedback_reader'
            ] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                    EXECUTE format(
                        'REVOKE ALL ON public.db_audit_log, '
                        'public.admin_audit_log FROM %I', r);
                END IF;
            END LOOP;
        END
        $do$;
        """
    )


def downgrade() -> None:
    # CHỈ dev: production rollback giữ schema + dữ liệu log, chỉ gỡ
    # trigger nếu Chủ tịch duyệt riêng (xem packet).
    for table in ("db_audit_log", "admin_audit_log"):
        op.execute(
            f'DROP TRIGGER IF EXISTS trg_{table}_guard_truncate '
            f'ON public."{table}"'
        )
        op.execute(
            f'DROP TRIGGER IF EXISTS trg_{table}_guard '
            f'ON public."{table}"'
        )
    for table in AUDIT_TABLES:
        op.execute(
            f'DROP TRIGGER IF EXISTS trg_db_audit_{table} '
            f'ON public."{table}"'
        )
    op.execute(
        "DROP FUNCTION IF EXISTS public.db_audit_prune(int, text[])")
    op.execute("DROP FUNCTION IF EXISTS public.db_audit_guard_truncate()")
    op.execute("DROP FUNCTION IF EXISTS public.db_audit_guard()")
    op.execute("DROP FUNCTION IF EXISTS public.db_audit_trigger()")
    op.execute(
        "DROP FUNCTION IF EXISTS public.db_audit_diff(jsonb, jsonb)")
    op.execute("DROP FUNCTION IF EXISTS public.db_audit_redact(jsonb)")
    op.drop_table("db_audit_log")
