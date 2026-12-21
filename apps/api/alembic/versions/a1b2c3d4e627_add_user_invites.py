"""add user_invites table

Revision ID: a1b2c3d4e627
Revises: a1b2c3d4e626
Create Date: 2026-12-21 10:25:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'a1b2c3d4e627'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e626'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'user_invites',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('tenant_id', sa.String(), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('company_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('companies.id', ondelete='SET NULL'), nullable=True),
        sa.Column('email', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=True),
        sa.Column('role', sa.String(), nullable=False, server_default='HOMOLOGACAO'),
        sa.Column('token_hash', sa.String(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('token_hash', name='uq_user_invites_token_hash'),
    )
    op.create_index('ix_user_invites_email', 'user_invites', ['email'])
    op.create_index('ix_user_invites_tenant_id', 'user_invites', ['tenant_id'])


def downgrade() -> None:
    op.drop_index('ix_user_invites_tenant_id', table_name='user_invites')
    op.drop_index('ix_user_invites_email', table_name='user_invites')
    op.drop_table('user_invites')
