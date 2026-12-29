from uuid import UUID
from datetime import datetime, timezone
from typing import Optional, Any, List
from decimal import Decimal
from sqlalchemy.orm import Session
from fastapi import HTTPException

from src.modules.opportunity_kits.models import OpportunityKit, OpportunityKitItem, OpportunityKitCost
from src.modules.opportunity_kits.schemas import (
    OpportunityKitCreate, OpportunityKitUpdate, OpportunityKitFinancialSummary,
    OpportunityKitItemFinancialSummary
)
from src.modules.products.models import Product


class OpportunityKitService:
    def __init__(self, db: Session):
        self.db = db

    def get_product_info(
        self,
        product_id: str,
        tenant_id: str,
        considerar_st_ou_difal: str = "DIFAL",
        company_id: Optional[str] = None,
        sales_budget_id: Optional[str] = None,
        licitacao_id: Optional[str] = None,
        required_qty: Optional[float] = None,
        sales_team_id: Optional[str] = None,
    ) -> dict:
        from src.modules.sales_budgets.service import calculate_product_cost_composition

        tipo_calc = "REVENDA" if considerar_st_ou_difal == "ST" else "USO_CONSUMO"
        comp = calculate_product_cost_composition(
            self.db,
            product_id,
            tenant_id,
            tipo_calc,
            sales_company_id=company_id,
            sales_budget_id=sales_budget_id,
            licitacao_id=licitacao_id,
            required_qty=required_qty,
            sales_team_id=sales_team_id,
        )
        if not comp:
            product = self.db.query(Product).filter(
                Product.id == product_id,
                Product.tenant_id == tenant_id
            ).first()
            if not product:
                return {
                    "cost": Decimal("0.0"),
                    "tipo": "MERCADORIA",
                    "difal": Decimal("0.0"),
                    "icms_st": Decimal("0.0"),
                    "base_unitario": Decimal("0.0"),
                    "ipi": Decimal("0.0"),
                    "frete_cif": Decimal("0.0"),
                    "tem_st": False,
                    "perfil_st_ativo": True,
                    "icms_abatido_unit": Decimal("0.0"),
                    "ipi_percent": 0.0,
                    "icms_st_normal": Decimal("0.0"),
                    "cred_outorgado_percent": 0.0,
                    "cred_outorgado_valor": Decimal("0.0"),
                    "is_bit": False,
                    "is_intrastate": True,
                    "uf_origem": "",
                    "uf_destino": "",
                    "custo_unit_final": Decimal("0.0"),
                }
            # Prioridade de custo ERP somente quando houver saldo no ERP suficiente para a quantidade necessária
            from src.modules.products.service import resolve_product_stock_and_cost
            sales_team_id_to_use = sales_team_id
            if not sales_team_id_to_use and sales_budget_id:
                from src.modules.sales_budgets.models import SalesBudget
                b = self.db.query(SalesBudget.sales_team_id).filter(SalesBudget.id == sales_budget_id).first()
                if b and b[0]:
                    sales_team_id_to_use = b[0]

            pos = resolve_product_stock_and_cost(product, sales_team_id=sales_team_id_to_use, db=self.db)
            inside_cost = pos["cost"] if (pos["is_erp"] and pos["cost"] > 0) else None
            inside_saldo = float(pos.get("saldo") or 0.0)
            req_q = float(required_qty) if (required_qty is not None and float(required_qty) > 0) else 1.0

            if inside_cost and float(inside_cost) > 0 and inside_saldo > 0 and inside_saldo >= req_q:
                custo_base = inside_cost
                is_erp_item = True
            else:
                custo_base = getattr(product, "vlr_referencia_revenda", 0) if considerar_st_ou_difal == "ST" else getattr(product, "vlr_referencia_uso_consumo", 0)
                if not custo_base and inside_cost and float(inside_cost) > 0:
                    custo_base = inside_cost
                    is_erp_item = True
                else:
                    is_erp_item = False

            tipo = product.tipo or "MERCADORIA"
            difal_val = Decimal("0.0") if (tipo in ["SERVICO", "LICENCA"] or considerar_st_ou_difal != "DIFAL" or is_erp_item) else Decimal(getattr(product, "vlr_referencia_difal", 0) or 0)
            return {
                "cost": Decimal(custo_base or 0),
                "tipo": tipo,
                "base_unitario": Decimal(custo_base or 0),
                "ipi": Decimal("0.0"),
                "frete_cif": Decimal("0.0"),
                "difal": difal_val,
                "icms_st": Decimal("0.0"),
                "tem_st": False,
                "perfil_st_ativo": True,
                "icms_abatido_unit": Decimal("0.0"),
                "ipi_percent": 0.0,
                "icms_st_normal": Decimal("0.0"),
                "cred_outorgado_percent": 0.0,
                "cred_outorgado_valor": Decimal("0.0"),
                "is_bit": False,
                "is_intrastate": True,
                "uf_origem": "",
                "uf_destino": "",
                "custo_unit_final": Decimal(custo_base or 0),
            }

        product = self.db.query(Product).filter(Product.id == product_id).first()
        tipo = product.tipo if product else "MERCADORIA"

        if considerar_st_ou_difal == "ST":
            if tipo in ["SERVICO", "LICENCA"]:
                custo_base = Decimal(comp.get("base_unitario", 0))
                icms_st = Decimal("0.0")
            else:
                custo_base = Decimal(comp.get("custo_unit_final", 0))
                icms_st = Decimal(comp.get("icms_st_final", 0))
            difal_val = Decimal("0.0")
        else:
            custo_base = Decimal(comp.get("custo_unit_final", 0))
            icms_st = Decimal("0.0")
            difal_val = Decimal("0.0") if tipo in ["SERVICO", "LICENCA"] else Decimal(comp.get("difal_unitario", 0))

        return {
            "cost": custo_base,
            "tipo": tipo,
            "base_unitario": Decimal(comp.get("base_unitario", 0)),
            "ipi": Decimal(comp.get("ipi_unitario", 0)),
            "frete_cif": Decimal(comp.get("frete_cif_unitario", 0)),
            "difal": difal_val,
            "icms_st": icms_st,
            "tem_st": icms_st > 0 or bool(comp.get("has_st", False)),
            "perfil_st_ativo": comp.get("perfil_st_ativo", True),
            "icms_abatido_unit": Decimal(comp.get("icms_abatido", 0)),
            "ipi_percent": float(comp.get("ipi_percent", 0.0)),
            "icms_st_normal": Decimal(comp.get("icms_st_normal", 0.0)),
            "cred_outorgado_percent": float(comp.get("cred_outorgado_percent", 0.0)),
            "cred_outorgado_valor": Decimal(comp.get("cred_outorgado_valor", 0.0)),
            "is_bit": bool(comp.get("is_bit", False)),
            "is_intrastate": bool(comp.get("is_intrastate", True)),
            "uf_origem": comp.get("uf_origem", ""),
            "uf_destino": comp.get("uf_destino", ""),
            "custo_unit_final": Decimal(comp.get("custo_unit_final", custo_base))
        }

    def calculate_financials(
        self, 
        kit: OpportunityKit, 
        tenant_id: str, 
        override_factor: Optional[Decimal] = None,
        sales_budget_id: Optional[str] = None,
        sales_proposal_id: Optional[str] = None,
        override_policy_id: Optional[str] = None,
        sales_team_id: Optional[str] = None,
        quantity_multiplier: int = 1,
    ) -> dict:
        comissao_venda_origens = []
        from src.modules.sales_budgets.models import SalesBudget
        from src.modules.licitacoes.models import Licitacao
        
        final_budget_id = sales_budget_id or (str(kit.sales_budget_id) if kit.sales_budget_id else None)
        final_proposal_id = sales_proposal_id or (str(kit.sales_proposal_id) if kit.sales_proposal_id else None)
        
        company_id = None
        sales_budget = None
        sales_proposal = None
        
        if final_budget_id:
            sales_budget = self.db.query(SalesBudget).filter(SalesBudget.id == final_budget_id).first()
            company_id = str(sales_budget.company_id) if sales_budget else None
        elif final_proposal_id:
            from src.modules.sales_proposals.models import SalesProposal
            sales_proposal = self.db.query(SalesProposal).filter(SalesProposal.id == final_proposal_id).first()
            company_id = str(sales_proposal.company_id) if sales_proposal else None
        elif kit.licitacao_id:
            licitacao = self.db.query(Licitacao).filter(Licitacao.id == kit.licitacao_id).first()
            company_id = str(licitacao.company_id) if licitacao else None

        if not company_id and kit.company_id:
            company_id = str(kit.company_id)

        # Resolve active policy early
        policy_id = override_policy_id or kit.commercial_policy_id or (sales_budget.commercial_policy_id if sales_budget else None)
        policy = None
        if policy_id:
            from src.modules.companies.models import CommercialPolicy
            policy = self.db.query(CommercialPolicy).filter(
                CommercialPolicy.id == policy_id,
                CommercialPolicy.ativo == True
            ).first()
            
        if not policy:
            from src.modules.companies.models import CommercialPolicy
            comp_id = kit.company_id or (sales_budget.company_id if sales_budget else None)
            if comp_id:
                policies = self.db.query(CommercialPolicy).filter(
                    CommercialPolicy.company_id == comp_id,
                    CommercialPolicy.ativo == True
                ).order_by(CommercialPolicy.fator_limite.asc()).all()
                if policies:
                    factors = [
                        Decimal(str(getattr(kit, 'fator_margem_servicos_produtos', None) or 1)),
                        Decimal(str(getattr(kit, 'fator_margem_locacao', None) or 1)),
                        Decimal(str(getattr(kit, 'fator_margem_instalacao', None) or 1))
                    ]
                    for item in (getattr(kit, 'items', []) or []):
                        fm = getattr(item, 'fator_margem', None)
                        if fm is not None:
                            try:
                                factors.append(Decimal(str(fm)))
                            except Exception:
                                pass
                    current_factor = max(factors)
                    matched = None
                    for p in policies:
                        if current_factor >= Decimal(str(p.fator_limite)):
                            matched = p
                    policy = matched or policies[0]

        # Determine if we should force 12% ICMS rate (Requirement 4)
        force_12_icms = False
        if kit.tipo_contrato == "VENDA_EQUIPAMENTOS":
            from src.modules.companies.models import Company
            from src.modules.customers.models import Customer
            from src.modules.catalog.models import State

            company = None
            customer = None
            if sales_budget:
                company = self.db.query(Company).filter(Company.id == sales_budget.company_id).first()
                customer = self.db.query(Customer).filter(Customer.id == sales_budget.customer_id).first()
            elif sales_proposal:
                company = self.db.query(Company).filter(Company.id == sales_proposal.company_id).first()
                customer = self.db.query(Customer).filter(Customer.id == sales_proposal.customer_id).first()

            if company and customer:
                company_state = self.db.query(State).filter(State.id == company.state_id).first()
                customer_state = self.db.query(State).filter(State.id == customer.state_id).first()
                if company_state and customer_state and company_state.sigla != customer_state.sigla:
                    force_12_icms = True

        effective_aliq_icms = Decimal("12.0") if force_12_icms else Decimal(str(kit.aliq_icms or 0))
        
        faturamento_separado = getattr(kit, 'faturamento_servico_separado', False)
        
        # 2. Prazos do Contrato
        prazo_mensalidades = max(0, kit.prazo_contrato_meses - kit.prazo_instalacao_meses)
        if kit.prazo_instalacao_meses >= kit.prazo_contrato_meses:
            prazo_mensalidades = 0

        # 5. Custos Operacionais Mensais (Apenas valores da grid)
        custo_operacional_mensal_kit = Decimal("0.0")
        custo_instalacao_avulso = Decimal("0.0")
        
        perc_frete_venda = Decimal(str(kit.perc_frete_venda or 0)) / Decimal(100.0)
        perc_despesas_adm = Decimal(str(kit.perc_despesas_adm or 0)) / Decimal(100.0)
        
        # Resolve effective commission percentage and policy parameters
        if getattr(kit, "perc_comissao", None) is not None and Decimal(str(kit.perc_comissao or 0)) > 0:
            perc_comissao = Decimal(str(kit.perc_comissao)) / Decimal(100.0)
        elif policy and policy.comissao_percentual is not None:
            perc_comissao = Decimal(str(policy.comissao_percentual)) / Decimal(100.0)
        elif sales_budget:
            if kit.tipo_contrato == "VENDA_EQUIPAMENTOS":
                perc_comissao = Decimal(str(sales_budget.perc_comissao or 0)) / Decimal(100.0)
            else:
                perc_comissao = Decimal(str(sales_budget.perc_comissao_rental or sales_budget.perc_comissao or 0)) / Decimal(100.0)
        else:
            perc_comissao = Decimal(str(getattr(kit, "perc_comissao", 0) or 0)) / Decimal(100.0)

        # Resolve parameter overrides (prioritize explicit kit attributes over policy/sales_budget defaults)
        if getattr(kit, "perc_despesa_operacional", None) is not None and Decimal(str(kit.perc_despesa_operacional or 0)) > 0:
            perc_desp_op = Decimal(str(kit.perc_despesa_operacional))
        elif policy and policy.despesa_operacional_percentual is not None:
            perc_desp_op = Decimal(str(policy.despesa_operacional_percentual))
        elif sales_budget and getattr(sales_budget, "perc_despesa_operacional", None) is not None:
            perc_desp_op = Decimal(str(sales_budget.perc_despesa_operacional or 0))
        else:
            perc_desp_op = Decimal(str(getattr(kit, "perc_despesa_operacional", 0) or 0))

        if getattr(kit, "perc_dsr", None) is not None and Decimal(str(kit.perc_dsr or 0)) > 0:
            perc_dsr = Decimal(str(kit.perc_dsr))
        elif policy and policy.dsr_percentual is not None:
            perc_dsr = Decimal(str(policy.dsr_percentual))
        elif sales_budget and getattr(sales_budget, "perc_dsr", None) is not None:
            perc_dsr = Decimal(str(sales_budget.perc_dsr or 0))
        else:
            perc_dsr = Decimal(str(getattr(kit, "perc_dsr", 0) or 0))

        if getattr(kit, "perc_fgts", None) is not None and Decimal(str(kit.perc_fgts or 0)) > 0:
            perc_fgts = Decimal(str(kit.perc_fgts))
        elif policy and policy.fgts_percentual is not None:
            perc_fgts = Decimal(str(policy.fgts_percentual))
        elif sales_budget and getattr(sales_budget, "perc_fgts", None) is not None:
            perc_fgts = Decimal(str(sales_budget.perc_fgts or 0))
        else:
            perc_fgts = Decimal(str(getattr(kit, "perc_fgts", 0) or 0))

        if getattr(kit, "perc_inss", None) is not None and Decimal(str(kit.perc_inss or 0)) > 0:
            perc_inss = Decimal(str(kit.perc_inss))
        elif policy and policy.inss_percentual is not None:
            perc_inss = Decimal(str(policy.inss_percentual))
        elif sales_budget and getattr(sales_budget, "perc_inss", None) is not None:
            perc_inss = Decimal(str(sales_budget.perc_inss or 0))
        else:
            perc_inss = Decimal(str(getattr(kit, "perc_inss", 0) or 0))

        if getattr(kit, "perc_demais_incidencias", None) is not None and Decimal(str(kit.perc_demais_incidencias or 0)) > 0:
            perc_demais = Decimal(str(kit.perc_demais_incidencias))
        elif policy and policy.demais_incidencias_percentual is not None:
            perc_demais = Decimal(str(policy.demais_incidencias_percentual))
        elif sales_budget and getattr(sales_budget, "perc_demais_incidencias", None) is not None:
            perc_demais = Decimal(str(sales_budget.perc_demais_incidencias or 0))
        else:
            perc_demais = Decimal(str(getattr(kit, "perc_demais_incidencias", 0) or 0))

        if getattr(kit, "tipo_comissionamento", None):
            tipo_com = kit.tipo_comissionamento
        elif policy and policy.tipo_comissionamento:
            tipo_com = policy.tipo_comissionamento
        elif sales_budget and getattr(sales_budget, "tipo_comissionamento", None):
            tipo_com = sales_budget.tipo_comissionamento
        else:
            tipo_com = "TRADICIONAL"

        fator_margem_inst = Decimal(getattr(kit, 'fator_margem_instalacao', 1) or 1)
        fator_margem_manut = Decimal(getattr(kit, 'fator_margem_manutencao', 1) or 1)

        cost_summaries = []
        
        # We need aliq_servicos for costs, which we compute here:
        aliq_base = sum([
            Decimal(str(kit.aliq_pis or 0)),
            Decimal(str(kit.aliq_cofins or 0)),
            Decimal(str(kit.aliq_csll or 0)),
            Decimal(str(kit.aliq_irpj or 0))
        ]) / Decimal(100.0)
        aliq_servicos = aliq_base + (Decimal(str(kit.aliq_iss or 0)) / Decimal(100.0))
        aliq_produtos = aliq_base + (effective_aliq_icms / Decimal(100.0))
        
        if hasattr(kit, 'costs') and kit.costs:
            for cost in kit.costs:
                cost_tipo_custo = getattr(cost, 'tipo_custo', '')
                qtde = Decimal(cost.quantidade or 1)
                vl_un = Decimal(cost.valor_unitario or 0)
                vl_tot = vl_un * qtde
                
                # Recalculo dinamico p/ VENDA_EQUIPAMENTOS, LOCACAO, e COMODATO + SERVICO_PROPRIO + Forma de Execucao
                # Ignora o recalculo se for comodato/locacao e o custo nao for instalacao (Bloco 6)
                is_locacao_or_comodato = kit.tipo_contrato in ["LOCACAO", "COMODATO"]
                is_bloco_6 = cost_tipo_custo != "INSTALACAO"
                if (
                    kit.tipo_contrato in ["VENDA_EQUIPAMENTOS", "LOCACAO", "COMODATO", "INSTALACAO"]
                    and getattr(cost, "own_service_id", None)
                    and getattr(kit, "forma_execucao", None)
                    and not (is_locacao_or_comodato and is_bloco_6)
                ):
                    EXEC_MAP = {
                        'H. NORMAL': 'hora_normal',
                        'H. EXTRA': 'hora_extra',
                        'H.E. Ad. Noturno': 'hora_extra_adicional_noturno',
                        'H.E. Dom./Fer.': 'hora_extra_domingos_feriados',
                        'H.E. Dom./Fer. Not.': 'hora_extra_domingos_feriados_noturno',
                    }
                    field_name = EXEC_MAP.get(str(kit.forma_execucao))
                    if field_name:
                        from src.modules.own_services.models import OwnServiceItem
                        from src.modules.man_hours.models import ManHour
                        
                        current_year = datetime.now(timezone.utc).year
                        comp_id = str(kit.company_id) if kit.company_id else None
                        
                        if comp_id:
                            # Busca as horas homems de toda a base da company
                            man_hours = self.db.query(ManHour).filter(
                                ManHour.tenant_id == tenant_id,
                                ManHour.company_id == comp_id,
                                ManHour.vigencia <= current_year,
                                ManHour.ativo == True
                            ).order_by(ManHour.vigencia.desc()).all()
                            
                            # Pega valor da coluna por CARGO
                            mh_by_role = {}
                            for mh in man_hours:
                                if str(mh.role_id) not in mh_by_role:
                                    mh_by_role[str(mh.role_id)] = Decimal(getattr(mh, field_name, 0))
                                    
                            os_items = self.db.query(OwnServiceItem).filter(
                                OwnServiceItem.own_service_id == cost.own_service_id
                            ).all()
                            
                            if os_items:
                                dyn_total = Decimal("0.0")
                                for os_item in os_items:
                                    role_rate = mh_by_role.get(str(os_item.role_id), Decimal("0.0"))
                                    minutes = Decimal(str(os_item.tempo_minutos or 0))
                                    dyn_total += (role_rate / Decimal(60.0)) * minutes
                                
                                if dyn_total > 0:
                                    vl_un = dyn_total
                                    vl_tot = vl_un * qtde

                if cost_tipo_custo == "INSTALACAO":
                    custo_instalacao_avulso += vl_tot
                else:
                    custo_operacional_mensal_kit += vl_tot

                fator_cost = fator_margem_inst if cost_tipo_custo == "INSTALACAO" else fator_margem_manut
                
                venda_unitario_item = Decimal("0.0")
                venda_total_item = Decimal("0.0")
                imposto_venda_item = Decimal("0.0")
                
                # Ajuste de Custo da Manutenção para multiplicador do prazo total
                custo_total_final = vl_tot
                if cost_tipo_custo in ["MANUTENCAO", "Manut. pred./corretiva"] and kit.tipo_contrato == "VENDA_EQUIPAMENTOS":
                    meses_manut = Decimal(getattr(kit, 'qtd_meses_manutencao', 1) or 1)
                    custo_total_final = vl_tot * meses_manut
                
                if kit.tipo_contrato in ["VENDA_EQUIPAMENTOS", "INSTALACAO"]:
                    venda_unitario_item = vl_un * fator_cost
                    venda_total_item = custo_total_final * fator_cost
                    imposto_venda_item = venda_total_item * aliq_servicos
                    
                frete_venda_item = venda_total_item * perc_frete_venda
                desp_adm_item = venda_total_item * perc_despesas_adm
                comissao_item = venda_total_item * perc_comissao
                
                lucro_total_item = venda_total_item - custo_total_final - imposto_venda_item - frete_venda_item - desp_adm_item - comissao_item
                lucro_unitario_item = (lucro_total_item / qtde) if qtde > 0 else Decimal("0.0")
                margem_item = (lucro_total_item / venda_total_item * Decimal(100.0)) if venda_total_item > 0 else Decimal("0.0")

                # Requisito: Tooltip Breakdown details
                aliq_base_federais = sum([
                    Decimal(str(kit.aliq_pis or 0)),
                    Decimal(str(kit.aliq_cofins or 0)),
                    Decimal(str(kit.aliq_csll or 0)),
                    Decimal(str(kit.aliq_irpj or 0))
                ]) / Decimal(100.0)

                cost_summaries.append({
                    "id": str(cost.id) if cost.id else None,
                    "product_id": str(cost.product_id) if cost.product_id else None,
                    "own_service_id": str(cost.own_service_id) if cost.own_service_id else None,
                    "tipo_custo": cost_tipo_custo,
                    "quantidade": float(cost.quantidade or 1.0),
                    "custo_base_unitario_item": round(vl_un, 2),  # type: ignore
                    "custo_total_item_no_kit": round(custo_total_final, 2),  # type: ignore
                    "fator_item": round(fator_cost, 2),  # type: ignore
                    "venda_unitario_item": round(venda_unitario_item, 2),  # type: ignore
                    "venda_total_item": round(venda_total_item, 2),  # type: ignore
                    "imposto_venda_item": round(imposto_venda_item, 2),  # type: ignore
                    "frete_venda_item": round(frete_venda_item, 2),  # type: ignore
                    "desp_adm_item": round(desp_adm_item, 2),  # type: ignore
                    "comissao_item": round(comissao_item, 2),  # type: ignore
                    "lucro_unitario_item": round(lucro_unitario_item, 2),  # type: ignore
                    "lucro_total_item": round(lucro_total_item, 2),  # type: ignore
                    "margem_item": round(margem_item, 2),  # type: ignore
                    # Para match com Tooltip do array
                    "tipo_item": "SERVICO",
                    "perc_pis": float(str(kit.aliq_pis or 0)),
                    "perc_cofins": float(str(kit.aliq_cofins or 0)),
                    "perc_csll": float(str(kit.aliq_csll or 0)),
                    "perc_irpj": float(str(kit.aliq_irpj or 0)),
                    "perc_iss": float(str(kit.aliq_iss or 0)),
                    "pis_unit": round(venda_total_item * (Decimal(str(kit.aliq_pis or 0)) / Decimal(100)), 2),  # type: ignore
                    "cofins_unit": round(venda_total_item * (Decimal(str(kit.aliq_cofins or 0)) / Decimal(100)), 2),  # type: ignore
                    "csll_unit": round(venda_total_item * (Decimal(str(kit.aliq_csll or 0)) / Decimal(100)), 2),  # type: ignore
                    "irpj_unit": round(venda_total_item * (Decimal(str(kit.aliq_irpj or 0)) / Decimal(100)), 2),  # type: ignore
                    "iss_unit": round(venda_total_item * (Decimal(str(kit.aliq_iss or 0)) / Decimal(100)), 2),  # type: ignore
                })

        custo_mensal_bloco_7 = Decimal("0.0")
        if hasattr(kit, 'monthly_costs') and kit.monthly_costs:
            for mcost in kit.monthly_costs:
                qtde = Decimal(mcost.quantidade or 1)
                vl_un = Decimal(mcost.valor_unitario or 0)
                vl_tot = vl_un * qtde
                custo_mensal_bloco_7 += vl_tot

        custo_aquisicao_kit = Decimal("0.0")
        custo_aquisicao_produtos = Decimal("0.0")
        custo_aquisicao_servicos = Decimal("0.0")
        hst_custo_total = Decimal("0.0")
        hst_venda_total = Decimal("0.0")
        total_difal_kit = Decimal("0.0")
        total_st_kit = Decimal("0.0")
        total_ipi_kit = Decimal("0.0")
        total_frete_kit = Decimal("0.0")
        total_base_cost_kit = Decimal("0.0")
        
        fator_margem = override_factor if override_factor is not None else Decimal(str(kit.fator_margem_locacao or 1))

        iss_val = Decimal(str(kit.aliq_iss or 0)) if kit.tipo_contrato in ["COMODATO", "INSTALACAO"] else Decimal("0.0")
        icms_val = effective_aliq_icms if kit.tipo_contrato == "VENDA_EQUIPAMENTOS" else Decimal("0.0")
        aliq_total_impostos = sum([
            Decimal(str(kit.aliq_pis or 0)),
            Decimal(str(kit.aliq_cofins or 0)),
            Decimal(str(kit.aliq_csll or 0)),
            Decimal(str(kit.aliq_irpj or 0)),
            iss_val,
            icms_val
        ]) / Decimal(100.0)
        
        item_summaries = []
        total_imposto_itens_venda = Decimal("0.0")
        credito_icms_compra_total = Decimal("0.0")
        # Informativo para Comodato/Locação (venda simulada e margem dos equipamentos do Bloco 4)
        info_venda_equip_bloco4 = Decimal("0.0")
        info_impostos_venda_equip_bloco4 = Decimal("0.0")
        info_pis_equip_bloco4 = Decimal("0.0")
        info_cofins_equip_bloco4 = Decimal("0.0")
        info_csll_equip_bloco4 = Decimal("0.0")
        info_irpj_equip_bloco4 = Decimal("0.0")
        info_icms_equip_bloco4 = Decimal("0.0")
        info_iss_equip_bloco4 = Decimal("0.0")

        # Consolida a quantidade de cada produto demandada neste Kit (quantidade_no_kit * quantidade_kits * quantity_multiplier)
        kit_product_demand: dict = {}
        eff_mult = max(1, int(quantity_multiplier or 1))
        kit_mult = float(getattr(kit, "quantidade_kits", 1) or 1) * float(eff_mult)
        for ki in (getattr(kit, "items", []) or []):
            if getattr(ki, "tipo_item", "PRODUTO") != "SERVICO_PROPRIO" and getattr(ki, "product_id", None):
                pid_str = str(ki.product_id)
                kit_product_demand[pid_str] = kit_product_demand.get(pid_str, 0.0) + (float(ki.quantidade_no_kit or 1.0) * kit_mult)
        
        for item in kit.items:
            tipo_item_entity = getattr(item, "tipo_item", "PRODUTO")
            
            custo_base_unitario_item = Decimal("0.0")
            tipo_produto = "MERCADORIA"
            difal_unitario = Decimal("0.0")
            icms_st = Decimal("0.0")
            icms_abatido_unit = Decimal("0.0")
            info = {}  # fallback for tooltip details; populated only for product items
            hst_fixed_venda_unit = None

            if tipo_item_entity == "SERVICO_HST" and getattr(item, "hst_service_id", None):
                tipo_produto = "SERVICO"
                from src.modules.hst_services.models import HstService
                hst_obj = (
                    self.db.query(HstService)
                    .filter(HstService.id == item.hst_service_id, HstService.tenant_id == tenant_id)
                    .first()
                )
                if hst_obj:
                    custo_base_unitario_item = Decimal(str(hst_obj.custo_proprio or 0))
                    hst_fixed_venda_unit = Decimal(str(hst_obj.valor_venda or 0))
            elif tipo_item_entity == "SERVICO_PROPRIO" and getattr(item, "own_service_id", None):
                tipo_produto = "SERVICO"
                if getattr(kit, "forma_execucao", None):
                    EXEC_MAP = {
                        'H. NORMAL': 'hora_normal',
                        'H. EXTRA': 'hora_extra',
                        'H.E. Ad. Noturno': 'hora_extra_adicional_noturno',
                        'H.E. Dom./Fer.': 'hora_extra_domingos_feriados',
                        'H.E. Dom./Fer. Not.': 'hora_extra_domingos_feriados_noturno',
                    }
                    field_name = EXEC_MAP.get(str(kit.forma_execucao))
                    if field_name:
                        from src.modules.own_services.models import OwnServiceItem
                        from src.modules.man_hours.models import ManHour
                        
                        current_year = datetime.now(timezone.utc).year
                        comp_id = str(kit.company_id) if kit.company_id else None
                        
                        if comp_id:
                            man_hours = self.db.query(ManHour).filter(
                                ManHour.tenant_id == tenant_id,
                                ManHour.company_id == comp_id,
                                ManHour.vigencia <= current_year,
                                ManHour.ativo == True
                            ).order_by(ManHour.vigencia.desc()).all()
                            
                            mh_by_role = {}
                            for mh in man_hours:
                                if str(mh.role_id) not in mh_by_role:
                                    mh_by_role[str(mh.role_id)] = Decimal(getattr(mh, field_name, 0))
                                    
                            os_items = self.db.query(OwnServiceItem).filter(
                                OwnServiceItem.own_service_id == item.own_service_id
                            ).all()
                            
                            if os_items:
                                dyn_total = Decimal("0.0")
                                for os_item in os_items:
                                    role_rate = mh_by_role.get(str(os_item.role_id), Decimal("0.0"))
                                    minutes = Decimal(str(os_item.tempo_minutos or 0))
                                    dyn_total += (role_rate / Decimal(60.0)) * minutes
                                
                                if dyn_total > 0:
                                    custo_base_unitario_item = dyn_total
            else:
                if item.product_id:
                    tax_mode = "ST" if (kit.tipo_contrato == "VENDA_EQUIPAMENTOS" or getattr(kit, "considerar_st_ou_difal", "DIFAL") == "ST") else "DIFAL"
                    req_qty_for_prod = kit_product_demand.get(str(item.product_id), float(item.quantidade_no_kit or 1.0))
                    info = self.get_product_info(
                        str(item.product_id), 
                        tenant_id, 
                        tax_mode, 
                        company_id, 
                        sales_budget_id=str(sales_budget.id) if sales_budget else None,
                        licitacao_id=str(kit.licitacao_id) if kit.licitacao_id else None,
                        required_qty=req_qty_for_prod,
                        sales_team_id=sales_team_id,
                    )
                else:
                    info = {
                        "cost": Decimal("0.0"),
                        "tipo": "SERVICO",
                        "base_unitario": Decimal("0.0"),
                        "ipi": Decimal("0.0"),
                        "frete_cif": Decimal("0.0"),
                        "difal": Decimal("0.0"),
                        "icms_st": Decimal("0.0"),
                        "tem_st": False,
                        "perfil_st_ativo": False,
                        "icms_abatido_unit": Decimal("0.0"),
                        "ipi_percent": 0.0,
                        "icms_st_normal": Decimal("0.0"),
                        "cred_outorgado_percent": 0.0,
                        "cred_outorgado_valor": Decimal("0.0"),
                        "is_bit": False,
                        "is_intrastate": True,
                        "uf_origem": "",
                        "uf_destino": "",
                        "custo_unit_final": Decimal("0.0")
                    }
                custo_base_unitario_item = Decimal(str(info["cost"]))
                tipo_produto = info["tipo"]
                difal_unitario = Decimal(str(info["difal"]))
                icms_st = Decimal(str(info.get("icms_st", 0)))
                icms_abatido_unit = Decimal(str(info.get("icms_abatido_unit", 0)))
            
            custo_total_item_no_kit = custo_base_unitario_item * Decimal(str(item.quantidade_no_kit or 1))
            difal_total_item = difal_unitario * Decimal(str(item.quantidade_no_kit or 1))
            icms_st_total = icms_st * Decimal(str(item.quantidade_no_kit or 1))
            ipi_total = Decimal(str(info.get("ipi", 0.0))) * Decimal(str(item.quantidade_no_kit or 1))
            frete_total_item = Decimal(str(info.get("frete_cif", 0.0))) * Decimal(str(item.quantidade_no_kit or 1))
            
            custo_aquisicao_kit += custo_total_item_no_kit
            total_difal_kit += difal_total_item
            total_st_kit += icms_st_total
            total_ipi_kit += ipi_total
            total_frete_kit += frete_total_item
            credito_icms_compra_total += icms_abatido_unit * Decimal(str(item.quantidade_no_kit or 1))
            
            base_unitario = Decimal(str(info.get("base_unitario", custo_base_unitario_item))) if isinstance(info, dict) else custo_base_unitario_item
            total_base_cost_kit += base_unitario * Decimal(str(item.quantidade_no_kit or 1))
            
            if tipo_produto in ["SERVICO", "LICENCA"]:
                custo_aquisicao_servicos += custo_total_item_no_kit
            else:
                custo_aquisicao_produtos += custo_total_item_no_kit
                
            venda_unitario_item = Decimal("0.0")
            venda_total_item = Decimal("0.0")
            imposto_venda_item = Decimal("0.0")
            perc_icms_aplicado = Decimal("0.0")
            
            if kit.tipo_contrato in ["VENDA_EQUIPAMENTOS", "INSTALACAO"]:
                fator_item = fator_margem
                aliq_pis_val = Decimal(str(kit.aliq_pis or 0)) / Decimal(100.0)
                aliq_cofins_val = Decimal(str(kit.aliq_cofins or 0)) / Decimal(100.0)
                aliq_csll_val = Decimal(str(kit.aliq_csll or 0)) / Decimal(100.0)
                aliq_irpj_val = Decimal(str(kit.aliq_irpj or 0)) / Decimal(100.0)
                aliq_iss_val = Decimal(str(kit.aliq_iss or 0)) / Decimal(100.0)
                aliq_icms_val = effective_aliq_icms / Decimal(100.0)
                
                perc_icms_aplicado = aliq_icms_val
                
                if kit.tipo_contrato == "INSTALACAO":
                    fator_item = fator_margem
                    perc_icms_aplicado = Decimal("0.0")
                    imposto_tax = aliq_pis_val + aliq_cofins_val + aliq_csll_val + aliq_irpj_val + aliq_iss_val
                elif tipo_produto in ["SERVICO", "LICENCA"]:
                    fator_item = Decimal(getattr(kit, 'fator_margem_servicos_produtos', 1) or 1)
                    perc_icms_aplicado = Decimal("0.0")
                    imposto_tax = aliq_pis_val + aliq_cofins_val + aliq_csll_val + aliq_irpj_val + aliq_iss_val
                else:
                    perfil_st_ativo = info.get("perfil_st_ativo", True)
                    if info.get("is_intrastate", True):
                        perc_icms_aplicado = Decimal("0.0")
                    elif info.get("tem_st") and perfil_st_ativo and not force_12_icms:
                        perc_icms_aplicado = Decimal("0.0")
                    # If perfil_st_ativo is False, perc_icms_aplicado remains aliq_icms_val
                    
                    imposto_tax = aliq_pis_val + aliq_cofins_val + aliq_csll_val + aliq_irpj_val + perc_icms_aplicado
                
                if hst_fixed_venda_unit is not None:
                    qty_hst = Decimal(str(item.quantidade_no_kit or 1))
                    venda_unitario_item = hst_fixed_venda_unit
                    venda_total_item = hst_fixed_venda_unit * qty_hst
                    fator_item = (venda_unitario_item / custo_base_unitario_item) if custo_base_unitario_item > 0 else Decimal("1.0")
                    hst_custo_total += custo_base_unitario_item * qty_hst
                    hst_venda_total += venda_total_item
                else:
                    venda_unitario_item = custo_base_unitario_item * fator_item
                    venda_total_item = (custo_base_unitario_item * Decimal(str(item.quantidade_no_kit or 1))) * fator_item
                imposto_venda_item = venda_total_item * imposto_tax
                total_imposto_itens_venda += imposto_venda_item
            else:
                if hst_fixed_venda_unit is not None:
                    qty_hst = Decimal(str(item.quantidade_no_kit or 1))
                    venda_unitario_item = hst_fixed_venda_unit
                    venda_total_item = hst_fixed_venda_unit * qty_hst
                    fator_item = (venda_unitario_item / custo_base_unitario_item) if custo_base_unitario_item > 0 else Decimal("1.0")
                    hst_custo_total += custo_base_unitario_item * qty_hst
                    hst_venda_total += venda_total_item
                elif tipo_produto in ["SERVICO", "LICENCA"]:
                    fator_item = Decimal(getattr(kit, 'fator_margem_servicos_produtos', 1) or 1)
                    venda_unitario_item = custo_base_unitario_item * fator_item
                    venda_total_item = (custo_base_unitario_item * Decimal(str(item.quantidade_no_kit or 1))) * fator_item

                # Informativo: simula venda e impostos de venda sobre o item do Bloco 4 (sem alterar cálculo do Comodato/Locação)
                aliq_pis_val = Decimal(str(kit.aliq_pis or 0)) / Decimal(100.0)
                aliq_cofins_val = Decimal(str(kit.aliq_cofins or 0)) / Decimal(100.0)
                aliq_csll_val = Decimal(str(kit.aliq_csll or 0)) / Decimal(100.0)
                aliq_irpj_val = Decimal(str(kit.aliq_irpj or 0)) / Decimal(100.0)
                aliq_iss_val = Decimal(str(kit.aliq_iss or 0)) / Decimal(100.0)
                aliq_icms_val = effective_aliq_icms / Decimal(100.0)

                if tipo_produto in ["SERVICO", "LICENCA"]:
                    fator_info_item = Decimal(getattr(kit, 'fator_margem_servicos_produtos', 1) or 1)
                    perc_icms_info = Decimal("0.0")
                    perc_iss_info = aliq_iss_val
                else:
                    fator_info_item = fator_margem
                    perc_iss_info = Decimal("0.0")
                    perc_icms_info = aliq_icms_val
                    perfil_st_ativo = info.get("perfil_st_ativo", True) if isinstance(info, dict) else True
                    is_intrastate_info = info.get("is_intrastate", True) if isinstance(info, dict) else True
                    tem_st_info = info.get("tem_st", False) if isinstance(info, dict) else False
                    if is_intrastate_info or (tem_st_info and perfil_st_ativo and not force_12_icms):
                        perc_icms_info = Decimal("0.0")

                venda_info_item = custo_total_item_no_kit * fator_info_item
                imposto_info_item = venda_info_item * (aliq_pis_val + aliq_cofins_val + aliq_csll_val + aliq_irpj_val + perc_icms_info + perc_iss_info)
                info_venda_equip_bloco4 += venda_info_item
                info_impostos_venda_equip_bloco4 += imposto_info_item
                info_pis_equip_bloco4 += venda_info_item * aliq_pis_val
                info_cofins_equip_bloco4 += venda_info_item * aliq_cofins_val
                info_csll_equip_bloco4 += venda_info_item * aliq_csll_val
                info_irpj_equip_bloco4 += venda_info_item * aliq_irpj_val
                info_icms_equip_bloco4 += venda_info_item * perc_icms_info
                info_iss_equip_bloco4 += venda_info_item * perc_iss_info
            
            # Additional detailed kit item metrics
            frete_venda_item = venda_total_item * perc_frete_venda
            desp_adm_item = venda_total_item * perc_despesas_adm
            comissao_item = venda_total_item * perc_comissao
            
            # Calcular impostos líquidos para o lucro
            qty_dec = Decimal(str(item.quantidade_no_kit or 1))
            icms_abatido_total = icms_abatido_unit * qty_dec
            icms_st_deduction = icms_st_total if not info.get("is_intrastate", True) else Decimal("0.0")
            net_impostos = imposto_venda_item - icms_abatido_total - icms_st_deduction

            # Lucro utilizando impostos líquidos
            lucro_total_item = venda_total_item - custo_total_item_no_kit - net_impostos - frete_venda_item - desp_adm_item - comissao_item
            lucro_unitario_item = (lucro_total_item / qty_dec) if qty_dec > 0 else Decimal("0.0")
            margem_item = (lucro_total_item / venda_total_item * Decimal(100.0)) if venda_total_item > 0 else Decimal("0.0")

            item_summaries.append({
                "id": str(item.id) if item.id else None,
                "tipo_item_entity": getattr(item, "tipo_item", "PRODUTO"),
                "product_id": str(item.product_id) if item.product_id else None,
                "own_service_id": str(getattr(item, "own_service_id", None)) if getattr(item, "own_service_id", None) else None,
                "hst_service_id": str(getattr(item, "hst_service_id", None)) if getattr(item, "hst_service_id", None) else None,
                "is_hst_fixed_price": hst_fixed_venda_unit is not None,
                "tipo_item": tipo_produto,
                "quantidade_no_kit": float(item.quantidade_no_kit or 1.0),
                "custo_base_unitario_item": round(custo_base_unitario_item, 2),  # type: ignore
                "custo_total_item_no_kit": round(custo_total_item_no_kit, 2),  # type: ignore
                "difal_unitario": round(difal_unitario, 2),  # type: ignore
                "difal_total_item": round(difal_total_item, 2),  # type: ignore
                "fator_item": round(locals().get("fator_item", fator_margem), 2),  # type: ignore
                "venda_unitario_item": round(venda_unitario_item, 2),  # type: ignore
                "venda_total_item": round(venda_total_item, 2),  # type: ignore
                "imposto_venda_item": round(imposto_venda_item, 2),  # type: ignore
                "icms_st_unitario": round(icms_st, 2),  # type: ignore
                "icms_st_total": round(icms_st_total, 2),  # type: ignore
                "icms_abatido": round(icms_abatido_unit, 2), # type: ignore
                "frete_venda_item": round(frete_venda_item, 2),  # type: ignore
                "desp_adm_item": round(desp_adm_item, 2),  # type: ignore
                "comissao_item": round(comissao_item, 2),  # type: ignore
                "lucro_unitario_item": round(lucro_unitario_item, 2),  # type: ignore
                "lucro_total_item": round(lucro_total_item, 2),  # type: ignore
                "margem_item": round(margem_item, 2),  # type: ignore
                # Tooltip breakdown details for frontend
                "base_fornecedor": round(info.get("base_unitario", 0), 2),  # type: ignore
                "ipi_unit": round(info.get("ipi", 0), 2),  # type: ignore
                "frete_cif_unit": round(info.get("frete_cif", 0), 2),  # type: ignore
                "tem_st": info.get("tem_st", False),
                "perfil_st_ativo": info.get("perfil_st_ativo", True),
                "ipi_percent": info.get("ipi_percent", 0.0),
                "icms_st_normal": round(info.get("icms_st_normal", 0), 2),
                "cred_outorgado_percent": info.get("cred_outorgado_percent", 0.0),
                "cred_outorgado_valor": round(info.get("cred_outorgado_valor", 0), 2),
                "is_bit": info.get("is_bit", False),
                "is_intrastate": info.get("is_intrastate", True),
                "uf_origem": info.get("uf_origem", ""),
                "uf_destino": info.get("uf_destino", ""),
                "custo_unit_final": round(info.get("custo_unit_final", custo_base_unitario_item), 2),
                "perc_pis": float(str(kit.aliq_pis or 0)),
                "perc_cofins": float(str(kit.aliq_cofins or 0)),
                "perc_csll": float(str(kit.aliq_csll or 0)),
                "perc_irpj": float(str(kit.aliq_irpj or 0)),
                "perc_icms": float(perc_icms_aplicado * 100),
                "perc_iss": float(str(kit.aliq_iss or 0)),
                "pis_unit": round(venda_total_item * (Decimal(str(kit.aliq_pis or 0)) / Decimal(100)), 2),  # type: ignore
                "cofins_unit": round(venda_total_item * (Decimal(str(kit.aliq_cofins or 0)) / Decimal(100)), 2),  # type: ignore
                "csll_unit": round(venda_total_item * (Decimal(str(kit.aliq_csll or 0)) / Decimal(100)), 2),  # type: ignore
                "irpj_unit": round(venda_total_item * (Decimal(str(kit.aliq_irpj or 0)) / Decimal(100)), 2),  # type: ignore
                "icms_unit": round(venda_total_item * locals().get("perc_icms_aplicado", Decimal(0)), 2) if (tipo_produto not in ["SERVICO", "LICENCA"] and kit.tipo_contrato != "INSTALACAO") else 0,  # type: ignore
                "iss_unit": round(venda_total_item * (Decimal(str(kit.aliq_iss or 0)) / Decimal(100)), 2) if (tipo_produto in ["SERVICO", "LICENCA"] or kit.tipo_contrato == "INSTALACAO") else 0,  # type: ignore
            })

        custo_aquisicao_total = custo_aquisicao_kit * Decimal(str(kit.quantidade_kits or 1))

        # 10. Depreciacao (Removido da formacao de custos)
        
        # 11. Custo Total Mensal (Will be added with maintenance later)

        # 12. Calculo da Taxa de Locação
        tx_locacao = Decimal("0.0")
        juros = Decimal(str(kit.taxa_juros_mensal or 0)) / Decimal(100.0)
        
        if kit.tipo_contrato == "INSTALACAO":
            tx_locacao = Decimal("1.0")
        elif kit.prazo_contrato_meses > 0 and juros > 0:
            # txLocacao = taxa / (1 - (1 + taxa)^(-prazo_contrato))
            base = Decimal(1.0) + juros
            tx_locacao = juros / (Decimal(1.0) - (base ** -int(str(kit.prazo_contrato_meses or 0))))
        elif kit.prazo_contrato_meses > 0 and juros == 0:
            tx_locacao = Decimal(1.0) / Decimal(str(kit.prazo_contrato_meses or 1))

        # 13. Formação do Valor
        fator_margem_inst = Decimal(getattr(kit, 'fator_margem_instalacao', 1) or 1)
        fator_margem_manut = Decimal(getattr(kit, 'fator_margem_manutencao', 1) or 1)
        
        # We always compute the base for the installation percentage, used for maintenance
        perc_inst = Decimal(str(kit.percentual_instalacao or 0)) / Decimal(100.0)
        vlr_instal_calc_base_manut = custo_aquisicao_kit * perc_inst
        
        vlr_instal_calc = Decimal("0.0")
        valor_venda_instalacao = Decimal("0.0")
        valor_venda_produtos = Decimal("0.0")
        valor_venda_manutencao = Decimal("0.0")
        venda_unit_monitoramento = Decimal("0.0")
        impostos_produtos_base = Decimal("0.0")
        impostos_instalacao = Decimal("0.0")
        impostos_manutencao = Decimal("0.0")

        
        if kit.tipo_contrato in ["VENDA_EQUIPAMENTOS", "INSTALACAO"]:
            # For Sales/Install: Flat value application based on independent markup factors
            if kit.tipo_contrato == "INSTALACAO":
                fator_margem_serv_prod = fator_margem
            else:
                fator_margem_serv_prod = Decimal(getattr(kit, 'fator_margem_servicos_produtos', 1) or 1)
                
            if kit.tipo_contrato == "VENDA_EQUIPAMENTOS":
                valor_venda_produtos = sum(Decimal(str(is_["venda_total_item"])) for is_ in item_summaries)
            else:
                non_hst_serv_cost = max(Decimal("0.0"), custo_aquisicao_servicos - hst_custo_total)
                hst_inst_sale = sum(Decimal(str(is_["venda_total_item"])) for is_ in item_summaries if is_.get("is_hst_fixed_price"))
                valor_venda_produtos = (custo_aquisicao_produtos * fator_margem) + (non_hst_serv_cost * fator_margem_serv_prod) + hst_inst_sale
            
            if kit.instalacao_inclusa:
                vlr_instal_calc = vlr_instal_calc_base_manut
                valor_venda_instalacao = valor_venda_produtos * perc_inst
            else:
                vlr_instal_calc = custo_instalacao_avulso
                valor_venda_instalacao = custo_instalacao_avulso * fator_margem_inst
                
            vlt_manut = Decimal("0.0")
            valor_venda_manutencao = Decimal("0.0")
            if getattr(kit, 'havera_manutencao', False):
                meses_manut = Decimal(getattr(kit, 'qtd_meses_manutencao', 1) or 1)
                custo_manut_total = custo_operacional_mensal_kit * meses_manut
                valor_venda_manutencao = custo_manut_total * fator_margem_manut
                vlt_manut = custo_manut_total
                
            valor_base_final = valor_venda_produtos + valor_venda_instalacao + valor_venda_manutencao
            valor_base_venda = valor_base_final
            
            # Populate variables that the frontend reads 
            valor_mensal_locacao_base = valor_base_final
            manutencao_mensal = valor_venda_manutencao
            valor_parcela_locacao = valor_venda_produtos + valor_venda_instalacao
            
            # Store real total cost for final profit calculation
            custo_operacional_mensal_kit = custo_operacional_mensal_kit + Decimal(str(vlt_manut))
            custo_total_mensal_kit = custo_aquisicao_kit + vlr_instal_calc + Decimal(str(vlt_manut))

        else:
            # Original Locacao/Comodato Logic
            non_hst_custo_kit = max(Decimal("0.0"), custo_aquisicao_kit - hst_custo_total)
            valor_base_venda = (non_hst_custo_kit * fator_margem) + hst_venda_total
            if kit.instalacao_inclusa:
                vlr_instal_calc = vlr_instal_calc_base_manut
                valor_venda_instalacao = valor_base_venda * perc_inst
                valor_mensal_locacao_base = (valor_base_venda + (vlr_instal_calc * fator_margem)) * tx_locacao
            else:
                valor_venda_instalacao = custo_instalacao_avulso * fator_margem_inst
                valor_mensal_locacao_base = valor_base_venda * tx_locacao
            
            perc_comissao_locacao = perc_comissao
            com_destinado_loc = valor_base_venda * perc_comissao_locacao
            
            # --- START SERVICE COMMISSION CALCULATION ---
            valor_destinado_comissao_servicos = Decimal("0.0")
            comissao_venda_origens = [
                {
                    "origem": "Comissão percentual do kit",
                    "base": float(round(valor_base_venda, 2)),
                    "regra": f"{float(perc_comissao_locacao * 100):.2f}%",
                    "valor_destinado": float(round(com_destinado_loc, 2))
                }
            ]
            
            has_products = any(
                getattr(item, "tipo_item", "PRODUTO") == "PRODUTO" and item.product_id
                for item in (getattr(kit, 'items', []) or [])
            )

            if policy and policy.service_commissions:
                # Group active service commission rules
                rules_by_service = {
                    str(sc.own_service_id): sc 
                    for sc in policy.service_commissions 
                    if sc.ativo and sc.commission_installments > 0
                }
                
                # Check for items that are SERVICO_PROPRIO in the kit (Block 4)
                for item in (getattr(kit, 'items', []) or []):
                    item_os_id = str(item.own_service_id) if getattr(item, "own_service_id", None) else None
                    if item_os_id and (getattr(item, "tipo_item", "PRODUTO") == "SERVICO_PROPRIO" or item_os_id in rules_by_service):
                        rule = rules_by_service.get(item_os_id)
                        if rule:
                            # Preço mensal do serviço (venda_unitario_item) was calculated in the items loop.
                            venda_mensal_unit = Decimal("0.0")
                            for summary in item_summaries:
                                if (summary.get("id") == str(item.id)) or (str(summary.get("own_service_id")) == item_os_id):
                                    venda_mensal_unit = Decimal(str(summary.get("venda_unitario_item", 0.0)))
                                    break
                            
                            # Fallback if venda_mensal_unit is 0 (e.g. fixed monthly fee kit or 0 equipment cost)
                            if venda_mensal_unit <= 0:
                                if getattr(kit, 'valor_locacao_mensal_fixo', None) and Decimal(str(kit.valor_locacao_mensal_fixo)) > 0:
                                    venda_mensal_unit = Decimal(str(kit.valor_locacao_mensal_fixo))
                                elif valor_base_final > 0:
                                    venda_mensal_unit = valor_base_final
                            
                            qty = Decimal(str(item.quantidade_no_kit or 1.0))
                            valor_mensal_total_servico = venda_mensal_unit * qty
                            valor_destinado_comissao_servico = valor_mensal_total_servico * Decimal(str(rule.commission_installments))
                            
                            valor_destinado_comissao_servicos += valor_destinado_comissao_servico
                            
                            service_name = getattr(rule.own_service, "nome_servico", "Serviço Próprio") if getattr(rule, "own_service", None) else "Serviço Próprio"
                            comissao_venda_origens.append({
                                "origem": f"Serviço {service_name}",
                                "base": float(round(valor_mensal_total_servico, 2)),
                                "regra": f"{rule.commission_installments} mensalidade" if rule.commission_installments == 1 else f"{rule.commission_installments} mensalidades",
                                "valor_destinado": float(round(valor_destinado_comissao_servico, 2))
                            })
                
                # Check for items in Block 6 (kit.costs) that match service commission rules in policy
                if hasattr(kit, 'costs') and kit.costs:
                    for cost in kit.costs:
                        cost_os_id = str(cost.own_service_id) if getattr(cost, "own_service_id", None) else None
                        if cost_os_id and (getattr(cost, "tipo_item", "PRODUTO") == "SERVICO_PROPRIO" or cost_os_id in rules_by_service):
                            rule = rules_by_service.get(cost_os_id)
                            if rule:
                                cost_unit = Decimal(str(cost.valor_unitario or 0))
                                for c_sum in cost_summaries:
                                    if (c_sum.get("id") == str(cost.id)) or (str(c_sum.get("own_service_id")) == cost_os_id):
                                        cost_unit = Decimal(str(c_sum.get("custo_base_unitario_item", cost_unit)))
                                        break
                                
                                fator_manut_val = Decimal(str(kit.fator_manutencao if kit.fator_manutencao is not None else 1))
                                venda_mensal_unit = cost_unit * fator_manut_val
                                if venda_mensal_unit <= 0:
                                    if getattr(kit, 'valor_locacao_mensal_fixo', None) and Decimal(str(kit.valor_locacao_mensal_fixo)) > 0:
                                        venda_mensal_unit = Decimal(str(kit.valor_locacao_mensal_fixo))
                                    elif valor_base_final > 0:
                                        venda_mensal_unit = valor_base_final
                                
                                qty = Decimal(str(cost.quantidade or 1.0))
                                valor_mensal_total_servico = venda_mensal_unit * qty
                                valor_destinado_comissao_servico = valor_mensal_total_servico * Decimal(str(rule.commission_installments))
                                
                                valor_destinado_comissao_servicos += valor_destinado_comissao_servico
                                
                                service_name = getattr(rule.own_service, "nome_servico", "Serviço Próprio") if getattr(rule, "own_service", None) else "Serviço Próprio"
                                comissao_venda_origens.append({
                                    "origem": f"Serviço {service_name}",
                                    "base": float(round(valor_mensal_total_servico, 2)),
                                    "regra": f"{rule.commission_installments} mensalidade" if rule.commission_installments == 1 else f"{rule.commission_installments} mensalidades",
                                    "valor_destinado": float(round(valor_destinado_comissao_servico, 2))
                                })
            
            # Monitoramento
            custo_monitoramento_unitario = Decimal(getattr(kit, 'custo_monitoramento_unitario', 0) or 0)
            fator_monitoramento = Decimal(getattr(kit, 'fator_monitoramento', 1) or 1)
            venda_unit_monitoramento = custo_monitoramento_unitario * fator_monitoramento
            receita_total_monitoramento = venda_unit_monitoramento * Decimal(str(kit.prazo_contrato_meses or 1))
            custo_total_monitoramento = custo_monitoramento_unitario * Decimal(str(kit.prazo_contrato_meses or 1))
            lucro_total_monitoramento = receita_total_monitoramento - custo_total_monitoramento

            # Manutenção
            vlt_manut = Decimal("0.0")
            
            if kit.manutencao_inclusa:
                tx_manut = (Decimal(str(kit.taxa_manutencao_anual or 0)) / Decimal(12.0)) / Decimal(100.0)
                vlt_manut = (custo_aquisicao_kit + vlr_instal_calc_base_manut) * fator_margem * tx_manut
            else:
                fator_manut = Decimal(str(kit.fator_manutencao if kit.fator_manutencao is not None else 1))
                vlt_manut = custo_operacional_mensal_kit * fator_manut
                    
            valor_parcela_locacao = valor_mensal_locacao_base
            manutencao_mensal = vlt_manut

            # Removing duplicate INSTALACAO check here as it is handled by the unified sales block
            valor_base_final = valor_parcela_locacao + manutencao_mensal + venda_unit_monitoramento
            perc_despesas_adm_locacao = Decimal(getattr(kit, 'perc_despesas_adm', 0) or 0) / Decimal(100.0)
            valor_despesas_adm_locacao = valor_base_final * perc_despesas_adm_locacao
            custo_total_mensal_kit = custo_operacional_mensal_kit + custo_monitoramento_unitario + custo_mensal_bloco_7

            # --- SERVICE COMMISSION & DSR / FGTS RESOLUTION ---
            if valor_destinado_comissao_servicos > 0:
                com_destinado_loc = valor_base_final if valor_base_final > 0 else valor_destinado_comissao_servicos
            
            vlt_comissao_dsr_loc = Decimal("0.0")
            vlt_comissao_fgts_loc = Decimal("0.0")
            vlt_comissao_inss_loc = Decimal("0.0")
            vlt_comissao_demais_loc = Decimal("0.0")
            
            if tipo_com == "COMISSAO_POR_DENTRO" and com_destinado_loc > 0:
                fator_total = (Decimal("1") + perc_dsr / Decimal("100")) * (Decimal("1") + (perc_fgts + perc_inss + perc_demais) / Decimal("100"))
                comissao_real_loc = com_destinado_loc / fator_total
                vlt_comissao_dsr_loc = comissao_real_loc * perc_dsr / Decimal("100")
                vlt_comissao_fgts_loc = (comissao_real_loc + vlt_comissao_dsr_loc) * perc_fgts / Decimal("100")
                vlt_comissao_inss_loc = (comissao_real_loc + vlt_comissao_dsr_loc) * perc_inss / Decimal("100")
                vlt_comissao_demais_loc = (comissao_real_loc + vlt_comissao_dsr_loc) * perc_demais / Decimal("100")
                
                soma = comissao_real_loc + vlt_comissao_dsr_loc + vlt_comissao_fgts_loc + vlt_comissao_inss_loc + vlt_comissao_demais_loc
                diff = com_destinado_loc - soma
                comissao_real_loc += diff
                
                valor_comissao_locacao = comissao_real_loc
            else:
                valor_comissao_locacao = com_destinado_loc
                
            if valor_destinado_comissao_servicos > 0:
                valor_despesa_operacional_loc = Decimal("0.0")
            else:
                valor_despesa_operacional_loc = valor_base_venda * perc_desp_op / Decimal("100")

        # 14. Calculo de Impostos
        # aliq_total_impostos was calculated at the top
        # Pre-initialize so static analysis never sees these as potentially uninitialized
        aliq_base = Decimal("0.0")
        aliq_iss_pct = Decimal("0.0")

        
        if aliq_total_impostos >= Decimal(1.0):
            aliq_total_impostos = Decimal("0.99") # Safety fallback
            
        if kit.tipo_contrato in ["VENDA_EQUIPAMENTOS", "INSTALACAO"]:
            # For Sales and Installation exactly like Orçamento de Venda: impostos are calculated ON the final price.
            # But wait, now some items used aliq_produtos and others aliq_servicos! 
            # So the total `valor_impostos` should be the sum of all `imposto_venda_item` for products
            # PLUS the maintenance and installation taxes (which are usually ISS)
            valor_mensal_kit = valor_base_final
            
            # Impostos from products in the kit:
            impostos_produtos_base = total_imposto_itens_venda
            # Impostos from Instalacao (ISS):
            impostos_instalacao = valor_venda_instalacao * aliq_servicos
            # Impostos from Manutencao (ISS):
            impostos_manutencao = valor_venda_manutencao * aliq_servicos
            
            valor_impostos = impostos_produtos_base + impostos_instalacao + impostos_manutencao
            if force_12_icms:
                valor_impostos -= total_st_kit
            valor_mensal_antes_impostos = valor_base_final
        else:
            # Locação / Comodato
            valor_mensal_antes_impostos = valor_base_final
            valor_mensal_kit = valor_base_final
            
            faturamento_separado = getattr(kit, 'faturamento_servico_separado', False)
            
            aliq_base = sum([
                Decimal(str(kit.aliq_pis or 0)),
                Decimal(str(kit.aliq_cofins or 0)),
                Decimal(str(kit.aliq_csll or 0)),
                Decimal(str(kit.aliq_irpj or 0))
            ]) / Decimal(100.0)
            aliq_iss_pct = Decimal(str(kit.aliq_iss or 0)) / Decimal(100.0)  # always initialized in this branch

            # --- START UPFRONT INSTALLATION TAX CALCULATION ---
            imposto_instalacao_upfront = Decimal("0.0")
            venda_instalacao_upfront = valor_venda_instalacao
                
            if venda_instalacao_upfront > 0:
                if faturamento_separado:
                    imposto_instalacao_upfront = venda_instalacao_upfront * (aliq_base + aliq_iss_pct)
                else:
                    imposto_instalacao_upfront = venda_instalacao_upfront * aliq_total_impostos
            # --- END UPFRONT INSTALLATION TAX CALCULATION ---

            if faturamento_separado:
                # Group 1: Products/Equipment (Full Locação Base including diluted installation) without ISS
                locacao_equipamento = valor_mensal_locacao_base
                impostos_grupo_1 = locacao_equipamento * aliq_base
                
                # Group 2: Services (Maintenance and Monitoring) with ISS
                impostos_grupo_2 = (manutencao_mensal + venda_unit_monitoramento) * (aliq_base + aliq_iss_pct)
                
                valor_impostos = impostos_grupo_1 + impostos_grupo_2
                if valor_mensal_kit > 0:
                    aliq_total_impostos = valor_impostos / valor_mensal_kit
            else:
                # If unificado, the entire monthly value is taxed equally (including ISS)
                mensal_tributavel = valor_mensal_kit
                valor_impostos = mensal_tributavel * aliq_total_impostos

        # 16. Receita Liquida
        receita_liquida_mensal_kit = valor_mensal_kit - valor_impostos

        # 16.5 Sales expenses (freight, admin expenses, and commission)
        vlt_frete_venda = valor_mensal_kit * perc_frete_venda
        vlt_despesas_adm = valor_mensal_kit * perc_despesas_adm
        
        com_destinado = valor_mensal_kit * perc_comissao
        vlt_comissao_dsr = Decimal("0.0")
        vlt_comissao_fgts = Decimal("0.0")
        vlt_comissao_inss = Decimal("0.0")
        vlt_comissao_demais = Decimal("0.0")
        
        if tipo_com == "COMISSAO_POR_DENTRO" and com_destinado > 0:
            fator_total = (Decimal("1") + perc_dsr / Decimal("100")) * (Decimal("1") + (perc_fgts + perc_inss + perc_demais) / Decimal("100"))
            comissao_real = com_destinado / fator_total
            vlt_comissao_dsr = comissao_real * perc_dsr / Decimal("100")
            vlt_comissao_fgts = (comissao_real + vlt_comissao_dsr) * perc_fgts / Decimal("100")
            vlt_comissao_inss = (comissao_real + vlt_comissao_dsr) * perc_inss / Decimal("100")
            vlt_comissao_demais = (comissao_real + vlt_comissao_dsr) * perc_demais / Decimal("100")
            
            soma = comissao_real + vlt_comissao_dsr + vlt_comissao_fgts + vlt_comissao_inss + vlt_comissao_demais
            diff = com_destinado - soma
            comissao_real += diff
            
            vlt_comissao = comissao_real
        else:
            vlt_comissao = com_destinado
            
        vlt_despesa_operacional = valor_mensal_kit * perc_desp_op / Decimal("100")

        # 17. Lucro Mensal
        if kit.tipo_contrato in ["VENDA_EQUIPAMENTOS", "INSTALACAO"]:
            lucro_mensal_kit = receita_liquida_mensal_kit - custo_total_mensal_kit - custo_mensal_bloco_7 + credito_icms_compra_total - (vlt_frete_venda + vlt_despesas_adm + com_destinado) - vlt_despesa_operacional
        else:
            # Commission and Operational Expenses are upfront and do not repeat monthly
            lucro_mensal_kit = receita_liquida_mensal_kit - custo_total_mensal_kit - custo_mensal_bloco_7 - (vlt_frete_venda + vlt_despesas_adm)

        margem_kit = Decimal("0.0")
        if receita_liquida_mensal_kit > 0:
            if kit.tipo_contrato == "INSTALACAO" or kit.tipo_contrato == "VENDA_EQUIPAMENTOS":
                margem_kit = (lucro_mensal_kit / valor_mensal_kit) * Decimal(100.0)
            else:
                margem_kit = (lucro_mensal_kit / receita_liquida_mensal_kit) * Decimal(100.0)

        # 18. Granular metrics for the summary (Venda vs Manutenção)
        lucro_manutencao = Decimal("0.0")
        margem_manutencao = Decimal("0.0")
        venda_manutencao_total = Decimal("0.0")
        
        lucro_equipamentos = Decimal("0.0")
        margem_equipamentos = Decimal("0.0")
        venda_equipamentos_total = Decimal("0.0")

        if kit.tipo_contrato in ["VENDA_EQUIPAMENTOS", "INSTALACAO"]:
            # Maintenance Metrics
            venda_manutencao_total = valor_venda_manutencao
            custo_manut_total_calc = vlt_manut
            imposto_manut_total = impostos_manutencao
            despesa_op_manutencao = venda_manutencao_total * perc_desp_op / Decimal("100")
            lucro_manutencao = venda_manutencao_total - custo_manut_total_calc - imposto_manut_total - (venda_manutencao_total * (perc_frete_venda + perc_despesas_adm + perc_comissao)) - despesa_op_manutencao
            if venda_manutencao_total > 0:
                margem_manutencao = (lucro_manutencao / venda_manutencao_total) * Decimal(100.0)
            
            # Equipment Metrics (Products + Installation)
            venda_equipamentos_total = valor_venda_produtos + valor_venda_instalacao
            custo_equipamentos_total = custo_aquisicao_kit + vlr_instal_calc
            imposto_equipamentos_total = impostos_produtos_base + impostos_instalacao
            if force_12_icms:
                imposto_equipamentos_total -= total_st_kit
            despesa_op_equipamentos = venda_equipamentos_total * perc_desp_op / Decimal("100")
            lucro_equipamentos = venda_equipamentos_total - custo_equipamentos_total - imposto_equipamentos_total - (venda_equipamentos_total * (perc_frete_venda + perc_despesas_adm + perc_comissao)) + credito_icms_compra_total - despesa_op_equipamentos
            if venda_equipamentos_total > 0:
                margem_equipamentos = (lucro_equipamentos / venda_equipamentos_total) * Decimal(100.0)
        else:
            # For Locacao/Comodato, we treat the main rental fee as equipment revenue for this summary logic
            venda_equipamentos_total = valor_mensal_locacao_base
            venda_manutencao_total = manutencao_mensal
            # Simplified profit splits for Locacao
            faturamento_separado = getattr(kit, 'faturamento_servico_separado', False)
            if faturamento_separado:
                imposto_equip_loc = venda_equipamentos_total * aliq_base
                imposto_manut_loc = venda_manutencao_total * (aliq_base + aliq_iss_pct)
            else:
                imposto_equip_loc = venda_equipamentos_total * aliq_total_impostos
                imposto_manut_loc = venda_manutencao_total * aliq_total_impostos
                
            lucro_equipamentos = venda_equipamentos_total - (custo_aquisicao_kit + vlr_instal_calc) - imposto_equip_loc
            if venda_equipamentos_total > 0:
                margem_equipamentos = (lucro_equipamentos / venda_equipamentos_total) * Decimal(100.0)
                
            lucro_manutencao = venda_manutencao_total - custo_operacional_mensal_kit - imposto_manut_loc
            if venda_manutencao_total > 0:
                margem_manutencao = (lucro_manutencao / venda_manutencao_total) * Decimal(100.0)

        # ROI = Investimento / (Faturamento - Custo Monitoramento - Custo Op. Bloco6 - Custo Bloco7 - Impostos - Desp. Adm)
        custo_monit = locals().get("custo_monitoramento_unitario", Decimal("0.0"))
        valor_com_loc = locals().get("valor_comissao_locacao", Decimal("0.0"))
        valor_desp_adm_loc = locals().get("valor_despesas_adm_locacao", Decimal("0.0"))
        imposto_inst = locals().get("imposto_instalacao_upfront", Decimal("0.0"))
        
        if kit.tipo_contrato in ["LOCACAO", "COMODATO"]:
            investimento_total = custo_aquisicao_kit + imposto_inst + locals().get("com_destinado_loc", Decimal("0.0"))
            if kit.tipo_contrato == "COMODATO":
                investimento_total += locals().get("valor_despesa_operacional_loc", Decimal("0.0"))
            
            roi_denominador = valor_mensal_antes_impostos - custo_monit - custo_operacional_mensal_kit - custo_mensal_bloco_7 - valor_impostos - valor_desp_adm_loc
        else:
            investimento_total = custo_aquisicao_kit + imposto_inst + valor_com_loc + valor_desp_adm_loc
            roi_denominador = valor_mensal_antes_impostos - custo_monit - custo_operacional_mensal_kit - custo_mensal_bloco_7 - valor_impostos

        roi_meses = float(investimento_total / roi_denominador) if roi_denominador > 0 else 0.0

        # ROI Equipamento = (Custo de Aquisição + Comissão + Despesa Adm / Desp. Op) / (Locação Mensal - Imposto de Locação)
        roi_equipamento_meses = 0.0
        if kit.tipo_contrato in ["LOCACAO", "COMODATO"]:
            locacao_liquida = venda_equipamentos_total - locals().get("imposto_equip_loc", Decimal("0.0"))
            if locacao_liquida > 0:
                numerator = custo_aquisicao_kit + locals().get("com_destinado_loc", Decimal("0.0"))
                if kit.tipo_contrato == "COMODATO":
                    numerator += locals().get("valor_despesa_operacional_loc", Decimal("0.0"))
                roi_equipamento_meses = float(numerator / locacao_liquida)

        # 19. Aggregate granular tax fields for the frontend Fechamento de Venda
        faturamento_total_venda = valor_mensal_kit
        if kit.tipo_contrato == "VENDA_EQUIPAMENTOS":
            # Sum from individual item_summaries for precision
            vlt_pis = sum(Decimal(str(is_.get("pis_unit", 0))) for is_ in item_summaries)
            vlt_cofins = sum(Decimal(str(is_.get("cofins_unit", 0))) for is_ in item_summaries)
            vlt_csll = sum(Decimal(str(is_.get("csll_unit", 0))) for is_ in item_summaries)
            vlt_irpj = sum(Decimal(str(is_.get("irpj_unit", 0))) for is_ in item_summaries)
            vlt_icms = sum(Decimal(str(is_.get("icms_unit", 0))) for is_ in item_summaries)
            vlt_iss = sum(Decimal(str(is_.get("iss_unit", 0))) for is_ in item_summaries)

            # Distribute installation taxes
            aliq_pis_dec = Decimal(str(kit.aliq_pis or 0.0)) / Decimal("100.0")
            aliq_cofins_dec = Decimal(str(kit.aliq_cofins or 0.0)) / Decimal("100.0")
            aliq_csll_dec = Decimal(str(kit.aliq_csll or 0.0)) / Decimal("100.0")
            aliq_irpj_dec = Decimal(str(kit.aliq_irpj or 0.0)) / Decimal("100.0")
            aliq_iss_dec = Decimal(str(kit.aliq_iss or 0.0)) / Decimal("100.0")

            vlt_pis += valor_venda_instalacao * aliq_pis_dec
            vlt_cofins += valor_venda_instalacao * aliq_cofins_dec
            vlt_csll += valor_venda_instalacao * aliq_csll_dec
            vlt_irpj += valor_venda_instalacao * aliq_irpj_dec
            vlt_iss += valor_venda_instalacao * aliq_iss_dec

            # Distribute maintenance taxes
            vlt_pis += valor_venda_manutencao * aliq_pis_dec
            vlt_cofins += valor_venda_manutencao * aliq_cofins_dec
            vlt_csll += valor_venda_manutencao * aliq_csll_dec
            vlt_irpj += valor_venda_manutencao * aliq_irpj_dec
            vlt_iss += valor_venda_manutencao * aliq_iss_dec

            faturamento_total_venda = venda_equipamentos_total + venda_manutencao_total
        else:
            # Locação/Comodato: calculate from aliquots × faturamento
            vlt_pis = faturamento_total_venda * (Decimal(str(kit.aliq_pis or 0)) / Decimal(100))
            vlt_cofins = faturamento_total_venda * (Decimal(str(kit.aliq_cofins or 0)) / Decimal(100))
            vlt_csll = faturamento_total_venda * (Decimal(str(kit.aliq_csll or 0)) / Decimal(100))
            vlt_irpj = faturamento_total_venda * (Decimal(str(kit.aliq_irpj or 0)) / Decimal(100))
            vlt_icms = Decimal("0")  # Locação doesn't apply ICMS on revenue
            if faturamento_separado:
                vlt_iss = (manutencao_mensal + venda_unit_monitoramento) * (Decimal(str(kit.aliq_iss or 0)) / Decimal(100))
            else:
                vlt_iss = faturamento_total_venda * (Decimal(str(kit.aliq_iss or 0)) / Decimal(100))

        vlt_frete_venda = faturamento_total_venda * perc_frete_venda
        vlt_despesas_adm = faturamento_total_venda * perc_despesas_adm
        
        com_destinado = faturamento_total_venda * perc_comissao
        vlt_comissao_dsr = Decimal("0.0")
        vlt_comissao_fgts = Decimal("0.0")
        vlt_comissao_inss = Decimal("0.0")
        vlt_comissao_demais = Decimal("0.0")
        
        if tipo_com == "COMISSAO_POR_DENTRO" and com_destinado > 0:
            fator_total = (Decimal("1") + perc_dsr / Decimal("100")) * (Decimal("1") + (perc_fgts + perc_inss + perc_demais) / Decimal("100"))
            comissao_real = com_destinado / fator_total
            vlt_comissao_dsr = comissao_real * perc_dsr / Decimal("100")
            vlt_comissao_fgts = (comissao_real + vlt_comissao_dsr) * perc_fgts / Decimal("100")
            vlt_comissao_inss = (comissao_real + vlt_comissao_dsr) * perc_inss / Decimal("100")
            vlt_comissao_demais = (comissao_real + vlt_comissao_dsr) * perc_demais / Decimal("100")
            
            soma = comissao_real + vlt_comissao_dsr + vlt_comissao_fgts + vlt_comissao_inss + vlt_comissao_demais
            diff = com_destinado - soma
            comissao_real += diff
            
            vlt_comissao = comissao_real
        else:
            vlt_comissao = com_destinado
            
        if kit.tipo_contrato in ["LOCACAO", "COMODATO"]:
            vlt_despesa_operacional = valor_base_venda * perc_desp_op / Decimal("100")
        else:
            vlt_despesa_operacional = faturamento_total_venda * perc_desp_op / Decimal("100")
        
        if kit.tipo_contrato in ["VENDA_EQUIPAMENTOS", "INSTALACAO"]:
            valor_comissao_locacao = com_destinado
            valor_despesas_adm_locacao = vlt_despesas_adm


        # Aggregate cost breakdown for Fechamento
        custo_equip_total_calc = custo_aquisicao_kit + vlr_instal_calc
        custo_manut_total_calc = vlt_manut if kit.tipo_contrato == "VENDA_EQUIPAMENTOS" else custo_operacional_mensal_kit

        # Target Margin Solver (converts minimum desired margin to minimum factor, price, profit)
        fator_minimo_calculado = None
        valor_venda_minimo = None
        lucro_minimo = None
        margem_minima_resultante = None

        if override_factor is None and getattr(kit, "margem_minima_desejada", None) is not None:
            target_margin = Decimal(str(kit.margem_minima_desejada))
            low = Decimal("0.0")
            high = Decimal(str(kit.fator_margem_locacao or 1.0))
            
            # Binary search
            for _ in range(25):
                mid = (low + high) / 2
                sub_res = self.calculate_financials(kit, tenant_id, override_factor=mid)
                sub_margin = Decimal(str(sub_res["margem_kit_raw"]))
                
                if sub_margin >= target_margin:
                    high = mid
                else:
                    low = mid
            
            best_factor = high
            min_res = self.calculate_financials(kit, tenant_id, override_factor=best_factor)
            
            fator_minimo_calculado = best_factor
            valor_venda_minimo = Decimal(str(min_res["summary"]["valor_mensal_kit"]))
            lucro_minimo = Decimal(str(min_res["summary"]["lucro_mensal_kit"]))
            margem_minima_resultante = Decimal(str(min_res["margem_kit_raw"]))

        # Build comissionamento_detalhado JSON structure
        if kit.tipo_contrato not in ["LOCACAO", "COMODATO"]:
            comissao_venda_origens = [
                {
                    "origem": "Comissão percentual do kit",
                    "base": float(round(faturamento_total_venda, 2)),
                    "regra": f"{float(perc_comissao * 100):.2f}%",
                    "valor_destinado": float(round(com_destinado, 2))
                }
            ]
            
        comissionamento_detalhado = {
            "comissao_venda": comissao_venda_origens,
            "detalhamento_incidencias": {
                "comissao_efetiva": float(round(vlt_comissao, 2)) if kit.tipo_contrato not in ["LOCACAO", "COMODATO"] else float(round(valor_comissao_locacao, 2)),
                "dsr": float(round(vlt_comissao_dsr, 2)) if kit.tipo_contrato not in ["LOCACAO", "COMODATO"] else float(round(vlt_comissao_dsr_loc, 2)),
                "fgts": float(round(vlt_comissao_fgts, 2)) if kit.tipo_contrato not in ["LOCACAO", "COMODATO"] else float(round(vlt_comissao_fgts_loc, 2)),
                "inss": float(round(vlt_comissao_inss, 2)) if kit.tipo_contrato not in ["LOCACAO", "COMODATO"] else float(round(vlt_comissao_inss_loc, 2)),
                "demais": float(round(vlt_comissao_demais, 2)) if kit.tipo_contrato not in ["LOCACAO", "COMODATO"] else float(round(vlt_comissao_demais_loc, 2)),
                "total": float(round(com_destinado, 2)) if kit.tipo_contrato not in ["LOCACAO", "COMODATO"] else float(round(com_destinado_loc, 2))
            }
        }

        return {
            "margem_kit_raw": margem_kit,
            "comissionamento_detalhado": comissionamento_detalhado,
            "summary": {
                "fator_minimo_calculado": round(fator_minimo_calculado, 4) if fator_minimo_calculado is not None else None,
                "valor_venda_minimo": round(valor_venda_minimo, 2) if valor_venda_minimo is not None else None,
                "lucro_minimo": round(lucro_minimo, 2) if lucro_minimo is not None else None,
                "margem_minima_resultante": round(margem_minima_resultante, 2) if margem_minima_resultante is not None else None,
                "prazo_mensalidades": prazo_mensalidades,
                "custo_operacional_mensal_kit": round(custo_operacional_mensal_kit, 2),  # type: ignore
                "custo_aquisicao_kit": round(custo_aquisicao_kit, 2),  # type: ignore
                "custo_aquisicao_produtos": round(custo_aquisicao_produtos, 2),  # type: ignore
                "custo_aquisicao_servicos": round(custo_aquisicao_servicos, 2),  # type: ignore
                "custo_aquisicao_total": round(custo_aquisicao_total, 2),  # type: ignore
                "total_difal_kit": round(total_difal_kit, 2),  # type: ignore
                "total_st_kit": round(total_st_kit, 2),  # type: ignore
                "total_ipi_kit": round(total_ipi_kit, 2),  # type: ignore
                "total_frete_kit": round(total_frete_kit, 2),  # type: ignore
                "total_base_cost_total": round(total_base_cost_kit * Decimal(str(kit.quantidade_kits or 1)), 2),  # type: ignore
                "total_ipi_total": round(total_ipi_kit * Decimal(str(kit.quantidade_kits or 1)), 2),  # type: ignore
                "total_st_total": round(total_st_kit * Decimal(str(kit.quantidade_kits or 1)), 2),  # type: ignore
                "total_difal_total": round(total_difal_kit * Decimal(str(kit.quantidade_kits or 1)), 2),  # type: ignore
                "total_frete_total": round(total_frete_kit * Decimal(str(kit.quantidade_kits or 1)), 2),  # type: ignore
                "custo_total_mensal_kit": round(custo_total_mensal_kit, 2),  # type: ignore
                "tx_locacao": round(tx_locacao, 6),  # type: ignore
                "vlr_instal_calc": round(vlr_instal_calc, 2),  # type: ignore
                "valor_venda_instalacao": round(valor_venda_instalacao, 2),  # type: ignore
                "valor_mensal_locacao_base": round(valor_mensal_locacao_base, 2),  # type: ignore
                "vlt_manut": round(vlt_manut, 2),  # type: ignore
                "valor_base_venda": round(valor_base_venda, 2),  # type: ignore
                "imposto_instalacao": round(locals().get("imposto_instalacao_upfront", Decimal("0.0")), 2),  # type: ignore
                "com_destinado_loc": round(locals().get("com_destinado_loc", Decimal("0.0")), 2),  # type: ignore
                "valor_comissao_locacao": round(locals().get("valor_comissao_locacao", Decimal("0.0")), 2),  # type: ignore
                "valor_despesas_adm_locacao": round(locals().get("valor_despesas_adm_locacao", Decimal("0.0")), 2),  # type: ignore
                "valor_despesa_operacional_loc": round(locals().get("valor_despesa_operacional_loc", Decimal("0.0")), 2),  # type: ignore
                "vlt_comissao_dsr_loc": round(locals().get("vlt_comissao_dsr_loc", Decimal("0.0")), 2),  # type: ignore
                "vlt_comissao_fgts_loc": round(locals().get("vlt_comissao_fgts_loc", Decimal("0.0")), 2),  # type: ignore
                "vlt_comissao_inss_loc": round(locals().get("vlt_comissao_inss_loc", Decimal("0.0")), 2),  # type: ignore
                "vlt_comissao_demais_loc": round(locals().get("vlt_comissao_demais_loc", Decimal("0.0")), 2),  # type: ignore
                "valor_parcela_locacao": round(valor_parcela_locacao, 2),  # type: ignore
                "manutencao_mensal": round(manutencao_mensal, 2),  # type: ignore
                "valor_mensal_antes_impostos": round(valor_mensal_antes_impostos, 2),  # type: ignore
                "aliq_total_impostos": round(aliq_total_impostos * Decimal(100.0), 2),  # type: ignore
                "valor_impostos": round(valor_impostos, 2),  # type: ignore
                "valor_mensal_kit": round(valor_mensal_kit, 2),  # type: ignore
                "receita_liquida_mensal_kit": round(receita_liquida_mensal_kit, 2),  # type: ignore
                "lucro_mensal_kit": round(lucro_mensal_kit, 2),  # type: ignore
                "margem_kit": round(margem_kit, 2),  # type: ignore
                "roi_meses": round(roi_meses, 1),  # type: ignore
                "roi_equipamento_meses": round(roi_equipamento_meses, 2), # type: ignore
                "investimento_total": round(investimento_total, 2), # type: ignore
                "roi_denominador": round(roi_denominador, 2), # type: ignore
                "margem_lucro_mensal_pos_payback": round((roi_denominador / valor_mensal_kit) * Decimal(100.0), 2) if valor_mensal_kit > 0 else Decimal("0.00"), # type: ignore
                "imposto_equip_loc": round(locals().get("imposto_equip_loc", Decimal("0.0")), 2), # type: ignore
                "credito_icms_compra_total": round(credito_icms_compra_total, 2), # type: ignore
                # New granular fields
                "venda_equipamentos_total": round(venda_equipamentos_total, 2), # type: ignore
                "lucro_equipamentos": round(lucro_equipamentos, 2), # type: ignore
                "margem_equipamentos": round(margem_equipamentos, 2), # type: ignore
                "venda_manutencao_total": round(venda_manutencao_total, 2), # type: ignore
                "lucro_manutencao": round(lucro_manutencao, 2), # type: ignore
                "margem_manutencao": round(margem_manutencao, 2), # type: ignore
                
                "venda_unit_monitoramento": round(locals().get("venda_unit_monitoramento", Decimal("0.0")), 2),  # type: ignore
                "custo_monitoramento_unitario": round(locals().get("custo_monitoramento_unitario", Decimal("0.0")), 2),  # type: ignore
                "receita_total_monitoramento": round(locals().get("receita_total_monitoramento", Decimal("0.0")), 2),  # type: ignore
                "custo_total_monitoramento": round(locals().get("custo_total_monitoramento", Decimal("0.0")), 2),  # type: ignore
                "lucro_total_monitoramento": round(locals().get("lucro_total_monitoramento", Decimal("0.0")), 2),  # type: ignore
                "custo_mensal_bloco_7": round(locals().get("custo_mensal_bloco_7", Decimal("0.0")), 2),  # type: ignore
                # Granular tax/expense breakdown for Fechamento de Venda
                "faturamento_total_venda": round(faturamento_total_venda, 2), # type: ignore
                "vlt_pis": round(vlt_pis, 2), # type: ignore
                "vlt_cofins": round(vlt_cofins, 2), # type: ignore
                "vlt_csll": round(vlt_csll, 2), # type: ignore
                "vlt_irpj": round(vlt_irpj, 2), # type: ignore
                "vlt_icms": round(vlt_icms, 2), # type: ignore
                "vlt_iss": round(vlt_iss, 2), # type: ignore
                "vlt_frete_venda": round(vlt_frete_venda, 2), # type: ignore
                "vlt_despesas_adm": round(vlt_despesas_adm, 2), # type: ignore
                "vlt_comissao": round(vlt_comissao, 2), # type: ignore
                "vlt_comissao_dsr": round(locals().get("vlt_comissao_dsr", Decimal("0.0")), 2),
                "vlt_comissao_fgts": round(locals().get("vlt_comissao_fgts", Decimal("0.0")), 2),
                "vlt_comissao_inss": round(locals().get("vlt_comissao_inss", Decimal("0.0")), 2),
                "vlt_comissao_demais": round(locals().get("vlt_comissao_demais", Decimal("0.0")), 2),
                "vlt_despesa_operacional": round(locals().get("vlt_despesa_operacional", Decimal("0.0")), 2),
                "custo_equip_total_calc": round(custo_equip_total_calc, 2), # type: ignore
                "custo_manut_total_calc": round(custo_manut_total_calc, 2), # type: ignore
                # Informativo (Bloco 4 - Comodato/Locação, sem interferir no cálculo do contrato)
                "info_venda_equip_bloco4": round(info_venda_equip_bloco4, 2), # type: ignore
                "info_impostos_venda_equip_bloco4": round(info_impostos_venda_equip_bloco4, 2), # type: ignore
                "info_lucro_equip_bloco4": round(info_venda_equip_bloco4 - custo_aquisicao_kit - info_impostos_venda_equip_bloco4 + credito_icms_compra_total, 2), # type: ignore
                "info_margem_equip_bloco4": round(((info_venda_equip_bloco4 - custo_aquisicao_kit - info_impostos_venda_equip_bloco4 + credito_icms_compra_total) / info_venda_equip_bloco4 * Decimal(100.0)) if info_venda_equip_bloco4 > 0 else Decimal("0.0"), 2), # type: ignore
                "info_pis_equip_bloco4": round(info_pis_equip_bloco4, 2), # type: ignore
                "info_cofins_equip_bloco4": round(info_cofins_equip_bloco4, 2), # type: ignore
                "info_csll_equip_bloco4": round(info_csll_equip_bloco4, 2), # type: ignore
                "info_irpj_equip_bloco4": round(info_irpj_equip_bloco4, 2), # type: ignore
                "info_icms_equip_bloco4": round(info_icms_equip_bloco4, 2), # type: ignore
                "info_iss_equip_bloco4": round(info_iss_equip_bloco4, 2), # type: ignore
            },
            "item_summaries": item_summaries,
            "cost_summaries": cost_summaries
        }

    def list_kits(self, tenant_id: str, company_id: Any, sales_budget_id: Optional[str] = None, tipo_contrato: Optional[str] = None, current_user: Optional[any] = None, sales_team_id: Optional[Any] = None, ignore_erp_filter: bool = False):
        from sqlalchemy.orm import joinedload
        from src.modules.opportunity_kits.models import OpportunityKitSalesTeam
        from uuid import UUID
        
        if isinstance(company_id, str):
            try:
                company_id = UUID(company_id)
            except ValueError:
                pass
                
        query = self.db.query(OpportunityKit).options(
            joinedload(OpportunityKit.sales_teams).joinedload(OpportunityKitSalesTeam.sales_team)
        ).filter(
            OpportunityKit.tenant_id == tenant_id,
            OpportunityKit.company_id == company_id,
            OpportunityKit.sales_budget_id == None,
            OpportunityKit.sales_proposal_id == None,
            OpportunityKit.licitacao_id == None,
            OpportunityKit.is_express_exclusive == False,
        )
        if tipo_contrato:
            query = query.filter(OpportunityKit.tipo_contrato == tipo_contrato)

        if sales_team_id:
            from sqlalchemy import exists, and_
            st_uuid = None
            if isinstance(sales_team_id, str):
                try:
                    st_uuid = UUID(sales_team_id)
                except ValueError:
                    st_uuid = None
            elif isinstance(sales_team_id, UUID):
                st_uuid = sales_team_id
            
            if st_uuid:
                public_cond = ~exists().where(OpportunityKitSalesTeam.opportunity_kit_id == OpportunityKit.id)
                match_team_cond = exists().where(
                    and_(
                        OpportunityKitSalesTeam.opportunity_kit_id == OpportunityKit.id,
                        OpportunityKitSalesTeam.sales_team_id == st_uuid
                    )
                )
                query = query.filter(public_cond | match_team_cond)

                # Regra: Se a equipe utiliza apenas itens ERP, o kit não pode conter itens sem correlação ERP (exceto na tela de Oportunidades quando ignore_erp_filter=True)
                if not ignore_erp_filter:
                    from src.modules.companies.models import SalesTeam
                    team = self.db.query(SalesTeam).filter(SalesTeam.id == st_uuid).first()
                    if team and getattr(team, "utiliza_apenas_itens_erp", False):
                        from src.modules.opportunity_kits.models import OpportunityKitItem
                        from src.modules.products.models import ProductInsideStock, Product
                        unlinked_item_exists = exists().where(
                            and_(
                                OpportunityKitItem.kit_id == OpportunityKit.id,
                                OpportunityKitItem.product_id != None,
                                ~exists().where(ProductInsideStock.product_id == OpportunityKitItem.product_id),
                                ~exists().where(
                                    and_(
                                        Product.id == OpportunityKitItem.product_id,
                                        Product.codigo_service != None
                                    )
                                )
                            )
                        )
                        query = query.filter(~unlinked_item_exists)

        if current_user:
            from src.modules.users.models import UserRoleEnum
            from src.modules.companies.models import SalesTeamMember, SalesTeam
            from sqlalchemy import exists, and_
            
            is_admin = any(r.role == UserRoleEnum.ADMIN for r in getattr(current_user, "roles", []))
            if not is_admin:
                user_team_ids = [r[0] for r in self.db.query(SalesTeamMember.sales_team_id).join(
                    SalesTeam, SalesTeam.id == SalesTeamMember.sales_team_id
                ).filter(
                    SalesTeamMember.user_id == current_user.id,
                    SalesTeam.company_id == company_id,
                    SalesTeam.ativo == True
                ).all()]
                
                public_cond = ~exists().where(OpportunityKitSalesTeam.opportunity_kit_id == OpportunityKit.id)
                if user_team_ids:
                    match_cond = exists().where(
                        and_(
                            OpportunityKitSalesTeam.opportunity_kit_id == OpportunityKit.id,
                            OpportunityKitSalesTeam.sales_team_id.in_(user_team_ids)
                        )
                    )
                    visibility_cond = (public_cond | match_cond)
                else:
                    visibility_cond = public_cond
                
                query = query.filter(visibility_cond)
            
        kits = query.order_by(OpportunityKit.updated_at.desc(), OpportunityKit.created_at.desc()).all()
        
        # Compute dynamic financials
        for kit in kits:
            fin = self.calculate_financials(kit, tenant_id, sales_budget_id=sales_budget_id)
            kit.summary = fin["summary"]
            kit.item_summaries = fin["item_summaries"]
        return kits

    def get_kit(self, kit_id: str, tenant_id: str, company_id: Optional[str] = None, sales_budget_id: Optional[str] = None, sales_proposal_id: Optional[str] = None):
        from sqlalchemy.orm import joinedload
        from src.modules.opportunity_kits.models import OpportunityKitSalesTeam
        query = self.db.query(OpportunityKit).options(
            joinedload(OpportunityKit.sales_teams).joinedload(OpportunityKitSalesTeam.sales_team)
        ).filter(
            OpportunityKit.id == kit_id,
            OpportunityKit.tenant_id == tenant_id
        )
        if company_id:
            query = query.filter(OpportunityKit.company_id == company_id)
        kit = query.first()
        if kit:
            fin = self.calculate_financials(kit, tenant_id, sales_budget_id=sales_budget_id, sales_proposal_id=sales_proposal_id)
            kit.summary = fin["summary"]
            kit.item_summaries = fin["item_summaries"]
        return kit

    def _populate_kit_financial_columns(self, kit: OpportunityKit, fin: dict):
        summary = fin.get("summary", {})
        prazo_mensalidades = Decimal(str(summary.get("prazo_mensalidades") or 0))
        valor_mensal_kit = Decimal(str(summary.get("valor_mensal_kit") or 0))
        vlr_instal_calc = Decimal(str(summary.get("vlr_instal_calc") or 0))
        lucro_mensal_kit = Decimal(str(summary.get("lucro_mensal_kit") or 0))
        imposto_instalacao = Decimal(str(summary.get("imposto_instalacao") or 0))
        perc_comissao = Decimal(str(getattr(kit, "perc_comissao", 0) or 0))
        quantidade_kits = Decimal(str(getattr(kit, "quantidade_kits", 1) or 1))

        if kit.tipo_contrato in ["VENDA_EQUIPAMENTOS", "INSTALACAO"]:
            venda_total = valor_mensal_kit * quantidade_kits
            lucro_estimado = lucro_mensal_kit * quantidade_kits
        else:
            venda_total = (valor_mensal_kit * prazo_mensalidades + vlr_instal_calc) * quantidade_kits
            lucro_estimado = (
                lucro_mensal_kit * prazo_mensalidades + 
                (vlr_instal_calc - imposto_instalacao - (vlr_instal_calc * perc_comissao / Decimal(100.0)))
            ) * quantidade_kits
            
        custo_total = venda_total - lucro_estimado
        margem_geral = (lucro_estimado / venda_total * Decimal(100.0)) if venda_total > 0 else Decimal("0.0")
        venda_unitario = venda_total / quantidade_kits if quantidade_kits > 0 else Decimal("0.0")
        custo_unitario = custo_total / quantidade_kits if quantidade_kits > 0 else Decimal("0.0")

        summary["venda_total"] = round(venda_total, 2)
        summary["custo_total"] = round(custo_total, 2)
        summary["lucro_estimado"] = round(lucro_estimado, 2)
        summary["margem_geral"] = round(margem_geral, 2)
        summary["venda_unitario"] = round(venda_unitario, 2)
        summary["custo_unitario"] = round(custo_unitario, 2)

        kit.venda_total = round(venda_total, 2)
        kit.custo_total = round(custo_total, 2)
        kit.lucro_estimado = round(lucro_estimado, 2)
        kit.margem_geral = round(margem_geral, 2)
        kit.venda_unitario = round(venda_unitario, 2)
        kit.custo_unitario = round(custo_unitario, 2)

    def create_kit(self, tenant_id: str, company_id: str, data: OpportunityKitCreate, current_user: Optional[any] = None) -> OpportunityKit:
        if data.prazo_instalacao_meses > data.prazo_contrato_meses:
            raise ValueError("Prazo de instalação não pode ser maior que o prazo do contrato.")
            
        qty_kits = data.quantidade_kits
        if data.licitacao_item_id:
            from src.modules.licitacoes.models import LicitacaoItem
            lic_item = self.db.query(LicitacaoItem).filter(LicitacaoItem.id == data.licitacao_item_id).first()
            if lic_item:
                qty_kits = int(lic_item.quantidade_total)

        # Default taxes and parameters to database company parameters if not specified or passed as 0
        from src.modules.companies.models import CompanySalesParameter
        sales_params = self.db.query(CompanySalesParameter).filter(CompanySalesParameter.company_id == company_id).first()
        
        # Suffix mapping based on tipo_contrato
        suffix = "locacao"
        if data.tipo_contrato == "COMODATO":
            suffix = "comodato"
        elif data.tipo_contrato in ("VENDA_EQUIPAMENTOS", "INSTALACAO"):
            suffix = "venda"
            
        def pick_param(base: str, passed_val) -> float:
            val = float(passed_val) if passed_val is not None else 0.0
            if val > 0.0:
                return val
            if not sales_params:
                return 0.0
            # Try specific suffix field first
            specific_field = f"{base}_{suffix}"
            specific_val = getattr(sales_params, specific_field, None)
            if specific_val is not None and float(specific_val) > 0.0:
                return float(specific_val)
            # Fallback to generic base field
            generic_val = getattr(sales_params, base, 0.0)
            return float(generic_val or 0.0)

        aliq_pis = pick_param("pis", data.aliq_pis)
        aliq_cofins = pick_param("cofins", data.aliq_cofins)
        aliq_csll = pick_param("csll", data.aliq_csll)
        aliq_irpj = pick_param("irpj", data.aliq_irpj)
        aliq_iss = pick_param("iss", data.aliq_iss)
        aliq_icms = pick_param("icms_interno", data.aliq_icms)
        perc_despesas_adm = pick_param("despesa_administrativa", data.perc_despesas_adm)
        perc_comissao = pick_param("comissionamento", data.perc_comissao)
        perc_frete_venda = pick_param("frete_venda_padrao", data.perc_frete_venda)

        # Resolve Commercial Policy and effective factors
        from src.modules.professionals.models import Professional
        from src.modules.companies.models import CommercialPolicy, CommercialPolicyRole

        professional = self.db.query(Professional).filter(
            Professional.user_id == current_user.id,
            Professional.tenant_id == tenant_id
        ).first() if current_user else None

        user_policies = []
        if professional and professional.role_id:
            user_policies = self.db.query(CommercialPolicy).join(
                CommercialPolicyRole,
                CommercialPolicyRole.policy_id == CommercialPolicy.id
            ).filter(
                CommercialPolicy.company_id == company_id,
                CommercialPolicy.ativo.is_(True),
                CommercialPolicyRole.role_id == professional.role_id
            ).all()

        default_policy = None
        min_allowed = None
        if user_policies:
            default_policy = next((p for p in user_policies if p.is_default), user_policies[0])
            min_allowed = min(p.fator_limite for p in user_policies)
        else:
            default_policy = self.db.query(CommercialPolicy).filter(
                CommercialPolicy.company_id == company_id,
                CommercialPolicy.ativo.is_(True),
                CommercialPolicy.is_default.is_(True)
            ).first()
            if default_policy:
                min_allowed = default_policy.fator_limite

        # Determine effective default factor (from company parameters or policy)
        mkp_padrao_val = getattr(sales_params, f"mkp_padrao_{suffix}", None) or getattr(sales_params, "mkp_padrao", 0.0) or 0.0
        mkp_padrao = Decimal(str(mkp_padrao_val))
        if mkp_padrao > 0:
            effective_default_factor = max(mkp_padrao, min_allowed) if min_allowed is not None else mkp_padrao
        elif min_allowed is not None:
            effective_default_factor = min_allowed
        else:
            effective_default_factor = Decimal("1.0")

        # Resolve factor: default/blank values are initialized to effective_default_factor, custom values are validated
        def resolve_factor(passed_val: Optional[Decimal]) -> Decimal:
            if passed_val is None or Decimal(str(passed_val)) <= Decimal("1.0"):
                return effective_default_factor
            val = Decimal(str(passed_val))
            if min_allowed is not None and val < min_allowed:
                raise ValueError(f"Fator {val} está abaixo do limite permitido da sua política comercial (Mínimo: {min_allowed}).")
            return val

        fator_margem_locacao = resolve_factor(data.fator_margem_locacao)
        fator_margem_servicos_produtos = resolve_factor(data.fator_margem_servicos_produtos)
        fator_margem_instalacao = resolve_factor(data.fator_margem_instalacao)
        fator_margem_manutencao = resolve_factor(data.fator_margem_manutencao)
        fator_monitoramento = resolve_factor(data.fator_monitoramento)

        # Policy defaults for financial commissions and expenses
        selected_policy_id = data.commercial_policy_id or (default_policy.id if default_policy else None)
        active_policy = default_policy
        if data.commercial_policy_id:
            active_policy = self.db.query(CommercialPolicy).filter(CommercialPolicy.id == data.commercial_policy_id).first() or default_policy

        perc_comissao_val = data.perc_comissao
        perc_despesa_op_val = data.perc_despesa_operacional
        tipo_comiss_val = data.tipo_comissionamento
        perc_dsr_val = data.perc_dsr
        perc_fgts_val = data.perc_fgts
        perc_inss_val = data.perc_inss
        perc_demais_val = data.perc_demais_incidencias
        taxa_manut_anual_val = data.taxa_manutencao_anual

        if active_policy:
            if perc_comissao_val == 0.0 or perc_comissao_val is None:
                perc_comissao_val = active_policy.comissao_percentual
            if perc_despesa_op_val == 0.0 or perc_despesa_op_val is None:
                perc_despesa_op_val = active_policy.despesa_operacional_percentual
            if tipo_comiss_val == "TRADICIONAL" or not tipo_comiss_val:
                tipo_comiss_val = active_policy.tipo_comissionamento or "TRADICIONAL"
            if perc_dsr_val == 0.0 or perc_dsr_val is None:
                perc_dsr_val = active_policy.dsr_percentual
            if perc_fgts_val == 0.0 or perc_fgts_val is None:
                perc_fgts_val = active_policy.fgts_percentual
            if perc_inss_val == 0.0 or perc_inss_val is None:
                perc_inss_val = active_policy.inss_percentual
            if perc_demais_val == 0.0 or perc_demais_val is None:
                perc_demais_val = active_policy.demais_incidencias_percentual
            if (taxa_manut_anual_val == 0.0 or taxa_manut_anual_val is None) and active_policy.manutencao_ano_percentual:
                taxa_manut_anual_val = active_policy.manutencao_ano_percentual

        kit = OpportunityKit(
            tenant_id=tenant_id,
            company_id=company_id,
            sales_budget_id=data.sales_budget_id,
            licitacao_id=data.licitacao_id,
            licitacao_item_id=data.licitacao_item_id,
            is_express_exclusive=bool(getattr(data, "is_express_exclusive", False) or data.sales_budget_id is not None),
            nome_kit=data.nome_kit,
            descricao_kit=data.descricao_kit,
            quantidade_kits=qty_kits,
            tipo_contrato=data.tipo_contrato,
            tipo_precificacao=getattr(data, "tipo_precificacao", "DINAMICO_CUSTO") or "DINAMICO_CUSTO",
            valor_venda_fixo=getattr(data, "valor_venda_fixo", None),
            valor_locacao_mensal_fixo=getattr(data, "valor_locacao_mensal_fixo", None),
            prazo_contrato_meses=data.prazo_contrato_meses,
            prazo_instalacao_meses=data.prazo_instalacao_meses,
            fator_margem_locacao=fator_margem_locacao,
            fator_margem_servicos_produtos=fator_margem_servicos_produtos,
            fator_margem_instalacao=fator_margem_instalacao,
            fator_margem_manutencao=fator_margem_manutencao,
            taxa_juros_mensal=data.taxa_juros_mensal,
            taxa_manutencao_anual=taxa_manut_anual_val,
            instalacao_inclusa=data.instalacao_inclusa,
            percentual_instalacao=data.percentual_instalacao,
            manutencao_inclusa=data.manutencao_inclusa,
            fator_manutencao=data.fator_manutencao,
            havera_manutencao=data.havera_manutencao,
            qtd_meses_manutencao=data.qtd_meses_manutencao,
            perc_frete_venda=perc_frete_venda,
            perc_despesas_adm=perc_despesas_adm,
            perc_comissao=perc_comissao_val,
            tipo_comissionamento=tipo_comiss_val,
            perc_dsr=perc_dsr_val,
            perc_fgts=perc_fgts_val,
            perc_inss=perc_inss_val,
            perc_demais_incidencias=perc_demais_val,
            perc_despesa_operacional=perc_despesa_op_val,
            custo_monitoramento_unitario=data.custo_monitoramento_unitario,
            fator_monitoramento=fator_monitoramento,
            aliq_pis=aliq_pis,
            aliq_cofins=aliq_cofins,
            aliq_csll=aliq_csll,
            aliq_irpj=aliq_irpj,
            aliq_iss=aliq_iss,
            aliq_icms=aliq_icms,
            faturamento_servico_separado=data.faturamento_servico_separado,
            custo_manut_mensal_kit=data.custo_manut_mensal_kit,
            custo_suporte_mensal_kit=data.custo_suporte_mensal_kit,
            custo_seguro_mensal_kit=data.custo_seguro_mensal_kit,
            custo_logistica_mensal_kit=data.custo_logistica_mensal_kit,
            custo_software_mensal_kit=data.custo_software_mensal_kit,
            custo_itens_acessorios_mensal_kit=data.custo_itens_acessorios_mensal_kit,
            margem_minima_desejada=data.margem_minima_desejada,
            commercial_policy_id=selected_policy_id
        )
        self.db.add(kit)
        self.db.flush()

        # Handle Sales Teams associations
        sales_team_ids = []
        if data.sales_budget_id is not None or getattr(data, "is_express_exclusive", False):
            sales_team_ids = []
        else:
            from src.modules.companies.models import SalesTeamMember, SalesTeam
            from src.modules.users.models import UserRoleEnum
            
            is_admin = False
            if current_user:
                is_admin = any(r.role == UserRoleEnum.ADMIN for r in current_user.roles)
            
            if current_user and not is_admin:
                user_team_ids = [r[0] for r in self.db.query(SalesTeamMember.sales_team_id).join(
                    SalesTeam, SalesTeam.id == SalesTeamMember.sales_team_id
                ).filter(
                    SalesTeamMember.user_id == current_user.id,
                    SalesTeam.company_id == company_id,
                    SalesTeam.ativo == True
                ).all()]
                
                sales_team_ids = []
                if data.sales_teams:
                    for tid in data.sales_teams:
                        if tid not in user_team_ids:
                            raise ValueError("Você não tem permissão para associar este kit a uma equipe à qual não pertence.")
                    sales_team_ids = data.sales_teams
            else:
                sales_team_ids = []
                if data.sales_teams:
                    active_company_teams = [r[0] for r in self.db.query(SalesTeam.id).filter(
                        SalesTeam.company_id == company_id,
                        SalesTeam.ativo == True
                    ).all()]
                    for tid in data.sales_teams:
                        if tid not in active_company_teams:
                            raise ValueError(f"Equipe de vendas {tid} não encontrada ou inativa nesta empresa.")
                    sales_team_ids = data.sales_teams

        from src.modules.opportunity_kits.models import OpportunityKitSalesTeam
        for tid in sales_team_ids:
            link = OpportunityKitSalesTeam(
                opportunity_kit_id=kit.id,
                sales_team_id=tid
            )
            self.db.add(link)

        for item_data in data.items:
            item = OpportunityKitItem(
                kit_id=kit.id,
                tipo_item=item_data.tipo_item,
                product_id=item_data.product_id,
                own_service_id=item_data.own_service_id,
                hst_service_id=getattr(item_data, "hst_service_id", None),
                descricao_item=item_data.descricao_item,
                quantidade_no_kit=item_data.quantidade_no_kit
            )
            self.db.add(item)
            
        for cost_data in data.costs:
            cost = OpportunityKitCost(
                kit_id=kit.id,
                tipo_item=cost_data.tipo_item,
                forma_execucao=cost_data.forma_execucao,
                own_service_id=cost_data.own_service_id,
                product_id=cost_data.product_id,
                tipo_custo=cost_data.tipo_custo,
                quantidade=cost_data.quantidade,
                valor_unitario=cost_data.valor_unitario
            )
            self.db.add(cost)

        for mcost_data in getattr(data, "monthly_costs", []):
            from src.modules.opportunity_kits.models import OpportunityKitMonthlyCost
            mcost = OpportunityKitMonthlyCost(
                kit_id=kit.id,
                servico=mcost_data.servico,
                tipo_custo=mcost_data.tipo_custo,
                quantidade=mcost_data.quantidade,
                valor_unitario=mcost_data.valor_unitario
            )
            self.db.add(mcost)
            
        self.db.flush()
        self.db.refresh(kit)

        # Calculate financials to validate and populate minimum columns before committing
        fin = self.calculate_financials(kit, tenant_id)
        current_margin = Decimal(str(fin["margem_kit_raw"]))
        kit.comissionamento_detalhado = fin.get("comissionamento_detalhado")
        self._populate_kit_financial_columns(kit, fin)
        
        if kit.margem_minima_desejada is not None:
            if Decimal(str(kit.margem_minima_desejada)) > current_margin:
                raise ValueError("A margem mínima desejada não pode ser maior que a margem atual do Kit.")
            
            kit.fator_minimo_calculado = fin["summary"].get("fator_minimo_calculado")
            kit.valor_venda_minimo = fin["summary"].get("valor_venda_minimo")
            kit.lucro_minimo = fin["summary"].get("lucro_minimo")
            kit.margem_minima_resultante = fin["summary"].get("margem_minima_resultante")
            
        self.db.commit()

        self.db.refresh(kit)
        if kit.licitacao_id:
            try:
                from src.modules.licitacoes.service import LicitacaoService
                LicitacaoService.recalculate_licitacao(self.db, tenant_id, kit.licitacao_id)
            except Exception:
                pass
        fin = self.calculate_financials(kit, tenant_id)
        self._populate_kit_financial_columns(kit, fin)
        kit.summary = fin["summary"]
        kit.item_summaries = fin["item_summaries"]
        return kit

    def clone_kit(
        self, 
        source_kit_id: str, 
        tenant_id: str, 
        company_id: str, 
        sales_budget_id: Optional[str] = None, 
        sales_proposal_id: Optional[str] = None,
        licitacao_id: Optional[str] = None,
        licitacao_item_id: Optional[str] = None,
        new_name: Optional[str] = None
    ) -> OpportunityKit:
        """Creates a deep copy of an OpportunityKit and its child entities (items, costs, monthly_costs, sales_teams)
        bound to a specific sales_budget_id, sales_proposal_id, or licitacao_id.
        """
        source_kit = self.get_kit(source_kit_id, tenant_id, company_id)
        if not source_kit:
            raise ValueError("Kit de origem não encontrado.")

        import uuid
        from src.modules.opportunity_kits.models import (
            OpportunityKit, OpportunityKitItem, OpportunityKitCost,
            OpportunityKitMonthlyCost, OpportunityKitSalesTeam
        )

        new_kit = OpportunityKit(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            company_id=source_kit.company_id,
            sales_budget_id=UUID(str(sales_budget_id)) if sales_budget_id else None,
            sales_proposal_id=UUID(str(sales_proposal_id)) if sales_proposal_id else None,
            licitacao_id=UUID(str(licitacao_id)) if licitacao_id else None,
            licitacao_item_id=UUID(str(licitacao_item_id)) if licitacao_item_id else None,
            commercial_policy_id=source_kit.commercial_policy_id,
            comissionamento_detalhado=source_kit.comissionamento_detalhado,
            nome_kit=new_name or source_kit.nome_kit,
            descricao_kit=source_kit.descricao_kit,
            codigo_service=getattr(source_kit, "codigo_service", None),
            ativo=getattr(source_kit, "ativo", True),
            is_express_exclusive=bool(sales_budget_id is not None or getattr(source_kit, "is_express_exclusive", False)),
            quantidade_kits=source_kit.quantidade_kits,
            tipo_contrato=source_kit.tipo_contrato,
            tipo_precificacao=getattr(source_kit, "tipo_precificacao", "DINAMICO_CUSTO") or "DINAMICO_CUSTO",
            valor_venda_fixo=getattr(source_kit, "valor_venda_fixo", None),
            valor_locacao_mensal_fixo=getattr(source_kit, "valor_locacao_mensal_fixo", None),
            considerar_st_ou_difal=source_kit.considerar_st_ou_difal,
            forma_execucao=source_kit.forma_execucao,
            prazo_contrato_meses=source_kit.prazo_contrato_meses,
            prazo_instalacao_meses=source_kit.prazo_instalacao_meses,
            fator_margem_locacao=source_kit.fator_margem_locacao,
            taxa_juros_mensal=source_kit.taxa_juros_mensal,
            taxa_manutencao_anual=source_kit.taxa_manutencao_anual,
            instalacao_inclusa=source_kit.instalacao_inclusa,
            percentual_instalacao=source_kit.percentual_instalacao,
            manutencao_inclusa=source_kit.manutencao_inclusa,
            fator_manutencao=source_kit.fator_manutencao,
            fator_margem_instalacao=source_kit.fator_margem_instalacao,
            fator_margem_manutencao=source_kit.fator_margem_manutencao,
            fator_margem_servicos_produtos=source_kit.fator_margem_servicos_produtos,
            havera_manutencao=source_kit.havera_manutencao,
            qtd_meses_manutencao=source_kit.qtd_meses_manutencao,
            faturamento_servico_separado=source_kit.faturamento_servico_separado,
            custo_monitoramento_unitario=source_kit.custo_monitoramento_unitario,
            fator_monitoramento=source_kit.fator_monitoramento,
            aliq_pis=source_kit.aliq_pis,
            aliq_cofins=source_kit.aliq_cofins,
            aliq_csll=source_kit.aliq_csll,
            aliq_irpj=source_kit.aliq_irpj,
            aliq_iss=source_kit.aliq_iss,
            aliq_icms=source_kit.aliq_icms,
            perc_frete_venda=source_kit.perc_frete_venda,
            perc_despesas_adm=source_kit.perc_despesas_adm,
            perc_comissao=source_kit.perc_comissao,
            tipo_comissionamento=source_kit.tipo_comissionamento,
            perc_dsr=source_kit.perc_dsr,
            perc_fgts=source_kit.perc_fgts,
            perc_inss=source_kit.perc_inss,
            perc_demais_incidencias=source_kit.perc_demais_incidencias,
            perc_despesa_operacional=source_kit.perc_despesa_operacional,
            custo_manut_mensal_kit=source_kit.custo_manut_mensal_kit,
            custo_suporte_mensal_kit=source_kit.custo_suporte_mensal_kit,
            custo_seguro_mensal_kit=source_kit.custo_seguro_mensal_kit,
            custo_logistica_mensal_kit=source_kit.custo_logistica_mensal_kit,
            custo_software_mensal_kit=source_kit.custo_software_mensal_kit,
            custo_itens_acessorios_mensal_kit=source_kit.custo_itens_acessorios_mensal_kit,
            margem_minima_desejada=source_kit.margem_minima_desejada,
            fator_minimo_calculado=source_kit.fator_minimo_calculado,
            valor_venda_minimo=source_kit.valor_venda_minimo,
            lucro_minimo=source_kit.lucro_minimo,
            margem_minima_resultante=source_kit.margem_minima_resultante,
            custo_total=source_kit.custo_total,
            venda_total=source_kit.venda_total,
            lucro_estimado=source_kit.lucro_estimado,
            margem_geral=source_kit.margem_geral,
            custo_unitario=source_kit.custo_unitario,
            venda_unitario=source_kit.venda_unitario,
        )
        self.db.add(new_kit)

        # Clone items
        for item in source_kit.items:
            self.db.add(OpportunityKitItem(
                kit_id=new_kit.id,
                tipo_item=item.tipo_item,
                product_id=item.product_id,
                own_service_id=item.own_service_id,
                hst_service_id=getattr(item, "hst_service_id", None),
                descricao_item=item.descricao_item,
                quantidade_no_kit=item.quantidade_no_kit
            ))

        # Clone costs (block 6)
        for cost in source_kit.costs:
            self.db.add(OpportunityKitCost(
                kit_id=new_kit.id,
                tipo_item=cost.tipo_item,
                forma_execucao=cost.forma_execucao,
                own_service_id=cost.own_service_id,
                product_id=cost.product_id,
                tipo_custo=cost.tipo_custo,
                quantidade=cost.quantidade,
                valor_unitario=cost.valor_unitario
            ))

        # Clone monthly costs (block 7)
        for mcost in getattr(source_kit, "monthly_costs", []):
            self.db.add(OpportunityKitMonthlyCost(
                kit_id=new_kit.id,
                servico=mcost.servico,
                tipo_custo=mcost.tipo_custo,
                quantidade=mcost.quantidade,
                valor_unitario=mcost.valor_unitario
            ))

        # Clone sales teams
        for link in source_kit.sales_teams:
            self.db.add(OpportunityKitSalesTeam(
                opportunity_kit_id=new_kit.id,
                sales_team_id=link.sales_team_id
            ))

        self.db.flush()
        fin = self.calculate_financials(new_kit, tenant_id)
        self._populate_kit_financial_columns(new_kit, fin)
        self.db.commit()
        self.db.refresh(new_kit)
        if new_kit.licitacao_id:
            try:
                from src.modules.licitacoes.service import LicitacaoService
                LicitacaoService.recalculate_licitacao(self.db, tenant_id, new_kit.licitacao_id)
            except Exception:
                pass

        fin = self.calculate_financials(new_kit, tenant_id)
        self._populate_kit_financial_columns(new_kit, fin)
        new_kit.summary = fin["summary"]
        new_kit.item_summaries = fin["item_summaries"]
        return new_kit

    def update_kit(
        self, 
        kit_id: str, 
        tenant_id: str, 
        data: OpportunityKitUpdate, 
        company_id: Optional[str] = None, 
        current_user: Optional[any] = None,
        sales_budget_id: Optional[str] = None,
        sales_proposal_id: Optional[str] = None
    ) -> OpportunityKit:
        kit = self.get_kit(kit_id, tenant_id, company_id)
        if not kit:
            return None

        # Serialize concurrent updates to the same kit row to prevent duplicate items
        self.db.query(OpportunityKit.id).filter(OpportunityKit.id == kit.id).with_for_update().first()
            
        # Check if updating a global catalog kit from an opportunity context
        is_global = (kit.sales_budget_id is None and kit.sales_proposal_id is None and kit.licitacao_id is None)
        if is_global and (sales_proposal_id or sales_budget_id):
            cloned = self.clone_kit(
                source_kit_id=str(kit.id),
                tenant_id=tenant_id,
                company_id=company_id or str(kit.company_id),
                sales_proposal_id=sales_proposal_id,
                sales_budget_id=sales_budget_id
            )
            if sales_proposal_id:
                from src.modules.sales_proposals.models import SalesProposalKit
                from uuid import UUID
                prop_kit = self.db.query(SalesProposalKit).filter_by(
                    proposal_id=UUID(sales_proposal_id),
                    opportunity_kit_id=kit.id
                ).first()
                if prop_kit:
                    prop_kit.opportunity_kit_id = cloned.id
                    self.db.flush()
            kit = cloned
            
        update_data = data.model_dump(exclude_unset=True)
        
        sales_teams_data = update_data.pop("sales_teams", None)
        if sales_teams_data is not None:
            from src.modules.opportunity_kits.models import OpportunityKitSalesTeam
            self.db.query(OpportunityKitSalesTeam).filter(OpportunityKitSalesTeam.opportunity_kit_id == kit.id).delete()
            self.db.flush()
            
            if kit.sales_budget_id is not None:
                sales_team_ids = []
            else:
                from src.modules.companies.models import SalesTeamMember, SalesTeam
                from src.modules.users.models import UserRoleEnum
                
                is_admin = False
                if current_user:
                    is_admin = any(r.role == UserRoleEnum.ADMIN for r in current_user.roles)
                
                comp_id = company_id or str(kit.company_id)
                if current_user and not is_admin:
                    user_team_ids = [r[0] for r in self.db.query(SalesTeamMember.sales_team_id).join(
                        SalesTeam, SalesTeam.id == SalesTeamMember.sales_team_id
                    ).filter(
                        SalesTeamMember.user_id == current_user.id,
                        SalesTeam.company_id == comp_id,
                        SalesTeam.ativo == True
                    ).all()]
                    
                    sales_team_ids = []
                    if sales_teams_data:
                        for tid in sales_teams_data:
                            if tid not in user_team_ids:
                                raise ValueError("Você não tem permissão para associar este kit a uma equipe à qual não pertence.")
                        sales_team_ids = sales_teams_data
                else:
                    sales_team_ids = []
                    if sales_teams_data:
                        active_company_teams = [r[0] for r in self.db.query(SalesTeam.id).filter(
                            SalesTeam.company_id == comp_id,
                            SalesTeam.ativo == True
                        ).all()]
                        for tid in sales_teams_data:
                            if tid not in active_company_teams:
                                raise ValueError(f"Equipe de vendas {tid} não encontrada ou inativa nesta empresa.")
                        sales_team_ids = sales_teams_data
            
            for tid in sales_team_ids:
                link = OpportunityKitSalesTeam(
                    opportunity_kit_id=kit.id,
                    sales_team_id=tid
                )
                self.db.add(link)

        
        items_data = update_data.pop("items", None)
        if items_data is not None:
            # Delete old items
            self.db.query(OpportunityKitItem).filter(OpportunityKitItem.kit_id == kit.id).delete()
            self.db.flush()
            # Insert new items
            for item in items_data:
                new_item = OpportunityKitItem(
                    kit_id=kit.id,
                    tipo_item=item.get("tipo_item", "PRODUTO"),
                    product_id=item.get("product_id"),
                    own_service_id=item.get("own_service_id"),
                    hst_service_id=item.get("hst_service_id"),
                    descricao_item=item["descricao_item"],
                    quantidade_no_kit=item["quantidade_no_kit"]
                )
                self.db.add(new_item)
                
        costs_data = update_data.pop("costs", None)
        if costs_data is not None:
            # Delete old costs
            self.db.query(OpportunityKitCost).filter(OpportunityKitCost.kit_id == kit.id).delete()
            self.db.flush()
            # Insert new costs
            for cost in costs_data:
                new_cost = OpportunityKitCost(
                    kit_id=kit.id,
                    tipo_item=cost.get("tipo_item", "PRODUTO"),
                    forma_execucao=cost.get("forma_execucao"),
                    own_service_id=cost.get("own_service_id"),
                    product_id=cost.get("product_id"),
                    tipo_custo=cost["tipo_custo"],
                    quantidade=cost["quantidade"],
                    valor_unitario=cost["valor_unitario"]
                )
                self.db.add(new_cost)

        mcosts_data = update_data.pop("monthly_costs", None)
        if mcosts_data is not None:
            from src.modules.opportunity_kits.models import OpportunityKitMonthlyCost
            self.db.query(OpportunityKitMonthlyCost).filter(OpportunityKitMonthlyCost.kit_id == kit.id).delete()
            self.db.flush()
            for mcost in mcosts_data:
                new_mcost = OpportunityKitMonthlyCost(
                    kit_id=kit.id,
                    servico=mcost["servico"],
                    tipo_custo=mcost["tipo_custo"],
                    quantidade=mcost["quantidade"],
                    valor_unitario=mcost["valor_unitario"]
                )
                self.db.add(new_mcost)

        for key, value in update_data.items():
            setattr(kit, key, value)
            
        if kit.prazo_instalacao_meses > kit.prazo_contrato_meses:
            raise ValueError("Prazo de instalação não pode ser maior que o prazo do contrato.")    

        self.db.flush()
        self.db.refresh(kit)

        # Calculate financials to validate and populate minimum columns before committing
        fin = self.calculate_financials(kit, tenant_id)
        current_margin = Decimal(str(fin["margem_kit_raw"]))
        kit.comissionamento_detalhado = fin.get("comissionamento_detalhado")
        self._populate_kit_financial_columns(kit, fin)
        
        if kit.margem_minima_desejada is not None:
            if Decimal(str(kit.margem_minima_desejada)) > current_margin:
                raise ValueError("A margem mínima desejada não pode ser maior que a margem atual do Kit.")
            
            kit.fator_minimo_calculado = fin["summary"].get("fator_minimo_calculado")
            kit.valor_venda_minimo = fin["summary"].get("valor_venda_minimo")
            kit.lucro_minimo = fin["summary"].get("lucro_minimo")
            kit.margem_minima_resultante = fin["summary"].get("margem_minima_resultante")
        else:
            kit.fator_minimo_calculado = None
            kit.valor_venda_minimo = None
            kit.lucro_minimo = None
            kit.margem_minima_resultante = None

        self.db.commit()
        self.db.refresh(kit)
        if kit.licitacao_id:
            try:
                from src.modules.licitacoes.service import LicitacaoService
                LicitacaoService.recalculate_licitacao(self.db, tenant_id, kit.licitacao_id)
            except Exception:
                pass
        fin = self.calculate_financials(kit, tenant_id)
        self._populate_kit_financial_columns(kit, fin)
        kit.summary = fin["summary"]
        kit.item_summaries = fin["item_summaries"]
        return kit
    
    def recalculate_kit_preview(self, tenant_id: str, company_id: str, data: OpportunityKitCreate) -> dict:
        """Endpoint used to preview financials without saving to DB"""
        # Create a mock objects
        kit = OpportunityKit(**data.model_dump(exclude={"items", "costs", "monthly_costs", "sales_teams"}))
        setattr(kit, "company_id", UUID(company_id) if company_id else None)  # type: ignore[arg-type]
        kit.items = [OpportunityKitItem(**item_data.model_dump()) for item_data in data.items]
        kit.costs = [OpportunityKitCost(**cost_data.model_dump()) for cost_data in data.costs]
        
        from src.modules.opportunity_kits.models import OpportunityKitMonthlyCost
        kit.monthly_costs = [OpportunityKitMonthlyCost(**mc_data.model_dump()) for mc_data in getattr(data, "monthly_costs", [])]
        
        fin = self.calculate_financials(kit, tenant_id)
        current_margin = Decimal(str(fin["margem_kit_raw"]))
        if kit.margem_minima_desejada is not None:
            if Decimal(str(kit.margem_minima_desejada)) > current_margin:
                raise ValueError("A margem mínima desejada não pode ser maior que a margem atual do Kit.")
        return fin

    def delete_kit(self, kit_id: str, tenant_id: str, company_id: str, current_user: Optional[any] = None) -> None:
        kit = self.get_kit(kit_id, tenant_id, company_id)
        if not kit:
            raise ValueError("Kit não encontrado.")
            
        if kit.sales_budget_id is not None or kit.sales_proposal_id is not None:
            raise ValueError("Este kit não pode ser excluído pois está vinculado a uma oportunidade ou proposta de venda.")
            
        from src.modules.sales_budgets.models import SalesBudgetItem, RentalBudgetItem
        item_usage = self.db.query(SalesBudgetItem).filter(SalesBudgetItem.opportunity_kit_id == kit.id).first()
        if item_usage:
            raise ValueError("Este kit não pode ser excluído pois já foi utilizado em oportunidades de venda.")
            
        rental_usage = self.db.query(RentalBudgetItem).filter(RentalBudgetItem.opportunity_kit_id == kit.id).first()
        if rental_usage:
            raise ValueError("Este kit não pode ser excluído pois já foi utilizado em oportunidades de venda.")
            
        from src.modules.sales_proposals.models import SalesProposalKit
        proposal_usage = self.db.query(SalesProposalKit).filter(SalesProposalKit.opportunity_kit_id == kit.id).first()
        if proposal_usage:
            raise ValueError("Este kit não pode ser excluído pois já foi utilizado em propostas comerciais.")
            
        licitacao_id = kit.licitacao_id
        nome_kit = kit.nome_kit
        
        self.db.delete(kit)
        self.db.commit()
        
        if licitacao_id:
            try:
                from src.modules.licitacoes.service import LicitacaoService
                user_name = current_user.name if current_user and hasattr(current_user, 'name') else "Usuário"
                user_id = current_user.id if current_user and hasattr(current_user, 'id') else None
                LicitacaoService.register_history(
                    self.db, 
                    licitacao_id, 
                    tenant_id, 
                    user_id, 
                    f"{user_name} excluiu o kit {nome_kit}."
                )
                self.db.commit()
                LicitacaoService.recalculate_licitacao(self.db, tenant_id, licitacao_id)
            except Exception:
                pass

    def audit_kits_erp_correlation(
        self,
        tenant_id: str,
        company_id: str,
        stelseg_team_id: Optional[str] = None
    ) -> dict:
        from src.modules.opportunity_kits.models import OpportunityKit, OpportunityKitItem, OpportunityKitSalesTeam
        from src.modules.products.models import Product, ProductInsideStock
        from src.modules.companies.models import SalesTeam
        from sqlalchemy.orm import joinedload
        from sqlalchemy import or_, and_, exists

        if not stelseg_team_id:
            stelseg_team = self.db.query(SalesTeam).filter(
                SalesTeam.company_id == company_id,
                SalesTeam.nome.ilike("%stelseg%"),
                SalesTeam.ativo == True
            ).first()
            if stelseg_team:
                stelseg_team_id = str(stelseg_team.id)

        kits = self.db.query(OpportunityKit).options(
            joinedload(OpportunityKit.items).joinedload(OpportunityKitItem.product).joinedload(Product.inside_stocks),
            joinedload(OpportunityKit.sales_teams).joinedload(OpportunityKitSalesTeam.sales_team)
        ).filter(
            OpportunityKit.tenant_id == tenant_id,
            OpportunityKit.company_id == company_id,
            OpportunityKit.sales_budget_id.is_(None),
            OpportunityKit.sales_proposal_id.is_(None),
            OpportunityKit.licitacao_id.is_(None),
            OpportunityKit.is_express_exclusive.is_(False),
        ).order_by(OpportunityKit.nome_kit.asc()).all()

        erp_products = self.db.query(Product).options(
            joinedload(Product.inside_stocks)
        ).filter(
            Product.tenant_id == tenant_id,
            Product.company_id == company_id,
            or_(
                exists().where(ProductInsideStock.product_id == Product.id),
                Product.codigo_service.isnot(None)
            )
        ).all()

        unlinked_product_ids = set()
        audited_kits = []
        kits_100_percent_erp = 0
        kits_with_unlinked = 0
        stelseg_linked_count = 0

        for kit in kits:
            kit_items_out = []
            correlated_count = 0
            unlinked_count = 0

            is_linked_to_stelseg = any(
                str(st.sales_team_id) == str(stelseg_team_id) for st in (kit.sales_teams or [])
            ) if stelseg_team_id else False

            if is_linked_to_stelseg:
                stelseg_linked_count += 1

            for it in (kit.items or []):
                prod = it.product
                is_correlated = False
                emp2_saldo = None
                emp2_custo = None
                emp1_saldo = None
                emp1_custo = None
                sug_prod_id = None
                sug_prod_cod = None
                sug_prod_nome = None
                sug_prod_saldo = None
                sug_prod_custo = None

                if it.tipo_item == "SERVICO_PROPRIO":
                    is_correlated = True
                    correlated_count += 1
                elif prod:
                    inside_stocks = list(getattr(prod, "inside_stocks", []) or [])
                    corr_prod = getattr(prod, "correlated_product", None)
                    if not corr_prod and getattr(prod, "correlated_product_id", None):
                        corr_prod = self.db.query(Product).filter(Product.id == prod.correlated_product_id).first()

                    if corr_prod:
                        for cs in (getattr(corr_prod, "inside_stocks", []) or []):
                            if not any(str(getattr(s, "empresa_erp", "")) == str(getattr(cs, "empresa_erp", "")) for s in inside_stocks):
                                inside_stocks.append(cs)

                    s2 = next((s for s in inside_stocks if str(s.empresa_erp) == "2"), None)
                    s1 = next((s for s in inside_stocks if str(s.empresa_erp) == "1"), None)

                    if s2:
                        emp2_saldo = float(s2.saldo or 0)
                        emp2_custo = float(s2.custo or 0)
                    if s1:
                        emp1_saldo = float(s1.saldo or 0)
                        emp1_custo = float(s1.custo or 0)

                    if s2 or s1 or (prod.codigo_service is not None):
                        is_correlated = True
                        correlated_count += 1
                    else:
                        is_correlated = False
                        unlinked_count += 1
                        unlinked_product_ids.add(str(prod.id))

                        prod_nome_norm = (prod.nome or "").upper()
                        best_match = None
                        best_score = 0
                        for ep in erp_products:
                            ep_nome_norm = (ep.nome or "").upper()
                            if ep.codigo and ep.codigo.upper() == prod.codigo.upper():
                                best_match = ep
                                break
                            words_orig = set(w for w in prod_nome_norm.split() if len(w) > 3)
                            words_target = set(w for w in ep_nome_norm.split() if len(w) > 3)
                            if words_orig and words_target:
                                common = words_orig.intersection(words_target)
                                score = len(common) / len(words_orig)
                                if score > best_score and score >= 0.4:
                                    best_score = score
                                    best_match = ep

                        if best_match:
                            sug_prod_id = best_match.id
                            sug_prod_cod = best_match.codigo
                            sug_prod_nome = best_match.nome
                            b_s2 = next((s for s in getattr(best_match, "inside_stocks", []) if str(s.empresa_erp) == "2"), None)
                            b_s1 = next((s for s in getattr(best_match, "inside_stocks", []) if str(s.empresa_erp) == "1"), None)
                            if b_s2 and b_s2.saldo and float(b_s2.saldo) > 0:
                                sug_prod_saldo = float(b_s2.saldo)
                                sug_prod_custo = float(b_s2.custo or 0)
                            elif b_s1:
                                sug_prod_saldo = float(b_s1.saldo or 0)
                                sug_prod_custo = float(b_s1.custo or 0)
                else:
                    is_correlated = False
                    unlinked_count += 1

                kit_items_out.append({
                    "item_id": it.id,
                    "tipo_item": it.tipo_item,
                    "product_id": it.product_id,
                    "own_service_id": it.own_service_id,
                    "descricao_item": it.descricao_item,
                    "quantidade_no_kit": float(it.quantidade_no_kit or 1),
                    "product_codigo": prod.codigo if prod else None,
                    "product_nome": prod.nome if prod else None,
                    "is_erp_correlated": is_correlated,
                    "empresa_2_saldo": emp2_saldo,
                    "empresa_2_custo": emp2_custo,
                    "empresa_1_saldo": emp1_saldo,
                    "empresa_1_custo": emp1_custo,
                    "suggested_product_id": sug_prod_id,
                    "suggested_product_codigo": sug_prod_cod,
                    "suggested_product_nome": sug_prod_nome,
                    "suggested_product_saldo": sug_prod_saldo,
                    "suggested_product_custo": sug_prod_custo,
                    "correlated_product_id": corr_prod.id if corr_prod else None,
                    "correlated_product_codigo": corr_prod.codigo if corr_prod else None,
                    "correlated_product_nome": corr_prod.nome if corr_prod else None
                })

            total_items = len(kit_items_out)
            is_100_percent = (total_items > 0 and unlinked_count == 0)
            if is_100_percent:
                kits_100_percent_erp += 1
            else:
                kits_with_unlinked += 1

            teams_out = []
            for st in (kit.sales_teams or []):
                teams_out.append({
                    "id": st.id,
                    "sales_team_id": st.sales_team_id,
                    "nome_equipe": st.nome_equipe
                })

            audited_kits.append({
                "id": kit.id,
                "nome_kit": kit.nome_kit,
                "tipo_contrato": kit.tipo_contrato,
                "tipo_precificacao": getattr(kit, "tipo_precificacao", "DINAMICO_CUSTO"),
                "is_100_percent_erp": is_100_percent,
                "total_items": total_items,
                "correlated_items_count": correlated_count,
                "unlinked_items_count": unlinked_count,
                "is_linked_to_stelseg": is_linked_to_stelseg,
                "sales_teams": teams_out,
                "custo_total": float(kit.custo_total or 0),
                "venda_total": float(kit.venda_total or 0),
                "margem_geral": float(kit.margem_geral or 0),
                "items": kit_items_out
            })

        return {
            "total_kits": len(kits),
            "kits_100_percent_erp": kits_100_percent_erp,
            "kits_with_unlinked_items": kits_with_unlinked,
            "stelseg_linked_kits": stelseg_linked_count,
            "unlinked_products_distinct_count": len(unlinked_product_ids),
            "kits": audited_kits
        }

    def replace_product_in_kits(
        self,
        tenant_id: str,
        company_id: str,
        source_product_id: str,
        target_product_id: Optional[str] = None,
        target_stelmat_product_id: Optional[str] = None,
        link_catalog_correlation: bool = True,
        kit_ids: Optional[List[str]] = None,
        update_item_description: bool = False,
        link_to_stelseg: bool = True,
        current_user: Optional[Any] = None
    ) -> dict:
        from src.modules.opportunity_kits.models import OpportunityKit, OpportunityKitItem, OpportunityKitSalesTeam
        from src.modules.products.models import Product
        from src.modules.companies.models import SalesTeam
        from uuid import UUID

        if not target_product_id and not target_stelmat_product_id:
            raise ValueError("Ao menos um produto de destino (Stelseg ou Stelmat) deve ser informado.")

        stelseg_prod = None
        stelmat_prod = None

        if target_product_id:
            stelseg_prod = self.db.query(Product).filter(
                Product.id == target_product_id,
                Product.tenant_id == tenant_id
            ).first()

        if target_stelmat_product_id:
            stelmat_prod = self.db.query(Product).filter(
                Product.id == target_stelmat_product_id,
                Product.tenant_id == tenant_id
            ).first()

        # Vincula o De-Para bidirecional no catálogo geral
        if stelseg_prod and stelmat_prod and link_catalog_correlation:
            stelseg_prod.correlated_product_id = stelmat_prod.id
            stelmat_prod.correlated_product_id = stelseg_prod.id
            self.db.flush()

        # Produto principal a ser atribuído aos itens dos kits:
        # Prioriza o produto Stelseg (Empresa 02), ou o produto Stelmat (Empresa 01)
        chosen_target = stelseg_prod or stelmat_prod
        if not chosen_target:
            raise ValueError("Produto de destino não encontrado no catálogo.")

        stelseg_team = None
        if link_to_stelseg:
            stelseg_team = self.db.query(SalesTeam).filter(
                SalesTeam.company_id == company_id,
                SalesTeam.nome.ilike("%stelseg%"),
                SalesTeam.ativo == True
            ).first()

        # Altera estritamente kits do catálogo (preserva orçamentos/propostas históricas)
        query = self.db.query(OpportunityKit).filter(
            OpportunityKit.tenant_id == tenant_id,
            OpportunityKit.company_id == company_id,
            OpportunityKit.sales_budget_id.is_(None),
            OpportunityKit.sales_proposal_id.is_(None),
            OpportunityKit.licitacao_id.is_(None),
            OpportunityKit.items.any(OpportunityKitItem.product_id == source_product_id)
        )
        if kit_ids:
            query = query.filter(OpportunityKit.id.in_([UUID(str(k)) for k in kit_ids]))

        affected_kits = query.all()
        updated_kit_ids = []

        for kit in affected_kits:
            for it in kit.items:
                if str(it.product_id) == str(source_product_id):
                    it.product_id = chosen_target.id
                    if update_item_description and chosen_target.nome:
                        it.descricao_item = chosen_target.nome

            if stelseg_team:
                already_linked = any(
                    st.sales_team_id == stelseg_team.id for st in (kit.sales_teams or [])
                )
                if not already_linked:
                    self.db.add(OpportunityKitSalesTeam(
                        opportunity_kit_id=kit.id,
                        sales_team_id=stelseg_team.id
                    ))

            self.db.flush()
            self.db.refresh(kit)

            fin = self.calculate_financials(kit, tenant_id)
            kit.comissionamento_detalhado = fin.get("comissionamento_detalhado")
            self._populate_kit_financial_columns(kit, fin)
            updated_kit_ids.append(str(kit.id))

        self.db.commit()
        return {
            "success": True,
            "total_updated_kits": len(updated_kit_ids),
            "updated_kit_ids": updated_kit_ids,
            "target_product_name": chosen_target.nome,
            "stelseg_product_name": stelseg_prod.nome if stelseg_prod else None,
            "stelmat_product_name": stelmat_prod.nome if stelmat_prod else None,
            "is_catalog_correlated": bool(stelseg_prod and stelmat_prod)
        }

    def batch_link_kits_to_team(
        self,
        tenant_id: str,
        company_id: str,
        kit_ids: List[str],
        sales_team_id: str
    ) -> dict:
        from src.modules.opportunity_kits.models import OpportunityKit, OpportunityKitSalesTeam
        from src.modules.companies.models import SalesTeam
        from uuid import UUID

        team = self.db.query(SalesTeam).filter(
            SalesTeam.id == sales_team_id,
            SalesTeam.company_id == company_id
        ).first()
        if not team:
            raise ValueError("Equipe de vendas não encontrada.")

        linked_count = 0
        for kid in kit_ids:
            kit = self.db.query(OpportunityKit).filter(
                OpportunityKit.id == kid,
                OpportunityKit.company_id == company_id,
                OpportunityKit.sales_budget_id.is_(None)
            ).first()
            if not kit:
                continue

            already_linked = self.db.query(OpportunityKitSalesTeam).filter(
                OpportunityKitSalesTeam.opportunity_kit_id == kit.id,
                OpportunityKitSalesTeam.sales_team_id == team.id
            ).first()
            if not already_linked:
                self.db.add(OpportunityKitSalesTeam(
                    opportunity_kit_id=kit.id,
                    sales_team_id=team.id
                ))
                linked_count += 1

        self.db.commit()
        return {
            "success": True,
            "total_linked": linked_count,
            "team_name": team.nome
        }

    def deduplicate_kit_items(self, kit_ids: Optional[List[str]] = None) -> dict:
        """Remove duplicate items from OpportunityKits and recalculate affected kit financials."""
        query = self.db.query(OpportunityKit)
        if kit_ids:
            query = query.filter(OpportunityKit.id.in_(kit_ids))

        kits = query.all()
        affected_kits = []
        total_removed = 0

        for kit in kits:
            seen = set()
            removed = 0
            for item in sorted(kit.items or [], key=lambda x: str(x.id)):
                key = (
                    item.tipo_item,
                    str(item.product_id) if item.product_id else None,
                    str(item.own_service_id) if item.own_service_id else None,
                    str(item.hst_service_id) if item.hst_service_id else None,
                    item.descricao_item,
                    float(item.quantidade_no_kit or 0),
                )
                if key in seen:
                    self.db.delete(item)
                    removed += 1
                else:
                    seen.add(key)

            if removed > 0:
                total_removed += removed
                self.db.flush()
                self.db.refresh(kit)
                fin = self.calculate_financials(kit, str(kit.tenant_id))
                self._populate_kit_financial_columns(kit, fin)
                affected_kits.append({
                    "kit_id": str(kit.id),
                    "nome_kit": kit.nome_kit,
                    "removed": removed,
                    "remaining_items": len(kit.items or []),
                    "venda_total": float(kit.venda_total or 0),
                    "custo_total": float(kit.custo_total or 0),
                })

        if total_removed > 0:
            self.db.commit()

        return {
            "affected_kits_count": len(affected_kits),
            "total_removed": total_removed,
            "affected_kits": affected_kits,
        }



