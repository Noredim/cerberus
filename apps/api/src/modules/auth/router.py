from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from src.core.database import get_db
from src.modules.users.models import User
from src.core.security import verify_password, get_password_hash
from src.core.jwt import create_access_token
from src.modules.auth.schemas import UserLogin, Token
from src.modules.auth.dependencies import get_current_user
from fastapi.security import OAuth2PasswordRequestForm

router = APIRouter(prefix="/auth", tags=["Auth"])

@router.post("/login", response_model=Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha incorretos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Usuário inativo")

    roles = [role.role.name for role in user.roles]
    access_token = create_access_token(
        data={"user_id": user.id, "tenant_id": user.tenant_id, "roles": roles}
    )
    
    return {"access_token": access_token, "token_type": "bearer"}

@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "tenant_id": current_user.tenant_id,
        "is_active": current_user.is_active,
        "is_lead_admin": bool(getattr(current_user, "is_lead_admin", False)),
        "is_analista_cadastro": bool(getattr(current_user, "is_analista_cadastro", False)),
        "profile_picture": current_user.profile_picture,
        "roles": [role.role.name for role in current_user.roles]
    }


@router.post("/register")
def register(payload: UserLogin, tenant_id: str, db: Session = Depends(get_db)):
    # Simples endpoint de registro só para teste de desenvolvimento
    existing_user = db.query(User).filter(User.email == payload.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="E-mail já registrado")
    
    hashed_password = get_password_hash(payload.password)
    # Automatically get the first tenant, since we are moving away from passing it via the frontend temporarily or defaulting to the only tenant (cerberus local)
    from src.modules.tenants.models import Tenant
    tenant = db.query(Tenant).first()
    if not tenant:
        raise HTTPException(status_code=400, detail="No tenants found in db to assign.")

    new_user = User(
        email=payload.email,
        password_hash=hashed_password,
        name=payload.email.split("@")[0],
        tenant_id=tenant.id
    )
    db.add(new_user)
    db.commit()
    return {"message": "User registered successfully"}


@router.get("/invite-info")
def get_invite_info(token: str, db: Session = Depends(get_db)):
    import hashlib
    from datetime import datetime, timezone
    from src.modules.users.models import UserInvite

    token_hash = hashlib.sha256(token.strip().encode("utf-8")).hexdigest()
    invite = db.query(UserInvite).filter(UserInvite.token_hash == token_hash).first()
    if not invite:
        raise HTTPException(status_code=404, detail="Convite inválido ou não encontrado.")
    if invite.used_at is not None:
        raise HTTPException(status_code=410, detail="Este link de convite já foi utilizado.")
    if invite.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Este link de convite expirou.")

    suggested_name = invite.name or invite.email.split("@")[0].replace(".", " ").title()
    return {
        "valid": True,
        "email": invite.email,
        "suggested_name": suggested_name,
        "role": invite.role,
    }


@router.post("/accept-invite")
def accept_invite(payload: dict, db: Session = Depends(get_db)):
    import hashlib
    from datetime import datetime, timezone
    from src.modules.users.models import UserInvite, UserRole, UserRoleEnum, UserCompany

    token = str(payload.get("token") or "").strip()
    name = str(payload.get("name") or "").strip()
    password = str(payload.get("password") or "")
    confirm_password = str(payload.get("confirm_password") or "")

    if not token:
        raise HTTPException(status_code=400, detail="Token ausente.")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="A senha deve ter no mínimo 6 caracteres.")
    if password != confirm_password:
        raise HTTPException(status_code=400, detail="As senhas não conferem.")

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    invite = db.query(UserInvite).filter(UserInvite.token_hash == token_hash).first()
    if not invite:
        raise HTTPException(status_code=404, detail="Convite inválido ou não encontrado.")
    if invite.used_at is not None:
        raise HTTPException(status_code=410, detail="Este link de convite já foi utilizado.")
    if invite.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Este link de convite expirou.")

    target_role = UserRoleEnum[invite.role] if invite.role in UserRoleEnum.__members__ else UserRoleEnum.HOMOLOGACAO
    user = db.query(User).filter(User.email == invite.email).first()
    hashed = get_password_hash(password)
    final_name = name or invite.name or invite.email.split("@")[0].replace(".", " ").title()

    if not user:
        user = User(
            tenant_id=invite.tenant_id,
            name=final_name,
            email=invite.email,
            password_hash=hashed,
            is_active=True,
        )
        db.add(user)
        db.flush()
    else:
        user.password_hash = hashed
        user.is_active = True
        if name:
            user.name = final_name

    has_role = db.query(UserRole).filter(UserRole.user_id == user.id, UserRole.role == target_role).first()
    if not has_role:
        db.add(UserRole(user_id=user.id, role=target_role))

    if invite.company_id:
        has_comp = db.query(UserCompany).filter(
            UserCompany.user_id == user.id, UserCompany.company_id == invite.company_id
        ).first()
        if not has_comp:
            has_any_comp = db.query(UserCompany).filter(UserCompany.user_id == user.id).first()
            db.add(UserCompany(
                user_id=user.id,
                company_id=invite.company_id,
                is_default=(has_any_comp is None),
            ))

    invite.used_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    roles = [r.role.name for r in user.roles]
    access_token = create_access_token(
        data={"user_id": user.id, "tenant_id": user.tenant_id, "roles": roles}
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "email": user.email,
        "roles": roles,
    }

