"""V45 A128 additive words.variant_meanings (no data change).

Stores non-standard Marugoto meaning segments removed from the main
meaning by the A128 repair, as a JSON array text:
[{"form": ..., "reading": ..., "meaning": ..., "kind": ...}].
Nullable; NULL until the repair script (separately approved) runs.
Reversible: downgrade drops only this column. Before downgrading a
repaired database, run the repair script --restore so main meanings
return to their pre-repair merged text; otherwise the preserved
variant segments in this column would be lost.
"""
import sqlalchemy as sa
from alembic import op

revision = "a128b2c3d4e5"
down_revision = "a126b2c3d4e5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("words", sa.Column(
        "variant_meanings", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("words", "variant_meanings")
