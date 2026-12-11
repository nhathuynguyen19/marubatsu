"""v23: refresh token giu the he 2 va 3 trong an han

Revision ID: d3e4f5a6b7c8
Revises: b6332c59e8d0
Create Date: 2026-12-11

- Giam doc Backend giao 11/12: backend giu 2-3 the he token,
  an han 5 phut, log refresh phan biet the he.
- Them previous2/previous3 hash + han, NULL dong cu.
- Downgrade xoa 4 cot.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd3e4f5a6b7c8'
down_revision: Union[str, None] = 'b6332c59e8d0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for prefix in ('previous2', 'previous3'):
        op.add_column(
            'refresh_tokens',
            sa.Column(f'{prefix}_token_hash', sa.String(64), nullable=True),
        )
        op.add_column(
            'refresh_tokens',
            sa.Column(
                f'{prefix}_token_expires_at',
                sa.DateTime(timezone=True),
                nullable=True,
            ),
        )


def downgrade() -> None:
    for prefix in ('previous3', 'previous2'):
        op.drop_column('refresh_tokens', f'{prefix}_token_expires_at')
        op.drop_column('refresh_tokens', f'{prefix}_token_hash')
