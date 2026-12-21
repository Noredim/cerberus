import uuid
from sqlalchemy import Column, String, Boolean, ForeignKey, Enum, DateTime
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from src.core.base import Base
import enum

def generate_uuid():
    return str(uuid.uuid4())

class UserRoleEnum(enum.Enum):
    ADMIN = "ADMIN"
    ENGENHARIA_PRECO = "ENGENHARIA_PRECO"
    DIRETORIA = "DIRETORIA"
    FISCAL = "FISCAL"
    MARKETING = "MARKETING"
    HOMOLOGACAO = "HOMOLOGACAO"


class UserRole(Base):
    __tablename__ = "user_roles"

    id = Column(String, primary_key=True, default=generate_uuid)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role = Column(Enum(UserRoleEnum), nullable=False)

    user = relationship("User", back_populates="roles")


class UserCompany(Base):
    __tablename__ = "user_companies"

    id = Column(String, primary_key=True, default=generate_uuid)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    is_default = Column(Boolean, default=False)
    
    user = relationship("User", back_populates="companies")
    company = relationship("Company", back_populates="users")

class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=generate_uuid)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    profile_picture = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    is_lead_admin = Column(Boolean, default=False, nullable=False)
    is_analista_cadastro = Column(Boolean, default=False, nullable=False)

    roles = relationship("UserRole", back_populates="user", cascade="all, delete-orphan")
    companies = relationship("UserCompany", back_populates="user", cascade="all, delete-orphan")


class UserInvite(Base):
    __tablename__ = "user_invites"

    id = Column(String, primary_key=True, default=generate_uuid)
    tenant_id = Column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    email = Column(String, index=True, nullable=False)
    name = Column(String, nullable=True)
    role = Column(String, nullable=False, default="HOMOLOGACAO")
    token_hash = Column(String, unique=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


from src.modules.companies.models import Company  # noqa: F401

