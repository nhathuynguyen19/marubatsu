"""v21: username_changed_at + rang buoc doi username cach nhau 1 ngay

Revision ID: 68e628c42145
Revises: 4d0fbf4f97bd
Create Date: 2026-12-11

- Chu tich giao 11/12 ~16:16: cho phep doi username trong trang
  profile, moi lan doi cach nhau 1 ngay, kiem tra trung + regex nhu
  khi tao (CHECK format + unique lower da co tu V14).
- Them users.username_changed_at TIMESTAMPTZ NULL: thoi diem doi
  username gan nhat. NULL = chua tung doi (dang ky/backfill V14
  khong tinh la doi) nen lan doi dau tien duoc phep ngay.
- Rang buoc o DB bang trigger BEFORE UPDATE OF username:
  * username doi ma lan doi truoc chua du 1 ngay -> RAISE EXCEPTION
    'username_change_too_soon' (SQLSTATE 23514) de API map loi.
  * username doi hop le -> tu dong dong dau username_changed_at =
    clock_timestamp(), API khong can (va khong the quen) cap nhat.
  * update khong doi username thi khong dung toi moc thoi gian.
  CHECK constraint khong dung duoc vi now() khong immutable va
  khong duoc danh gia lai theo thoi gian.
- Downgrade: xoa trigger, function, cot username_changed_at.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '68e628c42145'
down_revision: Union[str, None] = '4d0fbf4f97bd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'users',
        sa.Column('username_changed_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION enforce_username_change_cooldown()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF NEW.username IS DISTINCT FROM OLD.username THEN
                IF OLD.username_changed_at IS NOT NULL
                   AND OLD.username_changed_at > clock_timestamp() - interval '1 day' THEN
                    RAISE EXCEPTION 'username_change_too_soon'
                        USING ERRCODE = '23514';
                END IF;
                NEW.username_changed_at := clock_timestamp();
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_users_username_change_cooldown
        BEFORE UPDATE OF username ON users
        FOR EACH ROW
        EXECUTE FUNCTION enforce_username_change_cooldown()
        """
    )


def downgrade() -> None:
    op.execute(
        'DROP TRIGGER IF EXISTS trg_users_username_change_cooldown ON users'
    )
    op.execute('DROP FUNCTION IF EXISTS enforce_username_change_cooldown()')
    op.drop_column('users', 'username_changed_at')
