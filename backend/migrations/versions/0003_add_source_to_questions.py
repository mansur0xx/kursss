"""add source to questions

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-11 19:25:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "questions",
        sa.Column("source", sa.String(length=20), server_default="manual", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("questions", "source")
