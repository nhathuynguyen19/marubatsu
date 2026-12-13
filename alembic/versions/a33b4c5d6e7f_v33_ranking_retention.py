"""V33 ranking retention: ranking_events + ranking_league_members.

Sổ điểm append-only ghi cùng transaction với learning_progress;
league theo tuần. Gắn audit trigger V32 nếu hàm đã có (production).
Rollback: drop trigger/bảng (điểm kỳ mất, tiến độ học không đụng).
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a33b4c5d6e7f"
down_revision = "f32a4b5c6d7e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ranking_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column(
            "word_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("words.id"),
            nullable=True,
        ),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("points", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("dedupe_key", sa.String(200), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("week_key", sa.String(10), nullable=False),
        sa.Column("month_key", sa.String(7), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("dedupe_key", name="uq_ranking_events_dedupe"),
        sa.CheckConstraint("points >= 0", name="ck_ranking_events_points"),
    )
    op.create_index(
        "ix_ranking_events_user_week",
        "ranking_events",
        ["user_id", "week_key"],
    )
    op.create_index(
        "ix_ranking_events_user_month",
        "ranking_events",
        ["user_id", "month_key"],
    )
    op.create_index(
        "ix_ranking_events_user_date",
        "ranking_events",
        ["user_id", "local_date"],
    )
    op.create_table(
        "ranking_league_members",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            primary_key=True,
        ),
        sa.Column("week_key", sa.String(10), primary_key=True),
        sa.Column("league", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "group_no", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "league BETWEEN 0 AND 4", name="ck_ranking_league_range"
        ),
    )
    op.create_index(
        "ix_ranking_league_week",
        "ranking_league_members",
        ["week_key", "league", "group_no"],
    )
    # Audit V32: gắn trigger cho 2 bảng mới nếu hàm audit đã tồn tại.
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_proc
                     WHERE proname = 'db_audit_trigger') THEN
            EXECUTE 'CREATE TRIGGER trg_db_audit_ranking_events '
              'AFTER INSERT OR UPDATE OR DELETE ON ranking_events '
              'FOR EACH ROW EXECUTE FUNCTION '
              'public.db_audit_trigger(''id'')';
            EXECUTE 'CREATE TRIGGER trg_db_audit_ranking_league_members '
              'AFTER INSERT OR UPDATE OR DELETE '
              'ON ranking_league_members '
              'FOR EACH ROW EXECUTE FUNCTION '
              'public.db_audit_trigger(''user_id'', ''week_key'')';
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS trg_db_audit_ranking_events "
        "ON ranking_events"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_db_audit_ranking_league_members "
        "ON ranking_league_members"
    )
    op.drop_index("ix_ranking_league_week", "ranking_league_members")
    op.drop_table("ranking_league_members")
    op.drop_index("ix_ranking_events_user_date", "ranking_events")
    op.drop_index("ix_ranking_events_user_month", "ranking_events")
    op.drop_index("ix_ranking_events_user_week", "ranking_events")
    op.drop_table("ranking_events")
