"""Add IBS/CBS Phase 6 & 7 adjustment events and assisted assessment tables

Revision ID: a1b2c3d4e620
Revises: a1b2c3d4e619
Create Date: 2026-12-14 15:45:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a1b2c3d4e620"
down_revision = "a1b2c3d4e619"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ibscbs_adjustment_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("chave_nfe", sa.String(60), nullable=False, index=True),
        sa.Column("n_item", sa.Integer(), nullable=False),
        sa.Column("tributo", sa.String(20), nullable=False),
        sa.Column("evento_id", sa.String(80), nullable=False),
        sa.Column("tipo_evento", sa.String(30), nullable=False),
        sa.Column("data_evento", sa.Date(), nullable=False),
        sa.Column("ano_origem", sa.Integer(), nullable=False),
        sa.Column("percentual_estorno", sa.Numeric(8, 4), nullable=False, server_default="100"),
        sa.Column("valor_estorno", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("justificativa", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "chave_nfe", "n_item", "tributo", "evento_id", name="uq_ibscbs_adj_event_idemp"),
    )

    op.create_table(
        "ibscbs_assisted_assessments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("competencia", sa.String(10), nullable=False, index=True),
        sa.Column("estabelecimento_cnpj", sa.String(20), nullable=False, index=True),
        sa.Column("tributo_esfera", sa.String(10), nullable=False, index=True),
        sa.Column("chave_nfe", sa.String(60), nullable=True, index=True),
        sa.Column("n_item", sa.Integer(), nullable=True),
        sa.Column("evento_id", sa.String(80), nullable=True),
        sa.Column("tipo_registro", sa.String(30), nullable=False, server_default="DEBITO"),
        sa.Column("valor_cerberus", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("valor_oficial", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("diferenca", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("status_conciliacao", sa.String(30), nullable=False, server_default="PENDENTE"),
        sa.Column("origem_oficial", sa.String(100), nullable=True),
        sa.Column("data_consulta_oficial", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("responsavel_ajuste", sa.String(150), nullable=True),
        sa.Column("motivo_ajuste", sa.Text(), nullable=True),
        sa.Column("referencia_ajuste", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("ibscbs_assisted_assessments")
    op.drop_table("ibscbs_adjustment_events")
