"""add conversation csat rating

Revision ID: 9c4e1a2b3d4e
Revises: 7872b63a55a4
Create Date: 2026-12-28 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9c4e1a2b3d4e"
down_revision: Union[str, Sequence[str], None] = "7872b63a55a4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("conversations", sa.Column("rating", sa.Integer(), nullable=True))
    op.add_column("conversations", sa.Column("rating_feedback", sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("conversations", "rating_feedback")
    op.drop_column("conversations", "rating")
