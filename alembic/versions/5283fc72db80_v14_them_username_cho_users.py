"""v14: them username cho users, name cho phep NULL

Revision ID: 5283fc72db80
Revises: 50f7655b0956
Create Date: 2026-12-11

- Chu tich giao 11/12 ~15:37: dang ky nhap username + email + mat
  khau, kiem trung + regex o FE/BE; ten hien thi (name) khong bat
  buoc nua, cho phep NULL, doi sau; username bat buoc de bang xep
  hang hien @<username> (ten mo nho ben duoi neu co).
- Regex Chu tich DINH CHINH 11/12 ~16:01 (thay ban 15:42):
  A-Za-z0-9_. dai 3-30, bat dau bang chu hoac so, PHAN BIET hoa
  thuong (Huy/huy khac nhau). DB giu UNIQUE tren username (dung
  hoa thuong) + CHECK dinh dang '^[A-Za-z0-9][A-Za-z0-9._]{2,29}$'
  lam chot chan cuoi; API/FE kiem regex + trung truoc de bao loi ro.
  Backfill tai khoan cu van ha chu thuong tu email (hop le).
- Tai khoan cu chua co username: backfill tu phan truoc @ cua
  email (ha chu thuong, ky tu ngoai [a-z0-9._] doi thanh '_', bo
  dau cham/gach duoi o dau-cuoi, cat 30 ky tu, ngan hon 3 thi them
  hau to, trung thi them _2/_3...), thu tu created_at, id de xac
  dinh. Sau backfill moi dat NOT NULL. Khong xoa/sua du lieu cu:
  name giu nguyen, chi bo NOT NULL.
- Downgrade: name NULL duoc dien '' roi dat lai NOT NULL (name da
  cho phep NULL tu V14 nen co the co dong NULL), xoa index + cot
  username.
"""
import re
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5283fc72db80'
down_revision: Union[str, None] = '50f7655b0956'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_USERNAME_MAX = 30
_INVALID = re.compile(r'[^a-z0-9._]')


def _base_username(email: str) -> str:
    local = email.split('@', 1)[0].lower()
    base = _INVALID.sub('_', local).strip('._')
    if len(base) < 3:
        base = (base + '_user').strip('._') if base else 'user'
    return base[:_USERNAME_MAX].strip('._') or 'user'


def _unique_username(base: str, taken: set) -> str:
    candidate = base
    suffix = 2
    while candidate in taken:
        tail = f'_{suffix}'
        candidate = base[:_USERNAME_MAX - len(tail)].rstrip('._') + tail
        suffix += 1
    taken.add(candidate)
    return candidate


def upgrade() -> None:
    op.add_column('users', sa.Column('username', sa.String(30), nullable=True))

    bind = op.get_bind()
    rows = bind.execute(
        sa.text('SELECT id, email FROM users ORDER BY created_at, id')
    ).fetchall()
    taken: set = set()
    for user_id, email in rows:
        username = _unique_username(_base_username(email), taken)
        bind.execute(
            sa.text('UPDATE users SET username = :username WHERE id = :id'),
            {'username': username, 'id': user_id},
        )

    op.create_index(
        'uq_users_username',
        'users',
        ['username'],
        unique=True,
    )
    op.create_check_constraint(
        'ck_users_username_format',
        'users',
        "username ~ '^[A-Za-z0-9][A-Za-z0-9._]{2,29}$'",
    )
    op.alter_column('users', 'username', nullable=False)
    op.alter_column('users', 'name', nullable=True)


def downgrade() -> None:
    op.execute("UPDATE users SET name = '' WHERE name IS NULL")
    op.alter_column('users', 'name', nullable=False)
    op.drop_constraint('ck_users_username_format', 'users', type_='check')
    op.drop_index('uq_users_username', table_name='users')
    op.drop_column('users', 'username')
