from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from src.modules.products.models import Product, ProductFiscalEvidence
from src.modules.ibscbs.calculator_service import load_calendar_rates, load_matrix_rules
from src.modules.integrations.inside.service import InsideIntegrationService

try:
    from engines.tax_engine.ibscbs_engine import IbsCbsItemInput, calcular_item_ibscbs
except ModuleNotFoundError:
    from src.modules.ibscbs.ibscbs_engine_core import IbsCbsItemInput, calcular_item_ibscbs


def _compute_enquadramento(
    product: Product,
    rules: list,
    rates_2026: Any,
    rates_2027: Any,
    evidences: List[ProductFiscalEvidence],
    skip_rtc_lookup: bool = False,
) -> Dict[str, Any]:
    ncm = (product.ncm_codigo or "").strip() or None
    nbs = (product.nbs_codigo or "").strip() or None

    latest_ev = evidences[0] if evidences else None
    ev_status = latest_ev.status if latest_ev else "SEM_EVIDENCIA"

    inside_raw = product.inside_cached_raw if isinstance(product.inside_cached_raw, dict) else {}
    atual = inside_raw.get("atualizacao") if isinstance(inside_raw.get("atualizacao"), dict) else {}
    inside_ncm = InsideIntegrationService._normalize_fiscal_code(
        inside_raw.get("ncm") or atual.get("ncm"), digits_only=True
    )
    origem_ncm = "INSIDE_ERP" if (inside_ncm and ncm and inside_ncm == ncm) else ("MANUAL" if ncm else "AUSENTE")
    cst_inside = str(inside_raw.get("cstIbsCbs") or atual.get("cstIbsCbs") or "").strip() or None
    cclass_inside = str(
        inside_raw.get("cClassTribIbsCbs") or inside_raw.get("cClassTrib") or atual.get("cClassTribIbsCbs") or ""
    ).strip() or None

    def _run(dt: date, rates: Any) -> Dict[str, Any]:
        inp = IbsCbsItemInput(
            item_id=str(product.id),
            ncm_codigo=ncm,
            nbs_codigo=nbs,
            direcao="SAIDA",
            finalidade=product.finalidade or "REVENDA",
            regime_emitente="REGULAR",
            condicao_adquirente="PADRAO",
            data_fato_gerador=dt,
            valor_mercadoria=Decimal("100.00"),
        )
        return calcular_item_ibscbs(inp, rates, rules)

    res_26 = _run(date(2026, 6, 1), rates_2026)
    res_27 = _run(date(2027, 6, 1), rates_2027)

    enq = res_27["enquadramento"]
    aliq_26 = res_26["aliquotas"]
    aliq_27 = res_27["aliquotas"]

    rtc_info: Dict[str, Any] = {}
    if not skip_rtc_lookup:
        try:
            from src.modules.ibscbs.rtc_client import lookup_ncm_nbs_oficial
            rtc_info = lookup_ncm_nbs_oficial(ncm_codigo=ncm, nbs_codigo=nbs)
        except Exception:
            rtc_info = {}

    return {
        "ncm_codigo": ncm,
        "nbs_codigo": nbs,
        "origem_ncm": origem_ncm,
        "inside_ncm": inside_ncm,
        "evidencia_status": ev_status,
        "cst_codigo": cst_inside or enq.get("cst_codigo"),
        "cclasstrib_codigo": cclass_inside or enq.get("cclasstrib_codigo"),
        "ccredpres_codigo": enq.get("ccredpres_codigo"),
        "regra_matriz_id": enq.get("regra_id"),
        "regra_matriz_descricao": enq.get("regra_descricao"),
        "aliquota_2026_total": float(
            aliq_26["cbs_efetiva"] + aliq_26["ibs_uf_efetiva"] + aliq_26["ibs_mun_efetiva"]
        ),
        "aliquota_2027_cbs": float(aliq_27["cbs_efetiva"]),
        "aliquota_2027_ibs": float(aliq_27["ibs_uf_efetiva"] + aliq_27["ibs_mun_efetiva"]),
        "aliquota_2027_total": float(
            aliq_27["cbs_efetiva"] + aliq_27["ibs_uf_efetiva"] + aliq_27["ibs_mun_efetiva"]
        ),
        "rtc_ncm_valido": rtc_info.get("ncm_valido_rfb"),
        "rtc_ncm_descricao": rtc_info.get("ncm_descricao_rfb"),
        "sujeito_imposto_seletivo": rtc_info.get("sujeito_imposto_seletivo", False),
        "anexos_lc214": rtc_info.get("anexos_lc214", []),
    }


def resolve_product_ibscbs_enquadramento(
    db: Session,
    tenant_id: str,
    product: Product,
) -> Dict[str, Any]:
    rules = load_matrix_rules(db, tenant_id)
    rates_2026 = load_calendar_rates(db, tenant_id, date(2026, 6, 1))
    rates_2027 = load_calendar_rates(db, tenant_id, date(2027, 6, 1))
    evidences = (
        db.query(ProductFiscalEvidence)
        .filter(ProductFiscalEvidence.product_id == product.id)
        .order_by(ProductFiscalEvidence.created_at.desc())
        .all()
    )
    return _compute_enquadramento(product, rules, rates_2026, rates_2027, evidences)


def reclassify_products_ibscbs_batch(
    db: Session,
    tenant_id: str,
    company_id: UUID,
) -> Dict[str, Any]:
    products = (
        db.query(Product)
        .filter(
            Product.tenant_id == tenant_id,
            Product.company_id == company_id,
            Product.ativo == True,
        )
        .all()
    )

    rules = load_matrix_rules(db, tenant_id)
    rates_2026 = load_calendar_rates(db, tenant_id, date(2026, 6, 1))
    rates_2027 = load_calendar_rates(db, tenant_id, date(2027, 6, 1))

    import re
    rtc_ncm_set: set = set()
    rtc_nbs_set: set = set()
    try:
        from src.modules.ibscbs.rtc_client import _ensure_rtc_sqlite
        rconn = _ensure_rtc_sqlite()
        try:
            rtc_ncm_set = {r[0] for r in rconn.execute("SELECT NCM_CD FROM NCM").fetchall()}
            rtc_nbs_set = {r[0] for r in rconn.execute("SELECT NBS_CD FROM NBS").fetchall()}
        finally:
            rconn.close()
    except Exception:
        pass

    ev_rows = (
        db.query(ProductFiscalEvidence)
        .filter(ProductFiscalEvidence.tenant_id == tenant_id)
        .order_by(ProductFiscalEvidence.created_at.desc())
        .all()
    )
    ev_by_prod: Dict[UUID, List[ProductFiscalEvidence]] = {}
    for ev in ev_rows:
        ev_by_prod.setdefault(ev.product_id, []).append(ev)

    ncm_atualizados_inside = 0
    classificados_matriz = 0
    validados_rfb = 0
    ja_validados = 0
    ncm_invalidos_rfb = 0
    sem_ncm_nbs = 0
    com_saldo_sem_ncm = 0
    sem_regra_matriz = 0
    pendencias_ncm_invalido: List[Dict[str, Any]] = []
    pendencias_saldo_sem_ncm: List[Dict[str, Any]] = []

    for prod in products:
        evs = ev_by_prod.get(prod.id, [])
        is_validated = any(e.status == "VALIDADO" for e in evs)

        if isinstance(prod.inside_cached_raw, dict):
            InsideIntegrationService._apply_inside_fiscal_fields(
                db, prod, prod.inside_cached_raw, is_validated_override=is_validated
            )
            ncm_raw = InsideIntegrationService._normalize_fiscal_code(
                prod.inside_cached_raw.get("ncm")
                or (prod.inside_cached_raw.get("atualizacao") or {}).get("ncm"),
                digits_only=True,
            )
            if not is_validated and ncm_raw and len(ncm_raw) == 8 and prod.ncm_codigo == ncm_raw:
                ncm_atualizados_inside += 1

        ncm_clean = re.sub(r"\D", "", prod.ncm_codigo or "")
        nbs_clean = re.sub(r"\D", "", prod.nbs_codigo or "")
        has_code = bool(ncm_clean or nbs_clean)
        if not has_code:
            sem_ncm_nbs += 1
            saldo_val = float(prod.inside_cached_saldo or 0)
            if saldo_val > 0:
                com_saldo_sem_ncm += 1
                if len(pendencias_saldo_sem_ncm) < 100:
                    pendencias_saldo_sem_ncm.append({
                        "product_id": str(prod.id),
                        "codigo": prod.codigo,
                        "nome": prod.nome,
                        "codigo_service": prod.codigo_service,
                        "saldo": saldo_val,
                        "motivo": "COM_SALDO_SEM_NCM",
                    })
            continue

        enq = _compute_enquadramento(prod, rules, rates_2026, rates_2027, evs, skip_rtc_lookup=True)
        if enq.get("regra_matriz_id"):
            classificados_matriz += 1
        else:
            sem_regra_matriz += 1

        rfb_valid = False
        if ncm_clean and rtc_ncm_set:
            rfb_valid = (
                ncm_clean in rtc_ncm_set
                or (len(ncm_clean) >= 6 and ncm_clean[:6] in rtc_ncm_set)
                or (len(ncm_clean) >= 4 and ncm_clean[:4] in rtc_ncm_set)
            )
        elif nbs_clean and rtc_nbs_set:
            rfb_valid = nbs_clean in rtc_nbs_set

        if is_validated:
            ja_validados += 1
            continue

        if rfb_valid:
            validados_rfb += 1
            obs = (
                f"Validado pela Base Oficial RFB (RTC): CST {enq.get('cst_codigo') or '-'} | "
                f"cClassTrib {enq.get('cclasstrib_codigo') or '-'} | "
                f"2027+: {enq.get('aliquota_2027_total', 0):.2f}%"
            )
            auto_ev = next(
                (e for e in evs if e.responsavel_validacao in ("AUTO_MATRIZ_IBSCBS", "AUTO_RFB_RTC")),
                None,
            )
            if auto_ev:
                auto_ev.ncm_codigo = prod.ncm_codigo
                auto_ev.nbs_codigo = prod.nbs_codigo
                auto_ev.responsavel_validacao = "AUTO_RFB_RTC"
                auto_ev.status = "VALIDADO"
                auto_ev.observacoes = obs
            else:
                db.add(
                    ProductFiscalEvidence(
                        tenant_id=tenant_id,
                        product_id=prod.id,
                        ncm_codigo=prod.ncm_codigo,
                        nbs_codigo=prod.nbs_codigo,
                        responsavel_validacao="AUTO_RFB_RTC",
                        status="VALIDADO",
                        observacoes=obs,
                    )
                )
        else:
            ncm_invalidos_rfb += 1
            if len(pendencias_ncm_invalido) < 100:
                pendencias_ncm_invalido.append({
                    "product_id": str(prod.id),
                    "codigo": prod.codigo,
                    "nome": prod.nome,
                    "codigo_service": prod.codigo_service,
                    "ncm_codigo": prod.ncm_codigo or prod.nbs_codigo,
                    "motivo": f"NCM/NBS ({prod.ncm_codigo or prod.nbs_codigo}) não encontrado na tabela oficial vigente da RFB.",
                })
            auto_ev = next((e for e in evs if e.responsavel_validacao == "AUTO_MATRIZ_IBSCBS"), None)
            obs = (
                f"Pendente revisão (NCM não localizado na RFB): CST {enq.get('cst_codigo') or '-'} | "
                f"cClassTrib {enq.get('cclasstrib_codigo') or '-'}"
            )
            if auto_ev:
                auto_ev.observacoes = obs
            else:
                db.add(
                    ProductFiscalEvidence(
                        tenant_id=tenant_id,
                        product_id=prod.id,
                        ncm_codigo=prod.ncm_codigo,
                        nbs_codigo=prod.nbs_codigo,
                        responsavel_validacao="AUTO_MATRIZ_IBSCBS",
                        status="PENDENTE",
                        observacoes=obs,
                    )
                )

    db.commit()
    return {
        "total_analisados": len(products),
        "ncm_atualizados_inside": ncm_atualizados_inside,
        "validados_rfb": validados_rfb,
        "ja_validados": ja_validados,
        "ncm_invalidos_rfb": ncm_invalidos_rfb,
        "classificados_matriz": classificados_matriz,
        "sem_ncm_nbs": sem_ncm_nbs,
        "com_saldo_sem_ncm": com_saldo_sem_ncm,
        "sem_regra_matriz": sem_regra_matriz,
        "pendencias": pendencias_ncm_invalido,
        "pendencias_saldo_sem_ncm": pendencias_saldo_sem_ncm,
    }
