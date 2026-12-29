"""deduplicate opportunity_kit_items

Revision ID: b2c3d4e5f630
Revises: a1b2c3d4e629
Create Date: 2026-12-29 12:55:00.000000

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy.orm import Session


# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f630'
down_revision: Union[str, None] = 'a1b2c3d4e629'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    session = Session(bind=bind)
    try:
        from src.modules.opportunity_kits.service import OpportunityKitService
        svc = OpportunityKitService(session)
        svc.deduplicate_kit_items()
        session.flush()
    except Exception:
        # Fallback pure SQL deduplication if ORM models fail in migration context
        op.execute("""
            DELETE FROM opportunity_kit_items a
            USING opportunity_kit_items b
            WHERE a.id::text > b.id::text
              AND a.kit_id = b.kit_id
              AND COALESCE(a.tipo_item, '') = COALESCE(b.tipo_item, '')
              AND COALESCE(a.product_id::text, '') = COALESCE(b.product_id::text, '')
              AND COALESCE(a.own_service_id::text, '') = COALESCE(b.own_service_id::text, '')
              AND COALESCE(a.hst_service_id::text, '') = COALESCE(b.hst_service_id::text, '')
              AND COALESCE(a.descricao_item, '') = COALESCE(b.descricao_item, '')
              AND COALESCE(a.quantidade_no_kit, 0) = COALESCE(b.quantidade_no_kit, 0);
        """)


def downgrade() -> None:
    pass
