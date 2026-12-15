from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Header, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.modules.auth.dependencies import get_current_user, get_active_company
from src.modules.users.models import User

from .models import WarsLabLog, WarsLabOpportunity
from .schemas import (
    WarsLabConfigResponse,
    WarsLabConfigUpdate,
    WarsLabGeneratedCredentials,
    WarsLabInboundRequest,
    WarsLabLogResponse,
    WarsLabSendReturnRequest,
)
from .service import WarsLabIntegrationService


router = APIRouter(prefix="/integrations/wars-lab", tags=["Wars Lab Integration"])


def _require_admin_or_diretoria(current_user: User) -> None:
    allowed = False
    for ur in (getattr(current_user, "roles", None) or []):
        r_val = getattr(ur, "role", ur)
        r_str = (r_val.value if hasattr(r_val, "value") else str(r_val)).upper()
        if r_str in ("ADMIN", "ADMINISTRADOR", "DIRETORIA"):
            allowed = True
            break
    if not allowed:
        raise HTTPException(
            status_code=403,
            detail="Acesso restrito a Diretoria e Administrador.",
        )


@router.post("/oportunidades")
def receive_wars_lab_opportunity(
    payload: WarsLabInboundRequest,
    request: Request,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
):
    """
    Endpoint público (autenticado via X-API-KEY + Authorization: Bearer) que recebe
    projetos do Wars Lab Projetos, valida 100% dos cod_erp contra Empresa 01 (Stelmat),
    cria/atualiza a Venda Express e devolve os preços unitários na própria resposta.
    """
    try:
        cfg = WarsLabIntegrationService.authenticate_inbound(db, dict(request.headers))
        result = WarsLabIntegrationService.process_inbound_opportunity(
            db=db,
            cfg=cfg,
            payload=payload,
            idempotency_key=idempotency_key,
            endpoint_path=str(request.url.path),
        )
        return JSONResponse(status_code=200, content=result)
    except HTTPException as exc:
        body = exc.detail if isinstance(exc.detail, dict) else {"mensagem": str(exc.detail)}
        if "mensagem" not in body:
            body["mensagem"] = str(exc.detail)
        if exc.status_code == 401:
            from .models import WarsLabConfig
            any_cfg = db.query(WarsLabConfig).filter(WarsLabConfig.is_active == True).first()
            if any_cfg:
                WarsLabIntegrationService.log_event(
                    db=db,
                    tenant_id=any_cfg.tenant_id,
                    company_id=any_cfg.company_id,
                    direction="INBOUND",
                    endpoint=str(request.url.path),
                    status_code=401,
                    request_payload={"headers_present": sorted([k.lower() for k in request.headers.keys()])},
                    response_payload=body,
                    idempotency_key=idempotency_key,
                    id_externo=payload.projeto.id_externo if payload and payload.projeto else None,
                    error_message=body.get("mensagem"),
                )
        return JSONResponse(status_code=exc.status_code, content=body)


@router.get("/config", response_model=WarsLabConfigResponse)
def get_wars_lab_config(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company),
):
    _require_admin_or_diretoria(current_user)
    cfg = WarsLabIntegrationService.get_or_create_config(db, current_user.tenant_id, UUID(company_id))
    origin = f"{request.url.scheme}://{request.url.netloc}" if request.url.netloc else None
    return WarsLabConfigResponse(
        company_id=cfg.company_id,
        inbound_url=WarsLabIntegrationService.build_inbound_url(origin),
        inbound_header_name=cfg.inbound_header_name or "X-API-KEY",
        has_inbound_credentials=bool(cfg.inbound_key_hash and cfg.inbound_token_hash),
        inbound_key_preview=cfg.inbound_key_preview,
        outbound_return_url=cfg.outbound_return_url,
        has_outbound_credentials=bool(cfg.outbound_key_enc and cfg.outbound_token_enc),
        segment_team_map=cfg.segment_team_map or {},
        default_sales_team_id=cfg.default_sales_team_id,
        default_payment_method_id=cfg.default_payment_method_id,
        is_active=bool(cfg.is_active),
    )


@router.put("/config", response_model=WarsLabConfigResponse)
def update_wars_lab_config(
    data: WarsLabConfigUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company),
):
    _require_admin_or_diretoria(current_user)
    cfg = WarsLabIntegrationService.update_config(db, current_user.tenant_id, UUID(company_id), data)
    origin = f"{request.url.scheme}://{request.url.netloc}" if request.url.netloc else None
    return WarsLabConfigResponse(
        company_id=cfg.company_id,
        inbound_url=WarsLabIntegrationService.build_inbound_url(origin),
        inbound_header_name=cfg.inbound_header_name or "X-API-KEY",
        has_inbound_credentials=bool(cfg.inbound_key_hash and cfg.inbound_token_hash),
        inbound_key_preview=cfg.inbound_key_preview,
        outbound_return_url=cfg.outbound_return_url,
        has_outbound_credentials=bool(cfg.outbound_key_enc and cfg.outbound_token_enc),
        segment_team_map=cfg.segment_team_map or {},
        default_sales_team_id=cfg.default_sales_team_id,
        default_payment_method_id=cfg.default_payment_method_id,
        is_active=bool(cfg.is_active),
    )


@router.post("/config/generate-credentials", response_model=WarsLabGeneratedCredentials)
def generate_wars_lab_credentials(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company),
):
    _require_admin_or_diretoria(current_user)
    origin = f"{request.url.scheme}://{request.url.netloc}" if request.url.netloc else None
    inbound_url = WarsLabIntegrationService.build_inbound_url(origin)
    return WarsLabIntegrationService.generate_inbound_credentials(
        db, current_user.tenant_id, UUID(company_id), inbound_url
    )


@router.post("/oportunidades/{budget_id}/send-return")
def send_wars_lab_return(
    budget_id: UUID,
    data: WarsLabSendReturnRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company),
):
    return WarsLabIntegrationService.send_return_to_wars_lab(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=UUID(company_id),
        sales_budget_id=budget_id,
        status_value=data.status or "precificado",
        observacao=data.observacao,
    )


@router.get("/oportunidades/{budget_id}/info")
def get_wars_lab_opportunity_info(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company),
):
    link = (
        db.query(WarsLabOpportunity)
        .filter(
            WarsLabOpportunity.company_id == UUID(company_id),
            WarsLabOpportunity.sales_budget_id == budget_id,
        )
        .first()
    )
    if not link:
        return None
    return {
        "id_externo": link.id_externo,
        "oportunidade_codigo": link.oportunidade_codigo,
        "projeto_nome": link.projeto_nome,
        "segmento": link.segmento,
        "sistema": link.sistema,
        "tipo": link.tipo,
        "prazo_meses": link.prazo_meses,
        "last_evento": link.last_evento,
        "last_versao": link.last_versao,
        "wars_lab_status": link.wars_lab_status,
        "descontos_aplicados": link.descontos_aplicados,
        "last_returned_at": link.last_returned_at.isoformat() if link.last_returned_at else None,
    }


@router.post("/config/test-connection")
def test_wars_lab_connection(
    payload: Optional[dict] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company),
):
    _require_admin_or_diretoria(current_user)
    body = payload or {}
    return WarsLabIntegrationService.test_connection(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=UUID(company_id),
        outbound_url_override=body.get("outbound_return_url"),
        outbound_key_override=body.get("outbound_key"),
        outbound_token_override=body.get("outbound_token"),
    )


@router.get("/logs", response_model=list[WarsLabLogResponse])
def list_wars_lab_logs(
    limit: int = Query(50, ge=1, le=200),
    direction: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company),
):
    _require_admin_or_diretoria(current_user)
    q = db.query(WarsLabLog).filter(WarsLabLog.company_id == UUID(company_id))
    if direction:
        q = q.filter(WarsLabLog.direction == direction.upper())
    return q.order_by(WarsLabLog.created_at.desc()).limit(limit).all()
