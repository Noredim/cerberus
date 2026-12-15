from fastapi import APIRouter, Depends, Query, File, UploadFile, HTTPException, Response
from sqlalchemy.orm import Session
from typing import List, Optional
from uuid import UUID

from src.core.database import get_db
from src.modules.auth.dependencies import get_current_user, get_active_company
from src.modules.users.models import User

from . import schemas
from .service import PurchaseBudgetService

router = APIRouter(
    prefix="/purchase-budgets",
    tags=["Purchase Budgets"]
)

@router.get("", response_model=List[schemas.PurchaseBudgetOut])
def list_budgets(
    response: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    supplier_id: Optional[str] = None,
    sales_budget_id: Optional[UUID] = None,
    licitacao_id: Optional[UUID] = None,
    q: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    """
    Listar orcamentos de compra.
    """
    total = PurchaseBudgetService.get_budgets_count(db, current_user.tenant_id, supplier_id, sales_budget_id, company_id, licitacao_id, q)
    response.headers["X-Total-Count"] = str(total)
    return PurchaseBudgetService.get_budgets(db, current_user.tenant_id, skip, limit, supplier_id, sales_budget_id, company_id, licitacao_id, q)

@router.get("/{budget_id}", response_model=schemas.PurchaseBudgetOut)
def get_budget(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    return PurchaseBudgetService.get_budget_by_id(db, current_user.tenant_id, budget_id, company_id)

@router.post("", response_model=schemas.PurchaseBudgetOut)
async def create_budget(
    data: schemas.PurchaseBudgetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header is required")
    budget = PurchaseBudgetService.create_budget(db, current_user.tenant_id, company_id, data)
    from src.modules.ibscbs.rfb_enrichment_service import ensure_supplier_rfb_fresh_by_id
    await ensure_supplier_rfb_fresh_by_id(db, current_user.tenant_id, getattr(data, "supplier_id", None))
    return budget

@router.put("/{budget_id}", response_model=schemas.PurchaseBudgetOut)
def update_budget(
    budget_id: UUID,
    data: schemas.PurchaseBudgetUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header is required")
    return PurchaseBudgetService.update_budget(db, current_user.tenant_id, UUID(company_id), budget_id, data)

@router.post("/{budget_id}/negotiations", response_model=schemas.PurchaseBudgetNegotiationOut)
def add_negotiation(
    budget_id: UUID,
    data: schemas.PurchaseBudgetNegotiationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return PurchaseBudgetService.add_negotiation(db, current_user.tenant_id, budget_id, data)



@router.post("/import/{supplier_id}")
async def import_budgets_excel(
    supplier_id: str,
    file: UploadFile = File(...),
    dolar_orcamento: bool = Query(False),
    valor_conversao: Optional[float] = Query(None),
    auto_create_products: bool = Query(False),
    sales_team_id: Optional[UUID] = Query(None),
    sales_budget_id: Optional[UUID] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: Optional[str] = Depends(get_active_company)
):
    contents = await file.read()
    result = PurchaseBudgetService.parse_excel_items(
        db=db,
        tenant_id=current_user.tenant_id,
        supplier_id=supplier_id,
        file_bytes=contents,
        dolar_orcamento=dolar_orcamento,
        valor_conversao=valor_conversao,
        auto_create_products=auto_create_products,
        company_id=company_id,
        sales_team_id=sales_team_id,
        sales_budget_id=sales_budget_id,
    )
    from src.modules.ibscbs.rfb_enrichment_service import ensure_supplier_rfb_fresh_by_id
    await ensure_supplier_rfb_fresh_by_id(db, current_user.tenant_id, supplier_id)
    return result

@router.post("/import/link-product/{supplier_id}")
def link_product_to_supplier(
    supplier_id: str,
    data: schemas.ProductSupplierLinkCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    result = PurchaseBudgetService.link_supplier_product(
        db=db,
        tenant_id=current_user.tenant_id,
        supplier_id=supplier_id,
        product_id=data.product_id,
        codigo_fornecedor=data.codigo_fornecedor
    )
    return {"message": "Product linked successfully", "id": str(result.id)}

@router.post("/import/batch-create-and-link/{supplier_id}")
def batch_create_and_link_products(
    supplier_id: str,
    data: schemas.BatchProductCreateLinkRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: Optional[str] = Depends(get_active_company)
):
    resolved = PurchaseBudgetService.batch_create_and_link_products(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=company_id or "",
        supplier_id=supplier_id,
        items=data.items
    )
    return {"message": f"{len(resolved)} produtos criados/vinculados com sucesso", "items": resolved}

@router.delete("/{budget_id}", status_code=204)
def delete_budget(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    PurchaseBudgetService.delete_budget(db, current_user.tenant_id, budget_id, company_id)
    return None

@router.patch("/{budget_id}/link-sales-budget", response_model=schemas.PurchaseBudgetOut)
def link_sales_budget(
    budget_id: UUID,
    sales_budget_id: Optional[UUID] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header is required")
    return PurchaseBudgetService.link_sales_budget(db, current_user.tenant_id, UUID(company_id), budget_id, sales_budget_id)

@router.patch("/{budget_id}/unlink-sales-budget", response_model=schemas.PurchaseBudgetOut)
def unlink_sales_budget(
    budget_id: UUID,
    sales_budget_id: UUID = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header is required")
    return PurchaseBudgetService.unlink_sales_budget(db, current_user.tenant_id, UUID(company_id), budget_id, sales_budget_id)
