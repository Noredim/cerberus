from sqlalchemy import Column, String, Boolean, DateTime, Date, ForeignKey, Text, UniqueConstraint, Integer
from sqlalchemy.orm import relationship
from src.core.base import Base
from datetime import datetime
import uuid
from sqlalchemy.dialects.postgresql import UUID, JSONB
from typing import Optional

# Explicitly ensure related models are registered in the mapper registry
from src.modules.catalog.models import City, State
from src.modules.tenants.models import Tenant

class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint('tenant_id', 'cnpj', name='uq_customer_tenant_cnpj'),
    )

    id = Column(String, primary_key=True, index=True, default=lambda: str(uuid.uuid4()))
    tenant_id = Column(String, index=True, nullable=False)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True)
    
    # Identificação
    codigo_cliente_service = Column(Integer, nullable=True) # Inside ERP Client Code
    cnpj = Column(String, index=True, nullable=False)
    razao_social = Column(String, nullable=False)
    nome_fantasia = Column(String)
    
    # Categorização
    tipo = Column(String(20), nullable=False, default="PRIVADO") # PRIVADO, PUBLICO
    esfera = Column(String(20)) # MUNICIPAL, ESTADUAL, FEDERAL, AUTARQUIA
    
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
    inscricao_estadual = Column(String(50), nullable=True)
    municipio_ibge = Column(String(10), nullable=True)
    contribuinte_ibscbs = Column(Boolean, default=False)
    natureza_juridica_codigo = Column(String(20), nullable=True)
    esfera_ente_publico = Column(String(30), nullable=True)  # UNIAO, ESTADO, DF, MUNICIPAL, CONSORCIO_PUBLICO, EMPRESA_PUBLICA_SEM
    elegivel_art_144_ii = Column(Boolean, default=False)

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
    rfb_raw_json = Column(JSONB, nullable=True)
    
    # Dados completos da Ficha Cadastral (PF/PJ, Representantes, Local Monitorado, Contatos de Emergência, Anexos)
    ficha_cadastral_data = Column(JSONB, nullable=True)
    ficha_cadastral_updated_at = Column(DateTime(timezone=True), nullable=True)
    
    # Status e Auditoria
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    city = relationship("City")
    state = relationship("State")

    @property
    def city_nome(self) -> Optional[str]:
        try:
            return self.city.nome if self.city else None
        except Exception:
            return None

    @property
    def state_sigla(self) -> Optional[str]:
        try:
            return self.state.sigla if self.state else None
        except Exception:
            return None

