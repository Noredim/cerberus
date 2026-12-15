"""Add IBS/CBS Phase 3 XML conference, credit ledger, and purchase estimate columns

Revision ID: a1b2c3d4e618
Revises: a1b2c3d4e617
Create Date: 2026-12-14 15:25:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a1b2c3d4e618"
down_revision = "a1b2c3d4e617"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ibscbs_xml_conferencias",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("fiscal_document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("fiscal_documents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("fiscal_document_item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("fiscal_document_items.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("n_item", sa.Integer(), nullable=False),
        sa.Column("xml_cst", sa.String(10), nullable=True),
        sa.Column("xml_cclasstrib", sa.String(20), nullable=True),
        sa.Column("xml_base", sa.Numeric(15, 2), nullable=True),
        sa.Column("xml_cbs", sa.Numeric(15, 2), nullable=True),
        sa.Column("xml_ibs_uf", sa.Numeric(15, 2), nullable=True),
        sa.Column("xml_ibs_mun", sa.Numeric(15, 2), nullable=True),
        sa.Column("calc_cst", sa.String(10), nullable=False),
        sa.Column("calc_cclasstrib", sa.String(20), nullable=False),
        sa.Column("calc_base", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("calc_cbs", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("calc_ibs_uf", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("calc_ibs_mun", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("diff_cbs", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("diff_ibs", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("regra_id", sa.String(80), nullable=True),
        sa.Column("justificativa", sa.Text(), nullable=True),
        sa.Column("status_conferencia", sa.String(40), nullable=False, server_default="OK"),
        sa.Column("estado_recebimento", sa.String(30), nullable=False, server_default="PENDENTE"),
        sa.Column("estado_financeiro", sa.String(30), nullable=False, server_default="PENDENTE"),
        sa.Column("estado_escrituracao", sa.String(30), nullable=False, server_default="PENDENTE"),
        sa.Column("estado_credito", sa.String(30), nullable=False, server_default="PENDENTE"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "ibscbs_credit_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("origem_tipo", sa.String(20), nullable=False, server_default="NFE"),
        sa.Column("origem_id", sa.String(80), nullable=False, index=True),
        sa.Column("item_ref", sa.String(80), nullable=False),
        sa.Column("tributo", sa.String(20), nullable=False),
        sa.Column("valor_estimado", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("valor_apropriado", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("estado", sa.String(30), nullable=False, server_default="ESTIMADO"),
        sa.Column("extincao_debito_comprovada", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("dispensa_art_48", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("vedacao_motivo", sa.String(255), nullable=True),
        sa.Column("responsavel", sa.String(150), nullable=True),
        sa.Column("observacoes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.add_column("purchase_budget_items", sa.Column("cbs_estimado", sa.Numeric(15, 4), nullable=False, server_default="0"))
    op.add_column("purchase_budget_items", sa.Column("ibs_uf_estimado", sa.Numeric(15, 4), nullable=False, server_default="0"))
    op.add_column("purchase_budget_items", sa.Column("ibs_mun_estimado", sa.Numeric(15, 4), nullable=False, server_default="0"))
    op.add_column("purchase_budget_items", sa.Column("credito_cbs_estimado", sa.Numeric(15, 4), nullable=False, server_default="0"))
    op.add_column("purchase_budget_items", sa.Column("credito_ibs_estimado", sa.Numeric(15, 4), nullable=False, server_default="0"))
    op.add_column("purchase_budget_items", sa.Column("custo_liquido_estimado", sa.Numeric(15, 4), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("purchase_budget_items", "custo_liquido_estimado")
    op.drop_column("purchase_budget_items", "credito_ibs_estimado")
    op.drop_column("purchase_budget_items", "credito_cbs_estimado")
    op.drop_column("purchase_budget_items", "ibs_mun_estimado")
    op.drop_column("purchase_budget_items", "ibs_uf_estimado")
    op.drop_column("purchase_budget_items", "cbs_estimado")
    op.drop_table("ibscbs_credit_ledger")
    op.drop_table("ibscbs_xml_conferencias")
