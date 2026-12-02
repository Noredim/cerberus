from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from uuid import UUID
from typing import Optional

from src.core.database import get_db
from src.modules.auth.dependencies import get_current_user
from src.modules.users.models import User
from .service import InsideIntegrationService
from .schemas import (
    InsideTestConnectionResponse,
    InsideDryRunResponse,
    IntegrationLogsPaginated,
    BatchLinkRequest,
    BatchLinkResponse,
    LinkServiceCorrelationRequest,
    LinkProductCorrelationRequest,
    SendSalesBudgetToInsideResponse,
)

router = APIRouter(prefix="/companies/{company_id}/inside", tags=["Inside ERP Integration"])


@router.post("/test-connection", response_model=InsideTestConnectionResponse)
def test_inside_connection(
    company_id: UUID,
    target_env: str = Query("DEFAULT", description="Ambiente alvo: SERVICOS, PRODUTOS ou DEFAULT"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Testa a conectividade com o servidor Inside Service OnPremises (porta 65191)
    para o ambiente especificado (SERVICOS, PRODUTOS ou DEFAULT) e valida a chave Hash Token.
    """
    return InsideIntegrationService.test_connection(
        db=db,
        company_id=company_id,
        target_env=target_env,
        user_id=current_user.id,
    )


@router.post("/test-estoque-connection", response_model=InsideTestConnectionResponse)
def test_inside_estoque_connection(
    company_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Testa a conectividade com a API de Consulta de Estoque e Preços em Tempo Real
    e valida a chave X-API-KEY.
    """
    return InsideIntegrationService.test_estoque_connection(
        db=db,
        company_id=company_id,
        user_id=current_user.id,
    )


@router.get("/estoque/consulta")
def consultar_estoque_realtime(
    company_id: UUID,
    nome: Optional[str] = Query(None, description="Nome ou termo de busca do produto"),
    cod_produto: Optional[str] = Query(None, description="Código numérico do produto no ERP (codProduto)"),
    tipo_estoque: Optional[str] = Query(None, description="Tipo de estoque (ex: NOVOS, TODOS)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Consulta a posição de estoque, custos e preços de produtos em tempo real na API do Inside.
    """
    return InsideIntegrationService.consultar_estoque_realtime(
        db=db,
        company_id=company_id,
        nome=nome,
        cod_produto=cod_produto,
        tipo_estoque=tipo_estoque,
        user_id=current_user.id,
    )


@router.get("/logs", response_model=IntegrationLogsPaginated)
def get_inside_logs(
    company_id: UUID,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retorna o histórico paginado de logs de auditoria da integração Inside ERP.
    """
    return InsideIntegrationService.list_logs(
        db=db,
        company_id=company_id,
        page=page,
        size=size,
    )


@router.post("/sync/formas-pagamento")
def sync_formas_pagamento(
    company_id: UUID,
    target_env: str = Query("SERVICOS", description="Ambiente alvo: SERVICOS, PRODUTOS ou DEFAULT"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Sincroniza as Formas de Pagamento do Inside ERP com o Cerberus:
    consulta o ERP, cadastra novas formas e correlaciona as existentes.
    """
    return InsideIntegrationService.sync_formas_pagamento(
        db=db,
        company_id=company_id,
        user_id=current_user.id,
        target_env=target_env,
    )


@router.post("/dry-run/sales-budget/{budget_id}", response_model=InsideDryRunResponse)
def dry_run_sales_budget(
    company_id: UUID,
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Executa a simulação completa (Dry-Run) do envio de um orçamento para o Inside ERP,
    validando todos os de-paras e gerando os payloads sem persistir alterações reais no ERP.
    """
    return InsideIntegrationService.dry_run_sales_budget(
        db=db,
        company_id=company_id,
        budget_id=budget_id,
        user_id=current_user.id,
    )


@router.post("/products/{product_id}/sync")
def sync_product_stock(
    company_id: UUID,
    product_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Consulta o Inside ERP em tempo real para o produto e atualiza os campos de estoque/custo em cache.
    """
    return InsideIntegrationService.sync_product_stock(
        db=db,
        company_id=company_id,
        product_id=product_id,
        user_id=current_user.id,
    )


@router.get("/correlation/analysis")
def get_correlation_analysis(
    company_id: UUID,
    filter_stock_only: bool = Query(False, description="Filtrar apenas itens com saldo positivo"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retorna o levantamento de correlação entre os produtos do estoque Novos do Inside e os produtos do Cerberus.
    """
    return InsideIntegrationService.get_correlation_analysis(
        db=db,
        company_id=company_id,
        filter_stock_only=filter_stock_only,
    )


@router.post("/correlation/link")
def link_product_manually(
    company_id: UUID,
    product_id: UUID = Query(...),
    cod_produto: int = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Vincula manualmente um produto do Cerberus ao código do Inside ERP e sincroniza seu estoque.
    """
    return InsideIntegrationService.link_product_manually(
        db=db,
        company_id=company_id,
        product_id=product_id,
        cod_produto=cod_produto,
        user_id=current_user.id,
    )


@router.post("/correlation/auto-link-exact", response_model=BatchLinkResponse)
def auto_link_exact(
    company_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Vincula automaticamente todos os produtos que possuem correspondência exata de nome com o Inside ERP.
    """
    return InsideIntegrationService.auto_link_exact(
        db=db,
        company_id=company_id,
        user_id=current_user.id,
    )


@router.post("/correlation/batch-link", response_model=BatchLinkResponse)
def batch_link_products(
    company_id: UUID,
    payload: BatchLinkRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Vincula em lote uma lista de produtos selecionados no frontend com seus códigos do Inside ERP.
    """
    return InsideIntegrationService.batch_link_products(
        db=db,
        company_id=company_id,
        items=payload.items,
        user_id=current_user.id,
    )



@router.post("/correlation/import-product")
def import_product_from_inside(
    company_id: UUID,
    cod_produto: int = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Importa um produto novo do Inside ERP para a base do Cerberus já vinculado.
    """
    return InsideIntegrationService.import_product_from_inside(
        db=db,
        company_id=company_id,
        cod_produto=cod_produto,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
    )


@router.post("/sync-multi-stock")
def sync_multi_stock(
    company_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Executa a rotina completa de sincronização e correlação multi-empresa:
    1. Empresa 02 (Stelseg) - Estoque Secundário (prioritário)
    2. Empresa 01 (Stelmat) - Estoque Novos
    3. Serviços do ERP -> Cadastrados em produtos com categoria 'SERVIÇOS ERP'
    """
    return InsideIntegrationService.sync_multi_stock_complete(
        db=db,
        company_id=company_id,
        user_id=current_user.id,
    )


@router.get("/multi-stock-summary")
def get_multi_stock_summary(
    company_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retorna o panorama e indicadores agregados de estoques correlacionados
    para a interface do usuário.
    """
    return InsideIntegrationService.get_multi_stock_summary(
        db=db,
        company_id=company_id,
    )


@router.get("/catalog/produtos")
def search_inside_catalog_produtos(
    company_id: UUID,
    search: Optional[str] = Query(None, description="Descrição ou código do produto no Inside ERP"),
    cod_produto: Optional[int] = Query(None, description="Código exato do produto no Inside ERP"),
    page: int = Query(1, ge=1),
    size: int = Query(30, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Consulta o catálogo de Produtos do Inside ERP em tempo real (com status de operação)."""
    return InsideIntegrationService.search_inside_catalog_produtos(
        db=db,
        company_id=company_id,
        search=search,
        cod_produto=cod_produto,
        page=page,
        size=size,
    )


@router.get("/catalog/servicos")
def search_inside_catalog_servicos(
    company_id: UUID,
    search: Optional[str] = Query(None, description="Descrição ou código do serviço no Inside ERP"),
    cod_servico: Optional[int] = Query(None, description="Código exato do serviço no Inside ERP"),
    page: int = Query(1, ge=1),
    size: int = Query(30, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Consulta o catálogo de Serviços do Inside ERP em tempo real (com status de operação)."""
    return InsideIntegrationService.search_inside_catalog_servicos(
        db=db,
        company_id=company_id,
        search=search,
        cod_servico=cod_servico,
        page=page,
        size=size,
    )


@router.get("/correlation/products-list")
def list_products_for_correlation(
    company_id: UUID,
    search: Optional[str] = Query(None),
    only_pending: bool = Query(False),
    limit: int = Query(80, ge=1, le=300),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Lista Produtos Físicos do Cerberus separados de Serviços para correlação com codProduto do Inside."""
    return InsideIntegrationService.list_products_for_correlation(
        db=db,
        company_id=company_id,
        search=search,
        only_pending=only_pending,
        limit=limit,
    )


@router.post("/correlation/link-product")
def link_product_correlation(
    company_id: UUID,
    payload: LinkProductCorrelationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Correlaciona um Produto Físico do Cerberus a um codProduto ativo/em operação no Inside ERP."""
    uid = UUID(str(current_user.id)) if str(current_user.id).count("-") == 4 else None
    return InsideIntegrationService.link_product_correlation_validated(
        db=db,
        company_id=company_id,
        product_id=payload.product_id,
        cod_produto=payload.cod_produto,
        user_id=uid,
    )


@router.get("/correlation/services-list")
def list_services_for_correlation(
    company_id: UUID,
    search: Optional[str] = Query(None),
    only_pending: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Lista Kits de Recorrência Mensal / Instalação, Serviços Próprios e Serviços de Catálogo para correlação com codServico."""
    return InsideIntegrationService.list_services_for_correlation(
        db=db,
        company_id=company_id,
        search=search,
        only_pending=only_pending,
    )


@router.post("/correlation/link-service")
def link_service_correlation(
    company_id: UUID,
    payload: LinkServiceCorrelationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Correlaciona um Kit de Recorrência / Serviço do Cerberus a um codServico ativo/em operação no Inside ERP."""
    uid = UUID(str(current_user.id)) if str(current_user.id).count("-") == 4 else None
    return InsideIntegrationService.link_service_correlation_validated(
        db=db,
        company_id=company_id,
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        cod_servico=payload.cod_servico,
        user_id=uid,
    )


@router.post("/send/sales-budget/{budget_id}", response_model=SendSalesBudgetToInsideResponse)
def send_sales_budget_to_inside(
    company_id: UUID,
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Envia orçamento/venda aprovada ao Inside ERP (Empresa 1 - Stelmat) após validar 100% das correlações."""
    uid = UUID(str(current_user.id)) if str(current_user.id).count("-") == 4 else None
    return InsideIntegrationService.send_sales_budget_to_inside(
        db=db,
        company_id=company_id,
        budget_id=budget_id,
        user_id=uid,
    )

