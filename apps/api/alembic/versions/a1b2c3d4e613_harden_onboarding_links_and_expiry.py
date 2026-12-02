"""harden onboarding links with expiry

Revision ID: a1b2c3d4e613
Revises: a1b2c3d4e612
Create Date: 2026-12-01 14:10:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e613"
down_revision: Union[str, None] = "a1b2c3d4e612"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "customer_onboarding_links",
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        """
        UPDATE customer_onboarding_links
        SET expires_at = NOW() + INTERVAL '30 days'
        WHERE expires_at IS NULL
          AND status IN ('AGUARDANDO_CLIENTE', 'REJEITADO');
        """
    )


def downgrade() -> None:
    op.drop_column("customer_onboarding_links", "expires_at")
