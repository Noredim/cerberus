from sqlalchemy import Column, String, DateTime, Numeric, Date, Boolean, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB
from src.core.base import Base
from src.modules.tenants.models import Tenant
from src.modules.catalog.models import State, City  # FKs: companies
from src.modules.users.models import User
import uuid
from sqlalchemy.sql import func

class CnaeCatalog(Base):
    __tablename__ = "cnae_catalog"
    cnae_codigo = Column(String(20), primary_key=True)
    descricao = Column(String, nullable=False)
    versao = Column(String(50), default="2.0")
    created_at = Column(DateTime(timezone=True), default=func.now())

class Company(Base):
    __tablename__ = "companies"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(50), default="ATIVA")
    tipo = Column(String(50), default="MATRIZ") # MATRIZ, FILIAL
    cnpj = Column(String(14), nullable=False)
    razao_social = Column(String(255), nullable=False)
    nome_fantasia = Column(String(255))
    natureza_juridica_codigo = Column(String(10))
    natureza_juridica_descricao = Column(String(255))
    data_abertura = Column(Date)
    situacao_cadastral = Column(String(100))
    porte = Column(String(100))
    capital_social = Column(Numeric(15, 2))
    email = Column(String(255))
    telefone = Column(String(50))
    
    logradouro = Column(String(255))
    numero = Column(String(50))
    complemento = Column(String(255))
    bairro = Column(String(255))
    cep = Column(String(20))
    municipality_id = Column(String, ForeignKey("cities.id"), nullable=False)
    state_id = Column(String, ForeignKey("states.id"), nullable=False)
    
    logo_url = Column(String(500))
    
    origem_dados_cnpj = Column(String(50), default="INTEGRACAO")
    cnpj_snapshot_json = Column(JSONB)
    
    # CNPJ Integration Metadata
    cnpj_consultado_em = Column(DateTime(timezone=True))
    cnpj_consulta_origem = Column(String(50), default="MANUAL") # MANUAL, RECEITAWS, CACHE
    cnpj_json_ultimo_retorno = Column(JSONB)
    cnpj_status_ultima_consulta = Column(String(50))
    cnpj_mensagem_ultima_consulta = Column(String(255))
    
    nomenclatura_orcamento = Column(String(20), default="OV")
    numero_proposta = Column(Integer, default=1)
    
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    cnaes = relationship("CompanyCnae", back_populates="company", cascade="all, delete-orphan")
    users = relationship("UserCompany", back_populates="company", cascade="all, delete-orphan")
    tax_profiles = relationship("CompanyTaxProfile", back_populates="company", cascade="all, delete-orphan")
    benefits = relationship("CompanyBenefit", back_populates="company", cascade="all, delete-orphan")
    qsa = relationship("CompanyQsa", back_populates="company", cascade="all, delete-orphan")
    sales_parameters = relationship("CompanySalesParameter", back_populates="company", uselist=False, cascade="all, delete-orphan")
    commercial_policies = relationship("CommercialPolicy", back_populates="company", cascade="all, delete-orphan")
    sales_teams = relationship("SalesTeam", back_populates="company", cascade="all, delete-orphan")
    document_rules = relationship("CompanyDocumentRule", back_populates="company", cascade="all, delete-orphan")
    inside_config = relationship("CompanyInsideConfig", back_populates="company", uselist=False, cascade="all, delete-orphan")
    city = relationship("City")
    state = relationship("State")

class CompanyCnae(Base):
    __tablename__ = "company_cnaes"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    cnae_codigo = Column(String(20), nullable=False)
    tipo = Column(String(20), nullable=False) # PRIMARIO, SECUNDARIO
    created_at = Column(DateTime(timezone=True), default=func.now())

    company = relationship("Company", back_populates="cnaes")

class CompanyTaxProfile(Base):
    __tablename__ = "company_tax_profiles"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    vigencia_inicio = Column(Date, nullable=False)
    vigencia_fim = Column(Date, nullable=True) # Null = API's active profile
    regime_tributario = Column(String(50), nullable=False)
    contribuinte_icms = Column(Boolean, default=False)
    contribuinte_iss = Column(Boolean, default=True)
    inscricao_estadual = Column(String(50))
    inscricao_municipal = Column(String(50))
    regime_iss = Column(String(50), default='FIXO')
    regime_icms = Column(String(50), default='NAO_APLICA')
    perfil_tarifario_st = Column(Boolean, default=True)
    # IBS/CBS (LC 214/2025)
    contribuinte_ibscbs = Column(Boolean, default=False)
    regime_apuracao_ibscbs = Column(String(40), default='REGULAR')  # REGULAR, SIMPLES_DAS, SIMPLES_OPCAO_REGULAR, NAO_CONTRIBUINTE
    optante_simples_regular_ibscbs = Column(Boolean, default=False)
    vigencia_opcao_ibscbs_inicio = Column(Date, nullable=True)
    vigencia_opcao_ibscbs_fim = Column(Date, nullable=True)
    municipio_ibge = Column(String(10), nullable=True)
    cnpj_matriz_vinculo = Column(String(20), nullable=True)
    observacoes = Column(String)
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    company = relationship("Company", back_populates="tax_profiles")

class TaxBenefit(Base):
    __tablename__ = "tax_benefits"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    nome = Column(String(255), nullable=False)
    descricao = Column(String)
    esfera = Column(String(50), nullable=False)
    tributo_alvo = Column(String(50), nullable=False)
    tipo_beneficio = Column(String(100), nullable=False)
    regra_json = Column(JSONB, nullable=False) # MUST match the strict Pydantic Rule schemas
    requer_habilitacao = Column(Boolean, default=False)
    documento_base = Column(String(255))
    ativo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    companies = relationship("CompanyBenefit", back_populates="benefit", cascade="all, delete-orphan")

class CompanyBenefit(Base):
    __tablename__ = "company_benefits"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    benefit_id = Column(UUID(as_uuid=True), ForeignKey("tax_benefits.id", ondelete="CASCADE"), nullable=False)
    vigencia_inicio = Column(Date, nullable=False)
    vigencia_fim = Column(Date)
    prioridade = Column(Integer, default=100)
    status = Column(String(50), default='ATIVO')
    observacao = Column(String)
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    company = relationship("Company", back_populates="benefits")
    benefit = relationship("TaxBenefit", back_populates="companies")

class CompanySalesParameter(Base):
    __tablename__ = "company_sales_parameters"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, unique=True)
    
    mkp_padrao = Column(Numeric(10, 2), default=0.00)
    despesa_administrativa = Column(Numeric(5, 2), default=0.00)
    comissionamento = Column(Numeric(5, 2), default=0.00)
    pis = Column(Numeric(5, 2), default=0.00)
    cofins = Column(Numeric(5, 2), default=0.00)
    csll = Column(Numeric(5, 2), default=0.00)
    irpj = Column(Numeric(5, 2), default=0.00)
    iss = Column(Numeric(5, 2), default=0.00)
    icms_interno = Column(Numeric(5, 2), default=0.00)
    icms_externo = Column(Numeric(5, 2), default=0.00)
    frete_venda_padrao = Column(Numeric(5, 2), default=0.00)

    # Per-operation-type parameters
    mkp_padrao_venda = Column(Numeric(10, 2), default=0.00)
    despesa_administrativa_venda = Column(Numeric(5, 2), default=0.00)
    comissionamento_venda = Column(Numeric(5, 2), default=0.00)
    pis_venda = Column(Numeric(5, 2), default=0.00)
    cofins_venda = Column(Numeric(5, 2), default=0.00)
    csll_venda = Column(Numeric(5, 2), default=0.00)
    irpj_venda = Column(Numeric(5, 2), default=0.00)
    iss_venda = Column(Numeric(5, 2), default=0.00)
    icms_interno_venda = Column(Numeric(5, 2), default=0.00)
    icms_externo_venda = Column(Numeric(5, 2), default=0.00)

    mkp_padrao_locacao = Column(Numeric(10, 2), default=0.00)
    despesa_administrativa_locacao = Column(Numeric(5, 2), default=0.00)
    comissionamento_locacao = Column(Numeric(5, 2), default=0.00)
    pis_locacao = Column(Numeric(5, 2), default=0.00)
    cofins_locacao = Column(Numeric(5, 2), default=0.00)
    csll_locacao = Column(Numeric(5, 2), default=0.00)
    irpj_locacao = Column(Numeric(5, 2), default=0.00)
    iss_locacao = Column(Numeric(5, 2), default=0.00)
    icms_interno_locacao = Column(Numeric(5, 2), default=0.00)
    icms_externo_locacao = Column(Numeric(5, 2), default=0.00)

    mkp_padrao_comodato = Column(Numeric(10, 2), default=0.00)
    despesa_administrativa_comodato = Column(Numeric(5, 2), default=0.00)
    comissionamento_comodato = Column(Numeric(5, 2), default=0.00)
    pis_comodato = Column(Numeric(5, 2), default=0.00)
    cofins_comodato = Column(Numeric(5, 2), default=0.00)
    csll_comodato = Column(Numeric(5, 2), default=0.00)
    irpj_comodato = Column(Numeric(5, 2), default=0.00)
    iss_comodato = Column(Numeric(5, 2), default=0.00)
    icms_interno_comodato = Column(Numeric(5, 2), default=0.00)
    icms_externo_comodato = Column(Numeric(5, 2), default=0.00)

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    company = relationship("Company", back_populates="sales_parameters")


class CompanyCnpjQueryLog(Base):
    __tablename__ = "company_cnpj_query_logs"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True)
    cnpj_consultado = Column(String(14), nullable=False)
    provider = Column(String(50), nullable=False)
    http_status = Column(Integer)
    provider_status = Column(String(50))
    response_time_ms = Column(Integer)
    from_cache = Column(Boolean, default=False)
    response_body_json = Column(JSONB)
    mapped_body_json = Column(JSONB)
    consulted_at = Column(DateTime(timezone=True), default=func.now())
    consulted_by_user_id = Column(String, nullable=True)

class CnpjQueryCache(Base):
    __tablename__ = "cnpj_query_cache"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cnpj = Column(String(14), index=True, nullable=False)
    provider = Column(String(50), nullable=False)
    response_body_json = Column(JSONB)
    mapped_body_json = Column(JSONB)
    fetched_at = Column(DateTime(timezone=True), default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=False)
    hash_resposta = Column(String(255))
    status = Column(String(50))

class CompanyQsa(Base):
    __tablename__ = "company_qsa"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    nome = Column(String(255), nullable=False)
    qualificacao = Column(String(255))
    pais_origem = Column(String(255))
    nome_rep_legal = Column(String(255))
    qualificacao_rep_legal = Column(String(255))
    created_at = Column(DateTime(timezone=True), default=func.now())

    company = relationship("Company", back_populates="qsa")

class CommercialPolicy(Base):
    __tablename__ = "company_commercial_policies"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    nome_politica = Column(String(25), nullable=False)
    fator_limite = Column(Numeric(10, 4), nullable=False)
    manutencao_ano_percentual = Column(Numeric(5, 2), nullable=False)
    comissao_percentual = Column(Numeric(5, 2), nullable=False)
    tipo_comissionamento = Column(String(50), nullable=False, default="TRADICIONAL")
    dsr_percentual = Column(Numeric(5, 2), nullable=False, default=0.0)
    fgts_percentual = Column(Numeric(5, 2), nullable=False, default=0.0)
    inss_percentual = Column(Numeric(5, 2), nullable=False, default=0.0)
    demais_incidencias_percentual = Column(Numeric(5, 2), nullable=False, default=0.0)
    despesa_operacional_percentual = Column(Numeric(5, 2), nullable=False, default=0.0)
    ativo = Column(Boolean, default=True)
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    company = relationship("Company", back_populates="commercial_policies")
    roles = relationship("CommercialPolicyRole", back_populates="policy", cascade="all, delete-orphan")
    service_commissions = relationship("CommercialPolicyServiceCommission", back_populates="policy", cascade="all, delete-orphan")

class CommercialPolicyRole(Base):
    __tablename__ = "company_commercial_policy_roles"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    policy_id = Column(UUID(as_uuid=True), ForeignKey("company_commercial_policies.id", ondelete="CASCADE"), nullable=False)
    role_id = Column(String, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=func.now())

    policy = relationship("CommercialPolicy", back_populates="roles")


class CommercialPolicyServiceCommission(Base):
    __tablename__ = "commercial_policy_service_commissions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commercial_policy_id = Column(UUID(as_uuid=True), ForeignKey("company_commercial_policies.id", ondelete="CASCADE"), nullable=False, index=True)
    own_service_id = Column(UUID(as_uuid=True), ForeignKey("own_services.id", ondelete="CASCADE"), nullable=False, index=True)
    commission_installments = Column(Integer, nullable=False)
    ativo = Column(Boolean, default=True, nullable=False)
    display_order = Column(Integer, nullable=True)
    tenant_id = Column(String, nullable=False, index=True)

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    policy = relationship("CommercialPolicy", back_populates="service_commissions")
    own_service = relationship("OwnService")


class SalesTeam(Base):
    __tablename__ = "company_sales_teams"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    nome = Column(String(100), nullable=False)
    papel_timbrado_id = Column(UUID(as_uuid=True), ForeignKey("papel_timbrado.id", ondelete="SET NULL"), nullable=True, index=True)
    nomenclatura_orcamento = Column(String(20), nullable=True)
    numero_proposta = Column(Integer, default=1, nullable=False)
    ativo = Column(Boolean, default=True, nullable=False)
    permite_venda_express = Column(Boolean, default=False, nullable=False)
    utiliza_apenas_itens_erp = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    company = relationship("Company", back_populates="sales_teams")
    papel_timbrado = relationship("Letterhead")
    members = relationship("SalesTeamMember", back_populates="sales_team", cascade="all, delete-orphan")
    policies = relationship("SalesTeamPolicy", back_populates="sales_team", cascade="all, delete-orphan")


class SalesTeamMember(Base):
    __tablename__ = "company_sales_team_members"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sales_team_id = Column(UUID(as_uuid=True), ForeignKey("company_sales_teams.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    cargo = Column(String(20), nullable=False)  # "GERENTE" ou "VENDEDOR"

    sales_team = relationship("SalesTeam", back_populates="members")
    user = relationship("User")


class SalesTeamPolicy(Base):
    __tablename__ = "company_sales_team_policies"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sales_team_id = Column(UUID(as_uuid=True), ForeignKey("company_sales_teams.id", ondelete="CASCADE"), nullable=False)
    commercial_policy_id = Column(UUID(as_uuid=True), ForeignKey("company_commercial_policies.id", ondelete="CASCADE"), nullable=False)

    sales_team = relationship("SalesTeam", back_populates="policies")
    policy = relationship("CommercialPolicy")


class CompanyDocumentRule(Base):
    """Regras de vinculação de Modelos de Documentos por Equipe de Venda na Empresa."""
    __tablename__ = "company_document_rules"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    tipo_documento = Column(String(50), nullable=False)  # PROPOSTA_COMERCIAL, CONTRATO_CLIENTE
    sales_team_id = Column(UUID(as_uuid=True), ForeignKey("company_sales_teams.id", ondelete="CASCADE"), nullable=False, index=True)
    document_template_id = Column(UUID(as_uuid=True), ForeignKey("documento_modelo.id", ondelete="SET NULL"), nullable=True, index=True)

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    company = relationship("Company", back_populates="document_rules")
    sales_team = relationship("SalesTeam")
    document_template = relationship("DocumentTemplate")

    __table_args__ = (
        UniqueConstraint("company_id", "tipo_documento", "sales_team_id", name="uq_company_doc_rule_team"),
    )


class CompanyInsideConfig(Base):
    """Configuração de Integração com Inside ERP (Service OnPremises) por Empresa (Ambiente Duplo: Serviços vs Produtos)."""
    __tablename__ = "company_inside_configs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, unique=True)
    
    # Configuração Geral / Legada
    base_url = Column(String(255), nullable=True)
    hash_token = Column(String(255), nullable=True)
    cod_unidade = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=False, nullable=False)

    # Ambiente A (Base de Serviços)
    servicos_base_url = Column(String(255), nullable=True)
    servicos_hash_token = Column(String(255), nullable=True)
    servicos_cod_unidade = Column(Integer, nullable=True)
    servicos_is_active = Column(Boolean, default=False, nullable=False)

    # Ambiente B (Base de Produtos, Locação e Comodato)
    produtos_base_url = Column(String(255), nullable=True)
    produtos_hash_token = Column(String(255), nullable=True)
    produtos_cod_unidade = Column(Integer, nullable=True)
    produtos_is_active = Column(Boolean, default=False, nullable=False)

    # Ambiente C (Consulta de Estoque & Custos em Tempo Real)
    estoque_base_url = Column(String(255), nullable=True)
    estoque_api_key = Column(String(255), nullable=True)
    estoque_cod_empresa = Column(String(50), nullable=True)
    estoque_tipo_padrao = Column(String(50), default="NOVOS", nullable=True)
    estoque_is_active = Column(Boolean, default=False, nullable=False)

    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())

    company = relationship("Company", back_populates="inside_config")


from src.modules.own_services.models import OwnService  # noqa: F401
from src.modules.document_templates.models import DocumentTemplate  # noqa: F401






