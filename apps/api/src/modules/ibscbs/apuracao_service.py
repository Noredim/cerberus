from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
import re
import xml.etree.ElementTree as ET

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from src.modules.companies.models import Company
from src.modules.fiscal.models import FiscalDocument, FiscalDocumentItem
from src.modules.ibscbs.apuracao_models import (
    IbsCbsAssistedDocument,
    IbsCbsAssistedEvent,
    IbsCbsAssistedGuide,
    IbsCbsAssistedGuideItem,
)
from src.modules.ibscbs.calculator_service import load_calendar_rates, load_matrix_rules
from src.modules.suppliers.models import Supplier, SupplierTaxProfile

try:
    from engines.tax_engine.ibscbs_engine import IbsCbsItemInput, calcular_item_ibscbs, _d, _r2
except ModuleNotFoundError:
    from src.modules.ibscbs.ibscbs_engine_core import IbsCbsItemInput, calcular_item_ibscbs, _d, _r2


TOLERANCIA = Decimal("0.02")


def _digits(val: Optional[str]) -> str:
    return re.sub(r"\D", "", val or "")


def _extract_xml_ibscbs_and_crt(xml_raw: Optional[str]) -> Tuple[Optional[str], Decimal, Decimal]:
    if not xml_raw:
        return None, Decimal("0.00"), Decimal("0.00")
    try:
        root = ET.fromstring(xml_raw)
    except Exception:
        return None, Decimal("0.00"), Decimal("0.00")

    crt_xml: Optional[str] = None
    cbs_tot = Decimal("0.00")
    ibs_tot = Decimal("0.00")

    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag == "CRT" and crt_xml is None and el.text:
            crt_xml = el.text.strip()
        elif tag == "vCBS" and el.text:
            # Prefer IBSCBSTot/gCBS/vCBS if present; otherwise sum item vCBS
            pass

    tot_cbs = Decimal("0.00")
    tot_ibs = Decimal("0.00")
    found_tot = False
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag == "IBSCBSTot":
            found_tot = True
            for sub in el.iter():
                stag = sub.tag.split("}")[-1]
                if stag == "vCBS" and sub.text:
                    tot_cbs += _d(sub.text)
                elif stag == "vIBS" and sub.text:
                    tot_ibs += _d(sub.text)
    if found_tot:
        return crt_xml, _r2(tot_cbs), _r2(tot_ibs)

    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag == "IBSCBS":
            for sub in el.iter():
                stag = sub.tag.split("}")[-1]
                if stag == "vCBS" and sub.text:
                    cbs_tot += _d(sub.text)
                elif stag == "vIBS" and sub.text:
                    ibs_tot += _d(sub.text)

    return crt_xml, _r2(cbs_tot), _r2(ibs_tot)


def _resolve_supplier_snapshot(
    db: Session,
    tenant_id: str,
    contraparte_cnpj: str,
    crt_xml: Optional[str],
    dh_emi: Optional[datetime],
) -> Tuple[Dict[str, Any], str]:
    sup = None
    if contraparte_cnpj:
        sup = (
            db.query(Supplier)
            .filter(Supplier.tenant_id == tenant_id, Supplier.cnpj == contraparte_cnpj)
            .first()
        )

    prof = None
    if sup:
        q = db.query(SupplierTaxProfile).filter(
            SupplierTaxProfile.tenant_id == tenant_id,
            SupplierTaxProfile.supplier_id == sup.id,
        )
        if dh_emi:
            d_ref = dh_emi.date()
            prof = (
                q.filter(SupplierTaxProfile.vigencia_inicio <= d_ref)
                .order_by(SupplierTaxProfile.vigencia_inicio.desc())
                .first()
            )
        if not prof:
            prof = q.order_by(SupplierTaxProfile.created_at.desc()).first()

    enq_cerberus = (getattr(prof, "regime_tributario", None) or getattr(prof, "regime_geral", None)) if prof else None
    fonte = (getattr(prof, "fonte", None) or getattr(prof, "fonte_confirmacao", None)) if prof else None
    vigencia = prof.vigencia_inicio.isoformat() if prof and prof.vigencia_inicio else None

    if not enq_cerberus and sup and (sup.simples_optante is not None or sup.simei_optante is not None):
        enq_cerberus = "SIMPLES_NACIONAL" if (sup.simples_optante or sup.simei_optante) else "REGULAR"
        fonte = sup.fonte_confirmacao_ibscbs or "RECEITAWS"
        vigencia = sup.simples_data_opcao.isoformat() if sup.simples_data_opcao else None

    if not fonte:
        fonte = "CADASTRO_FORNECEDOR" if prof else ("XML_NFE" if crt_xml else "NAO_INFORMADO")

    divergencia = False
    if crt_xml in ("1", "2") and enq_cerberus == "REGULAR":
        divergencia = True
    elif crt_xml == "3" and enq_cerberus == "SIMPLES_NACIONAL":
        divergencia = True

    if enq_cerberus:
        codigo = enq_cerberus.upper()
    elif crt_xml in ("1", "2"):
        codigo = "SIMPLES_NACIONAL"
    elif crt_xml == "3":
        codigo = "REGULAR"
    else:
        codigo = "NAO_INFORMADO"

    if divergencia:
        status_perfil = "DIVERGENTE_VALIDAR"
    elif not enq_cerberus and not crt_xml:
        status_perfil = "NAO_INFORMADO"
    elif not enq_cerberus:
        status_perfil = "A_VALIDAR"
    else:
        status_perfil = "VALIDADO"

    snapshot = {
        "crt_xml": crt_xml,
        "enquadramento_cerberus": enq_cerberus,
        "fonte": fonte,
        "vigencia": vigencia,
        "divergencia_perfil": divergencia,
        "status_perfil": status_perfil,
        "supplier_id": str(sup.id) if sup else None,
    }
    return snapshot, codigo


def sync_fiscal_document_to_assisted(
    db: Session,
    fiscal_doc: FiscalDocument,
    commit: bool = False,
) -> int:
    """
    Alimenta ou atualiza a Apuração Assistida a partir de um FiscalDocument da Análise de NF.
    Identifica COMPRA vs VENDA comparando issuer_cnpj e recipient_cnpj com os CNPJs das empresas do tenant.
    Preserva o snapshot histórico do perfil do fornecedor após criado.
    """
    tenant_id = fiscal_doc.tenant_id
    issuer_cnpj = _digits(fiscal_doc.issuer_cnpj)
    recipient_cnpj = _digits(fiscal_doc.recipient_cnpj)

    companies = db.query(Company).filter(Company.tenant_id == tenant_id).all()
    matched: List[Tuple[Company, str]] = []
    for comp in companies:
        c_cnpj = _digits(comp.cnpj)
        if not c_cnpj:
            continue
        if recipient_cnpj == c_cnpj:
            matched.append((comp, "COMPRA"))
        elif issuer_cnpj == c_cnpj:
            matched.append((comp, "VENDA"))

    if not matched:
        return 0

    crt_xml, xml_cbs, xml_ibs = _extract_xml_ibscbs_and_crt(fiscal_doc.xml_raw)
    dt_op = fiscal_doc.dhEmi.date() if fiscal_doc.dhEmi else date.today()
    rates = load_calendar_rates(db, tenant_id, dt_op)
    rules = load_matrix_rules(db, tenant_id)
    items = (
        db.query(FiscalDocumentItem)
        .filter(FiscalDocumentItem.fiscal_document_id == fiscal_doc.id)
        .all()
    )

    touched = 0
    for comp, perspectiva in matched:
        contraparte_cnpj = issuer_cnpj if perspectiva == "COMPRA" else recipient_cnpj
        contraparte_nome = fiscal_doc.issuer_name if perspectiva == "COMPRA" else fiscal_doc.recipient_name

        existing = (
            db.query(IbsCbsAssistedDocument)
            .filter(
                IbsCbsAssistedDocument.tenant_id == tenant_id,
                IbsCbsAssistedDocument.company_id == comp.id,
                IbsCbsAssistedDocument.access_key == fiscal_doc.access_key,
            )
            .first()
        )

        if existing and existing.supplier_profile_snapshot:
            snapshot = existing.supplier_profile_snapshot
            perfil_cod = existing.perfil_tributario_codigo or "NAO_INFORMADO"
        elif perspectiva == "COMPRA":
            snapshot, perfil_cod = _resolve_supplier_snapshot(
                db, tenant_id, contraparte_cnpj, crt_xml, fiscal_doc.dhEmi
            )
        else:
            snapshot = {"crt_xml": crt_xml, "status_perfil": "INAPLICAVEL", "fonte": "VENDA_PROPRIA"}
            perfil_cod = "INAPLICAVEL"

        regime_emit = "REGULAR"
        if perspectiva == "COMPRA" and perfil_cod == "SIMPLES_NACIONAL":
            regime_emit = "SIMPLES_NACIONAL"

        cerb_cbs = Decimal("0.00")
        cerb_ibs = Decimal("0.00")
        cred_est_cbs = Decimal("0.00")
        cred_est_ibs = Decimal("0.00")

        if items:
            tot_vprod = sum((_d(getattr(it, "vProd", 0)) for it in items), Decimal("0.00"))
            sum_item_frete = sum((_d(getattr(it, "vFrete", 0)) for it in items), Decimal("0.00"))
            sum_item_seg = sum((_d(getattr(it, "vSeg", 0)) for it in items), Decimal("0.00"))
            sum_item_desc = sum((_d(getattr(it, "vDesc", 0)) for it in items), Decimal("0.00"))
            sum_item_icms = sum((_d(getattr(it, "vICMS", 0)) for it in items), Decimal("0.00"))
            sum_item_ipi = sum((_d(getattr(it, "vIPI", 0)) for it in items), Decimal("0.00"))
            sum_item_pis = sum((_d(getattr(it, "vPIS", 0)) for it in items), Decimal("0.00"))
            sum_item_cofins = sum((_d(getattr(it, "vCOFINS", 0)) for it in items), Decimal("0.00"))

            hdr_frete = _d(fiscal_doc.vFrete) if sum_item_frete == 0 and _d(fiscal_doc.vFrete) > 0 else Decimal("0.00")
            hdr_seg = _d(fiscal_doc.vSeg) if sum_item_seg == 0 and _d(fiscal_doc.vSeg) > 0 else Decimal("0.00")
            hdr_desc = _d(fiscal_doc.vDesc) if sum_item_desc == 0 and _d(fiscal_doc.vDesc) > 0 else Decimal("0.00")
            hdr_icms = _d(fiscal_doc.vICMS) if sum_item_icms == 0 and _d(fiscal_doc.vICMS) > 0 else Decimal("0.00")
            hdr_ipi = _d(fiscal_doc.vIPI) if sum_item_ipi == 0 and _d(fiscal_doc.vIPI) > 0 else Decimal("0.00")
            hdr_pis = _d(fiscal_doc.vPIS) if sum_item_pis == 0 and _d(fiscal_doc.vPIS) > 0 else Decimal("0.00")
            hdr_cofins = _d(fiscal_doc.vCOFINS) if sum_item_cofins == 0 and _d(fiscal_doc.vCOFINS) > 0 else Decimal("0.00")

            for idx, it in enumerate(items, start=1):
                it_vprod = _d(getattr(it, "vProd", 0))
                ratio = (it_vprod / tot_vprod) if tot_vprod > 0 else Decimal("0.00")
                inp = IbsCbsItemInput(
                    item_id=str(idx),
                    ncm_codigo=getattr(it, "NCM", None),
                    direcao="ENTRADA" if perspectiva == "COMPRA" else "SAIDA",
                    finalidade="REVENDA",
                    regime_emitente=regime_emit,
                    condicao_adquirente="PADRAO",
                    data_fato_gerador=dt_op,
                    valor_mercadoria=it_vprod,
                    frete_fornecedor=_d(getattr(it, "vFrete", 0)) + (hdr_frete * ratio),
                    seguro=_d(getattr(it, "vSeg", 0)) + (hdr_seg * ratio),
                    descontos_incondicionais=_d(getattr(it, "vDesc", 0)) + (hdr_desc * ratio),
                    icms=_d(getattr(it, "vICMS", 0)) + (hdr_icms * ratio),
                    ipi=Decimal("0.00"),
                    pis=_d(getattr(it, "vPIS", 0)) + (hdr_pis * ratio),
                    cofins=_d(getattr(it, "vCOFINS", 0)) + (hdr_cofins * ratio),
                )
                calc = calcular_item_ibscbs(inp, rates, rules)
                c_val = _d(calc["valores"]["cbs"])
                i_val = _d(calc["valores"]["ibs_total"])
                cerb_cbs += c_val
                cerb_ibs += i_val
                if perspectiva == "COMPRA" and calc["gera_credito_ordinario"]:
                    cred_est_cbs += c_val
                    cred_est_ibs += i_val
        else:
            inp = IbsCbsItemInput(
                item_id="1",
                direcao="ENTRADA" if perspectiva == "COMPRA" else "SAIDA",
                finalidade="REVENDA",
                regime_emitente=regime_emit,
                condicao_adquirente="PADRAO",
                data_fato_gerador=dt_op,
                valor_mercadoria=_d(fiscal_doc.vProd or fiscal_doc.vNF),
                frete_fornecedor=_d(fiscal_doc.vFrete),
                seguro=_d(fiscal_doc.vSeg),
                descontos_incondicionais=_d(fiscal_doc.vDesc),
                icms=_d(fiscal_doc.vICMS),
                ipi=Decimal("0.00"),
                pis=_d(fiscal_doc.vPIS),
                cofins=_d(fiscal_doc.vCOFINS),
            )
            calc = calcular_item_ibscbs(inp, rates, rules)
            c_val = _d(calc["valores"]["cbs"])
            i_val = _d(calc["valores"]["ibs_total"])
            cerb_cbs += c_val
            cerb_ibs += i_val
            if perspectiva == "COMPRA" and calc["gera_credito_ordinario"]:
                cred_est_cbs += c_val
                cred_est_ibs += i_val

        cerb_cbs = _r2(cerb_cbs)
        cerb_ibs = _r2(cerb_ibs)
        cred_est_cbs = _r2(cred_est_cbs)
        cred_est_ibs = _r2(cred_est_ibs)

        comp_str = fiscal_doc.competencia or (fiscal_doc.dhEmi.strftime("%Y-%m") if fiscal_doc.dhEmi else None)

        if existing:
            existing.fiscal_document_id = fiscal_doc.id
            existing.nfe_analysis_id = fiscal_doc.nfe_analysis_id
            existing.numero_nf = fiscal_doc.nNF
            existing.serie = fiscal_doc.serie
            existing.dh_emi = fiscal_doc.dhEmi
            existing.competencia = comp_str
            existing.contraparte_cnpj = contraparte_cnpj
            existing.contraparte_nome = contraparte_nome
            existing.xml_cbs = xml_cbs
            existing.xml_ibs = xml_ibs
            existing.cerberus_cbs = cerb_cbs
            existing.cerberus_ibs = cerb_ibs
            existing.credito_estimado_cbs = cred_est_cbs
            existing.credito_estimado_ibs = cred_est_ibs
        else:
            existing = IbsCbsAssistedDocument(
                tenant_id=tenant_id,
                company_id=comp.id,
                fiscal_document_id=fiscal_doc.id,
                nfe_analysis_id=fiscal_doc.nfe_analysis_id,
                access_key=fiscal_doc.access_key,
                numero_nf=fiscal_doc.nNF,
                serie=fiscal_doc.serie,
                dh_emi=fiscal_doc.dhEmi,
                competencia=comp_str,
                perspectiva=perspectiva,
                estabelecimento_cnpj=_digits(comp.cnpj),
                contraparte_cnpj=contraparte_cnpj,
                contraparte_nome=contraparte_nome,
                supplier_profile_snapshot=snapshot,
                perfil_tributario_codigo=perfil_cod,
                xml_cbs=xml_cbs,
                xml_ibs=xml_ibs,
                cerberus_cbs=cerb_cbs,
                cerberus_ibs=cerb_ibs,
                credito_estimado_cbs=cred_est_cbs,
                credito_estimado_ibs=cred_est_ibs,
            )
            db.add(existing)
            db.flush()

            # Vincula eventuais eventos oficiais pré-existentes na fila pelo access_key
            orphan_events = (
                db.query(IbsCbsAssistedEvent)
                .filter(
                    IbsCbsAssistedEvent.tenant_id == tenant_id,
                    IbsCbsAssistedEvent.company_id == comp.id,
                    IbsCbsAssistedEvent.access_key == fiscal_doc.access_key,
                    IbsCbsAssistedEvent.assisted_document_id.is_(None),
                )
                .all()
            )
            for ev in orphan_events:
                ev.assisted_document_id = existing.id
            if orphan_events:
                recalculate_document_conciliation(db, existing)

        touched += 1

    if commit:
        db.commit()
    return touched


def backfill_assisted_documents(db: Session, tenant_id: str) -> Dict[str, int]:
    from src.modules.ibscbs.models import IbsCbsRateCalendar
    from src.modules.ibscbs.seed import seed_ibscbs_official_tables

    if db.query(IbsCbsRateCalendar.id).filter(IbsCbsRateCalendar.tenant_id == tenant_id).first() is None:
        seed_ibscbs_official_tables(db, tenant_id)

    docs = (
        db.query(FiscalDocument)
        .filter(FiscalDocument.tenant_id == tenant_id)
        .order_by(FiscalDocument.created_at.asc())
        .all()
    )
    total_touched = 0
    for doc in docs:
        total_touched += sync_fiscal_document_to_assisted(db, doc, commit=False)
    db.commit()
    return {"fiscal_documents_lidos": len(docs), "registros_atualizados": total_touched}


def recalculate_document_conciliation(db: Session, doc: IbsCbsAssistedDocument) -> None:
    events = (
        db.query(IbsCbsAssistedEvent)
        .filter(IbsCbsAssistedEvent.assisted_document_id == doc.id)
        .all()
    )

    def _agg(esfera: str):
        evs = [e for e in events if e.tributo_esfera == esfera]
        if not evs:
            return None, None, None, None, None, "AGUARDANDO_RETORNO", Decimal("0.00")
        a_apr = Decimal("0.00")
        disp = Decimal("0.00")
        util = Decimal("0.00")
        deb_ab = Decimal("0.00")
        deb_ex = Decimal("0.00")
        for e in evs:
            v = _d(e.valor)
            tm = (e.tipo_movimento or "").upper()
            if tm == "CREDITO_A_APROPRIAR":
                a_apr += v
            elif tm == "CREDITO_DISPONIVEL":
                disp += v
            elif tm == "APROPRIACAO":
                a_apr = max(Decimal("0.00"), a_apr - v)
                disp += v
            elif tm == "UTILIZACAO":
                disp = max(Decimal("0.00"), disp - v)
                util += v
            elif tm == "DEBITO":
                deb_ab += v
            elif tm in ("EXTINCAO", "RECOLHIMENTO_ADQUIRENTE"):
                deb_ab = max(Decimal("0.00"), deb_ab - v)
                deb_ex += v
            elif tm == "CANCELAMENTO":
                deb_ab = max(Decimal("0.00"), deb_ab - v)
                a_apr = max(Decimal("0.00"), a_apr - v)

        oficial_ref = (a_apr + disp + util) if doc.perspectiva == "COMPRA" else (deb_ab + deb_ex)
        cerb_ref = _d(doc.cerberus_cbs if esfera == "CBS" else doc.cerberus_ibs)
        diff = _r2(abs(oficial_ref - cerb_ref))
        sit = "DIVERGENTE" if diff > TOLERANCIA else "CONCILIADA"
        return _r2(a_apr), _r2(disp), _r2(util), _r2(deb_ab), _r2(deb_ex), sit, diff

    c_apr, c_disp, c_util, c_deb_ab, c_deb_ex, c_sit, c_diff = _agg("CBS")
    i_apr, i_disp, i_util, i_deb_ab, i_deb_ex, i_sit, i_diff = _agg("IBS")

    doc.cbs_oficial_a_apropriar = c_apr
    doc.cbs_oficial_disponivel = c_disp
    doc.cbs_oficial_utilizado = c_util
    doc.cbs_debito_aberto = c_deb_ab
    doc.cbs_debito_extinto = c_deb_ex
    doc.cbs_situacao_oficial = c_sit
    doc.valor_divergente_cbs = c_diff

    doc.ibs_oficial_a_apropriar = i_apr
    doc.ibs_oficial_disponivel = i_disp
    doc.ibs_oficial_utilizado = i_util
    doc.ibs_debito_aberto = i_deb_ab
    doc.ibs_debito_extinto = i_deb_ex
    doc.ibs_situacao_oficial = i_sit
    doc.valor_divergente_ibs = i_diff

    if c_sit == "DIVERGENTE" or i_sit == "DIVERGENTE":
        doc.conciliacao_status = "DIVERGENTE"
    elif c_sit == "AGUARDANDO_RETORNO" and i_sit == "AGUARDANDO_RETORNO":
        doc.conciliacao_status = "AGUARDANDO_RETORNO"
    elif c_sit == "CONCILIADA" and i_sit == "CONCILIADA":
        doc.conciliacao_status = "CONCILIADA"
    else:
        doc.conciliacao_status = "PARCIAL_CONCILIADA"

    latest_dt = max((e.data_evento or e.created_at for e in events), default=None)
    if latest_dt:
        doc.ultima_atualizacao_oficial_em = latest_dt
    doc.sync_status = "ATUALIZADA" if events else doc.sync_status
