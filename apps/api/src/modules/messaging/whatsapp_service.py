import os
import re
import base64
import logging
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
import httpx
from sqlalchemy.orm import Session

from src.modules.messaging.models import WhatsAppConfig, WhatsAppLog
from src.modules.users.models import User

logger = logging.getLogger(__name__)

DEFAULT_WHATSAPP_TEMPLATE = (
    "Olá, *{{cliente}}*! 👋\n\n"
    "Sua proposta comercial *{{numero_proposta}}* com a *{{equipe_venda}}* foi confirmada!\n\n"
    "Para concluirmos a formalização do seu contrato, acesse o link abaixo para preencher/validar sua *Ficha Cadastral* e anexar os documentos:\n\n"
    "🔗 {{link_ficha_cadastral}}\n\n"
    "Consultor responsável: {{vendedor}}\n"
    "Qualquer dúvida, estamos à disposição!"
)

DEFAULT_WHATSAPP_PROPOSAL_TEMPLATE = (
    "Olá, *{{cliente}}*! 👋\n\n"
    "Segue em anexo a sua *Proposta Comercial Nº {{numero_proposta}}* elaborada pela equipe *{{equipe_venda}}*.\n\n"
    "💼 *Consultor responsável:* {{vendedor}}\n"
    "💰 *Resumo comercial:* {{valor_total}}\n\n"
    "Ficamos à disposição para esclarecer qualquer dúvida e avançarmos com a aprovação!"
)

WHATSAPP_BRIDGE_URL = os.getenv("WHATSAPP_BRIDGE_URL", "http://whatsapp:3001")


def normalize_br_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", str(phone or ""))
    if not digits:
        return ""
    if len(digits) in (10, 11) and not digits.startswith("55"):
        digits = "55" + digits
    return digits


def get_or_create_whatsapp_config(db: Session, tenant_id: str) -> WhatsAppConfig:
    cfg = db.query(WhatsAppConfig).filter(WhatsAppConfig.tenant_id == tenant_id).first()
    if not cfg:
        cfg = WhatsAppConfig(
            tenant_id=tenant_id,
            session_name=f"cerberus_{tenant_id[:8]}",
            status="DISCONNECTED",
            message_template=DEFAULT_WHATSAPP_TEMPLATE,
            proposal_message_template=DEFAULT_WHATSAPP_PROPOSAL_TEMPLATE,
            is_active=True,
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    else:
        changed = False
        if not cfg.message_template:
            cfg.message_template = DEFAULT_WHATSAPP_TEMPLATE
            changed = True
        if not getattr(cfg, "proposal_message_template", None):
            cfg.proposal_message_template = DEFAULT_WHATSAPP_PROPOSAL_TEMPLATE
            changed = True
        if changed:
            db.add(cfg)
            db.commit()
            db.refresh(cfg)
    return cfg


def get_whatsapp_status(db: Session, tenant_id: str) -> Dict[str, Any]:
    cfg = get_or_create_whatsapp_config(db, tenant_id)
    bridge_data: Dict[str, Any] = {}

    try:
        with httpx.Client(timeout=4.0) as client:
            resp = client.get(f"{WHATSAPP_BRIDGE_URL}/sessions/{cfg.session_name}/status")
            if resp.status_code == 200:
                bridge_data = resp.json()
                new_status = bridge_data.get("status", cfg.status)
                if new_status != cfg.status or bridge_data.get("phone_number") != cfg.phone_number:
                    cfg.status = new_status
                    cfg.phone_number = bridge_data.get("phone_number") or cfg.phone_number
                    cfg.profile_name = bridge_data.get("profile_name") or cfg.profile_name
                    if new_status == "CONNECTED":
                        cfg.last_connected_at = datetime.now(timezone.utc)
                    db.add(cfg)
                    db.commit()
                    db.refresh(cfg)
    except Exception as e:
        logger.debug(f"[WhatsApp] Bridge unreachable at {WHATSAPP_BRIDGE_URL}: {e}")

    return {
        "id": cfg.id,
        "tenant_id": cfg.tenant_id,
        "session_name": cfg.session_name,
        "status": bridge_data.get("status", cfg.status),
        "phone_number": bridge_data.get("phone_number", cfg.phone_number),
        "profile_name": bridge_data.get("profile_name", cfg.profile_name),
        "qr_code_base64": bridge_data.get("qr_code_base64"),
        "qr_text": bridge_data.get("qr_text"),
        "bridge_online": bool(bridge_data),
        "message_template": cfg.message_template or DEFAULT_WHATSAPP_TEMPLATE,
        "proposal_message_template": getattr(cfg, "proposal_message_template", None) or DEFAULT_WHATSAPP_PROPOSAL_TEMPLATE,
        "is_active": cfg.is_active,
        "last_connected_at": cfg.last_connected_at.isoformat() if cfg.last_connected_at else None,
    }


def start_whatsapp_qr_session(db: Session, tenant_id: str) -> Dict[str, Any]:
    from fastapi import HTTPException

    cfg = get_or_create_whatsapp_config(db, tenant_id)
    try:
        with httpx.Client(timeout=18.0) as client:
            resp = client.post(
                f"{WHATSAPP_BRIDGE_URL}/sessions/{cfg.session_name}/connect",
                json={"reset": True},
            )
            if resp.status_code == 200:
                data = resp.json()
                cfg.status = data.get("status", "QR_READY")
                if data.get("phone_number"):
                    cfg.phone_number = data.get("phone_number")
                if data.get("profile_name"):
                    cfg.profile_name = data.get("profile_name")
                db.add(cfg)
                db.commit()
                return {
                    **get_whatsapp_status(db, tenant_id),
                    **data,
                    "bridge_online": True,
                }
            err_detail = resp.text[:200]
            raise HTTPException(
                status_code=502,
                detail=f"Falha ao iniciar sessão no serviço WhatsApp Bridge: {err_detail}",
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.warning(f"[WhatsApp] Could not reach bridge to start QR session: {e}")
        cfg.status = "DISCONNECTED"
        db.add(cfg)
        db.commit()
        raise HTTPException(
            status_code=503,
            detail="Serviço WhatsApp Bridge indisponível (container whatsapp na porta 3001 offline). Inicie o container para gerar o QR Code oficial.",
        )


def disconnect_whatsapp_session(db: Session, tenant_id: str) -> Dict[str, Any]:
    cfg = get_or_create_whatsapp_config(db, tenant_id)
    try:
        with httpx.Client(timeout=5.0) as client:
            client.post(f"{WHATSAPP_BRIDGE_URL}/sessions/{cfg.session_name}/disconnect")
    except Exception:
        pass

    cfg.status = "DISCONNECTED"
    cfg.phone_number = None
    cfg.profile_name = None
    db.add(cfg)
    db.commit()
    return get_whatsapp_status(db, tenant_id)


def update_whatsapp_template(
    db: Session,
    tenant_id: str,
    message_template: Optional[str] = None,
    is_active: bool = True,
    proposal_message_template: Optional[str] = None,
) -> Dict[str, Any]:
    cfg = get_or_create_whatsapp_config(db, tenant_id)
    if message_template is not None:
        cfg.message_template = message_template.strip() or DEFAULT_WHATSAPP_TEMPLATE
    if proposal_message_template is not None:
        cfg.proposal_message_template = proposal_message_template.strip() or DEFAULT_WHATSAPP_PROPOSAL_TEMPLATE
    cfg.is_active = is_active
    db.add(cfg)
    db.commit()
    return get_whatsapp_status(db, tenant_id)


def send_whatsapp_message(
    db: Session,
    tenant_id: str,
    recipient_phone: str,
    message_body: str,
    action_key: str = "express_sale.customer_onboarding",
    source_module: str = "vendas_express",
    source_entity_id: Optional[str] = None,
    user: Optional[User] = None,
    document_bytes: Optional[bytes] = None,
    document_filename: Optional[str] = None,
    document_mimetype: str = "application/pdf",
) -> Dict[str, Any]:
    cfg = get_or_create_whatsapp_config(db, tenant_id)
    if not cfg.is_active and action_key != "whatsapp.test":
        return {"sent": False, "error": "O envio via WhatsApp está desativado em Segurança > Mensageria."}

    clean_phone = normalize_br_phone(recipient_phone)
    if not clean_phone:
        return {"sent": False, "error": "Número de WhatsApp inválido."}

    log_body = message_body
    if document_filename:
        log_body = f"[PDF: {document_filename}] {message_body}".strip()

    log = WhatsAppLog(
        tenant_id=tenant_id,
        action_key=action_key,
        source_module=source_module,
        source_entity_id=source_entity_id,
        requested_by_user_id=str(user.id) if user else None,
        requested_by_user_name=user.name if user else "Sistema",
        recipient_phone=clean_phone,
        message_body=log_body,
        status="PENDING",
    )
    db.add(log)
    db.flush()

    sent = False
    err_msg = None
    error_code = None
    req_payload: Dict[str, Any] = {"phone": clean_phone, "message": message_body}
    if document_bytes:
        req_payload["document_base64"] = base64.b64encode(document_bytes).decode("ascii")
        req_payload["file_name"] = document_filename or "Proposta_Comercial.pdf"
        req_payload["mimetype"] = document_mimetype or "application/pdf"

    timeout_secs = 35.0 if document_bytes else 14.0
    try:
        with httpx.Client(timeout=timeout_secs) as client:
            resp = client.post(
                f"{WHATSAPP_BRIDGE_URL}/sessions/{cfg.session_name}/send",
                json=req_payload,
            )
            body_json = resp.json() if resp.content else {}
            if resp.status_code == 200 and body_json.get("success"):
                sent = True
                log.status = "SENT"
                log.delivery_status = body_json.get("delivery_status") or "SERVER_ACK"
                log.external_message_id = body_json.get("message_id")
                log.resolved_jid = body_json.get("jid")
                log.sent_at = datetime.now(timezone.utc)
            else:
                error_code = body_json.get("code")
                err_msg = body_json.get("error") or f"HTTP {resp.status_code}"
                log.status = "FAILED"
                log.delivery_status = "NO_WHATSAPP" if error_code == "NO_WHATSAPP" else "FAILED"
                log.error_message = err_msg
    except Exception as e:
        err_msg = f"Sessão WhatsApp não conectada ou bridge indisponível ({str(e)[:120]})"
        log.status = "FAILED"
        log.delivery_status = "FAILED"
        log.error_message = err_msg

    db.add(log)
    db.commit()
    db.refresh(log)

    return {
        "sent": sent,
        "log_id": log.id,
        "status": log.status,
        "delivery_status": log.delivery_status,
        "code": error_code,
        "external_message_id": log.external_message_id,
        "recipient_phone": clean_phone,
        "error": err_msg,
    }


def apply_whatsapp_receipt_webhook(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    message_id = str(payload.get("message_id") or "").strip()
    delivery_status = str(payload.get("delivery_status") or "").strip().upper()
    if not message_id or delivery_status not in ("SERVER_ACK", "DELIVERED", "READ"):
        return {"updated": False}

    log = db.query(WhatsAppLog).filter(WhatsAppLog.external_message_id == message_id).first()
    if not log:
        return {"updated": False}

    rank = {"PENDING": 1, "SERVER_ACK": 2, "DELIVERED": 3, "READ": 4}
    if rank.get(delivery_status, 0) >= rank.get(log.delivery_status or "PENDING", 0):
        log.delivery_status = delivery_status
        now = datetime.now(timezone.utc)
        if delivery_status in ("DELIVERED", "READ") and not log.delivered_at:
            log.delivered_at = now
        if delivery_status == "READ" and not log.read_at:
            log.read_at = now
        db.add(log)
        db.commit()
    return {"updated": True, "log_id": log.id, "delivery_status": log.delivery_status}


def list_whatsapp_logs(db: Session, tenant_id: str, skip: int = 0, limit: int = 50) -> Dict[str, Any]:
    q = db.query(WhatsAppLog).filter(WhatsAppLog.tenant_id == tenant_id)
    total = q.count()
    items = q.order_by(WhatsAppLog.created_at.desc()).offset(skip).limit(limit).all()
    return {
        "total": total,
        "items": [
            {
                "id": it.id,
                "action_key": it.action_key,
                "source_module": it.source_module,
                "source_entity_id": it.source_entity_id,
                "requested_by_user_name": it.requested_by_user_name,
                "recipient_phone": it.recipient_phone,
                "message_body": it.message_body,
                "status": it.status,
                "delivery_status": getattr(it, "delivery_status", None) or it.status,
                "external_message_id": getattr(it, "external_message_id", None),
                "error_message": it.error_message,
                "sent_at": it.sent_at.isoformat() if it.sent_at else None,
                "delivered_at": it.delivered_at.isoformat() if getattr(it, "delivered_at", None) else None,
                "read_at": it.read_at.isoformat() if getattr(it, "read_at", None) else None,
                "created_at": it.created_at.isoformat() if it.created_at else None,
            }
            for it in items
        ]
    }
