import os
import re
import uuid
import secrets
import logging
import mimetypes
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy import func

from src.modules.sales_budgets.models import SalesBudget, SalesBudgetHistory, CustomerOnboardingLink
from src.modules.customers.models import Customer
from src.modules.catalog.models import State, City
from src.modules.companies.models import Company
from src.modules.users.models import User

logger = logging.getLogger(__name__)


def _clean_digits(val: Optional[str]) -> str:
    if not val:
        return ""
    return re.sub(r"\D", "", str(val))


def _resolve_vendedor_name(budget: SalesBudget) -> str:
    if budget.vendedor and getattr(budget.vendedor, "name", None):
        return budget.vendedor.name
    if budget.responsaveis:
        for r in budget.responsaveis:
            if r.user and getattr(r.user, "name", None):
                return r.user.name
    return "Consultor Comercial"


def build_customer_prefill_data(db: Session, budget: SalesBudget, customer: Optional[Customer] = None) -> Dict[str, Any]:
    """
    Monta os dados iniciais para pré-preenchimento da Ficha de Cadastro de Cliente.
    - Regra 1: Se o cliente já possui cadastro, retorna todos os dados conhecidos (tabela customers + ficha_cadastral_data anterior).
    - Regra 2: Se não possui cadastro, retorna número da proposta, vendedor e nome provisório informado na Venda Express.
    """
    vendedor_nome = _resolve_vendedor_name(budget)
    proposta_num = budget.numero_orcamento or ""

    base: Dict[str, Any] = {
        "tipo": "PJ",
        "proposta": proposta_num,
        "vendedor": vendedor_nome,
        "pf_nome": "",
        "pf_nome_social": "",
        "pf_cpf": "",
        "pf_doc_tipo": "",
        "pf_rg": "",
        "pf_nasc": "",
        "pf_nac": "Brasileira",
        "pf_ec": "",
        "pf_prof": "",
        "pf_tem_proc": False,
        "proc_nome": "",
        "proc_cpf": "",
        "proc_doc": "",
        "proc_email": "",
        "proc_cel": "",
        "proc_inst": "",
        "pj_razao": "",
        "pj_cnpj": "",
        "pj_fantasia": "",
        "pj_ie": "",
        "pj_im": "",
        "pj_abertura": "",
        "pj_cnae": "",
        "pj_ent": "Sociedade empresária (Ltda., S.A.) ou sociedade unipessoal",
        "pj_regime": "",
        "rep_nome": "",
        "rep_cpf": "",
        "rep_cargo": "",
        "rep_poderes": "Contrato social / estatuto",
        "rep_email": "",
        "rep_cel": "",
        "tem_sig2": False,
        "sig2_nome": "",
        "sig2_cpf": "",
        "sig2_cargo": "",
        "sig2_email": "",
        "sig2_cel": "",
        "end_cep": "",
        "end_log": "",
        "end_num": "",
        "end_comp": "",
        "end_bairro": "",
        "end_mun": "",
        "end_uf": "MT",
        "pf_cel": "",
        "pf_email": "",
        "pj_tel": "",
        "pj_fin": "",
        "pj_fin_nome": "",
        "pj_fin_tel": "",
        "email_fin": "",
        "email_not": "",
        "local_igual": True,
        "loc_cep": "",
        "loc_end": "",
        "loc_mun": "",
        "loc_uf": "MT",
        "loc_tipo": "Comercial",
        "loc_ref": "",
        "loc_resp": "",
        "loc_resp_nome": "",
        "loc_resp_cel": "",
        "loc_hor": "",
        "loc_net": "Fibra",
        "contatos": [
            {"nome": "", "celular": "", "vinculo": ""},
            {"nome": "", "celular": "", "vinculo": ""},
            {"nome": "", "celular": "", "vinculo": ""},
        ],
        "unidades": [],
        "documentos_marcados": {},
        "ciencia": {"a": False, "b": False, "c": False},
        "declaracoes": {"ver": False, "cont": False, "cred": False, "lgpd": False},
    }

    if customer:
        # Mescla ficha cadastral anterior se já existir
        if isinstance(customer.ficha_cadastral_data, dict):
            for k, v in customer.ficha_cadastral_data.items():
                if v is not None and k != "attachments":
                    base[k] = v

        doc_clean = _clean_digits(customer.cnpj)
        is_pf = len(doc_clean) == 11
        base["tipo"] = "PF" if is_pf else "PJ"
        base["proposta"] = proposta_num
        base["vendedor"] = vendedor_nome

        if is_pf:
            base["pf_nome"] = customer.razao_social or base.get("pf_nome") or ""
            base["pf_nome_social"] = customer.nome_fantasia or base.get("pf_nome_social") or ""
            base["pf_cpf"] = customer.cnpj or base.get("pf_cpf") or ""
            base["pf_cel"] = customer.telefone or base.get("pf_cel") or ""
            base["pf_email"] = customer.email or base.get("pf_email") or ""
        else:
            base["pj_razao"] = customer.razao_social or base.get("pj_razao") or ""
            base["pj_fantasia"] = customer.nome_fantasia or base.get("pj_fantasia") or ""
            base["pj_cnpj"] = customer.cnpj or base.get("pj_cnpj") or ""
            base["pj_tel"] = customer.telefone or base.get("pj_tel") or ""

        base["end_cep"] = customer.cep or base.get("end_cep") or ""
        base["end_log"] = customer.logradouro or base.get("end_log") or ""
        base["end_num"] = customer.numero or base.get("end_num") or ""
        base["end_comp"] = customer.complemento or base.get("end_comp") or ""
        base["end_bairro"] = customer.bairro or base.get("end_bairro") or ""
        base["end_mun"] = customer.city_nome or base.get("end_mun") or ""
        base["end_uf"] = customer.state_sigla or base.get("end_uf") or "MT"
        base["email_fin"] = customer.email or base.get("email_fin") or ""
        base["email_not"] = customer.email or base.get("email_not") or ""
    else:
        nome_avulso = (budget.cliente_nome_avulso or "").strip()
        if nome_avulso:
            base["pj_razao"] = nome_avulso
            base["pf_nome"] = nome_avulso

    return base


def _discover_live_quicktunnel_origin() -> Optional[str]:
    metrics_url = (os.getenv("TUNNEL_METRICS_URL") or "http://cerberus_tunnel:2000/quicktunnel").strip()
    if not metrics_url:
        return None
    try:
        import httpx
        with httpx.Client(timeout=0.8) as client:
            resp = client.get(metrics_url)
            if resp.status_code == 200:
                data = resp.json()
                hostname = (data.get("hostname") or "").strip().rstrip("/")
                if hostname:
                    return hostname if hostname.startswith("http") else f"https://{hostname}"
    except Exception:
        pass
    return None


ONBOARDING_TOKEN_TTL_DAYS = 30
PRIVATE_UPLOADS_ROOT = os.path.abspath("private_uploads")
LEGACY_UPLOADS_ROOT = os.path.abspath("uploads")


def _is_private_or_local_origin(origin: str) -> bool:
    val = (origin or "").strip().lower()
    if not val:
        return True
    return bool(
        re.match(
            r"^https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?(/|$)",
            val,
        )
    )


def _normalize_frontend_origin(frontend_origin: Optional[str] = None) -> str:
    # 1. PUBLIC_FRONTEND_URL explícito (ex: https://cerberus.warslab.com.br em produção no próprio servidor)
    #    Sempre tem prioridade absoluta sobre IPs internos da LAN ou localhost.
    forced_public = (os.getenv("PUBLIC_FRONTEND_URL") or "").strip().rstrip("/")
    if forced_public and "trycloudflare.com" not in forced_public:
        return forced_public

    # 2. Apenas em ambiente de desenvolvimento (sem PUBLIC_FRONTEND_URL fixo): descobre túnel local se ativo
    live_tunnel = _discover_live_quicktunnel_origin()
    if live_tunnel:
        return live_tunnel

    if forced_public:
        return forced_public

    env_front = (os.getenv("FRONTEND_URL") or "").strip().rstrip("/")
    raw_front = (frontend_origin or "").strip().rstrip("/")

    # Se o navegador estiver em IP privado/localhost mas FRONTEND_URL for um domínio externo público, prioriza FRONTEND_URL
    if _is_private_or_local_origin(raw_front) and env_front and not _is_private_or_local_origin(env_front):
        return env_front

    raw = (raw_front or env_front or "http://127.0.0.1:5173").rstrip("/")
    if raw.startswith("https://localhost:") or raw.startswith("https://127.0.0.1:"):
        raw = "http://" + raw[len("https://"):]
    if raw in ("http://localhost:5173", "https://localhost:5173"):
        raw = "http://127.0.0.1:5173"
    return raw


def _is_link_sealed(link: CustomerOnboardingLink) -> bool:
    """Links já preenchidos ou aprovados ficam lacrados para resguardar os dados pessoais (LGPD)."""
    return str(link.status or "") in ("PREENCHIDO_AGUARDANDO_APROVACAO", "APROVADO")


def _assert_public_link_usable(link: CustomerOnboardingLink, require_writable: bool = False) -> None:
    if require_writable and _is_link_sealed(link):
        raise HTTPException(
            status_code=403,
            detail="Esta Ficha Cadastral já foi enviada e encontra-se protegida/lacrada em análise cadastral.",
        )

    exp = getattr(link, "expires_at", None)
    if not _is_link_sealed(link) and exp is not None:
        now = datetime.now(timezone.utc)
        exp_aware = exp if exp.tzinfo else exp.replace(tzinfo=timezone.utc)
        if now > exp_aware:
            raise HTTPException(
                status_code=410,
                detail="Por segurança, o prazo deste link expirou. Solicite um novo envio ao seu consultor comercial.",
            )


def _mask_document_number(doc: Optional[str]) -> str:
    digits = re.sub(r"[^0-9A-Z]", "", str(doc or "").upper())
    if len(digits) == 11:
        return f"***.{digits[3:6]}.{digits[6:9]}-**"
    if len(digits) == 14:
        return f"{digits[:2]}.***.***/{digits[8:12]}-**"
    return ""


def _build_masked_customer_summary(
    link: CustomerOnboardingLink,
    budget: Optional[SalesBudget],
    customer: Optional[Customer],
) -> str:
    sub = link.submitted_data if isinstance(link.submitted_data, dict) else {}
    tipo = str(sub.get("tipo") or "").upper()
    if tipo == "PF":
        full_name = str(sub.get("pf_nome") or (customer.razao_social if customer else "") or "").strip()
        parts = full_name.split()
        masked_name = f"{parts[0]} {' '.join(p[0] + '.' for p in parts[1:])}".strip() if parts else "Titular"
        masked_doc = _mask_document_number(sub.get("pf_cpf") or (customer.cnpj if customer else ""))
        return f"{masked_name} ({masked_doc})" if masked_doc else masked_name

    name = (
        str(sub.get("pj_fantasia") or sub.get("pj_razao") or "").strip()
        or ((customer.nome_fantasia or customer.razao_social) if customer else "")
        or (budget.cliente_nome_avulso if budget else "")
        or "Cliente"
    )
    masked_doc = _mask_document_number(sub.get("pj_cnpj") or (customer.cnpj if customer else ""))
    return f"{name} ({masked_doc})" if masked_doc else name


def _sanitize_public_attachments(attachments: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Retorna apenas metadados inofensivos para a tela pública (sem caminhos de disco ou URLs diretas)."""
    safe: List[Dict[str, Any]] = []
    for att in (attachments or []):
        if not isinstance(att, dict):
            continue
        safe.append(
            {
                "id": att.get("id"),
                "doc_key": att.get("doc_key"),
                "doc_label": att.get("doc_label"),
                "file_name": att.get("file_name"),
                "file_size": att.get("file_size"),
                "uploaded_at": att.get("uploaded_at"),
            }
        )
    return safe


def _enrich_internal_attachments(link: CustomerOnboardingLink) -> List[Dict[str, Any]]:
    enriched: List[Dict[str, Any]] = []
    for att in (link.attachments or []):
        if not isinstance(att, dict):
            continue
        att_id = att.get("id")
        secure_url = f"/sales-budgets/onboarding-attachments/{link.id}/{att_id}" if att_id else att.get("file_url")
        is_analyst = att.get("source") == "ANALYST" or str(att.get("doc_key") or "").startswith("analista_")
        enriched.append(
            {
                "id": att_id,
                "doc_key": att.get("doc_key"),
                "doc_label": att.get("doc_label"),
                "file_name": att.get("file_name"),
                "file_size": att.get("file_size"),
                "uploaded_at": att.get("uploaded_at"),
                "file_url": secure_url,
                "source": "ANALYST" if is_analyst else "CLIENT",
                "uploaded_by": att.get("uploaded_by") or ("Analista" if is_analyst else "Ficha do Cliente"),
            }
        )
    return enriched


def _resolve_delivery_details(db: Optional[Session], link: CustomerOnboardingLink) -> Dict[str, Any]:
    wa_delivery = None
    em_delivery = None
    if db is not None:
        from src.modules.messaging.models import WhatsAppLog, EmailLog

        wa_log = None
        if getattr(link, "whatsapp_log_id", None):
            wa_log = db.query(WhatsAppLog).filter(WhatsAppLog.id == link.whatsapp_log_id).first()
        if not wa_log:
            wa_log = (
                db.query(WhatsAppLog)
                .filter(
                    WhatsAppLog.source_entity_id == str(link.sales_budget_id),
                    WhatsAppLog.action_key == "express_sale.customer_onboarding",
                )
                .order_by(WhatsAppLog.created_at.desc())
                .first()
            )
        if wa_log:
            wa_delivery = {
                "log_id": wa_log.id,
                "status": wa_log.status,
                "delivery_status": getattr(wa_log, "delivery_status", None) or wa_log.status,
                "recipient_phone": wa_log.recipient_phone,
                "error_message": wa_log.error_message,
                "sent_at": wa_log.sent_at.isoformat() if wa_log.sent_at else None,
                "delivered_at": wa_log.delivered_at.isoformat() if getattr(wa_log, "delivered_at", None) else None,
                "read_at": wa_log.read_at.isoformat() if getattr(wa_log, "read_at", None) else None,
            }

        em_log = None
        if getattr(link, "email_log_id", None):
            em_log = db.query(EmailLog).filter(EmailLog.id == link.email_log_id).first()
        if not em_log:
            em_log = (
                db.query(EmailLog)
                .filter(
                    EmailLog.source_entity_id == str(link.sales_budget_id),
                    EmailLog.action_key == "express_sale.customer_onboarding",
                )
                .order_by(EmailLog.created_at.desc())
                .first()
            )
        if em_log:
            st_val = em_log.status.value if hasattr(em_log.status, "value") else str(em_log.status)
            em_delivery = {
                "log_id": em_log.id,
                "status": st_val,
                "recipient_email": em_log.recipient_email,
                "error_message": em_log.error_message,
                "sent_at": em_log.sent_at.isoformat() if em_log.sent_at else None,
            }

    return {"whatsapp_delivery": wa_delivery, "email_delivery": em_delivery}


def serialize_onboarding_link(
    link: CustomerOnboardingLink,
    frontend_origin: Optional[str] = None,
    db: Optional[Session] = None,
    user_names_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    from sqlalchemy.orm import object_session

    sess = db or object_session(link)
    origin = _normalize_frontend_origin(frontend_origin)
    public_url = f"{origin}/ficha-cadastral/{link.token}"
    deliveries = _resolve_delivery_details(sess, link)

    approved_by_name = None
    rejected_by_name = None
    ap_uid = getattr(link, "approved_by_user_id", None)
    rej_uid = getattr(link, "rejected_by_user_id", None)
    if user_names_map is not None:
        if ap_uid:
            approved_by_name = user_names_map.get(str(ap_uid))
        if rej_uid:
            rejected_by_name = user_names_map.get(str(rej_uid))
    elif sess is not None and (ap_uid or rej_uid):
        uids = [str(x) for x in (ap_uid, rej_uid) if x]
        rows = sess.query(User.id, User.name).filter(User.id.in_(uids)).all()
        umap = {str(r[0]): r[1] for r in rows}
        if ap_uid:
            approved_by_name = umap.get(str(ap_uid))
        if rej_uid:
            rejected_by_name = umap.get(str(rej_uid))

    return {
        "id": str(link.id),
        "token": link.token,
        "public_url": public_url,
        "sales_budget_id": str(link.sales_budget_id),
        "customer_id": link.customer_id,
        "recipient_whatsapp": link.recipient_whatsapp,
        "recipient_email": link.recipient_email,
        "whatsapp_sent_at": link.whatsapp_sent_at.isoformat() if link.whatsapp_sent_at else None,
        "email_sent_at": link.email_sent_at.isoformat() if link.email_sent_at else None,
        "whatsapp_delivery": deliveries["whatsapp_delivery"],
        "email_delivery": deliveries["email_delivery"],
        "first_opened_at": link.first_opened_at.isoformat() if getattr(link, "first_opened_at", None) else None,
        "last_opened_at": link.last_opened_at.isoformat() if getattr(link, "last_opened_at", None) else None,
        "open_count": int(getattr(link, "open_count", 0) or 0),
        "status": link.status,
        "prefill_data": link.prefill_data or {},
        "submitted_data": link.submitted_data,
        "attachments": _enrich_internal_attachments(link),
        "expires_at": link.expires_at.isoformat() if getattr(link, "expires_at", None) else None,
        "submitted_at": link.submitted_at.isoformat() if link.submitted_at else None,
        "approved_at": link.approved_at.isoformat() if link.approved_at else None,
        "approved_by_user_id": ap_uid,
        "approved_by_name": approved_by_name,
        "rejected_at": link.rejected_at.isoformat() if getattr(link, "rejected_at", None) else None,
        "rejected_by_user_id": rej_uid,
        "rejected_by_name": rejected_by_name,
        "rejection_reason": getattr(link, "rejection_reason", None),
        "review_notes": getattr(link, "review_notes", None),
        "inside_orcamento_id": getattr(link.budget, "inside_orcamento_id", None) if link.budget else None,
        "inside_cliente_id": getattr(link.budget, "inside_cliente_id", None) if link.budget else None,
        "inside_prospect_id": getattr(link.budget, "inside_prospect_id", None) if link.budget else None,
        "inside_synced_at": link.budget.inside_synced_at.isoformat() if (link.budget and getattr(link.budget, "inside_synced_at", None)) else None,
        "inside_last_error": getattr(link.budget, "inside_last_error", None) if link.budget else None,
        "created_at": link.created_at.isoformat() if link.created_at else None,
    }


def create_or_refresh_onboarding_link(
    db: Session,
    budget: SalesBudget,
    recipient_whatsapp: Optional[str],
    recipient_email: Optional[str],
    frontend_origin: Optional[str] = None,
) -> CustomerOnboardingLink:
    customer = budget.customer
    if not customer and budget.customer_id:
        customer = db.query(Customer).filter(Customer.id == budget.customer_id).first()

    prefill = build_customer_prefill_data(db, budget, customer)
    if recipient_email:
        if not prefill.get("email_fin"):
            prefill["email_fin"] = recipient_email.strip()
        if not prefill.get("email_not"):
            prefill["email_not"] = recipient_email.strip()
        if not prefill.get("pf_email"):
            prefill["pf_email"] = recipient_email.strip()
        if not prefill.get("rep_email"):
            prefill["rep_email"] = recipient_email.strip()
    if recipient_whatsapp:
        if not prefill.get("pf_cel"):
            prefill["pf_cel"] = recipient_whatsapp.strip()
        if not prefill.get("pj_tel"):
            prefill["pj_tel"] = recipient_whatsapp.strip()
        if not prefill.get("rep_cel"):
            prefill["rep_cel"] = recipient_whatsapp.strip()

    existing = db.query(CustomerOnboardingLink).filter(
        CustomerOnboardingLink.sales_budget_id == budget.id
    ).order_by(CustomerOnboardingLink.created_at.desc()).first()

    now_exp = datetime.now(timezone.utc) + timedelta(days=ONBOARDING_TOKEN_TTL_DAYS)

    if existing:
        existing.customer_id = budget.customer_id
        existing.recipient_whatsapp = (recipient_whatsapp or existing.recipient_whatsapp or "").strip() or None
        existing.recipient_email = (recipient_email or existing.recipient_email or "").strip() or None
        existing.prefill_data = prefill
        if not _is_link_sealed(existing):
            existing.expires_at = now_exp
        db.add(existing)
        db.flush()
        return existing

    token = secrets.token_urlsafe(32)
    link = CustomerOnboardingLink(
        token=token,
        tenant_id=budget.tenant_id,
        company_id=budget.company_id,
        sales_budget_id=budget.id,
        customer_id=budget.customer_id,
        recipient_whatsapp=(recipient_whatsapp or "").strip() or None,
        recipient_email=(recipient_email or "").strip() or None,
        status="AGUARDANDO_CLIENTE",
        prefill_data=prefill,
        attachments=[],
        expires_at=now_exp,
    )
    db.add(link)
    db.flush()
    return link


PREVIEW_BOT_KEYWORDS = (
    "whatsapp",
    "facebookexternalhit",
    "telegrambot",
    "slackbot",
    "discordbot",
    "linkedinbot",
    "twitterbot",
    "skypeuripreview",
    "googlebot",
    "bingbot",
)


def get_public_onboarding_data(db: Session, token: str, user_agent: Optional[str] = None) -> Dict[str, Any]:
    link = db.query(CustomerOnboardingLink).filter(CustomerOnboardingLink.token == token).first()
    if not link:
        raise HTTPException(status_code=404, detail="Link de Ficha Cadastral inválido ou não encontrado.")

    budget = link.budget
    company = link.company
    customer = link.customer or (budget.customer if budget else None)

    # Lacre Pós-Envio (LGPD): se já foi enviada ou aprovada, não expõe dados pessoais nem anexos no link público
    if _is_link_sealed(link):
        return {
            "token": link.token,
            "locked": True,
            "status": link.status,
            "numero_orcamento": budget.numero_orcamento if budget else "",
            "vendedor_nome": _resolve_vendedor_name(budget) if budget else "Consultor Comercial",
            "company_nome": (company.razao_social or company.nome_fantasia) if company else "STELSEG / STELMAT",
            "company_cnpj": company.cnpj if company else "",
            "customer_summary": _build_masked_customer_summary(link, budget, customer),
            "attachments_count": len(link.attachments or []),
            "submitted_at": link.submitted_at.isoformat() if link.submitted_at else None,
            "approved_at": link.approved_at.isoformat() if link.approved_at else None,
            "prefill_data": {},
            "submitted_data": None,
            "attachments": [],
        }

    _assert_public_link_usable(link, require_writable=False)

    # Registra abertura real pelo navegador do cliente (ignorando robôs de preview de link do WhatsApp/redes)
    ua_lower = (user_agent or "").lower()
    is_preview_bot = any(bot in ua_lower for bot in PREVIEW_BOT_KEYWORDS)
    if not is_preview_bot:
        now = datetime.now(timezone.utc)
        if not link.first_opened_at:
            link.first_opened_at = now
        link.last_opened_at = now
        link.open_count = int(link.open_count or 0) + 1
        db.add(link)
        db.commit()
        db.refresh(link)

    # Atualiza o prefill caso o cadastro do cliente tenha sido atualizado
    fresh_prefill = build_customer_prefill_data(db, budget, customer) if budget else (link.prefill_data or {})
    if link.prefill_data:
        merged_prefill = {**fresh_prefill, **{k: v for k, v in link.prefill_data.items() if v}}
    else:
        merged_prefill = fresh_prefill

    # Se estiver em correção (REJEITADO), pré-carrega os últimos dados enviados pelo próprio cliente para facilitar o ajuste
    editable_submitted = None
    if link.status == "REJEITADO" and isinstance(link.submitted_data, dict):
        editable_submitted = {k: v for k, v in link.submitted_data.items() if k not in ("attachments", "client_ip")}

    return {
        "token": link.token,
        "locked": False,
        "status": link.status,
        "sales_budget_id": str(link.sales_budget_id),
        "numero_orcamento": budget.numero_orcamento if budget else "",
        "vendedor_nome": _resolve_vendedor_name(budget) if budget else "Consultor Comercial",
        "company_nome": (company.razao_social or company.nome_fantasia) if company else "STELSEG / STELMAT",
        "company_cnpj": company.cnpj if company else "",
        "has_existing_customer": bool(customer is not None),
        "customer_id": str(customer.id) if customer else None,
        "recipient_whatsapp": link.recipient_whatsapp,
        "recipient_email": link.recipient_email,
        "prefill_data": merged_prefill,
        "submitted_data": editable_submitted,
        "attachments": _sanitize_public_attachments(link.attachments),
        "submitted_at": link.submitted_at.isoformat() if link.submitted_at else None,
        "approved_at": link.approved_at.isoformat() if link.approved_at else None,
        "rejected_at": link.rejected_at.isoformat() if getattr(link, "rejected_at", None) else None,
        "rejection_reason": getattr(link, "rejection_reason", None),
    }


async def lookup_public_cnpj_by_token(db: Session, token: str, cnpj: str) -> Dict[str, Any]:
    """
    Consulta pública de CNPJ na ReceitaWS / Cache local do Cerberus autenticada pelo token da Ficha Cadastral.
    """
    link = db.query(CustomerOnboardingLink).filter(CustomerOnboardingLink.token == token).first()
    if not link:
        raise HTTPException(status_code=404, detail="Link de Ficha Cadastral inválido.")
    _assert_public_link_usable(link, require_writable=True)

    from src.modules.companies.providers.cnpj_provider import ReceitaWsProvider
    from src.modules.companies.services.cnpj_consultar_service import ConsultarEmpresaPorCNPJService

    provider = ReceitaWsProvider()
    service = ConsultarEmpresaPorCNPJService(provider=provider, db=db)
    result = await service.execute(
        cnpj=cnpj,
        tenant_id=link.tenant_id,
        user_id=None,
        force_refresh=False
    )
    return result


async def upload_public_onboarding_attachment(
    db: Session,
    token: str,
    doc_key: str,
    doc_label: str,
    file: UploadFile
) -> Dict[str, Any]:
    link = db.query(CustomerOnboardingLink).filter(CustomerOnboardingLink.token == token).first()
    if not link:
        raise HTTPException(status_code=404, detail="Link de Ficha Cadastral inválido.")
    _assert_public_link_usable(link, require_writable=True)

    allowed_exts = {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".heic"}
    orig_name = os.path.basename(file.filename or "documento.pdf")
    _, ext = os.path.splitext(orig_name.lower())
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail="Formato de arquivo não permitido. Envie PDF, JPG, PNG ou WEBP."
        )

    content = await file.read()
    max_bytes = 15 * 1024 * 1024  # 15 MB
    if len(content) > max_bytes:
        raise HTTPException(status_code=400, detail="O arquivo excede o tamanho máximo de 15 MB.")

    # Cofre privado fora do /uploads estático público
    target_dir = os.path.join(PRIVATE_UPLOADS_ROOT, "ficha_cadastral", str(link.sales_budget_id))
    os.makedirs(target_dir, exist_ok=True)

    safe_key = re.sub(r"[^a-zA-Z0-9_-]", "_", doc_key or "doc")[:40]
    att_id = uuid.uuid4().hex
    unique_filename = f"{safe_key}_{att_id[:10]}{ext}"
    full_path = os.path.join(target_dir, unique_filename)

    with open(full_path, "wb") as f:
        f.write(content)

    now_iso = datetime.now(timezone.utc).isoformat()
    secure_api_url = f"/sales-budgets/onboarding-attachments/{link.id}/{att_id}"

    current_attachments = list(link.attachments or [])
    if doc_key != "outros":
        current_attachments = [a for a in current_attachments if a.get("doc_key") != doc_key]

    new_attachment = {
        "id": att_id,
        "doc_key": doc_key,
        "doc_label": doc_label or doc_key,
        "file_name": orig_name,
        "file_url": secure_api_url,
        "storage_relpath": os.path.join("ficha_cadastral", str(link.sales_budget_id), unique_filename),
        "file_size": len(content),
        "uploaded_at": now_iso,
    }
    current_attachments.append(new_attachment)
    link.attachments = current_attachments
    db.add(link)
    db.commit()
    db.refresh(link)

    return _sanitize_public_attachments([new_attachment])[0]


async def upload_analyst_onboarding_attachment(
    db: Session,
    tenant_id: str,
    budget_id: UUID,
    current_user: User,
    doc_label: str,
    file: UploadFile,
) -> Dict[str, Any]:
    ensure_analista_cadastro(current_user)

    clean_label = (doc_label or "").strip()[:150]
    if len(clean_label) < 2:
        raise HTTPException(status_code=400, detail="Informe o nome do documento (mínimo 2 caracteres).")

    budget = db.query(SalesBudget).filter(
        SalesBudget.id == budget_id,
        SalesBudget.tenant_id == tenant_id,
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Venda Express não encontrada.")

    link = db.query(CustomerOnboardingLink).filter(
        CustomerOnboardingLink.sales_budget_id == budget.id
    ).order_by(CustomerOnboardingLink.created_at.desc()).first()
    if not link:
        raise HTTPException(status_code=404, detail="Link de Ficha Cadastral não encontrado para esta venda.")

    allowed_exts = {".png", ".jpg", ".jpeg", ".docx", ".xlsx", ".pdf"}
    orig_name = os.path.basename(file.filename or "documento")
    _, ext = os.path.splitext(orig_name.lower())
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail="Formato de arquivo não permitido. Envie PNG, JPG, DOCX, XLSX ou PDF.",
        )

    content = await file.read()
    max_bytes = 15 * 1024 * 1024  # 15 MB
    if len(content) > max_bytes:
        raise HTTPException(status_code=400, detail="O arquivo excede o tamanho máximo de 15 MB.")

    target_dir = os.path.join(PRIVATE_UPLOADS_ROOT, "ficha_cadastral", str(link.sales_budget_id))
    os.makedirs(target_dir, exist_ok=True)

    att_id = uuid.uuid4().hex
    unique_filename = f"analista_{att_id[:10]}{ext}"
    full_path = os.path.join(target_dir, unique_filename)

    with open(full_path, "wb") as f:
        f.write(content)

    now_iso = datetime.now(timezone.utc).isoformat()
    secure_api_url = f"/sales-budgets/onboarding-attachments/{link.id}/{att_id}"

    current_attachments = list(link.attachments or [])
    new_attachment = {
        "id": att_id,
        "doc_key": f"analista_{att_id[:8]}",
        "doc_label": clean_label,
        "file_name": orig_name,
        "file_url": secure_api_url,
        "storage_relpath": os.path.join("ficha_cadastral", str(link.sales_budget_id), unique_filename),
        "file_size": len(content),
        "uploaded_at": now_iso,
        "uploaded_by": getattr(current_user, "name", None) or getattr(current_user, "email", None),
        "source": "ANALYST",
    }
    current_attachments.append(new_attachment)
    link.attachments = current_attachments
    flag_modified(link, "attachments")
    db.add(link)
    db.commit()
    db.refresh(link)

    enriched = _enrich_internal_attachments(link)
    created_enriched = next((a for a in enriched if a.get("id") == att_id), enriched[-1] if enriched else {})
    return {
        "attachment": created_enriched,
        "attachments": enriched,
    }


def get_authenticated_onboarding_attachment_file(
    db: Session,
    current_user: User,
    link_id: UUID,
    attachment_id: str,
) -> Tuple[str, str, str]:
    """
    Retorna (full_disk_path, original_filename, media_type) somente para usuários autenticados do mesmo tenant,
    com suporte tanto ao novo cofre privado (private_uploads) quanto a anexos legados (uploads).
    """
    link = (
        db.query(CustomerOnboardingLink)
        .filter(
            CustomerOnboardingLink.id == link_id,
            CustomerOnboardingLink.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if not link:
        raise HTTPException(status_code=404, detail="Registro de Ficha Cadastral não encontrado.")

    target_att = next(
        (a for a in (link.attachments or []) if isinstance(a, dict) and str(a.get("id")) == str(attachment_id)),
        None,
    )
    if not target_att:
        raise HTTPException(status_code=404, detail="Anexo não encontrado nesta Ficha Cadastral.")

    candidates: List[str] = []
    rel = target_att.get("storage_relpath")
    if rel:
        candidates.append(os.path.abspath(os.path.join(PRIVATE_UPLOADS_ROOT, str(rel))))
    raw_url = str(target_att.get("file_url") or "")
    if raw_url.startswith("/uploads/"):
        legacy_rel = raw_url[len("/uploads/"):]
        candidates.append(os.path.abspath(os.path.join(LEGACY_UPLOADS_ROOT, legacy_rel)))

    resolved_path: Optional[str] = None
    for cand in candidates:
        real_cand = os.path.realpath(cand)
        allowed_roots = (os.path.realpath(PRIVATE_UPLOADS_ROOT), os.path.realpath(LEGACY_UPLOADS_ROOT))
        if any(real_cand.startswith(root + os.sep) for root in allowed_roots) and os.path.isfile(real_cand):
            resolved_path = real_cand
            break

    if not resolved_path:
        raise HTTPException(status_code=404, detail="Arquivo físico do documento não encontrado no servidor.")

    orig_name = os.path.basename(str(target_att.get("file_name") or "documento.pdf"))
    guessed_mime, _ = mimetypes.guess_type(orig_name)
    return resolved_path, orig_name, (guessed_mime or "application/octet-stream")


def _resolve_state_and_city(db: Session, uf_sigla: Optional[str], city_name: Optional[str]):
    state_id = None
    municipality_id = None

    if uf_sigla and len(uf_sigla.strip()) == 2:
        st = db.query(State).filter(func.upper(State.sigla) == uf_sigla.strip().upper()).first()
        if st:
            state_id = st.id

    if city_name and city_name.strip():
        q_city = db.query(City)
        if state_id:
            q_city = q_city.filter(City.state_id == state_id)
        city_obj = q_city.filter(func.unaccent(func.upper(City.nome)) == func.unaccent(city_name.strip().upper())).first()
        if not city_obj:
            city_obj = q_city.filter(func.unaccent(City.nome).ilike(func.unaccent(f"%{city_name.strip()}%"))).first()
        if city_obj:
            municipality_id = city_obj.id
            if not state_id:
                state_id = city_obj.state_id

    return state_id, municipality_id


def ensure_analista_cadastro(current_user: User) -> None:
    if not current_user or not bool(getattr(current_user, "is_analista_cadastro", False)):
        raise HTTPException(
            status_code=403,
            detail="Acesso restrito a usuários com a marcação 'Analista de Cadastro'.",
        )


def _notify_analysts_on_submission(
    db: Session,
    link: CustomerOnboardingLink,
    budget: SalesBudget,
    razao_social: str,
    documento: str,
    background_tasks: Any = None,
    frontend_origin: Optional[str] = None,
) -> None:
    try:
        from src.modules.users.models import UserCompany
        from src.modules.notifications.models import Notification
        from src.modules.messaging.service import send_direct_system_emails

        analysts = (
            db.query(User)
            .filter(
                User.tenant_id == link.tenant_id,
                User.is_active == True,
                User.is_analista_cadastro == True,
            )
            .all()
        )
        if not analysts:
            return

        company_str = str(link.company_id) if link.company_id else None
        eligible_analysts: List[User] = []
        for u in analysts:
            is_admin_role = any(getattr(r.role, "value", str(r.role)) == "ADMIN" for r in (u.roles or []))
            u_comp_ids = {str(uc.company_id) for uc in (u.companies or [])}
            if is_admin_role or not company_str or not u_comp_ids or company_str in u_comp_ids:
                eligible_analysts.append(u)

        if not eligible_analysts:
            eligible_analysts = analysts

        vendedor_nome = _resolve_vendedor_name(budget)
        num_orc = budget.numero_orcamento or str(budget.id)[:8]
        qtd_anexos = len(link.attachments or [])

        for analyst in eligible_analysts:
            notif = Notification(
                tenant_id=link.tenant_id,
                company_id=link.company_id,
                user_id=str(analyst.id),
                title="Ficha Cadastral Preenchida para Análise",
                message=(
                    f"O cliente {razao_social} ({documento}) enviou a Ficha Cadastral "
                    f"com {qtd_anexos} documento(s) na proposta {num_orc}."
                ),
                opportunity_id=str(budget.id),
                opportunity_number=num_orc,
                vendedor_name=vendedor_nome,
            )
            db.add(notif)
        db.commit()

        origin = _normalize_frontend_origin(frontend_origin)
        analise_url = f"{origin}/comercial/analise-clientes?budgetId={budget.id}"
        oportunidade_url = f"{origin}/comercial/vendas-express/{budget.id}"
        empresa_nome = (
            (budget.company.nome_fantasia or budget.company.razao_social)
            if budget.company
            else "Cerberus"
        )
        anexos_items_html = "".join(
            f"<li style='margin:4px 0;'><strong>{a.get('doc_label') or 'Documento'}:</strong> {a.get('file_name') or ''}</li>"
            for a in (link.attachments or [])
        ) or "<li>Nenhum anexo enviado</li>"

        subject = f"[Análise Documental] Ficha Cadastral Preenchida — {num_orc} ({razao_social})"
        body_html = f"""
        <div style="font-family: Arial, sans-serif; color: #0f172a; max-width: 640px; margin: 0 auto; border: 1px solid #e2e8f0; border-radius: 12px; overflow: hidden;">
          <div style="background: #0f766e; color: #ffffff; padding: 20px 24px;">
            <h2 style="margin: 0; font-size: 18px;">Nova Ficha Cadastral Aguardando Análise</h2>
            <p style="margin: 6px 0 0; font-size: 13px; opacity: 0.9;">{empresa_nome} • Proposta {num_orc}</p>
          </div>
          <div style="padding: 24px; background: #ffffff; font-size: 14px; line-height: 1.6;">
            <p>Olá, <strong>Analista de Cadastro</strong>,</p>
            <p>O cliente concluiu o preenchimento da Ficha Cadastral externa e anexou a documentação para conferência:</p>
            <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px 16px; margin: 16px 0;">
              <p style="margin: 4px 0;"><strong>Proposta Comercial:</strong> {num_orc}</p>
              <p style="margin: 4px 0;"><strong>Cliente:</strong> {razao_social}</p>
              <p style="margin: 4px 0;"><strong>CPF / CNPJ:</strong> {documento}</p>
              <p style="margin: 4px 0;"><strong>Representante / Vendedor:</strong> {vendedor_nome}</p>
              <p style="margin: 4px 0;"><strong>Documentos Anexados ({qtd_anexos}):</strong></p>
              <ul style="margin: 6px 0 0 18px; padding: 0; font-size: 13px; color: #334155;">
                {anexos_items_html}
              </ul>
            </div>
            <div style="margin: 24px 0; text-align: center;">
              <a href="{analise_url}" style="display: inline-block; background: #0f766e; color: #ffffff; text-decoration: none; font-weight: bold; padding: 12px 22px; border-radius: 8px; margin-right: 8px;">
                Abrir Tela de Análise de Cliente
              </a>
              <a href="{oportunidade_url}" style="display: inline-block; background: #f1f5f9; color: #0f172a; text-decoration: none; font-weight: bold; padding: 12px 18px; border-radius: 8px; border: 1px solid #cbd5e1;">
                Ver Oportunidade
              </a>
            </div>
          </div>
        </div>
        """

        recipient_emails = [u.email for u in eligible_analysts if u.email]
        if recipient_emails:
            send_direct_system_emails(
                db=db,
                tenant_id=link.tenant_id,
                recipient_emails=recipient_emails,
                subject=subject,
                body_html=body_html,
                action_key="express_sale.onboarding_submitted_analyst",
                source_module="analise_clientes",
                source_entity_id=str(budget.id),
                context={
                    "numero_proposta": num_orc,
                    "cliente": razao_social,
                    "documento": documento,
                    "vendedor": vendedor_nome,
                    "empresa": empresa_nome,
                    "qtd_anexos": str(qtd_anexos),
                    "lista_anexos_html": anexos_items_html,
                    "link_analise_clientes": analise_url,
                    "link_oportunidade": oportunidade_url,
                },
                actor_user_id=str(eligible_analysts[0].id),
                actor_user_name="Ficha Cadastral Externa",
                background_tasks=background_tasks,
            )
    except Exception as exc:
        logger.error(f"[Onboarding] Falha ao notificar analistas de cadastro: {exc}")


def submit_public_onboarding(
    db: Session,
    token: str,
    payload: Dict[str, Any],
    client_ip: Optional[str] = None,
    user_agent: Optional[str] = None,
    background_tasks: Any = None,
    frontend_origin: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Recebe a submissão da Ficha Cadastral preenchida/validada pelo cliente:
    1. Valida os dados essenciais (CPF/CNPJ, Nome/Razão Social, Endereço).
    2. Cria ou atualiza imediatamente o cadastro na tabela `customers` (Regras 1 e 2).
    3. Vincula o cliente à Venda Express (`sales_budgets.customer_id`).
    4. Atualiza o status do link para `PREENCHIDO_AGUARDANDO_APROVACAO` e registra auditoria.
    """
    link = db.query(CustomerOnboardingLink).filter(CustomerOnboardingLink.token == token).first()
    if not link:
        raise HTTPException(status_code=404, detail="Link de Ficha Cadastral inválido.")
    _assert_public_link_usable(link, require_writable=True)

    budget = link.budget
    if not budget:
        raise HTTPException(status_code=404, detail="Proposta comercial vinculada não encontrada.")

    tipo = str(payload.get("tipo") or "PJ").upper()
    if tipo == "PF":
        raw_doc = _clean_digits(payload.get("pf_cpf"))
        razao_social = str(payload.get("pf_nome") or "").strip().upper()
        nome_fantasia = str(payload.get("pf_nome_social") or razao_social).strip().upper()
        telefone = str(payload.get("pf_cel") or link.recipient_whatsapp or "").strip()
        email = str(payload.get("email_fin") or payload.get("pf_email") or link.recipient_email or "").strip().lower()
        if len(raw_doc) != 11:
            raise HTTPException(status_code=400, detail="Informe um CPF válido com 11 dígitos.")
    else:
        raw_doc = re.sub(r"[^0-9A-Z]", "", str(payload.get("pj_cnpj") or "").upper())
        razao_social = str(payload.get("pj_razao") or "").strip().upper()
        nome_fantasia = str(payload.get("pj_fantasia") or razao_social).strip().upper()
        telefone = str(payload.get("pj_tel") or payload.get("rep_cel") or link.recipient_whatsapp or "").strip()
        email = str(payload.get("email_fin") or payload.get("rep_email") or link.recipient_email or "").strip().lower()
        if len(raw_doc) != 14:
            raise HTTPException(status_code=400, detail="Informe um CNPJ válido com 14 caracteres.")

    if not razao_social:
        raise HTTPException(status_code=400, detail="O Nome Completo / Razão Social é obrigatório.")

    cep = _clean_digits(payload.get("end_cep"))
    logradouro = str(payload.get("end_log") or "").strip().upper()
    numero = str(payload.get("end_num") or "").strip().upper()
    complemento = str(payload.get("end_comp") or "").strip().upper()
    bairro = str(payload.get("end_bairro") or "").strip().upper()
    end_mun = str(payload.get("end_mun") or "").strip()
    end_uf = str(payload.get("end_uf") or "MT").strip().upper()

    state_id, municipality_id = _resolve_state_and_city(db, end_uf, end_mun)
    now = datetime.now(timezone.utc)

    full_ficha_data = {
        **payload,
        "attachments": link.attachments or [],
        "submitted_at": now.isoformat(),
        "client_ip": client_ip,
    }

    # Localiza o cliente existente (pelo vínculo da venda/link ou pelo CPF/CNPJ no tenant)
    customer = None
    if link.customer_id:
        customer = db.query(Customer).filter(
            Customer.id == link.customer_id,
            Customer.tenant_id == link.tenant_id
        ).first()
    if not customer and budget.customer_id:
        customer = db.query(Customer).filter(
            Customer.id == budget.customer_id,
            Customer.tenant_id == link.tenant_id
        ).first()
    if not customer:
        customer = db.query(Customer).filter(
            Customer.tenant_id == link.tenant_id,
            Customer.cnpj == raw_doc
        ).first()

    was_existing = customer is not None

    if customer:
        # Regra 1: Atualiza e corrige o cadastro existente com os dados confirmados pelo cliente
        # Verifica se a troca de CNPJ não colide com outro registro diferente
        other_with_same_doc = db.query(Customer).filter(
            Customer.tenant_id == link.tenant_id,
            Customer.cnpj == raw_doc,
            Customer.id != customer.id
        ).first()
        if not other_with_same_doc:
            customer.cnpj = raw_doc
        customer.razao_social = razao_social
        customer.nome_fantasia = nome_fantasia or razao_social
        if email:
            customer.email = email
        if telefone:
            customer.telefone = telefone
        if cep:
            customer.cep = cep
        if logradouro:
            customer.logradouro = logradouro
        if numero:
            customer.numero = numero
        customer.complemento = complemento or customer.complemento
        if bairro:
            customer.bairro = bairro
        if state_id:
            customer.state_id = state_id
        if municipality_id:
            customer.municipality_id = municipality_id
        customer.ficha_cadastral_data = full_ficha_data
        customer.ficha_cadastral_updated_at = now
        customer.updated_at = datetime.utcnow()
        db.add(customer)
    else:
        # Regra 2: Cria o novo cliente na tabela customers
        tipo_cliente = "PUBLICO" if str(payload.get("pj_ent") or "") == "Órgão público" else "PRIVADO"
        customer = Customer(
            id=str(uuid.uuid4()),
            tenant_id=link.tenant_id,
            company_id=link.company_id,
            cnpj=raw_doc,
            razao_social=razao_social,
            nome_fantasia=nome_fantasia or razao_social,
            tipo=tipo_cliente,
            email=email or None,
            telefone=telefone or None,
            cep=cep or None,
            logradouro=logradouro or None,
            numero=numero or None,
            complemento=complemento or None,
            bairro=bairro or None,
            state_id=state_id,
            municipality_id=municipality_id,
            ficha_cadastral_data=full_ficha_data,
            ficha_cadastral_updated_at=now,
            active=True,
        )
        db.add(customer)
        db.flush()

    # Vincula cliente à Venda Express e atualiza link
    budget.customer_id = customer.id
    budget.cliente_nome_avulso = customer.nome_fantasia or customer.razao_social
    if budget.status not in ("GANHO", "ENVIADO_ERP"):
        budget.status = "EM_CADASTRO_CLIENTE"

    link.customer_id = customer.id
    link.submitted_data = payload
    link.submitted_at = now
    link.client_ip = client_ip
    link.user_agent = (user_agent or "")[:500]
    if link.status != "APROVADO":
        link.status = "PREENCHIDO_AGUARDANDO_APROVACAO"
        link.rejected_at = None
        link.rejected_by_user_id = None
        link.rejection_reason = None

    db.add(budget)
    db.add(link)

    # Registra no histórico da Venda Express
    actor_user_id = str(budget.vendedor.user_id) if (budget.vendedor and budget.vendedor.user_id) else None
    if not actor_user_id:
        first_user = db.query(User.id).filter(User.tenant_id == link.tenant_id).first()
        actor_user_id = str(first_user[0]) if first_user else None

    if actor_user_id:
        acao_str = "atualizou e validou os dados cadastrais" if was_existing else "preencheu a Ficha Cadastral completa"
        hist = SalesBudgetHistory(
            sales_budget_id=budget.id,
            tenant_id=link.tenant_id,
            versao=budget.versao or 1,
            status_anterior=budget.status,
            status_novo=budget.status,
            usuario_id=actor_user_id,
            cargo_usuario="Cliente (Link Externo)",
            descricao=f"Cliente ({razao_social} - {raw_doc}) {acao_str} via link externo ({len(link.attachments or [])} anexo(s)). Aguardando análise documental.",
            data_movimentacao=now,
        )
        db.add(hist)

    db.commit()
    db.refresh(link)
    db.refresh(customer)

    _notify_analysts_on_submission(
        db=db,
        link=link,
        budget=budget,
        razao_social=razao_social,
        documento=raw_doc,
        background_tasks=background_tasks,
        frontend_origin=frontend_origin,
    )

    return {
        "success": True,
        "message": "Ficha Cadastral enviada com sucesso! Nossa equipe de Análise Documental fará a conferência.",
        "customer_id": customer.id,
        "status": link.status,
        "submitted_at": link.submitted_at.isoformat() if link.submitted_at else None,
    }


def list_onboarding_reviews(
    db: Session,
    tenant_id: str,
    company_id: Optional[str],
    current_user: User,
    frontend_origin: Optional[str] = None,
) -> Dict[str, Any]:
    ensure_analista_cadastro(current_user)

    from sqlalchemy.orm import joinedload

    q = (
        db.query(CustomerOnboardingLink)
        .options(
            joinedload(CustomerOnboardingLink.budget),
            joinedload(CustomerOnboardingLink.customer),
            joinedload(CustomerOnboardingLink.company),
        )
        .filter(CustomerOnboardingLink.tenant_id == tenant_id)
    )
    if company_id:
        q = q.filter(CustomerOnboardingLink.company_id == company_id)

    links = q.order_by(
        CustomerOnboardingLink.submitted_at.desc().nullslast(),
        CustomerOnboardingLink.updated_at.desc(),
    ).all()

    user_ids = set()
    for lnk in links:
        if lnk.approved_by_user_id:
            user_ids.add(str(lnk.approved_by_user_id))
        if getattr(lnk, "rejected_by_user_id", None):
            user_ids.add(str(lnk.rejected_by_user_id))
    user_names_map: Dict[str, str] = {}
    if user_ids:
        rows = db.query(User.id, User.name).filter(User.id.in_(list(user_ids))).all()
        user_names_map = {str(r[0]): r[1] for r in rows}

    summary = {
        "total": len(links),
        "enviadas": 0,
        "acessadas": 0,
        "aguardando_analise": 0,
        "aprovadas": 0,
        "recusadas": 0,
    }

    items: List[Dict[str, Any]] = []
    for lnk in links:
        b = lnk.budget
        cust = lnk.customer or (b.customer if b else None)
        open_cnt = int(getattr(lnk, "open_count", 0) or 0)

        if lnk.status == "PREENCHIDO_AGUARDANDO_APROVACAO":
            stage = "AGUARDANDO_ANALISE"
            summary["aguardando_analise"] += 1
        elif lnk.status == "APROVADO":
            stage = "APROVADA"
            summary["aprovadas"] += 1
        elif lnk.status == "REJEITADO":
            stage = "RECUSADA"
            summary["recusadas"] += 1
        elif open_cnt > 0:
            stage = "ACESSADA_CLIENTE"
            summary["acessadas"] += 1
        else:
            stage = "ENVIADA"
            summary["enviadas"] += 1

        sub_data = lnk.submitted_data if isinstance(lnk.submitted_data, dict) else {}
        cli_nome = (
            (cust.razao_social or cust.nome_fantasia)
            if cust
            else (
                sub_data.get("pj_razao")
                or sub_data.get("pf_nome")
                or (getattr(b, "cliente_nome_avulso", None) if b else None)
                or "Cliente em Preenchimento"
            )
        )
        cli_doc = (
            cust.cnpj
            if cust and cust.cnpj
            else (sub_data.get("pj_cnpj") or sub_data.get("pf_cpf") or "")
        )

        items.append({
            "link_id": str(lnk.id),
            "budget_id": str(lnk.sales_budget_id),
            "numero_orcamento": b.numero_orcamento if b else "—",
            "budget_status": b.status if b else "—",
            "valor_total": float(b.valor_total or 0) if b else 0.0,
            "vendedor_nome": _resolve_vendedor_name(b) if b else "—",
            "cliente_nome": cli_nome,
            "cliente_documento": cli_doc,
            "stage": stage,
            "onboarding_link": serialize_onboarding_link(
                lnk,
                frontend_origin=frontend_origin,
                db=db,
                user_names_map=user_names_map,
            ),
        })

    return {"summary": summary, "items": items}


def approve_onboarding_ficha(
    db: Session,
    tenant_id: str,
    budget_id: UUID,
    current_user: User,
    observacao: Optional[str] = None,
) -> Dict[str, Any]:
    ensure_analista_cadastro(current_user)

    budget = db.query(SalesBudget).filter(
        SalesBudget.id == budget_id,
        SalesBudget.tenant_id == tenant_id
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Venda Express não encontrada.")

    link = db.query(CustomerOnboardingLink).filter(
        CustomerOnboardingLink.sales_budget_id == budget.id
    ).order_by(CustomerOnboardingLink.created_at.desc()).first()

    if not budget.customer_id:
        raise HTTPException(
            status_code=400,
            detail="O cliente ainda não concluiu o preenchimento da Ficha Cadastral com CPF/CNPJ."
        )

    now = datetime.now(timezone.utc)
    old_status = budget.status
    budget.status = "GANHO"
    clean_obs = (observacao or "").strip() or None

    if link:
        link.status = "APROVADO"
        link.approved_at = now
        link.approved_by_user_id = str(current_user.id)
        link.review_notes = clean_obs
        link.rejected_at = None
        link.rejected_by_user_id = None
        link.rejection_reason = None
        db.add(link)

    obs_suffix = f" Parecer: {clean_obs}" if clean_obs else ""
    hist = SalesBudgetHistory(
        sales_budget_id=budget.id,
        tenant_id=tenant_id,
        versao=budget.versao or 1,
        status_anterior=old_status,
        status_novo="GANHO",
        usuario_id=str(current_user.id),
        cargo_usuario="Analista de Cadastro",
        descricao=f"Ficha Cadastral conferida e APROVADA por {current_user.name} (Análise de Cliente).{obs_suffix} Botão 'Enviar ao ERP' habilitado.",
        data_movimentacao=now,
    )
    db.add(hist)
    db.add(budget)

    # Notifica internamente o vendedor responsável
    try:
        from src.modules.notifications.models import Notification
        vendedor_uid = str(budget.vendedor.user_id) if (budget.vendedor and budget.vendedor.user_id) else None
        if vendedor_uid:
            db.add(
                Notification(
                    tenant_id=tenant_id,
                    company_id=budget.company_id,
                    user_id=vendedor_uid,
                    title="Ficha Cadastral Aprovada",
                    message=f"A ficha cadastral da proposta {budget.numero_orcamento} foi aprovada por {current_user.name}. Venda pronta para envio ao ERP.",
                    opportunity_id=str(budget.id),
                    opportunity_number=budget.numero_orcamento or "",
                    vendedor_name=_resolve_vendedor_name(budget),
                )
            )
    except Exception:
        pass

    db.commit()
    db.refresh(budget)

    return {
        "success": True,
        "message": f"Ficha Cadastral aprovada por {current_user.name}! A venda agora pode ser enviada ao ERP.",
        "status": budget.status,
        "onboarding_status": link.status if link else "APROVADO",
    }


def reject_onboarding_ficha(
    db: Session,
    tenant_id: str,
    budget_id: UUID,
    current_user: User,
    motivo: str,
    background_tasks: Any = None,
    frontend_origin: Optional[str] = None,
) -> Dict[str, Any]:
    ensure_analista_cadastro(current_user)

    clean_motivo = (motivo or "").strip()
    if len(clean_motivo) < 3:
        raise HTTPException(status_code=400, detail="Informe o motivo da recusa documental (mínimo 3 caracteres).")

    budget = db.query(SalesBudget).filter(
        SalesBudget.id == budget_id,
        SalesBudget.tenant_id == tenant_id
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Venda Express não encontrada.")

    if budget.status in ("GANHO", "ENVIADO_ERP"):
        raise HTTPException(status_code=400, detail="Esta ficha cadastral já foi confirmada/aprovada e não pode mais ser rejeitada.")

    link = db.query(CustomerOnboardingLink).filter(
        CustomerOnboardingLink.sales_budget_id == budget.id
    ).order_by(CustomerOnboardingLink.created_at.desc()).first()
    if not link:
        raise HTTPException(status_code=404, detail="Link de Ficha Cadastral não encontrado para esta venda.")

    if link.status == "APROVADO":
        raise HTTPException(status_code=400, detail="Esta ficha cadastral já foi aprovada e não pode mais ser rejeitada.")

    now = datetime.now(timezone.utc)
    old_status = budget.status
    budget.status = "EM_CADASTRO_CLIENTE"

    link.status = "REJEITADO"
    link.rejected_at = now
    link.rejected_by_user_id = str(current_user.id)
    link.rejection_reason = clean_motivo
    link.approved_at = None
    link.approved_by_user_id = None
    link.expires_at = now + timedelta(days=ONBOARDING_TOKEN_TTL_DAYS)

    hist = SalesBudgetHistory(
        sales_budget_id=budget.id,
        tenant_id=tenant_id,
        versao=budget.versao or 1,
        status_anterior=old_status,
        status_novo="EM_CADASTRO_CLIENTE",
        usuario_id=str(current_user.id),
        cargo_usuario="Analista de Cadastro",
        descricao=f"Ficha Cadastral RECUSADA por {current_user.name}. Motivo: {clean_motivo}. Link liberado para correção do cliente.",
        data_movimentacao=now,
    )
    db.add(link)
    db.add(budget)
    db.add(hist)

    # Notifica o vendedor responsável (internamente + e-mail) mantendo o link público aberto para correção
    vendedor_user: Optional[User] = None
    if budget.vendedor and budget.vendedor.user_id:
        vendedor_user = db.query(User).filter(User.id == str(budget.vendedor.user_id)).first()

    num_orc = budget.numero_orcamento or str(budget.id)[:8]
    cliente_nome = (
        (budget.customer.razao_social or budget.customer.nome_fantasia)
        if budget.customer
        else (budget.cliente_nome_avulso or "Cliente")
    )

    if vendedor_user:
        try:
            from src.modules.notifications.models import Notification
            db.add(
                Notification(
                    tenant_id=tenant_id,
                    company_id=budget.company_id,
                    user_id=str(vendedor_user.id),
                    title="Ficha Cadastral Recusada — Pendência Documental",
                    message=f"Proposta {num_orc} ({cliente_nome}) recusada por {current_user.name}: {clean_motivo}",
                    opportunity_id=str(budget.id),
                    opportunity_number=num_orc,
                    vendedor_name=_resolve_vendedor_name(budget),
                )
            )
        except Exception:
            pass

    db.commit()
    db.refresh(link)
    db.refresh(budget)

    if vendedor_user and vendedor_user.email:
        try:
            from src.modules.messaging.service import send_direct_system_emails
            origin = _normalize_frontend_origin(frontend_origin)
            oportunidade_url = f"{origin}/comercial/vendas-express/{budget.id}"
            public_ficha_url = f"{origin}/ficha-cadastral/{link.token}"
            subject = f"[Pendência Cadastral] Ficha Recusada — Proposta {num_orc} ({cliente_nome})"
            body_html = f"""
            <div style="font-family: Arial, sans-serif; color: #0f172a; max-width: 620px; margin: 0 auto; border: 1px solid #fecdd3; border-radius: 12px; overflow: hidden;">
              <div style="background: #be123c; color: #ffffff; padding: 18px 24px;">
                <h2 style="margin: 0; font-size: 18px;">Ficha Cadastral Recusada na Análise Documental</h2>
                <p style="margin: 6px 0 0; font-size: 13px; opacity: 0.9;">Proposta {num_orc} • Cliente: {cliente_nome}</p>
              </div>
              <div style="padding: 24px; background: #ffffff; font-size: 14px; line-height: 1.6;">
                <p>Olá, <strong>{vendedor_user.name}</strong>,</p>
                <p>A equipe de Análise de Cadastro conferiu os dados/documentos enviados na proposta <strong>{num_orc}</strong> e registrou a seguinte pendência:</p>
                <div style="background: #fff1f2; border-left: 4px solid #e11d48; padding: 12px 16px; border-radius: 6px; margin: 16px 0;">
                  <p style="margin: 0 0 6px; font-size: 12px; color: #881337; text-transform: uppercase; font-weight: bold;">
                    Analista: {current_user.name}
                  </p>
                  <p style="margin: 0; color: #9f1239; font-weight: 600;">{clean_motivo}</p>
                </div>
                <p style="font-size: 13px; color: #475569;">
                  O link externo da Ficha Cadastral permanece liberado para que o cliente ajuste os dados ou anexe o documento pendente:
                  <br/><a href="{public_ficha_url}" style="color: #0284c7; word-break: break-all;">{public_ficha_url}</a>
                </p>
                <div style="margin: 22px 0; text-align: center;">
                  <a href="{oportunidade_url}" style="display: inline-block; background: #0f172a; color: #ffffff; text-decoration: none; font-weight: bold; padding: 11px 20px; border-radius: 8px;">
                    Abrir Venda Express no Cerberus
                  </a>
                </div>
              </div>
            </div>
            """
            send_direct_system_emails(
                db=db,
                tenant_id=tenant_id,
                recipient_emails=[vendedor_user.email],
                subject=subject,
                body_html=body_html,
                action_key="express_sale.onboarding_rejected_vendedor",
                source_module="analise_clientes",
                source_entity_id=str(budget.id),
                actor_user_id=str(current_user.id),
                actor_user_name=current_user.name,
                background_tasks=background_tasks,
                context={
                    "numero_proposta": num_orc,
                    "cliente": cliente_nome,
                    "vendedor": vendedor_user.name,
                    "analista": current_user.name,
                    "motivo_recusa": clean_motivo,
                    "link_ficha_cadastral": public_ficha_url,
                    "link_oportunidade": oportunidade_url,
                },
            )
        except Exception as exc:
            logger.error(f"[Onboarding] Falha ao enviar e-mail de recusa ao vendedor: {exc}")

    return {
        "success": True,
        "message": "Ficha Cadastral marcada como recusada e vendedor notificado com o motivo.",
        "status": budget.status,
        "onboarding_status": link.status,
    }


def send_express_sale_to_erp(
    db: Session,
    tenant_id: str,
    company_id: str,
    budget_id: UUID,
    current_user: User,
    dia_vencimento: Optional[int] = None,
) -> Dict[str, Any]:
    from src.modules.integrations.inside.service import InsideIntegrationService

    budget = db.query(SalesBudget).filter(
        SalesBudget.id == budget_id,
        SalesBudget.tenant_id == tenant_id
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Venda Express não encontrada.")

    if budget.status not in ("GANHO", "ENVIADO_ERP"):
        raise HTTPException(
            status_code=400,
            detail="A Venda Express só pode ser enviada ao ERP após a proposta estar aprovada e a Ficha Cadastral preenchida e aprovada."
        )

    if not budget.customer_id or not budget.customer or not budget.customer.cnpj:
        raise HTTPException(
            status_code=400,
            detail="O cliente vinculado deve estar com CPF/CNPJ cadastrado antes de enviar ao ERP."
        )

    uid = None
    try:
        uid = UUID(str(current_user.id))
    except Exception:
        uid = None

    old_status = budget.status
    sync_result = InsideIntegrationService.send_sales_budget_to_inside(
        db=db,
        company_id=UUID(str(budget.company_id or company_id)),
        budget_id=budget.id,
        user_id=uid,
        dia_vencimento=dia_vencimento,
    )

    now = datetime.now(timezone.utc)
    budget.status = "ENVIADO_ERP"

    cod_orc = sync_result.get("inside_orcamento_id")
    cod_cli = sync_result.get("inside_cliente_id")
    cod_prosp = sync_result.get("inside_prospect_id")
    ref_cli = f"Cliente #{cod_cli}" if cod_cli else f"Prospect #{cod_prosp}"

    hist = SalesBudgetHistory(
        sales_budget_id=budget.id,
        tenant_id=tenant_id,
        versao=budget.versao or 1,
        status_anterior=old_status,
        status_novo="ENVIADO_ERP",
        usuario_id=str(current_user.id),
        descricao=(
            f"Venda Express enviada ao Inside ERP (Empresa 1 - Stelmat) por {current_user.name}: "
            f"Orçamento CodInterno #{cod_orc} ({ref_cli})."
        ),
        data_movimentacao=now,
    )
    db.add(hist)
    db.add(budget)
    db.commit()
    db.refresh(budget)

    return {
        "success": True,
        "message": sync_result.get("message") or f"Venda Express {budget.numero_orcamento} enviada ao Inside ERP (Orçamento #{cod_orc})!",
        "status": budget.status,
        "inside_orcamento_id": cod_orc,
        "inside_cliente_id": cod_cli,
        "inside_prospect_id": cod_prosp,
        "produtos_enviados": sync_result.get("produtos_enviados", []),
        "servicos_enviados": sync_result.get("servicos_enviados", []),
    }
