"""add wars_lab integration tables

Revision ID: a1b2c3d4e615
Revises: a1b2c3d4e614
Create Date: 2026-12-07 14:15:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "a1b2c3d4e615"
down_revision: Union[str, None] = "a1b2c3d4e614"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "wars_lab_configs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("inbound_header_name", sa.String(80), nullable=False, server_default="X-API-KEY"),
        sa.Column("inbound_key_hash", sa.String(128), nullable=True),
        sa.Column("inbound_token_hash", sa.String(128), nullable=True),
        sa.Column("inbound_key_preview", sa.String(32), nullable=True),
        sa.Column("outbound_return_url", sa.String(500), nullable=True),
        sa.Column("outbound_key_enc", sa.Text(), nullable=True),
        sa.Column("outbound_token_enc", sa.Text(), nullable=True),
        sa.Column("segment_team_map", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("default_sales_team_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("company_sales_teams.id", ondelete="SET NULL"), nullable=True),
        sa.Column("default_payment_method_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("formas_pagamento.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("company_id", name="uq_wars_lab_configs_company"),
    )
    op.create_index("ix_wars_lab_configs_tenant", "wars_lab_configs", ["tenant_id"])

    op.create_table(
        "wars_lab_opportunities",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sales_budget_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sales_budgets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("id_externo", sa.String(120), nullable=False),
        sa.Column("oportunidade_codigo", sa.String(60), nullable=False),
        sa.Column("projeto_nome", sa.String(255), nullable=True),
        sa.Column("segmento", sa.String(50), nullable=True),
        sa.Column("sistema", sa.String(50), nullable=True),
        sa.Column("tipo", sa.String(30), nullable=False, server_default="venda"),
        sa.Column("prazo_meses", sa.Integer(), nullable=True),
        sa.Column("last_evento", sa.String(30), nullable=True),
        sa.Column("last_versao", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("wars_lab_status", sa.String(40), nullable=False, server_default="precificado"),
        sa.Column("descontos_aplicados", postgresql.JSONB(), nullable=True),
        sa.Column("last_idempotency_key", sa.String(255), nullable=True),
        sa.Column("last_response_json", postgresql.JSONB(), nullable=True),
        sa.Column("last_inbound_payload", postgresql.JSONB(), nullable=True),
        sa.Column("last_returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("company_id", "id_externo", name="uq_wars_lab_company_id_externo"),
        sa.UniqueConstraint("sales_budget_id", name="uq_wars_lab_opp_budget"),
    )
    op.create_index("ix_wars_lab_opp_id_externo", "wars_lab_opportunities", ["id_externo"])
    op.create_index("ix_wars_lab_opp_codigo", "wars_lab_opportunities", ["oportunidade_codigo"])
    op.create_index("ix_wars_lab_opp_idempotency", "wars_lab_opportunities", ["company_id", "last_idempotency_key"])

    op.create_table(
        "wars_lab_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sales_budget_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sales_budgets.id", ondelete="SET NULL"), nullable=True),
        sa.Column("direction", sa.String(20), nullable=False),
        sa.Column("endpoint", sa.String(255), nullable=False),
        sa.Column("http_method", sa.String(10), nullable=False, server_default="POST"),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("idempotency_key", sa.String(255), nullable=True),
        sa.Column("id_externo", sa.String(120), nullable=True),
        sa.Column("request_payload", postgresql.JSONB(), nullable=True),
        sa.Column("response_payload", postgresql.JSONB(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_wars_lab_logs_company_created", "wars_lab_logs", ["company_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_wars_lab_logs_company_created", table_name="wars_lab_logs")
    op.drop_table("wars_lab_logs")
    op.drop_index("ix_wars_lab_opp_idempotency", table_name="wars_lab_opportunities")
    op.drop_index("ix_wars_lab_opp_codigo", table_name="wars_lab_opportunities")
    op.drop_index("ix_wars_lab_opp_id_externo", table_name="wars_lab_opportunities")
    op.drop_table("wars_lab_opportunities")
    op.drop_index("ix_wars_lab_configs_tenant", table_name="wars_lab_configs")
    op.drop_table("wars_lab_configs")
