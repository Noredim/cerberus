"""add inside erp sync tracking and opportunity kit service correlation

Revision ID: a1b2c3d4e609
Revises: a1b2c3d4e608
Create Date: 2026-11-30 11:32:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector


revision = 'a1b2c3d4e609'
down_revision = 'a1b2c3d4e608'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)

    # 1. opportunity_kits correlation fields (Inside codServico + operational status)
    kit_cols = {c['name'] for c in inspector.get_columns('opportunity_kits')}
    if 'codigo_service' not in kit_cols:
        op.add_column('opportunity_kits', sa.Column('codigo_service', sa.Integer(), nullable=True))
        op.create_index('ix_opportunity_kits_codigo_service', 'opportunity_kits', ['codigo_service'])
    if 'ativo' not in kit_cols:
        op.add_column('opportunity_kits', sa.Column('ativo', sa.Boolean(), nullable=False, server_default=sa.text('true')))

    # 2. sales_budgets Inside ERP tracking fields
    sb_cols = {c['name'] for c in inspector.get_columns('sales_budgets')}
    if 'inside_orcamento_id' not in sb_cols:
        op.add_column('sales_budgets', sa.Column('inside_orcamento_id', sa.Integer(), nullable=True))
        op.create_index('ix_sales_budgets_inside_orcamento_id', 'sales_budgets', ['inside_orcamento_id'])
    if 'inside_cliente_id' not in sb_cols:
        op.add_column('sales_budgets', sa.Column('inside_cliente_id', sa.Integer(), nullable=True))
    if 'inside_prospect_id' not in sb_cols:
        op.add_column('sales_budgets', sa.Column('inside_prospect_id', sa.Integer(), nullable=True))
    if 'inside_synced_at' not in sb_cols:
        op.add_column('sales_budgets', sa.Column('inside_synced_at', sa.DateTime(timezone=True), nullable=True))
    if 'inside_last_error' not in sb_cols:
        op.add_column('sales_budgets', sa.Column('inside_last_error', sa.Text(), nullable=True))


def downgrade():
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)

    sb_cols = {c['name'] for c in inspector.get_columns('sales_budgets')}
    if 'inside_orcamento_id' in sb_cols:
        op.drop_index('ix_sales_budgets_inside_orcamento_id', table_name='sales_budgets')
    for col in ('inside_last_error', 'inside_synced_at', 'inside_prospect_id', 'inside_cliente_id', 'inside_orcamento_id'):
        if col in sb_cols:
            op.drop_column('sales_budgets', col)

    kit_cols = {c['name'] for c in inspector.get_columns('opportunity_kits')}
    if 'codigo_service' in kit_cols:
        op.drop_index('ix_opportunity_kits_codigo_service', table_name='opportunity_kits')
        op.drop_column('opportunity_kits', 'codigo_service')
    if 'ativo' in kit_cols:
        op.drop_column('opportunity_kits', 'ativo')
