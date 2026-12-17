from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, exists, func, desc, case, String
from src.core.search import unaccent_ilike, unaccent_startswith, unaccent_word_startswith
from .models import Product, ProductSupplier
from .schemas import ProductCreate, ProductUpdate
from src.modules.companies.models import Company
from src.modules.ncm_st.models import NcmStHeader, NcmStItem
from typing import List, Optional, Any
import re
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from src.modules.ncm.services.ncm_service import NcmService

class ProductService:
    def __init__(self, db: Session):
        self.db = db

    def _get_max_sku_number(self, tenant_id: str) -> Any:
        existing_codes = [
            row[0] for row in self.db.query(Product.codigo).filter(Product.tenant_id == tenant_id).all()
            if row[0]
        ]
        used_set = set(existing_codes)
        max_num = len(existing_codes)
        for code in existing_codes:
            m = re.match(r'^PRD-(\d+)$', str(code).strip().upper())
            if m:
                val = int(m.group(1))
                if val > max_num:
                    max_num = val
        return max_num, used_set

    def create_sku_allocator(self, tenant_id: str):
        """Retorna função geradora O(1) de SKUs sequenciais sem colisão para importações em lote."""
        state = list(self._get_max_sku_number(tenant_id))  # [max_num, used_set]

        def _next_sku() -> str:
            while True:
                state[0] += 1
                candidate = f"PRD-{state[0]:04d}"
                if candidate not in state[1]:
                    state[1].add(candidate)
                    return candidate

        return _next_sku

    def _generate_sku(self, tenant_id: str) -> str:
        # Collision-safe SKU generation: PRD-XXXX
        max_num, used_set = self._get_max_sku_number(tenant_id)
        next_id = max_num + 1
        while f"PRD-{next_id:04d}" in used_set:
            next_id += 1
        return f"PRD-{next_id:04d}"

    def create_product(self, tenant_id: str, payload: ProductCreate) -> Product:
        if not payload.codigo:
            payload.codigo = self._generate_sku(tenant_id)
            
        # Validate SKU uniqueness
        if payload.codigo:
            existing_sku = self.db.query(Product).filter(
                Product.tenant_id == tenant_id,
                Product.codigo == payload.codigo
            ).first()
            if existing_sku:
                raise HTTPException(
                    status_code=400,
                    detail=f"Já existe um produto cadastrado com o código/SKU '{payload.codigo}'."
                )

        # Validate product name uniqueness (case-insensitive) in the same company
        existing_name = self.db.query(Product).filter(
            Product.tenant_id == tenant_id,
            Product.company_id == payload.company_id,
            func.lower(Product.nome) == func.lower(payload.nome)
        ).first()
        if existing_name:
            raise HTTPException(
                status_code=400,
                detail=f"Já existe um produto cadastrado com o nome '{payload.nome}' nesta empresa (Código: {existing_name.codigo})."
            )

        # Validate product name length
        if len(payload.nome) > 300:
            raise HTTPException(
                status_code=400,
                detail="Nome do produto muito grande - reduza a descrição"
            )

        product_data = payload.model_dump(exclude={'suppliers'})
        product = Product(
            tenant_id=tenant_id,
            **product_data
        )
        self.db.add(product)
        
        # Add suppliers
        for sup_data in payload.suppliers:
            ps = ProductSupplier(
                product_id=product.id,
                **sup_data.model_dump()
            )
            product.suppliers.append(ps)
            
        self.db.commit()
        self.db.refresh(product)
        return product

    def get_product(self, tenant_id: str, product_id: str, company_id: Optional[str] = None) -> Optional[Product]:
        query = self.db.query(Product).filter(
            Product.id == product_id,
            Product.tenant_id == tenant_id
        )
        if company_id:
            query = query.filter(Product.company_id == company_id)
            
        product = query.first()
        if product:
            self._attach_benefits(product)
            try:
                from src.modules.ibscbs.product_classification_service import resolve_product_ibscbs_enquadramento
                product.ibscbs_enquadramento = resolve_product_ibscbs_enquadramento(self.db, tenant_id, product)
            except Exception:
                product.ibscbs_enquadramento = None
        return product

    def list_products(
        self,
        tenant_id: str,
        q: Optional[str] = None,
        tipo: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
        company_id: Optional[str] = None,
        sales_budget_id: Optional[str] = None,
        licitacao_id: Optional[str] = None,
        sales_team_id: Optional[Any] = None,
        empresa_erp: Optional[str] = None,
        only_erp_correlated: Optional[bool] = None,
        only_available: Optional[bool] = None,
    ) -> List[Product]:
        query = self.db.query(Product).filter(Product.tenant_id == tenant_id)
        
        if company_id:
            query = query.filter(Product.company_id == company_id)
        
        budget = None
        lic = None
        linked_pb_product_ids = None
        is_strict_pb = False

        if sales_budget_id:
            from src.modules.sales_budgets.models import SalesBudget, SalesBudgetPurchaseBudget
            from src.modules.purchase_budgets.models import PurchaseBudget, PurchaseBudgetItem

            budget = self.db.query(SalesBudget).filter(SalesBudget.id == sales_budget_id).first()

            # Orçamentos de compra vinculados diretamente ou pela tabela associativa (M:N)
            linked_pb_ids_subq = self.db.query(SalesBudgetPurchaseBudget.purchase_budget_id).filter(
                SalesBudgetPurchaseBudget.sales_budget_id == sales_budget_id
            )
            linked_pb_product_ids = self.db.query(PurchaseBudgetItem.product_id).join(
                PurchaseBudget, PurchaseBudgetItem.budget_id == PurchaseBudget.id
            ).filter(
                or_(
                    PurchaseBudget.sales_budget_id == sales_budget_id,
                    PurchaseBudget.id.in_(linked_pb_ids_subq)
                ),
                PurchaseBudgetItem.product_id.isnot(None)
            )

        elif licitacao_id:
            from src.modules.licitacoes.models import Licitacao
            from src.modules.purchase_budgets.models import PurchaseBudget, PurchaseBudgetItem

            lic = self.db.query(Licitacao).filter(Licitacao.id == licitacao_id).first()
            linked_pb_product_ids = self.db.query(PurchaseBudgetItem.product_id).join(
                PurchaseBudget, PurchaseBudgetItem.budget_id == PurchaseBudget.id
            ).filter(
                PurchaseBudget.licitacao_id == licitacao_id,
                PurchaseBudgetItem.product_id.isnot(None)
            )

        has_custom_erp_order = None
        from src.modules.products.models import ProductInsideStock

        if empresa_erp:
            emp_str = str(empresa_erp).strip()
            # 1. Possui estoque registrado diretamente nesta empresa ERP (inclusive saldo 0)
            has_direct_erp = exists().where(
                and_(
                    ProductInsideStock.product_id == Product.id,
                    ProductInsideStock.empresa_erp == emp_str
                )
            )
            # 2. OU produto é correlacionado a outro produto que possui estoque nesta empresa ERP
            has_corr_erp = exists().where(
                and_(
                    ProductInsideStock.product_id == Product.correlated_product_id,
                    ProductInsideStock.empresa_erp == emp_str
                )
            )
            # 3. OU produto/serviço cadastrado no ERP
            has_service_erp = Product.codigo_service.isnot(None)
            erp_cond = or_(has_direct_erp, has_corr_erp, has_service_erp)

            if linked_pb_product_ids is not None:
                query = query.filter(or_(Product.id.in_(linked_pb_product_ids), erp_cond))
            else:
                query = query.filter(erp_cond)

            # Priorização na ordenação:
            # 1º: Saldo > 0 nesta empresa
            # 2º: Custo > 0 nesta empresa
            has_stock_pos = exists().where(
                and_(
                    ProductInsideStock.product_id == Product.id,
                    ProductInsideStock.empresa_erp == emp_str,
                    ProductInsideStock.saldo > 0
                )
            )
            has_cost_pos = exists().where(
                and_(
                    ProductInsideStock.product_id == Product.id,
                    ProductInsideStock.empresa_erp == emp_str,
                    ProductInsideStock.custo > 0
                )
            )
            has_custom_erp_order = (has_stock_pos, has_cost_pos)
        elif only_erp_correlated is not None:
            has_any_erp = (
                exists().where(
                    and_(
                        ProductInsideStock.product_id == Product.id,
                        ProductInsideStock.empresa_erp == "1"
                    )
                )
                | (Product.codigo_service != None)
                | (Product.correlated_product_id != None)
            )
            if only_erp_correlated:
                if linked_pb_product_ids is not None:
                    query = query.filter(or_(Product.id.in_(linked_pb_product_ids), has_any_erp))
                else:
                    query = query.filter(has_any_erp)
                has_stock_pos = exists().where(
                    and_(
                        ProductInsideStock.product_id == Product.id,
                        ProductInsideStock.empresa_erp == "1",
                        ProductInsideStock.saldo > 0
                    )
                )
                has_cost_pos = exists().where(
                    and_(
                        ProductInsideStock.product_id == Product.id,
                        ProductInsideStock.empresa_erp == "1",
                        ProductInsideStock.custo > 0
                    )
                )
                has_custom_erp_order = (has_stock_pos, has_cost_pos)
            else:
                query = query.filter(~has_any_erp)

        if only_available:
            from datetime import datetime, timezone, timedelta
            from src.modules.purchase_budgets.models import PurchaseBudget, PurchaseBudgetItem

            emp_filter = str(empresa_erp).strip() if empresa_erp else "1"
            now_utc = datetime.now(timezone.utc)
            today_date = now_utc.date()
            cutoff_30d = now_utc - timedelta(days=30)

            has_stock_available = exists().where(
                and_(
                    or_(
                        ProductInsideStock.product_id == Product.id,
                        ProductInsideStock.product_id == Product.correlated_product_id,
                    ),
                    ProductInsideStock.empresa_erp == emp_filter,
                    ProductInsideStock.saldo > 0,
                )
            )
            has_valid_quote = exists().where(
                and_(
                    PurchaseBudgetItem.product_id == Product.id,
                    PurchaseBudgetItem.budget_id == PurchaseBudget.id,
                    PurchaseBudget.tenant_id == tenant_id,
                    or_(
                        and_(
                            PurchaseBudget.validade.isnot(None),
                            PurchaseBudget.validade >= today_date,
                        ),
                        and_(
                            PurchaseBudget.validade.is_(None),
                            PurchaseBudget.data_vencimento_inicial.isnot(None),
                            or_(
                                PurchaseBudget.data_orcamento.is_(None),
                                PurchaseBudget.data_vencimento_inicial >= PurchaseBudget.data_orcamento,
                            ),
                            PurchaseBudget.data_vencimento_inicial >= now_utc,
                        ),
                        and_(
                            PurchaseBudget.validade.is_(None),
                            or_(
                                PurchaseBudget.data_vencimento_inicial.is_(None),
                                and_(
                                    PurchaseBudget.data_orcamento.isnot(None),
                                    PurchaseBudget.data_vencimento_inicial < PurchaseBudget.data_orcamento,
                                ),
                            ),
                            func.coalesce(PurchaseBudget.data_orcamento, PurchaseBudget.created_at) >= cutoff_30d,
                        ),
                    ),
                )
            )
            query = query.filter(or_(has_stock_available, has_valid_quote))

        # Regra de Equipe Comercial com utiliza_apenas_itens_erp
        # - Quando utiliza_apenas_itens_erp == True: traz todos os itens do estoque da Empresa 01 (Stelmat Novos), inclusive os zerados.
        # - Quando utiliza_apenas_itens_erp == False (ou não marcado): libera TODOS os registros de produtos cadastrados.
        effective_team_id = sales_team_id or (getattr(budget, "sales_team_id", None) if budget else None)
        has_stelseg_priority = None
        if effective_team_id and not empresa_erp:
            from src.modules.companies.models import SalesTeam

            team = self.db.query(SalesTeam).filter(SalesTeam.id == effective_team_id).first()
            if team and getattr(team, "utiliza_apenas_itens_erp", False):
                has_stelmat_novos = or_(
                    exists().where(
                        and_(
                            ProductInsideStock.product_id == Product.id,
                            ProductInsideStock.empresa_erp == "1"
                        )
                    ),
                    exists().where(
                        and_(
                            ProductInsideStock.product_id == Product.correlated_product_id,
                            ProductInsideStock.empresa_erp == "1"
                        )
                    ),
                    Product.codigo_service.isnot(None)
                )
                if linked_pb_product_ids is not None:
                    query = query.filter(or_(Product.id.in_(linked_pb_product_ids), has_stelmat_novos))
                else:
                    query = query.filter(has_stelmat_novos)

                has_stelseg_priority = exists().where(
                    and_(
                        ProductInsideStock.product_id == Product.id,
                        ProductInsideStock.empresa_erp == "1",
                        ProductInsideStock.saldo > 0
                    )
                )
        
        relevance_score = None
        if q and q.strip():
            q_stripped = q.strip()
            has_trailing_space = q.endswith(" ")
            raw_tokens = [t for t in re.split(r'[\s,;]+', q_stripped) if t]
            # Remove prefixos de rótulos caso o usuário copie e cole do card (ex: "SKU: PRD-3349", "Inside: 10057", "NCM: 85176262")
            label_words = {"sku", "sku:", "inside", "inside:", "erp", "erp:", "ncm", "ncm:", "cod", "cod:", "codigo", "codigo:", "código", "código:"}
            filtered_tokens = [t for t in raw_tokens if t.lower() not in label_words]
            tokens = filtered_tokens if filtered_tokens else raw_tokens

            q_clean = re.sub(r'\D', '', q_stripped)
            q_alnum = re.sub(r'[^a-zA-Z0-9]', '', q_stripped)

            u_nome = func.unaccent(Product.nome)
            u_cod = func.unaccent(func.coalesce(Product.codigo, ''))
            u_desc = func.unaccent(func.coalesce(Product.descricao, ''))
            u_marca = func.unaccent(func.coalesce(Product.marca, ''))
            u_fab = func.unaccent(func.coalesce(Product.fabricante, ''))
            u_cat = func.unaccent(func.coalesce(Product.categoria, ''))
            u_nome_alnum = func.regexp_replace(u_nome, '[^a-zA-Z0-9]', '', 'g')
            u_cod_alnum = func.regexp_replace(u_cod, '[^a-zA-Z0-9]', '', 'g')

            is_pure_code = re.sub(r'[\.\-\/\s]', '', q_stripped).isdigit()

            def _build_single_token_filter(tok: str, include_desc: bool = True):
                tok_clean = tok.strip().strip(':')
                if not tok_clean:
                    return True
                tok_digits = re.sub(r'\D', '', tok_clean)
                tok_alnum = re.sub(r'[^a-zA-Z0-9]', '', tok_clean)

                t_clauses = [
                    unaccent_ilike(Product.nome, tok_clean),
                    unaccent_ilike(func.coalesce(Product.codigo, ''), tok_clean),
                    unaccent_ilike(func.coalesce(Product.marca, ''), tok_clean),
                    unaccent_ilike(func.coalesce(Product.fabricante, ''), tok_clean),
                    func.coalesce(Product.ncm_codigo, '').ilike(f"%{tok_clean}%"),
                ]
                if include_desc:
                    t_clauses.append(unaccent_ilike(func.coalesce(Product.descricao, ''), tok_clean))
                    t_clauses.append(unaccent_ilike(func.coalesce(Product.categoria, ''), tok_clean))

                if tok_alnum and len(tok_alnum) >= 2:
                    t_clauses.append(u_nome_alnum.ilike(func.unaccent(f"%{tok_alnum}%")))
                    t_clauses.append(u_cod_alnum.ilike(func.unaccent(f"%{tok_alnum}%")))

                if tok_digits:
                    if len(tok_digits) >= 2:
                        t_clauses.append(func.coalesce(Product.ncm_codigo, '').ilike(f"%{tok_digits}%"))
                        t_clauses.append(func.coalesce(Product.codigo, '').ilike(f"%{tok_digits}%"))
                        t_clauses.append(func.cast(Product.codigo_service, String).ilike(f"%{tok_digits}%"))
                        t_clauses.append(
                            exists().where(
                                and_(
                                    ProductInsideStock.product_id == Product.id,
                                    func.cast(ProductInsideStock.cod_produto_erp, String).ilike(f"%{tok_digits}%")
                                )
                            )
                        )
                    if tok_digits.isdigit() and len(tok_digits) <= 9:
                        t_num = int(tok_digits)
                        t_clauses.append(Product.codigo_service == t_num)
                        t_clauses.append(
                            exists().where(
                                and_(
                                    ProductInsideStock.product_id == Product.id,
                                    ProductInsideStock.cod_produto_erp == t_num
                                )
                            )
                        )
                        t_clauses.append(
                            exists().where(
                                and_(
                                    ProductInsideStock.product_id == Product.correlated_product_id,
                                    ProductInsideStock.cod_produto_erp == t_num
                                )
                            )
                        )
                return or_(*t_clauses)

            # Cada token digitado deve estar presente em algum campo do produto (Nome, SKU, Inside ERP, NCM, Marca, Fabricante, Categoria ou Descrição)
            token_and_filter = and_(*[_build_single_token_filter(t, include_desc=True) for t in tokens])
            core_token_and_filter = and_(*[_build_single_token_filter(t, include_desc=False) for t in tokens])

            full_filters = [
                token_and_filter,
                unaccent_ilike(Product.nome, q_stripped),
                unaccent_ilike(Product.codigo, q_stripped),
            ]
            if q_alnum and len(q_alnum) >= 2:
                full_filters.append(u_nome_alnum.ilike(func.unaccent(f"%{q_alnum}%")))
                full_filters.append(u_cod_alnum.ilike(func.unaccent(f"%{q_alnum}%")))

            query = query.filter(or_(*full_filters))

            # --- PONTUAÇÃO DE RELEVÂNCIA TEXTUAL (CASE WHEN) ---
            relevance_whens = []

            # 1. Código exato / SKU exato / Código Inside ERP exato (Prioridade máxima)
            relevance_whens.append((u_cod.ilike(q_stripped), 1000))
            if q_alnum:
                relevance_whens.append((u_cod_alnum.ilike(q_alnum), 990))
            if q_clean and q_clean.isdigit() and len(q_clean) <= 9:
                q_num = int(q_clean)
                relevance_whens.append((Product.codigo_service == q_num, 985))
                relevance_whens.append((
                    exists().where(
                        and_(
                            ProductInsideStock.product_id == Product.id,
                            ProductInsideStock.cod_produto_erp == q_num
                        )
                    ), 980
                ))
                relevance_whens.append((
                    exists().where(
                        and_(
                            ProductInsideStock.product_id == Product.correlated_product_id,
                            ProductInsideStock.cod_produto_erp == q_num
                        )
                    ), 975
                ))
                relevance_whens.append((u_cod.ilike(f"PRD-{q_clean}"), 970))
                relevance_whens.append((u_cod.ilike(f"%{q_clean}"), 950))
            relevance_whens.append((u_cod.ilike(f"{q_stripped}%"), 900))

            # 2. Usuário digitou intencionalmente com espaço no final (ex: "mini ")
            q_escaped = re.escape(q_stripped)
            if has_trailing_space:
                relevance_whens.append((u_nome.op('~*')(rf'\m{q_escaped}\M\s+'), 850))
                relevance_whens.append((u_nome.ilike(func.unaccent(f"%{q}%")), 820))
                relevance_whens.append((u_nome.op('~*')(rf'\m{q_escaped}\M'), 800))
                relevance_whens.append((u_nome.op('~*')(rf'\m{q_escaped}'), 600))
            else:
                # 3. Usuário digitou sem espaço
                relevance_whens.append((u_nome.op('~*')(rf'^\s*{q_escaped}\M'), 850))
                relevance_whens.append((u_nome.op('~*')(rf'\m{q_escaped}\M'), 800))
                relevance_whens.append((u_nome.ilike(func.unaccent(f"{q_stripped}%")), 700))
                relevance_whens.append((u_nome.op('~*')(rf'\m{q_escaped}'), 600))

            # 4. Multi-token matches (ex: "fonte conv", "nobreak 1400 nhs" ou "camera 4mp intelbras")
            if len(tokens) > 1:
                relevance_whens.append((u_nome.ilike(func.unaccent(f"{q_stripped}%")), 920))
                relevance_whens.append((u_nome.ilike(func.unaccent(f"%{q_stripped}%")), 880))
                token_word_starts = [u_nome.op('~*')(rf'\m{re.escape(t)}') for t in tokens]
                relevance_whens.append((and_(*token_word_starts), 840))
                relevance_whens.append((and_(*[u_nome.ilike(func.unaccent(f"%{t}%")) for t in tokens]), 780))
                relevance_whens.append((core_token_and_filter, 600))
                relevance_whens.append((token_and_filter, 180))

            if has_trailing_space:
                relevance_whens.append((u_nome.ilike(func.unaccent(f"{q_stripped}%")), 500))
                relevance_whens.append((u_nome.ilike(func.unaccent(f"% {q_stripped}%")), 450))

            # 6. Substring no nome, marca ou modelo sem pontuação
            relevance_whens.append((u_nome.ilike(func.unaccent(f"%{q_stripped}%")), 300))
            if q_alnum and len(q_alnum) >= 2:
                relevance_whens.append((u_nome_alnum.ilike(func.unaccent(f"%{q_alnum}%")), 250))
            relevance_whens.append((or_(u_marca.ilike(func.unaccent(f"%{q_stripped}%")), u_fab.ilike(func.unaccent(f"%{q_stripped}%"))), 220))

            # 7. NCM parcial
            if q_clean:
                relevance_whens.append((Product.ncm_codigo.ilike(f"%{q_clean}%"), 150))

            relevance_score = case(*relevance_whens, else_=0)
        
        if tipo:
            query = query.filter(Product.tipo == tipo)

        order_clauses = []
        if relevance_score is not None:
            order_clauses.append(relevance_score.desc())

        if linked_pb_product_ids is not None:
            order_clauses.append(Product.id.in_(linked_pb_product_ids).desc())

        if has_custom_erp_order is not None:
            stock_pos, cost_pos = has_custom_erp_order
            order_clauses.extend([stock_pos.desc(), cost_pos.desc(), desc(Product.created_at)])
        elif has_stelseg_priority is not None:
            if 'has_stelmat_fallback_priority' in locals() and has_stelmat_fallback_priority is not None:
                order_clauses.extend([has_stelseg_priority.desc(), has_stelmat_fallback_priority.desc(), desc(Product.created_at)])
            else:
                order_clauses.extend([has_stelseg_priority.desc(), desc(Product.created_at)])
        else:
            order_clauses.append(desc(Product.created_at))

        query = query.order_by(*order_clauses)
            
        products = query.offset(skip).limit(limit).all()
        for p in products:
            self._attach_benefits(p)
            if getattr(p, "correlated_product_id", None):
                corr = getattr(p, "correlated_product", None)
                if not corr:
                    corr = self.db.query(Product).filter(Product.id == p.correlated_product_id).first()
                if corr and getattr(corr, "inside_stocks", None):
                    existing_emps = {str(s.empresa_erp) for s in (p.inside_stocks or [])}
                    combined = list(p.inside_stocks or [])
                    for cs in corr.inside_stocks:
                        if str(cs.empresa_erp) not in existing_emps:
                            combined.append(cs)
                            existing_emps.add(str(cs.empresa_erp))
                    p.inside_stocks = combined
        return products

    def update_product(self, tenant_id: str, product_id: str, payload: ProductUpdate, company_id: Optional[str] = None) -> Optional[Product]:
        product = self.get_product(tenant_id, product_id, company_id)
        if not product:
            return None
        
        # Validate product name length for updates
        if payload.nome and len(payload.nome) > 300:
            raise HTTPException(
                status_code=400,
                detail="Nome do produto muito grande - reduza a descrição"
            )
        
        update_data = payload.model_dump(exclude_unset=True, exclude={'suppliers'})
        for key, value in update_data.items():
            setattr(product, key, value)
            
        # Update suppliers list if provided
        if payload.suppliers is not None:
            # Explicitly delete old suppliers to avoid cascade/uniqueness issues
            self.db.query(ProductSupplier).filter(
                ProductSupplier.product_id == product.id
            ).delete(synchronize_session=False)
            self.db.flush()
            
            for sup_data in payload.suppliers:
                ps = ProductSupplier(
                    product_id=product.id,
                    supplier_id=sup_data.supplier_id,
                    codigo_externo=sup_data.codigo_externo,
                    unidade=sup_data.unidade,
                    fator_conversao=str(sup_data.fator_conversao)
                )
                self.db.add(ps)
            
        self.db.commit()
        self.db.refresh(product)
        return product

    def delete_product(self, tenant_id: str, product_id: str, company_id: Optional[str] = None) -> bool:
        product = self.get_product(tenant_id, product_id, company_id)
        if not product:
            return False
        
        try:
            self.db.delete(product)
            self.db.commit()
            return True
        except IntegrityError:
            self.db.rollback()
            raise HTTPException(status_code=400, detail="produto vinculado a formaçoes de preço, não é possivel exclusão!")

    def get_product_mva(self, tenant_id: str, ncm: str, company_id: str, finalidade: str) -> Optional[dict]:
        """
        Busca o MVA baseado no NCM, UF da Empresa e Finalidade.
        Regra: Hierarquia de NCM (ex: 8517.62 -> 8517.6)
        """
        if finalidade != "REVENDA" or not ncm:
            return None
            
        # 1. Get company state
        company = self.db.query(Company).filter(Company.id == company_id).first()
        if not company or not company.state_id:
            return None
            
        # 2. Clean NCM for lookup
        ncm_clean = re.sub(r'[^0-9]', '', ncm)
        
        # 3. Search in NCM ST Item hierarchy
        # We search for rules in the same tenant and state
        # Ordered by length of ncm_normalizado descending to get the most specific match first
        match = self.db.query(NcmStItem).join(NcmStHeader).filter(
            NcmStHeader.tenant_id == tenant_id,
            NcmStHeader.state_id == company.state_id,
            NcmStHeader.is_active == True,
            NcmStItem.is_active == True,
            # Hierarchical match logic: rule NCM is a prefix of product NCM
            func.length(NcmStItem.ncm_normalizado) >= 4,
            # Using cast/string ops to ensure prefix match
            # This is equivalent to: ncm_clean starting with NcmStItem.ncm_normalizado
            literal_column(f"'{ncm_clean}'").like(NcmStItem.ncm_normalizado + '%')
        ).order_by(desc(func.length(NcmStItem.ncm_normalizado))).first()

        if match:
            return {
                "mva_percent": float(match.mva_percent) if match.mva_percent else 0,
                "ncm_match": match.ncm_normalizado,
                "fundamento": match.fundamento,
                "descricao": match.descricao
            }
            
        return None

    def _attach_benefits(self, product: Product):
        """Atacha benefícios fiscais ao objeto de produto (não persistido no DB)"""
        if not product.ncm_codigo:
            product.tax_benefits = []
            return
            
        ncm_service = NcmService(self.db)
        benefits = ncm_service.get_linked_benefits(product.ncm_codigo)
        # Filtramos por tenant
        product.tax_benefits = [b for b in benefits if str(b.tenant_id) == str(product.tenant_id)]

from sqlalchemy import literal_column


def resolve_product_stock_and_cost(
    product: Any,
    sales_team_name: Optional[str] = None,
    sales_team_id: Optional[Any] = None,
    db: Optional[Session] = None
) -> dict:
    """
    Resolve a posição de estoque e custo ERP para o produto utilizando exclusivamente
    o estoque da Empresa 01 (STELMAT - Estoque NOVOS).
    """
    inside_stocks = list(getattr(product, "inside_stocks", []) or [])

    # Se o produto possui produto correlacionado, agrega posições da Empresa 01
    corr_product = getattr(product, "correlated_product", None)
    if not corr_product and getattr(product, "correlated_product_id", None) and db:
        corr_product = db.query(Product).filter(Product.id == product.correlated_product_id).first()

    if corr_product:
        corr_stocks = getattr(corr_product, "inside_stocks", []) or []
        for cs in corr_stocks:
            if not any(str(getattr(s, "empresa_erp", "")) == str(getattr(cs, "empresa_erp", "")) for s in inside_stocks):
                inside_stocks.append(cs)

    # Mapeamento estrito da Empresa 01 (Stelmat - Estoque NOVOS)
    s1 = next(
        (
            s for s in inside_stocks
            if str(getattr(s, "empresa_erp", "")) == "1"
            and str(getattr(s, "tipo_estoque", "NOVOS")).upper() in ("NOVOS", "NOVO")
        ),
        None
    )
    if not s1:
        s1 = next((s for s in inside_stocks if str(getattr(s, "empresa_erp", "")) == "1"), None)

    s1_saldo = float(getattr(s1, "saldo", 0) or 0) if s1 else float(getattr(product, "inside_cached_saldo", 0) or 0)
    s1_custo = float(getattr(s1, "custo", 0) or 0) if s1 else float(getattr(product, "inside_cached_custo", 0) or 0)
    if s1_custo <= 0 and getattr(product, "ultimo_preco_compra", None):
        s1_custo = float(product.ultimo_preco_compra or 0)

    is_erp_product = bool(s1 is not None or getattr(product, "codigo_service", None) is not None)

    if is_erp_product and getattr(product, "tipo", "EQUIPAMENTO") != "SERVICO":
        return {
            "cost": s1_custo,
            "saldo": s1_saldo,
            "empresa_erp": "1",
            "tipo_estoque": getattr(s1, "tipo_estoque", "NOVOS") if s1 else "NOVOS",
            "data_ultima_entrada": getattr(s1, "data_ultima_entrada", None) or getattr(product, "data_ultima_entrada", None),
            "is_fallback": False,
            "is_both_zero": s1_saldo <= 0,
            "is_erp": True
        }

    # Serviço ERP
    if getattr(product, "codigo_service", None) and getattr(product, "inside_cached_custo", None) and float(product.inside_cached_custo) > 0:
        return {
            "cost": float(product.inside_cached_custo),
            "saldo": 9999.0,
            "empresa_erp": "SERVICO",
            "tipo_estoque": "SERVICO",
            "data_ultima_entrada": getattr(product, "data_ultima_entrada", None),
            "is_fallback": False,
            "is_erp": True
        }

    return {
        "cost": float(getattr(product, "vlr_referencia_revenda", 0) or getattr(product, "vlr_referencia_uso_consumo", 0) or getattr(product, "ultimo_preco_compra", 0) or 0),
        "saldo": 0.0,
        "empresa_erp": None,
        "tipo_estoque": None,
        "data_ultima_entrada": getattr(product, "data_ultima_entrada", None),
        "is_fallback": False,
        "is_erp": False
    }