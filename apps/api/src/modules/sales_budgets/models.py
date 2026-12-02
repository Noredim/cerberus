import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey, Boolean, Numeric, Text, Integer
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
from src.core.base import Base
import src.modules.professionals.models
import src.modules.payment_methods.models
import src.modules.purchase_budgets.models


class SalesBudget(Base):
    __tablename__ = "sales_budgets"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id = Column(String, ForeignKey("customers.id", ondelete="CASCADE"), nullable=True, index=True)
    cliente_nome_avulso = Column(String(255), nullable=True)
    vendedor_id = Column(String, ForeignKey("professionals.id", ondelete="SET NULL"), nullable=True, index=True)
    forma_pagamento_id = Column(UUID(as_uuid=True), ForeignKey("formas_pagamento.id", ondelete="SET NULL"), nullable=True, index=True)
    data_vencimento_inicial = Column(DateTime(timezone=True), nullable=True)
    forma_pagamento_snapshot = Column(JSONB, nullable=True)
    commercial_policy_id = Column(UUID(as_uuid=True), ForeignKey("company_commercial_policies.id", ondelete="SET NULL"), nullable=True, index=True)
    sales_team_id = Column(UUID(as_uuid=True), ForeignKey("company_sales_teams.id", ondelete="SET NULL"), nullable=True, index=True)
    proposal_custom_groupings = Column(JSONB, nullable=True, default=list)

    numero_orcamento = Column(String(50), nullable=True)
    titulo = Column(String(255), nullable=False)
    observacoes = Column(Text, nullable=True)
    data_orcamento = Column(DateTime(timezone=True), nullable=False, default=func.now())
    status = Column(String(40), nullable=False, default="EM_LANCAMENTO")
    versao = Column(Integer, nullable=False, default=1)
    valor_total = Column(Numeric(15, 4), nullable=False, default=0.0)
    usar_produtos_gerais = Column(Boolean, nullable=False, default=True)

    # ── Sale tab defaults ──
    markup_padrao = Column(Numeric(10, 4), nullable=False, default=1.0)
    perc_despesa_adm = Column(Numeric(6, 4), nullable=False, default=0)
    perc_comissao = Column(Numeric(6, 4), nullable=False, default=0)
    tipo_comissionamento = Column(String(50), nullable=False, default="TRADICIONAL")
    perc_dsr = Column(Numeric(6, 4), nullable=False, default=0.0)
    perc_fgts = Column(Numeric(6, 4), nullable=False, default=0.0)
    perc_inss = Column(Numeric(6, 4), nullable=False, default=0.0)
    perc_demais_incidencias = Column(Numeric(6, 4), nullable=False, default=0.0)
    perc_despesa_operacional = Column(Numeric(6, 4), nullable=False, default=0.0)
    perc_frete_venda = Column(Numeric(6, 4), nullable=False, default=0)
    perc_pis = Column(Numeric(6, 4), nullable=False, default=0)
    perc_cofins = Column(Numeric(6, 4), nullable=False, default=0)
    perc_csll = Column(Numeric(6, 4), nullable=False, default=0)
    perc_irpj = Column(Numeric(6, 4), nullable=False, default=0)
    perc_iss = Column(Numeric(6, 4), nullable=False, default=0)
    perc_icms_interno = Column(Numeric(6, 4), nullable=False, default=0)
    perc_icms_externo = Column(Numeric(6, 4), nullable=False, default=0)

    # Venda margin factors (markup)
    venda_markup_produtos = Column(Numeric(10, 4), nullable=False, default=1.0)
    venda_markup_servicos = Column(Numeric(10, 4), nullable=False, default=1.0)
    venda_markup_instalacao = Column(Numeric(10, 4), nullable=False, default=1.0)
    venda_markup_manutencao = Column(Numeric(10, 4), nullable=False, default=1.0)
    venda_havera_manutencao = Column(Boolean, nullable=False, default=False)
    venda_qtd_meses_manutencao = Column(Integer, nullable=False, default=0)

    # ── Rental/Comodato tab defaults ──
    prazo_contrato_meses = Column(Integer, nullable=False, default=36)
    prazo_instalacao_meses = Column(Integer, nullable=False, default=1)
    taxa_juros_mensal = Column(Numeric(10, 6), nullable=False, default=0)
    taxa_manutencao_anual = Column(Numeric(6, 4), nullable=False, default=5)
    tipo_receita_rental = Column(String(50), nullable=False, default="LOCACAO_PURA")
    fator_margem_padrao = Column(Numeric(6, 4), nullable=False, default=1)
    fator_manutencao_padrao = Column(Numeric(6, 4), nullable=False, default=1)
    perc_instalacao_padrao = Column(Numeric(6, 4), nullable=False, default=0)
    perc_comissao_rental = Column(Numeric(6, 4), nullable=False, default=0)
    perc_pis_rental = Column(Numeric(6, 4), nullable=False, default=0)
    perc_cofins_rental = Column(Numeric(6, 4), nullable=False, default=0)
    perc_csll_rental = Column(Numeric(6, 4), nullable=False, default=0)
    perc_irpj_rental = Column(Numeric(6, 4), nullable=False, default=0)
    perc_iss_rental = Column(Numeric(6, 4), nullable=False, default=0)
    perc_comissao_diretoria = Column(Numeric(6, 4), nullable=False, default=0)

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    # ── Inside ERP Sync Tracking ──
    inside_orcamento_id = Column(Integer, nullable=True, index=True)
    inside_cliente_id = Column(Integer, nullable=True)
    inside_prospect_id = Column(Integer, nullable=True)
    inside_synced_at = Column(DateTime(timezone=True), nullable=True)
    inside_last_error = Column(Text, nullable=True)

    # Relationships
    company = relationship("Company")
    customer = relationship("Customer")
    vendedor = relationship("Professional")
    forma_pagamento = relationship("FormaPagamento")
    items = relationship("SalesBudgetItem", back_populates="budget", cascade="all, delete-orphan")
    rental_items = relationship("RentalBudgetItem", back_populates="budget", cascade="all, delete-orphan")
    responsaveis = relationship("SalesBudgetResponsavel", back_populates="budget", cascade="all, delete-orphan")
    history = relationship("SalesBudgetHistory", back_populates="budget", cascade="all, delete-orphan", order_by="SalesBudgetHistory.data_movimentacao.desc()")
    approvals = relationship("SalesBudgetApproval", back_populates="budget", cascade="all, delete-orphan")
    commercial_policy = relationship("CommercialPolicy")
    sales_team = relationship("SalesTeam")
    linked_purchase_budgets = relationship("SalesBudgetPurchaseBudget", back_populates="sales_budget", cascade="all, delete-orphan")
    onboarding_links = relationship("CustomerOnboardingLink", back_populates="budget", cascade="all, delete-orphan", order_by="CustomerOnboardingLink.created_at.desc()")


class SalesBudgetPurchaseBudget(Base):
    __tablename__ = "sales_budget_purchase_budgets"

    sales_budget_id = Column(UUID(as_uuid=True), ForeignKey("sales_budgets.id", ondelete="CASCADE"), primary_key=True, index=True)
    purchase_budget_id = Column(UUID(as_uuid=True), ForeignKey("purchase_budgets.id", ondelete="CASCADE"), primary_key=True, index=True)
    created_at = Column(DateTime(timezone=True), default=func.now())

    sales_budget = relationship("SalesBudget", back_populates="linked_purchase_budgets")
    purchase_budget = relationship("PurchaseBudget", back_populates="linked_sales_budgets")


class SalesBudgetResponsavel(Base):
    __tablename__ = "sales_budget_responsaveis"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    budget_id = Column(UUID(as_uuid=True), ForeignKey("sales_budgets.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    budget = relationship("SalesBudget", back_populates="responsaveis")
    user = relationship("User")


class SalesBudgetItem(Base):
    __tablename__ = "sales_budget_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    budget_id = Column(UUID(as_uuid=True), ForeignKey("sales_budgets.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    opportunity_kit_id = Column(UUID(as_uuid=True), ForeignKey("opportunity_kits.id", ondelete="SET NULL"), nullable=True, index=True)

    tipo_item = Column(String(30), nullable=False)  # MERCADORIA, SERVICO_INSTALACAO, SERVICO_MANUTENCAO
    descricao_servico = Column(String(255), nullable=True)
    usa_parametros_padrao = Column(Boolean, nullable=False, default=True)

    # Cost & sale
    custo_unit_base = Column(Numeric(15, 4), nullable=False, default=0)
    markup = Column(Numeric(10, 4), nullable=False, default=1.0)
    venda_unit = Column(Numeric(15, 4), nullable=False, default=0)

    # Freight
    perc_frete_venda = Column(Numeric(6, 4), nullable=False, default=0)
    frete_venda_unit = Column(Numeric(15, 4), nullable=False, default=0)

    # Federal taxes
    perc_pis = Column(Numeric(6, 4), nullable=False, default=0)
    pis_unit = Column(Numeric(15, 4), nullable=False, default=0)
    perc_cofins = Column(Numeric(6, 4), nullable=False, default=0)
    cofins_unit = Column(Numeric(15, 4), nullable=False, default=0)
    perc_csll = Column(Numeric(6, 4), nullable=False, default=0)
    csll_unit = Column(Numeric(15, 4), nullable=False, default=0)
    perc_irpj = Column(Numeric(6, 4), nullable=False, default=0)
    irpj_unit = Column(Numeric(15, 4), nullable=False, default=0)

    # ICMS (merchandise only)
    perc_icms = Column(Numeric(6, 4), nullable=False, default=0)
    icms_unit = Column(Numeric(15, 4), nullable=False, default=0)
    tem_st = Column(Boolean, nullable=False, default=False)
    icms_abatido_unit = Column(Numeric(15, 4), nullable=False, default=0)

    # ISS (services only)
    perc_iss = Column(Numeric(6, 4), nullable=False, default=0)
    iss_unit = Column(Numeric(15, 4), nullable=False, default=0)

    # Administrative & commission
    perc_despesa_adm = Column(Numeric(6, 4), nullable=False, default=0)
    despesa_adm_unit = Column(Numeric(15, 4), nullable=False, default=0)
    perc_comissao = Column(Numeric(6, 4), nullable=False, default=0)
    comissao_unit = Column(Numeric(15, 4), nullable=False, default=0)
    dsr_unit = Column(Numeric(15, 4), nullable=False, default=0.0)
    fgts_unit = Column(Numeric(15, 4), nullable=False, default=0.0)
    inss_unit = Column(Numeric(15, 4), nullable=False, default=0.0)
    demais_incidencias_unit = Column(Numeric(15, 4), nullable=False, default=0.0)
    despesa_operacional_unit = Column(Numeric(15, 4), nullable=False, default=0.0)

    # Result
    lucro_unit = Column(Numeric(15, 4), nullable=False, default=0)
    margem_unit = Column(Numeric(10, 4), nullable=False, default=0)
    quantidade = Column(Numeric(15, 4), nullable=False, default=1)
    total_venda = Column(Numeric(15, 4), nullable=False, default=0)

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    # Relationships
    budget = relationship("SalesBudget", back_populates="items")
    product = relationship("Product")
    opportunity_kit = relationship("OpportunityKit")

    @property
    def product_nome(self):
        if self.opportunity_kit:
            return f"Kit: {self.opportunity_kit.nome_kit or 'Personalizado'}"
        return self.product.nome if self.product else self.descricao_servico

    @property
    def product_codigo(self):
        if self.opportunity_kit:
            return "KIT-GLOBAL"
        return self.product.codigo if self.product else None


class RentalBudgetItem(Base):
    """Item de Locação / Comodato — ativo adquirido para projeto de locação."""
    __tablename__ = "rental_budget_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    budget_id = Column(UUID(as_uuid=True), ForeignKey("sales_budgets.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    opportunity_kit_id = Column(UUID(as_uuid=True), ForeignKey("opportunity_kits.id", ondelete="SET NULL"), nullable=True, index=True)
    
    custo_op_mensal_kit = Column(Numeric(15, 4), nullable=True)
    
    is_kit_instalacao = Column(Boolean, nullable=False, default=False)
    tipo_contrato_kit = Column(String(50), nullable=True)
    kit_taxa_juros_mensal = Column(Numeric(15, 6), nullable=True)
    kit_custo_produtos = Column(Numeric(15, 4), nullable=True)
    kit_custo_servicos = Column(Numeric(15, 4), nullable=True)
    
    kit_pis = Column(Numeric(6, 4), nullable=True)
    kit_cofins = Column(Numeric(6, 4), nullable=True)
    kit_csll = Column(Numeric(6, 4), nullable=True)
    kit_irpj = Column(Numeric(6, 4), nullable=True)
    kit_iss = Column(Numeric(6, 4), nullable=True)

    # Kit calculated override values — persisted to survive reloads without re-fetching kit financials
    kit_vlt_manut = Column(Numeric(15, 4), nullable=True)
    kit_valor_mensal = Column(Numeric(15, 4), nullable=True)
    kit_valor_impostos = Column(Numeric(15, 4), nullable=True)
    kit_receita_liquida = Column(Numeric(15, 4), nullable=True)
    kit_lucro_mensal = Column(Numeric(15, 4), nullable=True)
    kit_margem = Column(Numeric(10, 4), nullable=True)
    kit_faturamento_separado = Column(Boolean, nullable=True, default=False)
    
    # Grid Detailed Fields Snapshot
    kit_investimento_total = Column(Numeric(15, 4), nullable=True)
    kit_comissao = Column(Numeric(15, 4), nullable=True)
    kit_perc_comissao = Column(Numeric(6, 4), nullable=True)
    kit_despesas_adm = Column(Numeric(15, 4), nullable=True)
    kit_perc_despesas_adm = Column(Numeric(6, 4), nullable=True)
    kit_vlr_instal_calc = Column(Numeric(15, 4), nullable=True)
    kit_parcela_locacao = Column(Numeric(15, 4), nullable=True)
    kit_venda_unit_monitoramento = Column(Numeric(15, 4), nullable=True)
    kit_comissionamento_detalhado = Column(JSONB, nullable=True)

    quantidade = Column(Numeric(15, 4), nullable=False, default=1)

    # ── Acquisition cost breakdown ──
    custo_aquisicao_unit = Column(Numeric(15, 4), nullable=False, default=0)  # Base product price
    ipi_unit = Column(Numeric(15, 4), nullable=False, default=0)
    frete_unit = Column(Numeric(15, 4), nullable=False, default=0)
    icms_st_unit = Column(Numeric(15, 4), nullable=False, default=0)
    difal_unit = Column(Numeric(15, 4), nullable=False, default=0)
    custo_total_aquisicao = Column(Numeric(15, 4), nullable=False, default=0)  # Sum of all above

    # ── Contract terms ──
    prazo_contrato = Column(Integer, nullable=False, default=36)
    usa_taxa_manut_padrao = Column(Boolean, nullable=False, default=True)
    taxa_manutencao_anual_item = Column(Numeric(6, 4), nullable=True)

    # ── Item specific installation (mutually exclusive) ──
    perc_instalacao_item = Column(Numeric(6, 4), nullable=True)
    valor_instalacao_item = Column(Numeric(15, 4), nullable=True)

    # ── Monthly cost structure ──
    custo_manut_mensal = Column(Numeric(15, 4), nullable=False, default=0)
    custo_total_mensal = Column(Numeric(15, 4), nullable=False, default=0)

    # ── Revenue (Price formula) ──
    fator_margem = Column(Numeric(10, 4), nullable=False, default=1)
    valor_venda_equipamento = Column(Numeric(15, 4), nullable=False, default=0)
    parcela_locacao = Column(Numeric(15, 4), nullable=False, default=0)
    manutencao_locacao = Column(Numeric(15, 4), nullable=False, default=0)
    valor_mensal = Column(Numeric(15, 4), nullable=False, default=0)

    # ── Taxes on revenue ──
    perc_impostos_total = Column(Numeric(6, 4), nullable=False, default=0)
    impostos_mensal = Column(Numeric(15, 4), nullable=False, default=0)
    receita_liquida_mensal = Column(Numeric(15, 4), nullable=False, default=0)

    # ── Commission ──
    perc_comissao = Column(Numeric(6, 4), nullable=False, default=0)
    comissao_mensal = Column(Numeric(15, 4), nullable=False, default=0)
    dsr_mensal = Column(Numeric(15, 4), nullable=False, default=0.0)
    fgts_mensal = Column(Numeric(15, 4), nullable=False, default=0.0)
    inss_mensal = Column(Numeric(15, 4), nullable=False, default=0.0)
    demais_incidencias_mensal = Column(Numeric(15, 4), nullable=False, default=0.0)
    despesa_operacional_mensal = Column(Numeric(15, 4), nullable=False, default=0.0)

    # ── Result ──
    lucro_mensal = Column(Numeric(15, 4), nullable=False, default=0)
    margem = Column(Numeric(10, 4), nullable=False, default=0)

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    # Relationships
    budget = relationship("SalesBudget", back_populates="rental_items")
    product = relationship("Product")
    opportunity_kit = relationship("OpportunityKit")

    @property
    def product_nome(self):
        if self.opportunity_kit:
            return f"Kit: {self.opportunity_kit.nome_kit or 'Personalizado'}"
        return self.product.nome if self.product else None

    @property
    def product_codigo(self):
        if self.opportunity_kit:
            return "KIT-GLOBAL"
        return self.product.codigo if self.product else None


class SalesBudgetHistory(Base):
    __tablename__ = "sales_budget_history"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sales_budget_id = Column(UUID(as_uuid=True), ForeignKey("sales_budgets.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(String, nullable=False)
    versao = Column(Integer, nullable=False)
    status_anterior = Column(String, nullable=False)
    status_novo = Column(String, nullable=False)
    usuario_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    cargo_usuario = Column(String, nullable=True)
    descricao = Column(Text, nullable=False)
    diff_changes = Column(JSONB, nullable=True)
    data_movimentacao = Column(DateTime(timezone=True), default=func.now(), nullable=False)

    budget = relationship("SalesBudget", back_populates="history")
    usuario = relationship("User")


class SalesBudgetApproval(Base):
    __tablename__ = "sales_budget_approvals"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sales_budget_id = Column(UUID(as_uuid=True), ForeignKey("sales_budgets.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(String, nullable=False)
    usuario_aprovador_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    cargo_aprovador = Column(String, nullable=False)
    data_aprovacao = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    observacao = Column(Text, nullable=True)

    budget = relationship("SalesBudget", back_populates="approvals")
    usuario_aprovador = relationship("User")


class CustomerOnboardingLink(Base):
    __tablename__ = "customer_onboarding_links"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    token = Column(String(80), nullable=False, unique=True, index=True)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    sales_budget_id = Column(UUID(as_uuid=True), ForeignKey("sales_budgets.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id = Column(String, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)

    recipient_whatsapp = Column(String(50), nullable=True)
    recipient_email = Column(String(255), nullable=True)
    whatsapp_sent_at = Column(DateTime(timezone=True), nullable=True)
    email_sent_at = Column(DateTime(timezone=True), nullable=True)
    whatsapp_log_id = Column(String, nullable=True)
    email_log_id = Column(String, nullable=True)

    first_opened_at = Column(DateTime(timezone=True), nullable=True)
    last_opened_at = Column(DateTime(timezone=True), nullable=True)
    open_count = Column(Integer, nullable=False, default=0)

    status = Column(String(40), nullable=False, default="AGUARDANDO_CLIENTE")  # AGUARDANDO_CLIENTE, PREENCHIDO_AGUARDANDO_APROVACAO, APROVADO, REJEITADO
    prefill_data = Column(JSONB, nullable=True)
    submitted_data = Column(JSONB, nullable=True)
    attachments = Column(JSONB, nullable=True, default=list)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    approved_by_user_id = Column(String, nullable=True)
    rejected_at = Column(DateTime(timezone=True), nullable=True)
    rejected_by_user_id = Column(String, nullable=True)
    rejection_reason = Column(Text, nullable=True)
    review_notes = Column(Text, nullable=True)
    client_ip = Column(String(80), nullable=True)
    user_agent = Column(String(500), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    budget = relationship("SalesBudget", back_populates="onboarding_links")
    customer = relationship("Customer")
    company = relationship("Company")


