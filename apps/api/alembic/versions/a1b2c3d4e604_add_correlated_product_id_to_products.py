"""add correlated_product_id to products

Revision ID: a1b2c3d4e604
Revises: a1b2c3d4e603
Create Date: 2026-10-14 14:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e604'
down_revision = 'a1b2c3d4e603'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'products',
        sa.Column(
            'correlated_product_id',
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey('products.id', ondelete='SET NULL'),
            nullable=True
        )
    )
    op.create_index('ix_products_correlated_product_id', 'products', ['correlated_product_id'])


def downgrade():
    op.drop_index('ix_products_correlated_product_id', table_name='products')
    op.drop_column('products', 'correlated_product_id')
