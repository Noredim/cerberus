"""add is_express_exclusive to opportunity_kits

Revision ID: a1b2c3d4e616
Revises: a1b2c3d4e615
Create Date: 2026-12-09 11:12:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e616"
down_revision: Union[str, None] = "a1b2c3d4e615"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "opportunity_kits",
        sa.Column("is_express_exclusive", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.create_index("ix_opportunity_kits_express_exclusive", "opportunity_kits", ["is_express_exclusive"])
    # Sanear kits temporários/internos órfãos para que não apareçam no catálogo global
    op.execute(
        """
        UPDATE opportunity_kits
        SET is_express_exclusive = TRUE
        WHERE sales_budget_id IS NULL
          AND (nome_kit LIKE 'Wars Lab —%' OR nome_kit = 'PREVIEW_KIT')
        """
    )


def downgrade() -> None:
    op.drop_index("ix_opportunity_kits_express_exclusive", table_name="opportunity_kits")
    op.drop_column("opportunity_kits", "is_express_exclusive")
