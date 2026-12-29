from pydantic import BaseModel, Field, ConfigDict, model_validator
from typing import Optional, List, Any
from uuid import UUID
from datetime import datetime
from decimal import Decimal
from enum import Enum


class ItemTypeEnum(str, Enum):
    MERCADORIA = "MERCADORIA"
    SERVICO_INSTALACAO = "SERVICO_INSTALACAO"
    SERVICO_MANUTENCAO = "SERVICO_MANUTENCAO"


class BudgetStatusEnum(str, Enum):
    EM_LANCAMENTO = "EM_LANCAMENTO"
    EM_APROVACAO_INTERNA = "EM_APROVACAO_INTERNA"
    EM_APROVACAO_CLIENTE = "EM_APROVACAO_CLIENTE"
    EM_CADASTRO_CLIENTE = "EM_CADASTRO_CLIENTE"
    ENVIADO_APROVACAO = "ENVIADO_APROVACAO"
    RETORNADO_VENDEDOR = "RETORNADO_VENDEDOR"
    APROVADO = "APROVADO"
    CANCELADO = "CANCELADO"
    GANHO = "GANHO"
    ENVIADO_ERP = "ENVIADO_ERP"
    PERDIDO = "PERDIDO"


# ─── Rental (Locação) Items ───

class RentalBudgetItemBase(BaseModel):
    model_config = ConfigDict(extra='ignore')
    product_id: Optional[UUID] = None
    opportunity_kit_id: Optional[UUID] = None
    custo_op_mensal_kit: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    
    is_kit_instalacao: bool = False
    tipo_contrato_kit: Optional[str] = None
    kit_taxa_juros_mensal: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=6)
    kit_custo_produtos: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_custo_servicos: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_pis: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    kit_cofins: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    kit_csll: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    kit_irpj: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    kit_iss: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    
    quantidade: Decimal = Field(default=1, max_digits=15, decimal_places=4)
    custo_aquisicao_unit: Decimal = Field(default=0, max_digits=15, decimal_places=4)
    ipi_unit: Decimal = Field(default=0, max_digits=15, decimal_places=4)
    frete_unit: Decimal = Field(default=0, max_digits=15, decimal_places=4)
    icms_st_unit: Decimal = Field(default=0, max_digits=15, decimal_places=4)
    difal_unit: Decimal = Field(default=0, max_digits=15, decimal_places=4)
    
    kit_vlt_manut: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_valor_mensal: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_valor_impostos: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_receita_liquida: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_lucro_mensal: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_margem: Optional[Decimal] = Field(default=None, max_digits=10, decimal_places=4)
    kit_faturamento_separado: Optional[bool] = Field(default=False)
    
    kit_investimento_total: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_comissao: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_perc_comissao: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    kit_despesas_adm: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_perc_despesas_adm: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    kit_vlr_instal_calc: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_parcela_locacao: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_venda_unit_monitoramento: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    kit_comissionamento_detalhado: Optional[Any] = None
    
    prazo_contrato: int = 36
    usa_taxa_manut_padrao: bool = True
    taxa_manutencao_anual_item: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    perc_instalacao_item: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    valor_instalacao_item: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    fator_margem: Decimal = Field(default=1, max_digits=10, decimal_places=4)
    despesa_operacional_mensal: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)

    @model_validator(mode="before")
    @classmethod
    def round_decimals(cls, data):
        if isinstance(data, dict):
            decimal_fields_4 = [
                "custo_op_mensal_kit", "kit_custo_produtos", "kit_custo_servicos",
                "kit_pis", "kit_cofins", "kit_csll", "kit_irpj", "kit_iss",
                "quantidade", "custo_aquisicao_unit", "ipi_unit", "frete_unit",
                "icms_st_unit", "difal_unit", "kit_vlt_manut", "kit_valor_mensal",
                "kit_valor_impostos", "kit_receita_liquida", "kit_lucro_mensal",
                "kit_margem", "kit_investimento_total", "kit_comissao",
                "kit_perc_comissao", "kit_despesas_adm", "kit_perc_despesas_adm",
                "kit_vlr_instal_calc", "kit_parcela_locacao",
                "kit_venda_unit_monitoramento", "taxa_manutencao_anual_item",
                "perc_instalacao_item", "valor_instalacao_item", "fator_margem",
                "despesa_operacional_mensal"
            ]
            for field in decimal_fields_4:
                val = data.get(field)
                if val is not None:
                    try:
                        data[field] = Decimal(f"{float(val):.4f}")
                    except (ValueError, TypeError):
                        pass
            if "kit_taxa_juros_mensal" in data and data["kit_taxa_juros_mensal"] is not None:
                try:
                    data["kit_taxa_juros_mensal"] = Decimal(f"{float(data['kit_taxa_juros_mensal']):.6f}")
                except (ValueError, TypeError):
                    pass
        return data


class RentalBudgetItemCreate(RentalBudgetItemBase):
    pass


class RentalBudgetItemOut(RentalBudgetItemBase):
    id: UUID
    custo_total_aquisicao: Decimal = Decimal('0.00')
    custo_manut_mensal: Decimal = Decimal('0.00')
    custo_total_mensal: Decimal = Decimal('0.00')
    valor_venda_equipamento: Decimal = Decimal('0.00')
    parcela_locacao: Decimal = Decimal('0.00')
    manutencao_locacao: Decimal = Decimal('0.00')
    valor_mensal: Decimal = Decimal('0.00')
    perc_impostos_total: Decimal = Decimal('0.00')
    impostos_mensal: Decimal = Decimal('0.00')
    receita_liquida_mensal: Decimal = Decimal('0.00')
    perc_comissao: Decimal = Decimal('0.00')
    comissao_mensal: Decimal = Decimal('0.00')
    dsr_mensal: Decimal = Decimal('0.00')
    fgts_mensal: Decimal = Decimal('0.00')
    inss_mensal: Decimal = Decimal('0.00')
    demais_incidencias_mensal: Decimal = Decimal('0.00')
    despesa_operacional_mensal: Decimal = Decimal('0.00')
    lucro_mensal: Decimal = Decimal('0.00')
    margem: Decimal = Decimal('0.00')
    product_nome: Optional[str] = None
    product_codigo: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


# ─── Sale Items ───

class SalesBudgetItemBase(BaseModel):
    model_config = ConfigDict(extra='ignore')
    product_id: Optional[UUID] = None
    opportunity_kit_id: Optional[UUID] = None
    tipo_item: ItemTypeEnum
    descricao_servico: Optional[str] = None
    usa_parametros_padrao: bool = True
    custo_unit_base: Decimal = Field(default=0, max_digits=15, decimal_places=4)
    markup: Decimal = Field(default=1.0, max_digits=10, decimal_places=4)
    quantidade: Decimal = Field(default=1, max_digits=15, decimal_places=4)
    perc_frete_venda: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    perc_pis: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    perc_cofins: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    perc_csll: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    perc_irpj: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    perc_icms: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    perc_iss: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    perc_despesa_adm: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    perc_comissao: Optional[Decimal] = Field(default=None, max_digits=6, decimal_places=4)
    tem_st: bool = False
    icms_abatido_unit: Decimal = Field(default=0, max_digits=15, decimal_places=4)
    override_venda_unit: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)
    override_lucro_unit: Optional[Decimal] = Field(default=None, max_digits=15, decimal_places=4)

    @model_validator(mode="before")
    @classmethod
    def round_decimals(cls, data):
        if isinstance(data, dict):
            decimal_fields_4 = [
                "custo_unit_base", "markup", "quantidade", "perc_frete_venda",
                "perc_pis", "perc_cofins", "perc_csll", "perc_irpj", "perc_icms",
                "perc_iss", "perc_despesa_adm", "perc_comissao", "icms_abatido_unit",
                "override_venda_unit", "override_lucro_unit"
            ]
            for field in decimal_fields_4:
                val = data.get(field)
                if val is not None:
                    try:
                        data[field] = Decimal(f"{float(val):.4f}")
                    except (ValueError, TypeError):
                        pass
        return data


class SalesBudgetItemCreate(SalesBudgetItemBase):
    pass


class SalesBudgetItemOut(SalesBudgetItemBase):
    id: UUID
    venda_unit: Decimal = Decimal('0.00')
    frete_venda_unit: Decimal = Decimal('0.00')
    pis_unit: Decimal = Decimal('0.00')
    cofins_unit: Decimal = Decimal('0.00')
    csll_unit: Decimal = Decimal('0.00')
    irpj_unit: Decimal = Decimal('0.00')
    icms_unit: Decimal = Decimal('0.00')
    icms_abatido_unit: Decimal = Decimal('0.00')
    iss_unit: Decimal = Decimal('0.00')
    despesa_adm_unit: Decimal = Decimal('0.00')
    comissao_unit: Decimal = Decimal('0.00')
    dsr_unit: Decimal = Decimal('0.00')
    fgts_unit: Decimal = Decimal('0.00')
    inss_unit: Decimal = Decimal('0.00')
    demais_incidencias_unit: Decimal = Decimal('0.00')
    despesa_operacional_unit: Decimal = Decimal('0.00')
    lucro_unit: Decimal = Decimal('0.00')
    margem_unit: Decimal = Decimal('0.00')
    total_venda: Decimal = Decimal('0.00')
    product_nome: Optional[str] = None
    product_codigo: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ProposalKitGrouping(BaseModel):
    id: str
    nome_grupo: str
    tipo_contrato: str = "LOCACAO"  # LOCACAO, VENDA, INSTALACAO
    kit_ids: List[str] = []
    hide_items: bool = True


# ─── Budget ───

class SalesBudgetBase(BaseModel):
    model_config = ConfigDict(extra='ignore')
    customer_id: str
    vendedor_id: Optional[str] = None
    forma_pagamento_id: Optional[UUID] = None
    data_vencimento_inicial: Optional[datetime] = None
    forma_pagamento_snapshot: Optional[dict] = None
    commercial_policy_id: Optional[UUID] = None
    sales_team_id: Optional[UUID] = None
    proposal_custom_groupings: Optional[List[ProposalKitGrouping]] = []
    titulo: str
    observacoes: Optional[str] = None
    data_orcamento: datetime
    usar_produtos_gerais: bool = True

    # Sale tab defaults
    markup_padrao: Decimal = Field(default=1.0, max_digits=10, decimal_places=4)
    perc_despesa_adm: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_comissao: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    tipo_comissionamento: Optional[str] = "TRADICIONAL"
    perc_dsr: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_fgts: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_inss: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_demais_incidencias: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_despesa_operacional: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_frete_venda: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_pis: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_cofins: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_csll: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_irpj: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_iss: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_icms_interno: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_icms_externo: Decimal = Field(default=0, max_digits=6, decimal_places=4)

    # Venda margin factors (markup)
    venda_markup_produtos: Decimal = Field(default=1.0, max_digits=10, decimal_places=4)
    venda_markup_servicos: Decimal = Field(default=1.0, max_digits=10, decimal_places=4)
    venda_markup_instalacao: Decimal = Field(default=1.0, max_digits=10, decimal_places=4)
    venda_markup_manutencao: Decimal = Field(default=1.0, max_digits=10, decimal_places=4)
    venda_havera_manutencao: bool = False
    venda_qtd_meses_manutencao: int = 0

    # Rental tab defaults
    prazo_contrato_meses: int = 36
    prazo_instalacao_meses: int = 1
    taxa_juros_mensal: Decimal = Field(default=0, max_digits=10, decimal_places=6)
    taxa_manutencao_anual: Decimal = Field(default=5, max_digits=6, decimal_places=4)
    tipo_receita_rental: str = "LOCACAO_PURA"
    fator_margem_padrao: Decimal = Field(default=1, max_digits=6, decimal_places=4)
    fator_manutencao_padrao: Decimal = Field(default=1, max_digits=6, decimal_places=4)
    perc_instalacao_padrao: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_comissao_rental: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_pis_rental: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_cofins_rental: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_csll_rental: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_irpj_rental: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_iss_rental: Decimal = Field(default=0, max_digits=6, decimal_places=4)
    perc_comissao_diretoria: Decimal = Field(default=0, max_digits=6, decimal_places=4)

    @model_validator(mode="before")
    @classmethod
    def round_decimals(cls, data):
        if isinstance(data, dict):
            decimal_fields_4 = [
                "markup_padrao", "perc_despesa_adm", "perc_comissao",
                "perc_dsr", "perc_fgts", "perc_inss", "perc_demais_incidencias", "perc_despesa_operacional",
                "perc_frete_venda", "perc_pis", "perc_cofins", "perc_csll", "perc_irpj", "perc_iss",
                "perc_icms_interno", "perc_icms_externo", "venda_markup_produtos",
                "venda_markup_servicos", "venda_markup_instalacao", "venda_markup_manutencao",
                "taxa_manutencao_anual", "fator_margem_padrao", "fator_manutencao_padrao",
                "perc_instalacao_padrao", "perc_comissao_rental", "perc_pis_rental",
                "perc_cofins_rental", "perc_csll_rental", "perc_irpj_rental",
                "perc_iss_rental", "perc_comissao_diretoria"
            ]
            for field in decimal_fields_4:
                val = data.get(field)
                if val is not None:
                    try:
                        data[field] = Decimal(f"{float(val):.4f}")
                    except (ValueError, TypeError):
                        pass
            if "taxa_juros_mensal" in data and data["taxa_juros_mensal"] is not None:
                try:
                    data["taxa_juros_mensal"] = Decimal(f"{float(data['taxa_juros_mensal']):.6f}")
                except (ValueError, TypeError):
                    pass
        return data


class SalesBudgetCreate(SalesBudgetBase):
    responsavel_ids: List[str] = []
    items: List[SalesBudgetItemCreate] = []
    rental_items: List[RentalBudgetItemCreate] = []


class SalesBudgetUpdate(SalesBudgetBase):
    responsavel_ids: List[str] = []
    items: List[SalesBudgetItemCreate] = []
    rental_items: List[RentalBudgetItemCreate] = []


class SalesBudgetHeaderUpdate(BaseModel):
    titulo: Optional[str] = None
    customer_id: Optional[str] = None
    sales_team_id: Optional[UUID] = None
    usar_produtos_gerais: Optional[bool] = None
    proposal_custom_groupings: Optional[List[ProposalKitGrouping]] = None


class SalesBudgetStatusUpdate(BaseModel):
    status: BudgetStatusEnum


class SalesBudgetHistoryOut(BaseModel):
    id: UUID
    sales_budget_id: UUID
    tenant_id: str
    versao: int
    status_anterior: str
    status_novo: str
    usuario_id: str
    cargo_usuario: Optional[str] = None
    descricao: str
    diff_changes: Optional[Any] = None
    data_movimentacao: datetime

    model_config = ConfigDict(from_attributes=True)


class SalesBudgetApprovalOut(BaseModel):
    id: UUID
    sales_budget_id: UUID
    tenant_id: str
    usuario_aprovador_id: str
    usuario_aprovador_nome: Optional[str] = None
    cargo_aprovador: str
    data_aprovacao: datetime
    observacao: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class WorkflowTransitionSchema(BaseModel):
    justificativa: str = Field(..., min_length=1, description="Justificativa obrigatória para movimentação")


class SalesBudgetOut(SalesBudgetBase):
    id: UUID
    tenant_id: str
    company_id: UUID
    numero_orcamento: Optional[str] = None
    status: BudgetStatusEnum
    versao: int = 1
    valor_total: Decimal = Decimal('0.00')
    items: List[SalesBudgetItemOut] = []
    rental_items: List[RentalBudgetItemOut] = []
    responsavel_ids: List[str] = []
    history: List[SalesBudgetHistoryOut] = []
    approvals: List[SalesBudgetApprovalOut] = []
    inside_orcamento_id: Optional[int] = None
    inside_cliente_id: Optional[int] = None
    inside_prospect_id: Optional[int] = None
    inside_synced_at: Optional[datetime] = None
    inside_last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ─── Express Sales (Vendas Express / Varejo) Schemas ───

class ExpressKitPricingRequest(BaseModel):
    opportunity_kit_id: UUID
    sales_budget_id: Optional[UUID] = None
    sales_team_id: Optional[UUID] = None
    valor_final: Optional[Decimal] = None
    desconto_percentual: Optional[Decimal] = None
    acrescimo_percentual: Optional[Decimal] = None
    quantidade: int = Field(default=1, ge=1)


class ExpressKitPricingResponse(BaseModel):
    opportunity_kit_id: UUID
    nome_kit: str
    tipo_contrato: str
    tipo_precificacao: str
    custo_unitario: Decimal
    valor_unitario_base: Decimal
    desconto_percentual: Decimal
    acrescimo_percentual: Decimal
    valor_unitario_final: Decimal
    quantidade: int
    valor_total_final: Decimal
    fator_efetivo: Decimal
    comissao_percentual: Decimal
    valor_comissao_estimada: Decimal
    valor_comissao_bruta: Decimal = Decimal("0.0")
    comissao_bruta_percentual: Decimal = Decimal("0.0")
    valor_dsr: Decimal = Decimal("0.0")
    valor_fgts: Decimal = Decimal("0.0")
    valor_inss: Decimal = Decimal("0.0")
    valor_demais: Decimal = Decimal("0.0")
    comissao_liquida_percentual: Decimal = Decimal("0.0")
    valor_comissao_liquida: Decimal = Decimal("0.0")
    despesa_operacional_percentual: Decimal = Decimal("0.0")
    valor_despesa_operacional: Decimal = Decimal("0.0")
    valor_despesas_venda: Decimal = Decimal("0.0")
    despesas_venda_percentual: Decimal = Decimal("0.0")
    lucro_unitario_estimado: Decimal
    margem_estimada: Decimal
    commercial_policy_id: Optional[UUID] = None
    nome_politica: Optional[str] = None
    fator_limite_politica: Optional[Decimal] = None
    requer_aprovacao: bool = False
    motivo_aprovacao: Optional[str] = None
    valor_instalacao: Decimal = Decimal("0.0")
    instalacao_inclusa: bool = False
    valor_produtos: Decimal = Decimal("0.0")
    valor_servicos_instalacao: Decimal = Decimal("0.0")


class ExpressSaleItemInput(BaseModel):
    opportunity_kit_id: UUID
    quantidade: int = Field(default=1, ge=1)
    valor_final: Decimal
    desconto_percentual: Decimal = Decimal("0.0")
    acrescimo_percentual: Decimal = Decimal("0.0")
    fator_efetivo: Optional[Decimal] = None
    commercial_policy_id: Optional[UUID] = None
    observacoes: Optional[str] = None


class ExpressSaleSaveRequest(BaseModel):
    budget_id: Optional[UUID] = None
    customer_id: Optional[str] = None
    customer_nome: Optional[str] = None
    sales_team_id: Optional[UUID] = None
    vendedor_id: Optional[str] = None
    forma_pagamento_id: Optional[UUID] = None
    titulo: str = "Venda Express"
    observacoes: Optional[str] = None
    data_orcamento: Optional[datetime] = None
    items: List[ExpressSaleItemInput] = []
    proposal_custom_groupings: Optional[List[Any]] = None


class ExpressAuthorizeManagerRequest(BaseModel):
    email: str
    password: str
    motivo: Optional[str] = None


class ExpressFinalizeRequest(BaseModel):
    status: BudgetStatusEnum
    motivo_perda: Optional[str] = None
    customer_id: Optional[str] = None
    recipient_whatsapp: Optional[str] = None
    recipient_email: Optional[str] = None
    frontend_origin: Optional[str] = None


class ExpressProposalSendRequest(BaseModel):
    send_whatsapp: bool = False
    recipient_whatsapp: Optional[str] = None
    send_email: bool = False
    recipient_email: Optional[str] = None
    resumo_comercial: Optional[str] = None
    custom_note: Optional[str] = None
    frontend_origin: Optional[str] = None


