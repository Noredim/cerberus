import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey, Boolean, Numeric, Integer
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
from src.core.base import Base
import src.modules.payment_methods.models

class PurchaseBudget(Base):
    __tablename__ = "purchase_budgets"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    sales_budget_id = Column(UUID(as_uuid=True), ForeignKey("sales_budgets.id", ondelete="SET NULL"), nullable=True, index=True)
    licitacao_id = Column(UUID(as_uuid=True), ForeignKey("licitacoes.id", ondelete="SET NULL"), nullable=True, index=True)
    
    supplier_id = Column(String, ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True)
    forma_pagamento_id = Column(UUID(as_uuid=True), ForeignKey("formas_pagamento.id", ondelete="SET NULL"), nullable=True)
    data_vencimento_inicial = Column(DateTime(timezone=True), nullable=True)
    forma_pagamento_snapshot = Column(JSONB, nullable=True)

    data_orcamento = Column(DateTime(timezone=True), nullable=False, default=func.now())
    validade = Column(DateTime(timezone=True), nullable=True)
    numero_orcamento = Column(String(50), nullable=True)
    vendedor_nome = Column(String(100), nullable=True)
    vendedor_telefone = Column(String(50), nullable=True)
    vendedor_email = Column(String(100), nullable=True)
    
    tipo_orcamento = Column(String(50), nullable=False) # 'REVENDA', 'ATIVO_IMOBILIZADO_USO_CONSUMO'
    frete_tipo = Column(String(10), nullable=False) # 'CIF', 'FOB'
    frete_percent = Column(Numeric(10, 4), nullable=False, default=0)
    ipi_calculado = Column(Boolean, nullable=False, default=False)
    dolar_orcamento = Column(Boolean, nullable=False, default=False)
    valor_conversao = Column(Numeric(15, 4), nullable=True)
    
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    # Relationships
    supplier = relationship("Supplier")
    forma_pagamento = relationship("FormaPagamento")
    sales_budget = relationship("SalesBudget")
    licitacao = relationship("Licitacao", back_populates="purchase_budgets")
    items = relationship("PurchaseBudgetItem", back_populates="budget", cascade="all, delete-orphan")
    negotiations = relationship("PurchaseBudgetNegotiation", back_populates="budget", cascade="all, delete-orphan")
    linked_sales_budgets = relationship("SalesBudgetPurchaseBudget", back_populates="purchase_budget", cascade="all, delete-orphan")

    @property
    def linked_sales_budget_ids(self):
        ids = [link.sales_budget_id for link in self.linked_sales_budgets] if self.linked_sales_budgets else []
        if self.sales_budget_id and self.sales_budget_id not in ids:
            ids.append(self.sales_budget_id)
        return ids

    @property
    def supplier_nome_fantasia(self):
        if self.supplier:
            return self.supplier.nome_fantasia or self.supplier.razao_social or self.vendedor_nome or "FORNECEDOR"
        return self.vendedor_nome or "FORNECEDOR"

    @property
    def supplier_cnpj(self):
        return self.supplier.cnpj if self.supplier else None

    @property
    def valor_total(self):
        return sum(item.total_item for item in self.items) if self.items else 0


class PurchaseBudgetItem(Base):
    __tablename__ = "purchase_budget_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    budget_id = Column(UUID(as_uuid=True), ForeignKey("purchase_budgets.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    
    codigo_fornecedor = Column(String(100), nullable=True)
    ncm = Column(String(20), nullable=True)
    quantidade = Column(Numeric(15, 4), nullable=False, default=1)
    valor_unitario = Column(Numeric(15, 4), nullable=False, default=0)
    valor_unitario_dolar = Column(Numeric(15, 4), nullable=True)
    
    frete_percent = Column(Numeric(10, 4), nullable=False, default=0)
    frete_valor = Column(Numeric(15, 4), nullable=False, default=0)
    
    ipi_percent = Column(Numeric(10, 4), nullable=False, default=0)
    ipi_valor = Column(Numeric(15, 4), nullable=False, default=0)
    
    icms_percent = Column(Numeric(10, 4), nullable=False, default=0)
    difal_unitario = Column(Numeric(15, 4), nullable=False, default=0.0)
    st_unitario = Column(Numeric(15, 4), nullable=False, default=0.0)

    # Estimativas IBS/CBS (Fase 3)
    cbs_estimado = Column(Numeric(15, 4), nullable=False, default=0)
    ibs_uf_estimado = Column(Numeric(15, 4), nullable=False, default=0)
    ibs_mun_estimado = Column(Numeric(15, 4), nullable=False, default=0)
    credito_cbs_estimado = Column(Numeric(15, 4), nullable=False, default=0)
    credito_ibs_estimado = Column(Numeric(15, 4), nullable=False, default=0)
    custo_liquido_estimado = Column(Numeric(15, 4), nullable=False, default=0)
    
    total_item = Column(Numeric(15, 4), nullable=False, default=0)

    # Relationships
    budget = relationship("PurchaseBudget", back_populates="items")
    product = relationship("Product")
    negotiation_items = relationship("PurchaseBudgetNegotiationItem", back_populates="budget_item", cascade="all, delete-orphan")

    @property
    def product_nome(self):
        return self.product.nome if self.product else None

    @property
    def product_codigo(self):
        return self.product.codigo if self.product else None


class PurchaseBudgetNegotiation(Base):
    __tablename__ = "purchase_budget_negotiations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    budget_id = Column(UUID(as_uuid=True), ForeignKey("purchase_budgets.id", ondelete="CASCADE"), nullable=False, index=True)
    
    data_negociacao = Column(DateTime(timezone=True), nullable=False, default=func.now())
    desconto_percent = Column(Numeric(10, 4), nullable=True, default=0) # Geral
    
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    # Relationships
    budget = relationship("PurchaseBudget", back_populates="negotiations")
    items = relationship("PurchaseBudgetNegotiationItem", back_populates="negotiation", cascade="all, delete-orphan")


class PurchaseBudgetNegotiationItem(Base):
    __tablename__ = "purchase_budget_negotiation_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    negotiation_id = Column(UUID(as_uuid=True), ForeignKey("purchase_budget_negotiations.id", ondelete="CASCADE"), nullable=False, index=True)
    budget_item_id = Column(UUID(as_uuid=True), ForeignKey("purchase_budget_items.id", ondelete="CASCADE"), nullable=False, index=True)
    
    valor_original = Column(Numeric(15, 4), nullable=False, default=0)
    desconto_percent = Column(Numeric(10, 4), nullable=True, default=0)
    valor_final = Column(Numeric(15, 4), nullable=False, default=0)

    # Relationships
    negotiation = relationship("PurchaseBudgetNegotiation", back_populates="items")
    budget_item = relationship("PurchaseBudgetItem", back_populates="negotiation_items")
