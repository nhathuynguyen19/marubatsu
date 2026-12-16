"""V43 grade rollback: anchor/snapshot before/void tren grade_history.

Nut cham chan toi han + rollback lan moi nhat (16/12/2026).
Cot nullable, dong cu giu nguyen (rollback dong cu thieu snapshot
bi tu choi xung dot thay vi doan). Rollback code giu cot.
"""
import sqlalchemy as sa
from alembic import op

revision = "e43a0b1c2d3e"
down_revision = "b40c1d2e3f4a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_ranking_events_points", "ranking_events", type_="check")
    op.add_column("grade_history", sa.Column(
        "anchor_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("grade_history", sa.Column(
        "last_marked_before", sa.DateTime(timezone=True), nullable=True))
    op.add_column("grade_history", sa.Column(
        "ever_known_before", sa.Boolean(), nullable=True))
    op.add_column("grade_history", sa.Column(
        "ranking_points", sa.Integer(), nullable=False,
        server_default="0"))
    op.add_column("grade_history", sa.Column(
        "rolled_back_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("grade_history", sa.Column(
        "rollback_event_id", sa.String(100), nullable=True))
    op.create_index(
        "uq_grade_history_user_rollback_event", "grade_history",
        ["user_id", "rollback_event_id"], unique=True,
        postgresql_where=sa.text("rollback_event_id IS NOT NULL"))


def downgrade() -> None:
    op.create_check_constraint("ck_ranking_events_points", "ranking_events", "points >= 0")
    op.drop_index("uq_grade_history_user_rollback_event",
                  table_name="grade_history")
    for col in ("rollback_event_id", "rolled_back_at", "ranking_points",
                "ever_known_before", "last_marked_before", "anchor_at"):
        op.drop_column("grade_history", col)
