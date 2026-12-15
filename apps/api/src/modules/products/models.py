import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey, Boolean, Text, Integer, UniqueConstraint, Numeric
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
from src.core.base import Base
import src.modules.suppliers.models

class Product(Base):
    __tablename__ = "products"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    
    codigo = Column(String(50), nullable=False, index=True)
    codigo_service = Column(Integer, nullable=True) # Inside ERP Service Code
    nome = Column(String(300), nullable=False)  # Aumentei de 255 para 300 caracteres
    descricao = Column(Text)
    
    tipo = Column(String(20), nullable=False) # EQUIPAMENTO, SERVICO
    finalidade = Column(String(20), nullable=False) # REVENDA, ATIVO
    
    unidade = Column(String(20))
    categoria = Column(String(100))
    marca = Column(String(100))
    fabricante = Column(String(100))
    modelo = Column(String(100))
    part_number = Column(String(100))
    
    ncm_codigo = Column(String(20), index=True)
    cest_codigo = Column(String(20), index=True)
    cmt_codigo = Column(String(20), index=True)
    nbs_codigo = Column(String(20), index=True)
    gtin = Column(String(20), nullable=True)
    unidade_tributavel = Column(String(20), nullable=True)
    fator_conversao_tributavel = Column(Numeric(15, 6), nullable=True, default=1)
    
    ativo = Column(Boolean, default=True)
    
    ultimo_preco_compra = Column(Numeric(15, 4), nullable=True)
    data_ultimo_preco = Column(DateTime(timezone=True), nullable=True)
    fornecedor_ultimo_preco_id = Column(String, ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True)
    
    # Reference Prices (from purchase budgets)
    vlr_referencia_revenda = Column(Numeric(18, 2), nullable=True)
    vlr_referencia_uso_consumo = Column(Numeric(18, 2), nullable=True)
    vlr_referencia_difal = Column(Numeric(18, 2), nullable=True)
    orcamento_referencia_revenda_id = Column(UUID(as_uuid=True), ForeignKey("purchase_budgets.id", ondelete="SET NULL"), nullable=True)
    orcamento_referencia_uso_consumo_id = Column(UUID(as_uuid=True), ForeignKey("purchase_budgets.id", ondelete="SET NULL"), nullable=True)
    data_atualizacao_revenda = Column(DateTime(timezone=True), nullable=True)
    data_atualizacao_uso_consumo = Column(DateTime(timezone=True), nullable=True)
    # Inside ERP Real-time Integration & Cache
    inside_last_sync_at = Column(DateTime(timezone=True), nullable=True)
    inside_cached_custo = Column(Numeric(15, 4), nullable=True)
    inside_cached_saldo = Column(Numeric(15, 4), nullable=True)
    inside_cached_preco = Column(Numeric(15, 4), nullable=True)
    inside_cached_raw = Column(JSONB, nullable=True)
    data_ultima_entrada = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    correlated_product_id = Column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)

    # Relationships
    company = relationship("Company")
    tenant = relationship("Tenant")
    suppliers = relationship("ProductSupplier", back_populates="product", cascade="all, delete-orphan")
    fornecedor_ultimo_preco = relationship("Supplier", foreign_keys=[fornecedor_ultimo_preco_id])
    inside_stocks = relationship("ProductInsideStock", back_populates="product", cascade="all, delete-orphan")
    correlated_product = relationship("Product", remote_side=[id], foreign_keys=[correlated_product_id], post_update=True)
    fiscal_evidences = relationship("ProductFiscalEvidence", back_populates="product", cascade="all, delete-orphan")


class ProductFiscalEvidence(Base):
    """Histórico e evidências da classificação fiscal NCM/NBS do produto."""
    __tablename__ = "product_fiscal_evidences"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)

    ncm_codigo = Column(String(20), nullable=True)
    nbs_codigo = Column(String(20), nullable=True)
    composicao = Column(Text, nullable=True)
    aplicacao = Column(Text, nullable=True)
    apresentacao = Column(String(200), nullable=True)
    modelo = Column(String(150), nullable=True)
    ficha_tecnica_url = Column(String(500), nullable=True)
    ato_solucao_consulta = Column(String(255), nullable=True)
    responsavel_validacao = Column(String(150), nullable=True)
    data_validacao = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(30), nullable=False, default="VALIDADO")  # VALIDADO, DIVERGENTE_FORNECEDOR, PENDENTE
    vigencia_inicio = Column(DateTime(timezone=True), default=func.now())
    vigencia_fim = Column(DateTime(timezone=True), nullable=True)
    observacoes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now())

    product = relationship("Product", back_populates="fiscal_evidences")


class ProductInsideStock(Base):
    __tablename__ = "product_inside_stocks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    empresa_erp = Column(String(50), nullable=False, index=True)
    tipo_estoque = Column(String(50), nullable=False, index=True)
    cod_estoque = Column(String(50), nullable=True)
    cod_produto_erp = Column(Integer, nullable=False, index=True)
    
    saldo = Column(Numeric(15, 4), default=0.0, nullable=False)
    custo = Column(Numeric(15, 4), default=0.0, nullable=False)
    preco = Column(Numeric(15, 4), default=0.0, nullable=False)
    data_ultima_entrada = Column(DateTime(timezone=True), nullable=True)
    last_sync_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    raw_data = Column(JSONB, nullable=True)

    __table_args__ = (
        UniqueConstraint('product_id', 'empresa_erp', 'tipo_estoque', name='uq_product_inside_stock_emp_tipo'),
    )

    product = relationship("Product", back_populates="inside_stocks")


class ProductSupplier(Base):
    __tablename__ = "product_suppliers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id = Column(String, ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True)
    
    codigo_externo = Column(String(100), nullable=False)
    unidade = Column(String(20), nullable=False)
    fator_conversao = Column(String, nullable=False) # Guardaremos como string decimal ou converteremos para Numeric
    
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    # Constraints: The same supplier cannot have two items with the exact same external code
    __table_args__ = (
        UniqueConstraint('supplier_id', 'codigo_externo', name='uq_supplier_codigo_externo'),
    )

    product = relationship("Product", back_populates="suppliers")
    supplier = relationship("Supplier")

