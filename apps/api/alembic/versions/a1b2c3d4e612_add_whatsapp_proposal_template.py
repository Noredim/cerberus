"""add whatsapp proposal message template

Revision ID: a1b2c3d4e612
Revises: a1b2c3d4e611
Create Date: 2026-12-01 11:32:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e612"
down_revision: Union[str, None] = "a1b2c3d4e611"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULT_PROPOSAL_TEMPLATE = (
    "Olá, *{{cliente}}*! 👋\n\n"
    "Segue em anexo a sua *Proposta Comercial Nº {{numero_proposta}}* elaborada pela equipe *{{equipe_venda}}*.\n\n"
    "💼 *Consultor responsável:* {{vendedor}}\n"
    "💰 *Resumo comercial:* {{valor_total}}\n\n"
    "Ficamos à disposição para esclarecer qualquer dúvida e avançarmos com a aprovação!"
)


def upgrade() -> None:
    op.add_column("whatsapp_configs", sa.Column("proposal_message_template", sa.Text(), nullable=True))
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "UPDATE whatsapp_configs SET proposal_message_template = :tpl WHERE proposal_message_template IS NULL"
        ),
        {"tpl": DEFAULT_PROPOSAL_TEMPLATE},
    )


def downgrade() -> None:
    op.drop_column("whatsapp_configs", "proposal_message_template")
