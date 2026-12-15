from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from src.modules.ibscbs.apuracao_models import (
    IbsCbsAssistedDocument,
    IbsCbsAssistedEvent,
    IbsCbsAssistedGuide,
    IbsCbsAssistedGuideItem,
    IbsCbsSyncJob,
)
from src.modules.ibscbs.apuracao_service import recalculate_document_conciliation

try:
    from engines.tax_engine.ibscbs_engine import _d, _r2
except ModuleNotFoundError:
    from src.modules.ibscbs.ibscbs_engine_core import _d, _r2


def _apply_doc_filters(
    q,
    estabelecimento_cnpj: Optional[str] = None,
    competencia: Optional[str] = None,
    perspectiva: Optional[str] = None,
    contraparte_cnpj: Optional[str] = None,
    perfil_tributario: Optional[str] = None,
    situacao: Optional[str] = None,
    busca: Optional[str] = None,
    quick_filter: Optional[str] = None,
):
    if estabelecimento_cnpj:
        q = q.filter(IbsCbsAssistedDocument.estabelecimento_cnpj == estabelecimento_cnpj)
    if competencia:
        q = q.filter(IbsCbsAssistedDocument.competencia == competencia)
    if perspectiva and perspectiva.upper() in ("COMPRA", "VENDA"):
        q = q.filter(IbsCbsAssistedDocument.perspectiva == perspectiva.upper())
    if contraparte_cnpj:
        q = q.filter(IbsCbsAssistedDocument.contraparte_cnpj == contraparte_cnpj)
    if perfil_tributario:
        q = q.filter(IbsCbsAssistedDocument.perfil_tributario_codigo == perfil_tributario.upper())
    if situacao:
        q = q.filter(IbsCbsAssistedDocument.conciliacao_status == situacao.upper())
    if quick_filter:
        qf = quick_filter.upper()
        if qf == "PENDENTES":
            q = q.filter(IbsCbsAssistedDocument.conciliacao_status.in_(["AGUARDANDO_RETORNO", "DIVERGENTE", "PARCIAL_CONCILIADA"]))
        elif qf == "DIVERGENTES":
            q = q.filter(IbsCbsAssistedDocument.conciliacao_status == "DIVERGENTE")
        elif qf == "SEM_RETORNO":
            q = q.filter(IbsCbsAssistedDocument.conciliacao_status == "AGUARDANDO_RETORNO")
    if busca and busca.strip():
        term = f"%{busca.strip()}%"
        q = q.filter(
            or_(
                IbsCbsAssistedDocument.numero_nf.ilike(term),
                IbsCbsAssistedDocument.serie.ilike(term),
                IbsCbsAssistedDocument.access_key.ilike(term),
                IbsCbsAssistedDocument.contraparte_nome.ilike(term),
                IbsCbsAssistedDocument.contraparte_cnpj.ilike(term),
            )
        )
    return q


def _serialize_doc_row(d: IbsCbsAssistedDocument) -> Dict[str, Any]:
    snap = d.supplier_profile_snapshot or {}
    return {
        "id": str(d.id),
        "fiscal_document_id": str(d.fiscal_document_id),
        "nfe_analysis_id": str(d.nfe_analysis_id) if d.nfe_analysis_id else None,
        "access_key": d.access_key,
        "numero_nf": d.numero_nf,
        "serie": d.serie,
        "dh_emi": d.dh_emi.isoformat() if d.dh_emi else None,
        "competencia": d.competencia,
        "perspectiva": d.perspectiva,
        "estabelecimento_cnpj": d.estabelecimento_cnpj,
        "contraparte_cnpj": d.contraparte_cnpj,
        "contraparte_nome": d.contraparte_nome,
        "perfil_tributario_codigo": d.perfil_tributario_codigo,
        "supplier_profile_snapshot": snap,
        "xml_cbs": float(d.xml_cbs or 0),
        "xml_ibs": float(d.xml_ibs or 0),
        "cerberus_cbs": float(d.cerberus_cbs or 0),
        "cerberus_ibs": float(d.cerberus_ibs or 0),
        "credito_estimado_cbs": float(d.credito_estimado_cbs or 0),
        "credito_estimado_ibs": float(d.credito_estimado_ibs or 0),
        "cbs_oficial_a_apropriar": float(d.cbs_oficial_a_apropriar) if d.cbs_oficial_a_apropriar is not None else None,
        "cbs_oficial_disponivel": float(d.cbs_oficial_disponivel) if d.cbs_oficial_disponivel is not None else None,
        "cbs_oficial_utilizado": float(d.cbs_oficial_utilizado) if d.cbs_oficial_utilizado is not None else None,
        "cbs_debito_aberto": float(d.cbs_debito_aberto) if d.cbs_debito_aberto is not None else None,
        "cbs_debito_extinto": float(d.cbs_debito_extinto) if d.cbs_debito_extinto is not None else None,
        "ibs_oficial_a_apropriar": float(d.ibs_oficial_a_apropriar) if d.ibs_oficial_a_apropriar is not None else None,
        "ibs_oficial_disponivel": float(d.ibs_oficial_disponivel) if d.ibs_oficial_disponivel is not None else None,
        "ibs_oficial_utilizado": float(d.ibs_oficial_utilizado) if d.ibs_oficial_utilizado is not None else None,
        "ibs_debito_aberto": float(d.ibs_debito_aberto) if d.ibs_debito_aberto is not None else None,
        "ibs_debito_extinto": float(d.ibs_debito_extinto) if d.ibs_debito_extinto is not None else None,
        "sync_status": d.sync_status,
        "cbs_situacao_oficial": d.cbs_situacao_oficial,
        "ibs_situacao_oficial": d.ibs_situacao_oficial,
        "conciliacao_status": d.conciliacao_status,
        "valor_divergente_cbs": float(d.valor_divergente_cbs or 0),
        "valor_divergente_ibs": float(d.valor_divergente_ibs or 0),
        "cobertura_incompleta": d.cobertura_incompleta,
        "ultima_atualizacao_oficial_em": d.ultima_atualizacao_oficial_em.isoformat() if d.ultima_atualizacao_oficial_em else None,
        "ultima_sincronizacao_em": d.ultima_sincronizacao_em.isoformat() if d.ultima_sincronizacao_em else None,
        "ultimo_erro_sync": d.ultimo_erro_sync,
    }


def get_overview(
    db: Session,
    tenant_id: str,
    company_id: UUID,
    tributo: str = "CBS",
    estabelecimento_cnpj: Optional[str] = None,
    competencia: Optional[str] = None,
    perspectiva: Optional[str] = None,
    contraparte_cnpj: Optional[str] = None,
    perfil_tributario: Optional[str] = None,
    situacao: Optional[str] = None,
    busca: Optional[str] = None,
) -> Dict[str, Any]:
    trib = tributo.upper() if tributo.upper() in ("CBS", "IBS") else "CBS"
    q = db.query(IbsCbsAssistedDocument).filter(
        IbsCbsAssistedDocument.tenant_id == tenant_id,
        IbsCbsAssistedDocument.company_id == company_id,
    )
    q = _apply_doc_filters(
        q,
        estabelecimento_cnpj=estabelecimento_cnpj,
        competencia=competencia,
        perspectiva=perspectiva,
        contraparte_cnpj=contraparte_cnpj,
        perfil_tributario=perfil_tributario,
        situacao=situacao,
        busca=busca,
    )
    docs = q.all()

    is_cbs = trib == "CBS"
    fonte_oficial = "Receita Federal (CBS)" if is_cbs else "CGIBS (IBS)"

    def _sum_opt(attr: str):
        vals = [getattr(d, attr) for d in docs if getattr(d, attr) is not None]
        if not vals:
            return None, 0
        return float(_r2(sum((_d(v) for v in vals), Decimal("0.00")))), len(vals)

    disp_val, disp_cnt = _sum_opt("cbs_oficial_disponivel" if is_cbs else "ibs_oficial_disponivel")
    apr_val, apr_cnt = _sum_opt("cbs_oficial_a_apropriar" if is_cbs else "ibs_oficial_a_apropriar")
    util_val, util_cnt = _sum_opt("cbs_oficial_utilizado" if is_cbs else "ibs_oficial_utilizado")
    deb_ab_val, deb_ab_cnt = _sum_opt("cbs_debito_aberto" if is_cbs else "ibs_debito_aberto")
    deb_ex_val, deb_ex_cnt = _sum_opt("cbs_debito_extinto" if is_cbs else "ibs_debito_extinto")

    sem_ret_compras = [
        d for d in docs
        if d.perspectiva == "COMPRA"
        and (d.cbs_situacao_oficial if is_cbs else d.ibs_situacao_oficial) == "AGUARDANDO_RETORNO"
    ]
    cred_est_sem_ret = float(
        _r2(sum((_d(d.credito_estimado_cbs if is_cbs else d.credito_estimado_ibs) for d in sem_ret_compras), Decimal("0.00")))
    )

    # Guias contadas uma única vez por guia (independentemente de quantas notas compõem a guia)
    gq = db.query(IbsCbsAssistedGuide).filter(
        IbsCbsAssistedGuide.tenant_id == tenant_id,
        IbsCbsAssistedGuide.company_id == company_id,
        IbsCbsAssistedGuide.tributo_esfera == trib,
    )
    if competencia:
        gq = gq.filter(IbsCbsAssistedGuide.competencia == competencia)
    guides = gq.all()
    guias_aguard = [g for g in guides if g.status_guia in ("EMITIDA", "AGUARDANDO_CONFIRMACAO")]
    guias_pagas = [g for g in guides if g.status_guia == "PAGA_CONFIRMADA"]

    latest_official_dt = max(
        (d.ultima_atualizacao_oficial_em for d in docs if d.ultima_atualizacao_oficial_em),
        default=None,
    )
    ref_iso = latest_official_dt.isoformat() if latest_official_dt else None

    indicadores = {
        "credito_oficial_disponivel": {
            "valor": disp_val,
            "disponivel": disp_val is not None,
            "fonte": fonte_oficial,
            "data_referencia": ref_iso,
            "count": disp_cnt,
        },
        "credito_oficial_a_apropriar": {
            "valor": apr_val,
            "disponivel": apr_val is not None,
            "fonte": fonte_oficial,
            "data_referencia": ref_iso,
            "count": apr_cnt,
        },
        "credito_estimado_sem_retorno": {
            "valor": cred_est_sem_ret,
            "disponivel": True,
            "fonte": "Motor Fiscal Cerberus",
            "data_referencia": datetime.now(timezone.utc).isoformat(),
            "count": len(sem_ret_compras),
        },
        "credito_oficial_utilizado": {
            "valor": util_val,
            "disponivel": util_val is not None,
            "fonte": fonte_oficial,
            "data_referencia": ref_iso,
            "count": util_cnt,
        },
        "debito_oficial_aberto": {
            "valor": deb_ab_val,
            "disponivel": deb_ab_val is not None,
            "fonte": fonte_oficial,
            "data_referencia": ref_iso,
            "count": deb_ab_cnt,
        },
        "debito_oficial_extinto": {
            "valor": deb_ex_val,
            "disponivel": deb_ex_val is not None,
            "fonte": fonte_oficial,
            "data_referencia": ref_iso,
            "count": deb_ex_cnt,
        },
        "guias_aguardando_confirmacao": {
            "valor": float(_r2(sum((_d(g.valor_total) for g in guias_aguard), Decimal("0.00")))),
            "disponivel": True,
            "fonte": fonte_oficial,
            "data_referencia": ref_iso,
            "count": len(guias_aguard),
        },
        "pagamentos_confirmados": {
            "valor": float(_r2(sum((_d(g.valor_total) for g in guias_pagas), Decimal("0.00")))),
            "disponivel": True,
            "fonte": fonte_oficial,
            "data_referencia": ref_iso,
            "count": len(guias_pagas),
        },
    }

    # Gráficos
    by_comp: Dict[str, Dict[str, Any]] = {}
    by_forn: Dict[str, Dict[str, Any]] = {}
    sit_counts = {"AGUARDANDO_RETORNO": 0, "CONCILIADA": 0, "DIVERGENTE": 0, "FALHA_SYNC": 0}

    for d in docs:
        c_key = d.competencia or "SEM_COMP"
        if c_key not in by_comp:
            by_comp[c_key] = {
                "competencia": c_key,
                "disponivel": 0.0,
                "a_apropriar": 0.0,
                "utilizado": 0.0,
                "estimado": 0.0,
                "cobertura_incompleta": False,
            }
        disp_v = getattr(d, "cbs_oficial_disponivel" if is_cbs else "ibs_oficial_disponivel")
        apr_v = getattr(d, "cbs_oficial_a_apropriar" if is_cbs else "ibs_oficial_a_apropriar")
        util_v = getattr(d, "cbs_oficial_utilizado" if is_cbs else "ibs_oficial_utilizado")
        est_v = d.credito_estimado_cbs if is_cbs else d.credito_estimado_ibs

        by_comp[c_key]["disponivel"] += float(disp_v or 0)
        by_comp[c_key]["a_apropriar"] += float(apr_v or 0)
        by_comp[c_key]["utilizado"] += float(util_v or 0)
        if disp_v is None and apr_v is None and d.perspectiva == "COMPRA":
            by_comp[c_key]["estimado"] += float(est_v or 0)
            by_comp[c_key]["cobertura_incompleta"] = True

        if d.perspectiva == "COMPRA" and apr_v and float(apr_v) > 0:
            fkey = d.contraparte_cnpj or "SEM_CNPJ"
            if fkey not in by_forn:
                by_forn[fkey] = {
                    "contraparte_cnpj": fkey,
                    "contraparte_nome": d.contraparte_nome or fkey,
                    "a_apropriar": 0.0,
                    "notas_count": 0,
                }
            by_forn[fkey]["a_apropriar"] += float(apr_v)
            by_forn[fkey]["notas_count"] += 1

        if d.sync_status == "FALHA":
            sit_counts["FALHA_SYNC"] += 1
        elif d.conciliacao_status in sit_counts:
            sit_counts[d.conciliacao_status] += 1
        else:
            sit_counts["AGUARDANDO_RETORNO"] += 1

    creditos_por_competencia = sorted(by_comp.values(), key=lambda x: x["competencia"])
    evolucao_credito_disponivel = [
        {"competencia": r["competencia"], "saldo_disponivel": round(r["disponivel"], 2)}
        for r in creditos_por_competencia
        if r["disponivel"] > 0
    ]
    credito_pendente_por_fornecedor = sorted(
        by_forn.values(), key=lambda x: x["a_apropriar"], reverse=True
    )[:10]
    pendencias_por_situacao = [
        {"situacao": k, "quantidade": v} for k, v in sit_counts.items()
    ]

    unmatched_count = (
        db.query(IbsCbsAssistedEvent.id)
        .filter(
            IbsCbsAssistedEvent.tenant_id == tenant_id,
            IbsCbsAssistedEvent.company_id == company_id,
            IbsCbsAssistedEvent.assisted_document_id.is_(None),
        )
        .count()
    )

    last_job = (
        db.query(IbsCbsSyncJob)
        .filter(IbsCbsSyncJob.tenant_id == tenant_id, IbsCbsSyncJob.company_id == company_id)
        .order_by(IbsCbsSyncJob.created_at.desc())
        .first()
    )

    return {
        "tributo_selecionado": trib,
        "total_documentos": len(docs),
        "fila_conciliacao_count": unmatched_count,
        "ultima_sincronizacao": last_job.updated_at.isoformat() if last_job and last_job.updated_at else None,
        "indicadores": indicadores,
        "graficos": {
            "creditos_por_competencia": creditos_por_competencia,
            "evolucao_credito_disponivel": evolucao_credito_disponivel,
            "credito_pendente_por_fornecedor": credito_pendente_por_fornecedor,
            "pendencias_por_situacao": pendencias_por_situacao,
        },
    }


def list_documents(
    db: Session,
    tenant_id: str,
    company_id: UUID,
    page: int = 1,
    page_size: int = 25,
    sort_by: str = "dh_emi",
    sort_dir: str = "desc",
    **filters,
) -> Dict[str, Any]:
    q = db.query(IbsCbsAssistedDocument).filter(
        IbsCbsAssistedDocument.tenant_id == tenant_id,
        IbsCbsAssistedDocument.company_id == company_id,
    )
    q = _apply_doc_filters(q, **filters)
    total = q.count()

    sort_col = getattr(IbsCbsAssistedDocument, sort_by, IbsCbsAssistedDocument.dh_emi)
    q = q.order_by(sort_col.desc() if sort_dir.lower() == "desc" else sort_col.asc())
    rows = q.offset((max(1, page) - 1) * page_size).limit(page_size).all()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_serialize_doc_row(r) for r in rows],
    }


def _rtc_validate_doc(doc: IbsCbsAssistedDocument) -> Optional[Dict[str, Any]]:
    try:
        from src.modules.fiscal.models import FiscalDocument
        from src.modules.ibscbs.apuracao_service import _extract_xml_ibscbs_and_crt
        from src.modules.ibscbs.rtc_client import compare_item_with_rtc
        import xml.etree.ElementTree as ET

        fdoc = doc._sa_instance_state.session.query(FiscalDocument).filter(
            FiscalDocument.id == doc.fiscal_document_id
        ).first()
        if not fdoc:
            return None

        # Base legal LC 214/2025 Art. 12: mercadoria + frete + seguro + outros - desconto - ICMS - PIS - COFINS
        base_lc214 = max(
            Decimal("0.00"),
            _r2(
                _d(fdoc.vProd or fdoc.vNF)
                + _d(fdoc.vFrete)
                + _d(fdoc.vSeg)
                + _d(fdoc.vOutro)
                - _d(fdoc.vDesc)
                - _d(fdoc.vICMS)
                - _d(fdoc.vPIS)
                - _d(fdoc.vCOFINS)
            ),
        )

        # Extrair vBCIBSCBS e alíquotas do XML quando presentes
        xml_bc = Decimal("0.00")
        xml_p_cbs = Decimal("0.00")
        xml_p_ibs = Decimal("0.00")
        if fdoc.xml_raw:
            try:
                root = ET.fromstring(fdoc.xml_raw)
                for el in root.iter():
                    tag = el.tag.split("}")[-1]
                    if tag == "vBCIBSCBS" and el.text:
                        xml_bc = _d(el.text)
                    elif tag == "pCBS" and el.text and xml_p_cbs == 0:
                        xml_p_cbs = _d(el.text)
                    elif tag in ("pIBSUF", "pIBSMun") and el.text:
                        xml_p_ibs += _d(el.text)
            except Exception:
                pass
        if xml_bc == 0 and (_d(doc.xml_cbs) > 0 or _d(doc.xml_ibs) > 0):
            xml_bc = base_lc214

        ano = doc.dh_emi.year if doc.dh_emi else 2027
        cmp_res = compare_item_with_rtc(
            base_calculo=base_lc214,
            ano=ano,
            cclasstrib_codigo="000001",
            ncm_codigo=None,
            cerberus_cbs=_d(doc.cerberus_cbs),
            cerberus_ibs=_d(doc.cerberus_ibs),
        )

        rtc_p_cbs = 0.90 if ano <= 2026 else (10.40 if ano == 2027 else 8.80)
        rtc_p_ibs = 0.10 if ano <= 2027 else 17.70
        cerb_p_cbs = float(_r2((_d(doc.cerberus_cbs) / base_lc214 * Decimal("100")) if base_lc214 > 0 else Decimal("0")))
        cerb_p_ibs = float(_r2((_d(doc.cerberus_ibs) / base_lc214 * Decimal("100")) if base_lc214 > 0 else Decimal("0")))
        if xml_p_cbs == 0 and xml_bc > 0 and _d(doc.xml_cbs) > 0:
            xml_p_cbs = _r2(_d(doc.xml_cbs) / xml_bc * Decimal("100"))
        if xml_p_ibs == 0 and xml_bc > 0 and _d(doc.xml_ibs) > 0:
            xml_p_ibs = _r2(_d(doc.xml_ibs) / xml_bc * Decimal("100"))

        xml_cbs_val = _d(doc.xml_cbs)
        xml_ibs_val = _d(doc.xml_ibs)
        rtc_cbs_val = _d(cmp_res["rtc_cbs"])
        rtc_ibs_val = _d(cmp_res["rtc_ibs"])

        motivos: List[str] = []
        if doc.perspectiva == "COMPRA" and doc.perfil_tributario_codigo == "SIMPLES_NACIONAL":
            motivos.append(
                "Fornecedor optante pelo Simples Nacional (CRT 1/2 — Art. 41 da LC 214/2025): em 2026/transição o destaque no XML pode ser dispensado ou reduzido, enquanto o cálculo de referência mostra a alíquota padrão."
            )
        if xml_cbs_val == 0 and xml_ibs_val == 0:
            motivos.append(
                "XML sem destaque das tags <IBSCBS> (NT 2025.002): na fase de transição/testes de 2026 (Art. 346 da LC 214/2025), nem todos os emissores estão destacando os campos no XML, mas o Cerberus e a RFB apuram a referência legal."
            )
        elif abs(xml_bc - base_lc214) > Decimal("0.05") and xml_bc > 0:
            motivos.append(
                f"Divergência de Base de Cálculo (Art. 12 da LC 214/2025): o XML informou base de R$ {float(xml_bc):.2f}, enquanto a base legal apurada (mercadoria + frete/despesas − descontos − ICMS/PIS/COFINS) é R$ {float(base_lc214):.2f}."
            )
        if not cmp_res["conforme_rfb"]:
            motivos.append(
                f"Diferença entre Cerberus e Calculadora RFB (Art. 12 / Art. 346 da LC 214/2025): verifique se o calendário de alíquotas e os itens da nota já foram reprocessados ('Sincronizar Notas')."
            )
        if not motivos and abs(xml_cbs_val - rtc_cbs_val) <= Decimal("0.02") and abs(xml_ibs_val - rtc_ibs_val) <= Decimal("0.02"):
            motivos.append(
                "100% Conforme com a legislação vigente (Art. 12 e Art. 346 da LC 214/2025): base de cálculo 'por fora' sem ICMS/PIS/COFINS e alíquotas-teste 2026 de 0,90% (CBS) e 0,10% (IBS)."
            )

        cmp_res.update({
            "base_lc214": float(base_lc214),
            "base_xml": float(xml_bc),
            "xml_p_cbs": float(xml_p_cbs),
            "xml_p_ibs": float(xml_p_ibs),
            "cerberus_p_cbs": cerb_p_cbs,
            "cerberus_p_ibs": cerb_p_ibs,
            "rtc_p_cbs": rtc_p_cbs,
            "rtc_p_ibs": rtc_p_ibs,
            "conforme_xml_rfb": abs(xml_cbs_val - rtc_cbs_val) <= Decimal("0.02") and abs(xml_ibs_val - rtc_ibs_val) <= Decimal("0.02"),
            "descricao_legislacao": " ".join(motivos),
        })
        return cmp_res
    except Exception:
        return None


def get_document_detail(
    db: Session,
    tenant_id: str,
    company_id: UUID,
    doc_id: UUID,
) -> Dict[str, Any]:
    doc = (
        db.query(IbsCbsAssistedDocument)
        .filter(
            IbsCbsAssistedDocument.id == doc_id,
            IbsCbsAssistedDocument.tenant_id == tenant_id,
            IbsCbsAssistedDocument.company_id == company_id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado na Apuração Assistida.")

    events = (
        db.query(IbsCbsAssistedEvent)
        .filter(IbsCbsAssistedEvent.assisted_document_id == doc.id)
        .order_by(IbsCbsAssistedEvent.data_evento.desc().nullslast(), IbsCbsAssistedEvent.created_at.desc())
        .all()
    )

    guide_items = (
        db.query(IbsCbsAssistedGuideItem)
        .filter(
            or_(
                IbsCbsAssistedGuideItem.assisted_document_id == doc.id,
                IbsCbsAssistedGuideItem.access_key == doc.access_key,
            )
        )
        .all()
    )
    guides_out = []
    seen_g = set()
    for gi in guide_items:
        g = gi.guide
        if not g or g.id in seen_g:
            continue
        seen_g.add(g.id)
        guides_out.append({
            "id": str(g.id),
            "tributo_esfera": g.tributo_esfera,
            "modalidade": g.modalidade,
            "numero_guia": g.numero_guia,
            "competencia": g.competencia,
            "vencimento": g.vencimento.isoformat() if g.vencimento else None,
            "valor_principal": float(g.valor_principal or 0),
            "juros": float(g.juros or 0),
            "multa": float(g.multa or 0),
            "valor_total": float(g.valor_total or 0),
            "valor_vinculado_nota": float(gi.valor_vinculado or 0),
            "data_arrecadacao": g.data_arrecadacao.isoformat() if g.data_arrecadacao else None,
            "status_guia": g.status_guia,
        })

    return {
        "resumo": _serialize_doc_row(doc),
        "validacao_rtc": _rtc_validate_doc(doc),
        "lancamentos_oficiais": [
            {
                "id": str(e.id),
                "tributo_esfera": e.tributo_esfera,
                "origem": e.origem,
                "tipo_movimento": e.tipo_movimento,
                "competencia": e.competencia,
                "data_evento": e.data_evento.isoformat() if e.data_evento else None,
                "valor": float(e.valor or 0),
                "identificador_oficial": e.identificador_oficial,
            }
            for e in events
        ],
        "guias_pagamentos": guides_out,
    }


def list_unmatched_events(db: Session, tenant_id: str, company_id: UUID) -> List[Dict[str, Any]]:
    rows = (
        db.query(IbsCbsAssistedEvent)
        .filter(
            IbsCbsAssistedEvent.tenant_id == tenant_id,
            IbsCbsAssistedEvent.company_id == company_id,
            IbsCbsAssistedEvent.assisted_document_id.is_(None),
        )
        .order_by(IbsCbsAssistedEvent.created_at.desc())
        .limit(200)
        .all()
    )
    return [
        {
            "id": str(e.id),
            "access_key": e.access_key,
            "tributo_esfera": e.tributo_esfera,
            "origem": e.origem,
            "tipo_movimento": e.tipo_movimento,
            "competencia": e.competencia,
            "data_evento": e.data_evento.isoformat() if e.data_evento else None,
            "valor": float(e.valor or 0),
            "identificador_oficial": e.identificador_oficial,
            "contraparte_cnpj": e.contraparte_cnpj,
            "contraparte_nome": e.contraparte_nome,
        }
        for e in rows
    ]


def link_unmatched_event(
    db: Session,
    tenant_id: str,
    company_id: UUID,
    event_id: UUID,
    assisted_document_id: UUID,
    user_label: str,
) -> Dict[str, Any]:
    ev = (
        db.query(IbsCbsAssistedEvent)
        .filter(
            IbsCbsAssistedEvent.id == event_id,
            IbsCbsAssistedEvent.tenant_id == tenant_id,
            IbsCbsAssistedEvent.company_id == company_id,
        )
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Registro oficial não encontrado na fila.")

    doc = (
        db.query(IbsCbsAssistedDocument)
        .filter(
            IbsCbsAssistedDocument.id == assisted_document_id,
            IbsCbsAssistedDocument.tenant_id == tenant_id,
            IbsCbsAssistedDocument.company_id == company_id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Nota destino não encontrada para esta empresa.")

    ev.assisted_document_id = doc.id
    ev.vinculado_manual_por = user_label
    ev.vinculado_em = datetime.now(timezone.utc)
    db.flush()
    recalculate_document_conciliation(db, doc)
    db.commit()
    return {"success": True, "event_id": str(ev.id), "assisted_document_id": str(doc.id)}
