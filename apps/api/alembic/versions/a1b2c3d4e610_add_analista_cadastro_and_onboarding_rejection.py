"""add is_analista_cadastro to users and rejection fields to customer_onboarding_links

Revision ID: a1b2c3d4e610
Revises: a1b2c3d4e609
Create Date: 2026-12-01 08:45:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector


revision = 'a1b2c3d4e610'
down_revision = 'a1b2c3d4e609'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)

    user_cols = {c['name'] for c in inspector.get_columns('users')}
    if 'is_analista_cadastro' not in user_cols:
        op.add_column(
            'users',
            sa.Column('is_analista_cadastro', sa.Boolean(), nullable=False, server_default=sa.text('false'))
        )

    link_cols = {c['name'] for c in inspector.get_columns('customer_onboarding_links')}
    if 'rejected_at' not in link_cols:
        op.add_column('customer_onboarding_links', sa.Column('rejected_at', sa.DateTime(timezone=True), nullable=True))
    if 'rejected_by_user_id' not in link_cols:
        op.add_column('customer_onboarding_links', sa.Column('rejected_by_user_id', sa.String(), nullable=True))
    if 'rejection_reason' not in link_cols:
        op.add_column('customer_onboarding_links', sa.Column('rejection_reason', sa.Text(), nullable=True))
    if 'review_notes' not in link_cols:
        op.add_column('customer_onboarding_links', sa.Column('review_notes', sa.Text(), nullable=True))


def downgrade():
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)

    link_cols = {c['name'] for c in inspector.get_columns('customer_onboarding_links')}
    for col_name in ('review_notes', 'rejection_reason', 'rejected_by_user_id', 'rejected_at'):
        if col_name in link_cols:
            op.drop_column('customer_onboarding_links', col_name)

    user_cols = {c['name'] for c in inspector.get_columns('users')}
    if 'is_analista_cadastro' in user_cols:
        op.drop_column('users', 'is_analista_cadastro')
