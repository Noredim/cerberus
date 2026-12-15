from datetime import date
from decimal import Decimal
from typing import Dict, Any, List, Optional
from xml.sax.saxutils import escape
from sqlalchemy.orm import Session

from src.modules.ibscbs.calculator_service import calculate_batch_items, _d, _r2
from src.modules.ibscbs.models import IbsCbsAdjustmentEvent


def build_nfe_ibscbs_preview(db: Session, tenant_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Fase 6 (Seção 7 & 8.3 do MD):
    - Calcula itens com rateio determinístico (Fase 2);
    - Gera blocos XML <gCompraGov> e <IBSCBS> conforme NT 2025.002 v1.61;
    - Mapeia explicitamente vItem, vNF (sem dupla soma) e vNFTot (exigência W60-05 em 2027+);
    - Concilia duplicatas/contas a receber com o total fiscal/contratual correto.
    """
    batch = calculate_batch_items(db, tenant_id, payload)
    items_in = payload.get("items") or []
    items_calc = batch["items"]
    ano = batch["ano"]

    gov_info = payload.get("gCompraGov") or {}
    has_gov = bool(gov_info.get("tpEnteGov"))
    tp_ente_gov = str(gov_info.get("tpEnteGov") or "")
    p_redutor = _d(gov_info.get("pRedutor"))
    tp_oper_gov = int(gov_info.get("tpOperGov") or 1)
    ref_dfe_ant = str(gov_info.get("refDFeAnt") or "")

    xml_blocks: List[str] = []
    if has_gov:
        ref_tag = f"<refDFeAnt>{escape(ref_dfe_ant)}</refDFeAnt>" if ref_dfe_ant else ""
        xml_blocks.append(
            f"<gCompraGov><tpEnteGov>{escape(tp_ente_gov)}</tpEnteGov>"
            f"<pRedutor>{p_redutor:.4f}</pRedutor><tpOperGov>{tp_oper_gov}</tpOperGov>{ref_tag}</gCompraGov>"
        )

    v_nf_base = Decimal("0.00")
    v_nf_tot = Decimal("0.00")
    item_totals: List[Dict[str, Any]] = []

    for idx, calc in enumerate(items_calc):
        raw_item = items_in[idx] if idx < len(items_in) else {}
        base_item = _d(calc["base_calculo"])
        vals = calc["valores"]
        aliqs = calc["aliquotas"]
        enq = calc["enquadramento"]

        cbs_v = _d(vals["cbs"])
        ibs_uf_v = _d(vals["ibs_uf"])
        ibs_mun_v = _d(vals["ibs_mun"])
        ibs_tot_v = _d(vals["ibs_total"])
        incorpora = bool(calc["incorpora_financeiro"])

        v_item = _r2(base_item + (cbs_v + ibs_tot_v if incorpora else Decimal("0.00")))
        v_nf_base += base_item
        v_nf_tot += v_item

        item_xml = (
            f'<det nItem="{idx + 1}">'
            f'<imposto><IBSCBS>'
            f'<CST>{escape(str(enq["cst_codigo"]))}</CST>'
            f'<cClassTrib>{escape(str(enq["cclasstrib_codigo"]))}</cClassTrib>'
            f'<gIBSCBS>'
            f'<vBC>{base_item:.2f}</vBC>'
            f'<gIBSUF><pIBSUF>{_d(aliqs["ibs_uf_efetiva"]):.4f}</pIBSUF><vIBSUF>{ibs_uf_v:.2f}</vIBSUF></gIBSUF>'
            f'<gIBSMun><pIBSMun>{_d(aliqs["ibs_mun_efetiva"]):.4f}</pIBSMun><vIBSMun>{ibs_mun_v:.2f}</vIBSMun></gIBSMun>'
            f'<vIBS>{ibs_tot_v:.2f}</vIBS>'
            f'<gCBS><pCBS>{_d(aliqs["cbs_efetiva"]):.4f}</pCBS><vCBS>{cbs_v:.2f}</vCBS></gCBS>'
            f'</gIBSCBS>'
            f'</IBSCBS></imposto>'
            f'<vItem>{v_item:.2f}</vItem>'
            f'</det>'
        )
        xml_blocks.append(item_xml)
        item_totals.append({
            "n_item": idx + 1,
            "vBC": float(base_item),
            "vItem": float(v_item),
            "vCBS": float(cbs_v),
            "vIBS": float(ibs_tot_v),
            "incorpora_financeiro": incorpora,
        })

    v_nf = _r2(v_nf_base)
    v_nf_tot = _r2(v_nf_tot)
    xml_blocks.append(
        f"<total><ICMSTot><vNF>{v_nf:.2f}</vNF></ICMSTot>"
        f"<IBSCBSTot><vBCIBSCBS>{_d(batch['totais']['base_calculo']):.2f}</vBCIBSCBS>"
        f"<gIBS><vIBS>{_d(batch['totais']['ibs_total']):.2f}</vIBS></gIBS>"
        f"<gCBS><vCBS>{_d(batch['totais']['cbs']):.2f}</vCBS></gCBS></IBSCBSTot>"
        f"<vNFTot>{v_nf_tot:.2f}</vNFTot></total>"
    )

    # Conciliação financeira (duplicatas nunca somam CBS/IBS duas vezes; em 2026 mantém vNF base)
    qtd_parcelas = max(1, int(payload.get("qtd_parcelas") or 1))
    valor_parcela = _r2(v_nf_tot / Decimal(qtd_parcelas))
    duplicatas = [{"nDup": f"{i + 1:03d}", "vDup": float(valor_parcela)} for i in range(qtd_parcelas)]
    if qtd_parcelas > 1:
        soma_dups = sum(_d(d["vDup"]) for d in duplicatas)
        duplicatas[-1]["vDup"] = float(_r2(_d(duplicatas[-1]["vDup"]) + (v_nf_tot - soma_dups)))

    return {
        "ano": ano,
        "schema_nt": "NT 2025.002 v1.61",
        "vNF": float(v_nf),
        "vNFTot": float(v_nf_tot),
        "valor_faturado_financeiro": float(v_nf_tot),
        "duplicatas": duplicatas,
        "items": item_totals,
        "xml_preview": "\n".join(xml_blocks),
    }


def register_adjustment_event(db: Session, tenant_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Registra devolução parcial, cancelamento ou nota de ajuste (inclusive entre exercícios distintos),
    impedindo duplicidade por (chave_nfe, n_item, tributo, evento_id).
    """
    chave = str(payload.get("chave_nfe") or "").strip()
    n_item = int(payload.get("n_item") or 1)
    tributo = str(payload.get("tributo") or "CBS").upper()
    evento_id = str(payload.get("evento_id") or "").strip()

    existing = (
        db.query(IbsCbsAdjustmentEvent)
        .filter(
            IbsCbsAdjustmentEvent.tenant_id == tenant_id,
            IbsCbsAdjustmentEvent.chave_nfe == chave,
            IbsCbsAdjustmentEvent.n_item == n_item,
            IbsCbsAdjustmentEvent.tributo == tributo,
            IbsCbsAdjustmentEvent.evento_id == evento_id,
        )
        .first()
    )
    if existing:
        return {
            "id": str(existing.id),
            "duplicado": True,
            "valor_estorno": float(existing.valor_estorno),
            "ano_origem": existing.ano_origem,
        }

    valor_orig = _d(payload.get("valor_tributo_original"))
    perc_estorno = _d(payload.get("percentual_estorno"), "100")
    valor_estorno = _r2(valor_orig * (perc_estorno / Decimal("100")))
    dt_ev = payload.get("data_evento") or date.today()
    if isinstance(dt_ev, str):
        dt_ev = date.fromisoformat(dt_ev)

    ev = IbsCbsAdjustmentEvent(
        tenant_id=tenant_id,
        chave_nfe=chave,
        n_item=n_item,
        tributo=tributo,
        evento_id=evento_id,
        tipo_evento=str(payload.get("tipo_evento") or "DEVOLUCAO_PARCIAL").upper(),
        data_evento=dt_ev,
        ano_origem=int(payload.get("ano_origem") or dt_ev.year),
        percentual_estorno=perc_estorno,
        valor_estorno=valor_estorno,
        justificativa=payload.get("justificativa"),
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return {
        "id": str(ev.id),
        "duplicado": False,
        "valor_estorno": float(ev.valor_estorno),
        "ano_origem": ev.ano_origem,
    }
