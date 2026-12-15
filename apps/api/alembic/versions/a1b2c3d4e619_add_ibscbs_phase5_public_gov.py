"""Add IBS/CBS Phase 5 public procurement evaluations and tpOperGov supply/payment events

Revision ID: a1b2c3d4e619
Revises: a1b2c3d4e618
Create Date: 2026-12-14 15:35:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a1b2c3d4e619"
down_revision = "a1b2c3d4e618"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ibscbs_public_contract_evals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("licitacao_id", postgresql.UUID(as_uuid=True), nullable=True, index=True),
        sa.Column("sales_budget_id", postgresql.UUID(as_uuid=True), nullable=True, index=True),
        sa.Column("cnpj_adquirente", sa.String(20), nullable=False),
        sa.Column("tp_ente_gov", sa.String(20), nullable=False),
        sa.Column("unidade_destinataria", sa.String(200), nullable=True),
        sa.Column("numero_contrato", sa.String(80), nullable=True),
        sa.Column("numero_empenho", sa.String(80), nullable=True),
        sa.Column("modalidade", sa.String(80), nullable=True),
        sa.Column("is_presencial", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("is_dispensa_licitacao", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("is_venda_intermediario_privado", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("regime_emitente_efetivo", sa.String(40), nullable=False, server_default="REGULAR"),
        sa.Column("elegivel_redutor_art_472", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("elegivel_destinacao_art_473", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("p_redutor_cbs", sa.Numeric(8, 4), nullable=False, server_default="0"),
        sa.Column("destinacao_cbs_perc_vigente", sa.Numeric(8, 4), nullable=False, server_default="0"),
        sa.Column("justificativa_redutor", sa.Text(), nullable=True),
        sa.Column("justificativa_destinacao", sa.Text(), nullable=True),
        sa.Column("versao_regra", sa.String(40), nullable=False, server_default="Res. SF 61/2026"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "ibscbs_public_supply_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("eval_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ibscbs_public_contract_evals.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("tp_oper_gov", sa.Integer(), nullable=False),
        sa.Column("ref_dfe_ant", sa.String(60), nullable=True),
        sa.Column("data_entrega", sa.Date(), nullable=True),
        sa.Column("data_ateste", sa.Date(), nullable=True),
        sa.Column("data_emissao_nfe", sa.Date(), nullable=True),
        sa.Column("data_liquidacao", sa.Date(), nullable=True),
        sa.Column("data_efetivo_recebimento", sa.Date(), nullable=True),
        sa.Column("valor_parcela", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("cbs_apurada", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("ibs_uf_apurada", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("ibs_mun_apurada", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("exercicio_competencia", sa.Integer(), nullable=False),
        sa.Column("status_apuracao", sa.String(30), nullable=False, server_default="PENDENTE_PAGAMENTO"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("ibscbs_public_supply_payments")
    op.drop_table("ibscbs_public_contract_evals")
