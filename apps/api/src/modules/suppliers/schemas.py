from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from typing import Optional, List, Any, Dict
import re
from datetime import datetime, date
from uuid import UUID

_SKIP_UPPER = {'cnpj', 'cep', 'email', 'municipality_id', 'state_id'}

def _uppercase_strings(data: dict, skip: set = _SKIP_UPPER) -> dict:
    if not isinstance(data, dict):
        return data
    for key, val in data.items():
        if key not in skip and isinstance(val, str):
            data[key] = val.upper()
    return data

class SupplierBase(BaseModel):
    company_id: Optional[UUID] = None
    cnpj: str = Field(..., min_length=14, max_length=14)
    razao_social: str
    nome_fantasia: Optional[str] = None
    email: Optional[str] = None
    telefone: Optional[str] = None
    
    # Endereço
    cep: Optional[str] = None
    logradouro: Optional[str] = None
    numero: Optional[str] = None
    complemento: Optional[str] = None
    bairro: Optional[str] = None
    municipality_id: Optional[str] = None
    state_id: Optional[str] = None
    crt: Optional[str] = None
    inscricao_estadual: Optional[str] = None
    municipio_ibge: Optional[str] = None
    contribuinte_ibscbs: Optional[bool] = False
    forma_apuracao_ibscbs: Optional[str] = "PENDENTE_COMPROVACAO"
    status_comprovacao_ibscbs: Optional[str] = "PENDENTE_COMPROVACAO"
    semestre_opcao_regular: Optional[str] = None
    fonte_confirmacao_ibscbs: Optional[str] = None
    cnpj_matriz_vinculo: Optional[str] = None
    rfb_raw_json: Optional[Dict[str, Any]] = None

    @model_validator(mode='before')
    @classmethod
    def process_empty_strings(cls, data):
        if isinstance(data, dict):
            for k, v in list(data.items()):
                if v == "":
                    data[k] = None
            return _uppercase_strings(data)
        return data

    @field_validator('cnpj', mode='before')
    @classmethod
    def clean_cnpj(cls, v):
        return re.sub(r'\D', '', v) if isinstance(v, str) else v

class SupplierCreate(SupplierBase):
    pass

class SupplierUpdate(BaseModel):
    razao_social: Optional[str] = None
    nome_fantasia: Optional[str] = None
    email: Optional[str] = None
    telefone: Optional[str] = None
    cep: Optional[str] = None
    logradouro: Optional[str] = None
    numero: Optional[str] = None
    complemento: Optional[str] = None
    bairro: Optional[str] = None
    municipality_id: Optional[str] = None
    state_id: Optional[str] = None
    crt: Optional[str] = None
    inscricao_estadual: Optional[str] = None
    municipio_ibge: Optional[str] = None
    contribuinte_ibscbs: Optional[bool] = None
    forma_apuracao_ibscbs: Optional[str] = None
    status_comprovacao_ibscbs: Optional[str] = None
    semestre_opcao_regular: Optional[str] = None
    fonte_confirmacao_ibscbs: Optional[str] = None
    cnpj_matriz_vinculo: Optional[str] = None
    rfb_raw_json: Optional[Dict[str, Any]] = None
    active: Optional[bool] = None

    @model_validator(mode='before')
    @classmethod
    def process_empty_strings(cls, data):
        if isinstance(data, dict):
            for k, v in list(data.items()):
                if v == "":
                    data[k] = None
            return _uppercase_strings(data)
        return data

class SupplierOut(SupplierBase):
    id: str # Using str to match model's primary key type (which is UUID-based but stored as String)
    tenant_id: str
    active: bool
    data_consulta_ibscbs: Optional[datetime] = None
    simples_optante: Optional[bool] = None
    simples_data_opcao: Optional[date] = None
    simples_data_exclusao: Optional[date] = None
    simei_optante: Optional[bool] = None
    simei_data_opcao: Optional[date] = None
    simei_data_exclusao: Optional[date] = None
    situacao_cadastral: Optional[str] = None
    data_situacao: Optional[date] = None
    motivo_situacao: Optional[str] = None
    situacao_especial: Optional[str] = None
    data_situacao_especial: Optional[date] = None
    efr: Optional[str] = None
    rfb_ultima_atualizacao: Optional[datetime] = None
    ultima_atualizacao: Optional[datetime] = None
    uf: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    
    model_config = ConfigDict(from_attributes=True)
