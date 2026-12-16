"""Add ibscbs_homologation_scenarios table

Revision ID: a1b2c3d4e625
Revises: a1b2c3d4e624
Create Date: 2026-12-15 20:26:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "a1b2c3d4e625"
down_revision = "a1b2c3d4e624"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ibscbs_homologation_scenarios",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=True, index=True),
        sa.Column("user_id", sa.String(), nullable=False, index=True),
        sa.Column("user_name", sa.String(150), nullable=True),
        sa.Column("titulo", sa.String(255), nullable=False),
        sa.Column("observacoes", sa.Text(), nullable=True),
        sa.Column("ano_cenario", sa.Integer(), nullable=False, server_default="2027"),
        sa.Column("oportunidade_ref", sa.String(120), nullable=True),
        sa.Column("payload_json", postgresql.JSONB(), nullable=False),
        sa.Column("resultado_json", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("ibscbs_homologation_scenarios")
