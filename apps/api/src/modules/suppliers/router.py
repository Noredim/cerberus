from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from src.core.database import get_db
from src.modules.auth.dependencies import get_current_user, get_active_company
from src.modules.users.models import User
from .schemas import SupplierCreate, SupplierUpdate, SupplierOut
from .service import SupplierService

router = APIRouter(prefix="/cadastro/fornecedores", tags=["Suppliers"])

@router.post("", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    service = SupplierService(db)
    if not payload.company_id and active_company_id:
        from uuid import UUID
        payload.company_id = UUID(active_company_id)
        
    # Check for existing CNPJ in same company
    from .models import Supplier
    existing = db.query(Supplier).filter(
        Supplier.tenant_id == current_user.tenant_id,
        Supplier.company_id == active_company_id,
        Supplier.cnpj == payload.cnpj
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="Fornecedor já cadastrado com este CNPJ para esta empresa.")
        
    return service.create_supplier(current_user.tenant_id, payload)

@router.get("", response_model=List[SupplierOut])
def list_suppliers(
    q: Optional[str] = Query(None),
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    service = SupplierService(db)
    return service.list_suppliers(current_user.tenant_id, q, skip, limit, active_company_id)

@router.get("/paginado")
def list_suppliers_paginated(
    q: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    service = SupplierService(db)
    skip = (page - 1) * page_size
    items = service.list_suppliers(current_user.tenant_id, q, skip, page_size, active_company_id)
    total = service.count_suppliers(current_user.tenant_id, q, active_company_id)
    return {
        "items": [SupplierOut.model_validate(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }

@router.get("/{supplier_id}", response_model=SupplierOut)
def get_supplier(
    supplier_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    service = SupplierService(db)
    supplier = service.get_supplier(current_user.tenant_id, supplier_id, active_company_id)
    if not supplier:
        raise HTTPException(status_code=404, detail="Fornecedor não encontrado.")
    return supplier

@router.put("/{supplier_id}", response_model=SupplierOut)
def update_supplier(
    supplier_id: str,
    payload: SupplierUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    service = SupplierService(db)
    supplier = service.update_supplier(current_user.tenant_id, supplier_id, payload, active_company_id)
    if not supplier:
        raise HTTPException(status_code=404, detail="Fornecedor não encontrado.")
    return supplier

@router.post("/sincronizar-xml")
def sync_suppliers_from_xml_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    from src.modules.ibscbs.rfb_enrichment_service import sync_suppliers_from_nfe_xmls
    return sync_suppliers_from_nfe_xmls(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=active_company_id,
    )

@router.post("/enriquecer-rfb")
async def enrich_suppliers_rfb(
    limit: int = Query(3, ge=1, le=20),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    from src.modules.ibscbs.rfb_enrichment_service import enrich_suppliers_batch
    return await enrich_suppliers_batch(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=active_company_id,
        limit=limit,
    )

@router.delete("/{supplier_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_supplier(
    supplier_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    active_company_id: str = Depends(get_active_company)
):
    service = SupplierService(db)
    if not service.delete_supplier(current_user.tenant_id, supplier_id, active_company_id):
        raise HTTPException(status_code=404, detail="Fornecedor não encontrado.")
    return None
