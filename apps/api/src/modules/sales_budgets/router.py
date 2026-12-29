from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, UploadFile, File, Form, Request
from sqlalchemy.orm import Session
from uuid import UUID
from typing import Optional, Dict, Any
from datetime import datetime, timezone
from src.core.database import get_db
from src.modules.auth.dependencies import get_current_user, get_active_company
from src.modules.users.models import User
from src.modules.sales_budgets import service, schemas, express_service, onboarding_service
from src.modules.sales_budgets.schemas import (
    SalesBudgetCreate, SalesBudgetUpdate, SalesBudgetOut,
    SalesBudgetStatusUpdate, SalesBudgetHeaderUpdate,
    WorkflowTransitionSchema,
    ExpressKitPricingRequest, ExpressKitPricingResponse,
    ExpressSaleSaveRequest,
    ExpressAuthorizeManagerRequest, ExpressFinalizeRequest
)


router = APIRouter(prefix="/sales-budgets", tags=["Sales Budgets"])


from fastapi import Query

@router.get("")
def list_budgets(
    skip: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=1000),
    q: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    vendedor_id: Optional[str] = Query(None),
    responsavel_id: Optional[str] = Query(None),
    sales_team_id: Optional[str] = Query(None),
    express_only: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    budgets, total = service.list_budgets(
        db, current_user.tenant_id, company_id, skip, limit, q, status, 
        user_id=current_user.id, vendedor_id=vendedor_id, responsavel_id=responsavel_id,
        sales_team_id=sales_team_id, express_only=express_only
    )
    # Resolve latest onboarding link per budget + batch user names for analyst approval/rejection
    latest_links_map = {}
    analyst_user_ids = set()
    for b in budgets:
        raw_links = getattr(b, "onboarding_links", None) or []
        if raw_links:
            latest_lnk = sorted(
                raw_links,
                key=lambda lnk: lnk.created_at or datetime.min.replace(tzinfo=timezone.utc),
                reverse=True,
            )[0]
            latest_links_map[str(b.id)] = latest_lnk
            if getattr(latest_lnk, "approved_by_user_id", None):
                analyst_user_ids.add(str(latest_lnk.approved_by_user_id))
            if getattr(latest_lnk, "rejected_by_user_id", None):
                analyst_user_ids.add(str(latest_lnk.rejected_by_user_id))

    analyst_names_map = {}
    if analyst_user_ids:
        u_rows = db.query(User.id, User.name).filter(User.id.in_(list(analyst_user_ids))).all()
        analyst_names_map = {str(r[0]): r[1] for r in u_rows}

    # Batch-resolve proposal delivery/read summary for Express budgets
    proposal_wa_map = {}
    proposal_em_map = {}
    if budgets:
        from src.modules.messaging.models import WhatsAppLog, EmailLog
        b_ids_str = [str(b.id) for b in budgets]
        for wl in (
            db.query(WhatsAppLog)
            .filter(
                WhatsAppLog.source_entity_id.in_(b_ids_str),
                WhatsAppLog.action_key == "express_sale.send_proposal",
            )
            .order_by(WhatsAppLog.created_at.desc())
            .all()
        ):
            if wl.source_entity_id and wl.source_entity_id not in proposal_wa_map:
                proposal_wa_map[wl.source_entity_id] = wl
        for el in (
            db.query(EmailLog)
            .filter(
                EmailLog.source_entity_id.in_(b_ids_str),
                EmailLog.action_key == "express_sale.send_proposal",
            )
            .order_by(EmailLog.created_at.desc())
            .all()
        ):
            if el.source_entity_id and el.source_entity_id not in proposal_em_map:
                proposal_em_map[el.source_entity_id] = el

    result = []
    for b in budgets:
        try:
            dre = service.get_opportunity_dre(db, b.tenant_id, b.id, b.company_id)
            total_entradas = float(dre["entradas"]["total_entradas"])
            margem_liquida = float(dre["margem_liquida"])
            
            is_rental = dre["header"]["is_rental"]
            valid_rentals = [ri for ri in b.rental_items if getattr(ri, "tipo_contrato_kit", None) != 'VENDA_EQUIPAMENTOS']
            
            if is_rental:
                fat_venda = 0.0
                total_faturamento_rental = total_entradas
                valor_mensal_total_rental = sum(float(ri.valor_mensal or 0) * float(ri.quantidade or 1) for ri in valid_rentals)
                prazo_max_rental = max([int(ri.prazo_contrato or 0) for ri in valid_rentals]) if valid_rentals else 0
                mv = 0.0
                mr = margem_liquida
            else:
                fat_venda = total_entradas
                total_faturamento_rental = 0.0
                valor_mensal_total_rental = 0.0
                prazo_max_rental = 0
                mv = margem_liquida
                mr = 0.0
                
            mg = margem_liquida
        except Exception:
            lucro_venda, fat_venda = _calc_margem_venda(b.items, b.rental_items, db)
            lucro_rental, fat_rental = _calc_margem_rental(b.rental_items, getattr(b, "prazo_instalacao_meses", 0))
            
            mv = float(round(lucro_venda / fat_venda * 100, 2)) if fat_venda > 0 else 0.0
            mr = float(round(lucro_rental / fat_rental * 100, 2)) if fat_rental > 0 else 0.0
            
            fat_geral = fat_venda + fat_rental
            if fat_geral > 0:
                mg = float(round((lucro_venda + lucro_rental) / fat_geral * 100, 2))
            else:
                mg = 0.0
                
            valid_rentals = [ri for ri in b.rental_items if getattr(ri, "tipo_contrato_kit", None) != 'VENDA_EQUIPAMENTOS']
            total_faturamento_rental = sum(float(ri.valor_mensal or getattr(ri, "kit_valor_mensal", 0) or 0) * float(ri.quantidade or 1) * max(0, int(ri.prazo_contrato or 0) - int(getattr(b, "prazo_instalacao_meses", 0) or 0)) for ri in valid_rentals)
            total_faturamento_rental += sum(float(getattr(ri, "kit_vlr_instal_calc", 0) or getattr(ri, "valor_instalacao_item", 0) or 0) * float(ri.quantidade or 1) for ri in valid_rentals)
            
            valor_mensal_total_rental = sum(float(ri.valor_mensal or 0) * float(ri.quantidade or 1) for ri in valid_rentals)
            prazo_max_rental = max([int(ri.prazo_contrato or 0) for ri in valid_rentals]) if valid_rentals else 0
            
        latest_lnk = latest_links_map.get(str(b.id))
        p_wa = proposal_wa_map.get(str(b.id))
        p_em = proposal_em_map.get(str(b.id))
        p_wa_status = (getattr(p_wa, "delivery_status", None) or p_wa.status) if p_wa else None
        p_em_status = (p_em.status.value if hasattr(p_em.status, "value") else str(p_em.status)) if p_em else None
        p_em_opens = int(getattr(p_em, "open_count", 0) or 0) if p_em else 0
        p_is_read = bool((p_wa_status and str(p_wa_status).upper() == "READ") or p_em_opens > 0)
        result.append({
            "id": b.id,
            "numero_orcamento": b.numero_orcamento,
            "titulo": b.titulo,
            "status": b.status,
            "data_orcamento": b.data_orcamento,
            "customer_id": b.customer_id,
            "customer_nome": (b.customer.nome_fantasia or b.customer.razao_social) if b.customer else getattr(b, "cliente_nome_avulso", None),
            "onboarding_status": latest_lnk.status if latest_lnk else None,
            "onboarding_open_count": int(getattr(latest_lnk, "open_count", 0) or 0) if latest_lnk else 0,
            "onboarding_rejection_reason": getattr(latest_lnk, "rejection_reason", None) if latest_lnk else None,
            "onboarding_rejected_by_name": analyst_names_map.get(str(latest_lnk.rejected_by_user_id)) if (latest_lnk and getattr(latest_lnk, "rejected_by_user_id", None)) else None,
            "onboarding_approved_by_name": analyst_names_map.get(str(latest_lnk.approved_by_user_id)) if (latest_lnk and getattr(latest_lnk, "approved_by_user_id", None)) else None,
            "onboarding_submitted_at": latest_lnk.submitted_at.isoformat() if (latest_lnk and latest_lnk.submitted_at) else None,
            "proposal_dispatched": bool(p_wa or p_em),
            "proposal_read_by_client": p_is_read,
            "proposal_whatsapp_status": p_wa_status,
            "proposal_email_status": p_em_status,
            "proposal_email_open_count": p_em_opens,
            "vendedor_nome": b.vendedor.name if b.vendedor else "Não atribuído",
            "responsavel_nome": ", ".join([r.user.name for r in b.responsaveis if r.user]) if b.responsaveis else "Não atribuído",
            "total_venda": fat_venda,
            "margem_venda": mv,
            "total_faturamento_rental": total_faturamento_rental,
            "valor_mensal_total_rental": valor_mensal_total_rental,
            "prazo_max_rental": prazo_max_rental,
            "margem_rental": mr,
            "margem_geral": mg,
            "created_at": b.created_at,
        })
    return {"total": total, "items": result}


def _calc_margem_venda(items, rental_items, db: Session = None) -> tuple[float, float]:
    if not db or not items:
        total_lucro = sum(float(i.lucro_unit or 0) * float(i.quantidade or 1) for i in items)
        total_venda = sum(float(i.total_venda or 0) for i in items)
        
        if rental_items:
            for ri in rental_items:
                if ri.tipo_contrato_kit == 'VENDA_EQUIPAMENTOS':
                    total_lucro += float(ri.kit_lucro_mensal or 0) * float(ri.quantidade or 1)
                    total_venda += float(ri.kit_valor_mensal or 0) * float(ri.quantidade or 1)
                    
        return (total_lucro, total_venda)

    from src.modules.purchase_budgets.models import PurchaseBudget
    from src.modules.sales_budgets.models import SalesBudgetPurchaseBudget
    from sqlalchemy import or_
    purchase_budgets = db.query(PurchaseBudget).filter(
        or_(
            PurchaseBudget.sales_budget_id == budget.id,
            PurchaseBudget.id.in_(
                db.query(SalesBudgetPurchaseBudget.purchase_budget_id).filter(
                    SalesBudgetPurchaseBudget.sales_budget_id == budget.id
                )
            )
        ),
        PurchaseBudget.tenant_id == budget.tenant_id
    ).all()

    opp_product_taxes = {}
    for item in rental_items:
        if not item.opportunity_kit_id and item.product_id:
            opp_product_taxes[item.product_id] = {
                "difal": float(item.difal_unit or 0.0),
                "st": float(item.icms_st_unit or 0.0)
            }

    from src.modules.opportunity_kits.models import OpportunityKit
    from src.modules.opportunity_kits.service import OpportunityKitService
    kit_service = OpportunityKitService(db)

    kit_ids = set(i.opportunity_kit_id for i in items if i.opportunity_kit_id)
    kit_ids.update(ri.opportunity_kit_id for ri in rental_items if ri.opportunity_kit_id)

    kits_by_id = {}
    for kit_id in kit_ids:
        kit = db.query(OpportunityKit).filter(OpportunityKit.id == kit_id).first()
        if kit:
            kits_by_id[kit.id] = kit
            try:
                kit_financials = kit_service.calculate_financials(kit, budget.tenant_id, sales_budget_id=str(budget.id))
                for item_sum in kit_financials.get("item_summaries", []):
                    p_id = item_sum.get("product_id")
                    if p_id:
                        p_uuid = UUID(p_id) if isinstance(p_id, str) else p_id
                        opp_product_taxes[p_uuid] = {
                            "difal": float(item_sum.get("difal_unitario") or 0.0),
                            "st": float(item_sum.get("icms_st_unitario") or 0.0)
                        }
            except Exception:
                pass

    product_suppliers = {}
    for pb in purchase_budgets:
        for pb_item in pb.items:
            if pb_item.product_id:
                product_suppliers[pb_item.product_id] = pb_item

    venda_consolidada = 0.0
    custo_consolidado = 0.0
    custo_impostos = 0.0
    impostos_venda = 0.0
    despesas_totais = 0.0
    total_ipi_all = 0.0
    custo_servicos_proprios_total = 0.0

    for item in items:
        qty = float(item.quantidade or 1.0)
        if not item.opportunity_kit_id and item.product_id:
            pb_item = product_suppliers.get(item.product_id)
            custo_unit = float(pb_item.valor_unitario) if pb_item else float(item.custo_unit_base or 0.0)
            
            difal_unit = 0.0
            st_unit = 0.0
            
            tax_info = opp_product_taxes.get(item.product_id)
            if tax_info:
                difal_unit = tax_info["difal"]
                st_unit = tax_info["st"]
            
            if difal_unit == 0.0 and pb_item and pb_item.difal_unitario is not None:
                difal_unit = float(pb_item.difal_unitario)
            if st_unit == 0.0 and pb_item and pb_item.st_unitario is not None:
                st_unit = float(pb_item.st_unitario)
                
            purchase_tax_unit = difal_unit + st_unit
            
            ipi_unit = 0.0
            if pb_item and pb_item.ipi_valor is not None and float(pb_item.ipi_valor) > 0.0:
                pb_qty = float(pb_item.quantidade) if float(pb_item.quantidade) > 0 else 1.0
                ipi_unit = float(pb_item.ipi_valor) / pb_qty
            total_ipi_all += ipi_unit * qty
            
            pis_unit = float(item.pis_unit or 0.0)
            cofins_unit = float(item.cofins_unit or 0.0)
            csll_unit = float(item.csll_unit or 0.0)
            irpj_unit = float(item.irpj_unit or 0.0)
            icms_unit = float(item.icms_unit or 0.0)
            iss_unit = float(item.iss_unit or 0.0)
            sales_tax_unit = pis_unit + cofins_unit + csll_unit + irpj_unit + icms_unit + iss_unit
            
            venda_unit = float(item.venda_unit or 0.0)
            venda_total = venda_unit * qty
            custo_total = custo_unit * qty
            purchase_tax_total = purchase_tax_unit * qty
            sales_tax_total = sales_tax_unit * qty
            
            frete_venda_unit = float(item.frete_venda_unit or 0.0)
            desp_adm_unit = float(item.despesa_adm_unit or 0.0)
            comissao_unit = float(item.comissao_unit or 0.0)
            
            frete_total = frete_venda_unit * qty
            desp_adm_total = desp_adm_unit * qty
            comissao_total = comissao_unit * qty
            despesas_adm_total = frete_total + desp_adm_total + comissao_total
            
            venda_consolidada += venda_total
            custo_consolidado += custo_total
            custo_impostos += purchase_tax_total
            impostos_venda += sales_tax_total
            despesas_totais += despesas_adm_total
            
        elif item.opportunity_kit_id:
            kit = kits_by_id.get(item.opportunity_kit_id)
            if kit:
                try:
                    kit_financials = kit_service.calculate_financials(kit, budget.tenant_id, sales_budget_id=str(budget.id))
                    vlr_instal_calc = float(kit_financials["summary"].get("vlr_instal_calc", 0.0) or 0.0)
                    vlt_manut = float(kit_financials["summary"].get("vlt_manut", 0.0) or 0.0)
                    custo_servicos_proprios_total += (vlr_instal_calc + vlt_manut) * qty

                    for summary in kit_financials.get("item_summaries", []):
                        p_id = summary.get("product_id")
                        p_uuid = UUID(p_id) if isinstance(p_id, str) else p_id
                        kit_item = next((ki for ki in kit.items if ki.product_id == p_uuid), None)
                        qty_in_kit = float(kit_item.quantidade_no_kit) if kit_item else 1.0
                        component_qty = qty * qty_in_kit
                        
                        if p_uuid:
                            difal_unit = float(summary.get("difal_unitario") or 0.0)
                            st_unit = float(summary.get("icms_st_unitario") or 0.0)
                            ipi_unit = float(summary.get("ipi_unit") or 0.0)
                            base_forn = summary.get("base_fornecedor")
                            if base_forn is not None:
                                custo_unit = float(base_forn)
                            else:
                                custo_unit = float(summary.get("custo_base_unitario_item") or 0.0) - (difal_unit + st_unit)
                        else:
                            difal_unit = 0.0
                            st_unit = 0.0
                            ipi_unit = 0.0
                            custo_unit = float(summary.get("custo_base_unitario_item") or 0.0)
                            
                        purchase_tax_unit = difal_unit + st_unit
                        total_ipi_all += ipi_unit * component_qty
                        
                        sales_tax_unit = float(summary.get("imposto_venda_item") or 0.0) / qty_in_kit if qty_in_kit > 0 else 0.0
                        
                        venda_unit = float(summary.get("venda_unitario_item") or 0.0)
                        venda_total = venda_unit * component_qty
                        custo_total = custo_unit * component_qty
                        purchase_tax_total = purchase_tax_unit * component_qty
                        sales_tax_total = sales_tax_unit * component_qty
                        
                        frete_venda_unit = float(summary.get("frete_venda_item") or 0.0) / qty_in_kit if qty_in_kit > 0 else 0.0
                        desp_adm_unit = float(summary.get("desp_adm_item") or 0.0) / qty_in_kit if qty_in_kit > 0 else 0.0
                        comissao_unit = float(summary.get("comissao_item") or 0.0) / qty_in_kit if qty_in_kit > 0 else 0.0
                        
                        frete_total = frete_venda_unit * component_qty
                        desp_adm_total = desp_adm_unit * component_qty
                        comissao_total = comissao_unit * component_qty
                        despesas_adm_total = frete_total + desp_adm_total + comissao_total
                        
                        venda_consolidada += venda_total
                        custo_consolidado += custo_total
                        custo_impostos += purchase_tax_total
                        impostos_venda += sales_tax_total
                        despesas_totais += despesas_adm_total
                except Exception:
                    pass

    if rental_items:
        for ri in rental_items:
            if ri.tipo_contrato_kit == 'VENDA_EQUIPAMENTOS':
                venda_consolidada += float(ri.kit_valor_mensal or 0) * float(ri.quantidade or 1)

    lucro_total = venda_consolidada - (custo_consolidado + total_ipi_all) - custo_impostos - impostos_venda - despesas_totais - custo_servicos_proprios_total
    return (lucro_total, venda_consolidada)


def _calc_margem_rental(rental_items, prazo_instalacao: int = 0) -> tuple[float, float]:
    valid_rentals = [ri for ri in rental_items if getattr(ri, "tipo_contrato_kit", None) != 'VENDA_EQUIPAMENTOS']
    
    total_faturamento = 0.0
    total_custo = 0.0
    
    for ri in valid_rentals:
        q = float(ri.quantidade or 1)
        pCtrRaw = int(ri.prazo_contrato or 36)
        pCtr = max(0, pCtrRaw - (prazo_instalacao or 0))
        
        is_instalacao = getattr(ri, "tipo_contrato_kit", None) == 'INSTALACAO' or getattr(ri, "is_kit_instalacao", False)
        
        fat_mensal = float(ri.valor_mensal or getattr(ri, "kit_valor_mensal", 0) or 0)
        instalacao = float(getattr(ri, "kit_vlr_instal_calc", 0) or getattr(ri, "valor_instalacao_item", 0) or 0)
        
        impostos_mensal = float(ri.impostos_mensal or getattr(ri, "kit_valor_impostos", 0) or 0)
        perc_impostos = float(ri.perc_impostos_total or 0) / 100.0
        
        custo_op_mensal = float(ri.custo_total_mensal or ri.custo_manut_mensal or getattr(ri, "kit_vlt_manut", 0) or 0)
        comissao_mensal = float(ri.comissao_mensal or 0)
        perc_comissao = float(ri.perc_comissao or 0) / 100.0
        
        if is_instalacao:
            fat_lifetime = fat_mensal * q
            impostos_total = impostos_mensal * q
            custo_op_total = custo_op_mensal * q
            comissao_total = comissao_mensal * q
            investimento = float(ri.custo_total_aquisicao or 0) * q
        else:
            fat_lifetime = (fat_mensal * pCtr + instalacao) * q
            impostos_total = (impostos_mensal * pCtr + instalacao * perc_impostos) * q
            custo_op_total = (custo_op_mensal * pCtr) * q
            comissao_total = (comissao_mensal * pCtr + instalacao * perc_comissao) * q
            investimento = float(ri.custo_total_aquisicao or 0) * q
            
        custo_lifetime = investimento + impostos_total + custo_op_total + comissao_total
        
        total_faturamento += fat_lifetime
        total_custo += custo_lifetime
        
    lucro = total_faturamento - total_custo
    return (lucro, total_faturamento)


@router.get("/check-st")
def check_st(
    ncm_codigo: str,
    company_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Check if a product NCM has ST rules for the company's UF."""
    from src.modules.companies.models import Company
    company = db.query(Company).filter(Company.id == company_id).first()
    company_uf = company.state_id if company else ""
    has_st = service.check_st_flag(db, current_user.tenant_id, ncm_codigo, company_uf)
    return {"has_st": has_st}


@router.get("/product-cost-composition/{product_id}")
def get_product_cost_composition(
    product_id: str,
    tipo: str = "REVENDA",
    sales_budget_id: Optional[str] = None,
    quantidade: Optional[float] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Return the full cost composition breakdown for a product."""
    res = service.calculate_product_cost_composition(
        db,
        product_id,
        current_user.tenant_id,
        tipo,
        sales_budget_id=sales_budget_id,
        required_qty=quantidade,
    )
    if not res:
        raise HTTPException(status_code=404, detail="Produto não encontrado")
    return res


# ─── Express Sales (Vendas Express / Varejo) Endpoints ───

@router.post("/express/calculate-pricing", response_model=ExpressKitPricingResponse)
def calculate_express_kit_pricing(
    req: ExpressKitPricingRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    """
    Calculates dynamic reverse-engineered pricing for a kit in Express Sales,
    enforcing mutual exclusivity between Discount and Markup, and resolving
    the resulting commission % from the team/company Commercial Policy.
    """
    from src.modules.sales_budgets import express_service
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header obrigatório")
    return express_service.calculate_express_pricing(
        db, current_user.tenant_id, company_id, req, current_user=current_user
    )


@router.post("/express/save")
def save_express_sale_endpoint(
    req: ExpressSaleSaveRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    """
    Saves or updates an Express Sale, automatically generating team-based proposal numbering,
    binding cloned kits, and recording granular audit diff history.
    """
    from src.modules.sales_budgets import express_service
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header obrigatório")
    
    is_update = req.budget_id is not None
    budget = express_service.save_express_sale(
        db, current_user.tenant_id, company_id, req, current_user
    )

    action_key = "opportunity.updated" if is_update else "opportunity.created"
    _emit_opportunity_event(
        db=db,
        budget_id=str(budget.id),
        action_key=action_key,
        user=current_user,
        background_tasks=background_tasks,
    )

    return _budget_to_dict(budget, db)


@router.post("/express/{budget_id}/authorize-manager")
def authorize_express_sale_endpoint(
    budget_id: UUID,
    req: schemas.ExpressAuthorizeManagerRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header obrigatório")
    
    return express_service.authorize_express_sale_by_manager(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=company_id,
        budget_id=budget_id,
        req=req,
        current_user=current_user
    )


@router.get("/express/{budget_id}/proposal-preview")
def get_express_proposal_preview_endpoint(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company),
):
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header obrigatório")

    from src.modules.sales_budgets import proposal_dispatch_service

    bundle = proposal_dispatch_service.render_express_proposal_bundle(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=company_id,
        budget_id=budget_id,
        current_user=current_user,
    )
    return {
        "numero_proposta": bundle["numero_proposta"],
        "filename": bundle["filename"],
        "template_id": bundle["template_id"],
        "template_nome": bundle["template_nome"],
        "html": bundle["preview_html"],
        "default_whatsapp": bundle["default_whatsapp"],
        "default_email": bundle["default_email"],
        "summary": bundle["context"],
    }


@router.get("/express/{budget_id}/proposal-pdf")
def download_express_proposal_pdf_endpoint(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company),
):
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header obrigatório")

    from fastapi.responses import Response
    from src.modules.sales_budgets import proposal_dispatch_service

    pdf_bytes, filename, _ = proposal_dispatch_service.generate_express_proposal_pdf_bytes(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=company_id,
        budget_id=budget_id,
        current_user=current_user,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/express/{budget_id}/send-proposal")
def send_express_proposal_endpoint(
    budget_id: UUID,
    req: schemas.ExpressProposalSendRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company),
):
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header obrigatório")

    from src.modules.sales_budgets import proposal_dispatch_service

    return proposal_dispatch_service.dispatch_express_proposal_to_client(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=company_id,
        budget_id=budget_id,
        current_user=current_user,
        send_whatsapp=req.send_whatsapp,
        recipient_whatsapp=req.recipient_whatsapp,
        send_email=req.send_email,
        recipient_email=req.recipient_email,
        resumo_comercial=req.resumo_comercial,
        custom_note=req.custom_note,
        frontend_origin=req.frontend_origin,
        background_tasks=background_tasks,
    )


def _dispatch_onboarding_notifications(
    db: Session,
    budget_id: UUID,
    tenant_id: str,
    current_user: User,
    background_tasks: BackgroundTasks,
    frontend_origin: Optional[str] = None,
) -> Dict[str, Any]:
    from src.modules.sales_budgets.models import SalesBudget, CustomerOnboardingLink
    from src.modules.messaging.service import send_customer_onboarding_email, render_template
    from src.modules.messaging import whatsapp_service

    budget = db.query(SalesBudget).filter(SalesBudget.id == budget_id).first()
    if not budget:
        return {}
    link = db.query(CustomerOnboardingLink).filter(
        CustomerOnboardingLink.sales_budget_id == budget.id
    ).order_by(CustomerOnboardingLink.created_at.desc()).first()
    if not link:
        return {}

    serialized = onboarding_service.serialize_onboarding_link(link, frontend_origin)
    public_url = serialized["public_url"]
    cliente_nome = (
        (budget.customer.nome_fantasia or budget.customer.razao_social)
        if budget.customer
        else (budget.cliente_nome_avulso or "Cliente")
    )
    vendedor_nome = onboarding_service._resolve_vendedor_name(budget)
    equipe_venda_nome = (
        budget.sales_team.nome.strip()
        if getattr(budget, "sales_team", None) and budget.sales_team.nome
        else (
            (budget.company.nome_fantasia or budget.company.razao_social)
            if budget.company
            else "STELSEG / STELMAT"
        )
    )
    valor_fmt = f"R$ {float(budget.valor_total or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    ctx = {
        "cliente": cliente_nome,
        "numero_proposta": budget.numero_orcamento or str(budget.id)[:8],
        "vendedor": vendedor_nome,
        "equipe_venda": equipe_venda_nome,
        "empresa": equipe_venda_nome,
        "valor_total": valor_fmt,
        "link_ficha_cadastral": public_url,
    }

    email_result = None
    whatsapp_result = None
    now = datetime.now(timezone.utc)

    # Dispara e-mail pelo Trigger da Mensageria (para o e-mail do cliente e/ou destinatários configurados no Trigger)
    from src.modules.messaging.service import ensure_default_onboarding_trigger
    onboarding_trigger = ensure_default_onboarding_trigger(db, tenant_id)
    has_trigger_extra = onboarding_trigger.recipients_type.value in ("FIXED", "ROLE_BASED")
    if link.recipient_email or has_trigger_extra:
        email_result = send_customer_onboarding_email(
            db=db,
            tenant_id=tenant_id,
            recipient_email=link.recipient_email,
            context=ctx,
            source_entity_id=str(budget.id),
            user=current_user,
            background_tasks=background_tasks,
        )
        if email_result.get("primary_log_id"):
            link.email_log_id = email_result["primary_log_id"]
        if email_result.get("dispatched"):
            link.email_sent_at = now

    if link.recipient_whatsapp:
        wa_cfg = whatsapp_service.get_or_create_whatsapp_config(db, tenant_id)
        wa_body = render_template(wa_cfg.message_template or whatsapp_service.DEFAULT_WHATSAPP_TEMPLATE, ctx)
        whatsapp_result = whatsapp_service.send_whatsapp_message(
            db=db,
            tenant_id=tenant_id,
            recipient_phone=link.recipient_whatsapp,
            message_body=wa_body,
            action_key="express_sale.customer_onboarding",
            source_module="vendas_express",
            source_entity_id=str(budget.id),
            user=current_user,
        )
        if whatsapp_result.get("log_id"):
            link.whatsapp_log_id = whatsapp_result["log_id"]
        if whatsapp_result.get("sent"):
            link.whatsapp_sent_at = now

    db.add(link)
    db.commit()
    db.refresh(link)

    return {
        "onboarding_link": onboarding_service.serialize_onboarding_link(link, frontend_origin, db=db),
        "email_dispatch": email_result,
        "whatsapp_dispatch": whatsapp_result,
    }


@router.post("/express/{budget_id}/finalize")
def finalize_express_sale_endpoint(
    budget_id: UUID,
    req: schemas.ExpressFinalizeRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header obrigatório")
    
    res = express_service.finalize_express_sale(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=company_id,
        budget_id=budget_id,
        req=req,
        current_user=current_user
    )

    is_win = req.status in (schemas.BudgetStatusEnum.GANHO, schemas.BudgetStatusEnum.EM_CADASTRO_CLIENTE)
    if is_win:
        notif_res = _dispatch_onboarding_notifications(
            db=db,
            budget_id=budget_id,
            tenant_id=current_user.tenant_id,
            current_user=current_user,
            background_tasks=background_tasks,
            frontend_origin=req.frontend_origin,
        )
        res.update(notif_res)

    action_key = "opportunity.won" if is_win else "opportunity.lost"
    _emit_opportunity_event(
        db=db,
        budget_id=str(budget_id),
        action_key=action_key,
        user=current_user,
        background_tasks=background_tasks,
    )

    return res


@router.post("/express/{budget_id}/resend-onboarding")
def resend_express_onboarding_endpoint(
    budget_id: UUID,
    payload: Dict[str, Any],
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    from src.modules.sales_budgets.models import SalesBudget
    budget = db.query(SalesBudget).filter(
        SalesBudget.id == budget_id,
        SalesBudget.tenant_id == current_user.tenant_id
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Venda Express não encontrada.")

    onboarding_service.create_or_refresh_onboarding_link(
        db=db,
        budget=budget,
        recipient_whatsapp=payload.get("recipient_whatsapp"),
        recipient_email=payload.get("recipient_email"),
        frontend_origin=payload.get("frontend_origin"),
    )
    db.commit()

    notif_res = _dispatch_onboarding_notifications(
        db=db,
        budget_id=budget_id,
        tenant_id=current_user.tenant_id,
        current_user=current_user,
        background_tasks=background_tasks,
        frontend_origin=payload.get("frontend_origin"),
    )
    return {
        "success": True,
        "message": "Link da Ficha Cadastral reenviado!",
        **notif_res,
    }


@router.get("/express/onboarding-reviews")
def list_express_onboarding_reviews_endpoint(
    request: Request,
    check_bounces: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: Optional[str] = Depends(get_active_company),
):
    if check_bounces:
        try:
            from src.modules.messaging.bounce_checker import poll_imap_bounces_once
            poll_imap_bounces_once()
        except Exception:
            pass
    return onboarding_service.list_onboarding_reviews(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=company_id,
        current_user=current_user,
        frontend_origin=request.headers.get("origin"),
    )


@router.post("/express/{budget_id}/approve-onboarding")
def approve_express_onboarding_endpoint(
    budget_id: UUID,
    payload: Optional[Dict[str, Any]] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: Optional[str] = Depends(get_active_company)
):
    observacao = payload.get("observacao") if isinstance(payload, dict) else None
    return onboarding_service.approve_onboarding_ficha(
        db=db,
        tenant_id=current_user.tenant_id,
        budget_id=budget_id,
        current_user=current_user,
        observacao=observacao,
    )


@router.post("/express/{budget_id}/reject-onboarding")
def reject_express_onboarding_endpoint(
    budget_id: UUID,
    payload: Dict[str, Any],
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: Optional[str] = Depends(get_active_company),
):
    motivo = (payload or {}).get("motivo") or ""
    frontend_origin = (payload or {}).get("frontend_origin") or request.headers.get("origin")
    return onboarding_service.reject_onboarding_ficha(
        db=db,
        tenant_id=current_user.tenant_id,
        budget_id=budget_id,
        current_user=current_user,
        motivo=str(motivo),
        background_tasks=background_tasks,
        frontend_origin=frontend_origin,
    )


@router.get("/express/{budget_id}/erp-precheck")
def express_erp_precheck_endpoint(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    from src.modules.sales_budgets.models import SalesBudget
    from src.modules.integrations.inside.service import InsideIntegrationService
    budget = db.query(SalesBudget).filter(
        SalesBudget.id == budget_id, SalesBudget.tenant_id == current_user.tenant_id
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Venda Express não encontrada.")
    return InsideIntegrationService.precheck_sales_budget(db=db, company_id=budget.company_id, budget_id=budget.id)


@router.post("/express/{budget_id}/erp-precheck/fix")
def express_erp_precheck_fix_endpoint(
    budget_id: UUID,
    payload: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    from src.modules.sales_budgets.models import SalesBudget
    from src.modules.integrations.inside.service import InsideIntegrationService
    budget = db.query(SalesBudget).filter(
        SalesBudget.id == budget_id, SalesBudget.tenant_id == current_user.tenant_id
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Venda Express não encontrada.")

    def _to_int(v):
        try:
            return int(v) if v not in (None, "") else None
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Código inválido: informe apenas números.")

    return InsideIntegrationService.fix_sales_budget_registration(
        db=db,
        company_id=budget.company_id,
        budget_id=budget.id,
        vendedor_codigo_service=_to_int(payload.get("vendedor_codigo_service")),
        forma_pagamento_codigo_service=_to_int(payload.get("forma_pagamento_codigo_service")),
    )


@router.post("/express/{budget_id}/erp-reset-partial")
def express_erp_reset_partial_endpoint(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    from src.modules.sales_budgets.models import SalesBudget
    from src.modules.integrations.inside.service import InsideIntegrationService
    budget = db.query(SalesBudget).filter(
        SalesBudget.id == budget_id, SalesBudget.tenant_id == current_user.tenant_id
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Venda Express não encontrada.")
    return InsideIntegrationService.reset_partial_sync(db=db, company_id=budget.company_id, budget_id=budget.id)


@router.post("/express/{budget_id}/erp-retry-items")
def express_erp_retry_items_endpoint(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    from src.modules.sales_budgets.models import SalesBudget, SalesBudgetHistory
    from src.modules.integrations.inside.service import InsideIntegrationService
    from datetime import datetime, timezone
    budget = db.query(SalesBudget).filter(
        SalesBudget.id == budget_id, SalesBudget.tenant_id == current_user.tenant_id
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Venda Express não encontrada.")
    old_status = budget.status
    uid = UUID(str(current_user.id)) if str(current_user.id).count("-") == 4 else None
    res = InsideIntegrationService.retry_partial_sync_items(
        db=db, company_id=budget.company_id, budget_id=budget.id, user_id=uid
    )
    hist = SalesBudgetHistory(
        sales_budget_id=budget.id,
        tenant_id=current_user.tenant_id,
        versao=budget.versao or 1,
        status_anterior=old_status,
        status_novo="ENVIADO_ERP",
        usuario_id=str(current_user.id),
        descricao=f"Itens vinculados com sucesso ao Orçamento Inside CodInterno #{res['inside_orcamento_id']} por {current_user.name}.",
        data_movimentacao=datetime.now(timezone.utc),
    )
    db.add(hist)
    db.commit()
    return res


@router.post("/express/{budget_id}/send-to-erp")
def send_express_sale_to_erp_endpoint(
    budget_id: UUID,
    payload: Optional[dict] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header obrigatório")
    dia_venc = None
    if isinstance(payload, dict) and payload.get("dia_vencimento") is not None:
        try:
            dia_venc = int(payload.get("dia_vencimento"))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Dia de vencimento inválido.")
    return onboarding_service.send_express_sale_to_erp(
        db=db,
        tenant_id=current_user.tenant_id,
        company_id=company_id,
        budget_id=budget_id,
        current_user=current_user,
        dia_vencimento=dia_venc,
    )


@router.get("/express/{budget_id}/onboarding-status")
def get_express_onboarding_status_endpoint(
    budget_id: UUID,
    check_bounces: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from src.modules.sales_budgets.models import SalesBudget, CustomerOnboardingLink

    budget = db.query(SalesBudget).filter(
        SalesBudget.id == budget_id,
        SalesBudget.tenant_id == current_user.tenant_id,
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Venda Express não encontrada.")

    if check_bounces:
        try:
            from src.modules.messaging.bounce_checker import poll_imap_bounces_once
            poll_imap_bounces_once()
        except Exception:
            pass

    from src.modules.sales_budgets import proposal_dispatch_service
    link = (
        db.query(CustomerOnboardingLink)
        .filter(CustomerOnboardingLink.sales_budget_id == budget.id)
        .order_by(CustomerOnboardingLink.created_at.desc())
        .first()
    )
    return {
        "budget_status": budget.status,
        "onboarding_link": onboarding_service.serialize_onboarding_link(link, db=db) if link else None,
        "proposal_delivery": proposal_dispatch_service.serialize_proposal_delivery(db, budget.id),
    }


_PIXEL_GIF_BYTES = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!"
    b"\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)


@router.get("/public/email-open/{log_id}.gif")
def track_public_email_open_pixel(
    log_id: str,
    request: Request,
    db: Session = Depends(get_db),
):
    from fastapi import Response as _Resp
    try:
        _enforce_public_rate_limit(request, "email_pixel", max_calls=120, window_seconds=60)
        from src.modules.messaging.models import EmailLog
        elog = db.query(EmailLog).filter(EmailLog.id == str(log_id)).first()
        if elog:
            now_dt = datetime.now(timezone.utc)
            sent_ref = elog.sent_at or elog.created_at
            if sent_ref and sent_ref.tzinfo is None:
                sent_ref = sent_ref.replace(tzinfo=timezone.utc)
            # Ignora varreduras automáticas instantâneas (< 3s após o disparo SMTP)
            if not sent_ref or (now_dt - sent_ref).total_seconds() >= 3.0:
                if not getattr(elog, "first_opened_at", None):
                    elog.first_opened_at = now_dt
                elog.last_opened_at = now_dt
                elog.open_count = int(getattr(elog, "open_count", 0) or 0) + 1
                db.add(elog)
                db.commit()
    except Exception:
        db.rollback()
    return _Resp(
        content=_PIXEL_GIF_BYTES,
        media_type="image/gif",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


# ─── Public Endpoints: Ficha de Cadastro de Cliente (/ficha-cadastral/:token) ───

import time as _time
from collections import defaultdict as _defaultdict
from fastapi import Response
from fastapi.responses import FileResponse

_PUBLIC_RATE_BUCKETS: dict[str, list[float]] = _defaultdict(list)


def _extract_client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    xrip = request.headers.get("x-real-ip")
    if xrip:
        return xrip.strip()
    return request.client.host if request.client else "unknown"


def _enforce_public_rate_limit(request: Request, action: str, max_calls: int, window_seconds: int) -> None:
    ip = _extract_client_ip(request)
    key = f"{action}:{ip}"
    now_ts = _time.monotonic()
    cutoff = now_ts - window_seconds
    history = [ts for ts in _PUBLIC_RATE_BUCKETS[key] if ts > cutoff]
    if len(history) >= max_calls:
        _PUBLIC_RATE_BUCKETS[key] = history
        raise HTTPException(
            status_code=429,
            detail="Muitas requisições em sequência. Aguarde alguns instantes e tente novamente.",
        )
    history.append(now_ts)
    _PUBLIC_RATE_BUCKETS[key] = history


def _apply_public_privacy_headers(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    response.headers["X-Content-Type-Options"] = "nosniff"


@router.get("/onboarding-attachments/{link_id}/{attachment_id}")
def get_secure_onboarding_attachment_endpoint(
    link_id: UUID,
    attachment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    full_path, orig_name, media_type = onboarding_service.get_authenticated_onboarding_attachment_file(
        db=db,
        current_user=current_user,
        link_id=link_id,
        attachment_id=attachment_id,
    )
    return FileResponse(
        path=full_path,
        media_type=media_type,
        filename=orig_name,
        content_disposition_type="inline",
        headers={
            "Cache-Control": "private, no-store, max-age=0",
            "Referrer-Policy": "no-referrer",
            "X-Robots-Tag": "noindex, nofollow, noarchive",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/express/{budget_id}/onboarding-attachments")
async def upload_analyst_onboarding_attachment_endpoint(
    budget_id: UUID,
    doc_label: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await onboarding_service.upload_analyst_onboarding_attachment(
        db=db,
        tenant_id=current_user.tenant_id,
        budget_id=budget_id,
        current_user=current_user,
        doc_label=doc_label,
        file=file,
    )


@router.get("/public/ficha-cadastral/{token}")
def get_public_ficha_cadastral_endpoint(
    token: str,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    _enforce_public_rate_limit(request, "ficha_get", max_calls=45, window_seconds=60)
    _apply_public_privacy_headers(response)
    return onboarding_service.get_public_onboarding_data(
        db,
        token,
        user_agent=request.headers.get("user-agent"),
    )


@router.get("/public/ficha-cadastral/{token}/cnpj/{cnpj}")
async def lookup_public_ficha_cnpj_endpoint(
    token: str,
    cnpj: str,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    _enforce_public_rate_limit(request, "ficha_cnpj", max_calls=20, window_seconds=60)
    _apply_public_privacy_headers(response)
    return await onboarding_service.lookup_public_cnpj_by_token(db, token, cnpj)


@router.post("/public/ficha-cadastral/{token}/upload")
async def upload_public_ficha_attachment_endpoint(
    token: str,
    request: Request,
    response: Response,
    doc_key: str = Form(...),
    doc_label: str = Form(""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    _enforce_public_rate_limit(request, "ficha_upload", max_calls=25, window_seconds=600)
    _apply_public_privacy_headers(response)
    return await onboarding_service.upload_public_onboarding_attachment(
        db=db,
        token=token,
        doc_key=doc_key,
        doc_label=doc_label,
        file=file,
    )


@router.post("/public/ficha-cadastral/{token}/submit")
def submit_public_ficha_cadastral_endpoint(
    token: str,
    payload: Dict[str, Any],
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    _enforce_public_rate_limit(request, "ficha_submit", max_calls=12, window_seconds=600)
    _apply_public_privacy_headers(response)
    client_ip = _extract_client_ip(request)
    user_agent = request.headers.get("user-agent")
    frontend_origin = request.headers.get("origin")
    return onboarding_service.submit_public_onboarding(
        db=db,
        token=token,
        payload=payload,
        client_ip=client_ip,
        user_agent=user_agent,
        background_tasks=background_tasks,
        frontend_origin=frontend_origin,
    )


@router.get("/{budget_id}/history-diffs")
def get_budget_history_diffs(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    """
    Returns audit timeline history with structured diffs per kit/header change.
    """
    from src.modules.sales_budgets.models import SalesBudgetHistory
    history_entries = db.query(SalesBudgetHistory).filter(
        SalesBudgetHistory.sales_budget_id == budget_id,
        SalesBudgetHistory.tenant_id == current_user.tenant_id
    ).order_by(SalesBudgetHistory.data_movimentacao.desc()).all()

    result = []
    for h in history_entries:
        user_name = h.usuario.name if h.usuario else "Sistema"
        result.append({
            "id": h.id,
            "sales_budget_id": h.sales_budget_id,
            "versao": h.versao,
            "status_anterior": h.status_anterior,
            "status_novo": h.status_novo,
            "usuario_id": h.usuario_id,
            "usuario_nome": user_name,
            "cargo_usuario": h.cargo_usuario,
            "descricao": h.descricao,
            "diff_changes": h.diff_changes,
            "data_movimentacao": h.data_movimentacao
        })
    return result


@router.post("")
def create_budget(
    data: SalesBudgetCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header obrigatório")
    budget = service.create_budget(
        db, current_user.tenant_id, company_id, data
    )
    
    # Trigger messaging hook
    _emit_opportunity_event(
        db=db,
        budget_id=str(budget.id),
        action_key="opportunity.created",
        user=current_user,
        background_tasks=background_tasks,
    )

    return _budget_to_dict(budget, db)


@router.get("/check-approver")
def check_approver(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: Optional[str] = Depends(get_active_company)
):
    if not company_id:
        return {"is_approver": False, "cargo": None}
    is_app, cargo = service.check_is_approver(db, current_user.id, current_user.tenant_id, company_id)
    return {"is_approver": is_app, "cargo": cargo}


@router.get("/aprovacoes-pendentes")
def list_aprovacoes_pendentes(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company)
):
    if not company_id:
        raise HTTPException(status_code=400, detail="X-Company-Id header obrigatório")
    # Check if is approver
    is_app, cargo = service.check_is_approver(db, current_user.id, current_user.tenant_id, company_id)
    if not is_app:
         raise HTTPException(status_code=403, detail="Acesso negado: apenas aprovadores podem listar aprovações pendentes.")
         
    # Query budgets with status ENVIADO_APROVACAO in this company/tenant
    from src.modules.sales_budgets.models import SalesBudget
    budgets = db.query(SalesBudget).filter(
        SalesBudget.tenant_id == current_user.tenant_id,
        SalesBudget.company_id == company_id,
        SalesBudget.status == "ENVIADO_APROVACAO"
    ).order_by(SalesBudget.updated_at.desc()).all()
    
    result = []
    for b in budgets:
        # Get last history entry for justification
        last_hist = sorted(b.history, key=lambda x: x.data_movimentacao, reverse=True)
        justificativa = last_hist[0].descricao if last_hist else ""
        result.append({
            "id": b.id,
            "numero_orcamento": b.numero_orcamento,
            "titulo": b.titulo,
            "status": b.status,
            "valor_total": float(b.valor_total or 0),
            "vendedor_nome": b.vendedor.name if b.vendedor else "Não atribuído",
            "justificativa": justificativa,
            "data_envio": b.updated_at.isoformat()
        })
    return result


@router.get("/{budget_id}")
def get_budget(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    budget = service.get_budget(db, current_user.tenant_id, str(budget_id), user_id=current_user.id)
    if not budget:
        raise HTTPException(status_code=404, detail="Orçamento não encontrado")
    return _budget_to_dict(budget, db)


@router.put("/{budget_id}")
def update_budget(
    budget_id: UUID,
    data: SalesBudgetUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        budget = service.update_budget(db, current_user.tenant_id, str(budget_id), data, user_id=current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    if not budget:
        raise HTTPException(status_code=404, detail="Orçamento não encontrado")
    return _budget_to_dict(budget, db)


@router.patch("/{budget_id}/header")
def update_header(
    budget_id: UUID,
    data: SalesBudgetHeaderUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        budget = service.update_header(db, current_user.tenant_id, str(budget_id), data, user_id=current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    if not budget:
        raise HTTPException(status_code=404, detail="Orçamento não encontrado")
    return _budget_to_dict(budget, db)


@router.patch("/{budget_id}/status")
def update_status(
    budget_id: UUID,
    data: SalesBudgetStatusUpdate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    budget = service.get_budget(db, current_user.tenant_id, str(budget_id), user_id=current_user.id)
    if not budget:
        raise HTTPException(status_code=404, detail="Orçamento não encontrado")
    budget = service.update_status(db, current_user.tenant_id, str(budget_id), data.status.value)
    
    _emit_opportunity_event(
        db=db,
        budget_id=str(budget.id),
        action_key="opportunity.status_changed",
        user=current_user,
        background_tasks=background_tasks,
    )
    
    return {"status": budget.status}


@router.post("/{budget_id}/duplicate")
def duplicate_budget(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        budget = service.duplicate_budget(db, current_user.tenant_id, str(budget_id), user_id=current_user.id)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    if not budget:
        raise HTTPException(status_code=404, detail="Orçamento não encontrado")
    return _budget_to_dict(budget, db)


@router.delete("/{budget_id}")
def delete_budget(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        success = service.delete_budget(db, current_user.tenant_id, str(budget_id), user_id=current_user.id)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    if not success:
        raise HTTPException(status_code=404, detail="Orçamento não encontrado")
    return {"message": "Orçamento excluído com sucesso"}


def _budget_to_dict(budget, db: Session = None) -> dict:
    """Serialize budget to response dict."""
    from fastapi.encoders import jsonable_encoder
    
    kit_service = None
    if db:
        try:
            from src.modules.opportunity_kits.service import OpportunityKitService
            kit_service = OpportunityKitService(db)
        except Exception as e:
            print(f"Failed to import/instantiate OpportunityKitService in _budget_to_dict: {e}")

    items = []
    for i in budget.items:
        cost_comp = None
        if db and i.product_id:
            try:
                cost_comp = service.calculate_product_cost_composition(
                    db, str(i.product_id), budget.tenant_id, "REVENDA", sales_budget_id=str(budget.id)
                )
            except Exception:
                pass
                
        kit_data = None
        if kit_service and i.opportunity_kit_id:
            try:
                from src.modules.opportunity_kits.schemas import OpportunityKitResponse
                kit_obj = kit_service.get_kit(
                    str(i.opportunity_kit_id),
                    budget.tenant_id,
                    budget.company_id,
                    sales_budget_id=str(budget.id)
                )
                if kit_obj:
                    if hasattr(OpportunityKitResponse, "model_validate"):
                        kit_data = jsonable_encoder(OpportunityKitResponse.model_validate(kit_obj))
                    elif hasattr(OpportunityKitResponse, "from_attributes"):
                        kit_data = jsonable_encoder(OpportunityKitResponse.from_attributes(kit_obj))
                    else:
                        kit_data = jsonable_encoder(OpportunityKitResponse.from_orm(kit_obj))
            except Exception as e:
                print(f"Error serializing kit in _budget_to_dict items loop: {e}")

        items.append({
            "id": i.id,
            "product_id": i.product_id,
            "opportunity_kit_id": i.opportunity_kit_id,
            "product_nome": i.product_nome,
            "product_codigo": i.product_codigo,
            "tipo_item": i.tipo_item,
            "descricao_servico": i.descricao_servico,
            "usa_parametros_padrao": i.usa_parametros_padrao,
            "custo_unit_base": float(i.custo_unit_base or 0),
            "markup": float(i.markup or 1),
            "venda_unit": float(i.venda_unit or 0),
            "perc_frete_venda": float(i.perc_frete_venda or 0),
            "frete_venda_unit": float(i.frete_venda_unit or 0),
            "perc_pis": float(i.perc_pis or 0), "pis_unit": float(i.pis_unit or 0),
            "perc_cofins": float(i.perc_cofins or 0), "cofins_unit": float(i.cofins_unit or 0),
            "perc_csll": float(i.perc_csll or 0), "csll_unit": float(i.csll_unit or 0),
            "perc_irpj": float(i.perc_irpj or 0), "irpj_unit": float(i.irpj_unit or 0),
            "perc_icms": float(i.perc_icms or 0), "icms_unit": float(i.icms_unit or 0),
            "tem_st": i.tem_st,
            "perc_iss": float(i.perc_iss or 0), "iss_unit": float(i.iss_unit or 0),
            "perc_despesa_adm": float(i.perc_despesa_adm or 0), "despesa_adm_unit": float(i.despesa_adm_unit or 0),
            "perc_comissao": float(i.perc_comissao or 0), "comissao_unit": float(i.comissao_unit or 0),
            "lucro_unit": float(i.lucro_unit or 0),
            "margem_unit": float(i.margem_unit or 0),
            "quantidade": float(i.quantidade or 1),
            "total_venda": float(i.total_venda or 0),
            "cost_composition": cost_comp,
            "opportunity_kit": kit_data,
        })

    rental_items = []
    for ri in budget.rental_items:
        cost_comp = None
        if db and ri.product_id:
            try:
                cost_comp = service.calculate_product_cost_composition(
                    db, str(ri.product_id), budget.tenant_id, "USO_CONSUMO", sales_budget_id=str(budget.id)
                )
            except Exception:
                pass
                
        kit_data = None
        if kit_service and ri.opportunity_kit_id:
            try:
                from src.modules.opportunity_kits.schemas import OpportunityKitResponse
                kit_obj = kit_service.get_kit(
                    str(ri.opportunity_kit_id),
                    budget.tenant_id,
                    budget.company_id,
                    sales_budget_id=str(budget.id)
                )
                if kit_obj:
                    if hasattr(OpportunityKitResponse, "model_validate"):
                        kit_data = jsonable_encoder(OpportunityKitResponse.model_validate(kit_obj))
                    elif hasattr(OpportunityKitResponse, "from_attributes"):
                        kit_data = jsonable_encoder(OpportunityKitResponse.from_attributes(kit_obj))
                    else:
                        kit_data = jsonable_encoder(OpportunityKitResponse.from_orm(kit_obj))
            except Exception as e:
                print(f"Error serializing kit in _budget_to_dict rental_items loop: {e}")

        rental_items.append({
            "id": ri.id,
            "product_id": ri.product_id,
            "opportunity_kit_id": ri.opportunity_kit_id,
            "product_nome": ri.product_nome,
            "product_codigo": ri.product_codigo,
            "custo_op_mensal_kit": float(ri.custo_op_mensal_kit) if ri.custo_op_mensal_kit is not None else None,
            "is_kit_instalacao": ri.is_kit_instalacao,
            "tipo_contrato_kit": ri.tipo_contrato_kit,
            "kit_taxa_juros_mensal": float(ri.kit_taxa_juros_mensal) if ri.kit_taxa_juros_mensal is not None else None,
            "kit_custo_produtos": float(ri.kit_custo_produtos) if ri.kit_custo_produtos is not None else None,
            "kit_custo_servicos": float(ri.kit_custo_servicos) if ri.kit_custo_servicos is not None else None,
            "kit_pis": float(ri.kit_pis) if ri.kit_pis is not None else None,
            "kit_cofins": float(ri.kit_cofins) if ri.kit_cofins is not None else None,
            "kit_csll": float(ri.kit_csll) if ri.kit_csll is not None else None,
            "kit_irpj": float(ri.kit_irpj) if ri.kit_irpj is not None else None,
            "kit_iss": float(ri.kit_iss) if ri.kit_iss is not None else None,
            "kit_vlt_manut": float(ri.kit_vlt_manut) if ri.kit_vlt_manut is not None else None,
            "kit_valor_mensal": float(ri.kit_valor_mensal) if ri.kit_valor_mensal is not None else None,
            "kit_valor_impostos": float(ri.kit_valor_impostos) if ri.kit_valor_impostos is not None else None,
            "kit_receita_liquida": float(ri.kit_receita_liquida) if ri.kit_receita_liquida is not None else None,
            "kit_lucro_mensal": float(ri.kit_lucro_mensal) if ri.kit_lucro_mensal is not None else None,
            "kit_margem": float(ri.kit_margem) if ri.kit_margem is not None else None,
            "quantidade": float(ri.quantidade or 1),
            "custo_aquisicao_unit": float(ri.custo_aquisicao_unit or 0),
            "ipi_unit": float(ri.ipi_unit or 0),
            "frete_unit": float(ri.frete_unit or 0),
            "icms_st_unit": float(ri.icms_st_unit or 0),
            "difal_unit": float(ri.difal_unit or 0),
            "custo_total_aquisicao": float(ri.custo_total_aquisicao or 0),
            "prazo_contrato": ri.prazo_contrato,
            "usa_taxa_manut_padrao": ri.usa_taxa_manut_padrao,
            "taxa_manutencao_anual_item": float(ri.taxa_manutencao_anual_item) if ri.taxa_manutencao_anual_item is not None else None,
            "perc_instalacao_item": float(ri.perc_instalacao_item) if ri.perc_instalacao_item is not None else None,
            "valor_instalacao_item": float(ri.valor_instalacao_item) if ri.valor_instalacao_item is not None else None,
            "kit_parcela_locacao": float(ri.kit_parcela_locacao) if ri.kit_parcela_locacao is not None else None,
            "kit_faturamento_separado": ri.kit_faturamento_separado if hasattr(ri, 'kit_faturamento_separado') else False,
            "kit_perc_comissao": float(ri.kit_perc_comissao) if getattr(ri, 'kit_perc_comissao', None) is not None else None,
            "kit_despesas_adm": float(ri.kit_despesas_adm) if getattr(ri, 'kit_despesas_adm', None) is not None else None,
            "kit_perc_despesas_adm": float(ri.kit_perc_despesas_adm) if getattr(ri, 'kit_perc_despesas_adm', None) is not None else None,
            "kit_imposto_instalacao": float(ri.kit_imposto_instalacao) if getattr(ri, 'kit_imposto_instalacao', None) is not None else None,
            "kit_comissao": float(ri.kit_comissao) if getattr(ri, 'kit_comissao', None) is not None else None,
            "kit_vlr_instal_calc": float(ri.kit_vlr_instal_calc) if getattr(ri, 'kit_vlr_instal_calc', None) is not None else None,
            "kit_venda_unit_monitoramento": float(ri.kit_venda_unit_monitoramento) if getattr(ri, 'kit_venda_unit_monitoramento', None) is not None else None,
            "kit_custo_monitoramento_unit": float(ri.kit_custo_monitoramento_unit) if getattr(ri, 'kit_custo_monitoramento_unit', None) is not None else None,
            "kit_investimento_total": float(ri.kit_investimento_total) if getattr(ri, 'kit_investimento_total', None) is not None else None,
            "custo_manut_mensal": float(ri.custo_manut_mensal or 0),
            "custo_total_mensal": float(ri.custo_total_mensal or 0),
            "fator_margem": float(ri.fator_margem or 1),
            "valor_venda_equipamento": float(ri.valor_venda_equipamento or 0),
            "parcela_locacao": float(ri.parcela_locacao or 0),
            "manutencao_locacao": float(ri.manutencao_locacao or 0),
            "valor_mensal": float(ri.valor_mensal or 0),
            "perc_impostos_total": float(ri.perc_impostos_total or 0),
            "impostos_mensal": float(ri.impostos_mensal or 0),
            "receita_liquida_mensal": float(ri.receita_liquida_mensal or 0),
            "perc_comissao": float(ri.perc_comissao or 0),
            "comissao_mensal": float(ri.comissao_mensal or 0),
            "dsr_mensal": float(ri.dsr_mensal or 0),
            "fgts_mensal": float(ri.fgts_mensal or 0),
            "inss_mensal": float(ri.inss_mensal or 0),
            "demais_incidencias_mensal": float(ri.demais_incidencias_mensal or 0),
            "despesa_operacional_mensal": float(ri.despesa_operacional_mensal or 0),
            "lucro_mensal": float(ri.lucro_mensal or 0),
            "margem": float(ri.margem or 0),
            "kit_comissionamento_detalhado": ri.kit_comissionamento_detalhado if hasattr(ri, 'kit_comissionamento_detalhado') else None,
            "cost_composition": cost_comp,
            "opportunity_kit": kit_data,
        })

    planning = []
    if db:
        from src.modules.payment_methods.models import PlanejamentoFinanceiro
        planning_rows = db.query(PlanejamentoFinanceiro).filter(
            PlanejamentoFinanceiro.origem_id == budget.id,
            PlanejamentoFinanceiro.origem_tipo == 'SALES_BUDGET'
        ).order_by(PlanejamentoFinanceiro.data_prevista.asc(), PlanejamentoFinanceiro.numero_parcela.asc()).all()
        for p in planning_rows:
            planning.append({
                "id": str(p.id),
                "numero_parcela": p.numero_parcela,
                "descricao": p.descricao,
                "data_prevista": p.data_prevista.isoformat() if p.data_prevista else None,
                "valor_previsto": float(p.valor_previsto),
                "tipo_movimento": p.tipo_movimento,
                "status": p.status
            })

    stock_validation = None
    if db:
        try:
            stock_validation = service.validate_opportunity_stock_and_quotes(db, budget)
        except Exception as e:
            print(f"Error computing stock_validation in _budget_to_dict: {e}")

    from src.modules.opportunity_kits.models import OpportunityKit
    linked_kit_ids = {
        str(x.get("opportunity_kit_id"))
        for x in (items + rental_items)
        if x.get("opportunity_kit_id")
    }
    unlinked_express_kits = [
        {
            "opportunity_kit_id": str(k.id),
            "nome_kit": k.nome_kit,
            "tipo_contrato": k.tipo_contrato,
            "quantidade": int(k.quantidade_kits or 1),
        }
        for k in db.query(OpportunityKit).filter(
            OpportunityKit.sales_budget_id == budget.id,
            OpportunityKit.ativo == True,
        ).all()
        if str(k.id) not in linked_kit_ids
    ]

    return {
        "id": budget.id,
        "stock_validation": stock_validation,
        "tenant_id": budget.tenant_id,
        "company_id": budget.company_id,
        "customer_id": budget.customer_id,
        "cliente_nome_avulso": getattr(budget, "cliente_nome_avulso", None),
        "customer_nome": (budget.customer.nome_fantasia or budget.customer.razao_social) if budget.customer else getattr(budget, "cliente_nome_avulso", None),
        "customer_state_sigla": budget.customer.state.sigla if budget.customer and budget.customer.state else None,
        "company_state_sigla": budget.company.state.sigla if budget.company and budget.company.state else None,
        "customer": {
            "id": str(budget.customer.id),
            "razao_social": budget.customer.razao_social,
            "nome_fantasia": budget.customer.nome_fantasia,
            "cnpj_cpf": getattr(budget.customer, "cnpj_cpf", None) or getattr(budget.customer, "cnpj", None),
            "email": getattr(budget.customer, "email", None),
            "telefone": getattr(budget.customer, "telefone", None),
            "ficha_cadastral_data": getattr(budget.customer, "ficha_cadastral_data", None),
        } if budget.customer else None,
        "onboarding_link": onboarding_service.serialize_onboarding_link(
            sorted(
                budget.onboarding_links,
                key=lambda lnk: lnk.created_at or datetime.min.replace(tzinfo=timezone.utc),
                reverse=True,
            )[0],
            db=db,
        ) if getattr(budget, "onboarding_links", None) else None,
        "proposal_delivery": (
            __import__("src.modules.sales_budgets.proposal_dispatch_service", fromlist=["serialize_proposal_delivery"])
            .serialize_proposal_delivery(db, budget.id)
        ) if db is not None else None,
        "wars_lab_info": (
            lambda lnk: {
                "id_externo": lnk.id_externo,
                "projeto_nome": lnk.projeto_nome,
                "segmento": lnk.segmento,
                "sistema": lnk.sistema,
                "tipo": lnk.tipo,
                "last_versao": lnk.last_versao,
                "wars_lab_status": lnk.wars_lab_status,
                "descontos_aplicados": lnk.descontos_aplicados,
                "last_returned_at": lnk.last_returned_at.isoformat() if lnk.last_returned_at else None,
            } if lnk else None
        )(
            db.query(
                __import__("src.modules.integrations.wars_lab.models", fromlist=["WarsLabOpportunity"]).WarsLabOpportunity
            ).filter_by(sales_budget_id=budget.id).first()
        ) if db is not None else None,
        "vendedor_id": str(budget.vendedor_id) if budget.vendedor_id else None,
        "vendedor_user_id": (
            str(budget.vendedor.user_id)
            if getattr(budget, "vendedor", None) and getattr(budget.vendedor, "user_id", None)
            else (str(budget.vendedor_id) if budget.vendedor_id else None)
        ),
        "sales_team_id": str(budget.sales_team_id) if budget.sales_team_id else None,
        "sales_team_nome": budget.sales_team.nome if budget.sales_team else None,
        "forma_pagamento_id": str(budget.forma_pagamento_id) if budget.forma_pagamento_id else None,
        "commercial_policy_id": str(budget.commercial_policy_id) if budget.commercial_policy_id else None,
        "data_vencimento_inicial": budget.data_vencimento_inicial.isoformat() if budget.data_vencimento_inicial else None,
        "forma_pagamento_snapshot": budget.forma_pagamento_snapshot,
        "financial_planning": planning,
        "numero_orcamento": budget.numero_orcamento,
        "titulo": budget.titulo,
        "observacoes": budget.observacoes,
        "data_orcamento": budget.data_orcamento,
        "status": budget.status,
        "markup_padrao": float(budget.markup_padrao or 0),
        "perc_despesa_adm": float(budget.perc_despesa_adm or 0),
        "perc_comissao": float(budget.perc_comissao or 0),
        "perc_frete_venda": float(budget.perc_frete_venda or 0),
        "perc_pis": float(budget.perc_pis or 0),
        "perc_cofins": float(budget.perc_cofins or 0),
        "perc_csll": float(budget.perc_csll or 0),
        "perc_irpj": float(budget.perc_irpj or 0),
        "perc_iss": float(budget.perc_iss or 0),
        "perc_icms_interno": float(budget.perc_icms_interno or 0),
        "perc_icms_externo": float(budget.perc_icms_externo or 0),
        "venda_markup_produtos": float(budget.venda_markup_produtos or 1),
        "venda_markup_servicos": float(budget.venda_markup_servicos or 1),
        "venda_markup_instalacao": float(budget.venda_markup_instalacao or 1),
        "venda_markup_manutencao": float(budget.venda_markup_manutencao or 1),
        "venda_havera_manutencao": bool(budget.venda_havera_manutencao),
        "venda_qtd_meses_manutencao": int(budget.venda_qtd_meses_manutencao or 0),
        "tipo_receita_rental": budget.tipo_receita_rental,
        "prazo_contrato_meses": budget.prazo_contrato_meses,
        "prazo_instalacao_meses": budget.prazo_instalacao_meses,
        "taxa_juros_mensal": float(budget.taxa_juros_mensal or 0),
        "taxa_manutencao_anual": float(budget.taxa_manutencao_anual or 0),
        "fator_margem_padrao": float(budget.fator_margem_padrao or 0),
        "fator_manutencao_padrao": float(budget.fator_manutencao_padrao or 0),
        "perc_instalacao_padrao": float(budget.perc_instalacao_padrao or 0),
        "perc_comissao_rental": float(budget.perc_comissao_rental or 0),
        "perc_pis_rental": float(budget.perc_pis_rental or 0),
        "perc_cofins_rental": float(budget.perc_cofins_rental or 0),
        "perc_csll_rental": float(budget.perc_csll_rental or 0),
        "perc_irpj_rental": float(budget.perc_irpj_rental or 0),
        "perc_iss_rental": float(budget.perc_iss_rental or 0),
        "perc_comissao_diretoria": float(budget.perc_comissao_diretoria or 0),
        "tipo_comissionamento": budget.tipo_comissionamento,
        "perc_dsr": float(budget.perc_dsr or 0),
        "perc_fgts": float(budget.perc_fgts or 0),
        "perc_inss": float(budget.perc_inss or 0),
        "perc_demais_incidencias": float(budget.perc_demais_incidencias or 0),
        "perc_despesa_operacional": float(budget.perc_despesa_operacional or 0),
        "responsavel_ids": [r.user_id for r in budget.responsaveis],
        "proposal_custom_groupings": budget.proposal_custom_groupings or [],
        "items": items,
        "rental_items": rental_items,
        "unlinked_express_kits": unlinked_express_kits,
        "versao": budget.versao,
        "valor_total": float(budget.valor_total or 0),
        "usar_produtos_gerais": bool(getattr(budget, "usar_produtos_gerais", False)),
        "history": [{
            "id": str(h.id),
            "sales_budget_id": str(h.sales_budget_id),
            "tenant_id": h.tenant_id,
            "versao": h.versao,
            "status_anterior": h.status_anterior,
            "status_novo": h.status_novo,
            "usuario_id": h.usuario_id,
            "cargo_usuario": h.cargo_usuario,
            "descricao": h.descricao,
            "data_movimentacao": h.data_movimentacao.isoformat() if h.data_movimentacao else None
        } for h in budget.history],
        "approvals": [{
            "id": str(ap.id),
            "sales_budget_id": str(ap.sales_budget_id),
            "tenant_id": ap.tenant_id,
            "usuario_aprovador_id": ap.usuario_aprovador_id,
            "usuario_aprovador_nome": ap.usuario_aprovador.name if getattr(ap, "usuario_aprovador", None) else None,
            "usuario_aprovador": {
                "id": ap.usuario_aprovador.id,
                "name": ap.usuario_aprovador.name,
            } if getattr(ap, "usuario_aprovador", None) else None,
            "cargo_aprovador": ap.cargo_aprovador,
            "data_aprovacao": ap.data_aprovacao.isoformat() if ap.data_aprovacao else None,
            "observacao": ap.observacao
        } for ap in budget.approvals],
        "created_at": budget.created_at,
        "updated_at": budget.updated_at,
    }


from pydantic import BaseModel
from typing import List


class StockValidationPreviewItem(BaseModel):
    id: Optional[str] = None
    product_id: Optional[UUID] = None
    opportunity_kit_id: Optional[UUID] = None
    quantidade: float = 1.0
    tipo_item: Optional[str] = "MERCADORIA"
    product_nome: Optional[str] = None


class StockValidationPreviewRequest(BaseModel):
    sales_team_id: Optional[UUID] = None
    items: List[StockValidationPreviewItem] = []
    rental_items: List[StockValidationPreviewItem] = []


@router.post("/validate-stock-preview")
def validate_stock_preview(
    payload: StockValidationPreviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    company_id: str = Depends(get_active_company),
):
    """
    Valida em tempo real os itens e kits lançados na tela de oportunidade
    (mesmo antes de salvar) quanto ao Saldo ERP (Stelmat - Novos) e Orçamento de Compra válido.
    """
    class _DummyItem:
        def __init__(self, it: StockValidationPreviewItem, idx: int):
            self.id = it.id or f"preview-{idx}"
            self.product_id = it.product_id
            self.opportunity_kit_id = it.opportunity_kit_id
            self.quantidade = it.quantidade
            self.tipo_item = it.tipo_item or "MERCADORIA"
            self.product_nome = it.product_nome

    class _DummyBudget:
        def __init__(self):
            self.tenant_id = current_user.tenant_id
            self.company_id = company_id
            self.sales_team_id = payload.sales_team_id
            self.items = [_DummyItem(i, idx) for idx, i in enumerate(payload.items)]
            self.rental_items = [_DummyItem(i, idx) for idx, i in enumerate(payload.rental_items)]

    return service.validate_opportunity_stock_and_quotes(db, _DummyBudget())


@router.post("/{budget_id}/enviar-aprovacao")
def enviar_para_aprovacao(
    budget_id: UUID,
    data: WorkflowTransitionSchema,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        budget = service.enviar_para_aprovacao(db, current_user.tenant_id, str(budget_id), current_user.id, data.justificativa)
        _emit_opportunity_event(db, str(budget.id), "opportunity.status_changed", current_user, background_tasks)
        return _budget_to_dict(budget, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.post("/{budget_id}/aprovar")
def aprovar_oportunidade(
    budget_id: UUID,
    data: WorkflowTransitionSchema,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        budget = service.aprovar_oportunidade(db, current_user.tenant_id, str(budget_id), current_user.id, data.justificativa)
        _emit_opportunity_event(db, str(budget.id), "opportunity.status_changed", current_user, background_tasks)
        _emit_opportunity_event(db, str(budget.id), "proposal.approved", current_user, background_tasks)
        return _budget_to_dict(budget, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.post("/{budget_id}/retornar")
def retornar_ao_vendedor(
    budget_id: UUID,
    data: WorkflowTransitionSchema,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        budget = service.retornar_ao_vendedor(db, current_user.tenant_id, str(budget_id), current_user.id, data.justificativa)
        _emit_opportunity_event(db, str(budget.id), "opportunity.status_changed", current_user, background_tasks)
        _emit_opportunity_event(db, str(budget.id), "proposal.rejected", current_user, background_tasks)
        return _budget_to_dict(budget, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.post("/{budget_id}/cancelar")
def cancelar_oportunidade(
    budget_id: UUID,
    data: WorkflowTransitionSchema,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        budget = service.cancelar_oportunidade(db, current_user.tenant_id, str(budget_id), current_user.id, data.justificativa)
        _emit_opportunity_event(db, str(budget.id), "opportunity.status_changed", current_user, background_tasks)
        return _budget_to_dict(budget, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.post("/{budget_id}/ganhar")
def ganhar_oportunidade(
    budget_id: UUID,
    data: WorkflowTransitionSchema,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        budget = service.ganhar_oportunidade(db, current_user.tenant_id, str(budget_id), current_user.id, data.justificativa)
        _emit_opportunity_event(db, str(budget.id), "opportunity.status_changed", current_user, background_tasks)
        return _budget_to_dict(budget, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.post("/{budget_id}/perder")
def perder_oportunidade(
    budget_id: UUID,
    data: WorkflowTransitionSchema,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        budget = service.perder_oportunidade(db, current_user.tenant_id, str(budget_id), current_user.id, data.justificativa)
        _emit_opportunity_event(db, str(budget.id), "opportunity.status_changed", current_user, background_tasks)
        return _budget_to_dict(budget, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.post("/{budget_id}/reabrir")
def reabrir_oportunidade(
    budget_id: UUID,
    data: WorkflowTransitionSchema,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        budget = service.reabrir_oportunidade(db, current_user.tenant_id, str(budget_id), current_user.id, data.justificativa)
        _emit_opportunity_event(db, str(budget.id), "opportunity.status_changed", current_user, background_tasks)
        return _budget_to_dict(budget, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.get("/{opportunity_id}/reports/fechamento-fornecedores")
def download_fechamento_fornecedores_report(
    opportunity_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    from src.modules.sales_budgets.reports import OpportunitiesReportService
    return OpportunitiesReportService.generate_fechamento_fornecedores_pdf(db, opportunity_id, current_user)


@router.get("/{opportunity_id}/reports/venda-approval")
def download_venda_approval_report(
    opportunity_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    from src.modules.sales_budgets.reports import OpportunitiesReportService
    return OpportunitiesReportService.generate_venda_approval_pdf(db, opportunity_id, current_user)


@router.get("/{opportunity_id}/reports/locacao-approval")
def download_locacao_approval_report(
    opportunity_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    from src.modules.sales_budgets.reports import OpportunitiesReportService
    return OpportunitiesReportService.generate_locacao_approval_pdf(db, opportunity_id, current_user)


def _enforce_express_drv_access(opportunity: Any, current_user: User) -> None:
    """Na Venda Express, o DRV está disponível exclusivamente para as roles DIRETORIA e ADMIN."""
    team = getattr(opportunity, "sales_team", None)
    if not (team and getattr(team, "permite_venda_express", False)):
        return
    allowed = False
    for ur in (getattr(current_user, "roles", None) or []):
        r_val = getattr(ur, "role", ur)
        r_str = (r_val.value if hasattr(r_val, "value") else str(r_val)).upper()
        if r_str in ("ADMIN", "ADMINISTRADOR", "DIRETORIA"):
            allowed = True
            break
    if not allowed:
        raise HTTPException(
            status_code=403,
            detail="Acesso restrito: o DRV da Venda Express está disponível apenas para os perfis Diretoria e Administrador.",
        )


@router.get("/{opportunity_id}/drv")
def get_opportunity_dre(
    opportunity_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        opportunity = service.get_budget(db, current_user.tenant_id, str(opportunity_id), user_id=current_user.id)
        if not opportunity:
            raise HTTPException(status_code=404, detail="Oportunidade não encontrada")
        _enforce_express_drv_access(opportunity, current_user)
        return service.get_opportunity_dre(db, current_user.tenant_id, opportunity_id, opportunity.company_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{opportunity_id}/reports/drv")
def download_opportunity_dre_report(
    opportunity_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        opportunity = service.get_budget(db, current_user.tenant_id, str(opportunity_id), user_id=current_user.id)
        if not opportunity:
            raise HTTPException(status_code=404, detail="Oportunidade não encontrada")
        _enforce_express_drv_access(opportunity, current_user)
        from src.modules.sales_budgets.reports import OpportunitiesReportService
        return OpportunitiesReportService.generate_dre_pdf(db, opportunity_id, current_user)
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Erro ao gerar relatório DRV: {str(e)}")


@router.get("/{budget_id}/historico")
def get_historico(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    budget = service.get_budget(db, current_user.tenant_id, str(budget_id), user_id=current_user.id)
    if not budget:
        raise HTTPException(status_code=404, detail="Orçamento não encontrado")
    return [{
        "id": str(h.id),
        "sales_budget_id": str(h.sales_budget_id),
        "tenant_id": h.tenant_id,
        "versao": h.versao,
        "status_anterior": h.status_anterior,
        "status_novo": h.status_novo,
        "usuario_id": h.usuario_id,
        "cargo_usuario": h.cargo_usuario,
        "descricao": h.descricao,
        "data_movimentacao": h.data_movimentacao.isoformat() if h.data_movimentacao else None
    } for h in budget.history]


def _emit_opportunity_event(
    db: Session,
    budget_id: str,
    action_key: str,
    user: User,
    background_tasks: BackgroundTasks,
):
    try:
        from src.modules.messaging.hooks import emit_messaging_event
        from src.modules.sales_budgets.models import SalesBudget

        budget = db.query(SalesBudget).filter(SalesBudget.id == budget_id).first()
        if not budget:
            return

        cliente_nome = (budget.customer.razao_social if budget.customer else None) or getattr(budget, "cliente_nome_avulso", None) or ""
        vendedor_nome = budget.vendedor.name if budget.vendedor else ""
        
        responsavel_nome = ""
        if budget.responsaveis:
            first_resp = budget.responsaveis[0]
            if first_resp.user:
                responsavel_nome = first_resp.user.name
        if not responsavel_nome:
            responsavel_nome = user.name

        context = {
            "numero": budget.numero_orcamento or str(budget.id),
            "vendedor": vendedor_nome or user.name,
            "responsavel": responsavel_nome,
            "cliente": cliente_nome,
            "valor_total": f"R$ {budget.valor_total:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
            "status": budget.status,
        }

        # Mapping for opportunity actions
        emit_messaging_event(
            action_key=action_key,
            context=context,
            source_module="oportunidades",
            user=user,
            db=db,
            background_tasks=background_tasks,
            source_entity_id=str(budget.id),
        )
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"[Messaging] Error emitting budget event: {e}")

