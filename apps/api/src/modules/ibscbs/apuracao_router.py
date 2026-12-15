from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.modules.auth.dependencies import check_not_engenharia_preco, get_active_company, get_current_user
from src.modules.ibscbs.apuracao_connectors import (
    import_cgibs_manual_file,
    list_connector_configs,
    receive_cgibs_webhook_part,
    trigger_rfb_sync,
    upsert_connector_config,
)
from src.modules.ibscbs.apuracao_queries import (
    get_document_detail,
    get_overview,
    link_unmatched_event,
    list_documents,
    list_unmatched_events,
)
from src.modules.ibscbs.apuracao_service import backfill_assisted_documents
from src.modules.users.models import User


router = APIRouter(
    prefix="/fiscal/apuracao-assistida",
    tags=["Fiscal - Apuração Assistida CBS/IBS"],
)


class ConnectorConfigIn(BaseModel):
    esfera: str = "RFB_CBS"
    ambiente: str = "HOMOLOGACAO"
    cnpj_base: Optional[str] = None
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    token_contrib: Optional[str] = None
    certificado_pfx_b64: Optional[str] = None
    certificado_senha: Optional[str] = None
    ativo: Optional[bool] = None


class SyncTriggerIn(BaseModel):
    operacao: str = "DEBITOS"
    ambiente: str = "HOMOLOGACAO"


class LinkUnmatchedIn(BaseModel):
    assisted_document_id: UUID


class CgibsWebhookIn(BaseModel):
    tenant_id: str
    company_id: UUID
    ambiente: str = "HOMOLOGACAO"
    correlation_id: str
    parte_numero: int = 1
    partes_esperadas: int = 1
    payload: Dict[str, Any]


def _require_company(active_company_id: Optional[str]) -> UUID:
    if not active_company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id obrigatório")
    return UUID(active_company_id)


@router.get("/overview", dependencies=[Depends(check_not_engenharia_preco)])
def apuracao_overview(
    tributo: str = Query("CBS"),
    estabelecimento_cnpj: Optional[str] = Query(None),
    competencia: Optional[str] = Query(None),
    perspectiva: Optional[str] = Query(None),
    contraparte_cnpj: Optional[str] = Query(None),
    perfil_tributario: Optional[str] = Query(None),
    situacao: Optional[str] = Query(None),
    busca: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company),
):
    cid = _require_company(active_company_id)
    return get_overview(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=cid,
        tributo=tributo,
        estabelecimento_cnpj=estabelecimento_cnpj,
        competencia=competencia,
        perspectiva=perspectiva,
        contraparte_cnpj=contraparte_cnpj,
        perfil_tributario=perfil_tributario,
        situacao=situacao,
        busca=busca,
    )


@router.get("/documents", dependencies=[Depends(check_not_engenharia_preco)])
def apuracao_list_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    sort_by: str = Query("dh_emi"),
    sort_dir: str = Query("desc"),
    estabelecimento_cnpj: Optional[str] = Query(None),
    competencia: Optional[str] = Query(None),
    perspectiva: Optional[str] = Query(None),
    contraparte_cnpj: Optional[str] = Query(None),
    perfil_tributario: Optional[str] = Query(None),
    situacao: Optional[str] = Query(None),
    busca: Optional[str] = Query(None),
    quick_filter: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company),
):
    cid = _require_company(active_company_id)
    return list_documents(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=cid,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_dir=sort_dir,
        estabelecimento_cnpj=estabelecimento_cnpj,
        competencia=competencia,
        perspectiva=perspectiva,
        contraparte_cnpj=contraparte_cnpj,
        perfil_tributario=perfil_tributario,
        situacao=situacao,
        busca=busca,
        quick_filter=quick_filter,
    )


@router.get("/documents/{doc_id}", dependencies=[Depends(check_not_engenharia_preco)])
def apuracao_document_detail(
    doc_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company),
):
    cid = _require_company(active_company_id)
    return get_document_detail(db, current_user.tenant_id, cid, doc_id)


@router.get("/unmatched", dependencies=[Depends(check_not_engenharia_preco)])
def apuracao_list_unmatched(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company),
):
    cid = _require_company(active_company_id)
    return list_unmatched_events(db, current_user.tenant_id, cid)


@router.post("/unmatched/{event_id}/link", dependencies=[Depends(check_not_engenharia_preco)])
def apuracao_link_unmatched(
    event_id: UUID,
    payload: LinkUnmatchedIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company),
):
    cid = _require_company(active_company_id)
    return link_unmatched_event(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=cid,
        event_id=event_id,
        assisted_document_id=payload.assisted_document_id,
        user_label=current_user.email or str(current_user.id),
    )


@router.post("/backfill", dependencies=[Depends(check_not_engenharia_preco)])
def apuracao_backfill(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _active_company_id: str = Depends(get_active_company),
):
    return backfill_assisted_documents(db, current_user.tenant_id)


@router.post("/sync", dependencies=[Depends(check_not_engenharia_preco)])
def apuracao_trigger_sync(
    payload: SyncTriggerIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company),
):
    cid = _require_company(active_company_id)
    return trigger_rfb_sync(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=cid,
        operacao=payload.operacao,
        ambiente=payload.ambiente,
        user_label=current_user.email or str(current_user.id),
    )


@router.post("/cgibs/import", dependencies=[Depends(check_not_engenharia_preco)])
async def apuracao_import_cgibs_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company),
):
    cid = _require_company(active_company_id)
    content = await file.read()
    try:
        raw_text = content.decode("utf-8")
    except UnicodeDecodeError:
        raw_text = content.decode("latin-1")
    return import_cgibs_manual_file(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=cid,
        filename=file.filename or "cgibs_import.json",
        raw_content=raw_text,
        user_label=current_user.email or str(current_user.id),
    )


@router.post("/cgibs/webhook")
def apuracao_cgibs_webhook(
    payload: CgibsWebhookIn,
    x_token_contrib: Optional[str] = Header(None, alias="tokenContrib"),
    db: Session = Depends(get_db),
):
    return receive_cgibs_webhook_part(
        db=db,
        tenant_id=payload.tenant_id,
        company_id=payload.company_id,
        ambiente=payload.ambiente,
        token_contrib=x_token_contrib or "",
        correlation_id=payload.correlation_id,
        parte_numero=payload.parte_numero,
        partes_esperadas=payload.partes_esperadas,
        payload=payload.payload,
    )


@router.get("/config", dependencies=[Depends(check_not_engenharia_preco)])
def apuracao_get_configs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company),
):
    cid = _require_company(active_company_id)
    return list_connector_configs(db, current_user.tenant_id, cid)


@router.put("/config", dependencies=[Depends(check_not_engenharia_preco)])
def apuracao_upsert_config(
    payload: ConnectorConfigIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company),
):
    cid = _require_company(active_company_id)
    return upsert_connector_config(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=cid,
        payload=payload.model_dump(exclude_none=True),
        user_label=current_user.email or str(current_user.id),
    )
