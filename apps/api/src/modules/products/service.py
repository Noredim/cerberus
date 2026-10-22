from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, exists, func, desc, case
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

    def _generate_sku(self, tenant_id: str) -> str:
        # Simple SKU generation: PRD-XXXX
        last_product = self.db.query(Product).filter(
            Product.tenant_id == tenant_id
        ).order_by(desc(Product.created_at)).first()
        
        count = self.db.query(Product).filter(Product.tenant_id == tenant_id).count()
        next_id = count + 1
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
        only_erp_correlated: Optional[bool] = None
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

            if not budget or not getattr(budget, "usar_produtos_gerais", False):
                is_strict_pb = True
                query = query.filter(Product.id.in_(linked_pb_product_ids))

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

            if not lic or not getattr(lic, "usar_produtos_gerais", False):
                is_strict_pb = True
                query = query.filter(Product.id.in_(linked_pb_product_ids))

        has_custom_erp_order = None
        from src.modules.products.models import ProductInsideStock

        if empresa_erp:
            emp_str = str(empresa_erp).strip()
            # 1. Possui estoque registrado diretamente nesta empresa ERP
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
            # 3. OU serviço cadastrado no ERP
            has_service_erp = and_(
                Product.tipo == "SERVICO",
                Product.codigo_service != None
            )
            erp_cond = or_(has_direct_erp, has_corr_erp, has_service_erp)

            if not is_strict_pb:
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
        elif only_erp_correlated:
            has_any_erp = exists().where(ProductInsideStock.product_id == Product.id) | (Product.codigo_service != None) | (Product.correlated_product_id != None)
            if not is_strict_pb:
                if linked_pb_product_ids is not None:
                    query = query.filter(or_(Product.id.in_(linked_pb_product_ids), has_any_erp))
                else:
                    query = query.filter(has_any_erp)

        # Regra de Equipe Comercial com utiliza_apenas_itens_erp
        effective_team_id = sales_team_id or (getattr(budget, "sales_team_id", None) if budget else None)
        has_stelseg_priority = None
        if effective_team_id and not empresa_erp:
            from src.modules.companies.models import SalesTeam

            team = self.db.query(SalesTeam).filter(SalesTeam.id == effective_team_id).first()
            if team and getattr(team, "utiliza_apenas_itens_erp", False):
                team_name_upper = (team.nome or "").upper()
                if "STELMAT" in team_name_upper:
                    # Equipe STELMAT: Apenas produtos com estoque na Empresa 01 tipo 'NOVOS'
                    has_stelmat_novos = exists().where(
                        and_(
                            ProductInsideStock.product_id == Product.id,
                            ProductInsideStock.empresa_erp == "1",
                            ProductInsideStock.tipo_estoque == "NOVOS"
                        )
                    )
                    if not is_strict_pb:
                        if linked_pb_product_ids is not None:
                            query = query.filter(or_(Product.id.in_(linked_pb_product_ids), has_stelmat_novos))
                        else:
                            query = query.filter(has_stelmat_novos)
                elif "STELSEG" in team_name_upper:
                    # Equipe STELSEG: Deve obrigatoriamente ter correlacionamento (Empresa 01 ou Empresa 02)
                    has_any_erp = exists().where(ProductInsideStock.product_id == Product.id) | (Product.codigo_service != None)
                    if not is_strict_pb:
                        if linked_pb_product_ids is not None:
                            query = query.filter(or_(Product.id.in_(linked_pb_product_ids), has_any_erp))
                        else:
                            query = query.filter(has_any_erp)
                    # Prioridade 1: Empresa 02 com saldo > 0
                    has_stelseg_priority = exists().where(
                        and_(
                            ProductInsideStock.product_id == Product.id,
                            ProductInsideStock.empresa_erp == "2",
                            ProductInsideStock.saldo > 0
                        )
                    )
                    # Prioridade 2: Fallback Empresa 01 com saldo > 0
                    has_stelmat_fallback_priority = exists().where(
                        and_(
                            ProductInsideStock.product_id == Product.id,
                            ProductInsideStock.empresa_erp == "1",
                            ProductInsideStock.saldo > 0
                        )
                    )
                else:
                    # Qualquer outra equipe com a flag ativada: obrigatoriamente correlacionado com ERP
                    has_any_erp = exists().where(ProductInsideStock.product_id == Product.id) | (Product.codigo_service != None)
                    if not is_strict_pb:
                        if linked_pb_product_ids is not None:
                            query = query.filter(or_(Product.id.in_(linked_pb_product_ids), has_any_erp))
                        else:
                            query = query.filter(has_any_erp)
        
        relevance_score = None
        if q and q.strip():
            q_stripped = q.strip()
            has_trailing_space = q.endswith(" ")
            tokens = [t for t in q_stripped.split() if t]
            q_clean = re.sub(r'\D', '', q_stripped)

            u_nome = func.unaccent(Product.nome)
            u_cod = func.unaccent(Product.codigo)

            # Se a busca for estritamente numérica ou formato de código (ex: "8504.40.40" ou "6917")
            is_pure_code = re.sub(r'[\.\-\/\s]', '', q_stripped).isdigit()

            # --- FILTROS WHERE ---
            nome_filters = [unaccent_ilike(Product.nome, q_stripped)]
            if len(tokens) > 1:
                nome_filters.append(and_(*[unaccent_ilike(Product.nome, t) for t in tokens]))

            filters = [
                or_(*nome_filters),
                unaccent_ilike(Product.codigo, q_stripped)
            ]
            if is_pure_code and q_clean:
                filters.append(Product.ncm_codigo.ilike(f"%{q_clean}%"))
                if q_clean.isdigit():
                    q_num = int(q_clean)
                    filters.append(Product.codigo_service == q_num)
                    filters.append(
                        exists().where(
                            and_(
                                ProductInsideStock.product_id == Product.id,
                                ProductInsideStock.cod_produto_erp == q_num
                            )
                        )
                    )
                    filters.append(
                        exists().where(
                            and_(
                                ProductInsideStock.product_id == Product.correlated_product_id,
                                ProductInsideStock.cod_produto_erp == q_num
                            )
                        )
                    )
            query = query.filter(or_(*filters))

            # --- PONTUAÇÃO DE RELEVÂNCIA TEXTUAL (CASE WHEN) ---
            relevance_whens = []

            # 1. Código exato / SKU exato (Prioridade máxima)
            relevance_whens.append((u_cod.ilike(q_stripped), 1000))
            if is_pure_code and q_clean and q_clean.isdigit():
                q_num = int(q_clean)
                relevance_whens.append((Product.codigo_service == q_num, 980))
                relevance_whens.append((
                    exists().where(
                        and_(
                            ProductInsideStock.product_id == Product.id,
                            ProductInsideStock.cod_produto_erp == q_num
                        )
                    ), 970
                ))
                relevance_whens.append((
                    exists().where(
                        and_(
                            ProductInsideStock.product_id == Product.correlated_product_id,
                            ProductInsideStock.cod_produto_erp == q_num
                        )
                    ), 960
                ))
            relevance_whens.append((u_cod.ilike(f"{q_stripped}%"), 900))

            # 2. Usuário digitou intencionalmente com espaço no final (ex: "mini ")
            # Prioridade absoluta para correspondências com o texto contendo o espaço ("mini rack", "nobreak mini iii", etc.)
            q_escaped = re.escape(q_stripped)
            if has_trailing_space:
                # Palavra exata seguida de espaço em branco (ex: "MINI SERVER", "NOBREAK MINI III")
                relevance_whens.append((u_nome.op('~*')(rf'\m{q_escaped}\M\s+'), 850))
                # Sequência literal digitada com espaço
                relevance_whens.append((u_nome.ilike(func.unaccent(f"%{q}%")), 820))
                # Palavra exata mesmo que termine com pontuação (ex: "... MINI/ ...")
                relevance_whens.append((u_nome.op('~*')(rf'\m{q_escaped}\M'), 800))
                # Palavra que começa com o termo (ex: "CANALETA MINICANAL")
                relevance_whens.append((u_nome.op('~*')(rf'\m{q_escaped}'), 600))
            else:
                # 3. Usuário digitou sem espaço ("mini")
                # 3.1 Começa com o termo como palavra no início do nome
                relevance_whens.append((u_nome.op('~*')(rf'^\s*{q_escaped}\M'), 850))
                # 3.2 Palavra inteira em qualquer posição (ex: "NOBREAK MINI III", "... MINI/ ...")
                relevance_whens.append((u_nome.op('~*')(rf'\m{q_escaped}\M'), 800))
                # 3.3 Começa o nome com o prefixo
                relevance_whens.append((u_nome.ilike(func.unaccent(f"{q_stripped}%")), 700))
                # 3.4 Palavra que começa com o termo (ex: "CANALETA MINICANAL")
                relevance_whens.append((u_nome.op('~*')(rf'\m{q_escaped}'), 600))

            # 4. Multi-token matches (ex: "nobreak 1000")
            if len(tokens) > 1:
                # Frase contígua
                relevance_whens.append((u_nome.ilike(func.unaccent(f"%{q_stripped}%")), 550))
                # Todos os tokens no início de palavras
                token_word_starts = [u_nome.op('~*')(rf'\m{re.escape(t)}') for t in tokens]
                relevance_whens.append((and_(*token_word_starts), 500))
                # Todos os tokens presentes em qualquer posição
                relevance_whens.append((and_(*[u_nome.ilike(func.unaccent(f"%{t}%")) for t in tokens]), 450))

            # 5. Quando digitado com espaço no final, mas item começa com o termo ou tem palavra iniciando com ele
            if has_trailing_space:
                relevance_whens.append((u_nome.ilike(func.unaccent(f"{q_stripped}%")), 500))
                relevance_whens.append((u_nome.ilike(func.unaccent(f"% {q_stripped}%")), 450))

            # 6. Substring genérica no meio de palavras (ex: "...ALUMINIO...")
            relevance_whens.append((u_nome.ilike(func.unaccent(f"%{q_stripped}%")), 200))

            # 7. NCM parcial
            if is_pure_code and q_clean:
                relevance_whens.append((Product.ncm_codigo.ilike(f"%{q_clean}%"), 100))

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
    Resolve a posição de estoque e custo ERP para o produto respeitando a regra em cascata:
    - Equipe Stelseg:
      1. Se Empresa 02 (Secundário) tem saldo > 0: adota Empresa 02 (saldo e custo).
      2. Se Empresa 02 tem saldo <= 0 (ou inexistente): fallback automático para Empresa 01 (Novos).
      3. Se ambas têm saldo <= 0: adota o custo cadastrado (Empresa 02 prioritário, depois Empresa 01), com saldo 0.
    - Equipe Stelmat:
      Estritamente Empresa 01 (Novos).
    - Outras equipes:
      Prioriza onde houver saldo positivo (> 0) ou custo válido.
    """
    if not sales_team_name and sales_team_id and db:
        from src.modules.companies.models import SalesTeam
        team = db.query(SalesTeam).filter(SalesTeam.id == sales_team_id).first()
        if team:
            sales_team_name = team.nome

    team_upper = (sales_team_name or "").upper()
    is_stelmat = "STELMAT" in team_upper

    inside_stocks = list(getattr(product, "inside_stocks", []) or [])

    # Se o produto possui produto correlacionado da outra empresa, busca e agrega as posições
    corr_product = getattr(product, "correlated_product", None)
    if not corr_product and getattr(product, "correlated_product_id", None) and db:
        corr_product = db.query(Product).filter(Product.id == product.correlated_product_id).first()

    if corr_product:
        corr_stocks = getattr(corr_product, "inside_stocks", []) or []
        for cs in corr_stocks:
            if not any(str(getattr(s, "empresa_erp", "")) == str(getattr(cs, "empresa_erp", "")) for s in inside_stocks):
                inside_stocks.append(cs)

    # Mapeamento por empresa ERP
    s2 = next((s for s in inside_stocks if str(getattr(s, "empresa_erp", "")) == "2"), None)
    s1 = next((s for s in inside_stocks if str(getattr(s, "empresa_erp", "")) == "1"), None)

    s2_saldo = float(getattr(s2, "saldo", 0) or 0) if s2 else 0.0
    s1_saldo = float(getattr(s1, "saldo", 0) or 0) if s1 else 0.0

    if is_stelmat:
        if s1:
            return {
                "cost": float(s1.custo or 0),
                "saldo": s1_saldo,
                "empresa_erp": "1",
                "tipo_estoque": getattr(s1, "tipo_estoque", "NOVOS"),
                "is_fallback": False,
                "is_erp": True
            }
    else:
        # Contexto Stelseg ou Geral
        # Prioridade 1: Empresa 02 com saldo > 0
        if s2 and s2_saldo > 0 and getattr(s2, "custo", None) and float(s2.custo) > 0:
            return {
                "cost": float(s2.custo),
                "saldo": s2_saldo,
                "empresa_erp": "2",
                "tipo_estoque": getattr(s2, "tipo_estoque", "ESTOQUE SECUNDARIO"),
                "is_fallback": False,
                "is_erp": True
            }
        # Prioridade 2 (Cascata): Fallback para Empresa 01 se Empresa 02 não tem saldo
        elif s1 and s1_saldo > 0 and getattr(s1, "custo", None) and float(s1.custo) > 0:
            return {
                "cost": float(s1.custo),
                "saldo": s1_saldo,
                "empresa_erp": "1",
                "tipo_estoque": getattr(s1, "tipo_estoque", "NOVOS"),
                "is_fallback": True,
                "is_erp": True
            }
        # Prioridade 3: Caso zerado nas duas posições (ou Empresa 02 zerada sem estoque em 01),
        # deve ser indicado como Stelmat Empresa 01 (NOVOS)
        elif (s1 or s2):
            chosen_cost = 0.0
            if s1 and getattr(s1, "custo", None) and float(s1.custo) > 0:
                chosen_cost = float(s1.custo)
            elif s2 and getattr(s2, "custo", None) and float(s2.custo) > 0:
                chosen_cost = float(s2.custo)
            elif getattr(product, "inside_cached_custo", None) and float(product.inside_cached_custo) > 0:
                chosen_cost = float(product.inside_cached_custo)

            return {
                "cost": chosen_cost,
                "saldo": 0.0,
                "empresa_erp": "1",  # SEMPRE INDICADO COMO STELMAT EMPRESA 01
                "tipo_estoque": getattr(s1, "tipo_estoque", "NOVOS") if s1 else "NOVOS",
                "is_fallback": True,
                "is_both_zero": True,
                "is_erp": True
            }

    # Serviço ERP
    if getattr(product, "codigo_service", None) and getattr(product, "inside_cached_custo", None) and float(product.inside_cached_custo) > 0:
        return {
            "cost": float(product.inside_cached_custo),
            "saldo": 9999.0,
            "empresa_erp": "SERVICO",
            "tipo_estoque": "SERVICO",
            "is_fallback": False,
            "is_erp": True
        }

    return {
        "cost": float(getattr(product, "vlr_referencia_revenda", 0) or getattr(product, "vlr_referencia_uso_consumo", 0) or 0),
        "saldo": 0.0,
        "empresa_erp": None,
        "tipo_estoque": None,
        "is_fallback": False,
        "is_erp": False
    }