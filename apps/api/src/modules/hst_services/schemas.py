from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field


class HstServiceBase(BaseModel):
    categoria: str = Field(..., min_length=1, max_length=120)
    nome: str = Field(..., min_length=1, max_length=255)
    unidade: str = Field(default="un.", max_length=30)
    minutos_un: Decimal = Field(default=Decimal("0"))
    hst_un: Decimal = Field(default=Decimal("0"))
    equipe: Optional[str] = Field(default="Tabela HST", max_length=120)
    origem_quantidade: Optional[str] = Field(default="Digitada no projeto", max_length=255)
    custo_proprio: Decimal = Field(default=Decimal("0"))
    compra_alvo: Decimal = Field(default=Decimal("0"))
    teto_compra: Decimal = Field(default=Decimal("0"))
    valor_venda: Decimal = Field(default=Decimal("0"))
    ativo: bool = True
    observacao: Optional[str] = None


class HstServiceCreate(HstServiceBase):
    pass


class HstServiceUpdate(BaseModel):
    categoria: Optional[str] = Field(default=None, min_length=1, max_length=120)
    nome: Optional[str] = Field(default=None, min_length=1, max_length=255)
    unidade: Optional[str] = Field(default=None, max_length=30)
    minutos_un: Optional[Decimal] = None
    hst_un: Optional[Decimal] = None
    equipe: Optional[str] = Field(default=None, max_length=120)
    origem_quantidade: Optional[str] = Field(default=None, max_length=255)
    custo_proprio: Optional[Decimal] = None
    compra_alvo: Optional[Decimal] = None
    teto_compra: Optional[Decimal] = None
    valor_venda: Optional[Decimal] = None
    ativo: Optional[bool] = None
    observacao: Optional[str] = None


class HstServiceResponse(HstServiceBase):
    id: UUID
    tenant_id: str
    company_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
