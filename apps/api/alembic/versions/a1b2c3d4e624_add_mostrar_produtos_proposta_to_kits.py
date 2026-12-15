"""Add mostrar_produtos_proposta to opportunity_kits

Revision ID: a1b2c3d4e624
Revises: a1b2c3d4e623
Create Date: 2026-12-15 17:09:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "a1b2c3d4e624"
down_revision = "a1b2c3d4e623"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "opportunity_kits",
        sa.Column("mostrar_produtos_proposta", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    op.drop_column("opportunity_kits", "mostrar_produtos_proposta")
