from sqlalchemy.orm import Session
from sqlalchemy import or_
from uuid import UUID
from datetime import datetime
from copy import deepcopy
from typing import Any, List, Optional

from fastapi import HTTPException

from .models import PurchaseBudget, PurchaseBudgetItem, PurchaseBudgetNegotiation, PurchaseBudgetNegotiationItem
from .schemas import (
    PurchaseBudgetCreate, 
    PurchaseBudgetNegotiationCreate, 
    FreightTypeEnum
)
from src.modules.products.models import Product, ProductSupplier
import io
import openpyxl

class PurchaseBudgetService:
    @staticmethod
    def _apply_search_filter(query, q: Optional[str]):
        if not q or not q.strip():
            return query
        from src.core.search import unaccent_ilike
        from src.modules.suppliers.models import Supplier
        search_term = q.strip()
        query = query.outerjoin(Supplier, PurchaseBudget.supplier_id == Supplier.id)
        return query.filter(
            unaccent_ilike(PurchaseBudget.numero_orcamento, search_term) |
            unaccent_ilike(PurchaseBudget.vendedor_nome, search_term) |
            unaccent_ilike(Supplier.nome_fantasia, search_term) |
            unaccent_ilike(Supplier.razao_social, search_term)
        )

    @staticmethod
    def _apply_sales_budget_filter(db: Session, query, sales_budget_id: UUID):
        from sqlalchemy import union_all
        from src.modules.sales_budgets.models import (
            SalesBudgetPurchaseBudget,
            SalesBudgetItem,
            RentalBudgetItem,
        )
        from src.modules.opportunity_kits.models import OpportunityKitItem
        from src.modules.products.models import Product

        direct_pb_q = db.query(SalesBudgetPurchaseBudget.purchase_budget_id).filter(
            SalesBudgetPurchaseBudget.sales_budget_id == sales_budget_id
        )

        sbi_prods = db.query(SalesBudgetItem.product_id.label("pid")).filter(
            SalesBudgetItem.budget_id == sales_budget_id,
            SalesBudgetItem.product_id.isnot(None),
        )
        rbi_prods = db.query(RentalBudgetItem.product_id.label("pid")).filter(
            RentalBudgetItem.budget_id == sales_budget_id,
            RentalBudgetItem.product_id.isnot(None),
        )
        kit_ids_q = db.query(SalesBudgetItem.opportunity_kit_id.label("kid")).filter(
            SalesBudgetItem.budget_id == sales_budget_id,
            SalesBudgetItem.opportunity_kit_id.isnot(None),
        ).union(
            db.query(RentalBudgetItem.opportunity_kit_id.label("kid")).filter(
                RentalBudgetItem.budget_id == sales_budget_id,
                RentalBudgetItem.opportunity_kit_id.isnot(None),
            )
        )
        kit_prods = db.query(OpportunityKitItem.product_id.label("pid")).filter(
            OpportunityKitItem.kit_id.in_(kit_ids_q),
            OpportunityKitItem.product_id.isnot(None),
        )
        all_prod_ids_q = sbi_prods.union(rbi_prods, kit_prods)

        ref_rev_q = db.query(Product.orcamento_referencia_revenda_id.label("pbid")).filter(
            Product.id.in_(all_prod_ids_q),
            Product.orcamento_referencia_revenda_id.isnot(None),
        )
        ref_uso_q = db.query(Product.orcamento_referencia_uso_consumo_id.label("pbid")).filter(
            Product.id.in_(all_prod_ids_q),
            Product.orcamento_referencia_uso_consumo_id.isnot(None),
        )

        return query.filter(
            or_(
                PurchaseBudget.sales_budget_id == sales_budget_id,
                PurchaseBudget.id.in_(direct_pb_q),
                PurchaseBudget.id.in_(ref_rev_q),
                PurchaseBudget.id.in_(ref_uso_q),
            )
        )

    @staticmethod
    def get_budgets(db: Session, tenant_id: str, skip: int = 0, limit: int = 100, supplier_id: Optional[str] = None, sales_budget_id: Optional[UUID] = None, company_id: Optional[str] = None, licitacao_id: Optional[UUID] = None, q: Optional[str] = None):
        # returns budgets with nested supplier and items
        query = db.query(PurchaseBudget).filter(PurchaseBudget.tenant_id == tenant_id)
        if company_id:
            query = query.filter(PurchaseBudget.company_id == company_id)
        if supplier_id:
            query = query.filter(PurchaseBudget.supplier_id == supplier_id)
        if sales_budget_id:
            query = PurchaseBudgetService._apply_sales_budget_filter(db, query, sales_budget_id)
        if licitacao_id:
            query = query.filter(PurchaseBudget.licitacao_id == licitacao_id)
        query = PurchaseBudgetService._apply_search_filter(query, q)
        return query.order_by(PurchaseBudget.created_at.desc()).offset(skip).limit(limit).all()

    @staticmethod
    def get_budgets_count(db: Session, tenant_id: str, supplier_id: Optional[str] = None, sales_budget_id: Optional[UUID] = None, company_id: Optional[str] = None, licitacao_id: Optional[UUID] = None, q: Optional[str] = None):
        query = db.query(PurchaseBudget).filter(PurchaseBudget.tenant_id == tenant_id)
        if company_id:
            query = query.filter(PurchaseBudget.company_id == company_id)
        if supplier_id:
            query = query.filter(PurchaseBudget.supplier_id == supplier_id)
        if sales_budget_id:
            query = PurchaseBudgetService._apply_sales_budget_filter(db, query, sales_budget_id)
        if licitacao_id:
            query = query.filter(PurchaseBudget.licitacao_id == licitacao_id)
        query = PurchaseBudgetService._apply_search_filter(query, q)
        return query.count()

    @staticmethod
    def get_budget_by_id(db: Session, tenant_id: str, budget_id: UUID, company_id: Optional[str] = None) -> PurchaseBudget:
        query = db.query(PurchaseBudget).filter(PurchaseBudget.id == budget_id, PurchaseBudget.tenant_id == tenant_id)
        if company_id:
            query = query.filter(PurchaseBudget.company_id == company_id)
        budget = query.first()
        if not budget:
            raise HTTPException(status_code=404, detail="Budget not found")
        return budget

    @staticmethod
    def sync_product_reference_prices(db: Session, product_id: str, tenant_id: str, sales_budget_id: Optional[UUID] = None, licitacao_id: Optional[UUID] = None):
        """
        Recalculates product reference prices by looking up the latest REVENDA budget
        and the latest ATIVO_IMOBILIZADO_USO_CONSUMO budget.
        
        Rules:
        - REVENDA budget: updates VLR_REVENDA (cost + st) and derives VLR_USO_CONSUMO (cost + difal).
        - USO_CONSUMO budget: updates ONLY VLR_USO_CONSUMO natively.
        - If USO_CONSUMO is newer than REVENDA, USO_CONSUMO overrides VLR_USO_CONSUMO. VLR_REVENDA is kept from the older REVENDA.
        """
        from src.modules.products.service import ProductService
        from src.modules.ncm.services.ncm_service import NcmService
        
        product = db.query(Product).filter(Product.id == product_id).first()
        if not product:
            return

        now = datetime.now()
        prod_service = ProductService(db)
        ncm_service = NcmService(db)

        # 1. Fetch all budget items for this product in descending order of budget date
        query = db.query(PurchaseBudgetItem).join(PurchaseBudget).filter(
            PurchaseBudgetItem.product_id == product_id,
            PurchaseBudget.tenant_id == tenant_id
        )
        if sales_budget_id:
            from src.modules.sales_budgets.models import SalesBudgetPurchaseBudget
            query = query.filter(
                or_(
                    PurchaseBudget.sales_budget_id == sales_budget_id,
                    PurchaseBudget.id.in_(
                        db.query(SalesBudgetPurchaseBudget.purchase_budget_id).filter(
                            SalesBudgetPurchaseBudget.sales_budget_id == sales_budget_id
                        )
                    )
                )
            )
        elif licitacao_id:
            query = query.filter(PurchaseBudget.licitacao_id == licitacao_id)
        # If sales_budget_id is None, we do not filter by sales_budget_id,
        # which means both global and opportunity-linked purchase budgets are considered.

            
        items_desc = query.order_by(PurchaseBudget.data_orcamento.desc(), PurchaseBudget.created_at.desc()).all()

        latest_revenda = None
        latest_uso_consumo = None

        for item in items_desc:
            budget = item.budget
            if not budget: continue
            
            if budget.tipo_orcamento == "REVENDA" and not latest_revenda:
                latest_revenda = item
            elif budget.tipo_orcamento == "ATIVO_IMOBILIZADO_USO_CONSUMO" and not latest_uso_consumo:
                latest_uso_consumo = item
                
            if latest_revenda and latest_uso_consumo:
                break

        def _calculate_costs(item: PurchaseBudgetItem, is_revenda: bool):
            budget = item.budget
            ALIQ_INTERNA_DESTINO = 0.17 
            FATOR_BIT = 0.4117
            DESCONTO_CREDITO_OUTORGADO = 0.12
            ALIQUOTA_INTERESTADUAL_PADRAO = 0.12

            final_valor_unitario = float(item.valor_unitario)
            if budget.negotiations:
                latest_neg = sorted(budget.negotiations, key=lambda x: x.data_negociacao, reverse=True)[0]
                for n_item in latest_neg.items:
                    if n_item.budget_item_id == item.id and float(item.quantidade) > 0:
                        final_valor_unitario = float(n_item.valor_final) / float(item.quantidade)

            frete_unit = float(item.frete_valor) / float(item.quantidade) if float(item.quantidade) > 0 else 0
            ipi_unit = float(item.ipi_valor) / float(item.quantidade) if float(item.quantidade) > 0 else 0

            # --- DETERMINE COMPONENT FLAGS ---
            st_flag = False
            mva_percent = 0.0
            bit_flag = False
            
            if product.ncm_codigo:
                mva_data = prod_service.get_product_mva(budget.tenant_id, product.ncm_codigo, str(budget.company_id), "REVENDA")
                if mva_data:
                    st_flag = True
                    mva_percent = float(mva_data.get("mva_percent", 0))
                
                benefits = ncm_service.get_linked_benefits(product.ncm_codigo)
                benefits = [b for b in benefits if str(b.tenant_id) == str(budget.tenant_id)]
                if any("BIT" in (b.nome or "").upper() for b in benefits):
                    bit_flag = True

            # --- DETERMINE INTERSTATE OPERATION ---
            from src.modules.companies.models import Company
            from src.modules.catalog.models import State
            company = db.query(Company).filter(Company.id == str(budget.company_id)).first()
            uf_destino = "MT"
            if company and company.state_id:
                state = db.query(State).filter(State.id == company.state_id).first()
                if state:
                    uf_destino = state.sigla.upper()
            uf_origem = budget.supplier.uf.upper() if (budget.supplier and budget.supplier.uf) else "SP"
            op_interestadual = (uf_origem != uf_destino)

            icms_from_budget = float(item.icms_percent)
            icms_entrada_effective = icms_from_budget if icms_from_budget <= 4 else 7

            # --- CALCULATE ST (only for interstate operations and products) ---
            calc_icms_st_final = 0.0
            if st_flag and op_interestadual and product.tipo == 'EQUIPAMENTO':
                cred = icms_entrada_effective / 100.0
                base_com_mva = (final_valor_unitario + ipi_unit) * (1 + (mva_percent / 100.0))
                
                if bit_flag:
                    icms_st_saida = base_com_mva * FATOR_BIT * ALIQ_INTERNA_DESTINO
                    icms_credito = final_valor_unitario * FATOR_BIT * cred
                    calc_icms_st_final = max(0.0, icms_st_saida - icms_credito)
                else:
                    icms_st_bruto = base_com_mva * ALIQ_INTERNA_DESTINO - final_valor_unitario * cred
                    icms_st_protegido = max(0.0, icms_st_bruto)
                    calc_icms_st_final = max(0.0, icms_st_protegido * (1 - DESCONTO_CREDITO_OUTORGADO))

            # --- CALCULATE DIFAL (only for products) ---
            c_valor_difal = 0.0
            
            if op_interestadual and product.tipo == 'EQUIPAMENTO':
                # Use the actual budget item ICMS instead of the hardcoded 12%
                aliquota_origem = float(item.icms_percent) / 100.0 if item.icms_percent else 0.12
                
                base_com_ipi_e_frete = final_valor_unitario + ipi_unit + frete_unit
                c_icms_origem = base_com_ipi_e_frete * aliquota_origem
                base_sem_icms = base_com_ipi_e_frete - c_icms_origem
                divisor = 1 - ALIQ_INTERNA_DESTINO
                
                if divisor > 0:
                    c_base_calculo_difal = base_sem_icms / divisor
                    c_icms_destino = c_base_calculo_difal * ALIQ_INTERNA_DESTINO
                    c_valor_difal_base = c_icms_destino - c_icms_origem
                    
                    if not is_revenda:
                        c_valor_difal = c_valor_difal_base
                    else:
                        diff_difal_st = c_valor_difal_base - calc_icms_st_final
                        if diff_difal_st > 0:
                            c_valor_difal = calc_icms_st_final + diff_difal_st
                        else:
                            c_valor_difal = c_valor_difal_base

            return {
                "custo_revenda": final_valor_unitario + ipi_unit + frete_unit + calc_icms_st_final,
                "custo_uso_consumo": final_valor_unitario + ipi_unit + frete_unit + c_valor_difal,
                "valor_difal": c_valor_difal,
                "budget_id": budget.id,
                "date": budget.data_orcamento or budget.created_at
            }

        # Clear existing
        product.vlr_referencia_revenda = None
        product.orcamento_referencia_revenda_id = None
        
        product.vlr_referencia_uso_consumo = None
        product.vlr_referencia_difal = None
        product.orcamento_referencia_uso_consumo_id = None
        product.origem_valor_uso_consumo = None

        revenda_res = None
        uso_res = None

        if latest_revenda:
            revenda_res = _calculate_costs(latest_revenda, True)
            product.vlr_referencia_revenda = revenda_res["custo_revenda"]
            product.orcamento_referencia_revenda_id = revenda_res["budget_id"]
            product.data_atualizacao_revenda = now
            
            # Sub-derive uso_consumo
            product.vlr_referencia_uso_consumo = revenda_res["custo_uso_consumo"]
            product.vlr_referencia_difal = revenda_res["valor_difal"]
            product.origem_valor_uso_consumo = "DERIVADO_REVENDA"
            product.orcamento_referencia_uso_consumo_id = revenda_res["budget_id"]
            product.data_atualizacao_uso_consumo = now

        if latest_uso_consumo:
            uso_res = _calculate_costs(latest_uso_consumo, False)
            
            # Overwrite uso/consumo if the native ATIVO budget is NEWER than the derived REVENDA
            # Or if there is no revenda budget at all
            if not revenda_res or (uso_res["date"] >= revenda_res["date"]):
                product.vlr_referencia_uso_consumo = uso_res["custo_uso_consumo"]
                product.vlr_referencia_difal = uso_res["valor_difal"]
                product.origem_valor_uso_consumo = "ORCAMENTO_USO_CONSUMO"
                product.orcamento_referencia_uso_consumo_id = uso_res["budget_id"]
                product.data_atualizacao_uso_consumo = now

    @staticmethod
    def _update_product_reference_prices(db: Session, budget: PurchaseBudget):
        """
        Wrapper to find all unique products in a budget and run the full resync.
        """
        product_ids = {item.product_id for item in budget.items}
        for pid in product_ids:
            PurchaseBudgetService.sync_product_reference_prices(
                db, 
                str(pid), 
                budget.tenant_id, 
                sales_budget_id=budget.sales_budget_id,
                licitacao_id=budget.licitacao_id
            )

    @staticmethod
    def calculate_item_totals(frete_tipo: str, frete_percent_cabecalho: float, ipi_calculado: bool, item: dict):
        # item is a dict with incoming data
        valor_unitario = float(item.get("valor_unitario", 0))
        quantidade = float(item.get("quantidade", 1))
        
        # Freight logic
        if frete_tipo == FreightTypeEnum.CIF:
            frete_percent = 0
        else: # FOB
            # Se item nao tiver frete percent, herda do cabecalho
            frete_percent = item.get("frete_percent")
            if frete_percent is None:
                frete_percent = frete_percent_cabecalho
            frete_percent = float(frete_percent)
        
        frete_valor = valor_unitario * (frete_percent / 100) * quantidade
        
        # IPI logic
        ipi_percent = float(item.get("ipi_percent", 0))
        ipi_valor = valor_unitario * (ipi_percent / 100) * quantidade
        
        frete_unitario = valor_unitario * (frete_percent / 100)
        ipi_unitario = valor_unitario * (ipi_percent / 100)

        if ipi_calculado:
            # IPI já calculado
            base_unitario = valor_unitario + frete_unitario
        else:
            # IPI NÃO calculado
            base_unitario = valor_unitario + frete_unitario + ipi_unitario
            
        total_item = base_unitario * quantidade

        return {
            "frete_percent": frete_percent,
            "frete_valor": frete_valor,
            "ipi_percent": ipi_percent,
            "ipi_valor": ipi_valor,
            "total_item": total_item
        }

    @staticmethod
    def _is_erp_only_restricted(
        db: Session,
        company_id: Optional[Any],
        sales_team_id: Optional[UUID] = None,
        sales_budget_id: Optional[UUID] = None,
    ) -> bool:
        """
        Regra por Equipe de Venda:
        Somente equipes configuradas com utiliza_apenas_itens_erp=True (ex.: STELSEG)
        restringem o cadastro de novos itens. Equipes sem essa flag (ex.: STELMAT)
        e orçamentos avulsos podem cadastrar novos itens normalmente.
        """
        from src.modules.companies.models import SalesTeam
        from src.modules.sales_budgets.models import SalesBudget

        resolved_team_id = sales_team_id
        if not resolved_team_id and sales_budget_id:
            sb = db.query(SalesBudget.sales_team_id).filter(SalesBudget.id == sales_budget_id).first()
            if sb:
                resolved_team_id = sb[0]

        if not resolved_team_id:
            return False

        team = db.query(SalesTeam).filter(
            SalesTeam.id == resolved_team_id,
            SalesTeam.ativo == True,
        ).first()
        return bool(team and team.utiliza_apenas_itens_erp)

    @staticmethod
    def _validate_erp_only_products(
        db: Session,
        tenant_id: str,
        company_id: UUID,
        items: list,
        sales_budget_id: Optional[UUID] = None,
        sales_team_id: Optional[UUID] = None,
    ):
        """
        Quando a equipe de venda vinculada utiliza apenas itens do ERP (utiliza_apenas_itens_erp=True),
        só é permitido lançar Orçamento de Compra a partir dos itens cadastrados no ERP e importados para o Cerberus.
        """
        from src.modules.products.models import ProductInsideStock

        if not PurchaseBudgetService._is_erp_only_restricted(
            db, company_id, sales_team_id=sales_team_id, sales_budget_id=sales_budget_id
        ):
            return

        for item_data in items:
            pid = getattr(item_data, "product_id", None) or (item_data.get("product_id") if isinstance(item_data, dict) else None)
            if not pid:
                continue
            prod = db.query(Product).filter(Product.id == pid, Product.tenant_id == tenant_id).first()
            if not prod:
                raise HTTPException(status_code=400, detail=f"Produto '{pid}' não encontrado no catálogo.")

            has_stock_link = db.query(ProductInsideStock.id).filter(
                ProductInsideStock.product_id == prod.id,
                ProductInsideStock.empresa_erp == "1"
            ).first() is not None

            is_erp_product = bool(
                has_stock_link
                or prod.codigo_service is not None
                or prod.inside_last_sync_at is not None
                or (prod.categoria or "").upper() in ("PRODUTOS ERP", "SERVIÇOS ERP")
            )
            if not is_erp_product:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"O produto '{prod.nome}' ({prod.codigo}) não pertence à base sincronizada do Inside ERP (Stelmat). "
                        f"Só é permitido lançar orçamento de compra a partir dos itens cadastrados no ERP e importados para o Cerberus."
                    )
                )

    @staticmethod
    def create_budget(db: Session, tenant_id: str, company_id: UUID, data: PurchaseBudgetCreate) -> PurchaseBudget:
        from datetime import timedelta
        PurchaseBudgetService._validate_erp_only_products(
            db, tenant_id, company_id, data.items, sales_budget_id=getattr(data, "sales_budget_id", None)
        )
        resolved_validade = data.validade
        if resolved_validade is None:
            if data.data_vencimento_inicial and (not data.data_orcamento or data.data_vencimento_inicial >= data.data_orcamento):
                resolved_validade = data.data_vencimento_inicial
            elif data.data_orcamento:
                resolved_validade = data.data_orcamento + timedelta(days=30)
        db_budget = PurchaseBudget(
            tenant_id=tenant_id,
            company_id=company_id,
            supplier_id=data.supplier_id,
            forma_pagamento_id=data.forma_pagamento_id,
            data_vencimento_inicial=data.data_vencimento_inicial,
            forma_pagamento_snapshot=data.forma_pagamento_snapshot,
            data_orcamento=data.data_orcamento,
            validade=resolved_validade,
            numero_orcamento=data.numero_orcamento,
            vendedor_nome=data.vendedor_nome,
            vendedor_telefone=data.vendedor_telefone,
            vendedor_email=data.vendedor_email,
            tipo_orcamento=data.tipo_orcamento,
            frete_tipo=data.frete_tipo,
            frete_percent=data.frete_percent,
            ipi_calculado=data.ipi_calculado,
            sales_budget_id=data.sales_budget_id,
            licitacao_id=data.licitacao_id,
            dolar_orcamento=data.dolar_orcamento,
            valor_conversao=data.valor_conversao
        )
        db.add(db_budget)
        db.flush() # To get ID
        if data.sales_budget_id:
            from src.modules.sales_budgets.models import SalesBudgetPurchaseBudget
            db.add(SalesBudgetPurchaseBudget(
                sales_budget_id=data.sales_budget_id,
                purchase_budget_id=db_budget.id
            ))
        for item_data in data.items:
            # We calculate totals just in case
            totals = PurchaseBudgetService.calculate_item_totals(db_budget.frete_tipo, float(db_budget.frete_percent), db_budget.ipi_calculado, item_data.model_dump())
            db_item = PurchaseBudgetItem(
                budget_id=db_budget.id,
                product_id=item_data.product_id,
                codigo_fornecedor=item_data.codigo_fornecedor,
                ncm=item_data.ncm,
                quantidade=item_data.quantidade,
                valor_unitario=item_data.valor_unitario,
                valor_unitario_dolar=item_data.valor_unitario_dolar,
                frete_percent=totals["frete_percent"],
                frete_valor=totals["frete_valor"],
                ipi_percent=item_data.ipi_percent,
                ipi_valor=totals["ipi_valor"],
                icms_percent=item_data.icms_percent,
                difal_unitario=item_data.difal_unitario,
                st_unitario=item_data.st_unitario,
                total_item=totals["total_item"]
            )
            db.add(db_item)
            
        from src.modules.payment_methods.service import PaymentMethodsService
        PaymentMethodsService.sync_purchase_budget_planning(db, db_budget)
            
        db.commit()
        db.refresh(db_budget)
        
        # Fire reference price rule
        PurchaseBudgetService._update_product_reference_prices(db, db_budget)
        db.commit()
        
        return db_budget

    @staticmethod
    def update_budget(db: Session, tenant_id: str, company_id: UUID, budget_id: UUID, data) -> PurchaseBudget:
        db_budget = db.query(PurchaseBudget).filter(PurchaseBudget.id == budget_id, PurchaseBudget.tenant_id == tenant_id).first()
        if not db_budget:
            raise HTTPException(status_code=404, detail="Budget not found")

        PurchaseBudgetService._validate_erp_only_products(
            db, tenant_id, db_budget.company_id, data.items,
            sales_budget_id=getattr(data, "sales_budget_id", None) or db_budget.sales_budget_id
        )
        
        old_product_ids = {item.product_id for item in db_budget.items}
        
        db_budget.supplier_id = data.supplier_id
        if db_budget.forma_pagamento_id != data.forma_pagamento_id:
            db_budget.forma_pagamento_snapshot = None
        db_budget.forma_pagamento_id = data.forma_pagamento_id
        db_budget.data_vencimento_inicial = data.data_vencimento_inicial
        db_budget.numero_orcamento = data.numero_orcamento
        db_budget.data_orcamento = data.data_orcamento
        db_budget.validade = data.validade
        db_budget.vendedor_nome = data.vendedor_nome
        db_budget.vendedor_telefone = data.vendedor_telefone
        db_budget.vendedor_email = data.vendedor_email
        db_budget.tipo_orcamento = data.tipo_orcamento
        db_budget.frete_tipo = data.frete_tipo
        db_budget.frete_percent = data.frete_percent
        db_budget.ipi_calculado = data.ipi_calculado
        db_budget.sales_budget_id = data.sales_budget_id
        if data.sales_budget_id:
            from src.modules.sales_budgets.models import SalesBudgetPurchaseBudget
            existing_link = db.query(SalesBudgetPurchaseBudget).filter(
                SalesBudgetPurchaseBudget.sales_budget_id == data.sales_budget_id,
                SalesBudgetPurchaseBudget.purchase_budget_id == db_budget.id
            ).first()
            if not existing_link:
                db.add(SalesBudgetPurchaseBudget(
                    sales_budget_id=data.sales_budget_id,
                    purchase_budget_id=db_budget.id
                ))
        db_budget.licitacao_id = data.licitacao_id
        db_budget.dolar_orcamento = data.dolar_orcamento
        db_budget.valor_conversao = data.valor_conversao
        
        # Delete old items cleanly via ORM relationship cascade (avoiding session desynchronization)
        db_budget.items.clear()
        db.flush()

        for item_data in data.items:
            totals = PurchaseBudgetService.calculate_item_totals(
                db_budget.frete_tipo, float(db_budget.frete_percent), db_budget.ipi_calculado, item_data.model_dump()
            )
            db_item = PurchaseBudgetItem(
                budget_id=db_budget.id,
                product_id=item_data.product_id,
                codigo_fornecedor=item_data.codigo_fornecedor,
                ncm=item_data.ncm,
                quantidade=item_data.quantidade,
                valor_unitario=item_data.valor_unitario,
                valor_unitario_dolar=item_data.valor_unitario_dolar,
                frete_percent=totals["frete_percent"],
                frete_valor=totals["frete_valor"],
                ipi_percent=item_data.ipi_percent,
                ipi_valor=totals["ipi_valor"],
                icms_percent=item_data.icms_percent,
                difal_unitario=item_data.difal_unitario,
                st_unitario=item_data.st_unitario,
                total_item=totals["total_item"]
            )
            db_budget.items.append(db_item)

        from src.modules.payment_methods.service import PaymentMethodsService
        PaymentMethodsService.sync_purchase_budget_planning(db, db_budget)

        db.commit()
        db.refresh(db_budget)
        
        PurchaseBudgetService._update_product_reference_prices(db, db_budget)
        for old_pid in old_product_ids:
            PurchaseBudgetService.sync_product_reference_prices(db, str(old_pid), tenant_id, sales_budget_id=db_budget.sales_budget_id)
        db.commit()
            
        return db_budget

    @staticmethod
    def add_negotiation(db: Session, tenant_id: str, budget_id: UUID, data: PurchaseBudgetNegotiationCreate) -> PurchaseBudgetNegotiation:
        # Verifica orcamento
        budget = db.query(PurchaseBudget).filter(PurchaseBudget.id == budget_id, PurchaseBudget.tenant_id == tenant_id).first()
        if not budget:
            raise HTTPException(status_code=404, detail="Budget not found")
            
        negotiation = PurchaseBudgetNegotiation(
            budget_id=budget_id,
            data_negociacao=data.data_negociacao,
            desconto_percent=data.desconto_percent
        )
        db.add(negotiation)
        db.flush()
        
        items_dict = {str(i.id): i for i in budget.items}
        
        # update the product prices and logic
        for neg_item in data.items:
            b_item = items_dict.get(str(neg_item.budget_item_id))
            if not b_item:
                continue
                
            valor_original = float(b_item.total_item)
            
            # Descobrir o valor_final
            if data.desconto_percent and data.desconto_percent > 0:
                valor_final = valor_original * (1 - (float(data.desconto_percent)/100))
            elif neg_item.desconto_percent and neg_item.desconto_percent > 0:
                valor_final = valor_original * (1 - (float(neg_item.desconto_percent)/100))
            elif neg_item.valor_final is not None:
                valor_final = float(neg_item.valor_final)
            else:
                valor_final = valor_original
                
            n_item = PurchaseBudgetNegotiationItem(
                negotiation_id=negotiation.id,
                budget_item_id=b_item.id,
                valor_original=valor_original,
                desconto_percent=neg_item.desconto_percent,
                valor_final=valor_final
            )
            db.add(n_item)
            
            # ATUALIZAÇÃO DO PRODUTO (PRD 17)
            # Sistema atualiza no produto: ultimo_preco_compra, data_ultimo_preco, fornecedor_ultimo_preco
            if budget.sales_budget_id is None:
                product = db.query(Product).filter(Product.id == b_item.product_id).first()
                if product:
                    product.ultimo_preco_compra = valor_final
                    product.data_ultimo_preco = data.data_negociacao
                    product.fornecedor_ultimo_preco_id = budget.supplier_id
                
        db.commit()
        db.refresh(negotiation)
        
        # Re-fire reference price rule after negotiation
        PurchaseBudgetService._update_product_reference_prices(db, budget)
        db.commit()
        
        return negotiation

    @staticmethod
    def parse_excel_items(db: Session, tenant_id: str, supplier_id: str, file_bytes: bytes, dolar_orcamento: bool = False, valor_conversao: Optional[float] = None, auto_create_products: bool = False, company_id: Optional[str] = None, sales_team_id: Optional[UUID] = None, sales_budget_id: Optional[UUID] = None):
        workbook = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
        sheet = workbook.active
        
        headers = {}
        for idx, cell in enumerate(sheet[1]):
            if cell.value:
                headers[str(cell.value).strip().lower()] = idx
                
        col_codigo = headers.get("codigo_fornecedor") if "codigo_fornecedor" in headers else headers.get("codigo")
        col_descricao = headers.get("descricao") if "descricao" in headers else headers.get("produto")
        col_ncm = headers.get("ncm")
        
        col_valor = headers.get("valor_unitario")
        if col_valor is None: col_valor = headers.get("valor")
        if col_valor is None: col_valor = headers.get("preco")
        
        col_qtd = headers.get("quantidade")
        if col_qtd is None: col_qtd = headers.get("qtd")
        if col_qtd is None: col_qtd = headers.get("qtd.")
        if col_qtd is None: col_qtd = headers.get("quant")
        if col_qtd is None: col_qtd = headers.get("quant.")
        
        col_frete = headers.get("frete_percent") if "frete_percent" in headers else headers.get("frete")
        col_ipi = headers.get("ipi_percent") if "ipi_percent" in headers else headers.get("ipi_percentual") if "ipi_percentual" in headers else headers.get("ipi")
        col_icms = headers.get("icms_percent") if "icms_percent" in headers else headers.get("icms_percentual") if "icms_percentual" in headers else headers.get("icms")
        col_difal = headers.get("difal_unitario") if "difal_unitario" in headers else headers.get("difal")
        col_st = headers.get("st_unitario") if "st_unitario" in headers else headers.get("st")

        col_marca = headers.get("marca")
        col_fabricante = headers.get("fabricante")
        
        col_part_number = headers.get("part_number")
        if col_part_number is None: col_part_number = headers.get("part number")
        if col_part_number is None: col_part_number = headers.get("partnumber")
        if col_part_number is None: col_part_number = headers.get("pn")
        
        if col_codigo is None or col_valor is None:
            raise HTTPException(status_code=400, detail="Planilha deve conter as colunas 'codigo' e 'valor'")
            
        encontrados = []
        nao_encontrados = []
        
        supplier_prods = db.query(ProductSupplier, Product).join(Product, ProductSupplier.product_id == Product.id).filter(
            ProductSupplier.supplier_id == supplier_id,
            Product.tenant_id == tenant_id
        ).all()
        
        map_codigo_produto = {
            sp.ProductSupplier.codigo_externo: (
                sp.Product,
                {
                    "id": str(sp.Product.id),
                    "nome": sp.Product.nome,
                    "codigo": sp.Product.codigo,
                    "ncm": sp.Product.ncm_codigo,
                    "marca": sp.Product.marca,
                    "fabricante": getattr(sp.Product, "fabricante", None),
                    "part_number": sp.Product.part_number
                }
            )
            for sp in supplier_prods
        }
        
        any_product_updated = False
        
        # Pre-validation for codigo_fornecedor and ncm
        has_codigo_error = False
        has_ncm_error = False
        seen_codigos = set()
        
        for row_raw in sheet.iter_rows(min_row=2, values_only=True):
            if not isinstance(row_raw, tuple):
                continue
            row = list(row_raw)
            
            # Skip completely empty rows
            if all(cell is None or str(cell).strip() == "" for cell in row):
                continue
                
            c_cod = int(col_codigo) if isinstance(col_codigo, int) else -1
            c_ncm = int(col_ncm) if isinstance(col_ncm, int) else -1
            
            codigo_raw = row[c_cod] if c_cod >= 0 and len(row) > c_cod else None
            if codigo_raw is None:
                has_codigo_error = True
            else:
                codigo_str = str(codigo_raw).strip()
                if codigo_str == "" or codigo_str == "0":
                    has_codigo_error = True
                else:
                    if codigo_str in seen_codigos:
                        has_codigo_error = True
                    seen_codigos.add(codigo_str)
                    
            if c_ncm >= 0 and len(row) > c_ncm:
                ncm_val = row[c_ncm]
                if ncm_val is not None:
                    if isinstance(ncm_val, (int, float)):
                        if isinstance(ncm_val, float) and ncm_val.is_integer():
                            ncm_str = str(int(ncm_val))
                        else:
                            ncm_str = str(ncm_val)
                    else:
                        ncm_str = str(ncm_val).strip()
                    
                    if ncm_str != "":
                        if "." in ncm_str or "," in ncm_str:
                            has_ncm_error = True
                        elif len(ncm_str) != 8 or not ncm_str.isdigit():
                            has_ncm_error = True
                        elif int(ncm_str) == 0:
                            has_ncm_error = True
                            
        if has_codigo_error or has_ncm_error:
            errors = []
            if has_codigo_error:
                errors.append("A coluna 'codigo_fornecedor' não pode conter valores vazios, iguais a '0', ou repetidos na planilha. Por favor, corrija e tente importar novamente.")
            if has_ncm_error:
                errors.append("A coluna 'ncm' não aceita caracteres especiais (como pontos ou vírgulas), não pode ser igual a '0' ou '00000000', e deve conter exatamente 8 dígitos numéricos (ex: 88888888). Por favor, corrija o valor e tente importar novamente.")
            raise HTTPException(status_code=400, detail="\n\n".join(errors))
            
        # Evitar loops vazios
        for row_raw in sheet.iter_rows(min_row=2, values_only=True):
            if not isinstance(row_raw, tuple):
                continue
            row = list(row_raw)
                
            c_cod = int(col_codigo) if isinstance(col_codigo, int) else -1
            c_desc = int(col_descricao) if isinstance(col_descricao, int) else -1
            c_val = int(col_valor) if isinstance(col_valor, int) else -1
            c_qtd = int(col_qtd) if isinstance(col_qtd, int) else -1
            c_ncm = int(col_ncm) if isinstance(col_ncm, int) else -1
            c_frete = int(col_frete) if isinstance(col_frete, int) else -1
            c_ipi = int(col_ipi) if isinstance(col_ipi, int) else -1
            c_icms = int(col_icms) if isinstance(col_icms, int) else -1
            c_difal = int(col_difal) if isinstance(col_difal, int) else -1
            c_st = int(col_st) if isinstance(col_st, int) else -1
            
            c_marca = int(col_marca) if isinstance(col_marca, int) else -1
            c_fabricante = int(col_fabricante) if isinstance(col_fabricante, int) else -1
            c_part_number = int(col_part_number) if isinstance(col_part_number, int) else -1
            
            codigo_raw = row[c_cod] if c_cod >= 0 and len(row) > c_cod else None
            if codigo_raw is None:
                continue
                
            codigo = str(codigo_raw).strip()
            if not codigo:
                continue
            
            descricao = row[c_desc] if c_desc >= 0 and len(row) > c_desc else None
            
            val = row[c_val] if c_val >= 0 and len(row) > c_val else 0
            qtd = row[c_qtd] if c_qtd >= 0 and len(row) > c_qtd else 1
            ncm_raw = row[c_ncm] if c_ncm >= 0 and len(row) > c_ncm else None
            frete = row[c_frete] if c_frete >= 0 and len(row) > c_frete else 0
            ipi = row[c_ipi] if c_ipi >= 0 and len(row) > c_ipi else 0
            icms = row[c_icms] if c_icms >= 0 and len(row) > c_icms else 0
            difal = row[c_difal] if c_difal >= 0 and len(row) > c_difal else 0
            st = row[c_st] if c_st >= 0 and len(row) > c_st else 0
            
            marca_raw = row[c_marca] if c_marca >= 0 and len(row) > c_marca else None
            fabricante_raw = row[c_fabricante] if c_fabricante >= 0 and len(row) > c_fabricante else None
            part_number_raw = row[c_part_number] if c_part_number >= 0 and len(row) > c_part_number else None
            
            marca = str(marca_raw).strip() if marca_raw is not None else None
            fabricante = str(fabricante_raw).strip() if fabricante_raw is not None else None
            part_number = str(part_number_raw).strip() if part_number_raw is not None else None
            
            # Convert empty string to None
            marca = marca if (marca and marca.strip() != "") else None
            fabricante = fabricante if (fabricante and fabricante.strip() != "") else None
            part_number = part_number if (part_number and part_number.strip() != "") else None
            
            try: val = float(val) if val else 0
            except: val = 0
            try: qtd = float(qtd) if qtd else 1
            except: qtd = 1
            try: frete = float(frete) if frete else 0
            except: frete = 0
            try: ipi = float(ipi) if ipi else 0
            except: ipi = 0
            try: icms = float(icms) if icms else 0
            except: icms = 0
            try: difal = float(difal) if difal else 0
            except: difal = 0
            try: st = float(st) if st else 0
            except: st = 0
            
            valor_unitario_dolar = None
            if dolar_orcamento and valor_conversao:
                valor_unitario_dolar = val
                val = val * valor_conversao

            item_data: dict = {
                "codigo_fornecedor": codigo,
                "descricao": str(descricao).strip() if descricao else "",
                "ncm": str(ncm_raw).strip() if ncm_raw else None,
                "quantidade": qtd,
                "valor_unitario": val,
                "valor_unitario_dolar": valor_unitario_dolar,
                "frete_percent": frete,
                "ipi_percent": ipi,
                "icms_percent": icms,
                "difal_unitario": difal,
                "st_unitario": st,
                "marca": marca,
                "fabricante": fabricante,
                "part_number": part_number
            }
            
            prod_info = map_codigo_produto.get(codigo)
            if prod_info:
                product_obj, prod_dict = prod_info
                updated = False
                
                if marca is not None:
                    product_obj.marca = marca
                    updated = True
                if fabricante is not None:
                    product_obj.fabricante = fabricante
                    updated = True
                if part_number is not None:
                    product_obj.part_number = part_number
                    updated = True
                
                if updated:
                    db.add(product_obj)
                    any_product_updated = True
                    prod_dict["marca"] = product_obj.marca
                    prod_dict["fabricante"] = getattr(product_obj, "fabricante", None)
                    prod_dict["part_number"] = product_obj.part_number
                
                item_data["product"] = prod_dict
                encontrados.append(item_data)
            else:
                nao_encontrados.append(item_data)
                
        if auto_create_products and nao_encontrados and company_id:
            if PurchaseBudgetService._is_erp_only_restricted(
                db, company_id, sales_team_id=sales_team_id, sales_budget_id=sales_budget_id
            ):
                raise HTTPException(
                    status_code=400,
                    detail="A criação automática de novos produtos via planilha está bloqueada porque a equipe de venda selecionada utiliza apenas itens sincronizados do Inside ERP. Vincule os itens da planilha aos produtos já importados do ERP."
                )
            created_and_linked = PurchaseBudgetService.batch_create_and_link_products(
                db=db,
                tenant_id=tenant_id,
                company_id=company_id,
                supplier_id=supplier_id,
                items=nao_encontrados
            )
            encontrados.extend(created_and_linked)
            nao_encontrados = []

        if any_product_updated:
            db.commit()
            
        return {
            "encontrados": encontrados,
            "nao_encontrados": nao_encontrados
        }

    @staticmethod
    def batch_create_and_link_products(
        db: Session,
        tenant_id: str,
        company_id: str,
        supplier_id: str,
        items: List[dict]
    ) -> List[dict]:
        import re
        from sqlalchemy import func
        from src.modules.products.models import Product, ProductSupplier
        from src.modules.companies.models import Company

        if not items:
            return []

        comp = db.query(Company).filter(Company.id == company_id, Company.tenant_id == tenant_id).first()
        if not comp:
            comp = db.query(Company).filter(Company.tenant_id == tenant_id).first()
            if not comp:
                raise HTTPException(status_code=400, detail="Empresa não encontrada para vincular os produtos.")
            company_id = str(comp.id)

        count_products = db.query(Product).filter(Product.tenant_id == tenant_id).count()
        next_num = count_products + 1
        used_skus = set()

        def get_unique_sku():
            nonlocal next_num
            while True:
                candidate = f"PRD-{next_num:04d}"
                if candidate not in used_skus:
                    existing = db.query(Product.id).filter(
                        Product.tenant_id == tenant_id,
                        Product.codigo == candidate
                    ).first()
                    if not existing:
                        used_skus.add(candidate)
                        next_num += 1
                        return candidate
                next_num += 1

        resolved_items = []

        for item in items:
            codigo_fornecedor = str(item.get("codigo_fornecedor") or "").strip()
            if not codigo_fornecedor:
                continue

            raw_nome = item.get("descricao") or item.get("nome") or codigo_fornecedor
            nome = str(raw_nome).strip()
            if len(nome) > 300:
                nome = nome[:300]
            if not nome:
                nome = f"PRODUTO {codigo_fornecedor}"

            product = db.query(Product).filter(
                Product.tenant_id == tenant_id,
                Product.company_id == company_id,
                func.lower(Product.nome) == func.lower(nome)
            ).first()

            if not product:
                ncm_raw = str(item.get("ncm") or "").strip()
                ncm_clean = re.sub(r'[^0-9]', '', ncm_raw)
                ncm_final = ncm_clean if len(ncm_clean) == 8 and int(ncm_clean) != 0 else None

                sku = get_unique_sku()
                product = Product(
                    tenant_id=tenant_id,
                    company_id=company_id,
                    codigo=sku,
                    nome=nome,
                    descricao=item.get("descricao"),
                    tipo="EQUIPAMENTO",
                    finalidade="REVENDA",
                    unidade="UN",
                    marca=item.get("marca"),
                    fabricante=item.get("fabricante"),
                    part_number=item.get("part_number"),
                    ncm_codigo=ncm_final,
                    ativo=True
                )
                db.add(product)
                db.flush()

            ps = db.query(ProductSupplier).filter(
                ProductSupplier.supplier_id == str(supplier_id),
                ProductSupplier.codigo_externo == codigo_fornecedor
            ).first()

            if not ps:
                ps = ProductSupplier(
                    supplier_id=str(supplier_id),
                    product_id=product.id,
                    codigo_externo=codigo_fornecedor,
                    unidade="UN",
                    fator_conversao="1"
                )
                db.add(ps)
            elif ps.product_id != product.id:
                product = db.query(Product).filter(Product.id == ps.product_id).first() or product

            prod_dict = {
                "id": str(product.id),
                "nome": product.nome,
                "codigo": product.codigo,
                "ncm": product.ncm_codigo,
                "marca": product.marca,
                "fabricante": getattr(product, "fabricante", None),
                "part_number": product.part_number
            }

            resolved_item = dict(item)
            resolved_item["product"] = prod_dict
            resolved_items.append(resolved_item)

        db.commit()
        return resolved_items

    @staticmethod
    def link_supplier_product(db: Session, tenant_id: str, supplier_id: str, product_id: UUID, codigo_fornecedor: str) -> ProductSupplier:
        # Prevent UniqueConstraint violation
        existing_code = db.query(ProductSupplier).filter(
            ProductSupplier.supplier_id == str(supplier_id),
            ProductSupplier.codigo_externo == codigo_fornecedor,
            ProductSupplier.product_id != product_id
        ).first()
        
        if existing_code:
            raise HTTPException(status_code=400, detail="Este código de fornecedor já está vinculado a outro produto deste fornecedor.")

        ps = db.query(ProductSupplier).filter(
            ProductSupplier.supplier_id == str(supplier_id),
            ProductSupplier.product_id == product_id
        ).first()

        if ps:
            ps.codigo_externo = codigo_fornecedor
        else:
            ps = ProductSupplier(
                supplier_id=supplier_id,
                product_id=product_id,
                codigo_externo=codigo_fornecedor,
                unidade="UN",
                fator_conversao="1"
            )
            db.add(ps)
        db.commit()
        db.refresh(ps)
        return ps

    @staticmethod
    def delete_budget(db: Session, tenant_id: str, budget_id: UUID, company_id: Optional[str] = None) -> bool:
        budget = PurchaseBudgetService.get_budget_by_id(db, tenant_id, budget_id, company_id)
        
        # 1. Check direct link to SalesBudget (Oportunidade)
        from src.modules.sales_budgets.models import SalesBudget, SalesBudgetPurchaseBudget
        linked_sb_entry = db.query(SalesBudgetPurchaseBudget).filter(
            SalesBudgetPurchaseBudget.purchase_budget_id == budget.id
        ).first()
        linked_sb_id = budget.sales_budget_id or (linked_sb_entry.sales_budget_id if linked_sb_entry else None)
        if linked_sb_id:
            sb = db.query(SalesBudget).filter(SalesBudget.id == linked_sb_id).first()
            opp_name = (sb.numero_orcamento or sb.titulo) if sb else str(linked_sb_id)
            raise HTTPException(
                status_code=400,
                detail=f"Não é possível a exclusão porque a oportunidade {opp_name} está com produtos vinculados da cotação"
            )

        # 2. Check direct link to Licitacao (Licitação)
        if budget.licitacao_id:
            from src.modules.licitacoes.models import Licitacao
            lic = db.query(Licitacao).filter(Licitacao.id == budget.licitacao_id).first()
            opp_name = (lic.numero_edital or lic.objeto) if lic else str(budget.licitacao_id)
            raise HTTPException(
                status_code=400,
                detail=f"Não é possível a exclusão porque a oportunidade {opp_name} está com produtos vinculados da cotação"
            )

        # 3. Check products linked via OpportunityKit or OpportunityKitCost
        product_ids = [item.product_id for item in budget.items if item.product_id]
        if product_ids:
            from src.modules.opportunity_kits.models import OpportunityKit, OpportunityKitItem, OpportunityKitCost
            from src.modules.sales_budgets.models import SalesBudget

            linked_item = db.query(OpportunityKitItem, SalesBudget).join(
                OpportunityKit, OpportunityKitItem.opportunity_kit_id == OpportunityKit.id
            ).join(
                SalesBudget, OpportunityKit.sales_budget_id == SalesBudget.id
            ).filter(
                OpportunityKitItem.product_id.in_(product_ids)
            ).first()
            if linked_item:
                sb = linked_item[1]
                opp_name = sb.numero_orcamento or sb.titulo or str(sb.id)
                raise HTTPException(
                    status_code=400,
                    detail=f"Não é possível a exclusão porque a oportunidade {opp_name} está com produtos vinculados da cotação"
                )

            linked_cost = db.query(OpportunityKitCost, SalesBudget).join(
                OpportunityKit, OpportunityKitCost.opportunity_kit_id == OpportunityKit.id
            ).join(
                SalesBudget, OpportunityKit.sales_budget_id == SalesBudget.id
            ).filter(
                OpportunityKitCost.product_id.in_(product_ids)
            ).first()
            if linked_cost:
                sb = linked_cost[1]
                opp_name = sb.numero_orcamento or sb.titulo or str(sb.id)
                raise HTTPException(
                    status_code=400,
                    detail=f"Não é possível a exclusão porque a oportunidade {opp_name} está com produtos vinculados da cotação"
                )

        # 4. Check SolutionAnalysis
        from src.modules.solution_analysis.models import SolutionAnalysisItem, SolutionAnalysis
        sol_analysis = db.query(SolutionAnalysis).join(
            SolutionAnalysisItem, SolutionAnalysisItem.analise_id == SolutionAnalysis.id
        ).filter(
            (SolutionAnalysisItem.budget_a_id == budget_id) |
            (SolutionAnalysisItem.budget_b_id == budget_id) |
            (SolutionAnalysisItem.budget_c_id == budget_id)
        ).first()

        if sol_analysis:
            opp_name = sol_analysis.titulo or str(sol_analysis.id)
            raise HTTPException(
                status_code=400,
                detail=f"Não é possível a exclusão porque a oportunidade {opp_name} está com produtos vinculados da cotação"
            )

        db.delete(budget)
        db.commit()
        return True

    @staticmethod
    def link_sales_budget(db: Session, tenant_id: str, company_id: UUID, budget_id: UUID, sales_budget_id: Optional[UUID]) -> PurchaseBudget:
        budget = PurchaseBudgetService.get_budget_by_id(db, tenant_id, budget_id, str(company_id))
        
        from src.modules.sales_budgets.models import SalesBudgetPurchaseBudget
        if sales_budget_id:
            # Check or add junction table entry (Many-to-Many without overwriting other proposals)
            link = db.query(SalesBudgetPurchaseBudget).filter(
                SalesBudgetPurchaseBudget.sales_budget_id == sales_budget_id,
                SalesBudgetPurchaseBudget.purchase_budget_id == budget_id
            ).first()
            if not link:
                link = SalesBudgetPurchaseBudget(
                    sales_budget_id=sales_budget_id,
                    purchase_budget_id=budget_id
                )
                db.add(link)
            
            # If primary sales_budget_id is unset, set it
            if not budget.sales_budget_id:
                budget.sales_budget_id = sales_budget_id
        else:
            # Full unlink request across all proposals
            db.query(SalesBudgetPurchaseBudget).filter(
                SalesBudgetPurchaseBudget.purchase_budget_id == budget_id
            ).delete()
            budget.sales_budget_id = None
        
        from src.modules.payment_methods.service import PaymentMethodsService
        PaymentMethodsService.sync_purchase_budget_planning(db, budget)
        
        db.commit()
        db.refresh(budget)
        
        # Sync reference prices for the newly linked budget
        if sales_budget_id:
            PurchaseBudgetService._update_product_reference_prices(db, budget)
            product_ids = {item.product_id for item in budget.items}
            for pid in product_ids:
                PurchaseBudgetService.sync_product_reference_prices(
                    db,
                    str(pid),
                    tenant_id,
                    sales_budget_id=sales_budget_id,
                    licitacao_id=budget.licitacao_id
                )
        
        db.commit()
        db.refresh(budget)
        return budget

    @staticmethod
    def unlink_sales_budget(db: Session, tenant_id: str, company_id: UUID, budget_id: UUID, sales_budget_id: UUID) -> PurchaseBudget:
        budget = PurchaseBudgetService.get_budget_by_id(db, tenant_id, budget_id, str(company_id))
        
        from src.modules.sales_budgets.models import SalesBudgetPurchaseBudget
        db.query(SalesBudgetPurchaseBudget).filter(
            SalesBudgetPurchaseBudget.sales_budget_id == sales_budget_id,
            SalesBudgetPurchaseBudget.purchase_budget_id == budget_id
        ).delete()
        
        if budget.sales_budget_id == sales_budget_id:
            # Point primary sales_budget_id to another linked sales budget if one exists
            remaining = db.query(SalesBudgetPurchaseBudget).filter(
                SalesBudgetPurchaseBudget.purchase_budget_id == budget_id
            ).first()
            budget.sales_budget_id = remaining.sales_budget_id if remaining else None
        
        db.commit()
        db.refresh(budget)
        
        # Recalculate reference prices for the unlinked sales budget
        product_ids = {item.product_id for item in budget.items}
        for pid in product_ids:
            PurchaseBudgetService.sync_product_reference_prices(
                db,
                str(pid),
                tenant_id,
                sales_budget_id=sales_budget_id,
                licitacao_id=budget.licitacao_id
            )
        
        db.commit()
        db.refresh(budget)
        return budget

