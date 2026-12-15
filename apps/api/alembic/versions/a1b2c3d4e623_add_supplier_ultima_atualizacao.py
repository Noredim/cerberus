"""Add ultima_atualizacao column to suppliers

Revision ID: a1b2c3d4e623
Revises: a1b2c3d4e622
Create Date: 2026-12-15 15:46:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "a1b2c3d4e623"
down_revision = "a1b2c3d4e622"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("suppliers", sa.Column("ultima_atualizacao", sa.DateTime(timezone=True), nullable=True))
    op.execute(
        "UPDATE suppliers SET ultima_atualizacao = data_consulta_ibscbs "
        "WHERE data_consulta_ibscbs IS NOT NULL AND ultima_atualizacao IS NULL"
    )


def downgrade() -> None:
    op.drop_column("suppliers", "ultima_atualizacao")
