"""add customer onboarding links, ficha_cadastral_data and whatsapp config/logs

Revision ID: a1b2c3d4e607
Revises: a1b2c3d4e606
Create Date: 2026-11-27 10:25:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine.reflection import Inspector


# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e607'
down_revision = 'a1b2c3d4e606'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)
    existing_tables = inspector.get_table_names()

    # 1. Expand sales_budgets.status to String(40)
    op.alter_column('sales_budgets', 'status', existing_type=sa.String(length=20), type_=sa.String(length=40), existing_nullable=False)

    # 2. Add ficha_cadastral_data and ficha_cadastral_updated_at to customers
    cust_cols = {c['name'] for c in inspector.get_columns('customers')}
    if 'ficha_cadastral_data' not in cust_cols:
        op.add_column('customers', sa.Column('ficha_cadastral_data', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    if 'ficha_cadastral_updated_at' not in cust_cols:
        op.add_column('customers', sa.Column('ficha_cadastral_updated_at', sa.DateTime(timezone=True), nullable=True))

    # 3. Create customer_onboarding_links table
    if 'customer_onboarding_links' not in existing_tables:
        op.create_table(
            'customer_onboarding_links',
            sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column('token', sa.String(length=80), nullable=False, unique=True, index=True),
            sa.Column('tenant_id', sa.String(), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False, index=True),
            sa.Column('company_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('companies.id', ondelete='CASCADE'), nullable=False, index=True),
            sa.Column('sales_budget_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('sales_budgets.id', ondelete='CASCADE'), nullable=False, index=True),
            sa.Column('customer_id', sa.String(), sa.ForeignKey('customers.id', ondelete='SET NULL'), nullable=True, index=True),
            sa.Column('recipient_whatsapp', sa.String(length=50), nullable=True),
            sa.Column('recipient_email', sa.String(length=255), nullable=True),
            sa.Column('whatsapp_sent_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('email_sent_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('status', sa.String(length=40), nullable=False, server_default='AGUARDANDO_CLIENTE'),
            sa.Column('prefill_data', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column('submitted_data', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column('attachments', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('approved_by_user_id', sa.String(), nullable=True),
            sa.Column('client_ip', sa.String(length=80), nullable=True),
            sa.Column('user_agent', sa.String(length=500), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        )

    # 4. Create whatsapp_configs and whatsapp_logs tables
    if 'whatsapp_configs' not in existing_tables:
        op.create_table(
            'whatsapp_configs',
            sa.Column('id', sa.String(), primary_key=True),
            sa.Column('tenant_id', sa.String(), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False, index=True),
            sa.Column('session_name', sa.String(length=100), nullable=False, server_default='cerberus_default'),
            sa.Column('phone_number', sa.String(length=50), nullable=True),
            sa.Column('profile_name', sa.String(length=255), nullable=True),
            sa.Column('status', sa.String(length=40), nullable=False, server_default='DISCONNECTED'),
            sa.Column('message_template', sa.Text(), nullable=True),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('true')),
            sa.Column('last_connected_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        )

    if 'whatsapp_logs' not in existing_tables:
        op.create_table(
            'whatsapp_logs',
            sa.Column('id', sa.String(), primary_key=True),
            sa.Column('tenant_id', sa.String(), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False, index=True),
            sa.Column('action_key', sa.String(length=100), nullable=False, index=True),
            sa.Column('source_module', sa.String(length=100), nullable=False),
            sa.Column('source_entity_id', sa.String(), nullable=True),
            sa.Column('requested_by_user_id', sa.String(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
            sa.Column('requested_by_user_name', sa.String(length=255), nullable=False),
            sa.Column('recipient_phone', sa.String(length=50), nullable=False),
            sa.Column('message_body', sa.Text(), nullable=False),
            sa.Column('status', sa.String(length=30), nullable=False, server_default='PENDING'),
            sa.Column('error_message', sa.Text(), nullable=True),
            sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        )


def downgrade():
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)
    existing_tables = inspector.get_table_names()

    if 'whatsapp_logs' in existing_tables:
        op.drop_table('whatsapp_logs')
    if 'whatsapp_configs' in existing_tables:
        op.drop_table('whatsapp_configs')
    if 'customer_onboarding_links' in existing_tables:
        op.drop_table('customer_onboarding_links')

    cust_cols = {c['name'] for c in inspector.get_columns('customers')}
    if 'ficha_cadastral_updated_at' in cust_cols:
        op.drop_column('customers', 'ficha_cadastral_updated_at')
    if 'ficha_cadastral_data' in cust_cols:
        op.drop_column('customers', 'ficha_cadastral_data')
