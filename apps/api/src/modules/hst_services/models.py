import uuid
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from src.core.base import Base


class HstService(Base):
    """Serviço padrão da Grade de Mão de Obra de Instalação (HST) com valor de venda fixo."""

    __tablename__ = "hst_services"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True)

    categoria = Column(String(120), nullable=False, index=True)
    nome = Column(String(255), nullable=False)
    unidade = Column(String(30), nullable=False, default="un.")
    minutos_un = Column(Numeric(10, 2), nullable=False, default=0)
    hst_un = Column(Numeric(10, 4), nullable=False, default=0)
    equipe = Column(String(120), nullable=True)
    origem_quantidade = Column(String(255), nullable=True)

    custo_proprio = Column(Numeric(15, 2), nullable=False, default=0)
    compra_alvo = Column(Numeric(15, 2), nullable=False, default=0)
    teto_compra = Column(Numeric(15, 2), nullable=False, default=0)
    valor_venda = Column(Numeric(15, 2), nullable=False, default=0)

    ativo = Column(Boolean, nullable=False, default=True)
    observacao = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("tenant_id", "categoria", "nome", name="uq_hst_services_tenant_cat_nome"),
    )
