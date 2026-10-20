"""add data_ultima_entrada to products and product_inside_stocks

Revision ID: a1b2c3d4e605
Revises: a1b2c3d4e604
Create Date: 2026-10-14 14:45:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector


# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e605'
down_revision = 'a1b2c3d4e604'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)
    
    # 1. Tabela products
    prod_cols = [c['name'] for c in inspector.get_columns('products')]
    if 'data_ultima_entrada' not in prod_cols:
        op.add_column('products', sa.Column('data_ultima_entrada', sa.DateTime(timezone=True), nullable=True))

    # 2. Tabela product_inside_stocks
    stock_cols = [c['name'] for c in inspector.get_columns('product_inside_stocks')]
    if 'data_ultima_entrada' not in stock_cols:
        op.add_column('product_inside_stocks', sa.Column('data_ultima_entrada', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)

    stock_cols = [c['name'] for c in inspector.get_columns('product_inside_stocks')]
    if 'data_ultima_entrada' in stock_cols:
        op.drop_column('product_inside_stocks', 'data_ultima_entrada')

    prod_cols = [c['name'] for c in inspector.get_columns('products')]
    if 'data_ultima_entrada' in prod_cols:
        op.drop_column('products', 'data_ultima_entrada')
