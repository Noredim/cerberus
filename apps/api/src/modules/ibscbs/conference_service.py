from datetime import date
from decimal import Decimal
from typing import Dict, Any, List
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.modules.fiscal.models import FiscalDocument, FiscalDocumentItem
from src.modules.suppliers.models import Supplier
from src.modules.purchase_budgets.models import PurchaseBudget
from src.modules.ibscbs.models import IbsCbsXmlConferencia, IbsCbsCreditLedger
from src.modules.ibscbs.calculator_service import calculate_single_item

TOLERANCIA_ARREDONDAMENTO = Decimal("0.02")


def _dec(val: Any) -> Decimal:
    if val is None:
        return Decimal("0.00")
    return Decimal(str(val))


def _resolve_supplier_regime(db: Session, tenant_id: str, cnpj: str) -> tuple[str, bool]:
    if not cnpj:
        return "PENDENTE_COMPROVACAO", False
    clean_cnpj = "".join(c for c in cnpj if c.isdigit())
    sup = db.query(Supplier).filter(Supplier.tenant_id == tenant_id, Supplier.cnpj == clean_cnpj).first()
    if not sup:
        return "PENDENTE_COMPROVACAO", False
    regime = sup.forma_apuracao_ibscbs or "PENDENTE_COMPROVACAO"
    comprovado = (sup.status_comprovacao_ibscbs or "") == "COMPROVADO" and regime != "PENDENTE_COMPROVACAO"
    return regime, comprovado


def conferir_documento_fiscal(db: Session, tenant_id: str, fiscal_document_id: UUID) -> Dict[str, Any]:
    """Compara cada item do XML importado com o recálculo do motor IBS/CBS sem alterar o XML original."""
    doc = db.query(FiscalDocument).filter(
        FiscalDocument.id == fiscal_document_id,
        FiscalDocument.tenant_id == tenant_id,
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Documento fiscal não encontrado.")

    items = (
        db.query(FiscalDocumentItem)
        .filter(FiscalDocumentItem.fiscal_document_id == doc.id)
        .order_by(FiscalDocumentItem.nItem.asc())
        .all()
    )

    # Limpa conferências e créditos anteriores desta NF-e para reprocessamento idempotente
    db.query(IbsCbsXmlConferencia).filter(
        IbsCbsXmlConferencia.fiscal_document_id == doc.id,
        IbsCbsXmlConferencia.tenant_id == tenant_id,
    ).delete()
    db.query(IbsCbsCreditLedger).filter(
        IbsCbsCreditLedger.origem_tipo == "NFE",
        IbsCbsCreditLedger.origem_id == str(doc.id),
        IbsCbsCreditLedger.tenant_id == tenant_id,
    ).delete()

    regime_emitente, perfil_comprovado = _resolve_supplier_regime(db, tenant_id, doc.emitente_cnpj)
    data_fg = doc.dhEmi.date() if doc.dhEmi else date(2027, 1, 1)

    conferencias_out: List[Dict[str, Any]] = []
    for item in items:
        trib = item.tributos or {}
        ibscbs_xml = trib.get("IBSCBS") or {}
        gibscbs_xml = ibscbs_xml.get("gIBSCBS") or {}
        gibsuf_xml = gibscbs_xml.get("gIBSUF") or {}
        gibsmun_xml = gibscbs_xml.get("gIBSMun") or {}
        gcbs_xml = gibscbs_xml.get("gCBS") or {}

        xml_cst = ibscbs_xml.get("CST")
        xml_cclasstrib = ibscbs_xml.get("cClassTrib")
        xml_base = _dec(ibscbs_xml.get("vBC")) if ibscbs_xml else None
        xml_cbs = _dec(gcbs_xml.get("vCBS")) if ibscbs_xml else None
        xml_ibs_uf = _dec(gibsuf_xml.get("vIBSUF")) if ibscbs_xml else None
        xml_ibs_mun = _dec(gibsmun_xml.get("vIBSMun")) if ibscbs_xml else None

        calc = calculate_single_item(
            db,
            tenant_id,
            {
                "item_id": str(item.nItem),
                "ncm_codigo": item.NCM,
                "direcao": "ENTRADA",
                "regime_emitente": regime_emitente if regime_emitente != "PENDENTE_COMPROVACAO" else "REGULAR",
                "data_fato_gerador": data_fg.isoformat(),
                "valor_mercadoria": float(item.vProd or 0),
                "frete_fornecedor": float(item.vFrete or 0),
                "ipi": float(trib.get("vIPI") or 0),
                "icms": float(trib.get("vICMS") or 0),
                "pis": float(trib.get("vPIS") or 0),
                "cofins": float(trib.get("vCOFINS") or 0),
            },
        )

        enq = calc["enquadramento"]
        vals = calc["valores"]
        calc_cbs = _dec(vals["cbs"])
        calc_ibs_uf = _dec(vals["ibs_uf"])
        calc_ibs_mun = _dec(vals["ibs_mun"])
        calc_ibs_tot = calc_ibs_uf + calc_ibs_mun

        xml_cbs_num = xml_cbs if xml_cbs is not None else Decimal("0.00")
        xml_ibs_num = (xml_ibs_uf or Decimal("0.00")) + (xml_ibs_mun or Decimal("0.00"))
        diff_cbs = xml_cbs_num - calc_cbs
        diff_ibs = xml_ibs_num - calc_ibs_tot

        if not perfil_comprovado and regime_emitente == "PENDENTE_COMPROVACAO":
            status_conf = "FORNECEDOR_SEM_PERFIL"
            just = f"Fornecedor {doc.emitente_cnpj} sem perfil IBS/CBS comprovado. {enq['justificativa']}"
        elif xml_cst and xml_cst != enq["cst_codigo"]:
            status_conf = "DIVERGENCIA_ENQUADRAMENTO"
            just = f"CST divergente (XML {xml_cst} vs Esperado {enq['cst_codigo']}). {enq['justificativa']}"
        elif abs(diff_cbs) > TOLERANCIA_ARREDONDAMENTO or abs(diff_ibs) > TOLERANCIA_ARREDONDAMENTO:
            status_conf = "DIVERGENCIA_ARREDONDAMENTO" if (abs(diff_cbs) <= Decimal("0.10") and abs(diff_ibs) <= Decimal("0.10")) else "DIVERGENCIA_ENQUADRAMENTO"
            just = f"Diferença apurada (CBS {diff_cbs:+.2f} / IBS {diff_ibs:+.2f}). {enq['justificativa']}"
        else:
            status_conf = "OK"
            just = enq["justificativa"]

        estado_cred = "PENDENTE" if calc["gera_credito_ordinario"] else "NAO_ELEGIVEL"
        conf = IbsCbsXmlConferencia(
            tenant_id=tenant_id,
            fiscal_document_id=doc.id,
            fiscal_document_item_id=item.id,
            n_item=item.nItem,
            xml_cst=xml_cst,
            xml_cclasstrib=xml_cclasstrib,
            xml_base=xml_base,
            xml_cbs=xml_cbs,
            xml_ibs_uf=xml_ibs_uf,
            xml_ibs_mun=xml_ibs_mun,
            calc_cst=enq["cst_codigo"],
            calc_cclasstrib=enq["cclasstrib_codigo"],
            calc_base=_dec(calc["base_calculo"]),
            calc_cbs=calc_cbs,
            calc_ibs_uf=calc_ibs_uf,
            calc_ibs_mun=calc_ibs_mun,
            diff_cbs=diff_cbs,
            diff_ibs=diff_ibs,
            regra_id=enq.get("regra_id"),
            justificativa=just,
            status_conferencia=status_conf,
            estado_credito=estado_cred,
        )
        db.add(conf)

        # Cria lançamentos no ledger de crédito por tributo (CBS, IBS_UF, IBS_MUN)
        for trib_name, val_est in [("CBS", calc_cbs), ("IBS_UF", calc_ibs_uf), ("IBS_MUN", calc_ibs_mun)]:
            db.add(
                IbsCbsCreditLedger(
                    tenant_id=tenant_id,
                    origem_tipo="NFE",
                    origem_id=str(doc.id),
                    item_ref=str(item.nItem),
                    tributo=trib_name,
                    valor_estimado=val_est if calc["gera_credito_ordinario"] else Decimal("0.00"),
                    valor_apropriado=Decimal("0.00"),
                    estado=estado_cred,
                    vedacao_motivo=None if calc["gera_credito_ordinario"] else ("2026 demonstrativo" if calc["is_demonstrativo_2026"] else "Tratamento/regime sem crédito ordinário"),
                )
            )

        conferencias_out.append({
            "n_item": item.nItem,
            "xProd": item.xProd,
            "ncm": item.NCM,
            "status_conferencia": status_conf,
            "justificativa": just,
            "xml": {"cst": xml_cst, "cclasstrib": xml_cclasstrib, "base": float(xml_base or 0), "cbs": float(xml_cbs_num), "ibs": float(xml_ibs_num)},
            "calculado": {"cst": enq["cst_codigo"], "cclasstrib": enq["cclasstrib_codigo"], "base": float(calc["base_calculo"]), "cbs": float(calc_cbs), "ibs": float(calc_ibs_tot)},
            "diferenca": {"cbs": float(diff_cbs), "ibs": float(diff_ibs)},
            "estado_credito": estado_cred,
        })

    db.commit()
    return {
        "fiscal_document_id": str(doc.id),
        "chave_acesso": doc.chave_acesso,
        "emitente_cnpj": doc.emitente_cnpj,
        "regime_emitente": regime_emitente,
        "perfil_comprovado": perfil_comprovado,
        "items": conferencias_out,
    }


def estimate_purchase_budget_ibscbs(db: Session, tenant_id: str, budget_id: UUID) -> Dict[str, Any]:
    """Calcula desembolso estimado, crédito estimado e custo líquido estimado para cada item da cotação de compra."""
    budget = db.query(PurchaseBudget).filter(
        PurchaseBudget.id == budget_id,
        PurchaseBudget.tenant_id == tenant_id,
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Orçamento de compra não encontrado.")

    sup = budget.supplier
    regime = (sup.forma_apuracao_ibscbs if sup else None) or "PENDENTE_COMPROVACAO"
    data_fg = budget.data_orcamento.date() if budget.data_orcamento else date(2027, 1, 1)
    finalidade = "REVENDA" if budget.tipo_orcamento == "REVENDA" else "ATIVO"

    results = []
    tot_desembolso = Decimal("0.00")
    tot_credito = Decimal("0.00")
    tot_custo_liquido = Decimal("0.00")

    for item in budget.items:
        base_merc = _dec(item.valor_unitario) * _dec(item.quantidade)
        frete = _dec(item.frete_valor)
        calc = calculate_single_item(
            db,
            tenant_id,
            {
                "item_id": str(item.id),
                "ncm_codigo": item.ncm,
                "direcao": "ENTRADA",
                "finalidade": finalidade,
                "regime_emitente": regime if regime != "PENDENTE_COMPROVACAO" else "REGULAR",
                "data_fato_gerador": data_fg.isoformat(),
                "valor_mercadoria": float(base_merc),
                "frete_fornecedor": float(frete),
                "ipi": float(item.ipi_valor or 0),
            },
        )
        cbs = _dec(calc["valores"]["cbs"])
        ibs_uf = _dec(calc["valores"]["ibs_uf"])
        ibs_mun = _dec(calc["valores"]["ibs_mun"])
        ibs_tot = ibs_uf + ibs_mun

        # Simples no DAS: não gera crédito pela taxa padrão regular
        if regime == "SIMPLES_DAS":
            cred_cbs = Decimal("0.00")
            cred_ibs = Decimal("0.00")
        elif calc["gera_credito_ordinario"]:
            cred_cbs = cbs
            cred_ibs = ibs_tot
        else:
            cred_cbs = Decimal("0.00")
            cred_ibs = Decimal("0.00")

        desembolso = _dec(item.total_item) + (cbs + ibs_tot if calc["incorpora_financeiro"] else Decimal("0.00"))
        custo_liq = desembolso - cred_cbs - cred_ibs

        item.cbs_estimado = cbs
        item.ibs_uf_estimado = ibs_uf
        item.ibs_mun_estimado = ibs_mun
        item.credito_cbs_estimado = cred_cbs
        item.credito_ibs_estimado = cred_ibs
        item.custo_liquido_estimado = custo_liq

        tot_desembolso += desembolso
        tot_credito += cred_cbs + cred_ibs
        tot_custo_liquido += custo_liq

        results.append({
            "item_id": str(item.id),
            "ncm": item.ncm,
            "desembolso_estimado": float(desembolso),
            "cbs_estimado": float(cbs),
            "ibs_estimado": float(ibs_tot),
            "credito_cbs_estimado": float(cred_cbs),
            "credito_ibs_estimado": float(cred_ibs),
            "custo_liquido_estimado": float(custo_liq),
            "is_demonstrativo_2026": calc["is_demonstrativo_2026"],
        })

    db.commit()
    return {
        "budget_id": str(budget.id),
        "regime_fornecedor": regime,
        "totais": {
            "desembolso_estimado": float(tot_desembolso),
            "credito_estimado": float(tot_credito),
            "custo_liquido_estimado": float(tot_custo_liquido),
        },
        "items": results,
    }
