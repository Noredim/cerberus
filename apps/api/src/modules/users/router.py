from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.orm import Session, joinedload
from typing import List
from src.core.search import unaccent_ilike

from src.core.database import get_db
from src.core.security import get_password_hash, verify_password
from src.modules.users.models import User, UserRole, UserRoleEnum
from src.modules.users.schemas import UserResponse, UserCreate, UserUpdate, UserProfilePictureUpdate, UserPasswordUpdate, UserPasswordResetAdmin
from src.modules.auth.dependencies import get_current_user, check_not_engenharia_preco

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("", response_model=List[UserResponse])
def list_users(
    search: str = Query("", description="Filtrar por nome ou email"),
    can_perform_sale: bool = Query(None, description="Filtrar por usuários que tenham cargo com permissão de venda"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(User).filter(User.tenant_id == current_user.tenant_id).options(joinedload(User.roles))

    if search:
        query = query.filter(
            unaccent_ilike(User.name, search) | unaccent_ilike(User.email, search)
        )

    if can_perform_sale is not None:
        from src.modules.professionals.models import Professional
        from src.modules.roles.models import Role
        query = query.join(Professional, Professional.user_id == User.id)\
                     .join(Role, Role.id == Professional.role_id)\
                     .filter(Role.can_perform_sale == can_perform_sale)

    users = query.options(joinedload(User.companies)).order_by(User.name).all()

    return [
        {
            "id": u.id,
            "name": u.name,
            "email": u.email,
            "tenant_id": u.tenant_id,
            "is_active": u.is_active,
            "is_lead_admin": bool(getattr(u, "is_lead_admin", False)),
            "is_analista_cadastro": bool(getattr(u, "is_analista_cadastro", False)),
            "profile_picture": u.profile_picture,
            "roles": [r.role.value for r in u.roles],
            "companies": [str(c.company_id) for c in u.companies] if hasattr(u, "companies") else [],
        }
        for u in users
    ]


@router.patch("/{user_id}/toggle-active")
def toggle_user_active(
    user_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(check_not_engenharia_preco)
):
    # Only ADMIN should toggle, normally. Simplified here.
    user = db.query(User).filter(User.id == user_id, User.tenant_id == current_user.tenant_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    if user.email == "wars@warslab.com.br":
        raise HTTPException(status_code=403, detail="O usuário Master Admin não pode ser alterado ou excluído.")
    
    was_active = user.is_active
    user.is_active = not user.is_active
    db.commit()
    
    # Trigger messaging hook if user was deactivated
    if was_active and not user.is_active:
        _emit_user_event(
            user_data=user,
            action_key="user.deactivated",
            actor=current_user,
            db=db,
            background_tasks=background_tasks,
        )
        
    return {"id": user.id, "is_active": user.is_active}

@router.post("", response_model=UserResponse)
def create_user(
    payload: UserCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(check_not_engenharia_preco)
):
    # Enforce ADMIN role later, trusting caller in MVP
    existing_user = db.query(User).filter(User.email == payload.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="E-mail já cadastrado")
        
    try:
        role_enum = UserRoleEnum(payload.role)
    except ValueError:
        raise HTTPException(status_code=400, detail="Perfil inválido")

    new_user = User(
        name=payload.name,
        email=payload.email,
        password_hash=get_password_hash(payload.password),
        tenant_id=current_user.tenant_id,
        is_active=True,
        is_lead_admin=bool(payload.is_lead_admin) if payload.is_lead_admin is not None else False,
        is_analista_cadastro=bool(payload.is_analista_cadastro) if payload.is_analista_cadastro is not None else False,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    user_role = UserRole(user_id=new_user.id, role=role_enum)
    db.add(user_role)
    from src.modules.companies.models import Company
    companies_to_assign = payload.companies if (getattr(payload, "companies", None) and len(payload.companies) > 0) else [str(c.id) for c in db.query(Company.id).filter(Company.tenant_id == current_user.tenant_id).all()]
    is_first = True
    for comp_id in companies_to_assign:
        new_uc = UserCompany(user_id=new_user.id, company_id=comp_id, is_default=is_first)
        db.add(new_uc)
        is_first = False
    db.commit()

    db.refresh(new_user)

    # Trigger messaging hook
    _emit_user_event(
        user_data=new_user,
        action_key="user.created",
        actor=current_user,
        db=db,
        background_tasks=background_tasks,
    )

    return format_user_response(new_user)

@router.put("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: str,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(check_not_engenharia_preco)
):
    user = db.query(User).filter(User.id == user_id, User.tenant_id == current_user.tenant_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    if user.email == "wars@warslab.com.br":
        raise HTTPException(status_code=403, detail="O usuário Master Admin não pode ser alterado ou excluído.")

    if payload.name is not None:
        user.name = payload.name
    if payload.email is not None and payload.email != user.email:
        existing_email = db.query(User).filter(User.email == payload.email).first()
        if existing_email:
            raise HTTPException(status_code=400, detail="E-mail já está em uso")
        user.email = payload.email
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.is_lead_admin is not None:
        user.is_lead_admin = payload.is_lead_admin
    if payload.is_analista_cadastro is not None:
        user.is_analista_cadastro = payload.is_analista_cadastro
        
    if payload.roles is not None:
        # Recreate roles
        db.query(UserRole).filter(UserRole.user_id == user.id).delete()
        for role_str in payload.roles:
            try:
                role_enum = UserRoleEnum(role_str)
                db.add(UserRole(user_id=user.id, role=role_enum))
            except ValueError:
                pass # Skip invalid roles
                
    if payload.companies is not None:
        db.query(UserCompany).filter(UserCompany.user_id == user.id).delete()
        is_first = True
        for comp_id in payload.companies:
            db.add(UserCompany(user_id=user.id, company_id=comp_id, is_default=is_first))
            is_first = False

    db.commit()
    db.refresh(user)
    return format_user_response(user)

@router.put("/me/profile-picture", response_model=UserResponse)
def update_my_profile_picture(
    payload: UserProfilePictureUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if current_user.email == "wars@warslab.com.br":
        raise HTTPException(status_code=403, detail="O usuário Master Admin não pode ser alterado ou excluído.")
    current_user.profile_picture = payload.profile_picture
    db.commit()
    return format_user_response(current_user)

@router.put("/me/reset-password")
def reset_my_password(
    payload: UserPasswordUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if current_user.email == "wars@warslab.com.br":
        raise HTTPException(status_code=403, detail="O usuário Master Admin não pode ser alterado ou excluído.")
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Senha atual incorreta")
    
    current_user.password_hash = get_password_hash(payload.new_password)
    db.commit()
    return {"message": "Senha atualizada com sucesso"}

@router.put("/{user_id}/reset-password-admin")
def reset_password_admin(
    user_id: str,
    payload: UserPasswordResetAdmin,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    roles = [r.role.value for r in current_user.roles]
    if "ADMIN" not in roles:
        raise HTTPException(
            status_code=403,
            detail="Acesso negado: apenas administradores podem alterar a senha de outros usuários"
        )
        
    user = db.query(User).filter(User.id == user_id, User.tenant_id == current_user.tenant_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
        
    if user.email == "wars@warslab.com.br":
        raise HTTPException(status_code=403, detail="O usuário Master Admin não pode ser alterado ou excluído.")
        
    user.password_hash = get_password_hash(payload.new_password)
    db.commit()
    return {"message": "Senha atualizada com sucesso pelo administrador"}


@router.delete("/{user_id}")
def delete_user(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(check_not_engenharia_preco)
):
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Não é possível excluir seu próprio usuário")
        
    user = db.query(User).filter(User.id == user_id, User.tenant_id == current_user.tenant_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    if user.email == "wars@warslab.com.br":
        raise HTTPException(status_code=403, detail="O usuário Master Admin não pode ser alterado ou excluído.")
        
    db.delete(user)
    db.commit()
    
    return {"message": "Usuário excluído com sucesso", "id": user_id}

def format_user_response(u: User):
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "tenant_id": u.tenant_id,
        "is_active": u.is_active,
        "is_lead_admin": bool(getattr(u, "is_lead_admin", False)),
        "is_analista_cadastro": bool(getattr(u, "is_analista_cadastro", False)),
        "profile_picture": u.profile_picture,
        "roles": [r.role.value for r in u.roles] if u.roles else [],
        "companies": [str(c.company_id) for c in getattr(u, "companies", [])],
    }

from src.modules.users.schemas import UserCompanyResponse, UserCompanyAssign
from src.modules.users.models import UserCompany
from src.modules.companies.models import Company

@router.get("/me/companies", response_model=List[UserCompanyResponse])
def list_my_companies(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    List active companies available to the logged-in user.
    """
    is_admin = any(role.role.value == "ADMIN" for role in current_user.roles)
    
    if is_admin:
        companies = db.query(Company).filter(Company.tenant_id == current_user.tenant_id).all()
        return [
            {
                "id": str(company.id),
                "company_id": str(company.id),
                "is_default": index == 0,
                "company_name": company.razao_social,
                "company_cnpj": company.cnpj,
                "company_logo_url": company.logo_url
            }
            for index, company in enumerate(companies)
        ]
        
    user_comps = db.query(UserCompany).options(joinedload(UserCompany.company)).filter(
        UserCompany.user_id == current_user.id
    ).all()
    
    if not user_comps:
        companies = db.query(Company).filter(Company.tenant_id == current_user.tenant_id).all()
        return [
            {
                "id": str(company.id),
                "company_id": str(company.id),
                "is_default": index == 0,
                "company_name": company.razao_social,
                "company_cnpj": company.cnpj,
                "company_logo_url": company.logo_url
            }
            for index, company in enumerate(companies)
        ]

    return [
        {
            "id": uc.id,
            "company_id": str(uc.company_id),
            "is_default": uc.is_default,
            "company_name": uc.company.razao_social if uc.company else "",
            "company_cnpj": uc.company.cnpj if uc.company else "",
            "company_logo_url": uc.company.logo_url if uc.company else None
        }
        for uc in user_comps
        if uc.company
    ]

@router.get("/{user_id}/companies", response_model=List[UserCompanyResponse])
def list_user_companies(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(check_not_engenharia_preco)
):
    """
    Admin: list companies assigned to a specific user.
    """
    user = db.query(User).filter(User.id == user_id, User.tenant_id == current_user.tenant_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
        
    user_comps = db.query(UserCompany).options(joinedload(UserCompany.company)).filter(
        UserCompany.user_id == user_id
    ).all()
    
    return [
        {
            "id": uc.id,
            "company_id": str(uc.company_id),
            "is_default": uc.is_default,
            "company_name": uc.company.razao_social,
            "company_cnpj": uc.company.cnpj,
            "company_logo_url": uc.company.logo_url
        }
        for uc in user_comps
    ]

@router.post("/{user_id}/companies", response_model=UserCompanyResponse)
def assign_user_company(
    user_id: str,
    payload: UserCompanyAssign,
    db: Session = Depends(get_db),
    current_user: User = Depends(check_not_engenharia_preco)
):
    """
    Admin: Assing a company to a user.
    """
    user = db.query(User).filter(User.id == user_id, User.tenant_id == current_user.tenant_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    if user.email == "wars@warslab.com.br":
        raise HTTPException(status_code=403, detail="O usuário Master Admin não pode ser alterado ou excluído.")
        
    company = db.query(Company).filter(
        Company.id == payload.company_id, 
        Company.tenant_id == current_user.tenant_id
    ).first()
    if not company:
        raise HTTPException(status_code=404, detail="Empresa não encontrada no seu tenant")
        
    existing = db.query(UserCompany).filter(
        UserCompany.user_id == user_id,
        UserCompany.company_id == payload.company_id
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="Usuário já possui acesso a esta empresa")
        
    # If it is the first company, make it default
    count = db.query(UserCompany).filter(UserCompany.user_id == user_id).count()
    is_default = payload.is_default or (count == 0)
    
    if is_default:
        # clear other defaults
        db.query(UserCompany).filter(UserCompany.user_id == user_id).update({"is_default": False})
        
    new_assignment = UserCompany(
        user_id=user_id,
        company_id=payload.company_id,
        is_default=is_default
    )
    db.add(new_assignment)
    db.commit()
    db.refresh(new_assignment)
    
    return {
        "id": new_assignment.id,
        "company_id": str(new_assignment.company_id),
        "is_default": new_assignment.is_default,
        "company_name": company.razao_social,
        "company_cnpj": company.cnpj,
        "company_logo_url": company.logo_url
    }

@router.delete("/{user_id}/companies/{company_id}")
def unassign_user_company(
    user_id: str,
    company_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(check_not_engenharia_preco)
):
    """
    Admin: Remove a company access from a user.
    """
    user = db.query(User).filter(User.id == user_id, User.tenant_id == current_user.tenant_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    if user.email == "wars@warslab.com.br":
        raise HTTPException(status_code=403, detail="O usuário Master Admin não pode ser alterado ou excluído.")

    assignment = db.query(UserCompany).filter(
        UserCompany.user_id == user_id,
        UserCompany.company_id == company_id
    ).first()
    
    if not assignment:
        raise HTTPException(status_code=404, detail="Vínculo não encontrado")
        
    db.delete(assignment)
    
    # if it was default, make the next one default if exists
    if assignment.is_default:
        next_assignment = db.query(UserCompany).filter(UserCompany.user_id == user_id, UserCompany.id != assignment.id).first()
        if next_assignment:
            next_assignment.is_default = True
            
    db.commit()
    return {"message": "Acesso revogado com sucesso"}


def _emit_user_event(
    user_data: User,
    action_key: str,
    actor: User,
    db: Session,
    background_tasks: BackgroundTasks,
):
    try:
        from src.modules.messaging.hooks import emit_messaging_event

        context = {
            "nome": user_data.name,
            "email": user_data.email,
        }

        emit_messaging_event(
            action_key=action_key,
            context=context,
            source_module="usuários",
            user=actor,
            db=db,
            background_tasks=background_tasks,
            source_entity_id=str(user_data.id),
        )
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"[Messaging] Error emitting user event: {e}")


from pydantic import BaseModel, EmailStr
from typing import Optional
from uuid import UUID


class HomologacaoInviteRequest(BaseModel):
    emails: List[EmailStr]
    company_id: Optional[UUID] = None
    base_url: Optional[str] = None


@router.post("/invite-homologacao")
def invite_users_homologacao(
    payload: HomologacaoInviteRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    import hashlib
    import secrets
    from datetime import datetime, timedelta, timezone
    from src.modules.users.models import UserInvite
    from src.modules.companies.models import Company
    from src.modules.messaging.models import EmailConfig
    from src.modules.messaging.service import _send_smtp_email

    user_roles = [r.role.name for r in current_user.roles]
    if "ADMIN" not in user_roles:
        raise HTTPException(status_code=403, detail="Apenas administradores podem enviar convites.")

    smtp_cfg = (
        db.query(EmailConfig)
        .filter(EmailConfig.tenant_id == current_user.tenant_id, EmailConfig.is_active == True)
        .first()
    )
    if not smtp_cfg:
        raise HTTPException(status_code=400, detail="Nenhuma configuração SMTP ativa encontrada para este tenant.")

    comp_id = payload.company_id
    if not comp_id:
        comp = db.query(Company).filter(Company.tenant_id == current_user.tenant_id).first()
        comp_id = comp.id if comp else None

    base_url = (payload.base_url or "https://cerberus.warslab.com.br").rstrip("/")
    results = []
    seen = set()

    for raw_email in payload.emails:
        email = str(raw_email).strip().lower()
        if not email or email in seen:
            continue
        seen.add(email)

        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        expires_at = datetime.now(timezone.utc) + timedelta(days=7)

        invite = UserInvite(
            tenant_id=current_user.tenant_id,
            company_id=comp_id,
            email=email,
            role="HOMOLOGACAO",
            token_hash=token_hash,
            expires_at=expires_at,
            created_by=current_user.email,
        )
        db.add(invite)
        db.flush()

        link = f"{base_url}/primeiro-acesso?token={raw_token}"
        subject = "Cerberus — Convite de Acesso ao Ambiente de Homologação 2027"
        body_html = f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; color: #1e293b; line-height: 1.5;">
          <div style="background: #0f766e; color: #ffffff; padding: 18px 24px; border-radius: 8px 8px 0 0;">
            <h2 style="margin: 0; font-size: 18px;">Cerberus — Homologação Contábil &amp; Fiscal 2027</h2>
          </div>
          <div style="border: 1px solid #cbd5e1; border-top: 0; padding: 24px; border-radius: 0 0 8px 8px; background: #ffffff;">
            <p>Olá,</p>
            <p>Você foi convidado(a) para acessar o ambiente de <strong>Homologação 2027 (Reforma Tributária CBS/IBS)</strong> do sistema Cerberus.</p>
            <p>Este link é de <strong>uso único</strong> e válido por 7 dias. Ao acessá-lo, você cadastrará seu nome e sua senha inicial de acesso:</p>
            <p style="margin: 24px 0; text-align: center;">
              <a href="{link}" style="background: #0f766e; color: #ffffff; padding: 12px 24px; border-radius: 6px; text-decoration: none; font-weight: bold; display: inline-block;">
                Cadastrar Minha Senha de Acesso
              </a>
            </p>
            <p style="font-size: 12px; color: #64748b;">Caso o botão não funcione, copie e cole o link abaixo no navegador:<br/>
            <span style="word-break: break-all;">{link}</span></p>
            <hr style="border: 0; border-top: 1px solid #e2e8f0; margin: 20px 0;" />
            <p style="font-size: 12px; color: #64748b; margin: 0;">Após definir sua senha, você será direcionado(a) diretamente para <strong>Fiscal &gt; Homologação 2027</strong>.</p>
          </div>
        </div>
        """
        try:
            _send_smtp_email(smtp_cfg, email, subject, body_html)
            results.append({"email": email, "status": "sent", "link": link})
        except Exception as exc:
            import logging
            logging.getLogger(__name__).exception(f"[InviteHomologacao] Falha SMTP para {email}")
            err_txt = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
            results.append({"email": email, "status": "error", "detail": err_txt, "link": link})

    db.commit()
    return {"total": len(results), "results": results}

