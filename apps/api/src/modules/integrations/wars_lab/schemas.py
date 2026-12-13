from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field


class WarsLabProjetoInput(BaseModel):
    id_externo: str
    nome: Optional[str] = None
    segmento: Optional[str] = None  # privado | stelseg | stelmat
    sistema: Optional[str] = None   # cftv | alarme | ambos | wifi | gpon


class WarsLabClienteInput(BaseModel):
    nome: Optional[str] = None
    documento: Optional[str] = None
    tipo_documento: Optional[str] = None  # CPF | CNPJ
    contato: Optional[str] = None
    email: Optional[str] = None
    telefone: Optional[str] = None
    endereco: Optional[str] = None
    cidade: Optional[str] = None
    uf: Optional[str] = None
    cep: Optional[str] = None


class WarsLabVendedorInput(BaseModel):
    nome: Optional[str] = None
    email: Optional[str] = None


class WarsLabDescontosInput(BaseModel):
    """Percentuais de desconto aceitos na entrada (regra: valores alterados apenas por % de desconto)."""
    geral: Optional[float] = None
    venda: Optional[float] = None
    instalacao: Optional[float] = None
    servicos_mensais: Optional[float] = None


class WarsLabItemInput(BaseModel):
    nome: str
    cod_erp: Optional[int] = None
    quantidade: float = Field(..., gt=0)
    unidade: Optional[str] = "un."
    tipo_kit: Optional[str] = None  # opcional: venda | instalacao | servicos_mensais


class WarsLabInboundRequest(BaseModel):
    origem: Optional[str] = "Wars Lab Projetos"
    versao_api: Optional[str] = "1.0"
    evento: str = "salvar"  # salvar | proposta | manual
    versao: int = 1
    enviado_em: Optional[str] = None
    empresa: Optional[str] = "01"
    cod_unidade: Optional[int] = 2606
    oportunidade_id: Optional[str] = None
    projeto: WarsLabProjetoInput
    tipo: str = "venda"  # venda | comodato
    prazo_meses: Optional[int] = None
    cliente: Optional[WarsLabClienteInput] = None
    vendedor: Optional[WarsLabVendedorInput] = None
    descontos: Optional[WarsLabDescontosInput] = None
    itens: List[WarsLabItemInput] = Field(default_factory=list)


class WarsLabConfigUpdate(BaseModel):
    inbound_header_name: str = "X-API-KEY"
    outbound_return_url: Optional[str] = None
    outbound_key: Optional[str] = None
    outbound_token: Optional[str] = None
    segment_team_map: Dict[str, Optional[str]] = Field(default_factory=dict)
    default_sales_team_id: Optional[UUID] = None
    default_payment_method_id: Optional[UUID] = None
    is_active: bool = False


class WarsLabConfigResponse(BaseModel):
    company_id: UUID
    inbound_url: str
    inbound_header_name: str
    has_inbound_credentials: bool
    inbound_key_preview: Optional[str] = None
    outbound_return_url: Optional[str] = None
    has_outbound_credentials: bool
    segment_team_map: Dict[str, Any] = Field(default_factory=dict)
    default_sales_team_id: Optional[UUID] = None
    default_payment_method_id: Optional[UUID] = None
    is_active: bool

    class Config:
        from_attributes = True


class WarsLabGeneratedCredentials(BaseModel):
    header_name: str
    api_key: str
    bearer_token: str
    inbound_url: str
    key_preview: str


class WarsLabSendReturnRequest(BaseModel):
    status: Optional[str] = "precificado"  # recebido | em_analise | precificado | recusado | cancelado
    observacao: Optional[str] = None


class WarsLabLogResponse(BaseModel):
    id: UUID
    direction: str
    endpoint: str
    http_method: str
    status_code: Optional[int] = None
    idempotency_key: Optional[str] = None
    id_externo: Optional[str] = None
    request_payload: Optional[Any] = None
    response_payload: Optional[Any] = None
    latency_ms: Optional[int] = None
    error_message: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
