"""add homologacao role

Revision ID: a1b2c3d4e626
Revises: a1b2c3d4e625
Create Date: 2026-12-21 10:10:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e626'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e625'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("COMMIT")
    connection = op.get_bind()
    result = connection.execute(sa.text(
        "SELECT 1 FROM pg_enum "
        "JOIN pg_type ON pg_enum.enumtypid = pg_type.oid "
        "WHERE pg_type.typname = 'userroleenum' AND enumlabel = 'HOMOLOGACAO'"
    )).fetchone()
    if not result:
        connection.execute(sa.text("ALTER TYPE userroleenum ADD VALUE 'HOMOLOGACAO'"))


def downgrade() -> None:
    """Downgrade schema."""
    pass
