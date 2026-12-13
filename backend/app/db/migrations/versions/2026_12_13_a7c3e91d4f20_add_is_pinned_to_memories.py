"""add is_pinned to memories

Revision ID: a7c3e91d4f20
Revises: 4f2258e59b8a
Create Date: 2026-12-13 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c3e91d4f20"
down_revision: str | Sequence[str] | None = "4f2258e59b8a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this change to the database."""
    # The default stays on the column, so existing rows (and any insert that skips it) are unpinned.
    with op.batch_alter_table("memories", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("is_pinned", sa.Boolean(), nullable=False, server_default=sa.false())
        )


def downgrade() -> None:
    """Undo this change. Pins are lost; every other column and row stays."""
    with op.batch_alter_table("memories", schema=None) as batch_op:
        batch_op.drop_column("is_pinned")
