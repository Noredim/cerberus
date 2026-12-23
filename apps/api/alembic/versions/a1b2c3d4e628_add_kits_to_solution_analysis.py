"""add kits columns to solution_analysis_items

Revision ID: a1b2c3d4e628
Revises: a1b2c3d4e627
Create Date: 2026-12-23 09:45:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'a1b2c3d4e628'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e627'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('solution_analysis_items', sa.Column('kit_a_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('opportunity_kits.id', ondelete='SET NULL'), nullable=True))
    op.add_column('solution_analysis_items', sa.Column('kit_b_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('opportunity_kits.id', ondelete='SET NULL'), nullable=True))
    op.add_column('solution_analysis_items', sa.Column('kit_c_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('opportunity_kits.id', ondelete='SET NULL'), nullable=True))


def downgrade() -> None:
    op.drop_column('solution_analysis_items', 'kit_c_id')
    op.drop_column('solution_analysis_items', 'kit_b_id')
    op.drop_column('solution_analysis_items', 'kit_a_id')
