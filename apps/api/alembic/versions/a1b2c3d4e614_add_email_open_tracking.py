"""add email open tracking columns to email_logs

Revision ID: a1b2c3d4e614
Revises: a1b2c3d4e613
Create Date: 2026-12-02 13:50:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e614"
down_revision: Union[str, None] = "a1b2c3d4e613"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "email_logs",
        sa.Column("first_opened_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "email_logs",
        sa.Column("last_opened_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "email_logs",
        sa.Column("open_count", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("email_logs", "open_count")
    op.drop_column("email_logs", "last_opened_at")
    op.drop_column("email_logs", "first_opened_at")
