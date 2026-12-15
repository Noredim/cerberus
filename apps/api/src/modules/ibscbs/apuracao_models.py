import uuid
from sqlalchemy import (
    Column,
    String,
    Integer,
    Boolean,
    Numeric,
    Date,
    DateTime,
    Text,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from src.core.base import Base


class IbsCbsAssistedDocument(Base):
    __tablename__ = "ibscbs_assisted_documents"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "company_id",
            "access_key",
            name="uq_ibscbs_assisted_doc_company_key",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    fiscal_document_id = Column(UUID(as_uuid=True), ForeignKey("fiscal_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    nfe_analysis_id = Column(UUID(as_uuid=True), nullable=True, index=True)

    access_key = Column(String(44), nullable=False, index=True)
    numero_nf = Column(String(20), nullable=True)
    serie = Column(String(10), nullable=True)
    dh_emi = Column(DateTime(timezone=True), nullable=True)
    competencia = Column(String(7), nullable=True, index=True)

    perspectiva = Column(String(10), nullable=False, index=True)  # COMPRA | VENDA
    estabelecimento_cnpj = Column(String(14), nullable=False, index=True)
    contraparte_cnpj = Column(String(14), nullable=True, index=True)
    contraparte_nome = Column(String(255), nullable=True)

    supplier_profile_snapshot = Column(JSONB, nullable=True)
    perfil_tributario_codigo = Column(String(40), nullable=True, index=True)

    # Valores internos separados
    xml_cbs = Column(Numeric(18, 2), nullable=False, default=0)
    xml_ibs = Column(Numeric(18, 2), nullable=False, default=0)
    cerberus_cbs = Column(Numeric(18, 2), nullable=False, default=0)
    cerberus_ibs = Column(Numeric(18, 2), nullable=False, default=0)
    credito_estimado_cbs = Column(Numeric(18, 2), nullable=False, default=0)
    credito_estimado_ibs = Column(Numeric(18, 2), nullable=False, default=0)

    # Posições oficiais separadas (NULL = ainda sem retorno / insuficiente para saldo)
    cbs_oficial_a_apropriar = Column(Numeric(18, 2), nullable=True)
    cbs_oficial_disponivel = Column(Numeric(18, 2), nullable=True)
    cbs_oficial_utilizado = Column(Numeric(18, 2), nullable=True)
    cbs_debito_aberto = Column(Numeric(18, 2), nullable=True)
    cbs_debito_extinto = Column(Numeric(18, 2), nullable=True)

    ibs_oficial_a_apropriar = Column(Numeric(18, 2), nullable=True)
    ibs_oficial_disponivel = Column(Numeric(18, 2), nullable=True)
    ibs_oficial_utilizado = Column(Numeric(18, 2), nullable=True)
    ibs_debito_aberto = Column(Numeric(18, 2), nullable=True)
    ibs_debito_extinto = Column(Numeric(18, 2), nullable=True)

    # Estados independentes
    sync_status = Column(String(25), nullable=False, default="AGUARDANDO", index=True)
    cbs_situacao_oficial = Column(String(40), nullable=False, default="AGUARDANDO_RETORNO")
    ibs_situacao_oficial = Column(String(40), nullable=False, default="AGUARDANDO_RETORNO")
    conciliacao_status = Column(String(30), nullable=False, default="AGUARDANDO_RETORNO", index=True)
    valor_divergente_cbs = Column(Numeric(18, 2), nullable=False, default=0)
    valor_divergente_ibs = Column(Numeric(18, 2), nullable=False, default=0)
    cobertura_incompleta = Column(Boolean, nullable=False, default=False)

    ultima_atualizacao_oficial_em = Column(DateTime(timezone=True), nullable=True)
    ultima_sincronizacao_em = Column(DateTime(timezone=True), nullable=True)
    ultimo_erro_sync = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    events = relationship("IbsCbsAssistedEvent", back_populates="assisted_document", cascade="all, delete-orphan")


class IbsCbsOfficialFile(Base):
    __tablename__ = "ibscbs_official_files"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    sync_job_id = Column(UUID(as_uuid=True), ForeignKey("ibscbs_sync_jobs.id", ondelete="SET NULL"), nullable=True, index=True)

    esfera = Column(String(20), nullable=False)  # RFB_CBS | CGIBS_IBS
    origem = Column(String(30), nullable=False)  # RFB_URL_ASSINADA | CGIBS_PARTE | CGIBS_MANUAL
    nome_arquivo = Column(String(255), nullable=False)
    parte_numero = Column(Integer, nullable=True)
    sha256 = Column(String(64), nullable=False, index=True)
    tamanho_bytes = Column(Integer, nullable=False, default=0)
    conteudo_raw = Column(Text, nullable=False)

    status_processamento = Column(String(25), nullable=False, default="PENDENTE")  # PENDENTE | PROCESSADO | ERRO
    erro_detalhe = Column(Text, nullable=True)
    importado_por = Column(String(150), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now())


class IbsCbsSyncJob(Base):
    __tablename__ = "ibscbs_sync_jobs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)

    esfera = Column(String(20), nullable=False, index=True)  # RFB_CBS | CGIBS_IBS
    ambiente = Column(String(20), nullable=False, default="HOMOLOGACAO")
    operacao = Column(String(40), nullable=False)  # DEBITOS | CREDITOS | PAGAMENTOS | RECOLHIMENTOS | ARQUIVO_CGIBS

    ticket_rfb = Column(String(150), nullable=True, index=True)
    correlation_id_cgibs = Column(String(150), nullable=True, index=True)
    status = Column(String(25), nullable=False, default="PENDENTE", index=True)

    partes_esperadas = Column(Integer, nullable=False, default=1)
    partes_baixadas = Column(Integer, nullable=False, default=0)
    partes_importadas = Column(Integer, nullable=False, default=0)
    partes_com_falha = Column(Integer, nullable=False, default=0)
    parts_state = Column(JSONB, nullable=True)

    data_inicio_janela = Column(DateTime(timezone=True), nullable=True)
    data_fim_janela = Column(DateTime(timezone=True), nullable=True)
    expira_em = Column(DateTime(timezone=True), nullable=True)
    mensagem_erro = Column(Text, nullable=True)
    iniciado_por = Column(String(150), nullable=True)

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())


class IbsCbsAssistedEvent(Base):
    __tablename__ = "ibscbs_assisted_events"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "company_id",
            "tributo_esfera",
            "identificador_oficial",
            name="uq_ibscbs_assisted_ev_id",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    assisted_document_id = Column(UUID(as_uuid=True), ForeignKey("ibscbs_assisted_documents.id", ondelete="SET NULL"), nullable=True, index=True)

    access_key = Column(String(44), nullable=True, index=True)
    tributo_esfera = Column(String(10), nullable=False, index=True)  # CBS | IBS
    origem = Column(String(40), nullable=False)  # RFB_API | CGIBS_WEBHOOK | CGIBS_IMPORTACAO_MANUAL
    tipo_movimento = Column(String(40), nullable=False)
    competencia = Column(String(7), nullable=True, index=True)
    data_evento = Column(DateTime(timezone=True), nullable=True)
    data_referencia_saldo = Column(Date, nullable=True)
    valor = Column(Numeric(18, 2), nullable=False, default=0)
    identificador_oficial = Column(String(120), nullable=False)
    arquivo_origem_id = Column(UUID(as_uuid=True), ForeignKey("ibscbs_official_files.id", ondelete="SET NULL"), nullable=True)
    contraparte_cnpj = Column(String(14), nullable=True)
    contraparte_nome = Column(String(255), nullable=True)
    payload_resumo = Column(JSONB, nullable=True)
    vinculado_manual_por = Column(String(150), nullable=True)
    vinculado_em = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now())

    assisted_document = relationship("IbsCbsAssistedDocument", back_populates="events")


class IbsCbsAssistedGuide(Base):
    __tablename__ = "ibscbs_assisted_guides"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "company_id",
            "tributo_esfera",
            "identificador_oficial",
            name="uq_ibscbs_guide_id",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)

    tributo_esfera = Column(String(10), nullable=False, index=True)  # CBS | IBS
    modalidade = Column(String(20), nullable=False)  # RAD | PCONT
    numero_guia = Column(String(80), nullable=True)
    identificador_oficial = Column(String(120), nullable=False)
    competencia = Column(String(7), nullable=True, index=True)
    vencimento = Column(Date, nullable=True)

    valor_principal = Column(Numeric(18, 2), nullable=False, default=0)
    juros = Column(Numeric(18, 2), nullable=False, default=0)
    multa = Column(Numeric(18, 2), nullable=False, default=0)
    valor_total = Column(Numeric(18, 2), nullable=False, default=0)
    data_arrecadacao = Column(DateTime(timezone=True), nullable=True)
    status_guia = Column(String(35), nullable=False, default="AGUARDANDO_CONFIRMACAO", index=True)
    arquivo_origem_id = Column(UUID(as_uuid=True), ForeignKey("ibscbs_official_files.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    items = relationship("IbsCbsAssistedGuideItem", back_populates="guide", cascade="all, delete-orphan")


class IbsCbsAssistedGuideItem(Base):
    __tablename__ = "ibscbs_assisted_guide_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    guide_id = Column(UUID(as_uuid=True), ForeignKey("ibscbs_assisted_guides.id", ondelete="CASCADE"), nullable=False, index=True)
    assisted_document_id = Column(UUID(as_uuid=True), ForeignKey("ibscbs_assisted_documents.id", ondelete="SET NULL"), nullable=True, index=True)
    access_key = Column(String(44), nullable=True, index=True)
    valor_vinculado = Column(Numeric(18, 2), nullable=False, default=0)
    perspectiva = Column(String(20), nullable=True)  # CONTRIBUINTE | ADQUIRENTE

    guide = relationship("IbsCbsAssistedGuide", back_populates="items")


class IbsCbsConnectorConfig(Base):
    __tablename__ = "ibscbs_connector_configs"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "company_id",
            "esfera",
            "ambiente",
            name="uq_ibscbs_connector_cfg",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)

    esfera = Column(String(20), nullable=False)  # RFB_CBS | CGIBS_IBS
    ambiente = Column(String(20), nullable=False, default="HOMOLOGACAO")  # HOMOLOGACAO | PRODUCAO
    cnpj_base = Column(String(8), nullable=True)
    client_id = Column(String(255), nullable=True)
    client_secret_enc = Column(Text, nullable=True)
    token_contrib_enc = Column(Text, nullable=True)
    certificado_pfx_enc = Column(Text, nullable=True)
    certificado_senha_enc = Column(Text, nullable=True)
    ativo = Column(Boolean, nullable=False, default=False)
    configuracao_pendente = Column(Boolean, nullable=False, default=True)
    ultimo_sucesso_em = Column(DateTime(timezone=True), nullable=True)
    ultimo_erro = Column(Text, nullable=True)
    updated_by = Column(String(150), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())
