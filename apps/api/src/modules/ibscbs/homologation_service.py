from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.modules.companies.models import Company
from src.modules.ibscbs.calculator_service import calculate_single_item, load_calendar_rates
from src.modules.ibscbs.models import IbsCbsHomologationScenario
from src.modules.ibscbs.public_gov_service import evaluate_public_contract
from src.modules.suppliers.models import Supplier

# Aliquotas internas padrao por UF (fallback quando nao informado)
UF_INTERNAL_RATES = {
    "AC": 19.0, "AL": 19.0, "AM": 20.0, "AP": 18.0, "BA": 20.5,
    "CE": 20.0, "DF": 20.0, "ES": 17.0, "GO": 19.0, "MA": 22.0,
    "MG": 18.0, "MS": 17.0, "MT": 17.0, "PA": 19.0, "PB": 20.0,
    "PE": 20.5, "PI": 21.0, "PR": 19.5, "RJ": 20.0, "RN": 18.0,
    "RO": 19.5, "RR": 20.0, "RS": 17.0, "SC": 17.0, "SE": 19.0,
    "SP": 18.0, "TO": 20.0,
}

SUL_SUDESTE_EXCETO_ES = {"MG", "PR", "RJ", "RS", "SC", "SP"}


def _f(val: Any) -> float:
    if val is None:
        return 0.0
    try:
        return float(val)
    except (TypeError, ValueError):
        return 0.0


def _r2(val: float) -> float:
    return float(Decimal(str(val or 0.0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _brl(val: float) -> str:
    s = f"{_r2(val):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def _pct(val: float) -> str:
    return f"{val:.2f}%".replace(".", ",")


def _interstate_rate(uf_orig: str, uf_dest: str) -> float:
    uo = (uf_orig or "MT").upper()
    ud = (uf_dest or uo).upper()
    if uo == ud:
        return UF_INTERNAL_RATES.get(uo, 17.0)
    if uo in SUL_SUDESTE_EXCETO_ES and ud not in SUL_SUDESTE_EXCETO_ES:
        return 7.0
    return 12.0


def _resolve_supplier_regime(sup: Optional[Supplier], fallback: str = "REGULAR") -> Dict[str, Any]:
    if not sup:
        return {
            "supplier_id": None,
            "razao_social": f"Fornecedor Simulado ({fallback})",
            "cnpj": None,
            "uf": "SP",
            "regime": fallback,
            "crt": "1" if fallback.startswith("SIMPLES") or fallback == "MEI" else "3",
        }
    regime = sup.forma_apuracao_ibscbs or fallback
    if regime in ("PENDENTE_COMPROVACAO", "", None):
        if sup.simei_optante:
            regime = "MEI"
        elif sup.simples_optante or sup.crt in ("1", "2"):
            regime = "SIMPLES_DAS"
        elif sup.crt == "3" or sup.simples_optante is False:
            regime = "REGULAR"
        else:
            regime = fallback
    sup_uf = (sup.uf if hasattr(sup, "uf") and sup.uf else None) or "SP"
    return {
        "supplier_id": str(sup.id),
        "razao_social": sup.razao_social,
        "cnpj": sup.cnpj,
        "uf": sup_uf,
        "regime": regime,
        "crt": sup.crt or ("1" if "SIMPLES" in regime or regime == "MEI" else "3"),
    }


def _lookup_ncm_st_bit(db: Session, tenant_id: str, ncm_codigo: Optional[str], uf_destino: str) -> Dict[str, Any]:
    """Consulta cad_ncm_st_item + benefícios NCM (BIT) exatamente como o motor oficial do Cerberus."""
    if not ncm_codigo:
        return {"tem_st": False, "mva_percent": 0.0, "eh_bit": False}
    ncm_clean = "".join(ch for ch in str(ncm_codigo) if ch.isdigit())
    if not ncm_clean:
        return {"tem_st": False, "mva_percent": 0.0, "eh_bit": False}

    from sqlalchemy import desc, func, literal
    from src.modules.catalog.models import State
    from src.modules.ncm.services.ncm_service import NcmService
    from src.modules.ncm_st.models import NcmStHeader, NcmStItem

    eh_bit = False
    try:
        benefits = NcmService(db).get_linked_benefits(ncm_clean)
        eh_bit = any("BIT" in (b.nome or "").upper() for b in benefits if str(b.tenant_id) == str(tenant_id))
    except Exception:
        eh_bit = False

    q = (
        db.query(NcmStItem, NcmStHeader, State)
        .join(NcmStHeader, NcmStHeader.id == NcmStItem.cad_ncm_st_id)
        .outerjoin(State, State.id == NcmStHeader.state_id)
        .filter(
            NcmStHeader.tenant_id == tenant_id,
            NcmStHeader.is_active.is_(True),
            NcmStItem.is_active.is_(True),
            NcmStItem.ncm_normalizado.isnot(None),
            func.length(NcmStItem.ncm_normalizado) >= 4,
            literal(ncm_clean).like(func.concat(NcmStItem.ncm_normalizado, "%")),
        )
        .order_by(desc(func.length(NcmStItem.ncm_normalizado)))
    )
    rows = q.all()
    if not rows:
        return {"tem_st": False, "mva_percent": 0.0, "eh_bit": eh_bit}

    uf_upper = (uf_destino or "MT").upper()
    for it, header, st in rows:
        if st and (st.sigla or "").upper() == uf_upper:
            return {"tem_st": True, "mva_percent": _f(it.mva_percent), "eh_bit": eh_bit}
    it0 = rows[0][0]
    return {"tem_st": True, "mva_percent": _f(it0.mva_percent), "eh_bit": eh_bit}


def search_products_for_homologation(
    db: Session,
    tenant_id: str,
    uf_destino: str = "MT",
    q: Optional[str] = None,
    limit: int = 30,
) -> List[Dict[str, Any]]:
    from sqlalchemy import or_
    from src.modules.products.models import Product
    from src.modules.purchase_budgets.models import PurchaseBudget

    query = db.query(Product).filter(Product.tenant_id == tenant_id, Product.ativo.is_(True))
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(Product.nome.ilike(like), Product.codigo.ilike(like), Product.ncm_codigo.ilike(like))
        )
    prods = query.order_by(Product.nome.asc()).limit(limit).all()
    out = []
    for p in prods:
        st_lkp = _lookup_ncm_st_bit(db, tenant_id, p.ncm_codigo, uf_destino)
        sup_obj = None
        pb_id = p.orcamento_referencia_revenda_id or p.orcamento_referencia_uso_consumo_id
        if pb_id:
            pb = db.query(PurchaseBudget).filter(PurchaseBudget.id == pb_id).first()
            if pb and pb.supplier:
                sup_obj = pb.supplier
        sup_info = _resolve_supplier_regime(sup_obj)
        custo = _f(
            getattr(p, "vlr_referencia_revenda", None)
            or getattr(p, "vlr_referencia_uso_consumo", None)
            or getattr(p, "custo_medio", None)
            or 0
        )
        out.append({
            "product_id": str(p.id),
            "codigo": p.codigo,
            "nome": p.nome,
            "ncm_codigo": p.ncm_codigo or "",
            "custo_unitario": _r2(custo),
            "valor_unitario_venda": _r2(custo * 1.4) if custo > 0 else 0.0,
            "supplier_id": sup_info["supplier_id"],
            "fornecedor_nome": sup_info["razao_social"],
            "uf_fornecedor": sup_info["uf"],
            "regime_fornecedor": sup_info["regime"],
            "aliq_ipi_perc": _f(getattr(p, "aliq_ipi", 0)),
            "tem_st": st_lkp["tem_st"],
            "mva_percent": st_lkp["mva_percent"],
            "eh_bit": st_lkp["eh_bit"],
        })
    return out


def list_opportunities_for_homologation(
    db: Session,
    tenant_id: str,
    company_id: Optional[UUID] = None,
    q: Optional[str] = None,
    limit: int = 30,
) -> List[Dict[str, Any]]:
    from src.modules.sales_budgets.models import SalesBudget

    query = db.query(SalesBudget).filter(SalesBudget.tenant_id == tenant_id)
    if company_id:
        query = query.filter(SalesBudget.company_id == company_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            (SalesBudget.numero_orcamento.ilike(like)) | (SalesBudget.titulo.ilike(like))
        )
    rows = query.order_by(SalesBudget.created_at.desc()).limit(limit).all()
    return [
        {
            "id": str(b.id),
            "numero_orcamento": b.numero_orcamento,
            "titulo": b.titulo,
            "status": b.status,
            "cliente_nome": b.customer.razao_social if b.customer else (getattr(b, "cliente_nome_avulso", None) or "Sem cliente"),
            "data_orcamento": b.data_orcamento.isoformat() if b.data_orcamento else None,
        }
        for b in rows
    ]


def list_nfes_for_homologation(
    db: Session,
    tenant_id: str,
    q: Optional[str] = None,
    limit: int = 40,
) -> List[Dict[str, Any]]:
    from src.modules.fiscal.models import FiscalDocument

    query = db.query(FiscalDocument).filter(FiscalDocument.tenant_id == tenant_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            (FiscalDocument.nNF.ilike(like))
            | (FiscalDocument.issuer_name.ilike(like))
            | (FiscalDocument.issuer_cnpj.ilike(like))
            | (FiscalDocument.access_key.ilike(like))
        )
    docs = query.order_by(FiscalDocument.dhEmi.desc().nullslast(), FiscalDocument.created_at.desc()).limit(limit).all()
    return [
        {
            "id": str(d.id),
            "nNF": d.nNF,
            "serie": d.serie,
            "issuer_cnpj": d.issuer_cnpj,
            "issuer_name": d.issuer_name,
            "uf_emit": d.uf_emit,
            "dhEmi": d.dhEmi.isoformat() if d.dhEmi else None,
            "vNF": _f(d.vNF),
            "items_count": len(d.items or []),
        }
        for d in docs
    ]


def import_nfe_for_homologation(
    db: Session,
    tenant_id: str,
    document_id: UUID,
) -> Dict[str, Any]:
    from src.modules.fiscal.models import FiscalDocument

    doc = db.query(FiscalDocument).filter(
        FiscalDocument.id == document_id, FiscalDocument.tenant_id == tenant_id
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Nota fiscal não encontrada.")

    sup = None
    if doc.issuer_cnpj:
        sup = db.query(Supplier).filter(
            Supplier.tenant_id == tenant_id, Supplier.cnpj == doc.issuer_cnpj
        ).first()
    sup_info = _resolve_supplier_regime(sup)
    uf_emit = (doc.uf_emit or sup_info.get("uf") or "SP").upper()

    itens_nfe: List[Dict[str, Any]] = []
    for it in sorted(doc.items or [], key=lambda x: x.nItem):
        trib = it.tributos if isinstance(it.tributos, dict) else {}
        icms_block = trib.get("icms") if isinstance(trib.get("icms"), dict) else {}
        ipi_block = trib.get("ipi") if isinstance(trib.get("ipi"), dict) else {}

        q_com = _f(it.qCom) or 1.0
        v_un = _f(it.vUnCom) or (_f(it.vProd) / q_com if q_com else 0.0)
        v_prod = _f(it.vProd) or (q_com * v_un)
        v_frete = _f(it.vFrete)
        frete_perc = _r2((v_frete / v_prod) * 100.0) if v_prod > 0 else 0.0

        aliq_ipi = _f(ipi_block.get("pIPI"))
        if aliq_ipi == 0.0 and _f(ipi_block.get("vIPI")) > 0 and v_prod > 0:
            aliq_ipi = _r2((_f(ipi_block.get("vIPI")) / v_prod) * 100.0)

        aliq_icms_xml = _f(icms_block.get("pICMS"))
        tem_st_xml = _f(icms_block.get("vICMSST")) > 0 or str(icms_block.get("CST") or "") in ("10", "30", "60", "70")
        mva_xml = _f(icms_block.get("pMVAST"))

        st_lookup = _lookup_ncm_st_bit(db, tenant_id, it.NCM, doc.uf_dest or "MT")
        tem_st = tem_st_xml or st_lookup["tem_st"]
        mva_val = mva_xml if mva_xml > 0 else st_lookup["mva_percent"]

        itens_nfe.append({
            "nItem": it.nItem,
            "cProd": it.cProd or "",
            "descricao": it.xProd or f"Item {it.nItem}",
            "natureza": "PRODUTO",
            "ncm_codigo": it.NCM or "",
            "nbs_codigo": "",
            "cfop": it.CFOP or "",
            "quantidade_nfe": q_com,
            "quantidade": q_com,
            "custo_unitario": _r2(v_un),
            "valor_unitario_venda": _r2(v_un * 1.4),
            "supplier_id": sup_info["supplier_id"],
            "fornecedor_nome": doc.issuer_name or sup_info["razao_social"],
            "uf_fornecedor": uf_emit,
            "regime_fornecedor": sup_info["regime"],
            "frete_entrada_perc": frete_perc,
            "aliq_ipi_perc": aliq_ipi,
            "aliq_icms_entrada_perc": aliq_icms_xml or _interstate_rate(uf_emit, doc.uf_dest or "MT"),
            "aliq_icms_atual": UF_INTERNAL_RATES.get(doc.uf_dest or "MT", 17.0),
            "aliq_iss_atual": 0.0,
            "tem_st": tem_st,
            "mva_percent": mva_val,
            "eh_bit": bool(st_lookup.get("eh_bit", False)),
        })

    return {
        "nota_fiscal": {
            "id": str(doc.id),
            "nNF": doc.nNF,
            "serie": doc.serie,
            "access_key": doc.access_key,
            "issuer_cnpj": doc.issuer_cnpj,
            "issuer_name": doc.issuer_name,
            "uf_emit": uf_emit,
        },
        "itens": itens_nfe,
    }


def import_opportunity_for_homologation(
    db: Session,
    tenant_id: str,
    sales_budget_id: UUID,
) -> Dict[str, Any]:
    from src.modules.opportunity_kits.models import OpportunityKit
    from src.modules.products.models import Product
    from src.modules.purchase_budgets.models import PurchaseBudget
    from src.modules.sales_budgets.models import SalesBudget

    budget = (
        db.query(SalesBudget)
        .filter(SalesBudget.id == sales_budget_id, SalesBudget.tenant_id == tenant_id)
        .first()
    )
    if not budget:
        raise HTTPException(status_code=404, detail="Oportunidade / Proposta não encontrada.")

    cust = budget.customer
    cliente_info = {
        "customer_id": str(cust.id) if cust else None,
        "razao_social": cust.razao_social if cust else (getattr(budget, "cliente_nome_avulso", None) or "Cliente Padrão"),
        "cnpj": cust.cnpj if cust else "",
        "tipo": str(cust.tipo or "PRIVADO") if cust else "PRIVADO",
        "contribuinte_icms": True,
        "uf": (cust.state.sigla if cust and cust.state else "MT"),
        "municipio_ibge": (cust.municipio_ibge if cust else None) or "",
        "esfera_ente_publico": (cust.esfera_ente_publico if cust else None) or "",
        "elegivel_art_144_ii": bool(cust.elegivel_art_144_ii) if cust else False,
    }

    def _product_supplier(prod: Optional[Product]) -> Optional[Supplier]:
        if not prod:
            return None
        pb_id = prod.orcamento_referencia_revenda_id or prod.orcamento_referencia_uso_consumo_id
        if pb_id:
            pb = db.query(PurchaseBudget).filter(PurchaseBudget.id == pb_id).first()
            if pb and pb.supplier:
                return pb.supplier
        return None

    items_out: List[Dict[str, Any]] = []

    for it in (budget.items or []):
        if it.product_id and it.product:
            prod = it.product
            sup_info = _resolve_supplier_regime(_product_supplier(prod))
            st_lkp = _lookup_ncm_st_bit(db, tenant_id, prod.ncm_codigo, cliente_info["uf"])
            items_out.append({
                "descricao": prod.nome,
                "natureza": "PRODUTO" if it.tipo_item != "SERVICO" else "SERVICO",
                "ncm_codigo": prod.ncm_codigo or "85176299",
                "nbs_codigo": "",
                "quantidade": _f(it.quantidade) or 1.0,
                "valor_unitario_venda": _f(it.venda_unit),
                "custo_unitario": _f(it.custo_unit_base),
                "supplier_id": sup_info["supplier_id"],
                "fornecedor_nome": sup_info["razao_social"],
                "uf_fornecedor": sup_info["uf"],
                "regime_fornecedor": sup_info["regime"],
                "frete_entrada_perc": 0.0,
                "aliq_ipi_perc": _f(getattr(prod, "aliq_ipi", 0)),
                "aliq_icms_entrada_perc": _interstate_rate(sup_info["uf"], cliente_info["uf"]),
                "aliq_icms_atual": _f(it.perc_icms) or 17.0,
                "aliq_iss_atual": _f(it.perc_iss) or 0.0,
                "tem_st": bool(getattr(it, "tem_st", False)) or st_lkp["tem_st"],
                "mva_percent": st_lkp["mva_percent"],
                "eh_bit": bool(st_lkp.get("eh_bit", False)),
            })
        elif it.opportunity_kit_id:
            kit = db.query(OpportunityKit).filter(OpportunityKit.id == it.opportunity_kit_id).first()
            qtd_kit = _f(it.quantidade) or 1.0
            if kit and kit.items:
                for kit_it in kit.items:
                    if kit_it.product_id and kit_it.product:
                        prod = kit_it.product
                        sup_info = _resolve_supplier_regime(_product_supplier(prod))
                        q_total = (_f(kit_it.quantidade_no_kit) or 1.0) * qtd_kit
                        c_unit = _f(
                            getattr(prod, "vlr_referencia_revenda", None)
                            or getattr(prod, "vlr_referencia_uso_consumo", None)
                            or getattr(prod, "custo_medio", None)
                            or 0
                        )
                        st_lkp = _lookup_ncm_st_bit(db, tenant_id, prod.ncm_codigo, cliente_info["uf"])
                        items_out.append({
                            "descricao": f"[{kit.nome_kit}] {prod.nome}",
                            "natureza": "PRODUTO",
                            "ncm_codigo": prod.ncm_codigo or "85176299",
                            "nbs_codigo": "",
                            "quantidade": q_total,
                            "valor_unitario_venda": _r2(_f(it.venda_unit) / max(len(kit.items), 1) / max(_f(kit_it.quantidade_no_kit) or 1.0, 1.0)),
                            "custo_unitario": c_unit,
                            "supplier_id": sup_info["supplier_id"],
                            "fornecedor_nome": sup_info["razao_social"],
                            "uf_fornecedor": sup_info["uf"],
                            "regime_fornecedor": sup_info["regime"],
                            "frete_entrada_perc": 0.0,
                            "aliq_ipi_perc": _f(getattr(prod, "aliq_ipi", 0)),
                            "aliq_icms_entrada_perc": _interstate_rate(sup_info["uf"], cliente_info["uf"]),
                            "aliq_icms_atual": _f(it.perc_icms) or 17.0,
                            "aliq_iss_atual": 0.0,
                            "tem_st": st_lkp["tem_st"],
                            "mva_percent": st_lkp["mva_percent"],
                            "eh_bit": bool(st_lkp.get("eh_bit", False)),
                        })
            else:
                items_out.append({
                    "descricao": it.descricao_servico or (kit.nome_kit if kit else "Serviço / Kit"),
                    "natureza": "SERVICO" if it.tipo_item == "SERVICO" else "PRODUTO",
                    "ncm_codigo": "85176299" if it.tipo_item != "SERVICO" else "",
                    "nbs_codigo": "1.1502" if it.tipo_item == "SERVICO" else "",
                    "quantidade": qtd_kit,
                    "valor_unitario_venda": _f(it.venda_unit),
                    "custo_unitario": _f(it.custo_unit_base),
                    "supplier_id": None,
                    "fornecedor_nome": "Fornecedor Padrão",
                    "uf_fornecedor": "MT",
                    "regime_fornecedor": "REGULAR",
                    "frete_entrada_perc": 0.0,
                    "aliq_ipi_perc": 0.0,
                    "aliq_icms_entrada_perc": 0.0,
                    "aliq_icms_atual": _f(it.perc_icms) or 0.0,
                    "aliq_iss_atual": _f(it.perc_iss) or 5.0,
                    "tem_st": False,
                    "mva_percent": 0.0,
                    "eh_bit": False,
                })
        else:
            items_out.append({
                "descricao": it.descricao_servico or "Serviço Técnico",
                "natureza": "SERVICO",
                "ncm_codigo": "",
                "nbs_codigo": "1.1502",
                "quantidade": _f(it.quantidade) or 1.0,
                "valor_unitario_venda": _f(it.venda_unit),
                "custo_unitario": _f(it.custo_unit_base),
                "supplier_id": None,
                "fornecedor_nome": "Sem fornecedor",
                "uf_fornecedor": "MT",
                "regime_fornecedor": "REGULAR",
                "frete_entrada_perc": 0.0,
                "aliq_ipi_perc": 0.0,
                "aliq_icms_entrada_perc": 0.0,
                "aliq_icms_atual": 0.0,
                "aliq_iss_atual": _f(it.perc_iss) or 5.0,
                "tem_st": False,
                "mva_percent": 0.0,
                "eh_bit": False,
            })

    for rit in (budget.rental_items or []):
        kit = db.query(OpportunityKit).filter(OpportunityKit.id == rit.opportunity_kit_id).first() if rit.opportunity_kit_id else None
        qtd_kit = _f(rit.quantidade) or 1.0
        mensal = _f(rit.kit_valor_mensal or rit.valor_mensal)
        custo_eq = _f(kit.custo_total if kit else 0)
        first_sup = None
        if kit and kit.items:
            for ki in kit.items:
                if ki.product:
                    first_sup = _product_supplier(ki.product)
                    if first_sup:
                        break
        sup_info = _resolve_supplier_regime(first_sup)
        items_out.append({
            "descricao": f"Locação / Comodato Mensal — {kit.nome_kit if kit else 'Equipamentos'}",
            "natureza": "LOCACAO",
            "ncm_codigo": "85176299",
            "nbs_codigo": "",
            "quantidade": qtd_kit,
            "valor_unitario_venda": mensal,
            "custo_unitario": custo_eq,
            "supplier_id": sup_info["supplier_id"],
            "fornecedor_nome": sup_info["razao_social"],
            "uf_fornecedor": sup_info["uf"],
            "regime_fornecedor": sup_info["regime"],
            "frete_entrada_perc": 0.0,
            "aliq_ipi_perc": 0.0,
            "aliq_icms_entrada_perc": _interstate_rate(sup_info["uf"], cliente_info["uf"]),
            "aliq_icms_atual": 0.0,
            "aliq_iss_atual": 0.0,
            "tem_st": False,
            "mva_percent": 0.0,
            "eh_bit": False,
        })

    return {
        "oportunidade": {
            "id": str(budget.id),
            "numero_orcamento": budget.numero_orcamento,
            "titulo": budget.titulo,
        },
        "cliente": cliente_info,
        "itens": items_out,
    }


def _compute_purchase_waterfall(
    db: Session,
    tenant_id: str,
    dt: date,
    ano: int,
    fator_icms_iss: float,
    pis_cofins_vigente: float,
    uf_empresa: str,
    mun_empresa: str,
    item: Dict[str, Any],
    sup_info: Dict[str, Any],
    regime_forn: str,
) -> Dict[str, Any]:
    qtd = _f(item.get("quantidade")) or 1.0
    c_unit = _f(item.get("custo_unitario"))
    c_mercadoria = _r2(qtd * c_unit)
    natureza = str(item.get("natureza") or "PRODUTO").upper()
    ncm = (item.get("ncm_codigo") or "").strip() or None
    nbs = (item.get("nbs_codigo") or "").strip() or None

    uf_forn = (item.get("uf_fornecedor") or sup_info.get("uf") or uf_empresa).upper()
    frete_perc = _f(item.get("frete_entrada_perc"))
    v_frete = _r2(c_mercadoria * (frete_perc / 100.0))

    aliq_ipi = _f(item.get("aliq_ipi_perc")) if natureza != "SERVICO" else 0.0
    v_ipi = _r2(c_mercadoria * (aliq_ipi / 100.0))

    tem_st = bool(item.get("tem_st")) and natureza == "PRODUTO"
    eh_bit = bool(item.get("eh_bit"))
    bit_fator_base = 0.4117647 if eh_bit else 1.0  # Reducao de base BIT (carga efetiva 7% em operacao de 17%)

    aliq_icms_orig = _f(item.get("aliq_icms_entrada_perc")) or _interstate_rate(uf_forn, uf_empresa)
    if natureza != "PRODUTO":
        aliq_icms_orig = 0.0

    bc_icms_orig = _r2(c_mercadoria * bit_fator_base) if aliq_icms_orig > 0 else 0.0
    v_icms_orig = _r2(bc_icms_orig * (aliq_icms_orig / 100.0) * fator_icms_iss) if aliq_icms_orig > 0 else 0.0
    cred_icms_entrada = v_icms_orig if (regime_forn == "REGULAR" and not tem_st) else 0.0

    # ST / Antecipacao na entrada
    mva_orig = _f(item.get("mva_percent"))
    aliq_intra_dest = UF_INTERNAL_RATES.get(uf_empresa, 17.0)
    mva_ajustada = mva_orig
    if tem_st and mva_orig > 0 and uf_forn != uf_empresa and aliq_intra_dest > 0:
        mva_ajustada = (((1.0 + mva_orig / 100.0) * (1.0 - aliq_icms_orig / 100.0) / (1.0 - aliq_intra_dest / 100.0)) - 1.0) * 100.0
    bc_st = _r2((c_mercadoria + v_ipi + v_frete) * (1.0 + max(0.0, mva_ajustada) / 100.0) * bit_fator_base) if tem_st else 0.0
    icms_st_bruto = _r2(bc_st * (aliq_intra_dest / 100.0) * fator_icms_iss) if tem_st else 0.0
    v_icms_st_entrada = _r2(max(0.0, icms_st_bruto - v_icms_orig)) if tem_st else 0.0

    # DIFAL na entrada (compra interestadual de ativo/locacao ou uso sem ST)
    v_difal_entrada = 0.0
    aliq_difal_ent = 0.0
    if natureza == "LOCACAO" and not tem_st and uf_forn != uf_empresa and aliq_intra_dest > aliq_icms_orig:
        aliq_difal_ent = _r2((aliq_intra_dest - aliq_icms_orig) * fator_icms_iss)
        v_difal_entrada = _r2(c_mercadoria * (aliq_difal_ent / 100.0))

    # PIS/COFINS entrada
    cred_pis = _r2(c_mercadoria * 0.0165) if (pis_cofins_vigente > 0 and regime_forn == "REGULAR") else 0.0
    cred_cofins = _r2(c_mercadoria * 0.0760) if (pis_cofins_vigente > 0 and regime_forn == "REGULAR") else 0.0

    # CBS / IBS entrada (por fora sobre mercadoria + frete)
    calc_entrada = calculate_single_item(
        db,
        tenant_id,
        {
            "item_id": "ENT",
            "ncm_codigo": ncm if natureza != "SERVICO" else None,
            "nbs_codigo": nbs if natureza == "SERVICO" else None,
            "direcao": "ENTRADA",
            "regime_emitente": regime_forn,
            "data_fato_gerador": dt.isoformat(),
            "uf_origem": uf_forn,
            "municipio_ibge_origem": mun_empresa,
            "uf_destino": uf_empresa,
            "municipio_ibge_destino": mun_empresa,
            "valor_mercadoria": c_mercadoria + v_frete,
        },
    )
    gera_cred = bool(calc_entrada.get("gera_credito_ordinario", False))
    bc_ibscbs_ent = _f(calc_entrada["base_calculo"])
    aliq_cbs_ent = _f(calc_entrada["aliquotas"]["cbs_efetiva"])
    aliq_ibs_ent = _r2(_f(calc_entrada["aliquotas"]["ibs_uf_efetiva"]) + _f(calc_entrada["aliquotas"]["ibs_mun_efetiva"]))
    cred_cbs = _f(calc_entrada["valores"]["cbs"]) if gera_cred else 0.0
    cred_ibs = _f(calc_entrada["valores"]["ibs_total"]) if gera_cred else 0.0

    total_nota_compra = _r2(c_mercadoria + v_frete + v_ipi + v_icms_st_entrada + v_difal_entrada)
    total_creditos = _r2(cred_icms_entrada + cred_pis + cred_cofins + cred_cbs + cred_ibs)
    custo_liquido_real = _r2(total_nota_compra - total_creditos)

    cascata = [
        {"etapa": "1. Valor do Produto / Aquisição", "formula": f"{qtd:.2f} × {_brl(c_unit)}", "base": c_mercadoria, "aliquota": 0.0, "valor": c_mercadoria, "efeito": "Base da Compra"},
        {"etapa": "2. (+) Frete / Acessórias", "formula": "Produto × % Frete", "base": c_mercadoria, "aliquota": frete_perc, "valor": v_frete, "efeito": "Compõe Custo"},
        {"etapa": "3. (+) IPI na Compra", "formula": "Produto × % IPI", "base": c_mercadoria, "aliquota": aliq_ipi, "valor": v_ipi, "efeito": "Compõe Custo / Base ST"},
        {"etapa": f"4. ICMS Próprio Origem ({uf_forn}{' c/ BIT' if eh_bit else ''})", "formula": f"Produto{' × 0,4118 (BIT)' if eh_bit else ''} × % ICMS", "base": bc_icms_orig, "aliquota": aliq_icms_orig, "valor": v_icms_orig, "efeito": "Crédito Aproveitável" if cred_icms_entrada > 0 else "Sem Crédito (ST/Simples)"},
        {"etapa": f"5. (+) ICMS-ST Entrada (MVA Aj. {_pct(mva_ajustada)})", "formula": "(Prod+IPI+Frete)×(1+MVA) - ICMS Orig." if tem_st else "Não sujeito a ST", "base": bc_st, "aliquota": aliq_intra_dest if tem_st else 0.0, "valor": v_icms_st_entrada, "efeito": "Compõe Custo (ST Retida)" if tem_st else "Não Aplicável"},
        {"etapa": "6. (+) DIFAL na Compra", "formula": "Produto × (Intra - Inter)" if v_difal_entrada > 0 else "Não aplicável", "base": c_mercadoria if v_difal_entrada > 0 else 0.0, "aliquota": aliq_difal_ent, "valor": v_difal_entrada, "efeito": "Compõe Custo" if v_difal_entrada > 0 else "Não Aplicável"},
        {"etapa": "7. PIS / COFINS na Compra", "formula": "Produto × (1,65% + 7,60%)" if pis_cofins_vigente > 0 else f"Extintos em {ano}", "base": c_mercadoria if pis_cofins_vigente > 0 else 0.0, "aliquota": 9.25 if pis_cofins_vigente > 0 else 0.0, "valor": _r2(cred_pis + cred_cofins), "efeito": "Crédito Aproveitável" if (cred_pis + cred_cofins) > 0 else "Zerado / Sem Crédito"},
        {"etapa": "8. CBS na Compra (Crédito)", "formula": "Base Líq. × % CBS Efetiva", "base": bc_ibscbs_ent, "aliquota": aliq_cbs_ent, "valor": _r2(cred_cbs), "efeito": "Crédito Aproveitável" if cred_cbs > 0 else "Sem Crédito (Fornecedor)"},
        {"etapa": "9. IBS na Compra (Crédito)", "formula": "Base Líq. × % IBS (UF+Mun)", "base": bc_ibscbs_ent, "aliquota": aliq_ibs_ent, "valor": _r2(cred_ibs), "efeito": "Crédito Aproveitável" if cred_ibs > 0 else "Sem Crédito (Fornecedor)"},
    ]

    return {
        "c_mercadoria": c_mercadoria,
        "v_frete": v_frete,
        "v_ipi": v_ipi,
        "v_icms_orig": v_icms_orig,
        "v_icms_st_entrada": v_icms_st_entrada,
        "v_difal_entrada": v_difal_entrada,
        "cred_icms_entrada": cred_icms_entrada,
        "cred_pis_cofins": _r2(cred_pis + cred_cofins),
        "cred_cbs": _r2(cred_cbs),
        "cred_ibs": _r2(cred_ibs),
        "total_creditos": total_creditos,
        "total_nota_compra": total_nota_compra,
        "custo_liquido_real": custo_liquido_real,
        "mva_ajustada": _r2(mva_ajustada),
        "cascata_compra": cascata,
    }


def _simulate_for_year(
    db: Session,
    tenant_id: str,
    company: Optional[Company],
    cliente: Dict[str, Any],
    items: List[Dict[str, Any]],
    ano: int,
    override_supplier_regime: Optional[str] = None,
    usar_margem_alvo: bool = False,
    margem_alvo_perc: Optional[float] = None,
) -> Dict[str, Any]:
    dt = date(ano, 1, 15)
    rates = load_calendar_rates(db, tenant_id, dt)
    fator_icms_iss = float(rates.fator_transicao_icms_iss)
    pis_cofins_vigente = 0.0 if ano >= 2027 else 0.0925

    uf_origem = (company.state.sigla if company and company.state else "MT").upper()
    mun_origem = (
        getattr(company, "municipio_ibge", None)
        or (str(company.city.ibge_id) if company and getattr(company, "city", None) and getattr(company.city, "ibge_id", None) else None)
        or "5103403"
    )
    uf_destino = (cliente.get("uf") or uf_origem).upper()
    mun_destino = cliente.get("municipio_ibge") or mun_origem
    contribuinte_dest = bool(cliente.get("contribuinte_icms", True))

    is_public = str(cliente.get("tipo") or "").upper() == "PUBLICO" or bool(cliente.get("esfera_ente_publico"))
    esfera_gov = cliente.get("esfera_ente_publico") or ("MUNICIPAL" if is_public else None)
    gov_eval = None
    redutor_gov_perc = None
    if is_public:
        try:
            gov_eval = evaluate_public_contract(
                db,
                tenant_id,
                {
                    "ano_competencia": ano,
                    "esfera_ente": esfera_gov or "MUNICIPAL",
                    "valor_contrato": sum((_f(i.get("valor_unitario_venda")) * (_f(i.get("quantidade")) or 1.0)) for i in items),
                    "elegivel_art_144_ii": bool(cliente.get("elegivel_art_144_ii")),
                },
                persist=False,
            )
            if gov_eval.get("elegivel_redutor_art_472"):
                redutor_gov_perc = _f(gov_eval.get("p_redutor_cbs"))
        except Exception:
            gov_eval = None

    espelho_itens: List[Dict[str, Any]] = []
    memoria_itens: List[Dict[str, Any]] = []

    tot_receita_bruta = 0.0
    tot_custo_bruto = 0.0
    tot_frete_compra = 0.0
    tot_ipi_compra = 0.0
    tot_icms_st_compra = 0.0
    tot_difal_compra = 0.0
    tot_icms_orig_compra = 0.0
    tot_total_nota_compra = 0.0
    tot_cbs_debito = 0.0
    tot_ibs_uf_debito = 0.0
    tot_ibs_mun_debito = 0.0
    tot_icms_debito = 0.0
    tot_icms_st_saida = 0.0
    tot_difal_saida = 0.0
    tot_ipi_saida = 0.0
    tot_iss_debito = 0.0
    tot_pis_cofins_debito = 0.0

    tot_cbs_credito = 0.0
    tot_ibs_credito = 0.0
    tot_pis_cofins_credito = 0.0
    tot_icms_credito = 0.0

    for idx, item in enumerate(items, start=1):
        qtd = _f(item.get("quantidade")) or 1.0
        natureza = str(item.get("natureza") or "PRODUTO").upper()
        ncm = (item.get("ncm_codigo") or "").strip() or None
        nbs = (item.get("nbs_codigo") or "").strip() or None
        tem_st = bool(item.get("tem_st")) and natureza == "PRODUTO"
        eh_bit = bool(item.get("eh_bit"))
        bit_fator_base = 0.4117647 if eh_bit else 1.0

        sup_obj = db.query(Supplier).filter(Supplier.id == str(item["supplier_id"])).first() if item.get("supplier_id") else None
        sup_info = _resolve_supplier_regime(sup_obj, fallback=str(item.get("regime_fornecedor") or "REGULAR"))
        regime_forn = override_supplier_regime or sup_info["regime"]

        compra = _compute_purchase_waterfall(
            db, tenant_id, dt, ano, fator_icms_iss, pis_cofins_vigente,
            uf_origem, mun_origem, item, sup_info, regime_forn
        )

        # Aliquotas de saida por dentro
        venda_interna = (uf_origem == uf_destino)
        if natureza == "PRODUTO":
            if venda_interna and tem_st:
                aliq_icms_saida = 0.0
                regra_icms_txt = "Venda Interna c/ ST — Não Incidente (CST 060)"
            elif venda_interna:
                aliq_icms_saida = _f(item.get("aliq_icms_atual")) or UF_INTERNAL_RATES.get(uf_origem, 17.0)
                regra_icms_txt = f"Venda Interna s/ ST{' (BIT)' if eh_bit else ''}"
            else:
                aliq_icms_saida = _interstate_rate(uf_origem, uf_destino)
                regra_icms_txt = f"Venda Interestadual {uf_origem}→{uf_destino}{' (BIT)' if eh_bit else ''}"
            aliq_iss_saida = 0.0
        elif natureza == "SERVICO":
            aliq_icms_saida = 0.0
            regra_icms_txt = "Serviço (Sem ICMS)"
            aliq_iss_saida = _f(item.get("aliq_iss_atual")) or 5.0
        else:
            aliq_icms_saida = 0.0
            regra_icms_txt = "Locação de Bens Móveis (Sem ICMS/ISS)"
            aliq_iss_saida = 0.0

        icms_efetiva_frac = (aliq_icms_saida / 100.0) * bit_fator_base * fator_icms_iss
        iss_efetiva_frac = (aliq_iss_saida / 100.0) * fator_icms_iss
        difal_saida_frac = 0.0
        if natureza == "PRODUTO" and not venda_interna and not contribuinte_dest:
            intra_dest = UF_INTERNAL_RATES.get(uf_destino, 17.0)
            if intra_dest > aliq_icms_saida:
                difal_saida_frac = ((intra_dest - aliq_icms_saida) / 100.0) * fator_icms_iss

        # Margem de lucro alvo -> gross-up sobre tributos por dentro
        v_unit = _f(item.get("valor_unitario_venda"))
        if usar_margem_alvo and margem_alvo_perc is not None:
            carga_por_dentro = icms_efetiva_frac + iss_efetiva_frac + difal_saida_frac + pis_cofins_vigente
            denom = max(0.05, 1.0 - carga_por_dentro - (margem_alvo_perc / 100.0))
            v_total = _r2(compra["custo_liquido_real"] / denom) if compra["custo_liquido_real"] > 0 else _r2(qtd * v_unit)
            v_unit = _r2(v_total / qtd) if qtd > 0 else v_total
        else:
            v_total = _r2(qtd * v_unit)

        bc_icms_saida = _r2(v_total * bit_fator_base) if aliq_icms_saida > 0 else 0.0
        icms_val = _r2(bc_icms_saida * (aliq_icms_saida / 100.0) * fator_icms_iss) if aliq_icms_saida > 0 else 0.0
        iss_val = _r2(v_total * iss_efetiva_frac) if aliq_iss_saida > 0 else 0.0
        pis_val = _r2(v_total * (0.0165 if pis_cofins_vigente > 0 else 0.0))
        cofins_val = _r2(v_total * (0.0760 if pis_cofins_vigente > 0 else 0.0))
        difal_saida_val = _r2(v_total * difal_saida_frac)

        # IPI / ST na saida
        aliq_ipi_saida = _f(item.get("aliq_ipi_perc")) if natureza == "PRODUTO" else 0.0
        ipi_saida_val = _r2(v_total * (aliq_ipi_saida / 100.0))

        mva_orig_s = _f(item.get("mva_percent"))
        mva_aj_s = mva_orig_s
        bc_st_saida = 0.0
        icms_st_saida_val = 0.0
        intra_dest_s = UF_INTERNAL_RATES.get(uf_destino, 17.0)
        if natureza == "PRODUTO" and not venda_interna and tem_st and contribuinte_dest and mva_orig_s > 0:
            mva_aj_s = (((1.0 + mva_orig_s / 100.0) * (1.0 - aliq_icms_saida / 100.0) / (1.0 - intra_dest_s / 100.0)) - 1.0) * 100.0
            bc_st_saida = _r2((v_total + ipi_saida_val) * (1.0 + max(0.0, mva_aj_s) / 100.0) * bit_fator_base)
            icms_st_saida_val = _r2(max(0.0, (bc_st_saida * (intra_dest_s / 100.0) * fator_icms_iss) - icms_val))

        calc_saida = calculate_single_item(
            db,
            tenant_id,
            {
                "item_id": str(idx),
                "ncm_codigo": ncm if natureza != "SERVICO" else None,
                "nbs_codigo": nbs if natureza == "SERVICO" else None,
                "direcao": "SAIDA",
                "regime_emitente": "REGULAR",
                "condicao_adquirente": "ENTE_PUBLICO" if is_public else "PADRAO",
                "data_fato_gerador": dt.isoformat(),
                "uf_origem": uf_origem,
                "municipio_ibge_origem": mun_origem,
                "uf_destino": uf_destino,
                "municipio_ibge_destino": mun_destino,
                "valor_mercadoria": v_total,
                "icms": icms_val,
                "iss": iss_val,
                "pis": pis_val,
                "cofins": cofins_val,
                "ipi": ipi_saida_val,
                "redutor_gov_cbs_perc": redutor_gov_perc,
                "esfera_gov_destino": esfera_gov,
            },
        )

        cbs_deb = _f(calc_saida["valores"]["cbs"])
        ibs_uf_deb = _f(calc_saida["valores"]["ibs_uf"])
        ibs_mun_deb = _f(calc_saida["valores"]["ibs_mun"])
        ibs_deb = _r2(ibs_uf_deb + ibs_mun_deb)
        v_bc_ibscbs = _f(calc_saida["base_calculo"])
        aliq_cbs_s = _f(calc_saida["aliquotas"]["cbs_efetiva"])
        aliq_ibs_uf_s = _f(calc_saida["aliquotas"]["ibs_uf_efetiva"])
        aliq_ibs_mun_s = _f(calc_saida["aliquotas"]["ibs_mun_efetiva"])

        cst_icms_venda = "060" if (venda_interna and tem_st and natureza == "PRODUTO") else ("010" if icms_st_saida_val > 0 else "000")

        cascata_venda = [
            {"etapa": "1. Valor Bruto da Venda", "formula": f"{qtd:.2f} × {_brl(v_unit)}", "base": v_total, "aliquota": 0.0, "valor": v_total, "natureza_trib": "Base Inicial"},
            {"etapa": f"2. ICMS Próprio ({regra_icms_txt} • CST {cst_icms_venda})", "formula": "Não incidente (ST retida)" if (venda_interna and tem_st and natureza == "PRODUTO") else f"Venda{'×0,4118(BIT)' if eh_bit else ''}×%×{fator_icms_iss*100:.0f}%", "base": bc_icms_saida, "aliquota": _r2(aliq_icms_saida * fator_icms_iss), "valor": icms_val, "natureza_trib": "Não Incidente" if (venda_interna and tem_st and natureza == "PRODUTO") else "Por Dentro"},
            {"etapa": f"3. (+) ICMS-ST na Saída (MVA Aj. {_pct(mva_aj_s)})", "formula": "(Venda+IPI)×(1+MVA) - ICMS" if icms_st_saida_val > 0 else "Não aplicável", "base": bc_st_saida, "aliquota": _r2(intra_dest_s * fator_icms_iss) if icms_st_saida_val > 0 else 0.0, "valor": icms_st_saida_val, "natureza_trib": "Por Fora" if icms_st_saida_val > 0 else "Não Aplicável"},
            {"etapa": "4. DIFAL na Saída (Não Contribuinte)", "formula": "Venda × (Intra - Inter)" if difal_saida_val > 0 else "Não aplicável", "base": v_total if difal_saida_val > 0 else 0.0, "aliquota": _r2(difal_saida_frac * 100.0), "valor": difal_saida_val, "natureza_trib": "Por Dentro" if difal_saida_val > 0 else "Não Aplicável"},
            {"etapa": "5. (+) IPI / Imposto Seletivo Saída", "formula": "Venda × % IPI", "base": v_total if aliq_ipi_saida > 0 else 0.0, "aliquota": aliq_ipi_saida, "valor": ipi_saida_val, "natureza_trib": "Por Fora" if ipi_saida_val > 0 else "Não Aplicável"},
            {"etapa": "6. ISS na Saída (Serviços)", "formula": f"Serviço × % ISS × {fator_icms_iss*100:.0f}%" if aliq_iss_saida > 0 else "Não aplicável", "base": v_total if aliq_iss_saida > 0 else 0.0, "aliquota": _r2(aliq_iss_saida * fator_icms_iss), "valor": iss_val, "natureza_trib": "Por Dentro" if iss_val > 0 else "Não Aplicável"},
            {"etapa": "7. PIS / COFINS na Saída", "formula": "Venda × (1,65% + 7,60%)" if pis_cofins_vigente > 0 else f"Extintos em {ano}", "base": v_total if pis_cofins_vigente > 0 else 0.0, "aliquota": 9.25 if pis_cofins_vigente > 0 else 0.0, "valor": _r2(pis_val + cofins_val), "natureza_trib": "Por Dentro" if pis_cofins_vigente > 0 else "Extinto"},
            {"etapa": "8. (+) CBS na Saída (Por Fora)", "formula": "Base Líq. × % CBS Efetiva", "base": v_bc_ibscbs, "aliquota": aliq_cbs_s, "valor": _r2(cbs_deb), "natureza_trib": "Por Fora (vNFTot)"},
            {"etapa": "9. (+) IBS Estadual (UF) na Saída", "formula": "Base Líq. × % IBS UF", "base": v_bc_ibscbs, "aliquota": aliq_ibs_uf_s, "valor": _r2(ibs_uf_deb), "natureza_trib": "Por Fora (vNFTot)"},
            {"etapa": "10. (+) IBS Municipal na Saída", "formula": "Base Líq. × % IBS Mun", "base": v_bc_ibscbs, "aliquota": aliq_ibs_mun_s, "valor": _r2(ibs_mun_deb), "natureza_trib": "Por Fora (vNFTot)"},
        ]

        tot_receita_bruta += v_total
        tot_custo_bruto += compra["c_mercadoria"]
        tot_frete_compra += compra["v_frete"]
        tot_ipi_compra += compra["v_ipi"]
        tot_icms_st_compra += compra["v_icms_st_entrada"]
        tot_difal_compra += compra["v_difal_entrada"]
        tot_icms_orig_compra += compra["v_icms_orig"]
        tot_total_nota_compra += compra["total_nota_compra"]
        tot_cbs_debito += cbs_deb
        tot_ibs_uf_debito += ibs_uf_deb
        tot_ibs_mun_debito += ibs_mun_deb
        tot_icms_debito += icms_val
        tot_icms_st_saida += icms_st_saida_val
        tot_difal_saida += difal_saida_val
        tot_ipi_saida += ipi_saida_val
        tot_iss_debito += iss_val
        tot_pis_cofins_debito += (pis_val + cofins_val)

        tot_cbs_credito += compra["cred_cbs"]
        tot_ibs_credito += compra["cred_ibs"]
        tot_pis_cofins_credito += compra["cred_pis_cofins"]
        tot_icms_credito += compra["cred_icms_entrada"]

        espelho_itens.append({
            "ordem": idx,
            "descricao": item.get("descricao") or f"Item {idx}",
            "natureza": natureza,
            "ncm_nbs": ncm or nbs or "—",
            "cst": calc_saida["enquadramento"]["cst_codigo"],
            "cclasstrib": calc_saida["enquadramento"]["cclasstrib_codigo"],
            "cst_icms": cst_icms_venda,
            "tem_st": tem_st,
            "eh_bit": eh_bit,
            "quantidade": qtd,
            "valor_unitario": _r2(v_unit),
            "valor_total": v_total,
            "base_ibscbs": _r2(v_bc_ibscbs),
            "aliq_cbs_perc": aliq_cbs_s,
            "valor_cbs": _r2(cbs_deb),
            "aliq_ibs_perc": _r2(aliq_ibs_uf_s + aliq_ibs_mun_s),
            "valor_ibs": ibs_deb,
            "valor_icms": icms_val,
            "valor_icms_st": icms_st_saida_val,
            "valor_ipi": ipi_saida_val,
            "valor_iss": iss_val,
            "valor_pis_cofins": _r2(pis_val + cofins_val),
        })

        memoria_itens.append({
            "ordem": idx,
            "descricao": item.get("descricao") or f"Item {idx}",
            "natureza": natureza,
            "fornecedor": sup_info["razao_social"],
            "uf_fornecedor": (item.get("uf_fornecedor") or sup_info.get("uf") or uf_origem),
            "regime_fornecedor": regime_forn,
            "tem_st": tem_st,
            "eh_bit": eh_bit,
            "regra_icms_saida": regra_icms_txt,
            "custo_bruto": compra["c_mercadoria"],
            "total_nota_compra": compra["total_nota_compra"],
            "credito_cbs": compra["cred_cbs"],
            "credito_ibs": compra["cred_ibs"],
            "credito_legado": _r2(compra["cred_pis_cofins"] + compra["cred_icms_entrada"]),
            "custo_liquido": compra["custo_liquido_real"],
            "valor_unitario_venda_calc": _r2(v_unit),
            "valor_venda_total": v_total,
            "base_calculo_saida": _r2(v_bc_ibscbs),
            "debito_cbs": _r2(cbs_deb),
            "debito_ibs_uf": _r2(ibs_uf_deb),
            "debito_ibs_mun": _r2(ibs_mun_deb),
            "debito_icms_iss": _r2(icms_val + iss_val),
            "debito_pis_cofins": _r2(pis_val + cofins_val),
            "cascata_compra": compra["cascata_compra"],
            "cascata_venda": cascata_venda,
        })

    tot_tributos_por_dentro = _r2(tot_icms_debito + tot_difal_saida + tot_iss_debito + tot_pis_cofins_debito)
    tot_tributos_por_fora = _r2(tot_cbs_debito + tot_ibs_uf_debito + tot_ibs_mun_debito + tot_icms_st_saida + tot_ipi_saida)
    tot_tributos_venda = _r2(tot_tributos_por_dentro + tot_tributos_por_fora)
    tot_creditos = _r2(tot_cbs_credito + tot_ibs_credito + tot_pis_cofins_credito + tot_icms_credito)
    receita_liquida = _r2(tot_receita_bruta - tot_tributos_por_dentro)
    custo_liquido = _r2(tot_total_nota_compra - tot_creditos)
    lucro_bruto = _r2(receita_liquida - custo_liquido)
    margem_liq = _r2((lucro_bruto / tot_receita_bruta * 100.0) if tot_receita_bruta > 0 else 0.0)

    return {
        "ano": ano,
        "fator_transicao_icms_iss": fator_icms_iss,
        "aliquotas_calendario": {
            "cbs_aplicacao": float(rates.cbs_apl),
            "cbs_referencia": float(rates.cbs_ref),
            "ibs_uf_aplicacao": float(rates.ibs_uf_apl),
            "ibs_mun_aplicacao": float(rates.ibs_mun_apl),
        },
        "espelho_itens": espelho_itens,
        "memoria_itens": memoria_itens,
        "totais": {
            "receita_bruta": _r2(tot_receita_bruta),
            "v_nftot": _r2(tot_receita_bruta + tot_tributos_por_fora),
            "cbs_debito": _r2(tot_cbs_debito),
            "ibs_uf_debito": _r2(tot_ibs_uf_debito),
            "ibs_mun_debito": _r2(tot_ibs_mun_debito),
            "ibs_debito": _r2(tot_ibs_uf_debito + tot_ibs_mun_debito),
            "icms_debito": _r2(tot_icms_debito),
            "icms_st_saida": _r2(tot_icms_st_saida),
            "difal_saida": _r2(tot_difal_saida),
            "ipi_saida": _r2(tot_ipi_saida),
            "iss_debito": _r2(tot_iss_debito),
            "pis_cofins_debito": _r2(tot_pis_cofins_debito),
            "tributos_por_dentro": tot_tributos_por_dentro,
            "tributos_por_fora": tot_tributos_por_fora,
            "tributos_venda_total": tot_tributos_venda,
            "carga_efetiva_perc": _r2((tot_tributos_venda / tot_receita_bruta * 100.0) if tot_receita_bruta > 0 else 0.0),
            "receita_liquida": receita_liquida,
            "custo_bruto": _r2(tot_custo_bruto),
            "frete_compra": _r2(tot_frete_compra),
            "ipi_compra": _r2(tot_ipi_compra),
            "icms_st_compra": _r2(tot_icms_st_compra),
            "difal_compra": _r2(tot_difal_compra),
            "icms_orig_compra": _r2(tot_icms_orig_compra),
            "total_nota_compra": _r2(tot_total_nota_compra),
            "cbs_credito": _r2(tot_cbs_credito),
            "ibs_credito": _r2(tot_ibs_credito),
            "icms_credito": _r2(tot_icms_credito),
            "pis_cofins_credito": _r2(tot_pis_cofins_credito),
            "creditos_legados": _r2(tot_pis_cofins_credito + tot_icms_credito),
            "creditos_total": tot_creditos,
            "custo_liquido": custo_liquido,
            "cbs_liquido_recolher": _r2(max(0.0, tot_cbs_debito - tot_cbs_credito)),
            "ibs_liquido_recolher": _r2(max(0.0, (tot_ibs_uf_debito + tot_ibs_mun_debito) - tot_ibs_credito)),
            "lucro_bruto": lucro_bruto,
            "margem_liquida_perc": margem_liq,
        },
        "gov_eval": gov_eval,
    }


def _build_insights(sim_ano: Dict[str, Any], atual_2026: Dict[str, Any], cliente: Dict[str, Any], items: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    ano = sim_ano["ano"]
    tots = sim_ano["totais"]
    tots_26 = atual_2026["totais"]
    insights: List[Dict[str, str]] = []

    if ano >= 2027:
        insights.append({
            "titulo": f"Extinção de PIS/COFINS e Entrada Real da CBS em {ano} (Art. 347 LC 214/2025)",
            "nivel": "INFO",
            "texto": (
                f"Em {ano}, PIS e COFINS deixam de incidir (economia de {_brl(tots_26['pis_cofins_debito'])} frente a 2026) e entram CBS ({_pct(sim_ano['aliquotas_calendario']['cbs_aplicacao'])}, "
                f"com redutor de 0,10 p.p. do Art. 347) + IBS ({_pct(sim_ano['aliquotas_calendario']['ibs_uf_aplicacao'] + sim_ano['aliquotas_calendario']['ibs_mun_aplicacao'])})."
            ),
        })

    if any(m.get("tem_st") for m in sim_ano["memoria_itens"]):
        insights.append({
            "titulo": "Regra de Substituição Tributária (ST) e BIT Aplicada",
            "nivel": "INFO",
            "texto": (
                "Para itens sujeitos a ST, a entrada calcula MVA Ajustada, Base ST e ICMS-ST Retido no custo. "
                "Nas vendas dentro do mesmo estado, o ICMS próprio destacado na saída é zerado (0,00% — CST 060), evitando bitributação. "
                "Quando marcado BIT, a redução de base de cálculo (carga efetiva 7%) é aplicada automaticamente na base de ICMS/ST."
            ),
        })

    regimes = {m["regime_fornecedor"] for m in sim_ano["memoria_itens"]}
    if any(r in regimes for r in ("SIMPLES_DAS", "MEI", "PENDENTE_COMPROVACAO")):
        insights.append({
            "titulo": "Impacto do Fornecedor Simples Nacional / MEI no Crédito (Art. 47 LC 214/2025)",
            "nivel": "ALERTA",
            "texto": (
                "Fornecedor no Simples DAS ou MEI não transfere crédito integral na entrada, elevando o Custo Líquido Real e o CBS/IBS líquido a recolher."
            ),
        })
    else:
        insights.append({
            "titulo": "Aproveitamento Integral de Crédito na Entrada (Não Cumulatividade Plena)",
            "nivel": "SUCESSO",
            "texto": (
                f"Fornecedor(es) no Regime Regular geram {_brl(tots['cbs_credito'])} de crédito CBS e {_brl(tots['ibs_credito'])} de crédito IBS, "
                f"reduzindo o custo total da compra de {_brl(tots['total_nota_compra'])} para {_brl(tots['custo_liquido'])}."
            ),
        })

    if sim_ano.get("gov_eval"):
        g = sim_ano["gov_eval"]
        insights.append({
            "titulo": "Compras Governamentais — Redutor e Destinação (Arts. 472 e 473 LC 214/2025)",
            "nivel": "INFO",
            "texto": f"Cliente Ente Público ({cliente.get('esfera_ente_publico') or 'Público'}). {g.get('justificativa_redutor', '')}",
        })

    return insights


def run_homologation_simulation(
    db: Session,
    tenant_id: str,
    company_id: Optional[UUID],
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    ano = int(payload.get("ano") or 2027)
    cliente = payload.get("cliente") or {}
    items = payload.get("itens") or []
    if not items:
        raise HTTPException(status_code=400, detail="Informe ao menos um item para simular na homologação.")

    usar_margem_alvo = bool(payload.get("usar_margem_alvo", False))
    margem_alvo_perc = _f(payload.get("margem_alvo_perc")) if payload.get("margem_alvo_perc") is not None else None

    company = db.query(Company).filter(Company.id == company_id).first() if company_id else None
    if not company:
        company = db.query(Company).filter(Company.tenant_id == tenant_id).first()

    sim_ano = _simulate_for_year(
        db, tenant_id, company, cliente, items, ano,
        usar_margem_alvo=usar_margem_alvo, margem_alvo_perc=margem_alvo_perc
    )
    sim_2026 = sim_ano if ano == 2026 else _simulate_for_year(
        db, tenant_id, company, cliente, items, 2026,
        usar_margem_alvo=usar_margem_alvo, margem_alvo_perc=margem_alvo_perc
    )

    cenarios_anos = []
    for yr in (2026, 2027, 2029, 2033):
        s_yr = sim_ano if yr == ano else (sim_2026 if yr == 2026 else _simulate_for_year(db, tenant_id, company, cliente, items, yr))
        cenarios_anos.append({"ano": yr, **s_yr["totais"]})

    cenario_forn_regular = _simulate_for_year(db, tenant_id, company, cliente, items, ano, override_supplier_regime="REGULAR")
    cenario_forn_simples = _simulate_for_year(db, tenant_id, company, cliente, items, ano, override_supplier_regime="SIMPLES_DAS")

    reequilibrio = None
    tots = sim_ano["totais"]
    tots26 = sim_2026["totais"]
    if tots["receita_bruta"] > 0 and tots26["margem_liquida_perc"] != tots["margem_liquida_perc"]:
        delta_carga = tots["tributos_venda_total"] - tots26["tributos_venda_total"] - (tots["creditos_total"] - tots26["creditos_total"])
        reequilibrio = {
            "preco_atual": tots["receita_bruta"],
            "preco_reequilibrado": _r2(max(0.0, tots["receita_bruta"] + delta_carga)),
            "variacao_valor": _r2(delta_carga),
            "variacao_perc": _r2((delta_carga / tots["receita_bruta"]) * 100.0),
        }

    insights = _build_insights(sim_ano, sim_2026, cliente, items)

    emitente_info = {
        "razao_social": company.razao_social if company else "Empresa Emitente",
        "cnpj": company.cnpj if company else "",
        "uf": (company.state.sigla if company and company.state else "MT"),
        "municipio_ibge": (
            getattr(company, "municipio_ibge", None)
            or (str(company.city.ibge_id) if company and getattr(company, "city", None) and getattr(company.city, "ibge_id", None) else None)
            or ""
        ),
    }

    return {
        "ano_selecionado": ano,
        "usar_margem_alvo": usar_margem_alvo,
        "margem_alvo_perc": margem_alvo_perc,
        "emitente": emitente_info,
        "cliente": cliente,
        "oportunidade": payload.get("oportunidade"),
        "espelho_nota": {
            "titulo": "ESPELHO DA NOTA FISCAL — AMBIENTE DE HOMOLOGAÇÃO (SEM VALOR FISCAL)",
            "data_emissao_simulada": f"15/01/{ano}",
            "serie": "HOMOLOG",
            "itens": sim_ano["espelho_itens"],
            "totais": sim_ano["totais"],
        },
        "drv": {
            "regime_atual_2026": sim_2026["totais"],
            "cenario_simulado": sim_ano["totais"],
            "reequilibrio_art_374": reequilibrio,
        },
        "cenarios": {
            "linha_do_tempo": cenarios_anos,
            "comparativo_fornecedor": {
                "regular": cenario_forn_regular["totais"],
                "simples_das": cenario_forn_simples["totais"],
            },
        },
        "memoria_calculo": sim_ano["memoria_itens"],
        "insights_legislacao": insights,
    }


def list_scenarios(
    db: Session,
    tenant_id: str,
    company_id: Optional[UUID] = None,
    user_id: Optional[str] = None,
    only_mine: bool = False,
) -> List[Dict[str, Any]]:
    q = db.query(IbsCbsHomologationScenario).filter(IbsCbsHomologationScenario.tenant_id == tenant_id)
    if company_id:
        q = q.filter(IbsCbsHomologationScenario.company_id == company_id)
    if only_mine and user_id:
        q = q.filter(IbsCbsHomologationScenario.user_id == str(user_id))
    rows = q.order_by(IbsCbsHomologationScenario.updated_at.desc()).limit(100).all()
    out = []
    for r in rows:
        t = (r.resultado_json or {}).get("drv", {}).get("cenario_simulado", {})
        cli = (r.payload_json or {}).get("cliente", {})
        out.append({
            "id": str(r.id),
            "titulo": r.titulo,
            "observacoes": r.observacoes,
            "ano_cenario": r.ano_cenario,
            "oportunidade_ref": r.oportunidade_ref,
            "user_id": r.user_id,
            "user_name": r.user_name,
            "cliente_nome": cli.get("razao_social") or "-",
            "cliente_uf": cli.get("uf") or "-",
            "receita_bruta": t.get("receita_bruta", 0),
            "tributos_venda_total": t.get("tributos_venda_total", 0),
            "carga_efetiva_perc": t.get("carga_efetiva_perc", 0),
            "margem_liquida_perc": t.get("margem_liquida_perc", 0),
            "payload_json": r.payload_json,
            "resultado_json": r.resultado_json,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        })
    return out


def create_scenario(
    db: Session,
    tenant_id: str,
    company_id: Optional[UUID],
    user_id: str,
    user_name: str,
    body: Dict[str, Any],
) -> Dict[str, Any]:
    titulo = (body.get("titulo") or "").strip() or f"Ensaio {body.get('ano', 2027)}"
    sim_payload = body.get("payload") or body
    resultado = run_homologation_simulation(db, tenant_id, company_id, sim_payload)
    opp_ref = (sim_payload.get("oportunidade") or {}).get("numero_orcamento") or body.get("oportunidade_ref")
    rec = IbsCbsHomologationScenario(
        tenant_id=tenant_id,
        company_id=company_id,
        user_id=str(user_id),
        user_name=user_name,
        titulo=titulo,
        observacoes=body.get("observacoes"),
        ano_cenario=int(sim_payload.get("ano") or 2027),
        oportunidade_ref=opp_ref,
        payload_json=sim_payload,
        resultado_json=resultado,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return {"id": str(rec.id), "titulo": rec.titulo, "resultado": resultado}


def update_scenario(
    db: Session,
    tenant_id: str,
    company_id: Optional[UUID],
    scenario_id: UUID,
    body: Dict[str, Any],
) -> Dict[str, Any]:
    rec = db.query(IbsCbsHomologationScenario).filter(
        IbsCbsHomologationScenario.id == scenario_id,
        IbsCbsHomologationScenario.tenant_id == tenant_id,
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Ensaio não encontrado.")
    sim_payload = body.get("payload") or rec.payload_json
    resultado = run_homologation_simulation(db, tenant_id, company_id, sim_payload)
    if body.get("titulo"):
        rec.titulo = body["titulo"].strip()
    if "observacoes" in body:
        rec.observacoes = body["observacoes"]
    rec.ano_cenario = int(sim_payload.get("ano") or 2027)
    rec.payload_json = sim_payload
    rec.resultado_json = resultado
    db.commit()
    db.refresh(rec)
    return {"id": str(rec.id), "titulo": rec.titulo, "resultado": resultado}


def duplicate_scenario(db: Session, tenant_id: str, scenario_id: UUID, user_id: str, user_name: str) -> Dict[str, Any]:
    rec = db.query(IbsCbsHomologationScenario).filter(
        IbsCbsHomologationScenario.id == scenario_id,
        IbsCbsHomologationScenario.tenant_id == tenant_id,
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Ensaio não encontrado.")
    copy_rec = IbsCbsHomologationScenario(
        tenant_id=tenant_id,
        company_id=rec.company_id,
        user_id=str(user_id),
        user_name=user_name,
        titulo=f"{rec.titulo} (Cópia)",
        observacoes=rec.observacoes,
        ano_cenario=rec.ano_cenario,
        oportunidade_ref=rec.oportunidade_ref,
        payload_json=rec.payload_json,
        resultado_json=rec.resultado_json,
    )
    db.add(copy_rec)
    db.commit()
    db.refresh(copy_rec)
    return {"id": str(copy_rec.id), "titulo": copy_rec.titulo}


def delete_scenario(db: Session, tenant_id: str, scenario_id: UUID) -> bool:
    rec = db.query(IbsCbsHomologationScenario).filter(
        IbsCbsHomologationScenario.id == scenario_id,
        IbsCbsHomologationScenario.tenant_id == tenant_id,
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Ensaio não encontrado.")
    db.delete(rec)
    db.commit()
    return True


def build_espelho_pdf(sim: Dict[str, Any]) -> bytes:
    import weasyprint

    emit = sim.get("emitente") or {}
    cli = sim.get("cliente") or {}
    esp = sim.get("espelho_nota") or {}
    tots = esp.get("totais") or {}
    itens = esp.get("itens") or []
    ano = sim.get("ano_selecionado", 2027)

    rows_html = ""
    for it in itens:
        flags = " • ".join([x for x in ("ST" if it.get("tem_st") else "", "BIT" if it.get("eh_bit") else "") if x])
        rows_html += f"""
        <tr>
          <td>{it['ordem']}</td>
          <td><strong>{it['descricao']}</strong><br/><span class="sub">{it['natureza']} {('• ' + flags) if flags else ''}</span></td>
          <td class="mono">{it['ncm_nbs']}</td>
          <td class="mono">{it['cst']} / {it['cclasstrib']} (ICMS {it.get('cst_icms','000')})</td>
          <td class="num">{it['quantidade']:.2f}</td>
          <td class="num">{_brl(it['valor_unitario'])}</td>
          <td class="num">{_brl(it['valor_total'])}</td>
          <td class="num">{_brl(it['valor_cbs'])}</td>
          <td class="num">{_brl(it['valor_ibs'])}</td>
          <td class="num">{_brl(it['valor_icms'] + it['valor_iss'])}</td>
          <td class="num">{_brl(it.get('valor_icms_st', 0))}</td>
        </tr>
        """

    html = f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8" />
<style>
  @page {{ size: A4 landscape; margin: 12mm; }}
  body {{ font-family: Arial, Helvetica, sans-serif; font-size: 9.5px; color: #0f172a; }}
  .banner {{ background: #fef3c7; border: 1.5px dashed #d97706; color: #92400e; text-align: center; padding: 6px; font-weight: 700; margin-bottom: 10px; }}
  .header {{ display: flex; justify-content: space-between; border-bottom: 2px solid #0f172a; padding-bottom: 8px; margin-bottom: 10px; }}
  .box-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 10px; }}
  .box {{ border: 1px solid #cbd5e1; border-radius: 4px; padding: 8px; }}
  .box h4 {{ margin: 0 0 4px 0; font-size: 9px; text-transform: uppercase; color: #475569; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 10px; }}
  th {{ background: #0f172a; color: #fff; text-align: left; padding: 5px; font-size: 8.5px; }}
  td {{ border-bottom: 1px solid #e2e8f0; padding: 5px; vertical-align: top; }}
  .num {{ text-align: right; white-space: nowrap; }}
  .mono {{ font-family: monospace; }}
  .sub {{ font-size: 8px; color: #64748b; }}
  .totals {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 8px; }}
  .kpi {{ border: 1px solid #cbd5e1; border-radius: 4px; padding: 6px; background: #f8fafc; }}
  .kpi span {{ display: block; font-size: 8px; color: #64748b; text-transform: uppercase; }}
  .kpi strong {{ font-size: 11px; color: #0f172a; }}
</style></head><body>
  <div class="banner">AMBIENTE DE HOMOLOGAÇÃO CONTÁBIL/FISCAL ({ano}) — ESPELHO SIMULADO SEM VALOR FISCAL</div>
  <div class="header">
    <div><h2 style="margin:0;">ESPELHO DE NOTA FISCAL (NF-e / NFS-e)</h2><div>Competência Simulada: {esp.get('data_emissao_simulada')} • Série: {esp.get('serie')}</div></div>
    <div style="text-align:right;"><strong>{emit.get('razao_social')}</strong><div>CNPJ: {emit.get('cnpj')} • UF: {emit.get('uf')}</div></div>
  </div>
  <div class="box-grid">
    <div class="box"><h4>Destinatário / Tomador</h4><strong>{cli.get('razao_social') or 'Cliente'}</strong><div>CNPJ/CPF: {cli.get('cnpj') or 'Não informado'} • Tipo: {cli.get('tipo') or 'PRIVADO'}</div><div>UF Destino: {cli.get('uf') or '-'} • IBGE: {cli.get('municipio_ibge') or '-'}</div></div>
    <div class="box"><h4>Totais da Operação (LC 214/2025)</h4><div>Valor Produtos/Serviços: <strong>{_brl(tots.get('receita_bruta', 0))}</strong></div><div>Total Tributos Venda: <strong>{_brl(tots.get('tributos_venda_total', 0))}</strong> ({_pct(tots.get('carga_efetiva_perc', 0))})</div><div>Total Documento (vNFTot): <strong>{_brl(tots.get('v_nftot', 0))}</strong></div></div>
  </div>
  <table>
    <thead><tr><th>#</th><th>Descrição</th><th>NCM/NBS</th><th>CST / cClassTrib</th><th class="num">Qtd</th><th class="num">V. Unit</th><th class="num">V. Total</th><th class="num">CBS ({ano})</th><th class="num">IBS ({ano})</th><th class="num">ICMS/ISS</th><th class="num">ICMS-ST</th></tr></thead>
    <tbody>{rows_html}</tbody>
  </table>
  <div class="totals">
    <div class="kpi"><span>CBS Débito</span><strong>{_brl(tots.get('cbs_debito', 0))}</strong></div>
    <div class="kpi"><span>IBS UF + Mun</span><strong>{_brl(tots.get('ibs_debito', 0))}</strong></div>
    <div class="kpi"><span>ICMS / ISS</span><strong>{_brl(tots.get('icms_debito', 0) + tots.get('iss_debito', 0))}</strong></div>
    <div class="kpi"><span>ICMS-ST / IPI</span><strong>{_brl(tots.get('icms_st_saida', 0) + tots.get('ipi_saida', 0))}</strong></div>
    <div class="kpi"><span>PIS / COFINS</span><strong>{_brl(tots.get('pis_cofins_debito', 0))}</strong></div>
    <div class="kpi"><span>Valor Total Nota (vNFTot)</span><strong>{_brl(tots.get('v_nftot', 0))}</strong></div>
  </div>
</body></html>"""
    return weasyprint.HTML(string=html).write_pdf()


def build_drv_pdf(sim: Dict[str, Any]) -> bytes:
    import weasyprint

    emit = sim.get("emitente") or {}
    cli = sim.get("cliente") or {}
    drv = sim.get("drv") or {}
    t26 = drv.get("regime_atual_2026") or {}
    tano = drv.get("cenario_simulado") or {}
    ano = sim.get("ano_selecionado", 2027)
    insights = sim.get("insights_legislacao") or []
    mem = sim.get("memoria_calculo") or []

    ins_html = "".join(f"<li><strong>{i['titulo']}:</strong> {i['texto']}</li>" for i in insights)
    casc_html = ""
    for m in mem:
        comp_rows = "".join(
            f"<tr><td>{c['etapa']}</td><td class='sub'>{c['formula']}</td><td class='num'>{_brl(c['base'])}</td><td class='num'>{_pct(c['aliquota'])}</td><td class='num'>{_brl(c['valor'])}</td><td>{c['efeito']}</td></tr>"
            for c in (m.get("cascata_compra") or [])
        )
        vend_rows = "".join(
            f"<tr><td>{v['etapa']}</td><td class='sub'>{v['formula']}</td><td class='num'>{_brl(v['base'])}</td><td class='num'>{_pct(v['aliquota'])}</td><td class='num'>{_brl(v['valor'])}</td><td>{v['natureza_trib']}</td></tr>"
            for v in (m.get("cascata_venda") or [])
        )
        casc_html += f"""
        <div style="margin-top:10px; page-break-inside: avoid;">
          <div style="font-weight:700; background:#e2e8f0; padding:4px 6px;">Item {m['ordem']}: {m['descricao']} ({m['fornecedor']} • {m['regime_fornecedor']})</div>
          <div style="font-weight:700; margin:4px 0 2px 0;">Composição da Compra (Produto + Impostos)</div>
          <table><thead><tr><th>Etapa</th><th>Fórmula da Base</th><th class="num">Base (R$)</th><th class="num">%</th><th class="num">Valor (R$)</th><th>Efeito</th></tr></thead><tbody>{comp_rows}</tbody></table>
          <div style="font-weight:700; margin:4px 0 2px 0;">Composição da Venda (Preço + Impostos)</div>
          <table><thead><tr><th>Etapa</th><th>Fórmula da Base</th><th class="num">Base (R$)</th><th class="num">%</th><th class="num">Valor (R$)</th><th>Natureza</th></tr></thead><tbody>{vend_rows}</tbody></table>
        </div>
        """

    html = f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8" />
<style>
  @page {{ size: A4 portrait; margin: 12mm; }}
  body {{ font-family: Arial, Helvetica, sans-serif; font-size: 9px; color: #0f172a; }}
  .header {{ border-bottom: 2px solid #0f172a; padding-bottom: 6px; margin-bottom: 10px; }}
  h2 {{ margin: 0 0 3px 0; }}
  h3 {{ margin: 12px 0 5px 0; font-size: 10.5px; text-transform: uppercase; border-bottom: 1px solid #cbd5e1; padding-bottom: 2px; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 6px; }}
  th {{ background: #0f172a; color: #fff; text-align: left; padding: 4px; font-size: 8px; }}
  td {{ border-bottom: 1px solid #e2e8f0; padding: 4px; }}
  .num {{ text-align: right; white-space: nowrap; }}
  .sub {{ font-size: 7.5px; color: #475569; }}
  .bold {{ font-weight: 700; background: #f8fafc; }}
  ul {{ margin: 4px 0; padding-left: 16px; line-height: 1.4; }}
</style></head><body>
  <div class="header">
    <h2>DRV DA VENDA &amp; COMPOSIÇÃO TRIBUTÁRIA DETALHADA ({ano})</h2>
    <div>Emitente: <strong>{emit.get('razao_social')}</strong> | Cliente: <strong>{cli.get('razao_social') or 'Simulação'}</strong> ({cli.get('uf') or '-'})</div>
  </div>
  <h3>1. Demonstrativo Comparativo de Resultado (2026 vs {ano})</h3>
  <table>
    <thead><tr><th>Linha da DRV</th><th class="num">Regime Atual (2026)</th><th class="num">Cenário {ano}</th></tr></thead>
    <tbody>
      <tr><td>(+) Receita Bruta da Operação</td><td class="num">{_brl(t26.get('receita_bruta', 0))}</td><td class="num">{_brl(tano.get('receita_bruta', 0))}</td></tr>
      <tr><td>(–) PIS / COFINS</td><td class="num">{_brl(t26.get('pis_cofins_debito', 0))}</td><td class="num">{_brl(tano.get('pis_cofins_debito', 0))}</td></tr>
      <tr><td>(–) ICMS Próprio / DIFAL / ISS (Por Dentro)</td><td class="num">{_brl(t26.get('icms_debito', 0) + t26.get('difal_saida', 0) + t26.get('iss_debito', 0))}</td><td class="num">{_brl(tano.get('icms_debito', 0) + tano.get('difal_saida', 0) + tano.get('iss_debito', 0))}</td></tr>
      <tr class="bold"><td>(=) Receita Líquida</td><td class="num">{_brl(t26.get('receita_liquida', 0))}</td><td class="num">{_brl(tano.get('receita_liquida', 0))}</td></tr>
      <tr><td>(–) Custo das Mercadorias / Serviços (Compra)</td><td class="num">{_brl(t26.get('custo_bruto', 0))}</td><td class="num">{_brl(tano.get('custo_bruto', 0))}</td></tr>
      <tr><td>(–) Frete / Acessórias na Compra</td><td class="num">{_brl(t26.get('frete_compra', 0))}</td><td class="num">{_brl(tano.get('frete_compra', 0))}</td></tr>
      <tr><td>(–) IPI na Compra</td><td class="num">{_brl(t26.get('ipi_compra', 0))}</td><td class="num">{_brl(tano.get('ipi_compra', 0))}</td></tr>
      <tr><td>(–) ICMS-ST na Compra (Antecipação/Retenção)</td><td class="num">{_brl(t26.get('icms_st_compra', 0))}</td><td class="num">{_brl(tano.get('icms_st_compra', 0))}</td></tr>
      <tr><td>(–) DIFAL na Compra</td><td class="num">{_brl(t26.get('difal_compra', 0))}</td><td class="num">{_brl(tano.get('difal_compra', 0))}</td></tr>
      <tr class="bold"><td>(=) Total Nota de Compra (Produto + IPI + ST + DIFAL)</td><td class="num">{_brl(t26.get('total_nota_compra', 0))}</td><td class="num">{_brl(tano.get('total_nota_compra', 0))}</td></tr>
      <tr><td>(+) Crédito ICMS Origem na Compra</td><td class="num">{_brl(t26.get('icms_credito', 0))}</td><td class="num">{_brl(tano.get('icms_credito', 0))}</td></tr>
      <tr><td>(+) Crédito PIS / COFINS na Compra</td><td class="num">{_brl(t26.get('pis_cofins_credito', 0))}</td><td class="num">{_brl(tano.get('pis_cofins_credito', 0))}</td></tr>
      <tr><td>(+) Crédito CBS na Compra</td><td class="num">{_brl(t26.get('cbs_credito', 0))}</td><td class="num">{_brl(tano.get('cbs_credito', 0))}</td></tr>
      <tr><td>(+) Crédito IBS na Compra</td><td class="num">{_brl(t26.get('ibs_credito', 0))}</td><td class="num">{_brl(tano.get('ibs_credito', 0))}</td></tr>
      <tr><td>(=) Total Créditos Aproveitados na Entrada</td><td class="num">{_brl(t26.get('creditos_total', 0))}</td><td class="num">{_brl(tano.get('creditos_total', 0))}</td></tr>
      <tr class="bold"><td>(=) Custo Líquido Real</td><td class="num">{_brl(t26.get('custo_liquido', 0))}</td><td class="num">{_brl(tano.get('custo_liquido', 0))}</td></tr>
      <tr class="bold"><td>(=) Lucro Bruto / Margem Líquida</td><td class="num">{_brl(t26.get('lucro_bruto', 0))} ({_pct(t26.get('margem_liquida_perc', 0))})</td><td class="num">{_brl(tano.get('lucro_bruto', 0))} ({_pct(tano.get('margem_liquida_perc', 0))})</td></tr>
      <tr><td>(+) CBS + IBS Destacados Por Fora (vNFTot = {_brl(tano.get('v_nftot', 0))})</td><td class="num">{_brl(t26.get('cbs_debito', 0) + t26.get('ibs_debito', 0))}</td><td class="num">{_brl(tano.get('cbs_debito', 0) + tano.get('ibs_debito', 0))}</td></tr>
    </tbody>
  </table>
  <h3>2. Composição Analítica Passo a Passo ({ano})</h3>
  {casc_html}
  <h3>3. Insights e Fundamentação Legal (LC 214/2025)</h3>
  <ul>{ins_html}</ul>
</body></html>"""
    return weasyprint.HTML(string=html).write_pdf()
