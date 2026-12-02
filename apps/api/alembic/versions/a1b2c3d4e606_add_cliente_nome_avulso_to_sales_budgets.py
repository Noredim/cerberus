"""allow nullable customer_id and add cliente_nome_avulso to sales_budgets

Revision ID: a1b2c3d4e606
Revises: a1b2c3d4e605
Create Date: 2026-11-25 16:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector


# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e606'
down_revision = 'a1b2c3d4e605'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)

    sb_cols = {c['name']: c for c in inspector.get_columns('sales_budgets')}
    if 'customer_id' in sb_cols and not sb_cols['customer_id'].get('nullable', True):
        op.alter_column('sales_budgets', 'customer_id', existing_type=sa.String(), nullable=True)

    if 'cliente_nome_avulso' not in sb_cols:
        op.add_column('sales_budgets', sa.Column('cliente_nome_avulso', sa.String(length=255), nullable=True))


def downgrade():
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)

    sb_cols = {c['name']: c for c in inspector.get_columns('sales_budgets')}
    if 'cliente_nome_avulso' in sb_cols:
        op.drop_column('sales_budgets', 'cliente_nome_avulso')
