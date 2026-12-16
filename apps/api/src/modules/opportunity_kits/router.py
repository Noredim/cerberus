from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List, Optional

from src.core.database import get_db
from src.modules.auth.dependencies import get_current_user, get_active_company
from src.modules.users.models import User
from src.modules.opportunity_kits.schemas import (
    OpportunityKitCreate, OpportunityKitUpdate, OpportunityKitResponse, OpportunityKitFinancialSummary,
    KitErpAuditSummaryOut, KitProductReplaceRequest, KitBatchLinkTeamRequest
)
from src.modules.opportunity_kits.service import OpportunityKitService
from src.modules.companies.services.policy_validator import validate_commercial_policy_limits

router = APIRouter(prefix="/opportunity-kits", tags=["Opportunity Kits"])

@router.get("/company/{company_id}", response_model=List[OpportunityKitResponse])
def list_kits_by_company(
    company_id: UUID,
    sales_budget_id: Optional[UUID] = None,
    sales_team_id: Optional[UUID] = None,
    tipo_contrato: Optional[str] = None,
    ignore_erp_filter: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    if not active_company_id or str(company_id) != active_company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id inválido")
    service = OpportunityKitService(db)
    return service.list_kits(
        current_user.tenant_id, 
        str(company_id), 
        str(sales_budget_id) if sales_budget_id else None,
        tipo_contrato,
        current_user=current_user,
        sales_team_id=str(sales_team_id) if sales_team_id else None,
        ignore_erp_filter=ignore_erp_filter,
    )

@router.get("/company/{company_id}/erp-audit", response_model=KitErpAuditSummaryOut)
def audit_kits_erp(
    company_id: UUID,
    sales_team_id: Optional[UUID] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    if not active_company_id or str(company_id) != active_company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id inválido")
    service = OpportunityKitService(db)
    return service.audit_kits_erp_correlation(
        tenant_id=current_user.tenant_id,
        company_id=str(company_id),
        stelseg_team_id=str(sales_team_id) if sales_team_id else None
    )

@router.post("/replace-product")
def replace_product_in_kits(
    data: KitProductReplaceRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    if not active_company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id obrigatório")
    service = OpportunityKitService(db)
    try:
        return service.replace_product_in_kits(
            tenant_id=current_user.tenant_id,
            company_id=active_company_id,
            source_product_id=str(data.source_product_id),
            target_product_id=str(data.target_product_id) if data.target_product_id else None,
            target_stelmat_product_id=str(data.target_stelmat_product_id) if data.target_stelmat_product_id else None,
            link_catalog_correlation=data.link_catalog_correlation,
            kit_ids=[str(k) for k in data.kit_ids] if data.kit_ids else None,
            update_item_description=data.update_item_description,
            link_to_stelseg=data.link_to_stelseg,
            current_user=current_user
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/batch-link-team")
def batch_link_kits_to_team(
    data: KitBatchLinkTeamRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    if not active_company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id obrigatório")
    service = OpportunityKitService(db)
    try:
        return service.batch_link_kits_to_team(
            tenant_id=current_user.tenant_id,
            company_id=active_company_id,
            kit_ids=[str(k) for k in data.kit_ids],
            sales_team_id=str(data.sales_team_id)
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{kit_id}", response_model=OpportunityKitResponse)
def get_kit(
    kit_id: UUID,
    sales_budget_id: Optional[UUID] = None,
    sales_proposal_id: Optional[UUID] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    if not active_company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id obrigatório")
    service = OpportunityKitService(db)
    kit = service.get_kit(
        str(kit_id), 
        current_user.tenant_id, 
        active_company_id,
        sales_budget_id=str(sales_budget_id) if sales_budget_id else None,
        sales_proposal_id=str(sales_proposal_id) if sales_proposal_id else None
    )
    if not kit:
        raise HTTPException(status_code=404, detail="Kit não encontrado")
    return kit

@router.post("/company/{company_id}", response_model=OpportunityKitResponse)
def create_kit(
    company_id: UUID,
    data: OpportunityKitCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    if not active_company_id or str(company_id) != active_company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id inválido")
        
    service = OpportunityKitService(db)
    try:
        return service.create_kit(current_user.tenant_id, str(company_id), data, current_user=current_user)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))



@router.put("/{kit_id}", response_model=OpportunityKitResponse)
@router.patch("/{kit_id}", response_model=OpportunityKitResponse)
def update_kit(
    kit_id: UUID,
    data: OpportunityKitUpdate,
    sales_budget_id: Optional[UUID] = None,
    sales_proposal_id: Optional[UUID] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    if not active_company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id obrigatório")
        
    factors_to_validate = [
        data.fator_margem_locacao,
        data.fator_margem_servicos_produtos,
        data.fator_margem_instalacao,
        data.fator_margem_manutencao,
        data.fator_manutencao
    ]
    validate_commercial_policy_limits(db, current_user, active_company_id, factors_to_validate)
    
    service = OpportunityKitService(db)
    try:
        kit = service.update_kit(
            str(kit_id), 
            current_user.tenant_id, 
            data, 
            active_company_id, 
            current_user=current_user,
            sales_budget_id=str(sales_budget_id) if sales_budget_id else None,
            sales_proposal_id=str(sales_proposal_id) if sales_proposal_id else None
        )
        if not kit:
            raise HTTPException(status_code=404, detail="Kit não encontrado")
        return kit
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/preview")
def preview_kit_financials(
    data: OpportunityKitCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    service = OpportunityKitService(db)
    return service.recalculate_kit_preview(current_user.tenant_id, str(company_id), data)


@router.delete("/{kit_id}", status_code=204)
def delete_kit(
    kit_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    if not active_company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id obrigatório")
    service = OpportunityKitService(db)
    try:
        service.delete_kit(str(kit_id), current_user.tenant_id, active_company_id, current_user=current_user)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return None


