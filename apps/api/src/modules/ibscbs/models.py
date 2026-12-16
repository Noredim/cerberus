import uuid
from sqlalchemy import (
    Column,
    String,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
from src.core.base import Base


class IbsCbsRateCalendar(Base):
    """Calendário versionado de alíquotas de referência, aplicação e transição (2026–2033+)."""
    __tablename__ = "ibscbs_calendario_aliquotas"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)

    ano = Column(Integer, nullable=False, index=True)
    esfera_ou_tributo = Column(String(30), nullable=False)  # CBS, IBS_UF, IBS_MUN, TRANSICAO_ICMS_ISS
    aliquota_referencia = Column(Numeric(8, 4), nullable=False, default=0)
    aliquota_aplicacao = Column(Numeric(8, 4), nullable=False, default=0)
    redutor_legal_pp = Column(Numeric(8, 4), nullable=False, default=0)  # ex: 0.10 p.p. (art. 347 LC 214/2025)
    fator_transicao_vigente = Column(Numeric(8, 4), nullable=False, default=1)  # ex: 0.90, 0.80, 0.70, 0.60, 0.00
    dispensa_recolhimento_2026 = Column(Boolean, default=False)

    ato_legal = Column(String(255))
    versao = Column(String(50), nullable=False, default="1.0")
    fonte = Column(String(150))
    data_importacao = Column(DateTime(timezone=True), default=func.now())
    vigencia_inicio = Column(Date, nullable=False)
    vigencia_fim = Column(Date, nullable=True)
    ativo = Column(Boolean, default=True)
    observacoes = Column(Text)
    created_at = Column(DateTime(timezone=True), default=func.now())


class IbsCbsCst(Base):
    """Tabela oficial de CST de IBS/CBS versionada."""
    __tablename__ = "ibscbs_cst"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)

    codigo = Column(String(10), nullable=False, index=True)
    descricao = Column(String(300), nullable=False)
    exige_g_ibscbs = Column(Boolean, default=True)
    exige_g_red = Column(Boolean, default=False)
    exige_g_dif = Column(Boolean, default=False)

    versao = Column(String(50), nullable=False, default="1.0")
    fonte = Column(String(150))
    data_importacao = Column(DateTime(timezone=True), default=func.now())
    vigencia_inicio = Column(Date, nullable=False)
    vigencia_fim = Column(Date, nullable=True)
    ativo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=func.now())


class IbsCbsClassTrib(Base):
    """Tabela oficial de cClassTrib e indicadores de IBS/CBS versionada."""
    __tablename__ = "ibscbs_cclasstrib"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)

    cst_codigo = Column(String(10), nullable=False, index=True)
    codigo = Column(String(20), nullable=False, index=True)
    descricao = Column(String(500), nullable=False)
    dispositivo_legal = Column(String(255))
    anexo = Column(String(100))
    tipo_aliquota = Column(String(30), nullable=False, default="INTEGRAL")
    perc_reducao_cbs = Column(Numeric(8, 4), nullable=False, default=0)
    perc_reducao_ibs = Column(Numeric(8, 4), nullable=False, default=0)
    permite_credito = Column(Boolean, default=True)
    grupos_xml_esperados = Column(JSONB, nullable=True)

    versao = Column(String(50), nullable=False, default="1.0")
    fonte = Column(String(150))
    data_importacao = Column(DateTime(timezone=True), default=func.now())
    vigencia_inicio = Column(Date, nullable=False)
    vigencia_fim = Column(Date, nullable=True)
    ativo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=func.now())


class IbsCbsCredPres(Base):
    """Tabela oficial de cCredPres (crédito presumido) versionada."""
    __tablename__ = "ibscbs_cred_pres"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)

    codigo = Column(String(20), nullable=False, index=True)
    descricao = Column(String(400), nullable=False)
    dispositivo_legal = Column(String(255))
    aliquota_ou_percentual = Column(Numeric(8, 4), nullable=False, default=0)
    condicoes_json = Column(JSONB, nullable=True)

    versao = Column(String(50), nullable=False, default="1.0")
    fonte = Column(String(150))
    data_importacao = Column(DateTime(timezone=True), default=func.now())
    vigencia_inicio = Column(Date, nullable=False)
    vigencia_fim = Column(Date, nullable=True)
    ativo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=func.now())


class IbsCbsSchemaVersion(Base):
    """Controle separado de vigência de schema NF-e/NFS-e vs regras de validação em produção."""
    __tablename__ = "ibscbs_schema_versions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)

    documento_modelo = Column(String(20), nullable=False, default="NFE")  # NFE, NFSE
    nota_tecnica = Column(String(100), nullable=False)  # ex: NT 2025.002
    versao_schema = Column(String(50), nullable=False)  # ex: v1.61
    regra_validacao = Column(String(100))  # ex: W60-05
    vigencia_homologacao = Column(Date, nullable=True)
    vigencia_producao = Column(Date, nullable=True)
    ativo = Column(Boolean, default=True)
    observacoes = Column(Text)
    created_at = Column(DateTime(timezone=True), default=func.now())


class IbsCbsFiscalMatrix(Base):
    """Matriz Fiscal IBS/CBS por NCM/NBS, operação, perfil de adquirente e vigência."""
    __tablename__ = "ibscbs_fiscal_matrix"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)

    nome_regra = Column(String(255), nullable=False)
    ncm_padrao = Column(String(20), index=True)  # capítulo (2), posição (4), subposição (6) ou 8 dígitos
    ncm_exclusoes = Column(JSONB, nullable=True)  # lista de NCMs excluídos
    nbs_codigo = Column(String(20), index=True)
    descricao_legal = Column(Text)
    dispositivo_legal = Column(String(255))
    anexo = Column(String(100))

    direcao = Column(String(20), nullable=False, default="AMBAS")  # AMBAS, ENTRADA, SAIDA
    natureza_operacao = Column(String(100))
    finalidade = Column(String(50))  # REVENDA, ATIVO, USO_CONSUMO, CONTRATO_PUBLICO
    regime_emitente = Column(String(50))  # REGULAR, SIMPLES_DAS, SIMPLES_OPCAO_REGULAR
    condicao_adquirente = Column(String(80))  # PADRAO, ORGAO_PUBLICO, ART_144_II

    cst_codigo = Column(String(10), nullable=False)
    cclasstrib_codigo = Column(String(20), nullable=False)
    tratamento = Column(String(40), nullable=False, default="INTEGRAL")
    perc_reducao_cbs = Column(Numeric(8, 4), nullable=False, default=0)
    perc_reducao_ibs = Column(Numeric(8, 4), nullable=False, default=0)
    c_cred_pres = Column(String(20))
    exige_estorno = Column(Boolean, default=False)
    prioridade = Column(Integer, nullable=False, default=100)

    versao = Column(String(50), nullable=False, default="1.0")
    vigencia_inicio = Column(Date, nullable=False)
    vigencia_fim = Column(Date, nullable=True)
    ativo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())


class IbsCbsXmlConferencia(Base):
    """Conferência item a item entre XML importado e recálculo do motor IBS/CBS."""
    __tablename__ = "ibscbs_xml_conferencias"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    fiscal_document_id = Column(UUID(as_uuid=True), ForeignKey("fiscal_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    fiscal_document_item_id = Column(UUID(as_uuid=True), ForeignKey("fiscal_document_items.id", ondelete="CASCADE"), nullable=False, index=True)
    n_item = Column(Integer, nullable=False)

    xml_cst = Column(String(10), nullable=True)
    xml_cclasstrib = Column(String(20), nullable=True)
    xml_base = Column(Numeric(15, 2), nullable=True)
    xml_cbs = Column(Numeric(15, 2), nullable=True)
    xml_ibs_uf = Column(Numeric(15, 2), nullable=True)
    xml_ibs_mun = Column(Numeric(15, 2), nullable=True)

    calc_cst = Column(String(10), nullable=False)
    calc_cclasstrib = Column(String(20), nullable=False)
    calc_base = Column(Numeric(15, 2), nullable=False, default=0)
    calc_cbs = Column(Numeric(15, 2), nullable=False, default=0)
    calc_ibs_uf = Column(Numeric(15, 2), nullable=False, default=0)
    calc_ibs_mun = Column(Numeric(15, 2), nullable=False, default=0)

    diff_cbs = Column(Numeric(15, 2), nullable=False, default=0)
    diff_ibs = Column(Numeric(15, 2), nullable=False, default=0)
    regra_id = Column(String(80), nullable=True)
    justificativa = Column(Text, nullable=True)
    status_conferencia = Column(String(40), nullable=False, default="OK")  # OK, DIVERGENCIA_ARREDONDAMENTO, DIVERGENCIA_ENQUADRAMENTO, FORNECEDOR_SEM_PERFIL

    estado_recebimento = Column(String(30), nullable=False, default="PENDENTE")
    estado_financeiro = Column(String(30), nullable=False, default="PENDENTE")
    estado_escrituracao = Column(String(30), nullable=False, default="PENDENTE")
    estado_credito = Column(String(30), nullable=False, default="PENDENTE")

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())


class IbsCbsCreditLedger(Base):
    """Controle de crédito elegível e apropriado por item e tributo (LC 214/2025 arts. 47–57)."""
    __tablename__ = "ibscbs_credit_ledger"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    origem_tipo = Column(String(20), nullable=False, default="NFE")  # COTACAO | NFE
    origem_id = Column(String(80), nullable=False, index=True)
    item_ref = Column(String(80), nullable=False)
    tributo = Column(String(20), nullable=False)  # CBS | IBS_UF | IBS_MUN

    valor_estimado = Column(Numeric(15, 2), nullable=False, default=0)
    valor_apropriado = Column(Numeric(15, 2), nullable=False, default=0)
    estado = Column(String(30), nullable=False, default="ESTIMADO")  # ESTIMADO, NAO_ELEGIVEL, PENDENTE, APROPRIADO, AJUSTADO_ESTORNADO
    extincao_debito_comprovada = Column(Boolean, default=False)
    dispensa_art_48 = Column(Boolean, default=False)
    vedacao_motivo = Column(String(255), nullable=True)
    responsavel = Column(String(150), nullable=True)
    observacoes = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())


class IbsCbsPublicContractEval(Base):
    """Avaliação de compras governamentais (arts. 370, 372, 472, 473 e art. 10 §2º LC 214/2025)."""
    __tablename__ = "ibscbs_public_contract_evals"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    licitacao_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    sales_budget_id = Column(UUID(as_uuid=True), nullable=True, index=True)

    cnpj_adquirente = Column(String(20), nullable=False)
    tp_ente_gov = Column(String(20), nullable=False)  # UNIAO | ESTADO | DF | MUNICIPIO | CONSORCIO
    unidade_destinataria = Column(String(200), nullable=True)
    numero_contrato = Column(String(80), nullable=True)
    numero_empenho = Column(String(80), nullable=True)
    modalidade = Column(String(80), nullable=True)

    is_presencial = Column(Boolean, default=False)
    is_dispensa_licitacao = Column(Boolean, default=False)
    is_venda_intermediario_privado = Column(Boolean, default=False)
    regime_emitente_efetivo = Column(String(40), nullable=False, default="REGULAR")

    elegivel_redutor_art_472 = Column(Boolean, default=False)
    elegivel_destinacao_art_473 = Column(Boolean, default=False)
    p_redutor_cbs = Column(Numeric(8, 4), nullable=False, default=0)
    destinacao_cbs_perc_vigente = Column(Numeric(8, 4), nullable=False, default=0)

    justificativa_redutor = Column(Text, nullable=True)
    justificativa_destinacao = Column(Text, nullable=True)
    versao_regra = Column(String(40), nullable=False, default="Res. SF 61/2026")
    created_at = Column(DateTime(timezone=True), default=func.now())


class IbsCbsPublicSupplyPayment(Base):
    """Vínculo entrega, ateste, liquidação e pagamento em compras públicas (tpOperGov 1–4)."""
    __tablename__ = "ibscbs_public_supply_payments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    eval_id = Column(UUID(as_uuid=True), ForeignKey("ibscbs_public_contract_evals.id", ondelete="CASCADE"), nullable=False, index=True)

    tp_oper_gov = Column(Integer, nullable=False)  # 1, 2, 3, 4
    ref_dfe_ant = Column(String(60), nullable=True)
    data_entrega = Column(Date, nullable=True)
    data_ateste = Column(Date, nullable=True)
    data_emissao_nfe = Column(Date, nullable=True)
    data_liquidacao = Column(Date, nullable=True)
    data_efetivo_recebimento = Column(Date, nullable=True)

    valor_parcela = Column(Numeric(15, 2), nullable=False, default=0)
    cbs_apurada = Column(Numeric(15, 2), nullable=False, default=0)
    ibs_uf_apurada = Column(Numeric(15, 2), nullable=False, default=0)
    ibs_mun_apurada = Column(Numeric(15, 2), nullable=False, default=0)
    exercicio_competencia = Column(Integer, nullable=False)
    status_apuracao = Column(String(30), nullable=False, default="PENDENTE_PAGAMENTO")
    created_at = Column(DateTime(timezone=True), default=func.now())


class IbsCbsAdjustmentEvent(Base):
    """Eventos de devolução parcial, cancelamento e nota de ajuste (idempotente por chave+item+tributo+evento)."""
    __tablename__ = "ibscbs_adjustment_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    chave_nfe = Column(String(60), nullable=False, index=True)
    n_item = Column(Integer, nullable=False)
    tributo = Column(String(20), nullable=False)  # CBS | IBS_UF | IBS_MUN
    evento_id = Column(String(80), nullable=False)
    tipo_evento = Column(String(30), nullable=False)  # DEVOLUCAO_PARCIAL | CANCELAMENTO | NOTA_AJUSTE
    data_evento = Column(Date, nullable=False)
    ano_origem = Column(Integer, nullable=False)
    percentual_estorno = Column(Numeric(8, 4), nullable=False, default=100)
    valor_estorno = Column(Numeric(15, 2), nullable=False, default=0)
    justificativa = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now())


class IbsCbsAssistedAssessment(Base):
    """Conciliação separada com Apuração Assistida CBS (RFB) e IBS (CGIBS)."""
    __tablename__ = "ibscbs_assisted_assessments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    competencia = Column(String(10), nullable=False, index=True)  # YYYY-MM
    estabelecimento_cnpj = Column(String(20), nullable=False, index=True)
    tributo_esfera = Column(String(10), nullable=False, index=True)  # CBS | IBS (nunca compensação cruzada)
    chave_nfe = Column(String(60), nullable=True, index=True)
    n_item = Column(Integer, nullable=True)
    evento_id = Column(String(80), nullable=True)
    tipo_registro = Column(String(30), nullable=False, default="DEBITO")  # DEBITO | CREDITO | PAGAMENTO | SPLIT_PAYMENT | DARF

    valor_cerberus = Column(Numeric(15, 2), nullable=False, default=0)
    valor_oficial = Column(Numeric(15, 2), nullable=False, default=0)
    diferenca = Column(Numeric(15, 2), nullable=False, default=0)
    status_conciliacao = Column(String(30), nullable=False, default="PENDENTE")  # CONCILIADO | PENDENTE | DIVERGENTE | AJUSTE_MANUAL

    origem_oficial = Column(String(100), nullable=True)  # RFB_CBS_API | CGIBS_IBS_API
    data_consulta_oficial = Column(DateTime(timezone=True), default=func.now())
    responsavel_ajuste = Column(String(150), nullable=True)
    motivo_ajuste = Column(Text, nullable=True)
    referencia_ajuste = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now())


class IbsCbsHomologationScenario(Base):
    """Ensaios salvos por usuário no Ambiente de Homologação Fiscal & Contábil 2027+."""
    __tablename__ = "ibscbs_homologation_scenarios"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    user_id = Column(String, nullable=False, index=True)
    user_name = Column(String(150), nullable=True)

    titulo = Column(String(255), nullable=False)
    observacoes = Column(Text, nullable=True)
    ano_cenario = Column(Integer, nullable=False, default=2027)
    oportunidade_ref = Column(String(120), nullable=True)

    payload_json = Column(JSONB, nullable=False)
    resultado_json = Column(JSONB, nullable=False)

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())


from src.modules.ibscbs.apuracao_models import (  # noqa: E402, F401
    IbsCbsAssistedDocument,
    IbsCbsOfficialFile,
    IbsCbsSyncJob,
    IbsCbsAssistedEvent,
    IbsCbsAssistedGuide,
    IbsCbsAssistedGuideItem,
    IbsCbsConnectorConfig,
)
