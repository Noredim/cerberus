import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Boolean, Integer, Text, DateTime, ForeignKey, UniqueConstraint, Index
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from src.core.base import Base


class WarsLabConfig(Base):
    """Configuração por empresa para a integração bidirecional Cerberus ↔ Wars Lab Projetos."""
    __tablename__ = "wars_lab_configs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)

    # Credenciais de entrada (Wars Lab -> Cerberus) guardadas somente como hash
    inbound_header_name = Column(String(80), nullable=False, default="X-API-KEY")
    inbound_key_hash = Column(String(128), nullable=True)
    inbound_token_hash = Column(String(128), nullable=True)
    inbound_key_preview = Column(String(32), nullable=True)

    # Credenciais de saída (Cerberus -> Wars Lab) criptografadas com Fernet
    outbound_return_url = Column(String(500), nullable=True)
    outbound_key_enc = Column(Text, nullable=True)
    outbound_token_enc = Column(Text, nullable=True)

    # Regras de roteamento na Venda Express
    segment_team_map = Column(JSONB, nullable=False, default=dict)  # {"stelseg": "<uuid>", "stelmat": "<uuid>", "privado": "<uuid>"}
    default_sales_team_id = Column(UUID(as_uuid=True), ForeignKey("company_sales_teams.id", ondelete="SET NULL"), nullable=True)
    default_payment_method_id = Column(UUID(as_uuid=True), ForeignKey("formas_pagamento.id", ondelete="SET NULL"), nullable=True)
    is_active = Column(Boolean, nullable=False, default=False)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class WarsLabOpportunity(Base):
    """Vínculo entre um projeto do Wars Lab e uma Venda Express no Cerberus, com cache idempotente."""
    __tablename__ = "wars_lab_opportunities"
    __table_args__ = (
        UniqueConstraint("company_id", "id_externo", name="uq_wars_lab_company_id_externo"),
        Index("ix_wars_lab_opp_idempotency", "company_id", "last_idempotency_key"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    sales_budget_id = Column(UUID(as_uuid=True), ForeignKey("sales_budgets.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)

    id_externo = Column(String(120), nullable=False, index=True)
    oportunidade_codigo = Column(String(60), nullable=False, index=True)
    projeto_nome = Column(String(255), nullable=True)
    segmento = Column(String(50), nullable=True)
    sistema = Column(String(50), nullable=True)
    tipo = Column(String(30), nullable=False, default="venda")  # venda | comodato
    prazo_meses = Column(Integer, nullable=True)

    last_evento = Column(String(30), nullable=True)
    last_versao = Column(Integer, nullable=False, default=1)
    wars_lab_status = Column(String(40), nullable=False, default="precificado")
    descontos_aplicados = Column(JSONB, nullable=True)

    last_idempotency_key = Column(String(255), nullable=True)
    last_response_json = Column(JSONB, nullable=True)
    last_inbound_payload = Column(JSONB, nullable=True)
    last_returned_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    sales_budget = relationship("SalesBudget", foreign_keys=[sales_budget_id])


class WarsLabLog(Base):
    """Log de auditoria das requisições inbound (Wars Lab -> Cerberus) e outbound (Cerberus -> Wars Lab)."""
    __tablename__ = "wars_lab_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    sales_budget_id = Column(UUID(as_uuid=True), ForeignKey("sales_budgets.id", ondelete="SET NULL"), nullable=True, index=True)

    direction = Column(String(20), nullable=False, index=True)  # INBOUND | OUTBOUND
    endpoint = Column(String(255), nullable=False)
    http_method = Column(String(10), nullable=False, default="POST")
    status_code = Column(Integer, nullable=True)
    idempotency_key = Column(String(255), nullable=True)
    id_externo = Column(String(120), nullable=True, index=True)
    request_payload = Column(JSONB, nullable=True)
    response_payload = Column(JSONB, nullable=True)
    latency_ms = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
