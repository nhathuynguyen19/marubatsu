"""V31 kanji.han_viet_meaning — nghĩa Hán-Việt riêng cho kanji.

Chủ tịch duyệt 13/12/2026: thêm trường nghĩa Hán-Việt tách khỏi
âm han_viet và nghĩa thường meaning; bổ sung 229 âm Hán-Việt thiếu
bằng seed/backfill có nguồn (scripts/data/kanji-hanviet-bo-sung.json
+ kanji-han-viet-meaning.json, Thiều Chửu CC0), không backfill
trong migration. Cột NULL khi chưa có nguồn.
"""

from alembic import op
import sqlalchemy as sa

revision = "e31a2b3c4d5e"
down_revision = "d30e1f2a3b4c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "kanji", sa.Column("han_viet_meaning", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("kanji", "han_viet_meaning")
