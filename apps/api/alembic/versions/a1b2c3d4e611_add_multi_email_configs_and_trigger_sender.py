"""add multi email configs and trigger sender selection

Revision ID: a1b2c3d4e611
Revises: a1b2c3d4e610
Create Date: 2026-12-01 10:25:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e611"
down_revision: Union[str, None] = "a1b2c3d4e610"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. EmailConfig: friendly label + is_default flag for multi-account support per tenant
    op.add_column("email_configs", sa.Column("account_label", sa.String(length=120), nullable=True))
    op.add_column(
        "email_configs",
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )

    # Backfill existing email_configs: set account_label = sender_name and mark oldest active config per tenant as default
    op.execute(
        """
        UPDATE email_configs
        SET account_label = sender_name
        WHERE account_label IS NULL;
        """
    )
    op.execute(
        """
        WITH ranked AS (
            SELECT id,
                   ROW_NUMBER() OVER (
                       PARTITION BY tenant_id
                       ORDER BY is_active DESC, created_at ASC
                   ) AS rn
            FROM email_configs
        )
        UPDATE email_configs ec
        SET is_default = TRUE
        FROM ranked r
        WHERE ec.id = r.id AND r.rn = 1;
        """
    )

    # 2. EmailTrigger: optional foreign key to choose which EmailConfig sends this trigger
    op.add_column(
        "email_triggers",
        sa.Column("email_config_id", sa.String(), nullable=True),
    )
    op.create_index(
        "ix_email_triggers_email_config_id",
        "email_triggers",
        ["email_config_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_email_triggers_email_config_id",
        "email_triggers",
        "email_configs",
        ["email_config_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # 3. EmailLog: audit which EmailConfig / sender_email dispatched the email
    op.add_column(
        "email_logs",
        sa.Column("email_config_id", sa.String(), nullable=True),
    )
    op.add_column(
        "email_logs",
        sa.Column("sender_email", sa.String(length=255), nullable=True),
    )
    op.create_index(
        "ix_email_logs_email_config_id",
        "email_logs",
        ["email_config_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_email_logs_email_config_id",
        "email_logs",
        "email_configs",
        ["email_config_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_email_logs_email_config_id", "email_logs", type_="foreignkey")
    op.drop_index("ix_email_logs_email_config_id", table_name="email_logs")
    op.drop_column("email_logs", "sender_email")
    op.drop_column("email_logs", "email_config_id")

    op.drop_constraint("fk_email_triggers_email_config_id", "email_triggers", type_="foreignkey")
    op.drop_index("ix_email_triggers_email_config_id", table_name="email_triggers")
    op.drop_column("email_triggers", "email_config_id")

    op.drop_column("email_configs", "is_default")
    op.drop_column("email_configs", "account_label")
