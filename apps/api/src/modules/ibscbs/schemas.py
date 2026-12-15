from datetime import date, datetime
from decimal import Decimal
from typing import Optional, List, Any, Dict
from uuid import UUID
from pydantic import BaseModel, Field


class RateCalendarBase(BaseModel):
    ano: int
    esfera_ou_tributo: str
    aliquota_referencia: Decimal = Decimal("0")
    aliquota_aplicacao: Decimal = Decimal("0")
    redutor_legal_pp: Decimal = Decimal("0")
    fator_transicao_vigente: Decimal = Decimal("1")
    dispensa_recolhimento_2026: bool = False
    ato_legal: Optional[str] = None
    versao: str = "1.0"
    fonte: Optional[str] = None
    vigencia_inicio: date
    vigencia_fim: Optional[date] = None
    ativo: bool = True
    observacoes: Optional[str] = None


class RateCalendarCreate(RateCalendarBase):
    pass


class RateCalendarOut(RateCalendarBase):
    id: UUID
    data_importacao: Optional[datetime] = None

    class Config:
        from_attributes = True


class CstBase(BaseModel):
    codigo: str
    descricao: str
    exige_g_ibscbs: bool = True
    exige_g_red: bool = False
    exige_g_dif: bool = False
    versao: str = "1.0"
    fonte: Optional[str] = None
    vigencia_inicio: date
    vigencia_fim: Optional[date] = None
    ativo: bool = True


class CstCreate(CstBase):
    pass


class CstOut(CstBase):
    id: UUID

    class Config:
        from_attributes = True


class ClassTribBase(BaseModel):
    cst_codigo: str
    codigo: str
    descricao: str
    dispositivo_legal: Optional[str] = None
    anexo: Optional[str] = None
    tipo_aliquota: str = "INTEGRAL"
    perc_reducao_cbs: Decimal = Decimal("0")
    perc_reducao_ibs: Decimal = Decimal("0")
    permite_credito: bool = True
    grupos_xml_esperados: Optional[Dict[str, Any]] = None
    versao: str = "1.0"
    fonte: Optional[str] = None
    vigencia_inicio: date
    vigencia_fim: Optional[date] = None
    ativo: bool = True


class ClassTribCreate(ClassTribBase):
    pass


class ClassTribOut(ClassTribBase):
    id: UUID

    class Config:
        from_attributes = True


class CredPresBase(BaseModel):
    codigo: str
    descricao: str
    dispositivo_legal: Optional[str] = None
    aliquota_ou_percentual: Decimal = Decimal("0")
    condicoes_json: Optional[Dict[str, Any]] = None
    versao: str = "1.0"
    fonte: Optional[str] = None
    vigencia_inicio: date
    vigencia_fim: Optional[date] = None
    ativo: bool = True


class CredPresCreate(CredPresBase):
    pass


class CredPresOut(CredPresBase):
    id: UUID

    class Config:
        from_attributes = True


class SchemaVersionBase(BaseModel):
    documento_modelo: str = "NFE"
    nota_tecnica: str
    versao_schema: str
    regra_validacao: Optional[str] = None
    vigencia_homologacao: Optional[date] = None
    vigencia_producao: Optional[date] = None
    ativo: bool = True
    observacoes: Optional[str] = None


class SchemaVersionCreate(SchemaVersionBase):
    pass


class SchemaVersionOut(SchemaVersionBase):
    id: UUID

    class Config:
        from_attributes = True


class FiscalMatrixBase(BaseModel):
    nome_regra: str
    ncm_padrao: Optional[str] = None
    ncm_exclusoes: Optional[List[str]] = None
    nbs_codigo: Optional[str] = None
    descricao_legal: Optional[str] = None
    dispositivo_legal: Optional[str] = None
    anexo: Optional[str] = None
    direcao: str = "AMBAS"
    natureza_operacao: Optional[str] = None
    finalidade: Optional[str] = None
    regime_emitente: Optional[str] = None
    condicao_adquirente: Optional[str] = None
    cst_codigo: str
    cclasstrib_codigo: str
    tratamento: str = "INTEGRAL"
    perc_reducao_cbs: Decimal = Decimal("0")
    perc_reducao_ibs: Decimal = Decimal("0")
    c_cred_pres: Optional[str] = None
    exige_estorno: bool = False
    prioridade: int = 100
    versao: str = "1.0"
    vigencia_inicio: date
    vigencia_fim: Optional[date] = None
    ativo: bool = True


class FiscalMatrixCreate(FiscalMatrixBase):
    pass


class FiscalMatrixOut(FiscalMatrixBase):
    id: UUID

    class Config:
        from_attributes = True


class SupplierTaxProfileIn(BaseModel):
    vigencia_inicio: date
    vigencia_fim: Optional[date] = None
    crt: Optional[str] = None
    regime_geral: str = "REGULAR"
    contribuinte_ibscbs: bool = False
    forma_apuracao_ibscbs: str = "PENDENTE_COMPROVACAO"
    semestre_opcao_regular: Optional[str] = None
    status_comprovacao: str = "PENDENTE_COMPROVACAO"
    fonte_confirmacao: Optional[str] = None
    observacoes: Optional[str] = None


class SupplierTaxProfileOut(SupplierTaxProfileIn):
    id: UUID
    supplier_id: str
    data_consulta: Optional[datetime] = None

    class Config:
        from_attributes = True


class ProductFiscalEvidenceIn(BaseModel):
    ncm_codigo: Optional[str] = None
    nbs_codigo: Optional[str] = None
    composicao: Optional[str] = None
    aplicacao: Optional[str] = None
    apresentacao: Optional[str] = None
    modelo: Optional[str] = None
    ficha_tecnica_url: Optional[str] = None
    ato_solucao_consulta: Optional[str] = None
    responsavel_validacao: Optional[str] = None
    status: str = "VALIDADO"
    observacoes: Optional[str] = None


class ProductFiscalEvidenceOut(ProductFiscalEvidenceIn):
    id: UUID
    product_id: UUID
    data_validacao: Optional[datetime] = None
    vigencia_inicio: Optional[datetime] = None

    class Config:
        from_attributes = True


class CalculateItemIn(BaseModel):
    item_id: str = "1"
    ncm_codigo: Optional[str] = None
    nbs_codigo: Optional[str] = None
    direcao: str = "SAIDA"
    finalidade: Optional[str] = None
    regime_emitente: str = "REGULAR"
    condicao_adquirente: str = "PADRAO"
    data_fato_gerador: date = Field(default_factory=lambda: date(2027, 1, 1))
    is_presencial: bool = False
    municipio_ibge_origem: Optional[str] = None
    uf_origem: Optional[str] = None
    municipio_ibge_destino: Optional[str] = None
    uf_destino: Optional[str] = None
    valor_mercadoria: Decimal = Decimal("0")
    frete_fornecedor: Decimal = Decimal("0")
    seguro: Decimal = Decimal("0")
    juros: Decimal = Decimal("0")
    multas: Decimal = Decimal("0")
    encargos: Decimal = Decimal("0")
    descontos_condicionais: Decimal = Decimal("0")
    descontos_incondicionais: Decimal = Decimal("0")
    ipi: Decimal = Decimal("0")
    icms: Decimal = Decimal("0")
    iss: Decimal = Decimal("0")
    pis: Decimal = Decimal("0")
    cofins: Decimal = Decimal("0")
    ibs_cbs_proprio_embutido: Decimal = Decimal("0")
    redutor_gov_cbs_perc: Decimal = Decimal("0")
    esfera_gov_destino: Optional[str] = None


class CalculateBatchIn(BaseModel):
    data_fato_gerador: date = Field(default_factory=lambda: date(2027, 1, 1))
    direcao: str = "SAIDA"
    finalidade: Optional[str] = None
    regime_emitente: str = "REGULAR"
    condicao_adquirente: str = "PADRAO"
    is_presencial: bool = False
    municipio_ibge_origem: Optional[str] = None
    uf_origem: Optional[str] = None
    municipio_ibge_destino: Optional[str] = None
    uf_destino: Optional[str] = None
    frete_cabecalho: Decimal = Decimal("0")
    seguro_cabecalho: Decimal = Decimal("0")
    desconto_incondicional_cabecalho: Decimal = Decimal("0")
    redutor_gov_cbs_perc: Decimal = Decimal("0")
    esfera_gov_destino: Optional[str] = None
    items: List[CalculateItemIn] = []


class SimulatePricingIn(BaseModel):
    item_id: str = "1"
    modo_preco: str = "A_PARTIR_DO_CUSTO"  # A_PARTIR_DO_CUSTO | TOTAL_FECHADO
    metrica: str = "MARGEM_LIQUIDA"  # MARGEM_LIQUIDA | MARKUP_SOBRE_CUSTO
    tipo_fornecimento: str = "PRODUTO"  # PRODUTO | INSTALACAO | LICENCA | MONITORAMENTO
    data_fato_gerador: date = Field(default_factory=lambda: date(2027, 1, 1))
    ncm_codigo: Optional[str] = None
    nbs_codigo: Optional[str] = None
    finalidade: str = "REVENDA"
    regime_emitente: str = "REGULAR"
    condicao_adquirente: str = "PADRAO"
    custo_liquido: Decimal = Decimal("0")
    margem_ou_markup_perc: Decimal = Decimal("20")
    preco_total_fechado: Decimal = Decimal("0")
    redutor_gov_cbs_perc: Decimal = Decimal("0")
    esfera_gov_destino: Optional[str] = None
    carga_anterior_icms_iss_perc: Decimal = Decimal("17")
    carga_anterior_pis_cofins_perc: Decimal = Decimal("3.65")


class EvaluatePublicGovIn(BaseModel):
    licitacao_id: Optional[UUID] = None
    sales_budget_id: Optional[UUID] = None
    cnpj_adquirente: str = "00000000000000"
    tp_ente_gov: str = "MUNICIPIO"
    unidade_destinataria: Optional[str] = None
    numero_contrato: Optional[str] = None
    numero_empenho: Optional[str] = None
    modalidade: Optional[str] = None
    is_presencial: bool = False
    is_dispensa_licitacao: bool = False
    is_venda_intermediario_privado: bool = False
    regime_emitente_efetivo: str = "REGULAR"
    ncm_codigo: Optional[str] = None
    data_fato_gerador: date = Field(default_factory=lambda: date(2027, 1, 1))
    valor_base: Decimal = Decimal("100000")
    tp_oper_gov: int = 1
    persist: bool = True


class PublicSupplyPaymentIn(BaseModel):
    tp_oper_gov: int = 1
    ref_dfe_ant: Optional[str] = None
    data_entrega: Optional[date] = None
    data_ateste: Optional[date] = None
    data_emissao_nfe: Optional[date] = None
    data_efetivo_recebimento: Optional[date] = None
    valor_parcela: Decimal = Decimal("0")


class XmlBuildPreviewIn(CalculateBatchIn):
    qtd_parcelas: int = 1
    gCompraGov: Optional[Dict[str, Any]] = None


class AdjustmentEventIn(BaseModel):
    chave_nfe: str
    n_item: int = 1
    tributo: str = "CBS"
    evento_id: str
    tipo_evento: str = "DEVOLUCAO_PARCIAL"
    data_evento: date = Field(default_factory=lambda: date.today())
    ano_origem: int = 2027
    valor_tributo_original: Decimal = Decimal("0")
    percentual_estorno: Decimal = Decimal("100")
    justificativa: Optional[str] = None


class AssistedReconcileIn(BaseModel):
    competencia: str = "2027-01"
    estabelecimento_cnpj: str = "00950386000100"
    tributo_esfera: str = "CBS"
    chave_nfe: Optional[str] = None
    n_item: Optional[int] = None
    evento_id: Optional[str] = None
    tipo_registro: str = "DEBITO"
    valor_cerberus: Decimal = Decimal("0")
    valor_oficial: Decimal = Decimal("0")
    origem_oficial: Optional[str] = None
    motivo_ajuste: Optional[str] = None
    referencia_ajuste: Optional[str] = None
    compensar_cruzado: bool = False
