import re
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Dict, Any, Tuple
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from src.modules.sales_budgets.models import SalesBudget, SalesBudgetHistory, CustomerOnboardingLink, RentalBudgetItem
from src.modules.users.models import User
from src.modules.document_templates import service as doc_template_service
from src.modules.document_templates.schemas import DocumentRenderRequest
from src.modules.companies.router import resolve_document_template_for_user
from src.modules.messaging.service import render_template, send_commercial_proposal_email
from src.modules.messaging import whatsapp_service

logger = logging.getLogger(__name__)


def _fmt_brl(val: Any) -> str:
    try:
        num = float(val or 0)
    except Exception:
        num = 0.0
    formatted = f"{num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def _resolve_vendedor_display_name(db: Session, budget: SalesBudget, fallback_user: User) -> Tuple[str, Optional[str]]:
    if budget.vendedor:
        uid = str(budget.vendedor.user_id) if getattr(budget.vendedor, "user_id", None) else None
        name = getattr(budget.vendedor, "name", None) or getattr(budget.vendedor, "nome", None)
        if not name and uid:
            u = db.query(User).filter(User.id == uid).first()
            if u:
                name = u.name
        return (name or fallback_user.name, uid)
    if getattr(budget, "vendedor_id", None):
        u = db.query(User).filter(User.id == str(budget.vendedor_id)).first()
        if u:
            return (u.name, str(u.id))
    return (fallback_user.name, str(fallback_user.id))


def build_proposal_html_documents(rendered_html: str, doc_title: str) -> Tuple[str, str]:
    """
    Returns (preview_iframe_html, weasyprint_pdf_html) preserving cover page full-bleed
    on page 1 (when present) and A4 layout with margins on subsequent pages.
    """
    cover_regex = re.compile(r'(<div class="proposal-cover-page">[\s\S]*?</div>)', re.IGNORECASE)
    cover_match = cover_regex.search(rendered_html or "")
    has_cover = bool(cover_match)
    cover_html = cover_match.group(1) if cover_match else ""
    body_html = cover_regex.sub("", rendered_html or "", count=1) if cover_match else (rendered_html or "")

    # 1. Clean responsive preview HTML for modal iframe
    cover_sheet_preview = f'<div class="a4-cover-sheet">{cover_html}</div>' if has_cover else ""
    preview_doc = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <title>{doc_title}</title>
  <style>
    @media print {{
      @page {{ size: A4 portrait; margin: 15mm; }}
      {"@page :first { size: A4 portrait; margin: 0mm !important; }" if has_cover else ""}
      html, body {{
        margin: 0 !important;
        padding: 0 !important;
        background: #ffffff !important;
        -webkit-print-color-adjust: exact !important;
        print-color-adjust: exact !important;
      }}
      .doc-viewport {{ margin: 0 !important; padding: 0 !important; display: block !important; background: transparent !important; }}
      .a4-cover-sheet {{
        box-shadow: none !important; margin: 0 !important; width: 100% !important;
        page-break-after: always !important; break-after: page !important;
      }}
      .a4-sheet {{
        box-shadow: none !important; margin: 0 !important; width: 100% !important;
        max-width: 100% !important; min-height: auto !important; padding: 0 !important;
        border: none !important; border-radius: 0 !important;
      }}
    }}
    body {{
      font-family: system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif;
      margin: 0;
      padding: 0;
      background: #e2e8f0;
      color: #0f172a;
    }}
    .doc-viewport {{
      padding: 20px 16px 36px;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 20px;
    }}
    .a4-cover-sheet {{
      width: 210mm;
      height: 297mm;
      background: #ffffff;
      box-shadow: 0 8px 24px rgba(15, 23, 42, 0.16);
      border-radius: 4px;
      box-sizing: border-box;
      overflow: hidden;
    }}
    .a4-sheet {{
      width: 210mm;
      min-height: 297mm;
      background: #ffffff;
      box-shadow: 0 8px 24px rgba(15, 23, 42, 0.16);
      border-radius: 4px;
      box-sizing: border-box;
      padding: 18mm 15mm;
    }}
  </style>
</head>
<body>
  <div class="doc-viewport">
    {cover_sheet_preview}
    <div class="a4-sheet">{body_html}</div>
  </div>
</body>
</html>"""

    # 2. Dedicated WeasyPrint A4 HTML
    cover_block_pdf = f'<div class="pdf-cover-wrapper">{cover_html}</div>' if has_cover else ""
    pdf_doc = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <title>{doc_title}</title>
  <style>
    @page {{
      size: A4 portrait;
      margin: 15mm 15mm 15mm 15mm;
    }}
    {"@page cover_page { size: A4 portrait; margin: 0mm; }" if has_cover else ""}
    html, body {{
      margin: 0;
      padding: 0;
      font-family: DejaVu Sans, Liberation Sans, Arial, sans-serif;
      color: #0f172a;
      background: #ffffff;
    }}
    .pdf-cover-wrapper {{
      page: cover_page;
      width: 210mm;
      height: 297mm;
      overflow: hidden;
      page-break-after: always;
      break-after: page;
    }}
    .pdf-body-wrapper {{
      width: 100%;
    }}
  </style>
</head>
<body>
  {cover_block_pdf}
  <div class="pdf-body-wrapper">{body_html}</div>
</body>
</html>"""

    return preview_doc, pdf_doc


def render_express_proposal_bundle(
    db: Session,
    tenant_id: str,
    company_id: str,
    budget_id: UUID,
    current_user: User,
) -> Dict[str, Any]:
    budget = (
        db.query(SalesBudget)
        .options(
            joinedload(SalesBudget.customer),
            joinedload(SalesBudget.company),
            joinedload(SalesBudget.sales_team),
            joinedload(SalesBudget.vendedor),
            joinedload(SalesBudget.forma_pagamento),
            joinedload(SalesBudget.items),
            joinedload(SalesBudget.rental_items).joinedload(RentalBudgetItem.opportunity_kit),
            joinedload(SalesBudget.approvals),
        )
        .filter(
            SalesBudget.id == budget_id,
            SalesBudget.tenant_id == tenant_id,
        )
        .first()
    )
    if not budget:
        raise HTTPException(status_code=404, detail="Venda Express não encontrada.")

    if budget.status == "EM_APROVACAO_INTERNA":
        raise HTTPException(
            status_code=400,
            detail="Esta venda possui margem especial pendente e requer autorização da Gerência por senha antes de emitir a proposta.",
        )

    eff_company_id = str(budget.company_id or company_id)
    vendedor_nome, vendedor_user_id = _resolve_vendedor_display_name(db, budget, current_user)

    rule_info = resolve_document_template_for_user(
        company_id=UUID(eff_company_id),
        tipo_documento="PROPOSTA_COMERCIAL",
        sales_team_id=budget.sales_team_id,
        user_id=vendedor_user_id or str(current_user.id),
        db=db,
        current_user=current_user,
    )
    template_id = rule_info.get("document_template_id") if rule_info else None
    if not template_id or rule_info.get("resolved_by") == "NONE":
        raise HTTPException(
            status_code=404,
            detail="NO_DOCUMENT_RULE: Nenhum modelo vigente de Proposta Comercial está vinculado a esta Equipe de Vendas ou Empresa.",
        )

    original_status = budget.status
    try:
        rendered_html = doc_template_service.render_template(
            db=db,
            tenant_id=tenant_id,
            company_id=eff_company_id,
            template_id=str(template_id),
            request=DocumentRenderRequest(oportunidade_id=str(budget.id)),
            user_id=str(current_user.id),
        )
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))

    # Preserva o status original durante preview ou geração isolada de PDF
    # (o avanço para EM_APROVACAO_CLIENTE ocorre apenas no envio efetivo ao cliente)
    if budget.status != original_status:
        budget.status = original_status
        db.add(budget)
        db.commit()
        db.refresh(budget)

    num_orc = budget.numero_orcamento or str(budget.id)[:8]
    safe_num = re.sub(r"[^a-zA-Z0-9_-]", "_", num_orc)
    filename = f"Proposta_Comercial_{safe_num}.pdf"
    doc_title = f"Proposta Comercial - {num_orc}"

    preview_html, pdf_html = build_proposal_html_documents(rendered_html, doc_title)

    # Calculate totals summary strictly separated by Kit Contract Type:
    # - VENDA_EQUIPAMENTOS -> Venda (única)
    # - INSTALACAO         -> Instalação (única, separada de recorrência)
    # - LOCACAO / COMODATO -> Recorrência Mensal (/mês) + eventual Instalação separada
    total_venda = sum((Decimal(str(it.total_venda or 0)) for it in (budget.items or [])), Decimal("0.00"))
    total_instalacao = Decimal("0.00")
    total_mensal = Decimal("0.00")

    for ri in (budget.rental_items or []):
        ri_unit = Decimal(str(ri.valor_mensal if ri.valor_mensal is not None else (getattr(ri, "kit_valor_mensal", 0) or 0)))
        ri_qty = Decimal(str(ri.quantidade or 1))
        ri_total = ri_unit * ri_qty
        kit_obj = getattr(ri, "opportunity_kit", None)
        tipo_kit = (
            getattr(ri, "tipo_contrato_kit", None)
            or (getattr(kit_obj, "tipo_contrato", None) if kit_obj else None)
            or ""
        ).upper()
        is_inst = bool(getattr(ri, "is_kit_instalacao", False)) or tipo_kit == "INSTALACAO"

        if tipo_kit == "VENDA_EQUIPAMENTOS":
            total_venda += ri_total
        elif is_inst:
            total_instalacao += ri_total
        else:
            total_mensal += ri_total
            # Se o kit de locação/comodato tiver instalação não embutida na mensalidade, soma em Instalação
            if not bool(getattr(kit_obj, "instalacao_inclusa", False)):
                inst_extra = Decimal(str(getattr(ri, "valor_instalacao_item", None) or getattr(ri, "kit_vlr_instal_calc", None) or 0))
                if inst_extra > 0:
                    total_instalacao += inst_extra * ri_qty

    parts_total = []
    if total_venda > 0:
        parts_total.append(f"{_fmt_brl(total_venda)} (Venda)")
    if total_instalacao > 0:
        parts_total.append(f"{_fmt_brl(total_instalacao)} (Instalação)")
    if total_mensal > 0:
        parts_total.append(f"{_fmt_brl(total_mensal)}/mês (Recorrência)")
    valor_total_str = " + ".join(parts_total) if parts_total else _fmt_brl(0)

    cliente_nome = (
        (budget.customer.razao_social or budget.customer.nome_fantasia)
        if budget.customer
        else (budget.cliente_nome_avulso or "Cliente")
    )
    equipe_nome = (
        budget.sales_team.nome
        if budget.sales_team
        else (
            (budget.company.nome_fantasia or budget.company.razao_social)
            if budget.company
            else "Comercial"
        )
    )
    empresa_nome = (
        (budget.company.nome_fantasia or budget.company.razao_social)
        if budget.company
        else equipe_nome
    )
    fp_obj = getattr(budget, "forma_pagamento", None)
    forma_pag_nome = (
        (getattr(fp_obj, "descricao", None) or getattr(fp_obj, "nome", None))
        if fp_obj
        else "A combinar"
    )

    # Default contacts from latest onboarding link or customer record
    last_link = (
        db.query(CustomerOnboardingLink)
        .filter(CustomerOnboardingLink.sales_budget_id == budget.id)
        .order_by(CustomerOnboardingLink.created_at.desc())
        .first()
    )
    default_whatsapp = (
        (last_link.recipient_whatsapp if last_link and last_link.recipient_whatsapp else None)
        or (budget.customer.telefone if budget.customer and getattr(budget.customer, "telefone", None) else None)
        or ""
    )
    default_email = (
        (last_link.recipient_email if last_link and last_link.recipient_email else None)
        or (budget.customer.email if budget.customer and getattr(budget.customer, "email", None) else None)
        or ""
    )

    return {
        "budget": budget,
        "numero_proposta": num_orc,
        "filename": filename,
        "template_id": str(template_id),
        "template_nome": rule_info.get("template_nome") or "Proposta Comercial",
        "preview_html": preview_html,
        "pdf_html": pdf_html,
        "default_whatsapp": default_whatsapp,
        "default_email": default_email,
        "context": {
            "cliente": cliente_nome,
            "numero_proposta": num_orc,
            "vendedor": vendedor_nome,
            "equipe_venda": equipe_nome,
            "empresa": empresa_nome,
            "valor_venda": _fmt_brl(total_venda) if total_venda > 0 else "R$ 0,00",
            "valor_instalacao": _fmt_brl(total_instalacao) if total_instalacao > 0 else "R$ 0,00",
            "valor_mensal": f"{_fmt_brl(total_mensal)}/mês" if total_mensal > 0 else "R$ 0,00",
            "has_venda": bool(total_venda > 0),
            "has_instalacao": bool(total_instalacao > 0),
            "has_recorrencia": bool(total_mensal > 0),
            "valor_total": valor_total_str,
            "resumo_comercial": valor_total_str,
            "forma_pagamento": forma_pag_nome,
            "observacoes": (budget.observacoes or "").strip(),
        },
    }


def generate_express_proposal_pdf_bytes(
    db: Session,
    tenant_id: str,
    company_id: str,
    budget_id: UUID,
    current_user: User,
) -> Tuple[bytes, str, Dict[str, Any]]:
    import weasyprint

    bundle = render_express_proposal_bundle(
        db=db,
        tenant_id=tenant_id,
        company_id=company_id,
        budget_id=budget_id,
        current_user=current_user,
    )
    pdf_bytes = weasyprint.HTML(string=bundle["pdf_html"], base_url="/app/").write_pdf()
    return pdf_bytes, bundle["filename"], bundle


def serialize_proposal_delivery(db: Optional[Session], budget_id: Any) -> Optional[Dict[str, Any]]:
    """
    Consolida o status em tempo real de entrega e leitura da Proposta Comercial
    enviada ao cliente (WhatsApp + E-mail com rastreamento de abertura e bounce IMAP).
    """
    if db is None or not budget_id:
        return None

    from src.modules.messaging.models import WhatsAppLog, EmailLog

    b_str = str(budget_id)
    wa_logs = (
        db.query(WhatsAppLog)
        .filter(
            WhatsAppLog.source_entity_id == b_str,
            WhatsAppLog.action_key == "express_sale.send_proposal",
        )
        .order_by(WhatsAppLog.created_at.desc())
        .all()
    )
    em_logs = (
        db.query(EmailLog)
        .filter(
            EmailLog.source_entity_id == b_str,
            EmailLog.action_key == "express_sale.send_proposal",
        )
        .order_by(EmailLog.created_at.desc())
        .all()
    )

    if not wa_logs and not em_logs:
        return None

    wa_delivery = None
    if wa_logs:
        wl = wa_logs[0]
        wa_delivery = {
            "log_id": wl.id,
            "status": wl.status,
            "delivery_status": getattr(wl, "delivery_status", None) or wl.status,
            "recipient_phone": wl.recipient_phone,
            "error_message": wl.error_message,
            "sent_at": wl.sent_at.isoformat() if wl.sent_at else (wl.created_at.isoformat() if wl.created_at else None),
            "delivered_at": wl.delivered_at.isoformat() if getattr(wl, "delivered_at", None) else None,
            "read_at": wl.read_at.isoformat() if getattr(wl, "read_at", None) else None,
            "requested_by": wl.requested_by_user_name,
        }

    em_delivery = None
    if em_logs:
        el = em_logs[0]
        st_val = el.status.value if hasattr(el.status, "value") else str(el.status)
        em_delivery = {
            "log_id": el.id,
            "status": st_val,
            "recipient_email": el.recipient_email,
            "sender_email": el.sender_email,
            "error_message": el.error_message,
            "sent_at": el.sent_at.isoformat() if el.sent_at else (el.created_at.isoformat() if el.created_at else None),
            "first_opened_at": el.first_opened_at.isoformat() if getattr(el, "first_opened_at", None) else None,
            "last_opened_at": el.last_opened_at.isoformat() if getattr(el, "last_opened_at", None) else None,
            "open_count": int(getattr(el, "open_count", 0) or 0),
            "requested_by": el.requested_by_user_name,
        }

    # Determinar último disparo e status de leitura pelo cliente
    candidates_sent = []
    if wa_logs:
        candidates_sent.append((wa_logs[0].sent_at or wa_logs[0].created_at, wa_logs[0].requested_by_user_name))
    if em_logs:
        candidates_sent.append((em_logs[0].sent_at or em_logs[0].created_at, em_logs[0].requested_by_user_name))
    candidates_sent = [(dt, nm) for dt, nm in candidates_sent if dt is not None]
    candidates_sent.sort(key=lambda x: x[0], reverse=True)

    last_sent_at = candidates_sent[0][0].isoformat() if candidates_sent else None
    last_sent_by = candidates_sent[0][1] if candidates_sent else None

    wa_read_at = next((w.read_at for w in wa_logs if getattr(w, "read_at", None)), None)
    wa_is_read = bool(wa_read_at or any((getattr(w, "delivery_status", "") or "").upper() == "READ" for w in wa_logs))
    em_first_open = next((e.first_opened_at for e in em_logs if getattr(e, "first_opened_at", None)), None)
    em_open_total = sum(int(getattr(e, "open_count", 0) or 0) for e in em_logs)
    em_is_read = bool(em_open_total > 0 or em_first_open)

    read_dates = [d for d in (wa_read_at, em_first_open) if d is not None]
    read_dates.sort()
    first_read_at = read_dates[0].isoformat() if read_dates else None

    return {
        "has_dispatches": True,
        "total_dispatches": len(wa_logs) + len(em_logs),
        "whatsapp_count": len(wa_logs),
        "email_count": len(em_logs),
        "last_sent_at": last_sent_at,
        "last_sent_by": last_sent_by,
        "is_read_by_client": bool(wa_is_read or em_is_read),
        "wa_is_read": wa_is_read,
        "email_is_read": em_is_read,
        "email_open_count": em_open_total,
        "first_read_at": first_read_at,
        "whatsapp_delivery": wa_delivery,
        "email_delivery": em_delivery,
    }


def dispatch_express_proposal_to_client(
    db: Session,
    tenant_id: str,
    company_id: str,
    budget_id: UUID,
    current_user: User,
    send_whatsapp: bool,
    recipient_whatsapp: Optional[str],
    send_email: bool,
    recipient_email: Optional[str],
    resumo_comercial: Optional[str] = None,
    custom_note: Optional[str] = None,
    frontend_origin: Optional[str] = None,
    background_tasks: Any = None,
) -> Dict[str, Any]:
    clean_phone = (recipient_whatsapp or "").strip()
    clean_email = (recipient_email or "").strip()

    if not send_whatsapp and not send_email:
        raise HTTPException(
            status_code=400,
            detail="Selecione ao menos um canal de envio (WhatsApp e/ou E-mail).",
        )
    if send_whatsapp and len(re.sub(r"\D", "", clean_phone)) < 10:
        raise HTTPException(
            status_code=400,
            detail="Informe um número de WhatsApp válido com DDD (ex: 65 99999-9999).",
        )
    if send_email and (not clean_email or "@" not in clean_email):
        raise HTTPException(
            status_code=400,
            detail="Informe um endereço de e-mail válido para o cliente.",
        )

    pdf_bytes, filename, bundle = generate_express_proposal_pdf_bytes(
        db=db,
        tenant_id=tenant_id,
        company_id=company_id,
        budget_id=budget_id,
        current_user=current_user,
    )

    budget: SalesBudget = bundle["budget"]
    ctx = dict(bundle["context"])
    resumo_clean = (resumo_comercial or "").strip()
    if resumo_clean:
        ctx["valor_total"] = resumo_clean
        ctx["resumo_comercial"] = resumo_clean
    note_clean = (custom_note or "").strip()
    if note_clean:
        ctx["observacoes"] = note_clean

    whatsapp_result = None
    email_result = None

    if send_whatsapp:
        wa_cfg = whatsapp_service.get_or_create_whatsapp_config(db, tenant_id)
        tpl = getattr(wa_cfg, "proposal_message_template", None) or whatsapp_service.DEFAULT_WHATSAPP_PROPOSAL_TEMPLATE
        wa_caption = render_template(tpl, ctx)
        if note_clean and "{{observacoes}}" not in tpl:
            wa_caption = f"{wa_caption}\n\n📝 *Observação:* {note_clean}"

        whatsapp_result = whatsapp_service.send_whatsapp_message(
            db=db,
            tenant_id=tenant_id,
            recipient_phone=clean_phone,
            message_body=wa_caption,
            action_key="express_sale.send_proposal",
            source_module="vendas_express",
            source_entity_id=str(budget.id),
            user=current_user,
            document_bytes=pdf_bytes,
            document_filename=filename,
            document_mimetype="application/pdf",
        )

    if send_email:
        import html as html_lib
        email_ctx = dict(ctx)
        if resumo_clean:
            email_ctx["valor_total"] = html_lib.escape(resumo_clean).replace("\n", "<br/>")
            email_ctx["resumo_comercial"] = email_ctx["valor_total"]
        from src.modules.sales_budgets.onboarding_service import _normalize_frontend_origin
        resolved_origin = _normalize_frontend_origin(frontend_origin)
        email_result = send_commercial_proposal_email(
            db=db,
            tenant_id=tenant_id,
            recipient_email=clean_email,
            context=email_ctx,
            pdf_bytes=pdf_bytes,
            pdf_filename=filename,
            source_entity_id=str(budget.id),
            user=current_user,
            background_tasks=background_tasks,
            tracking_origin=resolved_origin,
        )

    wa_ok = bool(whatsapp_result and whatsapp_result.get("sent"))
    em_ok = bool(email_result and email_result.get("dispatched"))
    any_succeeded = wa_ok or em_ok

    if any_succeeded:
        # Enrich empty customer contact fields non-destructively
        if budget.customer:
            if wa_ok and clean_phone and not getattr(budget.customer, "telefone", None):
                budget.customer.telefone = clean_phone
            if em_ok and clean_email and not getattr(budget.customer, "email", None):
                budget.customer.email = clean_email
            db.add(budget.customer)

        old_status = budget.status
        if budget.status in ("EM_LANCAMENTO", "APROVADO", "RETORNADO_VENDEDOR"):
            budget.status = "EM_APROVACAO_CLIENTE"

        sent_channels = []
        if wa_ok:
            sent_channels.append(f"WhatsApp ({whatsapp_result.get('recipient_phone') or clean_phone})")
        if em_ok:
            sender_info = f" [remetente {email_result.get('sender_email')}]" if email_result.get("sender_email") else ""
            sent_channels.append(f"E-mail ({clean_email}{sender_info})")

        hist = SalesBudgetHistory(
            sales_budget_id=budget.id,
            tenant_id=tenant_id,
            versao=budget.versao or 1,
            status_anterior=old_status,
            status_novo=budget.status,
            usuario_id=str(current_user.id),
            descricao=(
                f"Proposta Comercial ({filename}) enviada ao cliente por {current_user.name} via "
                + " e ".join(sent_channels)
                + "."
            ),
            data_movimentacao=datetime.now(timezone.utc),
        )
        db.add(budget)
        db.add(hist)
        db.commit()
        db.refresh(budget)

    return {
        "success": any_succeeded,
        "status": budget.status,
        "filename": filename,
        "whatsapp_dispatch": whatsapp_result,
        "email_dispatch": email_result,
        "proposal_delivery": serialize_proposal_delivery(db, budget.id),
        "message": (
            "Proposta Comercial enviada com sucesso ao cliente!"
            if any_succeeded
            else "Não foi possível concluir o envio da proposta nos canais selecionados."
        ),
    }
