from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.modules.auth.dependencies import get_current_user, get_active_company
from src.modules.users.models import User

from .models import HstService
from .schemas import HstServiceCreate, HstServiceResponse, HstServiceUpdate
from .seed_data import HST_GRADE_SEED

router = APIRouter(prefix="/hst-services", tags=["Serviços HST"])


def ensure_hst_seed_for_tenant(db: Session, tenant_id: str) -> None:
    """Garante que os 111 serviços padrão da Grade HST existam para o tenant."""
    exists = db.query(HstService.id).filter(HstService.tenant_id == tenant_id).first()
    if exists:
        return
    for cat, nome, un, mins, hst, eq, orig, custo, alvo, teto, venda in HST_GRADE_SEED:
        db.add(
            HstService(
                tenant_id=tenant_id,
                company_id=None,
                categoria=cat,
                nome=nome,
                unidade=un,
                minutos_un=mins,
                hst_un=hst,
                equipe=eq,
                origem_quantidade=orig,
                custo_proprio=custo,
                compra_alvo=alvo,
                teto_compra=teto,
                valor_venda=venda,
                ativo=True,
            )
        )
    db.commit()


@router.get("", response_model=List[HstServiceResponse])
def list_hst_services(
    q: Optional[str] = Query(default=None),
    categoria: Optional[str] = Query(default=None),
    ativo: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: Optional[str] = Depends(get_active_company),
):
    ensure_hst_seed_for_tenant(db, current_user.tenant_id)
    query = db.query(HstService).filter(HstService.tenant_id == current_user.tenant_id)
    if active_company_id:
        query = query.filter(or_(HstService.company_id == active_company_id, HstService.company_id.is_(None)))
    if categoria:
        query = query.filter(HstService.categoria == categoria)
    if ativo is not None:
        query = query.filter(HstService.ativo == ativo)
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(HstService.nome.ilike(term), HstService.categoria.ilike(term)))
    return query.order_by(HstService.categoria.asc(), HstService.nome.asc()).all()


@router.post("", response_model=HstServiceResponse, status_code=status.HTTP_201_CREATED)
def create_hst_service(
    payload: HstServiceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    svc = HstService(
        tenant_id=current_user.tenant_id,
        company_id=None,
        **payload.model_dump(),
    )
    db.add(svc)
    db.commit()
    db.refresh(svc)
    return svc


@router.put("/{service_id}", response_model=HstServiceResponse)
def update_hst_service(
    service_id: UUID,
    payload: HstServiceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    svc = (
        db.query(HstService)
        .filter(HstService.id == service_id, HstService.tenant_id == current_user.tenant_id)
        .first()
    )
    if not svc:
        raise HTTPException(status_code=404, detail="Serviço HST não encontrado")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(svc, k, v)
    db.commit()
    db.refresh(svc)
    return svc


@router.delete("/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_hst_service(
    service_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    svc = (
        db.query(HstService)
        .filter(HstService.id == service_id, HstService.tenant_id == current_user.tenant_id)
        .first()
    )
    if not svc:
        raise HTTPException(status_code=404, detail="Serviço HST não encontrado")
    db.delete(svc)
    db.commit()
