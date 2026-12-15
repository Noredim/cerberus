from sqlalchemy.orm import Session
from sqlalchemy import or_
from fastapi import HTTPException
from src.core.search import unaccent_ilike
from .models import Customer
from .schemas import CustomerCreate, CustomerUpdate
from typing import List, Optional
import re

class CustomerService:
    def __init__(self, db: Session):
        self.db = db

    def create_customer(self, tenant_id: str, payload: CustomerCreate) -> Customer:
        # Prevent registration of duplicate CNPJs for the same tenant
        existing = self.db.query(Customer).filter(
            Customer.tenant_id == tenant_id,
            Customer.cnpj == payload.cnpj
        ).first()
        
        if existing:
            raise HTTPException(
                status_code=400,
                detail="Já existe um cliente cadastrado com este CNPJ."
            )

        data = payload.model_dump()
        raw_json = data.pop("rfb_raw_json", None)
        customer = Customer(
            tenant_id=tenant_id,
            **data
        )
        self.db.add(customer)
        self.db.flush()
        if raw_json:
            from src.modules.ibscbs.rfb_enrichment_service import apply_receitaws_to_customer
            apply_receitaws_to_customer(self.db, customer, raw_json, commit=False)
        self.db.commit()
        self.db.refresh(customer)
        return customer

    def get_customer(self, tenant_id: str, customer_id: str, company_id: Optional[str] = None) -> Optional[Customer]:
        query = self.db.query(Customer).filter(
            Customer.id == customer_id,
            Customer.tenant_id == tenant_id
        )
        if company_id:
            from uuid import UUID
            try:
                comp_uuid = UUID(str(company_id)) if not isinstance(company_id, UUID) else company_id
                query = query.filter(or_(Customer.company_id == comp_uuid, Customer.company_id.is_(None)))
            except Exception:
                query = query.filter(or_(Customer.company_id == company_id, Customer.company_id.is_(None)))
        return query.first()

    def list_customers(self, tenant_id: str, q: Optional[str] = None, skip: int = 0, limit: int = 100, company_id: Optional[str] = None) -> List[Customer]:
        query = self.db.query(Customer).filter(Customer.tenant_id == tenant_id)
        if company_id:
            from uuid import UUID
            try:
                comp_uuid = UUID(str(company_id)) if not isinstance(company_id, UUID) else company_id
                query = query.filter(or_(Customer.company_id == comp_uuid, Customer.company_id.is_(None)))
            except Exception:
                query = query.filter(or_(Customer.company_id == company_id, Customer.company_id.is_(None)))
        
        if q:
            q_clean = re.sub(r'\D', '', q)
            filters = [
                unaccent_ilike(Customer.razao_social, q),
                unaccent_ilike(Customer.nome_fantasia, q)
            ]
            if q_clean:
                filters.append(Customer.cnpj.ilike(f"%{q_clean}%"))
            query = query.filter(or_(*filters))
            
        return query.offset(skip).limit(limit).all()

    def count_customers(self, tenant_id: str, q: Optional[str] = None, company_id: Optional[str] = None) -> int:
        query = self.db.query(Customer).filter(Customer.tenant_id == tenant_id)
        if company_id:
            from uuid import UUID
            try:
                comp_uuid = UUID(str(company_id)) if not isinstance(company_id, UUID) else company_id
                query = query.filter(or_(Customer.company_id == comp_uuid, Customer.company_id.is_(None)))
            except Exception:
                query = query.filter(or_(Customer.company_id == company_id, Customer.company_id.is_(None)))
        if q:
            q_clean = re.sub(r'\D', '', q)
            filters = [
                unaccent_ilike(Customer.razao_social, q),
                unaccent_ilike(Customer.nome_fantasia, q)
            ]
            if q_clean:
                filters.append(Customer.cnpj.ilike(f"%{q_clean}%"))
            query = query.filter(or_(*filters))
        return query.count()

    def update_customer(self, tenant_id: str, customer_id: str, payload: CustomerUpdate, company_id: Optional[str] = None) -> Optional[Customer]:
        customer = self.get_customer(tenant_id, customer_id, company_id)
        if not customer:
            return None
        
        update_data = payload.model_dump(exclude_unset=True)
        raw_json = update_data.pop("rfb_raw_json", None)
        for field, value in update_data.items():
            setattr(customer, field, value)
        if raw_json:
            from src.modules.ibscbs.rfb_enrichment_service import apply_receitaws_to_customer
            apply_receitaws_to_customer(self.db, customer, raw_json, commit=False)
            
        self.db.commit()
        self.db.refresh(customer)
        return customer

    def delete_customer(self, tenant_id: str, customer_id: str, company_id: Optional[str] = None) -> bool:
        customer = self.get_customer(tenant_id, customer_id, company_id)
        if not customer:
            return False
        
        self.db.delete(customer)
        self.db.commit()
        return True
