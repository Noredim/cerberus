import asyncio
import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List

from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from src.core.config import settings
from src.modules.messaging.models import (
    EmailConfig,
    EmailTrigger,
    EmailLog,
    EmailStatusEnum,
    RecipientsTypeEnum,
)
from src.modules.users.models import User, UserRole, UserRoleEnum

logger = logging.getLogger(__name__)

# --- Available Actions Registry ---
AVAILABLE_ACTIONS = [
    {
        "key": "opportunity.created",
        "label": "Nova Oportunidade Criada",
        "module": "oportunidades",
        "variables": [
            {"name": "numero", "description": "Número identificador da oportunidade"},
            {"name": "vendedor", "description": "Nome do vendedor associado"},
            {"name": "responsavel", "description": "Nome do responsável comercial/técnico"},
            {"name": "cliente", "description": "Razão social do cliente"},
            {"name": "valor_total", "description": "Valor monetário total estimado"},
            {"name": "status", "description": "Status atual da oportunidade"},
        ],
    },
    {
        "key": "opportunity.status_changed",
        "label": "Status de Oportunidade Alterado",
        "module": "oportunidades",
        "variables": [
            {"name": "numero", "description": "Número identificador da oportunidade"},
            {"name": "vendedor", "description": "Nome do vendedor associado"},
            {"name": "responsavel", "description": "Nome do responsável comercial/técnico"},
            {"name": "cliente", "description": "Razão social do cliente"},
            {"name": "valor_total", "description": "Valor monetário total estimado"},
            {"name": "status", "description": "Status atual da oportunidade"},
        ],
    },
    {
        "key": "proposal.approved",
        "label": "Proposta Aprovada",
        "module": "propostas",
        "variables": [
            {"name": "numero", "description": "Número da proposta de venda"},
            {"name": "vendedor", "description": "Nome do vendedor que elaborou a proposta"},
            {"name": "cliente", "description": "Razão social do cliente"},
            {"name": "valor", "description": "Valor total da proposta comercial"},
            {"name": "status", "description": "Status de aprovação"},
        ],
    },
    {
        "key": "proposal.rejected",
        "label": "Proposta Rejeitada",
        "module": "propostas",
        "variables": [
            {"name": "numero", "description": "Número da proposta de venda"},
            {"name": "vendedor", "description": "Nome do vendedor que elaborou a proposta"},
            {"name": "cliente", "description": "Razão social do cliente"},
            {"name": "valor", "description": "Valor total da proposta comercial"},
            {"name": "status", "description": "Status de aprovação"},
        ],
    },
    {
        "key": "licitacao.created",
        "label": "Nova Licitação Cadastrada",
        "module": "licitações",
        "variables": [
            {"name": "numero_edital", "description": "Número do edital da licitação pública"},
            {"name": "cliente", "description": "Órgão ou autarquia licitante"},
            {"name": "modalidade", "description": "Modalidade da licitação"},
            {"name": "valor_total_estimado", "description": "Valor estimado do edital"},
            {"name": "status", "description": "Status interno da licitação"},
        ],
    },
    {
        "key": "licitacao.status_changed",
        "label": "Status de Licitação Alterado",
        "module": "licitações",
        "variables": [
            {"name": "numero_edital", "description": "Número do edital da licitação pública"},
            {"name": "cliente", "description": "Órgão ou autarquia licitante"},
            {"name": "modalidade", "description": "Modalidade da licitação"},
            {"name": "valor_total_estimado", "description": "Valor estimado do edital"},
            {"name": "status", "description": "Status interno da licitação"},
        ],
    },
    {
        "key": "user.created",
        "label": "Novo Usuário Criado",
        "module": "usuários",
        "variables": [
            {"name": "nome", "description": "Nome completo do usuário"},
            {"name": "email", "description": "E-mail de login do usuário"},
        ],
    },
    {
        "key": "user.deactivated",
        "label": "Usuário Desativado",
        "module": "usuários",
        "variables": [
            {"name": "nome", "description": "Nome completo do usuário"},
            {"name": "email", "description": "E-mail de login do usuário"},
        ],
    },
    {
        "key": "express_sale.send_proposal",
        "label": "Envio de Proposta Comercial ao Cliente (Venda Express)",
        "module": "vendas_express",
        "variables": [
            {"name": "cliente", "description": "Nome ou Razão Social do cliente"},
            {"name": "numero_proposta", "description": "Número da proposta comercial"},
            {"name": "vendedor", "description": "Nome do consultor/vendedor responsável"},
            {"name": "equipe_venda", "description": "Nome da equipe de venda"},
            {"name": "empresa", "description": "Nome da empresa emissora"},
            {"name": "valor_venda", "description": "Valor total de venda avulsa / equipamentos"},
            {"name": "valor_mensal", "description": "Valor mensal de recorrência / locação"},
            {"name": "valor_total", "description": "Resumo financeiro completo da proposta"},
            {"name": "forma_pagamento", "description": "Condição / forma de pagamento"},
            {"name": "observacoes", "description": "Observações complementares da proposta"},
        ],
    },
    {
        "key": "express_sale.customer_onboarding",
        "label": "Envio de Ficha Cadastral do Cliente (Venda Express)",
        "module": "vendas_express",
        "variables": [
            {"name": "cliente", "description": "Nome ou Razão Social do cliente"},
            {"name": "numero_proposta", "description": "Número da proposta comercial"},
            {"name": "vendedor", "description": "Nome do consultor/vendedor"},
            {"name": "equipe_venda", "description": "Nome da equipe de venda responsável"},
            {"name": "empresa", "description": "Nome da equipe de venda / empresa"},
            {"name": "valor_total", "description": "Valor total da proposta"},
            {"name": "link_ficha_cadastral", "description": "Link externo público para preenchimento da Ficha Cadastral"},
        ],
    },
    {
        "key": "express_sale.onboarding_submitted_analyst",
        "label": "Ficha Cadastral Preenchida — Aviso ao Analista de Cadastro (Venda Express)",
        "module": "vendas_express",
        "variables": [
            {"name": "numero_proposta", "description": "Número da proposta comercial"},
            {"name": "cliente", "description": "Nome ou Razão Social do cliente"},
            {"name": "documento", "description": "CPF ou CNPJ do cliente"},
            {"name": "vendedor", "description": "Nome do consultor/vendedor responsável"},
            {"name": "empresa", "description": "Nome da empresa da proposta"},
            {"name": "qtd_anexos", "description": "Quantidade de documentos anexados pelo cliente"},
            {"name": "lista_anexos_html", "description": "Lista HTML dos documentos anexados"},
            {"name": "link_analise_clientes", "description": "Link direto para a tela de Análise de Cliente"},
            {"name": "link_oportunidade", "description": "Link direto para a Venda Express no Cerberus"},
        ],
    },
    {
        "key": "express_sale.onboarding_rejected_vendedor",
        "label": "Ficha Cadastral Recusada — Aviso ao Vendedor (Venda Express)",
        "module": "vendas_express",
        "variables": [
            {"name": "numero_proposta", "description": "Número da proposta comercial"},
            {"name": "cliente", "description": "Nome ou Razão Social do cliente"},
            {"name": "vendedor", "description": "Nome do consultor/vendedor responsável"},
            {"name": "analista", "description": "Nome do analista de cadastro que avaliou"},
            {"name": "motivo_recusa", "description": "Motivo/pendência informado na recusa"},
            {"name": "link_ficha_cadastral", "description": "Link externo público liberado para ajuste do cliente"},
            {"name": "link_oportunidade", "description": "Link direto para a Venda Express no Cerberus"},
        ],
    },
]


# Retry settings
MAX_RETRIES = 5
RETRY_INTERVAL_SECONDS = 120  # 2 minutes


# --- Encryption ---

def _get_fernet() -> Fernet:
    key = settings.EMAIL_ENCRYPTION_KEY
    if not key:
        raise ValueError("EMAIL_ENCRYPTION_KEY not configured. Cannot encrypt/decrypt SMTP passwords.")
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_password(password: str) -> str:
    f = _get_fernet()
    return f.encrypt(password.encode()).decode()


def decrypt_password(encrypted: str) -> str:
    f = _get_fernet()
    return f.decrypt(encrypted.encode()).decode()


# --- SMTP Config ---

def get_active_config(db: Session, tenant_id: str) -> Optional[EmailConfig]:
    """Returns the default (or oldest) active EmailConfig for the tenant."""
    return (
        db.query(EmailConfig)
        .filter(
            EmailConfig.tenant_id == tenant_id,
            EmailConfig.is_active == True,
        )
        .order_by(EmailConfig.is_default.desc(), EmailConfig.created_at.asc())
        .first()
    )


def resolve_config_for_trigger(
    db: Session,
    tenant_id: str,
    trigger: Optional[EmailTrigger],
) -> Optional[EmailConfig]:
    """
    Returns the active EmailConfig explicitly bound to `trigger.email_config_id` (when set and active),
    falling back to the tenant's default active EmailConfig.
    """
    if trigger and getattr(trigger, "email_config_id", None):
        selected = (
            db.query(EmailConfig)
            .filter(
                EmailConfig.id == trigger.email_config_id,
                EmailConfig.tenant_id == tenant_id,
                EmailConfig.is_active == True,
            )
            .first()
        )
        if selected:
            return selected
        logger.warning(
            f"[Messaging] Configured email_config_id={trigger.email_config_id} on trigger={trigger.id} "
            f"is inactive or missing; falling back to default active EmailConfig."
        )
    return get_active_config(db, tenant_id)


# --- Template Rendering ---

def render_template(template: str, context: Dict[str, Any]) -> str:
    """Replace {{variable}} placeholders in template with context values."""
    result = template
    for key, value in context.items():
        result = result.replace("{{" + key + "}}", str(value) if value is not None else "")
    return result


# --- Email Sending (Sync, used inside background task) ---

def _send_smtp_email(
    config: EmailConfig,
    recipient_email: str,
    subject: str,
    body_html: str,
    attachments: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Send a single email via SMTP with full RFC 5322 headers (Date, Message-ID), optional attachments, and returns the Message-ID."""
    import re
    from email.header import Header
    from email.mime.application import MIMEApplication
    from email.utils import formataddr, formatdate, make_msgid

    password = decrypt_password(config.smtp_password_encrypted)
    sender_domain = (config.sender_email.split("@")[-1] if "@" in (config.sender_email or "") else "cerberus.local").strip()
    generated_msg_id = make_msgid(domain=sender_domain)

    alt_part = MIMEMultipart("alternative")
    plain_text = re.sub(r"<[^>]+>", "", body_html or "").strip()
    text_part = MIMEText(plain_text or subject, "plain", "utf-8")
    html_part = MIMEText(body_html, "html", "utf-8")
    alt_part.attach(text_part)
    alt_part.attach(html_part)

    if attachments:
        msg = MIMEMultipart("mixed")
        msg.attach(alt_part)
        for att in attachments:
            raw_bytes = att.get("content")
            if not raw_bytes:
                continue
            fname = str(att.get("filename") or "Proposta_Comercial.pdf")
            subtype = str(att.get("subtype") or "pdf")
            part = MIMEApplication(raw_bytes, _subtype=subtype)
            part.add_header("Content-Disposition", "attachment", filename=("utf-8", "", fname))
            msg.attach(part)
    else:
        msg = alt_part

    msg["From"] = formataddr((str(Header(config.sender_name or "Cerberus", "utf-8")), config.sender_email))
    msg["To"] = recipient_email
    msg["Reply-To"] = config.sender_email
    msg["Subject"] = Header(subject, "utf-8")
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = generated_msg_id

    if config.smtp_use_ssl:
        server = smtplib.SMTP_SSL(config.smtp_host, config.smtp_port, timeout=30)
    else:
        server = smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=30)

    try:
        server.ehlo()
        if config.smtp_use_tls and not config.smtp_use_ssl:
            server.starttls()
            server.ehlo()
        server.login(config.smtp_user, password)
        refused = server.sendmail(config.sender_email, [recipient_email], msg.as_string())
        if refused and recipient_email in refused:
            raise ValueError(f"Destinatário recusado pelo servidor SMTP: {refused[recipient_email]}")
        return generated_msg_id
    finally:
        server.quit()


# --- Retry Logic (Background Task) ---

async def _send_with_retry(
    log_id: str,
    config_id: str,
    recipient_email: str,
    subject: str,
    body_html: str,
    db_url: str,
    attachments: Optional[List[Dict[str, Any]]] = None,
) -> None:
    """Background task: tries sending up to MAX_RETRIES times with RETRY_INTERVAL_SECONDS delay."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(db_url)
    SessionLocal = sessionmaker(bind=engine)

    for attempt in range(1, MAX_RETRIES + 1):
        db = SessionLocal()
        try:
            email_log = db.query(EmailLog).filter(EmailLog.id == log_id).first()
            config = db.query(EmailConfig).filter(EmailConfig.id == config_id).first()

            if not email_log or not config:
                logger.error(f"[Messaging] Log or config not found: log={log_id}, config={config_id}")
                return

            # Update retry count and status
            email_log.retry_count = attempt
            if attempt > 1:
                email_log.status = EmailStatusEnum.RETRYING

            try:
                msg_id = _send_smtp_email(config, recipient_email, subject, body_html, attachments=attachments)

                # Success
                email_log.status = EmailStatusEnum.SENT
                email_log.sent_at = datetime.now(timezone.utc)
                email_log.smtp_message_id = msg_id
                email_log.error_message = None
                email_log.next_retry_at = None
                db.commit()
                logger.info(f"[Messaging] Email sent successfully: log={log_id}, attempt={attempt}")
                return

            except Exception as e:
                error_msg = str(e)[:500]
                email_log.error_message = f"Tentativa {attempt}/{MAX_RETRIES}: {error_msg}"
                logger.warning(f"[Messaging] Send failed (attempt {attempt}/{MAX_RETRIES}): {error_msg}")

                if attempt < MAX_RETRIES:
                    email_log.next_retry_at = datetime.now(timezone.utc) + timedelta(seconds=RETRY_INTERVAL_SECONDS)
                    email_log.status = EmailStatusEnum.RETRYING
                    db.commit()
                else:
                    # All retries exhausted
                    email_log.status = EmailStatusEnum.FAILED
                    email_log.next_retry_at = None
                    db.commit()
                    logger.error(f"[Messaging] All retries exhausted for log={log_id}. Marked as FAILED.")
                    return

        finally:
            db.close()

        # Wait before next retry
        if attempt < MAX_RETRIES:
            await asyncio.sleep(RETRY_INTERVAL_SECONDS)

    engine.dispose()


# --- Dispatch Email ---

def create_and_dispatch_email(
    db: Session,
    config: EmailConfig,
    trigger: Optional[EmailTrigger],
    action_key: str,
    source_module: str,
    source_entity_id: Optional[str],
    user: User,
    recipient_email: str,
    subject: str,
    body_html: str,
    background_tasks,
) -> EmailLog:
    """Create email log entry and dispatch background send with retry."""
    email_log = EmailLog(
        tenant_id=config.tenant_id,
        trigger_id=trigger.id if trigger else None,
        email_config_id=config.id,
        sender_email=config.sender_email,
        action_key=action_key,
        source_module=source_module,
        source_entity_id=source_entity_id,
        requested_by_user_id=user.id,
        requested_by_user_name=user.name,
        recipient_email=recipient_email,
        subject=subject,
        body_preview=body_html[:500] if body_html else None,
        status=EmailStatusEnum.PENDING,
        retry_count=0,
        max_retries=MAX_RETRIES,
    )
    db.add(email_log)
    db.commit()
    db.refresh(email_log)

    # Schedule background send with retry
    background_tasks.add_task(
        _send_with_retry,
        log_id=email_log.id,
        config_id=config.id,
        recipient_email=recipient_email,
        subject=subject,
        body_html=body_html,
        db_url=str(settings.DATABASE_URL),
    )

    return email_log


# --- Resolve Recipients ---

def resolve_recipients(
    db: Session,
    trigger: EmailTrigger,
    tenant_id: str,
) -> List[str]:
    """Resolve recipient emails based on trigger configuration."""
    if trigger.recipients_type == RecipientsTypeEnum.FIXED:
        return trigger.recipients_fixed or []

    elif trigger.recipients_type == RecipientsTypeEnum.ROLE_BASED:
        roles = trigger.recipients_roles or []
        role_enums = []
        for role_str in roles:
            try:
                role_enums.append(UserRoleEnum(role_str))
            except ValueError:
                continue

        if not role_enums:
            return []

        users = db.query(User).join(UserRole).filter(
            User.tenant_id == tenant_id,
            User.is_active == True,
            UserRole.role.in_(role_enums),
        ).all()

        return list(set(u.email for u in users))

    # DYNAMIC: handled by the calling module (context-dependent)
    return []


# --- Send Test Email ---

def send_test_email_sync(
    config: EmailConfig,
    recipient_email: str,
    subject: str = "Cerberus - E-mail de Teste",
    body: str = "Este é um e-mail de teste enviado pelo Cerberus para validar a configuração SMTP.",
) -> dict:
    """Send a test email synchronously. Returns status dict."""
    try:
        body_html = f"""
        <div style="font-family: Arial, sans-serif; padding: 20px; max-width: 600px;">
            <h2 style="color: #2563eb;">✅ Cerberus - Teste de E-mail</h2>
            <p>{body}</p>
            <p style="font-size: 13px; color: #374151; margin-top: 12px;">
                <strong>Remetente testado:</strong> {config.sender_name} &lt;{config.sender_email}&gt; ({config.smtp_host}:{config.smtp_port})
            </p>
            <hr style="border: 1px solid #e5e7eb; margin: 20px 0;" />
            <p style="font-size: 12px; color: #6b7280;">
                Este e-mail foi enviado automaticamente pelo sistema Cerberus para verificar a configuração SMTP.
            </p>
        </div>
        """
        _send_smtp_email(config, recipient_email, subject, body_html)
        return {
            "success": True,
            "message": f"E-mail de teste enviado com sucesso a partir de {config.sender_email}!",
        }
    except Exception as e:
        return {"success": False, "message": f"Falha no envio ({config.sender_email}): {str(e)}"}


DEFAULT_PROPOSAL_EMAIL_SUBJECT = "Proposta Comercial Nº {{numero_proposta}} — {{equipe_venda}} ({{cliente}})"
DEFAULT_PROPOSAL_EMAIL_BODY = """<div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 640px; margin: 0 auto; background: #ffffff; border: 1px solid #dce1f0; border-radius: 10px; overflow: hidden;">
    <div style="background: #1e293b; color: #ffffff; padding: 20px 28px;">
        <h2 style="margin: 0; font-size: 20px;">PROPOSTA COMERCIAL Nº {{numero_proposta}}</h2>
        <p style="margin: 4px 0 0; font-size: 13px; opacity: 0.9;">{{equipe_venda}} · {{empresa}}</p>
    </div>
    <div style="padding: 24px 28px; color: #1f2433; font-size: 14px; line-height: 1.6;">
        <p>Olá, <strong>{{cliente}}</strong>!</p>
        <p>Segue em anexo (<strong>PDF</strong>) a sua <strong>Proposta Comercial Nº {{numero_proposta}}</strong> elaborada pelo consultor <strong>{{vendedor}}</strong>.</p>
        <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px 18px; margin: 18px 0;">
            <p style="margin: 4px 0;"><strong>Resumo Comercial:</strong> {{valor_total}}</p>
            <p style="margin: 4px 0;"><strong>Forma de Pagamento:</strong> {{forma_pagamento}}</p>
            <p style="margin: 4px 0;"><strong>Consultor Responsável:</strong> {{vendedor}}</p>
        </div>
        <p>{{observacoes}}</p>
        <p style="margin-top: 18px;">Permanecemos à disposição para esclarecer qualquer dúvida e dar sequência à sua aprovação.</p>
    </div>
    <div style="background: #f2f4fa; padding: 14px 28px; font-size: 12px; color: #6b7186; text-align: center; border-top: 1px solid #dce1f0;">
        {{empresa}} · Equipe {{equipe_venda}}
    </div>
</div>"""

DEFAULT_ONBOARDING_EMAIL_SUBJECT = "Ficha de Cadastro de Cliente — Proposta {{numero_proposta}} ({{equipe_venda}})"
DEFAULT_ONBOARDING_EMAIL_BODY = """<div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 640px; margin: 0 auto; background: #ffffff; border: 1px solid #dce1f0; border-radius: 10px; overflow: hidden;">
    <div style="background: #283270; color: #ffffff; padding: 20px 28px;">
        <h2 style="margin: 0; font-size: 20px;">FICHA DE CADASTRO DE CLIENTE</h2>
        <p style="margin: 4px 0 0; font-size: 13px; opacity: 0.9;">{{equipe_venda}} · Proposta Comercial Nº {{numero_proposta}}</p>
    </div>
    <div style="padding: 24px 28px; color: #1f2433; font-size: 14px; line-height: 1.6;">
        <p>Olá, <strong>{{cliente}}</strong>!</p>
        <p>Sua proposta comercial <strong>{{numero_proposta}}</strong> com a <strong>{{equipe_venda}}</strong> foi confirmada junto ao consultor <strong>{{vendedor}}</strong>!</p>
        <p>Para concluirmos a formalização do seu contrato, clique no botão abaixo para preencher/validar sua <strong>Ficha Cadastral</strong> e anexar os documentos solicitados:</p>
        <div style="margin: 26px 0; text-align: center;">
            <a href="{{link_ficha_cadastral}}" target="_blank" style="background: #283270; color: #ffffff; text-decoration: none; padding: 14px 28px; border-radius: 8px; font-weight: bold; font-size: 15px; display: inline-block;">
                Acessar Ficha de Cadastro de Cliente
            </a>
        </div>
        <p style="font-size: 12px; color: #64748b;">
            Ou copie e cole este link no seu navegador:<br/>
            <a href="{{link_ficha_cadastral}}" style="color: #283270; word-break: break-all;">{{link_ficha_cadastral}}</a>
        </p>
    </div>
    <div style="background: #f2f4fa; padding: 14px 28px; font-size: 12px; color: #6b7186; text-align: center; border-top: 1px solid #dce1f0;">
        {{equipe_venda}} · Consultor responsável: {{vendedor}}
    </div>
</div>"""

DEFAULT_ANALYST_SUBMITTED_SUBJECT = "[Análise Documental] Ficha Cadastral Preenchida — {{numero_proposta}} ({{cliente}})"
DEFAULT_ANALYST_SUBMITTED_BODY = """<div style="font-family: Arial, sans-serif; color: #0f172a; max-width: 640px; margin: 0 auto; border: 1px solid #e2e8f0; border-radius: 12px; overflow: hidden;">
  <div style="background: #0f766e; color: #ffffff; padding: 20px 24px;">
    <h2 style="margin: 0; font-size: 18px;">Nova Ficha Cadastral Aguardando Análise</h2>
    <p style="margin: 6px 0 0; font-size: 13px; opacity: 0.9;">{{empresa}} • Proposta {{numero_proposta}}</p>
  </div>
  <div style="padding: 24px; background: #ffffff; font-size: 14px; line-height: 1.6;">
    <p>Olá, <strong>Analista de Cadastro</strong>,</p>
    <p>O cliente concluiu o preenchimento da Ficha Cadastral externa e anexou a documentação para conferência:</p>
    <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px 16px; margin: 16px 0;">
      <p style="margin: 4px 0;"><strong>Proposta Comercial:</strong> {{numero_proposta}}</p>
      <p style="margin: 4px 0;"><strong>Cliente:</strong> {{cliente}}</p>
      <p style="margin: 4px 0;"><strong>CPF / CNPJ:</strong> {{documento}}</p>
      <p style="margin: 4px 0;"><strong>Representante / Vendedor:</strong> {{vendedor}}</p>
      <p style="margin: 4px 0;"><strong>Documentos Anexados ({{qtd_anexos}}):</strong></p>
      <ul style="margin: 6px 0 0 18px; padding: 0; font-size: 13px; color: #334155;">
        {{lista_anexos_html}}
      </ul>
    </div>
    <div style="margin: 24px 0; text-align: center;">
      <a href="{{link_analise_clientes}}" style="display: inline-block; background: #0f766e; color: #ffffff; text-decoration: none; font-weight: bold; padding: 12px 22px; border-radius: 8px; margin-right: 8px;">
        Abrir Tela de Análise de Cliente
      </a>
      <a href="{{link_oportunidade}}" style="display: inline-block; background: #f1f5f9; color: #0f172a; text-decoration: none; font-weight: bold; padding: 12px 18px; border-radius: 8px; border: 1px solid #cbd5e1;">
        Ver Oportunidade
      </a>
    </div>
  </div>
</div>"""

DEFAULT_REJECTED_VENDEDOR_SUBJECT = "[Pendência Cadastral] Ficha Recusada — Proposta {{numero_proposta}} ({{cliente}})"
DEFAULT_REJECTED_VENDEDOR_BODY = """<div style="font-family: Arial, sans-serif; color: #0f172a; max-width: 620px; margin: 0 auto; border: 1px solid #fecdd3; border-radius: 12px; overflow: hidden;">
  <div style="background: #be123c; color: #ffffff; padding: 18px 24px;">
    <h2 style="margin: 0; font-size: 18px;">Ficha Cadastral Recusada na Análise Documental</h2>
    <p style="margin: 6px 0 0; font-size: 13px; opacity: 0.9;">Proposta {{numero_proposta}} • Cliente: {{cliente}}</p>
  </div>
  <div style="padding: 24px; background: #ffffff; font-size: 14px; line-height: 1.6;">
    <p>Olá, <strong>{{vendedor}}</strong>,</p>
    <p>A equipe de Análise de Cadastro conferiu os dados/documentos enviados na proposta <strong>{{numero_proposta}}</strong> e registrou a seguinte pendência:</p>
    <div style="background: #fff1f2; border-left: 4px solid #e11d48; padding: 12px 16px; border-radius: 6px; margin: 16px 0;">
      <p style="margin: 0 0 6px; font-size: 12px; color: #881337; text-transform: uppercase; font-weight: bold;">
        Analista: {{analista}}
      </p>
      <p style="margin: 0; color: #9f1239; font-weight: 600;">{{motivo_recusa}}</p>
    </div>
    <p style="font-size: 13px; color: #475569;">
      O link externo da Ficha Cadastral permanece liberado para que o cliente ajuste os dados ou anexe o documento pendente:
      <br/><a href="{{link_ficha_cadastral}}" style="color: #0284c7; word-break: break-all;">{{link_ficha_cadastral}}</a>
    </p>
    <div style="margin: 22px 0; text-align: center;">
      <a href="{{link_oportunidade}}" style="display: inline-block; background: #0f172a; color: #ffffff; text-decoration: none; font-weight: bold; padding: 11px 20px; border-radius: 8px;">
        Abrir Venda Express no Cerberus
      </a>
    </div>
  </div>
</div>"""


def ensure_default_onboarding_trigger(db: Session, tenant_id: str) -> EmailTrigger:
    """
    Garante que existam os triggers padrão do fluxo de Venda Express / Ficha Cadastral no tenant,
    permitindo selecionar qual conta de e-mail SMTP será utilizada em cada etapa.
    Retorna o trigger principal 'express_sale.customer_onboarding'.
    """
    defaults = [
        (
            "express_sale.send_proposal",
            "Envio de Proposta Comercial ao Cliente (Venda Express)",
            DEFAULT_PROPOSAL_EMAIL_SUBJECT,
            DEFAULT_PROPOSAL_EMAIL_BODY,
        ),
        (
            "express_sale.customer_onboarding",
            "Envio de Ficha Cadastral do Cliente (Venda Express)",
            DEFAULT_ONBOARDING_EMAIL_SUBJECT,
            DEFAULT_ONBOARDING_EMAIL_BODY,
        ),
        (
            "express_sale.onboarding_submitted_analyst",
            "Ficha Cadastral Preenchida — Aviso ao Analista de Cadastro (Venda Express)",
            DEFAULT_ANALYST_SUBMITTED_SUBJECT,
            DEFAULT_ANALYST_SUBMITTED_BODY,
        ),
        (
            "express_sale.onboarding_rejected_vendedor",
            "Ficha Cadastral Recusada — Aviso ao Vendedor (Venda Express)",
            DEFAULT_REJECTED_VENDEDOR_SUBJECT,
            DEFAULT_REJECTED_VENDEDOR_BODY,
        ),
    ]

    existing_rows = (
        db.query(EmailTrigger)
        .filter(
            EmailTrigger.tenant_id == tenant_id,
            EmailTrigger.action_key.in_([d[0] for d in defaults]),
        )
        .all()
    )
    by_key = {row.action_key: row for row in existing_rows}

    created_any = False
    for key, label, subj, body in defaults:
        if key not in by_key:
            trig = EmailTrigger(
                tenant_id=tenant_id,
                action_key=key,
                action_label=label,
                is_active=True,
                subject_template=subj,
                body_template=body,
                recipients_type=RecipientsTypeEnum.DYNAMIC,
            )
            db.add(trig)
            by_key[key] = trig
            created_any = True

    if created_any:
        db.commit()
        for trig in by_key.values():
            db.refresh(trig)

    return by_key["express_sale.customer_onboarding"]


def send_customer_onboarding_email(
    db: Session,
    tenant_id: str,
    recipient_email: Optional[str],
    context: Dict[str, Any],
    source_entity_id: Optional[str],
    user: User,
    background_tasks,
) -> Dict[str, Any]:
    """
    Envia o e-mail com o link da Ficha Cadastral utilizando o Trigger 'express_sale.customer_onboarding'
    e a conta de e-mail SMTP vinculada ao Trigger (ou a conta padrão ativa da Mensageria).
    """
    trigger = ensure_default_onboarding_trigger(db, tenant_id)
    if not trigger.is_active:
        return {
            "dispatched": False,
            "error": "O Trigger 'Envio de Ficha Cadastral do Cliente' está desativado em Mensageria > Triggers de E-mail."
        }

    config = resolve_config_for_trigger(db, tenant_id, trigger)
    if not config:
        return {
            "dispatched": False,
            "error": "Configuração SMTP não encontrada ou inativa em Mensageria."
        }

    recipients: List[str] = []
    if recipient_email and recipient_email.strip():
        recipients.append(recipient_email.strip())

    # Se o trigger também tiver destinatários fixos ou por perfil configurados, adiciona sem duplicar
    extra_recipients = resolve_recipients(db, trigger, tenant_id)
    for extra in extra_recipients:
        if extra and extra.strip() and extra.strip().lower() not in {r.lower() for r in recipients}:
            recipients.append(extra.strip())

    if not recipients:
        return {
            "dispatched": False,
            "error": "Nenhum e-mail de destinatário informado."
        }

    subject = render_template(trigger.subject_template or DEFAULT_ONBOARDING_EMAIL_SUBJECT, context)
    body_html = render_template(trigger.body_template or DEFAULT_ONBOARDING_EMAIL_BODY, context)

    from email_validator import validate_email, EmailNotValidError

    log_ids = []
    errors = []
    for addr in recipients:
        email_log = EmailLog(
            tenant_id=config.tenant_id,
            trigger_id=trigger.id if trigger else None,
            email_config_id=config.id,
            sender_email=config.sender_email,
            action_key="express_sale.customer_onboarding",
            source_module="vendas_express",
            source_entity_id=source_entity_id,
            requested_by_user_id=user.id,
            requested_by_user_name=user.name,
            recipient_email=addr,
            subject=subject,
            body_preview=body_html[:500] if body_html else None,
            status=EmailStatusEnum.PENDING,
            retry_count=1,
            max_retries=MAX_RETRIES,
        )
        db.add(email_log)
        db.commit()
        db.refresh(email_log)
        log_ids.append(email_log.id)

        # 1. Synchronous syntax + DNS MX deliverability check (catches typos like @gmal.com or dead domains immediately)
        try:
            validated = validate_email(addr, check_deliverability=True)
            addr_normalized = validated.normalized
        except EmailNotValidError as dns_err:
            human_dns_err = f"Domínio ou endereço de e-mail inválido ({addr}): {str(dns_err)}"
            errors.append(human_dns_err)
            email_log.status = EmailStatusEnum.FAILED
            email_log.error_message = human_dns_err
            db.commit()
            continue

        # 2. Immediate SMTP dispatch
        try:
            msg_id = _send_smtp_email(config, addr_normalized, subject, body_html)
            email_log.status = EmailStatusEnum.SENT
            email_log.sent_at = datetime.now(timezone.utc)
            email_log.smtp_message_id = msg_id
            email_log.error_message = None
            db.commit()
        except smtplib.SMTPRecipientsRefused as ref_err:
            err_str = f"Servidor recusou o destinatário '{addr_normalized}': {str(ref_err)[:220]}"
            errors.append(err_str)
            email_log.status = EmailStatusEnum.FAILED
            email_log.error_message = err_str
            db.commit()
        except Exception as exc:
            err_str = str(exc)[:300]
            errors.append(f"{addr_normalized}: {err_str}")
            email_log.status = EmailStatusEnum.RETRYING
            email_log.error_message = f"Tentativa 1/{MAX_RETRIES}: {err_str}"
            db.commit()
            if background_tasks is not None:
                background_tasks.add_task(
                    _send_with_retry,
                    log_id=email_log.id,
                    config_id=config.id,
                    recipient_email=addr_normalized,
                    subject=subject,
                    body_html=body_html,
                    db_url=str(settings.DATABASE_URL),
                )

    if errors and len(errors) == len(recipients):
        return {
            "dispatched": False,
            "email_log_ids": log_ids,
            "primary_log_id": log_ids[0] if log_ids else None,
            "recipient_email": ", ".join(recipients),
            "sender_email": config.sender_email,
            "error": "; ".join(errors),
        }

    return {
        "dispatched": True,
        "email_log_ids": log_ids,
        "primary_log_id": log_ids[0] if log_ids else None,
        "recipient_email": ", ".join(recipients),
        "sender_email": config.sender_email,
        "partial_warning": "; ".join(errors) if errors else None,
    }


def send_direct_system_emails(
    db: Session,
    tenant_id: str,
    recipient_emails: List[str],
    subject: str,
    body_html: str,
    action_key: str,
    source_module: str = "vendas_express",
    source_entity_id: Optional[str] = None,
    actor_user_id: Optional[str] = None,
    actor_user_name: Optional[str] = "Sistema Cerberus",
    background_tasks: Any = None,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Sends direct transactional HTML emails (e.g. to Analista de Cadastro or Vendedor).
    Respects any matching EmailTrigger for `action_key` (including its `email_config_id` sender account,
    `is_active` toggle, custom templates when `context` is provided, and extra FIXED/ROLE_BASED recipients).
    """
    from email_validator import validate_email, EmailNotValidError

    if action_key.startswith("express_sale.onboarding_"):
        ensure_default_onboarding_trigger(db, tenant_id)

    trigger = (
        db.query(EmailTrigger)
        .filter(
            EmailTrigger.tenant_id == tenant_id,
            EmailTrigger.action_key == action_key,
        )
        .order_by(EmailTrigger.is_active.desc(), EmailTrigger.created_at.asc())
        .first()
    )
    if trigger and not trigger.is_active:
        return {"dispatched": False, "error": f"Trigger '{trigger.action_label}' está desativado."}

    config = resolve_config_for_trigger(db, tenant_id, trigger)
    if not config:
        return {"dispatched": False, "error": "Nenhuma configuração SMTP ativa no tenant."}

    final_subject = subject
    final_body_html = body_html
    if trigger and context:
        if trigger.subject_template:
            final_subject = render_template(trigger.subject_template, context)
        if trigger.body_template:
            final_body_html = render_template(trigger.body_template, context)

    clean_recipients = []
    seen = set()
    for raw_addr in (recipient_emails or []):
        addr = (raw_addr or "").strip()
        if addr and addr.lower() not in seen:
            seen.add(addr.lower())
            clean_recipients.append(addr)

    if trigger:
        for extra in resolve_recipients(db, trigger, tenant_id):
            addr = (extra or "").strip()
            if addr and addr.lower() not in seen:
                seen.add(addr.lower())
                clean_recipients.append(addr)

    if not clean_recipients:
        return {"dispatched": False, "error": "Nenhum destinatário de e-mail informado."}

    fallback_user_id = actor_user_id
    if not fallback_user_id:
        first_u = db.query(User.id).filter(User.tenant_id == tenant_id).first()
        fallback_user_id = str(first_u[0]) if first_u else None
    if not fallback_user_id:
        return {"dispatched": False, "error": "Usuário de auditoria não encontrado no tenant."}

    log_ids = []
    errors = []
    for addr in clean_recipients:
        email_log = EmailLog(
            tenant_id=tenant_id,
            trigger_id=trigger.id if trigger else None,
            email_config_id=config.id,
            sender_email=config.sender_email,
            action_key=action_key,
            source_module=source_module,
            source_entity_id=source_entity_id,
            requested_by_user_id=fallback_user_id,
            requested_by_user_name=actor_user_name or "Sistema Cerberus",
            recipient_email=addr,
            subject=final_subject,
            body_preview=final_body_html[:500] if final_body_html else None,
            status=EmailStatusEnum.PENDING,
            retry_count=1,
            max_retries=MAX_RETRIES,
        )
        db.add(email_log)
        db.commit()
        db.refresh(email_log)
        log_ids.append(email_log.id)

        try:
            validated = validate_email(addr, check_deliverability=False)
            addr_normalized = validated.normalized
        except EmailNotValidError as val_err:
            err_msg = f"E-mail inválido ({addr}): {str(val_err)}"
            errors.append(err_msg)
            email_log.status = EmailStatusEnum.FAILED
            email_log.error_message = err_msg
            db.commit()
            continue

        try:
            msg_id = _send_smtp_email(config, addr_normalized, final_subject, final_body_html)
            email_log.status = EmailStatusEnum.SENT
            email_log.sent_at = datetime.now(timezone.utc)
            email_log.smtp_message_id = msg_id
            email_log.error_message = None
            db.commit()
        except Exception as exc:
            err_str = str(exc)[:300]
            errors.append(f"{addr_normalized}: {err_str}")
            email_log.status = EmailStatusEnum.RETRYING if background_tasks is not None else EmailStatusEnum.FAILED
            email_log.error_message = f"Tentativa 1/{MAX_RETRIES}: {err_str}"
            db.commit()
            if background_tasks is not None:
                background_tasks.add_task(
                    _send_with_retry,
                    log_id=email_log.id,
                    config_id=config.id,
                    recipient_email=addr_normalized,
                    subject=final_subject,
                    body_html=final_body_html,
                    db_url=str(settings.DATABASE_URL),
                )

    return {
        "dispatched": len(errors) < len(clean_recipients),
        "email_log_ids": log_ids,
        "recipient_email": ", ".join(clean_recipients),
        "sender_email": config.sender_email,
        "errors": errors,
    }


def send_commercial_proposal_email(
    db: Session,
    tenant_id: str,
    recipient_email: Optional[str],
    context: Dict[str, Any],
    pdf_bytes: bytes,
    pdf_filename: str,
    source_entity_id: Optional[str],
    user: User,
    background_tasks: Any = None,
    tracking_origin: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Envia a Proposta Comercial em PDF como anexo utilizando o Trigger 'express_sale.send_proposal'
    e a conta SMTP selecionada no Trigger (ou a conta padrão ativa do tenant).
    """
    ensure_default_onboarding_trigger(db, tenant_id)
    trigger = (
        db.query(EmailTrigger)
        .filter(
            EmailTrigger.tenant_id == tenant_id,
            EmailTrigger.action_key == "express_sale.send_proposal",
        )
        .order_by(EmailTrigger.is_active.desc(), EmailTrigger.created_at.asc())
        .first()
    )
    if trigger and not trigger.is_active:
        return {
            "dispatched": False,
            "error": "O Trigger 'Envio de Proposta Comercial ao Cliente' está desativado em Mensageria > Triggers de E-mail.",
        }

    config = resolve_config_for_trigger(db, tenant_id, trigger)
    if not config:
        return {
            "dispatched": False,
            "error": "Configuração SMTP não encontrada ou inativa em Mensageria.",
        }

    recipients: List[str] = []
    if recipient_email and recipient_email.strip():
        recipients.append(recipient_email.strip())

    if trigger:
        for extra in resolve_recipients(db, trigger, tenant_id):
            if extra and extra.strip() and extra.strip().lower() not in {r.lower() for r in recipients}:
                recipients.append(extra.strip())

    if not recipients:
        return {"dispatched": False, "error": "Nenhum e-mail de destinatário informado."}

    subject = render_template(
        (trigger.subject_template if trigger else None) or DEFAULT_PROPOSAL_EMAIL_SUBJECT,
        context,
    )
    body_html = render_template(
        (trigger.body_template if trigger else None) or DEFAULT_PROPOSAL_EMAIL_BODY,
        context,
    )
    attachments = [{"filename": pdf_filename, "content": pdf_bytes, "subtype": "pdf"}]

    from email_validator import validate_email, EmailNotValidError

    log_ids = []
    errors = []
    for addr in recipients:
        email_log = EmailLog(
            tenant_id=config.tenant_id,
            trigger_id=trigger.id if trigger else None,
            email_config_id=config.id,
            sender_email=config.sender_email,
            action_key="express_sale.send_proposal",
            source_module="vendas_express",
            source_entity_id=source_entity_id,
            requested_by_user_id=user.id,
            requested_by_user_name=user.name,
            recipient_email=addr,
            subject=subject,
            body_preview=f"[Anexo: {pdf_filename}] " + (body_html[:440] if body_html else ""),
            status=EmailStatusEnum.PENDING,
            retry_count=1,
            max_retries=MAX_RETRIES,
        )
        db.add(email_log)
        db.commit()
        db.refresh(email_log)
        log_ids.append(email_log.id)

        try:
            validated = validate_email(addr, check_deliverability=True)
            addr_normalized = validated.normalized
        except EmailNotValidError as dns_err:
            human_dns_err = f"Domínio ou endereço de e-mail inválido ({addr}): {str(dns_err)}"
            errors.append(human_dns_err)
            email_log.status = EmailStatusEnum.FAILED
            email_log.error_message = human_dns_err
            db.commit()
            continue

        try:
            import os as _os
            base_pub = (
                (_os.getenv("PUBLIC_FRONTEND_URL") or "").strip().rstrip("/")
                or (tracking_origin or "").strip().rstrip("/")
            )
            html_to_send = body_html
            if base_pub and not base_pub.startswith("http://localhost") and not base_pub.startswith("http://127.0.0.1"):
                pixel_tag = (
                    f'<img src="{base_pub}/api/sales-budgets/public/email-open/{email_log.id}.gif" '
                    f'width="1" height="1" alt="" style="display:block;width:1px;height:1px;border:0;opacity:0;" />'
                )
                html_to_send = f"{body_html}\n{pixel_tag}"
            elif base_pub:
                pixel_tag = (
                    f'<img src="{base_pub}/api/sales-budgets/public/email-open/{email_log.id}.gif" '
                    f'width="1" height="1" alt="" style="display:block;width:1px;height:1px;border:0;opacity:0;" />'
                )
                html_to_send = f"{body_html}\n{pixel_tag}"

            msg_id = _send_smtp_email(config, addr_normalized, subject, html_to_send, attachments=attachments)
            email_log.status = EmailStatusEnum.SENT
            email_log.sent_at = datetime.now(timezone.utc)
            email_log.smtp_message_id = msg_id
            email_log.error_message = None
            db.commit()
        except smtplib.SMTPRecipientsRefused as ref_err:
            err_str = f"Servidor recusou o destinatário '{addr_normalized}': {str(ref_err)[:220]}"
            errors.append(err_str)
            email_log.status = EmailStatusEnum.FAILED
            email_log.error_message = err_str
            db.commit()
        except Exception as exc:
            err_str = str(exc)[:300]
            errors.append(f"{addr_normalized}: {err_str}")
            email_log.status = EmailStatusEnum.RETRYING if background_tasks is not None else EmailStatusEnum.FAILED
            email_log.error_message = f"Tentativa 1/{MAX_RETRIES}: {err_str}"
            db.commit()
            if background_tasks is not None:
                background_tasks.add_task(
                    _send_with_retry,
                    log_id=email_log.id,
                    config_id=config.id,
                    recipient_email=addr_normalized,
                    subject=subject,
                    body_html=body_html,
                    db_url=str(settings.DATABASE_URL),
                    attachments=attachments,
                )

    if errors and len(errors) == len(recipients):
        return {
            "dispatched": False,
            "email_log_ids": log_ids,
            "primary_log_id": log_ids[0] if log_ids else None,
            "recipient_email": ", ".join(recipients),
            "sender_email": config.sender_email,
            "error": "; ".join(errors),
        }

    return {
        "dispatched": True,
        "email_log_ids": log_ids,
        "primary_log_id": log_ids[0] if log_ids else None,
        "recipient_email": ", ".join(recipients),
        "sender_email": config.sender_email,
        "partial_warning": "; ".join(errors) if errors else None,
    }
