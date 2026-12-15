from sqlalchemy import Column, String, Boolean, DateTime, Date, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from src.core.base import Base
from datetime import datetime
import uuid
from sqlalchemy.dialects.postgresql import UUID, JSONB

class Supplier(Base):
    __tablename__ = "suppliers"

    id = Column(String, primary_key=True, index=True, default=lambda: str(uuid.uuid4()))
    tenant_id = Column(String, index=True, nullable=False)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True)
    
    # Identificação
    cnpj = Column(String, index=True, nullable=False)
    razao_social = Column(String, nullable=False)
    nome_fantasia = Column(String)
    
    # Contato
    email = Column(String)
    telefone = Column(String)
    
    # Endereço
    cep = Column(String)
    logradouro = Column(String)
    numero = Column(String)
    complemento = Column(String)
    bairro = Column(String)
    
    # Relacionamentos com catálogo
    municipality_id = Column(String, ForeignKey("cities.id"))
    state_id = Column(String, ForeignKey("states.id"))

    # Perfil Fiscal e IBS/CBS (LC 214/2025)
    crt = Column(String(5), nullable=True)
    inscricao_estadual = Column(String(50), nullable=True)
    municipio_ibge = Column(String(10), nullable=True)
    contribuinte_ibscbs = Column(Boolean, default=False)
    forma_apuracao_ibscbs = Column(String(40), default="PENDENTE_COMPROVACAO")
    status_comprovacao_ibscbs = Column(String(30), default="PENDENTE_COMPROVACAO")
    semestre_opcao_regular = Column(String(10), nullable=True)
    fonte_confirmacao_ibscbs = Column(String(100), nullable=True)
    data_consulta_ibscbs = Column(DateTime(timezone=True), nullable=True)
    cnpj_matriz_vinculo = Column(String(20), nullable=True)

    # Dados ReceitaWS (Simples, SIMEI, Situação, EFR)
    simples_optante = Column(Boolean, nullable=True)
    simples_data_opcao = Column(Date, nullable=True)
    simples_data_exclusao = Column(Date, nullable=True)
    simei_optante = Column(Boolean, nullable=True)
    simei_data_opcao = Column(Date, nullable=True)
    simei_data_exclusao = Column(Date, nullable=True)
    situacao_cadastral = Column(String(50), nullable=True)
    data_situacao = Column(Date, nullable=True)
    motivo_situacao = Column(String(255), nullable=True)
    situacao_especial = Column(String(150), nullable=True)
    data_situacao_especial = Column(Date, nullable=True)
    efr = Column(String(150), nullable=True)
    rfb_ultima_atualizacao = Column(DateTime(timezone=True), nullable=True)
    ultima_atualizacao = Column(DateTime(timezone=True), nullable=True)
    rfb_raw_json = Column(JSONB, nullable=True)
    
    # Status e Auditoria
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    city = relationship("City")
    state = relationship("State")
    tax_profiles = relationship("SupplierTaxProfile", back_populates="supplier", cascade="all, delete-orphan")

    @property
    def uf(self):
        return self.state.sigla if self.state else None


class SupplierTaxProfile(Base):
    """Histórico do perfil fiscal do fornecedor por vigência (LC 214/2025)."""
    __tablename__ = "supplier_tax_profiles"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id = Column(String, ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True)

    vigencia_inicio = Column(Date, nullable=False)
    vigencia_fim = Column(Date, nullable=True)
    crt = Column(String(5), nullable=True)
    regime_geral = Column(String(40), nullable=False, default="REGULAR")
    contribuinte_ibscbs = Column(Boolean, default=False)
    forma_apuracao_ibscbs = Column(String(40), nullable=False, default="PENDENTE_COMPROVACAO")
    semestre_opcao_regular = Column(String(10), nullable=True)
    status_comprovacao = Column(String(30), nullable=False, default="PENDENTE_COMPROVACAO")
    fonte_confirmacao = Column(String(100), nullable=True)
    data_consulta = Column(DateTime(timezone=True), nullable=True)
    observacoes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    supplier = relationship("Supplier", back_populates="tax_profiles")
