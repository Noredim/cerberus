from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
import re
from uuid import UUID
from datetime import datetime
from typing import Optional, List, Dict, Any
from enum import Enum

# Fields that should NOT be uppercased (numeric codes, emails, etc.)
_SKIP_UPPER = {'ncm_codigo', 'cest_codigo', 'cmt_codigo', 'nbs_codigo', 'gtin', 'email', 'codigo_service'}

def _uppercase_strings(data: dict, skip: set = _SKIP_UPPER) -> dict:
    """Uppercase all string values in a dict, skipping specified keys."""
    if not isinstance(data, dict):
        return data
    for key, val in data.items():
        if key not in skip and isinstance(val, str):
            data[key] = val.upper()
    return data

class ProductType(str, Enum):
    EQUIPAMENTO = "EQUIPAMENTO"
    SERVICO = "SERVICO"
    LICENCA = "LICENCA"

class ProductFinalidade(str, Enum):
    REVENDA = "REVENDA"
    ATIVO = "ATIVO"

class ProductBase(BaseModel):
    company_id: UUID
    nome: str
    codigo_service: Optional[int] = None
    descricao: Optional[str] = None
    tipo: ProductType
    finalidade: ProductFinalidade
    unidade: Optional[str] = None
    categoria: Optional[str] = None
    marca: Optional[str] = None
    fabricante: Optional[str] = None
    modelo: Optional[str] = None
    part_number: Optional[str] = None
    ncm_codigo: Optional[str] = None
    cest_codigo: Optional[str] = None
    cmt_codigo: Optional[str] = None
    nbs_codigo: Optional[str] = None
    gtin: Optional[str] = None
    unidade_tributavel: Optional[str] = None
    fator_conversao_tributavel: Optional[float] = 1.0
    ativo: bool = True

    @model_validator(mode='before')
    @classmethod
    def uppercase_all(cls, data):
        return _uppercase_strings(data) if isinstance(data, dict) else data

    @field_validator('ncm_codigo', mode='before')
    @classmethod
    def clean_ncm(cls, v):
        if v is None: return v
        return re.sub(r'\D', '', v) if isinstance(v, str) else v

class ProductSupplierCreate(BaseModel):
    model_config = ConfigDict(extra='ignore')

    supplier_id: str
    codigo_externo: str
    unidade: str
    fator_conversao: str

class ProductSupplierOut(ProductSupplierCreate):
    id: UUID
    product_id: UUID
    created_at: datetime
    updated_at: datetime
    
    model_config = ConfigDict(from_attributes=True)

class ProductCreate(ProductBase):
    codigo: Optional[str] = None # Optional because it can be auto-generated
    suppliers: List[ProductSupplierCreate] = []

class ProductUpdate(BaseModel):
    company_id: Optional[UUID] = None
    codigo_service: Optional[int] = None
    nome: Optional[str] = None
    descricao: Optional[str] = None
    tipo: Optional[ProductType] = None
    finalidade: Optional[ProductFinalidade] = None
    unidade: Optional[str] = None
    categoria: Optional[str] = None
    marca: Optional[str] = None
    fabricante: Optional[str] = None
    modelo: Optional[str] = None
    part_number: Optional[str] = None
    ncm_codigo: Optional[str] = None
    cest_codigo: Optional[str] = None
    cmt_codigo: Optional[str] = None
    nbs_codigo: Optional[str] = None
    gtin: Optional[str] = None
    unidade_tributavel: Optional[str] = None
    fator_conversao_tributavel: Optional[float] = None
    ativo: Optional[bool] = None
    suppliers: Optional[List[ProductSupplierCreate]] = None

    @model_validator(mode='before')
    @classmethod
    def uppercase_all(cls, data):
        return _uppercase_strings(data) if isinstance(data, dict) else data

    @field_validator('ncm_codigo', mode='before')
    @classmethod
    def clean_ncm(cls, v):
        if v is None: return v
        return re.sub(r'\D', '', v) if isinstance(v, str) else v

from src.modules.tax_benefits.schemas import TaxBenefitOut

class ProductOut(ProductBase):
    id: UUID
    tenant_id: str
    codigo: str
    created_at: datetime
    updated_at: datetime
    
    # Reference Prices
    vlr_referencia_revenda: Optional[float] = None
    vlr_referencia_uso_consumo: Optional[float] = None
    orcamento_referencia_revenda_id: Optional[UUID] = None
    orcamento_referencia_uso_consumo_id: Optional[UUID] = None
    data_atualizacao_revenda: Optional[datetime] = None
    data_atualizacao_uso_consumo: Optional[datetime] = None
    # Inside ERP Integration Data
    inside_last_sync_at: Optional[datetime] = None
    inside_cached_custo: Optional[float] = None
    inside_cached_saldo: Optional[float] = None
    inside_cached_preco: Optional[float] = None
    inside_cached_raw: Optional[Dict[str, Any]] = None
    data_ultima_entrada: Optional[datetime] = None
    correlated_product_id: Optional[UUID] = None
    
    inside_stocks: List["ProductInsideStockOut"] = []
    tax_benefits: List[TaxBenefitOut] = []
    suppliers: List[ProductSupplierOut] = []
    ibscbs_enquadramento: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(from_attributes=True)


class ProductInsideStockOut(BaseModel):
    id: UUID
    product_id: UUID
    empresa_erp: str
    tipo_estoque: str
    cod_estoque: Optional[str] = None
    cod_produto_erp: int
    saldo: float = 0.0
    custo: float = 0.0
    preco: float = 0.0
    data_ultima_entrada: Optional[datetime] = None
    last_sync_at: datetime
    raw_data: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(from_attributes=True)

class MvaLookupResult(BaseModel):
    mva_percent: Optional[float] = None
    ncm_base: Optional[str] = None
    description: Optional[str] = None
    found: bool = False

ProductOut.model_rebuild()
