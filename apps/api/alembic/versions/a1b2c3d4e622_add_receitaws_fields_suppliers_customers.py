"""Add ReceitaWS enrichment fields to suppliers and customers

Revision ID: a1b2c3d4e622
Revises: a1b2c3d4e621
Create Date: 2026-12-15 15:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a1b2c3d4e622"
down_revision = "a1b2c3d4e621"
branch_labels = None
depends_on = None


def _add_rfb_columns(table_name: str) -> None:
    op.add_column(table_name, sa.Column("simples_optante", sa.Boolean(), nullable=True))
    op.add_column(table_name, sa.Column("simples_data_opcao", sa.Date(), nullable=True))
    op.add_column(table_name, sa.Column("simples_data_exclusao", sa.Date(), nullable=True))
    op.add_column(table_name, sa.Column("simei_optante", sa.Boolean(), nullable=True))
    op.add_column(table_name, sa.Column("simei_data_opcao", sa.Date(), nullable=True))
    op.add_column(table_name, sa.Column("simei_data_exclusao", sa.Date(), nullable=True))
    op.add_column(table_name, sa.Column("situacao_cadastral", sa.String(length=50), nullable=True))
    op.add_column(table_name, sa.Column("data_situacao", sa.Date(), nullable=True))
    op.add_column(table_name, sa.Column("motivo_situacao", sa.String(length=255), nullable=True))
    op.add_column(table_name, sa.Column("situacao_especial", sa.String(length=150), nullable=True))
    op.add_column(table_name, sa.Column("data_situacao_especial", sa.Date(), nullable=True))
    op.add_column(table_name, sa.Column("efr", sa.String(length=150), nullable=True))
    op.add_column(table_name, sa.Column("rfb_ultima_atualizacao", sa.DateTime(timezone=True), nullable=True))
    op.add_column(table_name, sa.Column("rfb_raw_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def _drop_rfb_columns(table_name: str) -> None:
    for col in [
        "rfb_raw_json",
        "rfb_ultima_atualizacao",
        "efr",
        "data_situacao_especial",
        "situacao_especial",
        "motivo_situacao",
        "data_situacao",
        "situacao_cadastral",
        "simei_data_exclusao",
        "simei_data_opcao",
        "simei_optante",
        "simples_data_exclusao",
        "simples_data_opcao",
        "simples_optante",
    ]:
        op.drop_column(table_name, col)


def upgrade() -> None:
    _add_rfb_columns("suppliers")
    _add_rfb_columns("customers")


def downgrade() -> None:
    _drop_rfb_columns("customers")
    _drop_rfb_columns("suppliers")
