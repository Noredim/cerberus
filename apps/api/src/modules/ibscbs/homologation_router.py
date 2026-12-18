from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.modules.auth.dependencies import get_active_company, get_current_user
from src.modules.ibscbs.homologation_service import (
    build_drv_pdf,
    build_espelho_pdf,
    create_scenario,
    delete_scenario,
    duplicate_scenario,
    get_company_homologation_params,
    import_nfe_for_homologation,
    import_opportunity_for_homologation,
    list_nfes_for_homologation,
    list_opportunities_for_homologation,
    list_scenarios,
    run_homologation_simulation,
    search_products_for_homologation,
    search_services_for_homologation,
    update_scenario,
)
from src.modules.users.models import User

router = APIRouter(
    prefix="/fiscal/homologacao",
    tags=["Fiscal - Homologação 2027"],
)


def _cid(active_company_id: Optional[str]) -> Optional[UUID]:
    if not active_company_id:
        return None
    try:
        return UUID(str(active_company_id))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="X-Company-Id inválido.") from exc


@router.get("/parametros-empresa")
def get_parametros_empresa(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: Optional[str] = Depends(get_active_company),
):
    return get_company_homologation_params(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=_cid(active_company_id),
    )


@router.get("/produtos")
def search_produtos(
    q: Optional[str] = Query(None),
    uf_destino: str = Query("MT"),
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return search_products_for_homologation(
        db=db,
        tenant_id=current_user.tenant_id,
        uf_destino=uf_destino,
        q=q,
        limit=limit,
    )


@router.get("/servicos")
def search_servicos(
    q: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return search_services_for_homologation(
        db=db,
        tenant_id=current_user.tenant_id,
        q=q,
        limit=limit,
    )


@router.get("/oportunidades")
def list_oportunidades(
    q: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: Optional[str] = Depends(get_active_company),
):
    return list_opportunities_for_homologation(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=_cid(active_company_id),
        q=q,
        limit=limit,
    )


@router.get("/importar-oportunidade/{sales_budget_id}")
def import_oportunidade(
    sales_budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return import_opportunity_for_homologation(
        db=db,
        tenant_id=current_user.tenant_id,
        sales_budget_id=sales_budget_id,
    )


@router.get("/notas-fiscais")
def list_notas_fiscais(
    q: Optional[str] = Query(None),
    limit: int = Query(40, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_nfes_for_homologation(
        db=db,
        tenant_id=current_user.tenant_id,
        q=q,
        limit=limit,
    )


@router.get("/importar-nfe/{document_id}")
def import_nfe(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return import_nfe_for_homologation(
        db=db,
        tenant_id=current_user.tenant_id,
        document_id=document_id,
    )


@router.get("/ensaios")
def get_ensaios(
    only_mine: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: Optional[str] = Depends(get_active_company),
):
    return list_scenarios(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=_cid(active_company_id),
        user_id=str(current_user.id),
        only_mine=only_mine,
    )


@router.post("/ensaios")
def save_ensaio(
    body: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: Optional[str] = Depends(get_active_company),
):
    return create_scenario(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=_cid(active_company_id),
        user_id=str(current_user.id),
        user_name=getattr(current_user, "name", None) or current_user.email,
        body=body,
    )


@router.put("/ensaios/{scenario_id}")
def edit_ensaio(
    scenario_id: UUID,
    body: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: Optional[str] = Depends(get_active_company),
):
    return update_scenario(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=_cid(active_company_id),
        scenario_id=scenario_id,
        body=body,
    )


@router.post("/ensaios/{scenario_id}/duplicar")
def copy_ensaio(
    scenario_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return duplicate_scenario(
        db=db,
        tenant_id=current_user.tenant_id,
        scenario_id=scenario_id,
        user_id=str(current_user.id),
        user_name=getattr(current_user, "name", None) or current_user.email,
    )


@router.delete("/ensaios/{scenario_id}")
def remove_ensaio(
    scenario_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    delete_scenario(db=db, tenant_id=current_user.tenant_id, scenario_id=scenario_id)
    return {"ok": True}


@router.post("/simular")
def simular_homologacao(
    payload: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: Optional[str] = Depends(get_active_company),
):
    return run_homologation_simulation(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=_cid(active_company_id),
        payload=payload,
    )


@router.post("/espelho-pdf")
def gerar_espelho_pdf(
    payload: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: Optional[str] = Depends(get_active_company),
):
    sim = run_homologation_simulation(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=_cid(active_company_id),
        payload=payload,
    )
    pdf_bytes = build_espelho_pdf(sim)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="espelho_nota_homologacao_{sim["ano_selecionado"]}.pdf"'},
    )


@router.post("/drv-pdf")
def gerar_drv_pdf(
    payload: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: Optional[str] = Depends(get_active_company),
):
    sim = run_homologation_simulation(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=_cid(active_company_id),
        payload=payload,
    )
    pdf_bytes = build_drv_pdf(sim)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="drv_homologacao_{sim["ano_selecionado"]}.pdf"'},
    )
