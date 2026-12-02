from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime

from src.core.database import get_db
from src.modules.auth.dependencies import get_current_user
from src.modules.users.models import User
from src.modules.messaging.models import EmailConfig, EmailTrigger, EmailLog, EmailStatusEnum
from src.modules.messaging.schemas import (
    EmailConfigCreate,
    EmailConfigUpdate,
    EmailConfigResponse,
    EmailTriggerCreate,
    EmailTriggerUpdate,
    EmailTriggerResponse,
    EmailLogResponse,
    EmailTestRequest,
    AvailableAction,
)
from src.modules.messaging.service import (
    encrypt_password,
    get_active_config,
    resolve_config_for_trigger,
    send_test_email_sync,
    create_and_dispatch_email,
    AVAILABLE_ACTIONS,
)

router = APIRouter(prefix="/messaging", tags=["Messaging"])


def _require_admin(current_user: User):
    """Validate that the current user has ADMIN role."""
    roles = [r.role.value for r in current_user.roles]
    if "ADMIN" not in roles:
        raise HTTPException(status_code=403, detail="Acesso restrito a administradores.")


# ==================== SMTP CONFIG (MULTI-ACCOUNT + LEGACY COMPAT) ====================

def _unset_other_defaults(db: Session, tenant_id: str, exclude_id: Optional[str] = None) -> None:
    q = db.query(EmailConfig).filter(
        EmailConfig.tenant_id == tenant_id,
        EmailConfig.is_default == True,
    )
    if exclude_id:
        q = q.filter(EmailConfig.id != exclude_id)
    q.update({EmailConfig.is_default: False}, synchronize_session=False)


def _ensure_one_default_active(db: Session, tenant_id: str) -> None:
    has_default = db.query(EmailConfig).filter(
        EmailConfig.tenant_id == tenant_id,
        EmailConfig.is_active == True,
        EmailConfig.is_default == True,
    ).first()
    if not has_default:
        first_active = (
            db.query(EmailConfig)
            .filter(EmailConfig.tenant_id == tenant_id, EmailConfig.is_active == True)
            .order_by(EmailConfig.created_at.asc())
            .first()
        )
        if first_active:
            first_active.is_default = True


@router.get("/configs", response_model=List[EmailConfigResponse])
def list_configs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    return (
        db.query(EmailConfig)
        .filter(EmailConfig.tenant_id == current_user.tenant_id)
        .order_by(EmailConfig.is_default.desc(), EmailConfig.is_active.desc(), EmailConfig.created_at.asc())
        .all()
    )


@router.post("/configs", response_model=EmailConfigResponse)
def create_config_account(
    payload: EmailConfigCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Creates a new SMTP/IMAP email account for the tenant without overwriting existing accounts."""
    _require_admin(current_user)

    existing_count = db.query(EmailConfig).filter(
        EmailConfig.tenant_id == current_user.tenant_id,
        EmailConfig.is_active == True,
    ).count()

    make_default = bool(payload.is_default) or (existing_count == 0)
    if make_default:
        _unset_other_defaults(db, current_user.tenant_id)

    encrypted_pwd = encrypt_password(payload.smtp_password)
    encrypted_imap_pwd = encrypt_password(payload.imap_password) if payload.imap_password else None

    config = EmailConfig(
        tenant_id=current_user.tenant_id,
        account_label=(payload.account_label or "").strip() or payload.sender_name,
        is_default=make_default,
        is_active=True if payload.is_active is None else bool(payload.is_active),
        smtp_host=payload.smtp_host.strip(),
        smtp_port=payload.smtp_port,
        smtp_user=payload.smtp_user.strip(),
        smtp_password_encrypted=encrypted_pwd,
        smtp_use_tls=payload.smtp_use_tls,
        smtp_use_ssl=payload.smtp_use_ssl,
        sender_name=payload.sender_name.strip(),
        sender_email=str(payload.sender_email).strip(),
        imap_host=(payload.imap_host or "").strip() or None,
        imap_port=payload.imap_port or 993,
        imap_user=(payload.imap_user or "").strip() or None,
        imap_password_encrypted=encrypted_imap_pwd,
        imap_use_ssl=payload.imap_use_ssl if payload.imap_use_ssl is not None else True,
        imap_use_tls=payload.imap_use_tls if payload.imap_use_tls is not None else False,
    )
    db.add(config)
    db.flush()
    _ensure_one_default_active(db, current_user.tenant_id)
    db.commit()
    db.refresh(config)
    return config


@router.put("/configs/{config_id}", response_model=EmailConfigResponse)
def update_config_account(
    config_id: str,
    payload: EmailConfigUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)

    config = db.query(EmailConfig).filter(
        EmailConfig.id == config_id,
        EmailConfig.tenant_id == current_user.tenant_id,
    ).first()
    if not config:
        raise HTTPException(status_code=404, detail="Conta de e-mail SMTP não encontrada.")

    if payload.account_label is not None:
        config.account_label = payload.account_label.strip() or config.sender_name
    if payload.is_active is not None:
        config.is_active = bool(payload.is_active)
        if not config.is_active and config.is_default:
            config.is_default = False
    if payload.is_default is True:
        _unset_other_defaults(db, current_user.tenant_id, exclude_id=config.id)
        config.is_default = True
        config.is_active = True

    if payload.smtp_host is not None:
        config.smtp_host = payload.smtp_host.strip()
    if payload.smtp_port is not None:
        config.smtp_port = payload.smtp_port
    if payload.smtp_user is not None:
        config.smtp_user = payload.smtp_user.strip()
    if payload.smtp_password:
        config.smtp_password_encrypted = encrypt_password(payload.smtp_password)
    if payload.smtp_use_tls is not None:
        config.smtp_use_tls = payload.smtp_use_tls
    if payload.smtp_use_ssl is not None:
        config.smtp_use_ssl = payload.smtp_use_ssl
    if payload.sender_name is not None:
        config.sender_name = payload.sender_name.strip()
    if payload.sender_email is not None:
        config.sender_email = str(payload.sender_email).strip()

    if payload.imap_host is not None:
        config.imap_host = payload.imap_host.strip() or None
    if payload.imap_port is not None:
        config.imap_port = payload.imap_port
    if payload.imap_user is not None:
        config.imap_user = payload.imap_user.strip() or None
    if payload.imap_password:
        config.imap_password_encrypted = encrypt_password(payload.imap_password)
    if payload.imap_use_ssl is not None:
        config.imap_use_ssl = payload.imap_use_ssl
    if payload.imap_use_tls is not None:
        config.imap_use_tls = payload.imap_use_tls

    db.flush()
    _ensure_one_default_active(db, current_user.tenant_id)
    db.commit()
    db.refresh(config)
    return config


@router.patch("/configs/{config_id}/set-default", response_model=EmailConfigResponse)
def set_default_config_account(
    config_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)

    config = db.query(EmailConfig).filter(
        EmailConfig.id == config_id,
        EmailConfig.tenant_id == current_user.tenant_id,
    ).first()
    if not config:
        raise HTTPException(status_code=404, detail="Conta de e-mail SMTP não encontrada.")

    _unset_other_defaults(db, current_user.tenant_id, exclude_id=config.id)
    config.is_default = True
    config.is_active = True
    db.commit()
    db.refresh(config)
    return config


@router.delete("/configs/{config_id}")
def delete_config_account(
    config_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)

    config = db.query(EmailConfig).filter(
        EmailConfig.id == config_id,
        EmailConfig.tenant_id == current_user.tenant_id,
    ).first()
    if not config:
        raise HTTPException(status_code=404, detail="Conta de e-mail SMTP não encontrada.")

    db.delete(config)
    db.flush()
    _ensure_one_default_active(db, current_user.tenant_id)
    db.commit()
    return {"status": "success", "message": "Conta de e-mail removida com sucesso."}


@router.get("/config", response_model=Optional[EmailConfigResponse])
def get_config(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    config = get_active_config(db, current_user.tenant_id)
    return config


@router.post("/config", response_model=EmailConfigResponse)
def save_config(
    payload: EmailConfigCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)

    # Check if config already exists for this tenant
    existing = get_active_config(db, current_user.tenant_id)

    encrypted_pwd = encrypt_password(payload.smtp_password)
    encrypted_imap_pwd = None
    if payload.imap_password:
        encrypted_imap_pwd = encrypt_password(payload.imap_password)

    if existing:
        # Update existing
        existing.smtp_host = payload.smtp_host
        existing.smtp_port = payload.smtp_port
        existing.smtp_user = payload.smtp_user
        existing.smtp_password_encrypted = encrypted_pwd
        existing.smtp_use_tls = payload.smtp_use_tls
        existing.smtp_use_ssl = payload.smtp_use_ssl
        existing.sender_name = payload.sender_name
        existing.sender_email = payload.sender_email
        
        # IMAP Fields
        existing.imap_host = payload.imap_host
        existing.imap_port = payload.imap_port
        existing.imap_user = payload.imap_user
        if encrypted_imap_pwd:
            existing.imap_password_encrypted = encrypted_imap_pwd
        existing.imap_use_ssl = payload.imap_use_ssl if payload.imap_use_ssl is not None else True
        existing.imap_use_tls = payload.imap_use_tls if payload.imap_use_tls is not None else False
        
        db.commit()
        db.refresh(existing)
        return existing
    else:
        # Create new
        config = EmailConfig(
            tenant_id=current_user.tenant_id,
            smtp_host=payload.smtp_host,
            smtp_port=payload.smtp_port,
            smtp_user=payload.smtp_user,
            smtp_password_encrypted=encrypted_pwd,
            smtp_use_tls=payload.smtp_use_tls,
            smtp_use_ssl=payload.smtp_use_ssl,
            sender_name=payload.sender_name,
            sender_email=payload.sender_email,
            
            # IMAP Fields
            imap_host=payload.imap_host,
            imap_port=payload.imap_port,
            imap_user=payload.imap_user,
            imap_password_encrypted=encrypted_imap_pwd,
            imap_use_ssl=payload.imap_use_ssl if payload.imap_use_ssl is not None else True,
            imap_use_tls=payload.imap_use_tls if payload.imap_use_tls is not None else False,
        )
        db.add(config)
        db.commit()
        db.refresh(config)
        return config


@router.put("/config", response_model=EmailConfigResponse)
def update_config(
    payload: EmailConfigUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)

    config = get_active_config(db, current_user.tenant_id)
    if not config:
        raise HTTPException(status_code=404, detail="Configuração SMTP/IMAP não encontrada.")

    # SMTP Fields
    if payload.smtp_host is not None:
        config.smtp_host = payload.smtp_host
    if payload.smtp_port is not None:
        config.smtp_port = payload.smtp_port
    if payload.smtp_user is not None:
        config.smtp_user = payload.smtp_user
    if payload.smtp_password is not None:
        config.smtp_password_encrypted = encrypt_password(payload.smtp_password)
    if payload.smtp_use_tls is not None:
        config.smtp_use_tls = payload.smtp_use_tls
    if payload.smtp_use_ssl is not None:
        config.smtp_use_ssl = payload.smtp_use_ssl
    if payload.sender_name is not None:
        config.sender_name = payload.sender_name
    if payload.sender_email is not None:
        config.sender_email = payload.sender_email

    # IMAP Fields
    if payload.imap_host is not None:
        config.imap_host = payload.imap_host
    if payload.imap_port is not None:
        config.imap_port = payload.imap_port
    if payload.imap_user is not None:
        config.imap_user = payload.imap_user
    if payload.imap_password is not None:
        config.imap_password_encrypted = encrypt_password(payload.imap_password)
    if payload.imap_use_ssl is not None:
        config.imap_use_ssl = payload.imap_use_ssl
    if payload.imap_use_tls is not None:
        config.imap_use_tls = payload.imap_use_tls

    db.commit()
    db.refresh(config)
    return config


@router.post("/config/test")
def test_config(
    payload: EmailTestRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)

    if payload.smtp_host:
        # Use provided SMTP details to test live values (either editing an existing config_id or creating a new one)
        existing = None
        if payload.config_id:
            existing = db.query(EmailConfig).filter(
                EmailConfig.id == payload.config_id,
                EmailConfig.tenant_id == current_user.tenant_id,
            ).first()

        pwd_encrypted = ""
        if payload.smtp_password:
            pwd_encrypted = encrypt_password(payload.smtp_password)
        elif existing:
            pwd_encrypted = existing.smtp_password_encrypted
        else:
            raise HTTPException(
                status_code=400,
                detail="Informe a senha SMTP para testar esta nova conta de e-mail antes de salvá-la.",
            )

        config = EmailConfig(
            tenant_id=current_user.tenant_id,
            smtp_host=payload.smtp_host.strip(),
            smtp_port=payload.smtp_port or 587,
            smtp_user=(payload.smtp_user or "").strip(),
            smtp_password_encrypted=pwd_encrypted,
            smtp_use_tls=payload.smtp_use_tls if payload.smtp_use_tls is not None else True,
            smtp_use_ssl=payload.smtp_use_ssl if payload.smtp_use_ssl is not None else False,
            sender_name=(payload.sender_name or "Cerberus Test").strip(),
            sender_email=(payload.sender_email or payload.smtp_user or "").strip(),
        )
    else:
        if payload.config_id:
            config = db.query(EmailConfig).filter(
                EmailConfig.id == payload.config_id,
                EmailConfig.tenant_id == current_user.tenant_id,
            ).first()
        else:
            config = get_active_config(db, current_user.tenant_id)
        if not config:
            raise HTTPException(status_code=404, detail="Configure o SMTP antes de testar.")

    result = send_test_email_sync(config, payload.recipient_email, payload.subject, payload.body)

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    return result


# ==================== TRIGGERS ====================

def _validate_trigger_email_config_id(db: Session, tenant_id: str, email_config_id: Optional[str]) -> Optional[str]:
    clean_id = (email_config_id or "").strip() or None
    if not clean_id:
        return None
    exists = db.query(EmailConfig).filter(
        EmailConfig.id == clean_id,
        EmailConfig.tenant_id == tenant_id,
    ).first()
    if not exists:
        raise HTTPException(status_code=400, detail="Conta de e-mail selecionada não pertence a esta empresa/tenant.")
    return clean_id


@router.get("/triggers", response_model=List[EmailTriggerResponse])
def list_triggers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    from src.modules.messaging.service import ensure_default_onboarding_trigger
    ensure_default_onboarding_trigger(db, current_user.tenant_id)

    triggers = db.query(EmailTrigger).filter(
        EmailTrigger.tenant_id == current_user.tenant_id
    ).order_by(EmailTrigger.action_key).all()

    return triggers


@router.post("/triggers", response_model=EmailTriggerResponse)
def create_trigger(
    payload: EmailTriggerCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)

    # Validate action_key exists in available actions
    valid_keys = [a["key"] for a in AVAILABLE_ACTIONS]
    if payload.action_key not in valid_keys:
        raise HTTPException(status_code=400, detail=f"Ação inválida: {payload.action_key}")

    resolved_cfg_id = _validate_trigger_email_config_id(db, current_user.tenant_id, payload.email_config_id)

    trigger = EmailTrigger(
        tenant_id=current_user.tenant_id,
        email_config_id=resolved_cfg_id,
        action_key=payload.action_key,
        action_label=payload.action_label,
        is_active=payload.is_active,
        subject_template=payload.subject_template,
        body_template=payload.body_template,
        recipients_type=payload.recipients_type.value,
        recipients_fixed=payload.recipients_fixed,
        recipients_roles=payload.recipients_roles,
    )
    db.add(trigger)
    db.commit()
    db.refresh(trigger)
    return trigger


@router.put("/triggers/{trigger_id}", response_model=EmailTriggerResponse)
def update_trigger(
    trigger_id: str,
    payload: EmailTriggerUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)

    trigger = db.query(EmailTrigger).filter(
        EmailTrigger.id == trigger_id,
        EmailTrigger.tenant_id == current_user.tenant_id,
    ).first()

    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger não encontrado.")

    if "email_config_id" in payload.model_fields_set:
        trigger.email_config_id = _validate_trigger_email_config_id(
            db, current_user.tenant_id, payload.email_config_id
        )
    if payload.action_label is not None:
        trigger.action_label = payload.action_label
    if payload.is_active is not None:
        trigger.is_active = payload.is_active
    if payload.subject_template is not None:
        trigger.subject_template = payload.subject_template
    if payload.body_template is not None:
        trigger.body_template = payload.body_template
    if payload.recipients_type is not None:
        trigger.recipients_type = payload.recipients_type.value
    if payload.recipients_fixed is not None:
        trigger.recipients_fixed = payload.recipients_fixed
    if payload.recipients_roles is not None:
        trigger.recipients_roles = payload.recipients_roles

    db.commit()
    db.refresh(trigger)
    return trigger


@router.delete("/triggers/{trigger_id}")
def delete_trigger(
    trigger_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)

    trigger = db.query(EmailTrigger).filter(
        EmailTrigger.id == trigger_id,
        EmailTrigger.tenant_id == current_user.tenant_id,
    ).first()

    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger não encontrado.")

    db.delete(trigger)
    db.commit()
    return {"status": "success", "message": "Trigger removido com sucesso."}


@router.patch("/triggers/{trigger_id}/toggle", response_model=EmailTriggerResponse)
def toggle_trigger(
    trigger_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)

    trigger = db.query(EmailTrigger).filter(
        EmailTrigger.id == trigger_id,
        EmailTrigger.tenant_id == current_user.tenant_id,
    ).first()

    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger não encontrado.")

    trigger.is_active = not trigger.is_active
    db.commit()
    db.refresh(trigger)
    return trigger


# ==================== LOGS ====================

@router.get("/logs", response_model=List[EmailLogResponse])
def list_logs(
    status: Optional[str] = Query(None, description="Filtrar por status (PENDING, RETRYING, SENT, FAILED)"),
    action_key: Optional[str] = Query(None, description="Filtrar por ação"),
    date_from: Optional[str] = Query(None, description="Data início (YYYY-MM-DD)"),
    date_to: Optional[str] = Query(None, description="Data fim (YYYY-MM-DD)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)

    query = db.query(EmailLog).filter(
        EmailLog.tenant_id == current_user.tenant_id
    )

    if status:
        try:
            status_enum = EmailStatusEnum(status)
            query = query.filter(EmailLog.status == status_enum)
        except ValueError:
            pass

    if action_key:
        query = query.filter(EmailLog.action_key == action_key)

    if date_from:
        try:
            dt_from = datetime.strptime(date_from, "%Y-%m-%d")
            query = query.filter(EmailLog.created_at >= dt_from)
        except ValueError:
            pass

    if date_to:
        try:
            dt_to = datetime.strptime(date_to, "%Y-%m-%d")
            query = query.filter(EmailLog.created_at <= dt_to.replace(hour=23, minute=59, second=59))
        except ValueError:
            pass

    total = query.count()
    logs = query.order_by(EmailLog.created_at.desc()).offset(
        (page - 1) * page_size
    ).limit(page_size).all()

    # Return total count in header for frontend pagination
    from fastapi.responses import JSONResponse
    from pydantic import TypeAdapter
    adapter = TypeAdapter(List[EmailLogResponse])
    data = adapter.validate_python(logs, from_attributes=True)

    response = JSONResponse(content=[item.model_dump(mode="json") for item in data])
    response.headers["X-Total-Count"] = str(total)
    return response


@router.get("/logs/{log_id}", response_model=EmailLogResponse)
def get_log_detail(
    log_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)

    log = db.query(EmailLog).filter(
        EmailLog.id == log_id,
        EmailLog.tenant_id == current_user.tenant_id,
    ).first()

    if not log:
        raise HTTPException(status_code=404, detail="Log não encontrado.")

    return log


@router.post("/logs/{log_id}/resend")
def resend_email(
    log_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Re-send a FAILED email manually."""
    _require_admin(current_user)

    log = db.query(EmailLog).filter(
        EmailLog.id == log_id,
        EmailLog.tenant_id == current_user.tenant_id,
        EmailLog.status == EmailStatusEnum.FAILED,
    ).first()

    if not log:
        raise HTTPException(status_code=404, detail="Log não encontrado ou não está com status FAILED.")

    config = None
    if getattr(log, "email_config_id", None):
        config = db.query(EmailConfig).filter(
            EmailConfig.id == log.email_config_id,
            EmailConfig.tenant_id == current_user.tenant_id,
            EmailConfig.is_active == True,
        ).first()
    if not config:
        config = resolve_config_for_trigger(db, current_user.tenant_id, log.trigger)
    if not config:
        raise HTTPException(status_code=400, detail="Configuração SMTP não encontrada.")

    # Reset retry count and re-dispatch
    log.status = EmailStatusEnum.PENDING
    log.retry_count = 0
    log.error_message = None
    log.email_config_id = config.id
    log.sender_email = config.sender_email
    db.commit()

    from src.modules.messaging.service import _send_with_retry
    from src.core.config import settings

    background_tasks.add_task(
        _send_with_retry,
        log_id=log.id,
        config_id=config.id,
        recipient_email=log.recipient_email,
        subject=log.subject,
        body_html=log.body_preview or "",
        db_url=str(settings.DATABASE_URL),
    )

    return {"status": "success", "message": "Re-envio agendado com sucesso."}


# ==================== AVAILABLE ACTIONS ====================

@router.get("/actions", response_model=List[AvailableAction])
def list_available_actions(
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    return AVAILABLE_ACTIONS


# ==================== WHATSAPP QR CODE & LOGS ====================

from pydantic import BaseModel
from src.modules.messaging import whatsapp_service


class WhatsAppTemplateUpdateRequest(BaseModel):
    message_template: Optional[str] = None
    proposal_message_template: Optional[str] = None
    is_active: bool = True


class WhatsAppTestSendRequest(BaseModel):
    recipient_phone: str
    message: Optional[str] = None


@router.get("/whatsapp/status")
def get_whatsapp_status_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return whatsapp_service.get_whatsapp_status(db, current_user.tenant_id)


@router.post("/whatsapp/connect")
def connect_whatsapp_qr_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    return whatsapp_service.start_whatsapp_qr_session(db, current_user.tenant_id)


@router.post("/whatsapp/disconnect")
def disconnect_whatsapp_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    return whatsapp_service.disconnect_whatsapp_session(db, current_user.tenant_id)


@router.put("/whatsapp/template")
def update_whatsapp_template_endpoint(
    payload: WhatsAppTemplateUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    return whatsapp_service.update_whatsapp_template(
        db,
        current_user.tenant_id,
        message_template=payload.message_template,
        is_active=payload.is_active,
        proposal_message_template=payload.proposal_message_template,
    )


@router.post("/whatsapp/test-send")
def test_whatsapp_send_endpoint(
    payload: WhatsAppTestSendRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    msg = payload.message or "Olá! Esta é uma mensagem de teste enviada pelo sistema Cerberus via conexão WhatsApp."
    return whatsapp_service.send_whatsapp_message(
        db=db,
        tenant_id=current_user.tenant_id,
        recipient_phone=payload.recipient_phone,
        message_body=msg,
        action_key="whatsapp.test",
        source_module="mensageria",
        user=current_user,
    )


@router.get("/whatsapp/logs")
def list_whatsapp_logs_endpoint(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    return whatsapp_service.list_whatsapp_logs(db, current_user.tenant_id, skip=skip, limit=limit)


@router.post("/whatsapp/webhook/receipt")
def whatsapp_receipt_webhook_endpoint(
    payload: dict,
    db: Session = Depends(get_db),
):
    """Internal webhook called by whatsapp-bridge when Baileys receives SERVER_ACK / DELIVERED / READ."""
    return whatsapp_service.apply_whatsapp_receipt_webhook(db, payload)


@router.post("/logs/check-bounces")
def trigger_imap_bounce_check_endpoint(
    current_user: User = Depends(get_current_user),
):
    """Allows triggering an immediate IMAP bounce scan on demand."""
    from src.modules.messaging.bounce_checker import poll_imap_bounces_once
    updated = poll_imap_bounces_once()
    return {"checked": True, "bounces_detected": updated}

