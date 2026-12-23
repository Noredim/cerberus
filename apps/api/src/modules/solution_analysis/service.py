from __future__ import annotations
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from src.modules.products.models import Product
from src.modules.solution_analysis.models import SolutionAnalysis, SolutionAnalysisItem
from src.modules.solution_analysis.schemas import (
    SolutionAnalysisCreate,
    SolutionAnalysisItemCreate,
    SolutionAnalysisItemUpdate,
    SolutionAnalysisSummary,
    SolutionAnalysisUpdate,
)
from src.modules.users.models import User


class SolutionAnalysisService:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _get_price(self, product: Product, tipo_analise: str) -> Decimal:
        """Return the correct unit price based on analysis type and product nature."""
        # Licença (SERVICO) always uses revenda price
        if product.tipo == "SERVICO" or tipo_analise == "REVENDA":
            price = product.vlr_referencia_revenda
        else:
            # LOCACAO type → use uso/consumo; fall back to revenda if absent
            price = product.vlr_referencia_uso_consumo or product.vlr_referencia_revenda

        if not price or price <= 0:
            raise ValueError(f"Item sem valor cadastrado: {product.nome}")
        return Decimal(str(price))

    def _resolve_product(self, item_id: Optional[UUID], tenant_id: str) -> Optional[Product]:
        if not item_id:
            return None
        product = (
            self.db.query(Product)
            .filter(Product.id == item_id, Product.tenant_id == tenant_id)
            .first()
        )
        if not product:
            raise ValueError(f"Produto não encontrado: {item_id}")
        return product

    def _compute_totals(self, analise: SolutionAnalysis) -> dict:
        total_a = Decimal("0")
        total_b = Decimal("0")
        total_c = Decimal("0")
        for it in analise.items:
            total_a += it.vlr_total_a or Decimal("0")
            total_b += it.vlr_total_b or Decimal("0")
            total_c += it.vlr_total_c or Decimal("0")
        return {"total_a": total_a, "total_b": total_b, "total_c": total_c}

    def _compute_line_result(self, item: SolutionAnalysisItem) -> None:
        """Calculate winner, diff value and diff % for a single row."""
        slots: dict[str, Decimal] = {}
        if item.vlr_total_a and item.vlr_total_a > 0:
            slots["A"] = item.vlr_total_a
        if item.vlr_total_b and item.vlr_total_b > 0:
            slots["B"] = item.vlr_total_b
        if item.vlr_total_c and item.vlr_total_c > 0:
            slots["C"] = item.vlr_total_c

        if len(slots) < 2:
            item.melhor_solucao = None
            item.diferenca_valor = None
            item.diferenca_percentual = None
            return

        min_val = min(slots.values())
        max_val = max(slots.values())
        winners = [k for k, v in slots.items() if v == min_val]

        item.melhor_solucao = "EMPATE" if len(winners) > 1 else winners[0]
        item.diferenca_valor = max_val - min_val
        item.diferenca_percentual = (
            (max_val - min_val) / max_val * 100
            if max_val > 0
            else Decimal("0")
        )

    def _best_overall(self, totals: dict) -> Optional[str]:
        valid = {k: v for k, v in [("A", totals["total_a"]), ("B", totals["total_b"]), ("C", totals["total_c"])] if v > 0}
        if len(valid) < 2:
            return None
        min_val = min(valid.values())
        winners = [k for k, v in valid.items() if v == min_val]
        return "EMPATE" if len(winners) > 1 else winners[0]

    def _check_no_duplicate(
        self,
        analise: SolutionAnalysis,
        item_id: Optional[UUID] = None,
        kit_id: Optional[UUID] = None,
        exclude_item_id: Optional[str] = None,
    ) -> None:
        """Ensure the product or kit does not already appear in another line of the analysis."""
        for row in analise.items:
            if exclude_item_id and str(row.id) == str(exclude_item_id):
                continue
            if item_id and (row.item_a_id == item_id or row.item_b_id == item_id or row.item_c_id == item_id):
                raise ValueError("Item já lançado na análise")
            if kit_id and (getattr(row, "kit_a_id", None) == kit_id or getattr(row, "kit_b_id", None) == kit_id or getattr(row, "kit_c_id", None) == kit_id):
                raise ValueError("Kit já lançado na análise")

    def list_available_kits(self, tenant_id: str, company_id: str, user: User, q: Optional[str] = None) -> List[dict]:
        from src.modules.opportunity_kits.service import OpportunityKitService
        kit_svc = OpportunityKitService(self.db)
        kits = kit_svc.list_kits(
            tenant_id=tenant_id,
            company_id=str(company_id),
            current_user=user,
            ignore_erp_filter=True,
        )
        term = (q or "").strip().lower()
        out = []
        for k in kits:
            nome = getattr(k, "nome_kit", "") or ""
            tipo_c = getattr(k, "tipo_contrato", "") or ""
            if term and term not in nome.lower() and term not in tipo_c.lower():
                continue
            summary = getattr(k, "summary", None) or {}
            if tipo_c in ("LOCACAO", "COMODATO"):
                vlr_unit = float(summary.get("valor_mensal_kit") or getattr(k, "valor_locacao_mensal_fixo", 0) or 0)
            else:
                vlr_unit = float(summary.get("faturamento_total_venda") or summary.get("valor_venda_total") or getattr(k, "valor_venda_fixo", 0) or 0)
            out.append({
                "id": str(k.id),
                "nome_kit": nome,
                "tipo_contrato": tipo_c,
                "prazo_contrato_meses": int(getattr(k, "prazo_contrato_meses", 0) or 0),
                "valor_unitario": round(vlr_unit, 4),
                "custo_aquisicao": float(summary.get("custo_aquisicao_kit") or 0),
                "margem_perc": float(summary.get("margem_kit") or 0),
                "sales_budget_id": str(k.sales_budget_id) if getattr(k, "sales_budget_id", None) else None,
            })
        return out

    # ── CRUD ─────────────────────────────────────────────────────────────────

    def list_analyses(self, tenant_id: str, company_id: str) -> List[SolutionAnalysisSummary]:
        analyses = (
            self.db.query(SolutionAnalysis)
            .filter(
                SolutionAnalysis.tenant_id == tenant_id,
                SolutionAnalysis.company_id == company_id,
            )
            .order_by(SolutionAnalysis.created_at.desc())
            .all()
        )
        result = []
        for a in analyses:
            totals = self._compute_totals(a)
            result.append(
                SolutionAnalysisSummary(
                    id=a.id,
                    titulo=a.titulo,
                    tipo_analise=a.tipo_analise,
                    nome_solucao_a=a.nome_solucao_a,
                    nome_solucao_b=a.nome_solucao_b,
                    nome_solucao_c=a.nome_solucao_c,
                    criado_por_nome=a.criado_por_nome,
                    usuario_id=a.usuario_id,
                    created_at=a.created_at,
                    updated_at=a.updated_at,
                    qtde_linhas=len(a.items),
                    total_a=totals["total_a"],
                    total_b=totals["total_b"],
                    total_c=totals["total_c"],
                    melhor_solucao_geral=self._best_overall(totals),
                )
            )
        return result

    def get_analysis(self, analise_id: str, tenant_id: str) -> Optional[SolutionAnalysis]:
        return (
            self.db.query(SolutionAnalysis)
            .filter(
                SolutionAnalysis.id == analise_id,
                SolutionAnalysis.tenant_id == tenant_id,
            )
            .first()
        )

    def create_analysis(
        self, tenant_id: str, company_id: str, data: SolutionAnalysisCreate, user: User
    ) -> SolutionAnalysis:
        analise = SolutionAnalysis(
            tenant_id=tenant_id,
            company_id=company_id,
            titulo=data.titulo,
            tipo_analise=data.tipo_analise,
            nome_solucao_a=data.nome_solucao_a or "Solução A",
            nome_solucao_b=data.nome_solucao_b or "Solução B",
            nome_solucao_c=data.nome_solucao_c or "Solução C",
            usuario_id=user.id,
            criado_por_nome=user.name,
            ultima_alteracao_por_id=user.id,
            ultima_alteracao_por_nome=user.name,
        )
        self.db.add(analise)
        self.db.commit()
        self.db.refresh(analise)
        return analise

    def update_analysis(
        self, analise_id: str, tenant_id: str, data: SolutionAnalysisUpdate, user: User
    ) -> Optional[SolutionAnalysis]:
        analise = self.get_analysis(analise_id, tenant_id)
        if not analise:
            return None
        if str(analise.usuario_id) != str(user.id):
            raise PermissionError("Apenas o proprietário pode editar esta análise")

        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(analise, field, value)
        analise.ultima_alteracao_por_id = user.id
        analise.ultima_alteracao_por_nome = user.name
        self.db.commit()
        self.db.refresh(analise)
        return analise

    def delete_analysis(self, analise_id: str, tenant_id: str, user: User) -> bool:
        analise = self.get_analysis(analise_id, tenant_id)
        if not analise:
            return False
        if str(analise.usuario_id) != str(user.id):
            raise PermissionError("Apenas o proprietário pode excluir esta análise")
        self.db.delete(analise)
        self.db.commit()
        return True

    # ── Items ─────────────────────────────────────────────────────────────────

    def _validate_and_resolve_slots(
        self,
        analise: SolutionAnalysis,
        tenant_id: str,
        data,
        exclude_item_id: Optional[str] = None,
    ) -> dict:
        is_kits = analise.tipo_analise in ("KITS", "KITS_VENDA", "KITS_LOCACAO", "KITS_INSTALACAO")
        has_any = any([
            data.solucao_a and (data.solucao_a.kit_id if is_kits else data.solucao_a.item_id),
            data.solucao_b and (data.solucao_b.kit_id if is_kits else data.solucao_b.item_id),
            data.solucao_c and (data.solucao_c.kit_id if is_kits else data.solucao_c.item_id),
        ])
        if not has_any:
            raise ValueError("Preencha ao menos uma solução")

        for slot_name, slot in [("A", data.solucao_a), ("B", data.solucao_b), ("C", data.solucao_c)]:
            if slot is None:
                continue
            target_id = slot.kit_id if is_kits else slot.item_id
            has_id = bool(target_id)
            has_qty = slot.quantidade is not None
            if has_id != has_qty:
                raise ValueError(f"Solução {slot_name}: {'kit' if is_kits else 'item'} e quantidade são ambos obrigatórios")
            if has_id:
                self._check_no_duplicate(
                    analise,
                    item_id=None if is_kits else target_id,
                    kit_id=target_id if is_kits else None,
                    exclude_item_id=exclude_item_id,
                )

        def _slot_values(slot):
            if not slot:
                return None, None, None, None, None, None
            if is_kits:
                if not slot.kit_id:
                    return None, None, None, None, None, None
                from src.modules.opportunity_kits.models import OpportunityKit
                from src.modules.opportunity_kits.service import OpportunityKitService
                kit = (
                    self.db.query(OpportunityKit)
                    .filter(OpportunityKit.id == slot.kit_id, OpportunityKit.tenant_id == tenant_id)
                    .first()
                )
                if not kit:
                    raise ValueError(f"Kit {slot.kit_id} não encontrado")
                fin = OpportunityKitService(self.db).calculate_financials(kit, tenant_id) or {}
                summary = fin.get("summary") or {}
                if kit.tipo_contrato in ("LOCACAO", "COMODATO"):
                    vlr_raw = summary.get("valor_mensal_kit") or getattr(kit, "valor_locacao_mensal_fixo", 0) or 0
                else:
                    vlr_raw = summary.get("valor_mensal_kit") or summary.get("faturamento_total_venda") or summary.get("valor_venda_total") or getattr(kit, "valor_venda_fixo", 0) or 0
                price = Decimal(str(vlr_raw))
                qty = slot.quantidade
                display_name = f"[{kit.tipo_contrato}] {kit.nome_kit}"
                return None, display_name, price, qty * price, None, kit.id

            if not slot.item_id:
                return None, None, None, None, None, None

            product = self._resolve_product(slot.item_id, tenant_id)
            price = None
            if slot.budget_id:
                from src.modules.purchase_budgets.models import PurchaseBudgetItem
                budget_item = (
                    self.db.query(PurchaseBudgetItem)
                    .filter(
                        PurchaseBudgetItem.budget_id == slot.budget_id,
                        PurchaseBudgetItem.product_id == slot.item_id
                    )
                    .first()
                )
                if budget_item:
                    from src.modules.solution_analysis.router import calculate_purchase_item_cost
                    costs = calculate_purchase_item_cost(self.db, budget_item)
                    cost_val = costs["custo_revenda"] if analise.tipo_analise == "REVENDA" else costs["custo_uso_consumo"]
                    price = Decimal(str(cost_val))

            if price is None:
                price = self._get_price(product, analise.tipo_analise)

            qty = slot.quantidade
            display_name = f"[{product.codigo}]{product.nome}" if product.codigo else product.nome

            if slot.budget_id:
                from src.modules.purchase_budgets.models import PurchaseBudget
                pb = self.db.query(PurchaseBudget).filter(PurchaseBudget.id == slot.budget_id).first()
                if pb:
                    ref_num = pb.numero_orcamento or "Sem Número"
                    display_name = f"{display_name} (Ref: {ref_num})"

            return product.id, display_name, price, qty * price, slot.budget_id, None

        return {
            "a": _slot_values(data.solucao_a),
            "b": _slot_values(data.solucao_b),
            "c": _slot_values(data.solucao_c),
        }

    def add_item(
        self, analise_id: str, tenant_id: str, data: SolutionAnalysisItemCreate, user: User
    ) -> SolutionAnalysisItem:
        analise = self.get_analysis(analise_id, tenant_id)
        if not analise:
            raise ValueError("Análise não encontrada")
        if str(analise.usuario_id) != str(user.id):
            raise PermissionError("Apenas o proprietário pode editar esta análise")

        resolved = self._validate_and_resolve_slots(analise, tenant_id, data)
        a_id, a_nome, a_unit, a_total, a_bid, a_kid = resolved["a"]
        b_id, b_nome, b_unit, b_total, b_bid, b_kid = resolved["b"]
        c_id, c_nome, c_unit, c_total, c_bid, c_kid = resolved["c"]

        next_seq = (
            self.db.query(SolutionAnalysisItem)
            .filter(SolutionAnalysisItem.analise_id == analise_id)
            .count()
        )

        item = SolutionAnalysisItem(
            analise_id=analise.id,
            sequencia=next_seq,
            item_a_id=a_id, item_a_nome=a_nome, qtd_a=data.solucao_a.quantidade if (data.solucao_a and (a_id or a_kid)) else None, vlr_unit_a=a_unit, vlr_total_a=a_total, budget_a_id=a_bid, kit_a_id=a_kid,
            item_b_id=b_id, item_b_nome=b_nome, qtd_b=data.solucao_b.quantidade if (data.solucao_b and (b_id or b_kid)) else None, vlr_unit_b=b_unit, vlr_total_b=b_total, budget_b_id=b_bid, kit_b_id=b_kid,
            item_c_id=c_id, item_c_nome=c_nome, qtd_c=data.solucao_c.quantidade if (data.solucao_c and (c_id or c_kid)) else None, vlr_unit_c=c_unit, vlr_total_c=c_total, budget_c_id=c_bid, kit_c_id=c_kid,
        )
        self._compute_line_result(item)
        self.db.add(item)

        analise.ultima_alteracao_por_id = user.id
        analise.ultima_alteracao_por_nome = user.name

        self.db.commit()
        self.db.refresh(item)
        return item

    def update_item(
        self, analise_id: str, item_id: str, tenant_id: str, data: SolutionAnalysisItemUpdate, user: User
    ) -> Optional[SolutionAnalysisItem]:
        analise = self.get_analysis(analise_id, tenant_id)
        if not analise:
            raise ValueError("Análise não encontrada")
        if str(analise.usuario_id) != str(user.id):
            raise PermissionError("Apenas o proprietário pode editar esta análise")

        item = (
            self.db.query(SolutionAnalysisItem)
            .filter(SolutionAnalysisItem.id == item_id, SolutionAnalysisItem.analise_id == analise_id)
            .first()
        )
        if not item:
            return None

        resolved = self._validate_and_resolve_slots(analise, tenant_id, data, exclude_item_id=item_id)
        a_id, a_nome, a_unit, a_total, a_bid, a_kid = resolved["a"]
        b_id, b_nome, b_unit, b_total, b_bid, b_kid = resolved["b"]
        c_id, c_nome, c_unit, c_total, c_bid, c_kid = resolved["c"]

        item.item_a_id, item.item_a_nome, item.vlr_unit_a, item.vlr_total_a, item.budget_a_id, item.kit_a_id = a_id, a_nome, a_unit, a_total, a_bid, a_kid
        item.qtd_a = data.solucao_a.quantidade if (data.solucao_a and (a_id or a_kid)) else None

        item.item_b_id, item.item_b_nome, item.vlr_unit_b, item.vlr_total_b, item.budget_b_id, item.kit_b_id = b_id, b_nome, b_unit, b_total, b_bid, b_kid
        item.qtd_b = data.solucao_b.quantidade if (data.solucao_b and (b_id or b_kid)) else None

        item.item_c_id, item.item_c_nome, item.vlr_unit_c, item.vlr_total_c, item.budget_c_id, item.kit_c_id = c_id, c_nome, c_unit, c_total, c_bid, c_kid
        item.qtd_c = data.solucao_c.quantidade if (data.solucao_c and (c_id or c_kid)) else None

        self._compute_line_result(item)
        analise.ultima_alteracao_por_id = user.id
        analise.ultima_alteracao_por_nome = user.name

        self.db.commit()
        self.db.refresh(item)
        return item

    def delete_item(
        self, analise_id: str, item_id: str, tenant_id: str, user: User
    ) -> bool:
        analise = self.get_analysis(analise_id, tenant_id)
        if not analise:
            raise ValueError("Análise não encontrada")
        if str(analise.usuario_id) != str(user.id):
            raise PermissionError("Apenas o proprietário pode editar esta análise")

        item = (
            self.db.query(SolutionAnalysisItem)
            .filter(
                SolutionAnalysisItem.id == item_id,
                SolutionAnalysisItem.analise_id == analise_id,
            )
            .first()
        )
        if not item:
            return False
        self.db.delete(item)
        self.db.commit()
        return True

    # ── Computed summary helpers exposed for router ───────────────────────────

    def compute_summary(self, analise: SolutionAnalysis) -> dict:
        totals = self._compute_totals(analise)
        return {
            **totals,
            "melhor_solucao_geral": self._best_overall(totals),
            "qtde_linhas": len(analise.items),
        }
