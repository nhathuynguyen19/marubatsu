"""v10: them creator_id + is_public cho 8 bang Kho (Q2 cache server — anh duyet 11/12 00:32)

Revision ID: ce0658122233
Revises: d149cdb57a1c
Create Date: 2026-12-10 18:03:35.089795

- Q2 ke hoach cache server (ke-hoach-cache-server.md §7.3): anh duyet
  11/12 00:32 (qua thu ky) — lam migration them creator_id +
  is_public LUON (dao lai khuyen nghi "khong can cho cache v1").
- Them `creator_id UUID NULL` (FK -> users.id, nullable) +
  `is_public BOOLEAN NOT NULL DEFAULT TRUE` cho 8 bang Kho:
  courses, lessons, words, word_occurrences, grammar_points,
  written_characters, kanji, grammar_foundations.
- Backfill: moi dong Kho hien tai -> creator_id = id cua tai khoan
  admin dau tien (SELECT id FROM users WHERE role='admin' ORDER BY
  created_at ASC LIMIT 1; ghi ro id nay vao log migration) +
  is_public = true (dong hien co nhan TRUE nho server_default luc
  them cot). Neu khong co admin nao thi creator_id de NULL.
- `custom_words` KHONG them 2 cot (da co user_id, bang rieng).
- KHONG gop 3 cot `edited_at` cho written_characters / kanji /
  grammar_foundations (ke hoach §7.3 chi goi y "can nhac" gop cho
  gon; anh chi duyet creator_id + is_public — edited_at la quyet
  rieng cho cache, khong lam trong Q2).
- Downgrade: xoa 2 cot (nhu V5 da lam).
- Chuoi migration: V7 -> V8 (PR #18, e0d75e3d6568) -> V9 (kanji,
  d149cdb57a1c) -> V10 (Q2, ce0658122233). File migration kanji
  trong nhanh Q2 la ban sao tam (da rebase down_revision sang V8)
  de chuoi chay duoc; khi kanji-seed merge vao dev thi file do
  trung voi file tren dev va het trung sau khi nhanh Q2 rebase.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ce0658122233'
down_revision: Union[str, None] = 'd149cdb57a1c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# 8 bang Kho (ke-hoach-cache-server.md §7.3).
KHO_TABLES: tuple[str, ...] = (
    "courses",
    "lessons",
    "words",
    "word_occurrences",
    "grammar_points",
    "written_characters",
    "kanji",
    "grammar_foundations",
)


def upgrade() -> None:
    for table in KHO_TABLES:
        op.add_column(
            table,
            sa.Column(
                "creator_id",
                sa.UUID(),
                sa.ForeignKey("users.id"),
                nullable=True,
            ),
        )
        op.add_column(
            table,
            sa.Column(
                "is_public",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            ),
        )

    # Backfill: creator_id = admin dau tien; is_public cua dong hien
    # co da = true nho server_default luc them cot.
    bind = op.get_bind()
    admin_id = bind.execute(
        sa.text(
            "SELECT id FROM users "
            "WHERE role = 'admin' ORDER BY created_at ASC LIMIT 1"
        )
    ).scalar_one_or_none()
    if admin_id is None:
        print(
            "V10: KHONG TIM THAY tai khoan admin — "
            "creator_id de NULL cho moi dong Kho (nullable)."
        )
        return
    print(f"V10: backfill creator_id = admin dau tien {admin_id}")
    for table in KHO_TABLES:
        # op.execute() ở Alembic bản này chỉ nhận 1 đối số SQL nên
        # gắn tham số bằng bindparams thay vì truyền dict riêng.
        op.execute(
            sa.text(
                f"UPDATE {table} SET creator_id = :admin_id "
                "WHERE creator_id IS NULL"
            ).bindparams(admin_id=admin_id)
        )


def downgrade() -> None:
    for table in KHO_TABLES:
        op.drop_column(table, "is_public")
        op.drop_column(table, "creator_id")
