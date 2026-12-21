from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.modules.companies.models import Company, CompanySalesParameter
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
    from sqlalchemy import String, and_, exists, func, or_
    from src.modules.products.models import Product, ProductInsideStock
    from src.modules.purchase_budgets.models import PurchaseBudget

    # Filtra estritamente produtos vinculados ao estoque da Stelmat (Empresa ERP 1 - NOVOS)
    stelmat_stock_exists = exists().where(
        and_(
            ProductInsideStock.product_id == Product.id,
            ProductInsideStock.empresa_erp == "1",
        )
    )
    query = db.query(Product).filter(
        Product.tenant_id == tenant_id,
        Product.ativo.is_(True),
        stelmat_stock_exists,
    )
    if q and q.strip():
        tokens = [t.strip() for t in q.strip().split() if t.strip()]
        for tok in tokens:
            like = f"%{tok}%"
            tok_clauses = [
                Product.nome.ilike(like),
                Product.codigo.ilike(like),
                Product.ncm_codigo.ilike(like),
                func.cast(Product.codigo_service, String).ilike(like),
                exists().where(
                    and_(
                        ProductInsideStock.product_id == Product.id,
                        ProductInsideStock.empresa_erp == "1",
                        func.cast(ProductInsideStock.cod_produto_erp, String).ilike(like),
                    )
                ),
            ]
            query = query.filter(or_(*tok_clauses))

    has_erp_cost = exists().where(
        and_(
            ProductInsideStock.product_id == Product.id,
            ProductInsideStock.empresa_erp == "1",
            ProductInsideStock.custo > 0,
        )
    )
    has_erp_stock = exists().where(
        and_(
            ProductInsideStock.product_id == Product.id,
            ProductInsideStock.empresa_erp == "1",
            ProductInsideStock.saldo > 0,
        )
    )
    prods = query.order_by(has_erp_cost.desc(), has_erp_stock.desc(), Product.nome.asc()).limit(limit).all()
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
        st1 = next((s for s in (p.inside_stocks or []) if str(s.empresa_erp) == "1"), None)
        custo = _f(
            (st1.custo if st1 and _f(st1.custo) > 0 else None)
            or getattr(p, "inside_cached_custo", None)
            or getattr(p, "vlr_referencia_revenda", None)
            or getattr(p, "vlr_referencia_uso_consumo", None)
            or getattr(p, "custo_medio", None)
            or 0
        )
        out.append({
            "product_id": str(p.id),
            "codigo": p.codigo,
            "cod_produto_erp": st1.cod_produto_erp if st1 else getattr(p, "codigo_service", None),
            "saldo_erp": _f(st1.saldo if st1 else getattr(p, "inside_cached_saldo", 0)),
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


def search_services_for_homologation(
    db: Session,
    tenant_id: str,
    q: Optional[str] = None,
    limit: int = 30,
) -> List[Dict[str, Any]]:
    from src.modules.own_services.models import OwnService
    from src.modules.products.models import Product

    out: List[Dict[str, Any]] = []
    q_clean = (q or "").strip()

    own_q = db.query(OwnService).filter(OwnService.tenant_id == tenant_id, OwnService.ativo.is_(True))
    if q_clean:
        own_q = own_q.filter(OwnService.nome_servico.ilike(f"%{q_clean}%"))
    for sv in own_q.order_by(OwnService.nome_servico.asc()).limit(limit).all():
        out.append({
            "service_id": str(sv.id),
            "origem": "SERVICO_PROPRIO",
            "codigo": f"SRV-{sv.codigo_service}" if sv.codigo_service else "SRV",
            "nome": sv.nome_servico,
            "nbs_codigo": "1.1502",
            "custo_unitario": 0.0,
            "origem_custo_servico": "FOLHA_PROPRIA",
            "aliq_iss_atual": 5.0,
        })

    prod_q = db.query(Product).filter(
        Product.tenant_id == tenant_id,
        Product.ativo.is_(True),
        Product.tipo == "SERVICO",
    )
    if q_clean:
        prod_q = prod_q.filter(Product.nome.ilike(f"%{q_clean}%"))
    for p in prod_q.order_by(Product.nome.asc()).limit(limit).all():
        custo = _f(
            getattr(p, "inside_cached_custo", None)
            or getattr(p, "vlr_referencia_revenda", None)
            or getattr(p, "custo_medio", None)
            or 0
        )
        out.append({
            "service_id": str(p.id),
            "origem": "CATALOGO_SERVICO",
            "codigo": p.codigo,
            "nome": p.nome,
            "nbs_codigo": "1.1502",
            "custo_unitario": _r2(custo),
            "origem_custo_servico": "TERCEIRO_REGULAR" if custo > 0 else "FOLHA_PROPRIA",
            "aliq_iss_atual": 5.0,
        })
    return out[:limit]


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
    permite_cred_pis_cofins: bool = False,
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

    # ST / Antecipacao na entrada (Regra oficial MT: MVA direto + Fator BIT 0,4117 quando BIT, ou Crédito Outorgado 12% quando sem BIT)
    mva_orig = _f(item.get("mva_percent"))
    aliq_intra_dest = UF_INTERNAL_RATES.get(uf_empresa, 17.0)
    mva_aplicada = mva_orig
    if tem_st and mva_orig > 0 and uf_forn != uf_empresa and uf_empresa != "MT" and aliq_intra_dest > 0:
        mva_aplicada = (((1.0 + mva_orig / 100.0) * (1.0 - aliq_icms_orig / 100.0) / (1.0 - aliq_intra_dest / 100.0)) - 1.0) * 100.0

    bc_st = _r2((c_mercadoria + v_ipi + v_frete) * (1.0 + max(0.0, mva_aplicada) / 100.0)) if tem_st else 0.0
    icms_st_normal = 0.0
    cred_outorgado_st = 0.0
    v_icms_st_entrada = 0.0
    if tem_st:
        if eh_bit:
            fator_bit_mt = 0.4117
            icms_st_saida_mt = _r2(bc_st * fator_bit_mt * (aliq_intra_dest / 100.0) * fator_icms_iss)
            icms_cred_mt = _r2(c_mercadoria * fator_bit_mt * (min(aliq_icms_orig, 7.0) / 100.0) * fator_icms_iss)
            icms_st_normal = _r2(max(0.0, icms_st_saida_mt - icms_cred_mt))
            v_icms_st_entrada = icms_st_normal
        else:
            icms_cred_mt = _r2(c_mercadoria * (min(aliq_icms_orig, 7.0) / 100.0) * fator_icms_iss) if uf_empresa == "MT" else v_icms_orig
            icms_st_normal = _r2(max(0.0, (bc_st * (aliq_intra_dest / 100.0) * fator_icms_iss) - icms_cred_mt))
            if uf_empresa == "MT":
                cred_outorgado_st = _r2(icms_st_normal * 0.12)
                v_icms_st_entrada = _r2(max(0.0, icms_st_normal - cred_outorgado_st))
            else:
                v_icms_st_entrada = icms_st_normal

    # DIFAL na entrada (compra interestadual de ativo/locacao ou uso sem ST)
    v_difal_entrada = 0.0
    aliq_difal_ent = 0.0
    if natureza == "LOCACAO" and not tem_st and uf_forn != uf_empresa and aliq_intra_dest > aliq_icms_orig:
        aliq_difal_ent = _r2((aliq_intra_dest - aliq_icms_orig) * fator_icms_iss)
        v_difal_entrada = _r2(c_mercadoria * (aliq_difal_ent / 100.0))

    # PIS/COFINS e CBS/IBS na entrada
    origem_custo_srv = str(item.get("origem_custo_servico") or "").upper()
    is_folha_propria = (natureza == "SERVICO" and origem_custo_srv == "FOLHA_PROPRIA")
    eff_regime_entrada = (
        "REGULAR" if (natureza == "SERVICO" and origem_custo_srv == "TERCEIRO_REGULAR")
        else ("SIMPLES_DAS" if (natureza == "SERVICO" and origem_custo_srv == "TERCEIRO_SIMPLES") else regime_forn)
    )

    cred_pis = _r2(c_mercadoria * 0.0165) if (permite_cred_pis_cofins and not is_folha_propria and pis_cofins_vigente > 0 and eff_regime_entrada == "REGULAR") else 0.0
    cred_cofins = _r2(c_mercadoria * 0.0760) if (permite_cred_pis_cofins and not is_folha_propria and pis_cofins_vigente > 0 and eff_regime_entrada == "REGULAR") else 0.0

    # CBS / IBS entrada (por fora sobre mercadoria + frete)
    calc_entrada = calculate_single_item(
        db,
        tenant_id,
        {
            "item_id": "ENT",
            "ncm_codigo": ncm if natureza != "SERVICO" else None,
            "nbs_codigo": nbs if natureza == "SERVICO" else None,
            "direcao": "ENTRADA",
            "regime_emitente": eff_regime_entrada if not is_folha_propria else "SIMPLES_DAS",
            "data_fato_gerador": dt.isoformat(),
            "uf_origem": uf_forn,
            "municipio_ibge_origem": mun_empresa,
            "uf_destino": uf_empresa,
            "municipio_ibge_destino": mun_empresa,
            "valor_mercadoria": c_mercadoria + v_frete,
        },
    )
    gera_cred = False if is_folha_propria else bool(calc_entrada.get("gera_credito_ordinario", False))
    bc_ibscbs_ent = 0.0 if is_folha_propria else _f(calc_entrada["base_calculo"])
    aliq_cbs_ent = 0.0 if is_folha_propria else _f(calc_entrada["aliquotas"]["cbs_efetiva"])
    aliq_ibs_ent = 0.0 if is_folha_propria else _r2(_f(calc_entrada["aliquotas"]["ibs_uf_efetiva"]) + _f(calc_entrada["aliquotas"]["ibs_mun_efetiva"]))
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
        {
            "etapa": f"5. (+) ICMS-ST Entrada (MVA {_pct(mva_aplicada)})",
            "formula": (
                f"ST Normal {_brl(icms_st_normal)} − Créd. Outorg. 12% ({_brl(cred_outorgado_st)})"
                if (tem_st and not eh_bit and cred_outorgado_st > 0)
                else ("(Prod+IPI+Frete)×(1+MVA)×17% - ICMS Orig." if tem_st else "Não sujeito a ST")
            ),
            "base": bc_st,
            "aliquota": aliq_intra_dest if tem_st else 0.0,
            "valor": v_icms_st_entrada,
            "efeito": "Compõe Custo (ST Retida)" if tem_st else "Não Aplicável",
            "detalhes": (
                [
                    {"label": f"Base c/ MVA ({_pct(mva_aplicada)})", "value": _brl(bc_st)},
                    {"label": f"ICMS-ST Normal ({_pct(aliq_intra_dest)} − Créd. {min(aliq_icms_orig, 7.0):.0f}%)", "value": _brl(icms_st_normal)},
                    *(
                        [{"label": "(–) Créd. Outorgado MT (12%)", "value": f"- {_brl(cred_outorgado_st)}"}]
                        if cred_outorgado_st > 0
                        else ([{"label": "Fator BIT aplicado", "value": "0,4117 (carga 7%)"}] if eh_bit else [])
                    ),
                    {"label": "(=) ICMS-ST Final", "value": _brl(v_icms_st_entrada), "highlight": True},
                ]
                if tem_st
                else None
            ),
        },
        {"etapa": "6. (+) DIFAL na Compra", "formula": "Produto × (Intra - Inter)" if v_difal_entrada > 0 else "Não aplicável", "base": c_mercadoria if v_difal_entrada > 0 else 0.0, "aliquota": aliq_difal_ent, "valor": v_difal_entrada, "efeito": "Compõe Custo" if v_difal_entrada > 0 else "Não Aplicável"},
        {"etapa": "7. PIS / COFINS na Compra", "formula": "Produto × (1,65% + 7,60%)" if pis_cofins_vigente > 0 else f"Extintos em {ano}", "base": c_mercadoria if pis_cofins_vigente > 0 else 0.0, "aliquota": 9.25 if pis_cofins_vigente > 0 else 0.0, "valor": _r2(cred_pis + cred_cofins), "efeito": "Crédito Aproveitável" if (cred_pis + cred_cofins) > 0 else "Zerado / Sem Crédito"},
        {"etapa": "8. CBS na Compra (Crédito)", "formula": "Mão de obra CLT — sem crédito (LC 214/2025)" if is_folha_propria else "Base Líq. × % CBS Efetiva", "base": bc_ibscbs_ent, "aliquota": aliq_cbs_ent, "valor": _r2(cred_cbs), "efeito": "Sem Crédito (Folha CLT)" if is_folha_propria else ("Crédito Aproveitável" if cred_cbs > 0 else "Sem Crédito (Fornecedor)")},
        {"etapa": "9. IBS na Compra (Crédito)", "formula": "Mão de obra CLT — sem crédito (LC 214/2025)" if is_folha_propria else "Base Líq. × % IBS (UF+Mun)", "base": bc_ibscbs_ent, "aliquota": aliq_ibs_ent, "valor": _r2(cred_ibs), "efeito": "Sem Crédito (Folha CLT)" if is_folha_propria else ("Crédito Aproveitável" if cred_ibs > 0 else "Sem Crédito (Fornecedor)")},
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
        "mva_ajustada": _r2(mva_aplicada),
        "cascata_compra": cascata,
    }


def _resolve_company_irpj_csll_params(
    db: Session,
    company: Optional[Company],
) -> Dict[str, Any]:
    regime = (getattr(company, "regime_tributario", None) or "LUCRO_PRESUMIDO").upper()
    if regime not in ("LUCRO_PRESUMIDO", "LUCRO_REAL", "SIMPLES_NACIONAL"):
        regime = "LUCRO_PRESUMIDO"
    sp = None
    if company:
        sp = db.query(CompanySalesParameter).filter(CompanySalesParameter.company_id == company.id).first()
    return {
        "regime_tributario": regime,
        "incluir_irpj_csll": True,
        "incluir_adicional_irpj": True,
        "bonus_adimplencia_csll": True,
        "parametros_empresa": {
            "produto": {"irpj": _f(getattr(sp, "irpj_venda", 0)), "csll": _f(getattr(sp, "csll_venda", 0))},
            "servico": {"irpj": _f(getattr(sp, "irpj", 0)), "csll": _f(getattr(sp, "csll", 0))},
            "locacao": {"irpj": _f(getattr(sp, "irpj_locacao", 0)), "csll": _f(getattr(sp, "csll_locacao", 0))},
            "comodato": {"irpj": _f(getattr(sp, "irpj_comodato", 0)), "csll": _f(getattr(sp, "csll_comodato", 0))},
        },
    }


def get_company_homologation_params(
    db: Session,
    tenant_id: str,
    company_id: Optional[UUID],
) -> Dict[str, Any]:
    company = db.query(Company).filter(Company.id == company_id).first() if company_id else None
    if not company:
        company = db.query(Company).filter(Company.tenant_id == tenant_id).first()
    return _resolve_company_irpj_csll_params(db, company)


def _compute_irpj_csll_rates(
    natureza: str,
    regime_empresa: str,
    incluir_irpj_csll: bool,
    incluir_adicional_irpj: bool,
    bonus_adimplencia_csll: bool,
    item: Optional[Dict[str, Any]] = None,
) -> Dict[str, float]:
    if not incluir_irpj_csll or regime_empresa == "SIMPLES_NACIONAL":
        return {"irpj_perc": 0.0, "csll_perc": 0.0, "sobre_lucro": 0.0}

    irpj_base_rate = 25.0 if incluir_adicional_irpj else 15.0  # 15% + 10% adicional (limite atingido)
    csll_base_rate = 8.0 if bonus_adimplencia_csll else 9.0    # Bônus adimplência Lei 10.637/2002 art. 38

    if regime_empresa == "LUCRO_REAL":
        irpj_p = _f(item.get("aliq_irpj_perc")) if (item and item.get("aliq_irpj_perc") is not None) else irpj_base_rate
        csll_p = _f(item.get("aliq_csll_perc")) if (item and item.get("aliq_csll_perc") is not None) else csll_base_rate
        return {"irpj_perc": irpj_p, "csll_perc": csll_p, "sobre_lucro": 1.0}

    # LUCRO_PRESUMIDO: presuncao legal (8%/12% mercadorias, 32%/32% servicos e locacao)
    if natureza == "PRODUTO":
        pres_irpj, pres_csll = 0.08, 0.12
    else:
        pres_irpj, pres_csll = 0.32, 0.32

    irpj_p = _f(item.get("aliq_irpj_perc")) if (item and item.get("aliq_irpj_perc") is not None) else round(pres_irpj * irpj_base_rate, 4)
    csll_p = _f(item.get("aliq_csll_perc")) if (item and item.get("aliq_csll_perc") is not None) else round(pres_csll * csll_base_rate, 4)
    return {"irpj_perc": irpj_p, "csll_perc": csll_p, "sobre_lucro": 0.0}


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
    incluir_irpj_csll: bool = True,
    regime_empresa: str = "LUCRO_PRESUMIDO",
    incluir_adicional_irpj: bool = True,
    bonus_adimplencia_csll: bool = True,
) -> Dict[str, Any]:
    dt = date(ano, 1, 15)
    rates = load_calendar_rates(db, tenant_id, dt)
    fator_icms_iss = float(rates.fator_transicao_icms_iss)
    if ano >= 2027 or regime_empresa == "SIMPLES_NACIONAL":
        pis_rate, cofins_rate = 0.0, 0.0
    elif regime_empresa == "LUCRO_REAL":
        pis_rate, cofins_rate = 0.0165, 0.0760
    else:
        # LUCRO_PRESUMIDO: PIS/COFINS cumulativo (3,65%), sem crédito na entrada
        pis_rate, cofins_rate = 0.0065, 0.0300
    pis_cofins_vigente = pis_rate + cofins_rate
    permite_cred_pis_cofins = (regime_empresa == "LUCRO_REAL" and ano < 2027)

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
    tot_bc_icms = 0.0
    tot_bc_icms_st = 0.0
    tot_cbs_debito = 0.0
    tot_ibs_uf_debito = 0.0
    tot_ibs_mun_debito = 0.0
    tot_icms_debito = 0.0
    tot_icms_st_saida = 0.0
    tot_difal_saida = 0.0
    tot_ipi_saida = 0.0
    tot_iss_debito = 0.0
    tot_pis_cofins_debito = 0.0
    tot_irpj_debito = 0.0
    tot_csll_debito = 0.0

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
            uf_origem, mun_origem, item, sup_info, regime_forn,
            permite_cred_pis_cofins=permite_cred_pis_cofins,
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

        irpj_csll_cfg = _compute_irpj_csll_rates(
            natureza=natureza,
            regime_empresa=regime_empresa,
            incluir_irpj_csll=incluir_irpj_csll,
            incluir_adicional_irpj=incluir_adicional_irpj,
            bonus_adimplencia_csll=bonus_adimplencia_csll,
            item=item,
        )

        # Margem de lucro alvo -> gross-up sobre tributos por dentro + IRPJ/CSLL
        v_unit = _f(item.get("valor_unitario_venda"))
        if usar_margem_alvo and margem_alvo_perc is not None:
            carga_por_dentro = icms_efetiva_frac + iss_efetiva_frac + difal_saida_frac + pis_cofins_vigente
            m_alvo_frac = margem_alvo_perc / 100.0
            if irpj_csll_cfg["sobre_lucro"] > 0:
                t_ir_csll = (irpj_csll_cfg["irpj_perc"] + irpj_csll_cfg["csll_perc"]) / 100.0
                m_lair = m_alvo_frac / max(0.10, 1.0 - t_ir_csll)
                denom = max(0.05, 1.0 - carga_por_dentro - m_lair)
            else:
                carga_ir_csll_fat = (irpj_csll_cfg["irpj_perc"] + irpj_csll_cfg["csll_perc"]) / 100.0
                denom = max(0.05, 1.0 - carga_por_dentro - carga_ir_csll_fat - m_alvo_frac)
            v_total = _r2(compra["custo_liquido_real"] / denom) if compra["custo_liquido_real"] > 0 else _r2(qtd * v_unit)
            v_unit = _r2(v_total / qtd) if qtd > 0 else v_total
        else:
            v_total = _r2(qtd * v_unit)

        bc_icms_saida = _r2(v_total * bit_fator_base) if aliq_icms_saida > 0 else 0.0
        icms_val = _r2(bc_icms_saida * (aliq_icms_saida / 100.0) * fator_icms_iss) if aliq_icms_saida > 0 else 0.0
        iss_val = _r2(v_total * iss_efetiva_frac) if aliq_iss_saida > 0 else 0.0
        pis_val = _r2(v_total * pis_rate)
        cofins_val = _r2(v_total * cofins_rate)
        difal_saida_val = _r2(v_total * difal_saida_frac)

        rec_liq_item = _r2(v_total - icms_val - iss_val - pis_val - cofins_val - difal_saida_val)
        lair_item = _r2(rec_liq_item - compra["custo_liquido_real"])
        if irpj_csll_cfg["sobre_lucro"] > 0:
            base_ir_item = max(0.0, lair_item)
            irpj_val = _r2(base_ir_item * (irpj_csll_cfg["irpj_perc"] / 100.0))
            csll_val = _r2(base_ir_item * (irpj_csll_cfg["csll_perc"] / 100.0))
            ir_nat_txt = "Sobre Lucro (LAIR)"
            ir_formula_txt = f"LAIR × {irpj_csll_cfg['irpj_perc']:.2f}% ({'15%+10% Adic.' if incluir_adicional_irpj else '15%'})"
            csll_formula_txt = f"LAIR × {irpj_csll_cfg['csll_perc']:.2f}% ({'8% Bônus Lei 10.637' if bonus_adimplencia_csll else '9%'})"
        else:
            base_ir_item = v_total
            irpj_val = _r2(base_ir_item * (irpj_csll_cfg["irpj_perc"] / 100.0))
            csll_val = _r2(base_ir_item * (irpj_csll_cfg["csll_perc"] / 100.0))
            ir_nat_txt = "Sobre Faturamento (Fora NF)"
            ir_formula_txt = f"Venda × {irpj_csll_cfg['irpj_perc']:.2f}% (Presumido {'c/ Adic. 10%' if incluir_adicional_irpj else 'Base'})"
            csll_formula_txt = f"Venda × {irpj_csll_cfg['csll_perc']:.2f}% (Presumido {'c/ Bônus 8%' if bonus_adimplencia_csll else '9%'})"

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
            {"etapa": "7. PIS / COFINS na Saída", "formula": f"Venda × ({pis_rate*100:.2f}% + {cofins_rate*100:.2f}%)" if pis_cofins_vigente > 0 else f"Extintos em {ano}", "base": v_total if pis_cofins_vigente > 0 else 0.0, "aliquota": round(pis_cofins_vigente * 100.0, 2) if pis_cofins_vigente > 0 else 0.0, "valor": _r2(pis_val + cofins_val), "natureza_trib": "Por Dentro" if pis_cofins_vigente > 0 else "Extinto"},
            {"etapa": "8. (+) CBS na Saída (Por Fora)", "formula": "Base Líq. × % CBS Efetiva", "base": v_bc_ibscbs, "aliquota": aliq_cbs_s, "valor": _r2(cbs_deb), "natureza_trib": "Por Fora (vNFTot)"},
            {"etapa": "9. (+) IBS Estadual (UF) na Saída", "formula": "Base Líq. × % IBS UF", "base": v_bc_ibscbs, "aliquota": aliq_ibs_uf_s, "valor": _r2(ibs_uf_deb), "natureza_trib": "Por Fora (vNFTot)"},
            {"etapa": "10. (+) IBS Municipal na Saída", "formula": "Base Líq. × % IBS Mun", "base": v_bc_ibscbs, "aliquota": aliq_ibs_mun_s, "valor": _r2(ibs_mun_deb), "natureza_trib": "Por Fora (vNFTot)"},
            {"etapa": "11. IRPJ Estimado", "formula": ir_formula_txt if incluir_irpj_csll else "Não incluído", "base": base_ir_item if incluir_irpj_csll else 0.0, "aliquota": round(irpj_csll_cfg["irpj_perc"], 2), "valor": irpj_val, "natureza_trib": ir_nat_txt if incluir_irpj_csll else "Não Aplicado"},
            {"etapa": "12. CSLL Estimada", "formula": csll_formula_txt if incluir_irpj_csll else "Não incluído", "base": base_ir_item if incluir_irpj_csll else 0.0, "aliquota": round(irpj_csll_cfg["csll_perc"], 2), "valor": csll_val, "natureza_trib": ir_nat_txt if incluir_irpj_csll else "Não Aplicado"},
        ]

        tot_receita_bruta += v_total
        tot_custo_bruto += compra["c_mercadoria"]
        tot_frete_compra += compra["v_frete"]
        tot_ipi_compra += compra["v_ipi"]
        tot_icms_st_compra += compra["v_icms_st_entrada"]
        tot_difal_compra += compra["v_difal_entrada"]
        tot_icms_orig_compra += compra["v_icms_orig"]
        tot_total_nota_compra += compra["total_nota_compra"]
        tot_bc_icms += bc_icms_saida
        tot_bc_icms_st += bc_st_saida
        tot_cbs_debito += cbs_deb
        tot_ibs_uf_debito += ibs_uf_deb
        tot_ibs_mun_debito += ibs_mun_deb
        tot_icms_debito += icms_val
        tot_icms_st_saida += icms_st_saida_val
        tot_difal_saida += difal_saida_val
        tot_ipi_saida += ipi_saida_val
        tot_iss_debito += iss_val
        tot_pis_cofins_debito += (pis_val + cofins_val)
        tot_irpj_debito += irpj_val
        tot_csll_debito += csll_val

        tot_cbs_credito += compra["cred_cbs"]
        tot_ibs_credito += compra["cred_ibs"]
        tot_pis_cofins_credito += compra["cred_pis_cofins"]
        tot_icms_credito += compra["cred_icms_entrada"]

        cfop_item = (
            ("5405" if (venda_interna and tem_st) else ("6403" if (not venda_interna and tem_st) else ("5102" if venda_interna else "6102")))
            if natureza == "PRODUTO"
            else ("5933" if natureza == "SERVICO" else "5949")
        )
        espelho_itens.append({
            "ordem": idx,
            "codigo_produto": str(item.get("codigo") or item.get("cod_produto_erp") or idx),
            "descricao": item.get("descricao") or f"Item {idx}",
            "natureza": natureza,
            "ncm_nbs": ncm or nbs or "—",
            "cst": calc_saida["enquadramento"]["cst_codigo"],
            "cclasstrib": calc_saida["enquadramento"]["cclasstrib_codigo"],
            "cst_icms": cst_icms_venda,
            "cfop": cfop_item,
            "unidade": str(item.get("unidade") or ("SV" if natureza == "SERVICO" else "UN")).upper()[:6],
            "tem_st": tem_st,
            "eh_bit": eh_bit,
            "quantidade": qtd,
            "valor_unitario": _r2(v_unit),
            "valor_total": v_total,
            "bc_icms": _r2(bc_icms_saida),
            "aliq_icms": _r2(aliq_icms_saida * bit_fator_base * fator_icms_iss) if aliq_icms_saida > 0 else 0.0,
            "aliq_ipi": _r2(aliq_ipi_saida),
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
    lucro_antes_irpj_csll = _r2(receita_liquida - custo_liquido)
    irpj_csll_total = _r2(tot_irpj_debito + tot_csll_debito)
    lucro_bruto = _r2(lucro_antes_irpj_csll - irpj_csll_total)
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
            "bc_icms_total": _r2(tot_bc_icms),
            "bc_icms_st_total": _r2(tot_bc_icms_st),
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
            "irpj_debito": _r2(tot_irpj_debito),
            "csll_debito": _r2(tot_csll_debito),
            "irpj_csll_total": irpj_csll_total,
            "lucro_antes_irpj_csll": lucro_antes_irpj_csll,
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

    comp_defaults = _resolve_company_irpj_csll_params(db, company)
    incluir_irpj_csll = bool(payload.get("incluir_irpj_csll", True))
    regime_empresa = str(payload.get("regime_empresa") or comp_defaults["regime_tributario"] or "LUCRO_PRESUMIDO").upper()
    incluir_adicional_irpj = bool(payload.get("incluir_adicional_irpj", True))
    bonus_adimplencia_csll = bool(payload.get("bonus_adimplencia_csll", True))

    sim_kw = dict(
        incluir_irpj_csll=incluir_irpj_csll,
        regime_empresa=regime_empresa,
        incluir_adicional_irpj=incluir_adicional_irpj,
        bonus_adimplencia_csll=bonus_adimplencia_csll,
    )

    sim_ano = _simulate_for_year(
        db, tenant_id, company, cliente, items, ano,
        usar_margem_alvo=usar_margem_alvo, margem_alvo_perc=margem_alvo_perc, **sim_kw
    )
    sim_2026 = sim_ano if ano == 2026 else _simulate_for_year(
        db, tenant_id, company, cliente, items, 2026,
        usar_margem_alvo=usar_margem_alvo, margem_alvo_perc=margem_alvo_perc, **sim_kw
    )

    cenarios_anos = []
    for yr in (2026, 2027, 2029, 2033):
        s_yr = sim_ano if yr == ano else (sim_2026 if yr == 2026 else _simulate_for_year(db, tenant_id, company, cliente, items, yr, **sim_kw))
        cenarios_anos.append({"ano": yr, **s_yr["totais"]})

    cenario_forn_regular = _simulate_for_year(db, tenant_id, company, cliente, items, ano, override_supplier_regime="REGULAR", **sim_kw)
    cenario_forn_simples = _simulate_for_year(db, tenant_id, company, cliente, items, ano, override_supplier_regime="SIMPLES_DAS", **sim_kw)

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
        "nome_fantasia": (company.nome_fantasia or company.razao_social) if company else "Empresa Emitente",
        "cnpj": company.cnpj if company else "",
        "inscricao_estadual": getattr(company, "inscricao_estadual", None) or "ISENTO",
        "logradouro": getattr(company, "logradouro", None) or "",
        "numero": getattr(company, "numero", None) or "",
        "complemento": getattr(company, "complemento", None) or "",
        "bairro": getattr(company, "bairro", None) or "",
        "cep": getattr(company, "cep", None) or "",
        "telefone": getattr(company, "telefone", None) or "",
        "municipio": (company.city.nome if company and getattr(company, "city", None) else ""),
        "uf": (company.state.sigla if company and company.state else "MT"),
        "municipio_ibge": (
            getattr(company, "municipio_ibge", None)
            or (str(company.city.ibge_id) if company and getattr(company, "city", None) and getattr(company.city, "ibge_id", None) else None)
            or ""
        ),
        "logo_url": getattr(company, "logo_url", None) or "",
    }

    cliente_enriched = dict(cliente or {})
    if cliente_enriched.get("cnpj"):
        from src.modules.customers.models import Customer
        cnpj_clean = "".join(ch for ch in str(cliente_enriched["cnpj"]) if ch.isdigit())
        if cnpj_clean:
            cust_obj = db.query(Customer).filter(Customer.tenant_id == tenant_id, Customer.cnpj == cnpj_clean).first()
            if cust_obj:
                cliente_enriched.setdefault("logradouro", getattr(cust_obj, "logradouro", "") or "")
                cliente_enriched.setdefault("numero", getattr(cust_obj, "numero", "") or "")
                cliente_enriched.setdefault("bairro", getattr(cust_obj, "bairro", "") or "")
                cliente_enriched.setdefault("cep", getattr(cust_obj, "cep", "") or "")
                cliente_enriched.setdefault("telefone", getattr(cust_obj, "telefone", "") or "")
                cliente_enriched.setdefault("inscricao_estadual", getattr(cust_obj, "inscricao_estadual", "") or "")
                if not cliente_enriched.get("municipio") and getattr(cust_obj, "city", None):
                    cliente_enriched["municipio"] = cust_obj.city.nome

    espelho_itens = sim_ano["espelho_itens"]
    is_danfse = bool(espelho_itens) and all(it.get("natureza") in ("SERVICO", "LOCACAO") for it in espelho_itens)
    has_servico = any(it.get("natureza") == "SERVICO" for it in espelho_itens)
    pis_prop = _r2(tots["pis_cofins_debito"] * (0.0065 / 0.0365 if regime_empresa == "LUCRO_PRESUMIDO" else 0.0165 / 0.0925)) if tots["pis_cofins_debito"] > 0 else 0.0
    cofins_prop = _r2(tots["pis_cofins_debito"] - pis_prop) if tots["pis_cofins_debito"] > 0 else 0.0
    exclusoes_ibscbs = _r2(tots["iss_debito"] + tots["pis_cofins_debito"])
    bc_apos_exc = _r2(sum(it.get("base_ibscbs", 0) for it in espelho_itens))
    red_gov = _f(sim_ano["gov_eval"].get("p_redutor_cbs")) if sim_ano.get("gov_eval") else 0.0
    iss_retido = bool(has_servico and str(cliente_enriched.get("tipo") or "").upper() == "PUBLICO" and tots["iss_debito"] > 0)
    tot_retencoes = _r2(tots["iss_debito"] if iss_retido else 0.0)
    v_liq_nfse = _r2(tots["receita_bruta"] - tot_retencoes)
    tot_ibscbs = _r2(tots["cbs_debito"] + tots["ibs_debito"])
    v_liq_mais_ibscbs = _r2(v_liq_nfse + tot_ibscbs)
    cal_rates = sim_ano["aliquotas_calendario"]
    first_item = espelho_itens[0] if espelho_itens else {}

    return {
        "ano_selecionado": ano,
        "usar_margem_alvo": usar_margem_alvo,
        "margem_alvo_perc": margem_alvo_perc,
        "parametros_irpj_csll": {
            "incluir_irpj_csll": incluir_irpj_csll,
            "regime_empresa": regime_empresa,
            "incluir_adicional_irpj": incluir_adicional_irpj,
            "bonus_adimplencia_csll": bonus_adimplencia_csll,
        },
        "emitente": emitente_info,
        "cliente": cliente_enriched,
        "oportunidade": payload.get("oportunidade"),
        "espelho_nota": {
            "titulo": (
                "ESPELHO NFS-e / DANFSe v2.0 — AMBIENTE DE HOMOLOGAÇÃO (SEM VALOR FISCAL)"
                if is_danfse
                else "ESPELHO DA NOTA FISCAL — AMBIENTE DE HOMOLOGAÇÃO (SEM VALOR FISCAL)"
            ),
            "modelo_documento": "DANFSE" if is_danfse else "DANFE",
            "data_emissao_simulada": f"15/01/{ano}",
            "serie": "900" if is_danfse else "HOMOLOG",
            "itens": espelho_itens,
            "totais": sim_ano["totais"],
            "danfse": {
                "numero_nfse": "124",
                "numero_dps": "11516",
                "serie_dps": "900",
                "competencia": f"15/01/{ano}",
                "codigo_tributacao": "01.07.01 / -" if has_servico else "LOCAÇÃO / -",
                "nbs": first_item.get("ncm_nbs") or ("1.1501.30.00" if has_servico else "—"),
                "tipo_tributacao_issqn": "Operação Tributável" if has_servico else "Não Incidente (Locação de Bens Móveis)",
                "bc_issqn": _r2(sum(it["valor_total"] for it in espelho_itens if it.get("natureza") == "SERVICO")),
                "aliq_issqn_perc": _r2((tots["iss_debito"] / tots["receita_bruta"] * 100.0) if (has_servico and tots["receita_bruta"] > 0) else 0.0),
                "retencao_issqn": "Retido pelo Tomador" if iss_retido else "Não Retido",
                "issqn_apurado": tots["iss_debito"],
                "irrf_retido": 0.0,
                "pis_proprio": pis_prop,
                "cofins_proprio": cofins_prop,
                "cst_cclasstrib": f"{first_item.get('cst', '000')} / {first_item.get('cclasstrib', '000001')}",
                "exclusoes_bc_ibscbs": exclusoes_ibscbs,
                "bc_apos_exclusoes": bc_apos_exc,
                "redutor_gov_perc": red_gov,
                "aliq_ibs_uf_padrao": cal_rates["ibs_uf_aplicacao"],
                "aliq_ibs_mun_padrao": cal_rates["ibs_mun_aplicacao"],
                "aliq_cbs_padrao": cal_rates["cbs_aplicacao"],
                "aliq_ibs_uf_efetiva": first_item.get("aliq_ibs_uf_perc", cal_rates["ibs_uf_aplicacao"]),
                "aliq_ibs_mun_efetiva": first_item.get("aliq_ibs_mun_perc", cal_rates["ibs_mun_aplicacao"]),
                "aliq_cbs_efetiva": first_item.get("aliq_cbs_perc", cal_rates["cbs_aplicacao"]),
                "total_retencoes": tot_retencoes,
                "valor_liquido_nfse": v_liq_nfse,
                "total_ibscbs": tot_ibscbs,
                "valor_liquido_mais_ibscbs": v_liq_mais_ibscbs,
            },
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


def search_services_for_homologation(
    db: Session,
    tenant_id: str,
    q: Optional[str] = None,
    limit: int = 30,
) -> List[Dict[str, Any]]:
    from src.modules.own_services.models import OwnService
    from src.modules.products.models import Product

    out: List[Dict[str, Any]] = []
    q_clean = (q or "").strip()

    own_q = db.query(OwnService).filter(OwnService.tenant_id == tenant_id, OwnService.ativo.is_(True))
    if q_clean:
        own_q = own_q.filter(OwnService.nome_servico.ilike(f"%{q_clean}%"))
    for sv in own_q.order_by(OwnService.nome_servico.asc()).limit(limit).all():
        out.append({
            "service_id": str(sv.id),
            "origem": "SERVICO_PROPRIO",
            "codigo": f"SRV-{sv.codigo_service}" if sv.codigo_service else "SRV",
            "nome": sv.nome_servico,
            "nbs_codigo": "1.1502",
            "custo_unitario": 0.0,
            "origem_custo_servico": "FOLHA_PROPRIA",
            "aliq_iss_atual": 5.0,
        })

    prod_q = db.query(Product).filter(
        Product.tenant_id == tenant_id,
        Product.ativo.is_(True),
        Product.tipo == "SERVICO",
    )
    if q_clean:
        prod_q = prod_q.filter(Product.nome.ilike(f"%{q_clean}%"))
    for p in prod_q.order_by(Product.nome.asc()).limit(limit).all():
        custo = _f(
            getattr(p, "inside_cached_custo", None)
            or getattr(p, "vlr_referencia_revenda", None)
            or getattr(p, "custo_medio", None)
            or 0
        )
        out.append({
            "service_id": str(p.id),
            "origem": "CATALOGO_SERVICO",
            "codigo": p.codigo,
            "nome": p.nome,
            "nbs_codigo": "1.1502",
            "custo_unitario": _r2(custo),
            "origem_custo_servico": "TERCEIRO_REGULAR" if custo > 0 else "FOLHA_PROPRIA",
            "aliq_iss_atual": 5.0,
        })
    return out[:limit]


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


def _num_br(val: float, dec: int = 2) -> str:
    s = f"{float(val or 0):,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_cnpj_br(doc: str) -> str:
    d = "".join(ch for ch in str(doc or "") if ch.isdigit())
    if len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
    if len(d) == 11:
        return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
    return doc or "-"


def _barcode_svg(chave: str) -> str:
    bars = []
    x = 0
    for idx, ch in enumerate(chave):
        w = 1.5 if (int(ch) % 2 == 0) else 2.6
        if idx % 2 == 0:
            bars.append(f'<rect x="{x:.1f}" y="0" width="{w:.1f}" height="28" fill="#000"/>')
        x += w + 1.1
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {x:.1f} 28" width="100%" height="28" preserveAspectRatio="none">{"".join(bars)}</svg>'


def build_espelho_pdf(sim: Dict[str, Any]) -> bytes:
    import weasyprint

    emit = sim.get("emitente") or {}
    cli = sim.get("cliente") or {}
    esp = sim.get("espelho_nota") or {}
    tots = esp.get("totais") or {}
    itens = esp.get("itens") or []
    ano = sim.get("ano_selecionado", 2027)

    chave_raw = f"51{str(ano)[2:]}12{(''.join(c for c in str(emit.get('cnpj') or '') if c.isdigit()) or '00000000000000').ljust(14, '0')[:14]}550010000000011000000017"[:44]
    chave_fmt = " ".join(chave_raw[i:i + 4] for i in range(0, 44, 4))
    barcode = _barcode_svg(chave_raw)

    emit_end = ", ".join([x for x in [emit.get("logradouro"), emit.get("numero"), emit.get("complemento")] if x]) or "Endereço da Empresa"
    emit_bai_cid = " - ".join([x for x in [emit.get("bairro"), f"{emit.get('municipio') or ''}/{emit.get('uf') or ''}".strip("/")] if x])
    cli_end = ", ".join([x for x in [cli.get("logradouro"), cli.get("numero")] if x]) or "Endereço não informado"

    is_danfse = esp.get("modelo_documento") == "DANFSE" or (
        bool(itens) and all(it.get("natureza") in ("SERVICO", "LOCACAO") for it in itens)
    )
    has_servico = any(it.get("natureza") == "SERVICO" for it in itens)
    natureza_op = "PRESTAÇÃO DE SERVIÇOS" if has_servico else ("LOCAÇÃO DE BENS MÓVEIS" if is_danfse else "VENDA DE MERCADORIA ADQUIRIDA OU RECEBIDA DE TERCEIROS")
    doc_titulo = "DANFSe v2.0" if is_danfse else "DANFE"
    doc_subtitulo = "Documento Auxiliar da NFS-e" if is_danfse else "Documento Auxiliar da<br/>NOTA FISCAL ELETRÔNICA"

    rows_html = ""
    for it in itens:
        flags = " | ".join([x for x in ("ST" if it.get("tem_st") else "", "BIT" if it.get("eh_bit") else "") if x])
        desc_extra = f" ({flags})" if flags else ""
        rows_html += f"""
        <tr>
          <td class="mono">{it.get('codigo_produto', it['ordem'])}</td>
          <td><strong>{it['descricao']}</strong><span class="sub">{desc_extra}</span></td>
          <td class="mono tc">{it['ncm_nbs']}</td>
          <td class="mono tc">{it.get('cst_icms', '000')}</td>
          <td class="mono tc">{it.get('cfop', '5102')}</td>
          <td class="tc">{it.get('unidade', 'UN')}</td>
          <td class="num">{_num_br(it['quantidade'], 3)}</td>
          <td class="num">{_num_br(it['valor_unitario'], 4)}</td>
          <td class="num">{_num_br(it['valor_total'], 2)}</td>
          <td class="num">{_num_br(it.get('bc_icms', 0), 2)}</td>
          <td class="num">{_num_br(it.get('valor_icms', 0), 2)}</td>
          <td class="num">{_num_br(it.get('valor_ipi', 0), 2)}</td>
          <td class="num">{_num_br(it.get('aliq_icms', 0), 2)}</td>
          <td class="num">{_num_br(it.get('aliq_ipi', 0), 2)}</td>
          <td class="num bold-col">{_num_br(it.get('valor_cbs', 0), 2)}</td>
          <td class="num bold-col">{_num_br(it.get('valor_ibs', 0), 2)}</td>
        </tr>
        """

    rec_bruta = float(tots.get("receita_bruta", 0) or 0)
    custo_bruto = float(tots.get("custo_bruto", 0) or 0)
    pct_rec = lambda v: _pct((float(v or 0) / rec_bruta * 100.0) if rec_bruta > 0 else 0.0)
    pct_cmp = lambda v: _pct((float(v or 0) / custo_bruto * 100.0) if custo_bruto > 0 else 0.0)
    v_nf = float(tots.get("v_nftot", 0) or 0)

    if is_danfse:
        df = esp.get("danfse") or {}
        cnpj_digits = "".join(c for c in str(emit.get("cnpj") or "") if c.isdigit()).ljust(14, "0")[:14]
        chave_nfse = f"{emit.get('municipio_ibge') or '5103403'}22{cnpj_digits}00000000000124{str(ano)[2:]}127445514795"[:50]
        itens_desc_html = "".join(
            f"<div><strong>ITEM {it['ordem']}:</strong> {it['descricao']} &nbsp;|&nbsp; QTD: {_num_br(it['quantidade'], 2)} &nbsp;|&nbsp; VLRUNIT: {_brl(it['valor_unitario'])} &nbsp;|&nbsp; TOTAL: {_brl(it['valor_total'])}</div>"
            for it in itens
        )
        red_txt = f"{_pct(df.get('redutor_gov_perc', 0))} / {_pct(df.get('redutor_gov_perc', 0))}" if float(df.get("redutor_gov_perc") or 0) > 0 else "- / - / -"
        html_danfse = f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8" />
<style>
  @page {{ size: A4 portrait; margin: 7mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Arial, Helvetica, sans-serif; font-size: 7.2px; color: #000; margin: 0; line-height: 1.25; }}
  .homolog-bar {{ background: #fef3c7; border: 1px dashed #b45309; color: #78350f; text-align: center; padding: 3px; font-weight: 700; font-size: 7.5px; margin-bottom: 4px; }}
  .box {{ border: 1px solid #000; margin-bottom: 3px; }}
  .row {{ display: table; width: 100%; table-layout: fixed; border-collapse: collapse; }}
  .cell {{ display: table-cell; border-bottom: 1px solid #cbd5e1; border-right: 1px solid #cbd5e1; padding: 2.5px 4px; vertical-align: top; }}
  .row .cell:last-child {{ border-right: 0; }}
  .sec-hd {{ background: #f1f5f9; font-size: 7px; font-weight: 800; text-transform: uppercase; padding: 2.5px 4px; border-bottom: 1px solid #000; }}
  .lbl {{ display: block; font-size: 6px; color: #334155; margin-bottom: 1px; }}
  .val {{ font-size: 7.5px; font-weight: 700; }}
  .mono {{ font-family: monospace; }}
  .tc {{ text-align: center; }}
  .num {{ text-align: right; white-space: nowrap; }}
  .sintese {{ margin-top: 8px; border: 1.5px solid #0f172a; border-radius: 3px; padding: 6px; background: #f8fafc; page-break-inside: avoid; }}
  .sintese h3 {{ margin: 0 0 4px 0; font-size: 8.5px; text-transform: uppercase; color: #0f172a; border-bottom: 1px solid #cbd5e1; padding-bottom: 2px; }}
  .sint-grid {{ display: table; width: 100%; table-layout: fixed; }}
  .sint-col {{ display: table-cell; width: 50%; vertical-align: top; padding-right: 6px; }}
  table.stbl {{ width: 100%; border-collapse: collapse; font-size: 7px; }}
  table.stbl th {{ background: #0f172a; color: #fff; padding: 3px 4px; text-align: left; font-size: 6.5px; }}
  table.stbl td {{ border-bottom: 1px solid #e2e8f0; padding: 2.5px 4px; }}
  table.stbl tr.tot td {{ font-weight: 700; background: #e2e8f0; }}
</style></head><body>
  <div class="homolog-bar">AMBIENTE DE HOMOLOGAÇÃO ({ano}) — ESPELHO DANFSe v2.0 (MODELO NF 124 TJ) SEM VALOR FISCAL</div>

  <div class="box">
    <div class="row" style="border-bottom:1px solid #000;">
      <div class="cell" style="width:28%;border-bottom:0;">
        <span style="font-size:16px;font-weight:900;color:#15803d;">NFSe</span>
        <span style="font-size:6.8px;color:#475569;display:inline-block;margin-left:4px;">Nota Fiscal de<br/>Serviço eletrônica</span>
      </div>
      <div class="cell tc" style="width:44%;border-bottom:0;">
        <div style="font-size:9px;font-weight:800;">DANFSe v2.0</div>
        <div style="font-size:7.5px;font-weight:700;">Documento Auxiliar da NFS-e</div>
      </div>
      <div class="cell" style="width:28%;border-bottom:0;font-size:6.8px;">
        <div><strong>Município:</strong> {emit.get('municipio') or 'Cuiabá'} - {emit.get('uf') or 'MT'}</div>
        <div>Ambiente Gerador: Homologação</div>
        <div>Tipo de Ambiente: Simulação {ano}</div>
      </div>
    </div>
    <div class="row">
      <div class="cell" style="width:100%;"><span class="lbl">CHAVE DE ACESSO DA NFS-e</span><span class="val mono">{chave_nfse}</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:22%;"><span class="lbl">NÚMERO DA NFS-e</span><span class="val">{df.get('numero_nfse', '124')}</span></div>
      <div class="cell" style="width:24%;"><span class="lbl">COMPETÊNCIA DA NFS-e</span><span class="val">{df.get('competencia', esp.get('data_emissao_simulada'))}</span></div>
      <div class="cell" style="width:54%;"><span class="lbl">DATA E HORA DA EMISSÃO DA NFS-e</span><span class="val">{esp.get('data_emissao_simulada')} 16:55:33</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:22%;"><span class="lbl">NÚMERO DA DPS</span><span class="val">{df.get('numero_dps', '11516')}</span></div>
      <div class="cell" style="width:24%;"><span class="lbl">SÉRIE DA DPS</span><span class="val">{df.get('serie_dps', '900')}</span></div>
      <div class="cell" style="width:54%;"><span class="lbl">EMITENTE / SITUAÇÃO / FINALIDADE</span><span class="val">Prestador • NFS-e Gerada (Homologação) • Regular</span></div>
    </div>
  </div>

  <div class="box">
    <div class="sec-hd">PRESTADOR / FORNECEDOR</div>
    <div class="row">
      <div class="cell" style="width:32%;"><span class="lbl">CNPJ / CPF / NIF</span><span class="val">{_fmt_cnpj_br(emit.get('cnpj'))}</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Inscrição Municipal</span><span class="val">-</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Telefone</span><span class="val">{emit.get('telefone') or '-'}</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:32%;"><span class="lbl">Nome / Nome Empresarial</span><span class="val">{emit.get('razao_social') or '-'}</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Município / Sigla UF</span><span class="val">{emit.get('municipio') or '-'} / {emit.get('uf') or '-'}</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Código IBGE / CEP</span><span class="val">{emit.get('municipio_ibge') or '-'} / {emit.get('cep') or '-'}</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:66%;"><span class="lbl">Endereço</span><span class="val">{emit_end} - {emit_bai_cid}</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Simples Nacional na Competência</span><span class="val">Não optante</span></div>
    </div>
  </div>

  <div class="box">
    <div class="sec-hd">TOMADOR / ADQUIRENTE</div>
    <div class="row">
      <div class="cell" style="width:32%;"><span class="lbl">CNPJ / CPF / NIF</span><span class="val">{_fmt_cnpj_br(cli.get('cnpj'))}</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Inscrição Municipal</span><span class="val">-</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Telefone</span><span class="val">{cli.get('telefone') or '-'}</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:32%;"><span class="lbl">Nome / Nome Empresarial</span><span class="val">{cli.get('razao_social') or 'Cliente Homologação'}</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Município / Sigla UF</span><span class="val">{cli.get('municipio') or cli.get('municipio_ibge') or '-'} / {cli.get('uf') or '-'}</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Código IBGE / CEP</span><span class="val">{cli.get('municipio_ibge') or '-'} / {cli.get('cep') or '-'}</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:100%;"><span class="lbl">Endereço</span><span class="val">{cli_end} {cli.get('bairro') or ''}</span></div>
    </div>
  </div>

  <div class="box">
    <div class="sec-hd">{'SERVIÇO PRESTADO' if has_servico else 'LOCAÇÃO DE BENS MÓVEIS / COMODATO'}</div>
    <div class="row">
      <div class="cell" style="width:34%;"><span class="lbl">Código de Tributação Nacional/Municipal</span><span class="val">{df.get('codigo_tributacao', '01.07.01 / -')}</span></div>
      <div class="cell" style="width:32%;"><span class="lbl">Código da NBS</span><span class="val">{df.get('nbs', '—')}</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Local da Prestação / Sigla UF</span><span class="val">{cli.get('municipio') or '-'} / {cli.get('uf') or '-'} / BR</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:100%;">
        <span class="lbl">Descrição do {'Serviço' if has_servico else 'Contrato / Locação'}</span>
        <div style="font-size:7px;">{itens_desc_html}<strong>VALOR TOTAL: {_brl(rec_bruta)}</strong></div>
      </div>
    </div>
  </div>

  <div class="box">
    <div class="sec-hd">TRIBUTAÇÃO MUNICIPAL (ISSQN)</div>
    <div class="row">
      <div class="cell" style="width:34%;"><span class="lbl">Tipo de Tributação do ISSQN</span><span class="val">{df.get('tipo_tributacao_issqn', 'Operação Tributável')}</span></div>
      <div class="cell" style="width:66%;"><span class="lbl">Município / Sigla UF de Incidência do ISSQN</span><span class="val">{cli.get('municipio') or '-'} / {cli.get('uf') or '-'}</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:25%;"><span class="lbl">BC ISSQN</span><span class="val">{_brl(df.get('bc_issqn', 0))}</span></div>
      <div class="cell" style="width:25%;"><span class="lbl">Alíquota Aplicada</span><span class="val">{_pct(df.get('aliq_issqn_perc', 0))}</span></div>
      <div class="cell" style="width:25%;"><span class="lbl">Retenção do ISSQN</span><span class="val">{df.get('retencao_issqn', 'Não Retido')}</span></div>
      <div class="cell" style="width:25%;"><span class="lbl">ISSQN Apurado</span><span class="val">{_brl(df.get('issqn_apurado', 0))}</span></div>
    </div>
  </div>

  <div class="box">
    <div class="sec-hd">TRIBUTAÇÃO FEDERAL (EXCETO CBS)</div>
    <div class="row">
      <div class="cell" style="width:33%;"><span class="lbl">IRRF</span><span class="val">{_brl(df.get('irrf_retido', 0))}</span></div>
      <div class="cell" style="width:33%;"><span class="lbl">Contribuição Previdenciária - Retida</span><span class="val">-</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Contribuições Sociais - Retidas</span><span class="val">-</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:33%;"><span class="lbl">PIS - Débito Apuração Própria</span><span class="val">{_brl(df.get('pis_proprio', 0))}</span></div>
      <div class="cell" style="width:33%;"><span class="lbl">COFINS - Débito Apuração Própria</span><span class="val">{_brl(df.get('cofins_proprio', 0))}</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Descrição Contrib. Sociais - Retidas</span><span class="val">0 - PIS/COFINS/CSLL Não Retidos</span></div>
    </div>
  </div>

  <div class="box">
    <div class="sec-hd">TRIBUTAÇÃO IBS/CBS ({ano})</div>
    <div class="row">
      <div class="cell" style="width:33%;"><span class="lbl">CST / cClassTrib</span><span class="val">{df.get('cst_cclasstrib', '000 / 000001')}</span></div>
      <div class="cell" style="width:67%;"><span class="lbl">Código IBGE Incidência / Município / Sigla UF</span><span class="val">{cli.get('municipio_ibge') or '5103403'} / {cli.get('municipio') or '-'} / {cli.get('uf') or '-'}</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:25%;"><span class="lbl">Exclusões e Reduções da BC</span><span class="val">{_brl(df.get('exclusoes_bc_ibscbs', 0))}</span></div>
      <div class="cell" style="width:25%;"><span class="lbl">Base de Cálculo Após Exclusões</span><span class="val">{_brl(df.get('bc_apos_exclusoes', 0))}</span></div>
      <div class="cell" style="width:25%;"><span class="lbl">Red. Alíq. IBS / Red. Alíq. CBS</span><span class="val">{red_txt}</span></div>
      <div class="cell" style="width:25%;"><span class="lbl">Alíquota Padrão - IBS UF / Mun</span><span class="val">{_pct(df.get('aliq_ibs_uf_padrao', 0))} / {_pct(df.get('aliq_ibs_mun_padrao', 0))}</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:20%;"><span class="lbl">Alíq. Efet. Mun - IBS</span><span class="val">{_pct(df.get('aliq_ibs_mun_efetiva', 0))}</span></div>
      <div class="cell" style="width:20%;"><span class="lbl">Valor Mun - IBS</span><span class="val">{_brl(tots.get('ibs_mun_debito', 0))}</span></div>
      <div class="cell" style="width:20%;"><span class="lbl">Alíq. Efet. Est - IBS</span><span class="val">{_pct(df.get('aliq_ibs_uf_efetiva', 0))}</span></div>
      <div class="cell" style="width:20%;"><span class="lbl">Valor Est - IBS</span><span class="val">{_brl(tots.get('ibs_uf_debito', 0))}</span></div>
      <div class="cell" style="width:20%;"><span class="lbl">Valor Total - IBS</span><span class="val">{_brl(tots.get('ibs_debito', 0))}</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:33%;"><span class="lbl">Alíquota Padrão - CBS</span><span class="val">{_pct(df.get('aliq_cbs_padrao', 0))}</span></div>
      <div class="cell" style="width:33%;"><span class="lbl">Alíquota Efetiva - CBS</span><span class="val">{_pct(df.get('aliq_cbs_efetiva', 0))}</span></div>
      <div class="cell" style="width:34%;"><span class="lbl">Valor Total Apurado - CBS</span><span class="val">{_brl(tots.get('cbs_debito', 0))}</span></div>
    </div>
  </div>

  <div class="box">
    <div class="sec-hd">VALOR TOTAL DA NFS-e</div>
    <div class="row">
      <div class="cell" style="width:34%;"><span class="lbl">VALOR DA OPERAÇÃO / SERVIÇO</span><span class="val">{_brl(rec_bruta)}</span></div>
      <div class="cell" style="width:33%;"><span class="lbl">Desconto Incondicionado</span><span class="val">-</span></div>
      <div class="cell" style="width:33%;"><span class="lbl">Desconto Condicionado</span><span class="val">-</span></div>
    </div>
    <div class="row">
      <div class="cell" style="width:25%;"><span class="lbl">Total das Retenções</span><span class="val">{_brl(df.get('total_retencoes', 0))}</span></div>
      <div class="cell" style="width:25%;"><span class="lbl">VALOR LÍQUIDO DA NFS-e</span><span class="val">{_brl(df.get('valor_liquido_nfse', rec_bruta))}</span></div>
      <div class="cell" style="width:25%;"><span class="lbl">Total do IBS/CBS</span><span class="val">{_brl(df.get('total_ibscbs', 0))}</span></div>
      <div class="cell" style="width:25%;background:#ecfeff;"><span class="lbl">VALOR LÍQUIDO + IBS/CBS</span><span class="val">{_brl(df.get('valor_liquido_mais_ibscbs', v_nf))}</span></div>
    </div>
  </div>

  <div class="sintese">
    <h3>Relatório Sintético de Valores e % de Incidência ({ano})</h3>
    <div class="sint-grid">
      <div class="sint-col">
        <table class="stbl">
          <thead><tr><th>Entrada / Compra &amp; Créditos</th><th class="num">Valor</th><th class="num">% s/ Compra</th></tr></thead>
          <tbody>
            <tr><td>Valor dos Serviços / Aquisição</td><td class="num">{_brl(custo_bruto)}</td><td class="num">100,00%</td></tr>
            <tr><td>(–) Crédito ICMS / PIS / COFINS</td><td class="num">{_brl(tots.get('creditos_legados', 0))}</td><td class="num">{pct_cmp(tots.get('creditos_legados', 0))}</td></tr>
            <tr><td>(–) Crédito CBS (Entrada)</td><td class="num">{_brl(tots.get('cbs_credito', 0))}</td><td class="num">{pct_cmp(tots.get('cbs_credito', 0))}</td></tr>
            <tr><td>(–) Crédito IBS (Entrada)</td><td class="num">{_brl(tots.get('ibs_credito', 0))}</td><td class="num">{pct_cmp(tots.get('ibs_credito', 0))}</td></tr>
            <tr class="tot"><td>(=) Custo Líquido Real</td><td class="num">{_brl(tots.get('custo_liquido', 0))}</td><td class="num">{pct_cmp(tots.get('custo_liquido', 0))}</td></tr>
          </tbody>
        </table>
      </div>
      <div class="sint-col" style="padding-right:0;padding-left:6px;">
        <table class="stbl">
          <thead><tr><th>Saída / Venda, Tributos &amp; Margem</th><th class="num">Valor</th><th class="num">% s/ Rec. Bruta</th></tr></thead>
          <tbody>
            <tr><td>(+) Receita Bruta</td><td class="num">{_brl(rec_bruta)}</td><td class="num">100,00%</td></tr>
            <tr><td>(–) ISS / PIS-COFINS (Por Dentro)</td><td class="num">{_brl(tots.get('tributos_por_dentro', 0))}</td><td class="num">{pct_rec(tots.get('tributos_por_dentro', 0))}</td></tr>
            <tr><td>(=) Receita Líquida</td><td class="num">{_brl(tots.get('receita_liquida', 0))}</td><td class="num">{pct_rec(tots.get('receita_liquida', 0))}</td></tr>
            <tr><td>(+) CBS + IBS (Por Fora)</td><td class="num">{_brl(float(tots.get('cbs_debito', 0)) + float(tots.get('ibs_debito', 0)))}</td><td class="num">{pct_rec(float(tots.get('cbs_debito', 0)) + float(tots.get('ibs_debito', 0)))}</td></tr>
            <tr><td>(–) IRPJ + CSLL Estimados</td><td class="num">{_brl(tots.get('irpj_csll_total', 0))}</td><td class="num">{pct_rec(tots.get('irpj_csll_total', 0))}</td></tr>
            <tr class="tot"><td>(=) Lucro Líquido Final / Total NF</td><td class="num">{_brl(tots.get('lucro_bruto', 0))} / {_brl(v_nf)}</td><td class="num">{_pct(tots.get('margem_liquida_perc', 0))}</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</body></html>"""
        return weasyprint.HTML(string=html_danfse).write_pdf()

    html = f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8" />
<style>
  @page {{ size: A4 portrait; margin: 7mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Arial, Helvetica, sans-serif; font-size: 7.2px; color: #000; margin: 0; line-height: 1.25; }}
  .homolog-bar {{ background: #fef3c7; border: 1px dashed #b45309; color: #78350f; text-align: center; padding: 3px; font-weight: 700; font-size: 7.5px; margin-bottom: 4px; }}
  .danfe-box {{ border: 1px solid #000; margin-bottom: 3px; }}
  .row {{ display: table; width: 100%; table-layout: fixed; border-collapse: collapse; }}
  .cell {{ display: table-cell; border: 1px solid #000; padding: 2.5px 4px; vertical-align: top; }}
  .lbl {{ display: block; font-size: 5.5px; text-transform: uppercase; color: #222; margin-bottom: 1px; }}
  .val {{ font-size: 7.8px; font-weight: 700; }}
  .val-num {{ font-size: 8px; font-weight: 700; text-align: right; display: block; }}
  .sec-title {{ font-size: 6.5px; font-weight: 700; text-transform: uppercase; margin: 4px 0 1px 0; letter-spacing: 0.3px; }}
  .tc {{ text-align: center; }}
  .num {{ text-align: right; white-space: nowrap; }}
  .mono {{ font-family: monospace; }}
  .sub {{ font-size: 6.2px; color: #444; }}
  .bold-col {{ font-weight: 700; background: #f8fafc; }}
  table.prod {{ width: 100%; border-collapse: collapse; border: 1px solid #000; margin-bottom: 3px; }}
  table.prod th {{ border: 1px solid #000; background: #f1f5f9; font-size: 5.6px; text-transform: uppercase; padding: 2.5px 2px; text-align: center; }}
  table.prod td {{ border-left: 1px solid #000; border-right: 1px solid #000; border-bottom: 1px dotted #cbd5e1; padding: 2px 2.5px; font-size: 6.5px; vertical-align: top; }}
  .sintese {{ margin-top: 8px; border: 1.5px solid #0f172a; border-radius: 3px; padding: 6px; background: #f8fafc; page-break-inside: avoid; }}
  .sintese h3 {{ margin: 0 0 4px 0; font-size: 8.5px; text-transform: uppercase; color: #0f172a; border-bottom: 1px solid #cbd5e1; padding-bottom: 2px; }}
  .sint-grid {{ display: table; width: 100%; table-layout: fixed; }}
  .sint-col {{ display: table-cell; width: 50%; vertical-align: top; padding-right: 6px; }}
  table.stbl {{ width: 100%; border-collapse: collapse; font-size: 7px; }}
  table.stbl th {{ background: #0f172a; color: #fff; padding: 3px 4px; text-align: left; font-size: 6.5px; }}
  table.stbl td {{ border-bottom: 1px solid #e2e8f0; padding: 2.5px 4px; }}
  table.stbl tr.tot td {{ font-weight: 700; background: #e2e8f0; }}
</style></head><body>
  <div class="homolog-bar">AMBIENTE DE HOMOLOGAÇÃO CONTÁBIL/FISCAL ({ano}) — ESPELHO DANFE SIMULADO SEM VALOR FISCAL</div>

  <!-- CABEÇALHO DANFE -->
  <div class="row">
    <div class="cell" style="width:38%;">
      <div style="font-size:10px;font-weight:800;margin-bottom:2px;">{emit.get('nome_fantasia') or emit.get('razao_social')}</div>
      <div style="font-size:7.5px;font-weight:700;">{emit.get('razao_social')}</div>
      <div style="font-size:6.5px;margin-top:2px;">{emit_end}</div>
      <div style="font-size:6.5px;">{emit_bai_cid}</div>
      <div style="font-size:6.5px;">FONE: {emit.get('telefone') or '-'} • CEP: {emit.get('cep') or '-'}</div>
    </div>
    <div class="cell tc" style="width:20%;">
      <div style="font-size:10.5px;font-weight:800;">{doc_titulo}</div>
      <div style="font-size:6.2px;">{doc_subtitulo}</div>
      <div style="display:table;width:100%;margin:3px 0;">
        <div style="display:table-cell;text-align:left;font-size:6.5px;font-weight:700;">1 - SAÍDA<br/>0 - ENTRADA</div>
        <div style="display:table-cell;border:1px solid #000;width:18px;vertical-align:middle;font-size:9px;font-weight:800;">1</div>
      </div>
      <div style="font-size:8px;font-weight:800;">Nº 000.000.001</div>
      <div style="font-size:7.5px;font-weight:700;">SÉRIE: 001</div>
      <div style="font-size:7px;">Página: 1/1</div>
    </div>
    <div class="cell" style="width:42%;">
      <div style="margin-bottom:3px;">{barcode}</div>
      <span class="lbl">Chave de Acesso</span>
      <div class="mono tc" style="font-size:7.2px;font-weight:700;margin-bottom:3px;">{chave_fmt}</div>
      <div class="tc" style="font-size:6px;margin-bottom:3px;">Consulta de autenticidade no portal nacional da NF-e<br/>www.nfe.fazenda.gov.br/portal ou no site da Sefaz Autorizadora</div>
      <span class="lbl">Protocolo de Autorização de Uso</span>
      <div class="tc val" style="font-size:7.2px;">HOMOLOGAÇÃO {ano} • {esp.get('data_emissao_simulada')}</div>
    </div>
  </div>
  <div class="row">
    <div class="cell" style="width:100%;"><span class="lbl">Natureza da Operação</span><span class="val">{natureza_op}</span></div>
  </div>
  <div class="row">
    <div class="cell" style="width:33%;"><span class="lbl">Inscrição Estadual</span><span class="val">{emit.get('inscricao_estadual') or 'ISENTO'}</span></div>
    <div class="cell" style="width:33%;"><span class="lbl">Insc. Est. do Subst. Tributário</span><span class="val">-</span></div>
    <div class="cell" style="width:34%;"><span class="lbl">CNPJ</span><span class="val">{_fmt_cnpj_br(emit.get('cnpj'))}</span></div>
  </div>

  <!-- DESTINATÁRIO / REMETENTE -->
  <div class="sec-title">Destinatário / Remetente</div>
  <div class="row">
    <div class="cell" style="width:60%;"><span class="lbl">Nome / Razão Social</span><span class="val">{cli.get('razao_social') or 'Cliente Homologação'}</span></div>
    <div class="cell" style="width:24%;"><span class="lbl">CNPJ / CPF</span><span class="val">{_fmt_cnpj_br(cli.get('cnpj'))}</span></div>
    <div class="cell" style="width:16%;"><span class="lbl">Data de Emissão</span><span class="val tc" style="display:block;">{esp.get('data_emissao_simulada')}</span></div>
  </div>
  <div class="row">
    <div class="cell" style="width:45%;"><span class="lbl">Endereço</span><span class="val">{cli_end}</span></div>
    <div class="cell" style="width:23%;"><span class="lbl">Bairro / Distrito</span><span class="val">{cli.get('bairro') or '-'}</span></div>
    <div class="cell" style="width:16%;"><span class="lbl">CEP</span><span class="val">{cli.get('cep') or '-'}</span></div>
    <div class="cell" style="width:16%;"><span class="lbl">Data de Saída/Entrada</span><span class="val tc" style="display:block;">{esp.get('data_emissao_simulada')}</span></div>
  </div>
  <div class="row">
    <div class="cell" style="width:38%;"><span class="lbl">Município</span><span class="val">{cli.get('municipio') or cli.get('municipio_ibge') or '-'}</span></div>
    <div class="cell" style="width:20%;"><span class="lbl">Fone / Fax</span><span class="val">{cli.get('telefone') or '-'}</span></div>
    <div class="cell" style="width:6%;"><span class="lbl">UF</span><span class="val tc" style="display:block;">{cli.get('uf') or '-'}</span></div>
    <div class="cell" style="width:20%;"><span class="lbl">Inscrição Estadual</span><span class="val">{cli.get('inscricao_estadual') or ('CONTRIBUINTE' if cli.get('contribuinte_icms') else 'ISENTO')}</span></div>
    <div class="cell" style="width:16%;"><span class="lbl">Hora de Saída/Entrada</span><span class="val tc" style="display:block;">10:00:00</span></div>
  </div>

  <!-- FATURA -->
  <div class="sec-title">Fatura</div>
  <div class="row">
    <div class="cell" style="width:100%;font-size:7px;"><strong>01</strong> &nbsp; {esp.get('data_emissao_simulada')} &nbsp;&nbsp; <strong>{_brl(v_nf)}</strong> &nbsp;&nbsp;|&nbsp;&nbsp; <span class="sub">Fatura simulada em ambiente de homologação (vNFTot com CBS/IBS por fora).</span></div>
  </div>

  <!-- CÁLCULO DO IMPOSTO -->
  <div class="sec-title">Cálculo do Imposto</div>
  <div class="row">
    <div class="cell" style="width:20%;"><span class="lbl">Base de Cálculo do ICMS</span><span class="val-num">{_num_br(tots.get('bc_icms_total', 0))}</span></div>
    <div class="cell" style="width:18%;"><span class="lbl">Valor do ICMS</span><span class="val-num">{_num_br(tots.get('icms_debito', 0))}</span></div>
    <div class="cell" style="width:21%;"><span class="lbl">Base de Cálculo ICMS Subst.</span><span class="val-num">{_num_br(tots.get('bc_icms_st_total', 0))}</span></div>
    <div class="cell" style="width:18%;"><span class="lbl">Valor do ICMS Substituição</span><span class="val-num">{_num_br(tots.get('icms_st_saida', 0))}</span></div>
    <div class="cell" style="width:23%;"><span class="lbl">Valor Total dos Produtos</span><span class="val-num">{_num_br(rec_bruta)}</span></div>
  </div>
  <div class="row">
    <div class="cell" style="width:18%;"><span class="lbl">Valor Aprox. dos Impostos</span><span class="val-num">{_num_br(tots.get('tributos_venda_total', 0))}</span></div>
    <div class="cell" style="width:12%;"><span class="lbl">Valor do Frete</span><span class="val-num">0,00</span></div>
    <div class="cell" style="width:12%;"><span class="lbl">Valor do Seguro</span><span class="val-num">0,00</span></div>
    <div class="cell" style="width:12%;"><span class="lbl">Desconto</span><span class="val-num">0,00</span></div>
    <div class="cell" style="width:13%;"><span class="lbl">Outras Despesas</span><span class="val-num">0,00</span></div>
    <div class="cell" style="width:10%;"><span class="lbl">Valor do IPI</span><span class="val-num">{_num_br(tots.get('ipi_saida', 0))}</span></div>
    <div class="cell" style="width:23%;background:#f8fafc;"><span class="lbl">Valor Total da Nota (vNFTot)</span><span class="val-num" style="font-size:9px;">{_num_br(v_nf)}</span></div>
  </div>
  <div class="row">
    <div class="cell" style="width:25%;background:#f0fdfa;"><span class="lbl">Total CBS ({ano} — Por Fora)</span><span class="val-num">{_num_br(tots.get('cbs_debito', 0))}</span></div>
    <div class="cell" style="width:25%;background:#f0fdfa;"><span class="lbl">Total IBS Estadual (UF — Por Fora)</span><span class="val-num">{_num_br(tots.get('ibs_uf_debito', 0))}</span></div>
    <div class="cell" style="width:25%;background:#f0fdfa;"><span class="lbl">Total IBS Municipal (Por Fora)</span><span class="val-num">{_num_br(tots.get('ibs_mun_debito', 0))}</span></div>
    <div class="cell" style="width:25%;background:#f0fdfa;"><span class="lbl">Total CBS + IBS (vNFTot - Prod.)</span><span class="val-num">{_num_br(float(tots.get('cbs_debito', 0)) + float(tots.get('ibs_debito', 0)))}</span></div>
  </div>

  <!-- TRANSPORTADOR / VOLUMES -->
  <div class="sec-title">Transportador / Volumes Transportados</div>
  <div class="row">
    <div class="cell" style="width:42%;"><span class="lbl">Razão Social</span><span class="val">-</span></div>
    <div class="cell" style="width:18%;"><span class="lbl">Frete por Conta</span><span class="val">9 - SEM FRETE</span></div>
    <div class="cell" style="width:12%;"><span class="lbl">Código ANTT</span><span class="val">-</span></div>
    <div class="cell" style="width:12%;"><span class="lbl">Placa do Veículo</span><span class="val">-</span></div>
    <div class="cell" style="width:4%;"><span class="lbl">UF</span><span class="val">-</span></div>
    <div class="cell" style="width:12%;"><span class="lbl">CNPJ / CPF</span><span class="val">-</span></div>
  </div>

  <!-- DADOS DO PRODUTO / SERVIÇO -->
  <div class="sec-title">Dados do Produto / Serviço</div>
  <table class="prod">
    <thead>
      <tr>
        <th style="width:6%;">Cód. Prod.</th>
        <th style="width:22%;">Descrição do Produto / Serviço</th>
        <th style="width:7%;">NCM/SH</th>
        <th style="width:4%;">CST</th>
        <th style="width:4.5%;">CFOP</th>
        <th style="width:4%;">Unid.</th>
        <th style="width:5.5%;">Quant.</th>
        <th style="width:7%;">Valor Unit.</th>
        <th style="width:7.5%;">Valor Total</th>
        <th style="width:6.5%;">BC ICMS</th>
        <th style="width:6%;">Valor ICMS</th>
        <th style="width:5%;">Valor IPI</th>
        <th style="width:4.5%;">Alíq. ICMS</th>
        <th style="width:4.5%;">Alíq. IPI</th>
        <th style="width:5%;">CBS</th>
        <th style="width:5%;">IBS</th>
      </tr>
    </thead>
    <tbody>{rows_html}</tbody>
  </table>

  <!-- CÁLCULO DO ISSQN -->
  <div class="sec-title">Cálculo do ISSQN</div>
  <div class="row">
    <div class="cell" style="width:28%;"><span class="lbl">Inscrição Municipal</span><span class="val">-</span></div>
    <div class="cell" style="width:18%;"><span class="lbl">Valor Total dos Serviços</span><span class="val-num">{_brl(sum(it['valor_total'] for it in itens if it.get('natureza') == 'SERVICO'))}</span></div>
    <div class="cell" style="width:18%;"><span class="lbl">Base de Cálculo do ISSQN</span><span class="val-num">{_brl(sum(it['valor_total'] for it in itens if it.get('natureza') == 'SERVICO'))}</span></div>
    <div class="cell" style="width:18%;"><span class="lbl">Alíquota ISSQN</span><span class="val-num">{_pct(5.0 if any(it.get('natureza') == 'SERVICO' for it in itens) else 0.0)}</span></div>
    <div class="cell" style="width:18%;"><span class="lbl">Valor Total do ISSQN</span><span class="val-num">{_brl(tots.get('iss_debito', 0))}</span></div>
  </div>

  <!-- DADOS ADICIONAIS -->
  <div class="sec-title">Dados Adicionais</div>
  <div class="row">
    <div class="cell" style="width:72%;min-height:28px;">
      <span class="lbl">Informações Complementares</span>
      <div style="font-size:6.5px;">
        SIMULAÇÃO HOMOLOGAÇÃO FISCAL {ano} (LC 214/2025) • CST/cClassTrib: {', '.join(sorted({f"{it['cst']}/{it['cclasstrib']}" for it in itens}))}.<br/>
        TRIB. APROX. VENDA: {_brl(tots.get('tributos_venda_total', 0))} ({_pct(tots.get('carga_efetiva_perc', 0))} s/ Receita Bruta) • CBS: {_brl(tots.get('cbs_debito', 0))} | IBS: {_brl(tots.get('ibs_debito', 0))} | ICMS/DIFAL/ISS: {_brl(float(tots.get('icms_debito', 0)) + float(tots.get('difal_saida', 0)) + float(tots.get('iss_debito', 0)))}.
      </div>
    </div>
    <div class="cell" style="width:28%;min-height:28px;"><span class="lbl">Reservado ao Fisco</span></div>
  </div>

  <!-- RELATÓRIO SINTÉTICO DE VALORES E % -->
  <div class="sintese">
    <h3>Relatório Sintético de Valores e % de Incidência ({ano})</h3>
    <div class="sint-grid">
      <div class="sint-col">
        <table class="stbl">
          <thead><tr><th>Entrada / Compra &amp; Créditos</th><th class="num">Valor</th><th class="num">% s/ Compra</th></tr></thead>
          <tbody>
            <tr><td>Valor dos Produtos / Aquisição</td><td class="num">{_brl(custo_bruto)}</td><td class="num">100,00%</td></tr>
            <tr><td>(+) Frete / IPI / ICMS-ST / DIFAL Compra</td><td class="num">{_brl(float(tots.get('total_nota_compra', 0)) - custo_bruto)}</td><td class="num">{pct_cmp(float(tots.get('total_nota_compra', 0)) - custo_bruto)}</td></tr>
            <tr class="tot"><td>(=) Total Nota de Compra</td><td class="num">{_brl(tots.get('total_nota_compra', 0))}</td><td class="num">{pct_cmp(tots.get('total_nota_compra', 0))}</td></tr>
            <tr><td>(–) Crédito ICMS / PIS / COFINS</td><td class="num">{_brl(tots.get('creditos_legados', 0))}</td><td class="num">{pct_cmp(tots.get('creditos_legados', 0))}</td></tr>
            <tr><td>(–) Crédito CBS (Entrada)</td><td class="num">{_brl(tots.get('cbs_credito', 0))}</td><td class="num">{pct_cmp(tots.get('cbs_credito', 0))}</td></tr>
            <tr><td>(–) Crédito IBS (Entrada)</td><td class="num">{_brl(tots.get('ibs_credito', 0))}</td><td class="num">{pct_cmp(tots.get('ibs_credito', 0))}</td></tr>
            <tr class="tot"><td>(=) Custo Líquido Real</td><td class="num">{_brl(tots.get('custo_liquido', 0))}</td><td class="num">{pct_cmp(tots.get('custo_liquido', 0))}</td></tr>
          </tbody>
        </table>
      </div>
      <div class="sint-col" style="padding-right:0;padding-left:6px;">
        <table class="stbl">
          <thead><tr><th>Saída / Venda, Tributos &amp; Margem</th><th class="num">Valor</th><th class="num">% s/ Rec. Bruta</th></tr></thead>
          <tbody>
            <tr><td>(+) Receita Bruta (Produtos/Serviços)</td><td class="num">{_brl(rec_bruta)}</td><td class="num">100,00%</td></tr>
            <tr><td>(–) ICMS / DIFAL / ISS / PIS-COFINS (Por Dentro)</td><td class="num">{_brl(tots.get('tributos_por_dentro', 0))}</td><td class="num">{pct_rec(tots.get('tributos_por_dentro', 0))}</td></tr>
            <tr><td>(=) Receita Líquida</td><td class="num">{_brl(tots.get('receita_liquida', 0))}</td><td class="num">{pct_rec(tots.get('receita_liquida', 0))}</td></tr>
            <tr><td>(+) CBS Saída (Por Fora)</td><td class="num">{_brl(tots.get('cbs_debito', 0))}</td><td class="num">{pct_rec(tots.get('cbs_debito', 0))}</td></tr>
            <tr><td>(+) IBS UF + Municipal (Por Fora)</td><td class="num">{_brl(tots.get('ibs_debito', 0))}</td><td class="num">{pct_rec(tots.get('ibs_debito', 0))}</td></tr>
            <tr><td>(=) Carga Tributária Total Venda</td><td class="num">{_brl(tots.get('tributos_venda_total', 0))}</td><td class="num">{_pct(tots.get('carga_efetiva_perc', 0))}</td></tr>
            <tr><td>(=) Saldo Líquido a Recolher (Débito − Crédito Entrada)</td><td class="num">{_brl(max(0.0, float(tots.get('tributos_venda_total', 0)) - float(tots.get('creditos_total', 0))))}</td><td class="num">{pct_rec(max(0.0, float(tots.get('tributos_venda_total', 0)) - float(tots.get('creditos_total', 0))))}</td></tr>
            <tr class="tot"><td>(=) Lucro / Margem &amp; Total NF (vNFTot)</td><td class="num">{_brl(tots.get('lucro_bruto', 0))} / {_brl(v_nf)}</td><td class="num">{_pct(tots.get('margem_liquida_perc', 0))}</td></tr>
          </tbody>
        </table>
      </div>
    </div>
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
      <tr><td>(=) Lucro Antes IRPJ / CSLL (LAIR)</td><td class="num">{_brl(t26.get('lucro_antes_irpj_csll', t26.get('lucro_bruto', 0)))}</td><td class="num">{_brl(tano.get('lucro_antes_irpj_csll', tano.get('lucro_bruto', 0)))}</td></tr>
      <tr><td>(–) IRPJ Estimado (c/ Adic. 10%)</td><td class="num">{_brl(t26.get('irpj_debito', 0))}</td><td class="num">{_brl(tano.get('irpj_debito', 0))}</td></tr>
      <tr><td>(–) CSLL Estimada (c/ Bônus Adimplência 8%)</td><td class="num">{_brl(t26.get('csll_debito', 0))}</td><td class="num">{_brl(tano.get('csll_debito', 0))}</td></tr>
      <tr class="bold"><td>(=) Lucro Líquido Final / Margem</td><td class="num">{_brl(t26.get('lucro_bruto', 0))} ({_pct(t26.get('margem_liquida_perc', 0))})</td><td class="num">{_brl(tano.get('lucro_bruto', 0))} ({_pct(tano.get('margem_liquida_perc', 0))})</td></tr>
      <tr><td>(+) CBS + IBS Destacados Por Fora (vNFTot = {_brl(tano.get('v_nftot', 0))})</td><td class="num">{_brl(t26.get('cbs_debito', 0) + t26.get('ibs_debito', 0))}</td><td class="num">{_brl(tano.get('cbs_debito', 0) + tano.get('ibs_debito', 0))}</td></tr>
    </tbody>
  </table>
  <h3>2. Composição Analítica Passo a Passo ({ano})</h3>
  {casc_html}
  <h3>3. Insights e Fundamentação Legal (LC 214/2025)</h3>
  <ul>{ins_html}</ul>
</body></html>"""
    return weasyprint.HTML(string=html).write_pdf()
