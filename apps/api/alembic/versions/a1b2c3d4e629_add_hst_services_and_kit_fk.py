"""add hst_services table and opportunity_kit_items.hst_service_id

Revision ID: a1b2c3d4e629
Revises: a1b2c3d4e628
Create Date: 2026-12-29 08:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a1b2c3d4e629"
down_revision = "a1b2c3d4e628"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hst_services",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("categoria", sa.String(120), nullable=False, index=True),
        sa.Column("nome", sa.String(255), nullable=False),
        sa.Column("unidade", sa.String(30), nullable=False, server_default="un."),
        sa.Column("minutos_un", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("hst_un", sa.Numeric(10, 4), nullable=False, server_default="0"),
        sa.Column("equipe", sa.String(120), nullable=True),
        sa.Column("origem_quantidade", sa.String(255), nullable=True),
        sa.Column("custo_proprio", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("compra_alvo", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("teto_compra", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("valor_venda", sa.Numeric(15, 2), nullable=False, server_default="0"),
        sa.Column("ativo", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("observacao", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", "categoria", "nome", name="uq_hst_services_tenant_cat_nome"),
    )

    op.add_column(
        "opportunity_kit_items",
        sa.Column("hst_service_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_opportunity_kit_items_hst_service_id",
        "opportunity_kit_items",
        "hst_services",
        ["hst_service_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_opportunity_kit_items_hst_service_id", "opportunity_kit_items", type_="foreignkey")
    op.drop_column("opportunity_kit_items", "hst_service_id")
    op.drop_table("hst_services")
