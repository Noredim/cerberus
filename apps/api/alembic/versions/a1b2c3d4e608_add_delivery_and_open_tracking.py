"""add delivery receipt, bounce and link open tracking columns

Revision ID: a1b2c3d4e608
Revises: a1b2c3d4e607
Create Date: 2026-11-27 15:25:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector


revision = 'a1b2c3d4e608'
down_revision = 'a1b2c3d4e607'
branch_labels = None
depends_on = None


def upgrade():
    # Allow ALTER TYPE ADD VALUE inside Postgres
    op.execute("ALTER TYPE emailstatusenum ADD VALUE IF NOT EXISTS 'BOUNCED'")

    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)

    # 1. whatsapp_logs delivery receipt columns
    wa_cols = {c['name'] for c in inspector.get_columns('whatsapp_logs')}
    if 'external_message_id' not in wa_cols:
        op.add_column('whatsapp_logs', sa.Column('external_message_id', sa.String(length=120), nullable=True))
        op.create_index('ix_whatsapp_logs_external_message_id', 'whatsapp_logs', ['external_message_id'])
    if 'resolved_jid' not in wa_cols:
        op.add_column('whatsapp_logs', sa.Column('resolved_jid', sa.String(length=120), nullable=True))
    if 'delivery_status' not in wa_cols:
        op.add_column('whatsapp_logs', sa.Column('delivery_status', sa.String(length=30), nullable=False, server_default='PENDING'))
    if 'delivered_at' not in wa_cols:
        op.add_column('whatsapp_logs', sa.Column('delivered_at', sa.DateTime(timezone=True), nullable=True))
    if 'read_at' not in wa_cols:
        op.add_column('whatsapp_logs', sa.Column('read_at', sa.DateTime(timezone=True), nullable=True))

    # 2. email_logs smtp_message_id column
    em_cols = {c['name'] for c in inspector.get_columns('email_logs')}
    if 'smtp_message_id' not in em_cols:
        op.add_column('email_logs', sa.Column('smtp_message_id', sa.String(length=255), nullable=True))
        op.create_index('ix_email_logs_smtp_message_id', 'email_logs', ['smtp_message_id'])

    # 3. customer_onboarding_links log refs and open tracking
    ob_cols = {c['name'] for c in inspector.get_columns('customer_onboarding_links')}
    if 'whatsapp_log_id' not in ob_cols:
        op.add_column('customer_onboarding_links', sa.Column('whatsapp_log_id', sa.String(), nullable=True))
    if 'email_log_id' not in ob_cols:
        op.add_column('customer_onboarding_links', sa.Column('email_log_id', sa.String(), nullable=True))
    if 'first_opened_at' not in ob_cols:
        op.add_column('customer_onboarding_links', sa.Column('first_opened_at', sa.DateTime(timezone=True), nullable=True))
    if 'last_opened_at' not in ob_cols:
        op.add_column('customer_onboarding_links', sa.Column('last_opened_at', sa.DateTime(timezone=True), nullable=True))
    if 'open_count' not in ob_cols:
        op.add_column('customer_onboarding_links', sa.Column('open_count', sa.Integer(), nullable=False, server_default='0'))


def downgrade():
    conn = op.get_bind()
    inspector = Inspector.from_engine(conn)

    ob_cols = {c['name'] for c in inspector.get_columns('customer_onboarding_links')}
    for col in ('open_count', 'last_opened_at', 'first_opened_at', 'email_log_id', 'whatsapp_log_id'):
        if col in ob_cols:
            op.drop_column('customer_onboarding_links', col)

    em_cols = {c['name'] for c in inspector.get_columns('email_logs')}
    if 'smtp_message_id' in em_cols:
        op.drop_index('ix_email_logs_smtp_message_id', table_name='email_logs')
        op.drop_column('email_logs', 'smtp_message_id')

    wa_cols = {c['name'] for c in inspector.get_columns('whatsapp_logs')}
    if 'external_message_id' in wa_cols:
        op.drop_index('ix_whatsapp_logs_external_message_id', table_name='whatsapp_logs')
    for col in ('read_at', 'delivered_at', 'delivery_status', 'resolved_jid', 'external_message_id'):
        if col in wa_cols:
            op.drop_column('whatsapp_logs', col)
