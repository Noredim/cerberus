from pydantic import BaseModel, EmailStr
from typing import List, Optional


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    tenant_id: str
    is_active: bool
    is_lead_admin: bool = False
    is_analista_cadastro: bool = False
    roles: List[str]
    profile_picture: Optional[str] = None
    companies: List[str] = []

    class Config:
        from_attributes = True

class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: str
    is_lead_admin: Optional[bool] = False
    is_analista_cadastro: Optional[bool] = False
    companies: Optional[List[str]] = []

class UserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    roles: Optional[List[str]] = None
    is_active: Optional[bool] = None
    is_lead_admin: Optional[bool] = None
    is_analista_cadastro: Optional[bool] = None
    companies: Optional[List[str]] = None

class UserCompanyResponse(BaseModel):
    id: str
    company_id: str
    is_default: bool
    # We can include partial Company data to avoid extra lookups
    company_name: str
    company_cnpj: str
    company_logo_url: Optional[str] = None

    class Config:
        from_attributes = True

class UserCompanyAssign(BaseModel):
    company_id: str
    is_default: Optional[bool] = False

class UserProfilePictureUpdate(BaseModel):
    profile_picture: str

class UserPasswordUpdate(BaseModel):
    current_password: str
    new_password: str

class UserPasswordResetAdmin(BaseModel):
    new_password: str
