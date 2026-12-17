import uuid
from typing import Optional, List, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime, timezone, timedelta
import unicodedata
import re
from decimal import Decimal
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from src.modules.companies.models import Company, CompanyInsideConfig
from src.modules.sales_budgets.models import SalesBudget, SalesBudgetItem
from src.modules.products.models import Product, ProductInsideStock
from src.modules.customers.models import Customer
from src.modules.professionals.models import Professional
from src.modules.payment_methods.models import FormaPagamento, FormaPagamentoParcela
from .models import IntegrationLog
from .client import InsideServiceClient, InsideEstoqueClient
from .schemas import (
    InsideTestConnectionResponse,
    InsideDryRunResponse,
    InsideMappingCheckItem,
    IntegrationLogsPaginated,
    IntegrationLogRead,
)


class InsideIntegrationService:

    @staticmethod
    def get_config(db: Session, company_id: UUID) -> CompanyInsideConfig:
        config = db.query(CompanyInsideConfig).filter(CompanyInsideConfig.company_id == company_id).first()
        if not config:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Integração Inside ERP não configurada para esta empresa."
            )
        return config

    @staticmethod
    def get_client(
        db: Session, 
        company_id: UUID, 
        target_env: str = "DEFAULT", 
        allow_inactive: bool = False
    ) -> InsideServiceClient:
        config = InsideIntegrationService.get_config(db, company_id)
        target_env = (target_env or "DEFAULT").upper()

        if target_env == "SERVICOS":
            base_url = config.servicos_base_url or config.base_url
            hash_token = config.servicos_hash_token or config.hash_token
            cod_unidade = config.servicos_cod_unidade if config.servicos_cod_unidade is not None else config.cod_unidade
            is_active = config.servicos_is_active if config.servicos_base_url else config.is_active
            env_name = "Base de Serviços (Ambiente A)"
        elif target_env == "PRODUTOS":
            base_url = config.produtos_base_url or config.base_url
            hash_token = config.produtos_hash_token or config.hash_token
            cod_unidade = config.produtos_cod_unidade if config.produtos_cod_unidade is not None else config.cod_unidade
            is_active = config.produtos_is_active if config.produtos_base_url else config.is_active
            env_name = "Base de Produtos (Ambiente B)"
        else:
            base_url = config.base_url or config.servicos_base_url or config.produtos_base_url
            hash_token = config.hash_token or config.servicos_hash_token or config.produtos_hash_token
            cod_unidade = config.cod_unidade if config.cod_unidade is not None else (config.servicos_cod_unidade or config.produtos_cod_unidade)
            is_active = config.is_active or config.servicos_is_active or config.produtos_is_active
            env_name = "Ambiente Geral"

        if not is_active and not allow_inactive:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Integração do {env_name} está inativa nas configurações da empresa."
            )
        if not base_url or not hash_token:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"URL Base e Hash Token do {env_name} são obrigatórios."
            )

        return InsideServiceClient(
            base_url=base_url,
            hash_token=hash_token,
            cod_unidade=cod_unidade,
        )

    @staticmethod
    def get_estoque_client(
        db: Session,
        company_id: UUID,
        allow_inactive: bool = False
    ) -> InsideEstoqueClient:
        config = InsideIntegrationService.get_config(db, company_id)
        if not config.estoque_is_active and not allow_inactive:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Integração de Consulta de Estoque em Tempo Real está inativa nas configurações da empresa."
            )
        if not config.estoque_base_url or not config.estoque_api_key:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="URL Base e Chave X-API-KEY da API de Estoque são obrigatórias."
            )
        return InsideEstoqueClient(
            base_url=config.estoque_base_url,
            api_key=config.estoque_api_key,
            empresa_id=config.estoque_cod_empresa,
            tipo_padrao=config.estoque_tipo_padrao or "NOVOS",
        )

    @staticmethod
    def log_request(
        db: Session,
        company_id: UUID,
        endpoint: str,
        http_method: str,
        status_code: int,
        request_payload: Optional[Any] = None,
        response_payload: Optional[Any] = None,
        latency_ms: Optional[int] = None,
        error_message: Optional[str] = None,
        user_id: Optional[UUID] = None,
    ) -> IntegrationLog:
        try:
            log_entry = IntegrationLog(
                id=uuid.uuid4(),
                company_id=company_id,
                integration_type="INSIDE_ERP",
                endpoint=endpoint,
                http_method=http_method,
                status_code=status_code,
                request_payload=request_payload,
                response_payload=response_payload,
                execution_time_ms=latency_ms,
                error_message=error_message,
                user_id=user_id,
                created_at=datetime.utcnow(),
            )
            db.add(log_entry)
            db.commit()
            db.refresh(log_entry)
            return log_entry
        except Exception as e:
            db.rollback()
            print(f"[INTEGRATION LOG ERROR] Failed to save log: {e}")
            return None

    @staticmethod
    def test_connection(
        db: Session,
        company_id: UUID,
        target_env: str = "DEFAULT",
        user_id: Optional[UUID] = None,
    ) -> InsideTestConnectionResponse:
        target_env = (target_env or "DEFAULT").upper()
        env_label = "Base de Serviços (A)" if target_env == "SERVICOS" else ("Base de Produtos (B)" if target_env == "PRODUTOS" else "Inside ERP")

        try:
            client = InsideIntegrationService.get_client(db, company_id, target_env=target_env, allow_inactive=True)
        except HTTPException as he:
            return InsideTestConnectionResponse(
                success=False,
                status_code=he.status_code,
                message=he.detail,
                latency_ms=0,
                error=he.detail,
            )

        status_code, res_json, latency_ms, error_msg = client.test_connection()
        success = (status_code == 200)

        # Gravar log de auditoria com identificador do ambiente
        InsideIntegrationService.log_request(
            db=db,
            company_id=company_id,
            endpoint=f"[{target_env}] /api/integracoes-terceiros/forma-pagamento/listar-formas-pagamento",
            http_method="GET",
            status_code=status_code,
            request_payload={"codUnidade": client.cod_unidade, "target_env": target_env, "base_url": client.base_url},
            response_payload=res_json,
            latency_ms=latency_ms,
            error_message=error_msg,
            user_id=user_id,
        )

        msg = f"Conexão com {env_label} estabelecida com sucesso!" if success else f"Falha na conexão com {env_label}: {error_msg or 'Erro desconhecido'}"
        return InsideTestConnectionResponse(
            success=success,
            status_code=status_code,
            message=msg,
            latency_ms=latency_ms,
            data=res_json,
            error=error_msg,
        )

    @staticmethod
    def test_estoque_connection(
        db: Session,
        company_id: UUID,
        user_id: Optional[UUID] = None,
    ) -> InsideTestConnectionResponse:
        try:
            client = InsideIntegrationService.get_estoque_client(db, company_id, allow_inactive=True)
        except HTTPException as he:
            return InsideTestConnectionResponse(
                success=False,
                status_code=he.status_code,
                message=he.detail,
                latency_ms=0,
                error=he.detail,
            )

        status_code, res_json, latency_ms, error_msg = client.test_connection()
        success = (status_code == 200)

        InsideIntegrationService.log_request(
            db=db,
            company_id=company_id,
            endpoint="[ESTOQUE_REALTIME] /api/consulta-produto",
            http_method="GET",
            status_code=status_code,
            request_payload={"base_url": client.base_url, "empresa_id": client.empresa_id},
            response_payload=res_json,
            latency_ms=latency_ms,
            error_message=error_msg,
            user_id=user_id,
        )

        msg = "Conexão com API de Estoque & Custos (Tempo Real) estabelecida com sucesso!" if success else (
            f"O servidor {client.base_url} recusou a conexão na porta 44923 ({error_msg}). "
            f"Verifique se o serviço da API de Estoque está ativo no servidor da Stelmat ou se exige VPN. "
            f"(Nota: o estoque local Stelmat - NOVOS permanece disponível com os últimos dados sincronizados)."
        )
        return InsideTestConnectionResponse(
            success=success,
            status_code=status_code,
            message=msg,
            latency_ms=latency_ms,
            data=res_json,
            error=error_msg,
        )

    KNOWN_BRANDS = [
        ("INTELBRAS", "INTELBRAS"),
        ("HIKVISION", "HIKVISION"),
        ("TP-LINK", "TP-LINK"),
        ("TPLINK", "TP-LINK"),
        ("CAMBIUM", "CAMBIUM"),
        ("MIKROTIK", "MIKROTIK"),
        ("PPA", "PPA"),
        ("JFL", "JFL"),
        ("SYSTIMAX", "SYSTIMAX"),
        ("SEAGATE", "SEAGATE"),
        ("WESTERN DIGITAL", "WESTERN DIGITAL"),
        ("WD", "WESTERN DIGITAL"),
        ("MOURA", "MOURA"),
        ("APC", "APC"),
        ("ELGIN", "ELGIN"),
        ("CISER", "CISER"),
        ("CORTAG", "CORTAG"),
        ("VONDER", "VONDER"),
        ("BESTFER", "BESTFER"),
        ("GAYA", "GAYA"),
        ("PRATIK", "PRATIK"),
        ("KAISE", "KAISE"),
        ("MEGATRON", "MEGATRON"),
        ("FIBERHOME", "FIBERHOME"),
        ("MAXMETAL", "MAXMETAL"),
        ("PANTANEIRO", "PANTANEIRO"),
        ("INCA", "INCA"),
        ("JOMARCA", "JOMARCA"),
        ("SYLC", "SYLC"),
        ("RUIJIE", "RUIJIE"),
        ("TOSHIBA", "TOSHIBA"),
        ("TOSCHIBA", "TOSHIBA"),
        ("LENOVO", "LENOVO"),
        ("MOTOROLA", "MOTOROLA"),
        ("QUALITRONIX", "QUALITRONIX"),
    ]

    @staticmethod
    def extract_brand_manufacturer(desc: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
        if not desc:
            return None, None
        d_upper = desc.upper()
        for brand_key, brand_name in InsideIntegrationService.KNOWN_BRANDS:
            pattern = r'\b' + re.escape(brand_key) + r'\b'
            if re.search(pattern, d_upper):
                return brand_name, brand_name
        return None, None

    @staticmethod
    def consultar_estoque_realtime(
        db: Session,
        company_id: UUID,
        nome: Optional[str] = None,
        cod_produto: Optional[str] = None,
        tipo_estoque: Optional[str] = None,
        user_id: Optional[UUID] = None,
    ) -> List[Dict[str, Any]]:
        client = InsideIntegrationService.get_estoque_client(db, company_id, allow_inactive=False)
        status_code, data, latency_ms, error_msg = client.consultar(
            nome=nome,
            cod_produto=cod_produto,
            tipo_estoque=tipo_estoque,
        )
        if status_code != 200 or data is None:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY if status_code == 0 else status_code,
                detail=f"Erro ao consultar API de estoque: {error_msg or 'Resposta inválida do servidor'}"
            )
        items = data if isinstance(data, list) else [data]
        for it in items:
            marca, fab = InsideIntegrationService.extract_brand_manufacturer(it.get("descricao"))
            it["marca"] = marca
            it["fabricante"] = fab
        return items

    @staticmethod
    def list_logs(
        db: Session,
        company_id: UUID,
        page: int = 1,
        size: int = 20,
    ) -> IntegrationLogsPaginated:
        query = db.query(IntegrationLog).filter(
            IntegrationLog.company_id == company_id,
            IntegrationLog.integration_type == "INSIDE_ERP",
        ).order_by(IntegrationLog.created_at.desc())

        total = query.count()
        items = query.offset((page - 1) * size).limit(size).all()

        return IntegrationLogsPaginated(
            items=[IntegrationLogRead.model_validate(item) for item in items],
            total=total,
            page=page,
            size=size,
        )

    @staticmethod
    def sync_formas_pagamento(
        db: Session,
        company_id: UUID,
        user_id: Optional[UUID] = None,
        target_env: str = "SERVICOS"
    ) -> Dict[str, Any]:
        """
        Consulta as formas de pagamento disponíveis no Inside ERP,
        cadastra novas formas no Cerberus e correlaciona as existentes (pelo codigo_service ou descrição).
        """
        company = db.query(Company).filter(Company.id == company_id).first()
        if not company:
            raise HTTPException(status_code=404, detail="Empresa não encontrada.")

        # Tenta consultar no ambiente solicitado (padrão SERVICOS / Base A) e, se responder HTML ou falhar,
        # tenta automaticamente a Base B (PRODUTOS) ou o endpoint oficial Stelmat (:9394)
        envs_to_try = [target_env]
        for fallback_env in ("PRODUTOS", "SERVICOS", "DEFAULT"):
            if fallback_env not in envs_to_try:
                envs_to_try.append(fallback_env)

        client = None
        status_code = 500
        res_json = None
        latency_ms = 0
        error_msg = None
        used_env = target_env

        for env_candidate in envs_to_try:
            try:
                cand_client = InsideIntegrationService.get_client(db, company_id, target_env=env_candidate, allow_inactive=True)
            except Exception:
                continue
            sc, rj, lat, err = cand_client.listar_formas_pagamento()
            is_html = isinstance(rj, dict) and "raw_text" in rj and "<!doctype html>" in str(rj["raw_text"]).lower()
            client = cand_client
            status_code, res_json, latency_ms, error_msg = sc, rj, lat, err
            used_env = env_candidate
            if sc == 200 and rj and not is_html:
                break

        if client is None:
            client = InsideIntegrationService.get_client(db, company_id, target_env=target_env, allow_inactive=True)
            status_code, res_json, latency_ms, error_msg = client.listar_formas_pagamento()

        # Gravar log de auditoria
        InsideIntegrationService.log_request(
            db=db,
            company_id=company_id,
            endpoint=f"[{used_env}] /api/integracoes-terceiros/forma-pagamento/listar-formas-pagamento",
            http_method="GET",
            status_code=status_code,
            request_payload={"target_env": used_env, "base_url": client.base_url},
            response_payload=res_json,
            latency_ms=latency_ms,
            error_message=error_msg,
            user_id=user_id,
        )

        if status_code != 200 or not res_json:
            detail = error_msg or f"Falha ao consultar formas de pagamento no Inside ERP (HTTP {status_code})."
            if isinstance(res_json, dict) and "raw_text" in res_json and "<!doctype html>" in str(res_json["raw_text"]).lower():
                detail = (
                    f"A URL configurada ({client.base_url}) respondeu como interface web (HTML) e não como API JSON do Inside Service. "
                    f"Utilize a URL da API Inside Service com a porta 9394: https://stelmat.insidesistemas.net:9394/api"
                )
            raise HTTPException(status_code=status_code if status_code >= 400 else 500, detail=detail)

        # Tratar formato retornado pelo Inside ERP
        items_data = []
        if isinstance(res_json, list):
            items_data = res_json
        elif isinstance(res_json, dict):
            if isinstance(res_json.get("data"), list):
                items_data = res_json["data"]
            elif isinstance(res_json.get("formasPagamento"), list):
                items_data = res_json["formasPagamento"]
            elif isinstance(res_json.get("itens"), list):
                items_data = res_json["itens"]
            elif "raw_text" in res_json and "<!doctype html>" in str(res_json["raw_text"]).lower():
                raise HTTPException(
                    status_code=400,
                    detail=f"A URL configurada ({client.base_url}) respondeu como interface web (HTML) e não como API JSON do Inside Service (porta padrão 65191)."
                )

        # Filtra apenas formas ATIVAS quando a API informar o status.
        # (O contrato oficial retorna somente codigoFormaPagamento/descricao; o filtro é defensivo.)
        def _is_inactive(it: Dict[str, Any]) -> bool:
            for key in ("ativo", "ativa", "isAtivo", "habilitado", "active"):
                if key in it and it[key] is not None:
                    v = it[key]
                    if isinstance(v, str):
                        v = v.strip().lower() in ("true", "1", "s", "sim", "ativo", "ativa")
                    return not bool(v)
            for key in ("inativo", "inativa", "isInativo", "bloqueado"):
                if key in it and it[key] is not None:
                    v = it[key]
                    if isinstance(v, str):
                        v = v.strip().lower() in ("true", "1", "s", "sim", "inativo", "inativa")
                    return bool(v)
            for key in ("situacao", "status"):
                v = it.get(key)
                if isinstance(v, str) and v.strip().upper() in ("I", "INATIVO", "INATIVA", "INACTIVE", "BLOQUEADO"):
                    return True
            return False

        total_inativas_ignoradas = 0
        if items_data:
            ativos = [it for it in items_data if isinstance(it, dict) and not _is_inactive(it)]
            total_inativas_ignoradas = len(items_data) - len(ativos)
            items_data = ativos

        if not items_data:
            return {
                "success": True,
                "total_processados": 0,
                "total_criados": 0,
                "total_atualizados": 0,
                "itens": [],
                "mensagem": "Nenhuma forma de pagamento retornada pelo Inside ERP."
            }

        total_criados = 0
        total_atualizados = 0
        synced_items = []

        for item in items_data:
            codigo = (
                item.get("codigoFormaPagamento") 
                or item.get("codFormaPagamento") 
                or item.get("codigo") 
                or item.get("formaPagamento") 
                or item.get("id") 
                or item.get("codForma")
            )
            descricao = item.get("descricao") or item.get("nome") or item.get("nomeFormaPagamento") or item.get("descricaoFormaPagamento") or f"Forma {codigo}"
            
            if codigo is not None:
                try:
                    codigo = int(codigo)
                except Exception:
                    pass

            descricao = str(descricao).strip()

            db_forma = None
            if codigo is not None:
                db_forma = db.query(FormaPagamento).filter(
                    FormaPagamento.tenant_id == company.tenant_id,
                    FormaPagamento.codigo_service == codigo
                ).first()
            
            if not db_forma:
                db_forma = db.query(FormaPagamento).filter(
                    FormaPagamento.tenant_id == company.tenant_id,
                    FormaPagamento.descricao.ilike(descricao)
                ).first()

            if db_forma:
                db_forma.codigo_service = codigo
                db_forma.ativo = True
                total_atualizados += 1
                action = "ATUALIZADO"
            else:
                db_forma = FormaPagamento(
                    id=uuid.uuid4(),
                    tenant_id=company.tenant_id,
                    descricao=descricao,
                    codigo_service=codigo,
                    tipo_uso="AMBOS",
                    tipo_distribuicao="PERCENTUAL",
                    taxa_juros_mensal=Decimal("0.000000"),
                    ativo=True,
                    is_default=False,
                    observacao="Importado automaticamente do ERP Inside"
                )
                db.add(db_forma)
                db.flush()

                parcelas_raw = item.get("parcelas") or item.get("condicoes") or []
                if isinstance(parcelas_raw, list) and len(parcelas_raw) > 0:
                    for idx, p in enumerate(parcelas_raw, start=1):
                        dias = int(p.get("dias") or p.get("intervaloDias") or 0)
                        perc = Decimal(str(p.get("percentual") or p.get("porcentagem") or (100.0 / len(parcelas_raw))))
                        desc_p = str(p.get("descricao") or f"{idx}ª Parcela ({dias} dias)")
                        db_p = FormaPagamentoParcela(
                            id=uuid.uuid4(),
                            forma_pagamento_id=db_forma.id,
                            sequencia=idx,
                            descricao=desc_p,
                            intervalo_dias=dias,
                            percentual=perc
                        )
                        db.add(db_p)
                else:
                    db_p = FormaPagamentoParcela(
                        id=uuid.uuid4(),
                        forma_pagamento_id=db_forma.id,
                        sequencia=1,
                        descricao="1ª Parcela",
                        intervalo_dias=0,
                        percentual=Decimal("100.0000")
                    )
                    db.add(db_p)

                total_criados += 1
                action = "CRIADO"

            synced_items.append({
                "id": str(db_forma.id),
                "codigo_service": codigo,
                "descricao": descricao,
                "acao": action
            })

        db.commit()

        return {
            "success": True,
            "total_processados": len(items_data),
            "total_criados": total_criados,
            "total_atualizados": total_atualizados,
            "itens": synced_items,
            "mensagem": f"Sincronização concluída: {total_criados} formas criadas e {total_atualizados} correlacionadas com sucesso."
        }

    @staticmethod
    def dry_run_sales_budget(
        db: Session,
        company_id: UUID,
        budget_id: UUID,
        user_id: Optional[UUID] = None,
    ) -> InsideDryRunResponse:
        # 1. Carregar orçamento
        budget = db.query(SalesBudget).filter(
            SalesBudget.id == budget_id,
            SalesBudget.company_id == company_id,
        ).first()

        if not budget:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Orçamento de venda não encontrado."
            )

        # 2. Obter configuração do Inside (se existir)
        config = db.query(CompanyInsideConfig).filter(CompanyInsideConfig.company_id == company_id).first()
        is_config_active = bool(config and config.is_active and config.base_url and config.hash_token)
        cod_unidade = config.cod_unidade if (config and config.cod_unidade is not None) else 0

        checklist: List[InsideMappingCheckItem] = []

        # 3. Validar Cliente
        customer = budget.customer
        if customer:
            tem_codigo = bool(customer.codigo_cliente_service)
            checklist.append(InsideMappingCheckItem(
                tipo="CLIENTE",
                item_id=str(customer.id),
                nome_descricao=customer.razao_social or customer.nome_fantasia or "Cliente",
                codigo_service=customer.codigo_cliente_service,
                status="OK" if tem_codigo else "OK", # Se não tiver codigo_cliente_service, será cadastrado como Prospect
                mensagem="Cliente com código direto no Inside" if tem_codigo else "Será cadastrado automaticamente como Prospect",
            ))
        else:
            checklist.append(InsideMappingCheckItem(
                tipo="CLIENTE",
                item_id=None,
                nome_descricao="Cliente não associado",
                codigo_service=None,
                status="PENDENTE",
                mensagem="Orçamento não possui cliente vinculado",
            ))

        # 4. Validar Vendedor / Responsável
        vendedor = budget.vendedor
        if vendedor:
            tem_codigo = bool(vendedor.codigo_service)
            checklist.append(InsideMappingCheckItem(
                tipo="VENDEDOR",
                item_id=str(vendedor.id),
                nome_descricao=vendedor.nome,
                codigo_service=vendedor.codigo_service,
                status="OK" if tem_codigo else "PENDENTE",
                mensagem="Vendedor correlacionado" if tem_codigo else "Vendedor sem 'codigo_service' cadastrado",
            ))
        else:
            checklist.append(InsideMappingCheckItem(
                tipo="VENDEDOR",
                item_id=None,
                nome_descricao="Vendedor não selecionado",
                codigo_service=None,
                status="PENDENTE",
                mensagem="Vendedor obrigatório para o Inside ERP",
            ))

        # 5. Validar Forma de Pagamento
        forma_pagamento = budget.forma_pagamento
        if forma_pagamento:
            tem_codigo = bool(forma_pagamento.codigo_service)
            checklist.append(InsideMappingCheckItem(
                tipo="FORMA_PAGAMENTO",
                item_id=str(forma_pagamento.id),
                nome_descricao=forma_pagamento.nome,
                codigo_service=forma_pagamento.codigo_service,
                status="OK" if tem_codigo else "PENDENTE",
                mensagem="Forma de pagamento correlacionada" if tem_codigo else "Forma de pagamento sem 'codigo_service'",
            ))
        else:
            checklist.append(InsideMappingCheckItem(
                tipo="FORMA_PAGAMENTO",
                item_id=None,
                nome_descricao="Forma de pagamento não definida",
                codigo_service=None,
                status="PENDENTE",
                mensagem="Forma de pagamento obrigatória para o Inside ERP",
            ))

        # 6. Validar Itens (Produtos e Serviços)
        produtos_list = []
        servicos_list = []

        for item in budget.items:
            if item.tipo_item == "PRODUTO" or item.product_id:
                prod = item.product
                nome = prod.nome if prod else (item.descricao_servico or "Produto")
                cod_service = prod.codigo_service if prod else None
                tem_codigo = bool(cod_service)
                checklist.append(InsideMappingCheckItem(
                    tipo="PRODUTO",
                    item_id=str(item.id),
                    nome_descricao=f"{nome} (Qtd: {item.quantidade})",
                    codigo_service=cod_service,
                    status="OK" if tem_codigo else "PENDENTE",
                    mensagem="Produto correlacionado" if tem_codigo else "Produto sem 'codigo_service' no catálogo",
                ))
                produtos_list.append({
                    "codProduto": cod_service or 0,
                    "descricao": nome,
                    "quantidade": float(item.quantidade or 1),
                    "unitario": float(item.preco_unitario or 0),
                    "cobraLocado": False,
                })
            else:
                # Serviço
                nome = item.descricao_servico or "Serviço"
                cod_service = None
                # Se houver serviço próprio associado futuramente
                checklist.append(InsideMappingCheckItem(
                    tipo="SERVICO",
                    item_id=str(item.id),
                    nome_descricao=f"{nome} (Qtd: {item.quantidade})",
                    codigo_service=cod_service,
                    status="OK" if cod_service else "PENDENTE",
                    mensagem="Serviço correlacionado" if cod_service else "Serviço sem 'codigo_service'",
                ))
                servicos_list.append({
                    "codServico": cod_service or 0,
                    "quantidade": float(item.quantidade or 1),
                    "unitario": float(item.preco_unitario or 0),
                })

        # 7. Montar os Payloads Simulados
        dt_emissao = (budget.data_orcamento or datetime.utcnow()).strftime("%Y-%m-%dT00:00:00")
        dt_vencimento = (budget.data_vencimento_inicial or budget.data_orcamento or datetime.utcnow()).strftime("%Y-%m-%dT00:00:00")

        prospect_payload = {
            "prospects": [
                {
                    "codUnidade": cod_unidade,
                    "nome": customer.razao_social if customer else "Cliente Cerberus",
                    "cpf": (customer.cpf_cnpj or "") if customer else "",
                    "codCliente": (customer.codigo_cliente_service or 0) if customer else 0,
                    "email": (customer.email or "") if customer else "",
                    "fone1": ((customer.telefone or customer.celular) or "") if customer else "",
                    "endereco": (customer.logradouro or "") if customer else "",
                    "numCasa": (customer.numero or "") if customer else "",
                    "bairro": (customer.bairro or "") if customer else "",
                    "estado": (customer.uf or "") if customer else "",
                    "cidade": (customer.municipio or "") if customer else "",
                    "cep": (customer.cep or "") if customer else "",
                    "vendedor": (vendedor.codigo_service if vendedor and vendedor.codigo_service else 0),
                }
            ]
        }

        orcamento_payload = {
            "codUnidade": cod_unidade,
            "empresa": 1,
            "codProspect": 0,
            "titulo": budget.titulo or f"Orçamento Cerberus #{budget.numero_orcamento or ''}",
            "modalidade": "V",
            "vendedor": vendedor.codigo_service if vendedor and vendedor.codigo_service else 0,
            "formaPagamento": forma_pagamento.codigo_service if forma_pagamento and forma_pagamento.codigo_service else 0,
            "validade": dt_vencimento,
            "emissao": dt_emissao,
        }

        produtos_payload = {
            "codInternoOrcamento": 0,
            "produtos": produtos_list,
        }

        servicos_payload = {
            "codInternoOrcamento": 0,
            "servicos": servicos_list,
        }

        antecipacao_payload = {
            "codUnidade": cod_unidade,
            "orcamentoPlanilha": 0,
            "formaPagamento": forma_pagamento.codigo_service if forma_pagamento and forma_pagamento.codigo_service else 0,
            "centroResultados": 0,
            "parcelas": [
                {
                    "dataVencimento": dt_vencimento,
                    "valorParcela": float(budget.valor_total or 0),
                }
            ],
        }

        total_itens = len(checklist)
        itens_pendentes = sum(1 for item in checklist if item.status == "PENDENTE")
        is_valid = (itens_pendentes == 0)

        # Gravar log da simulação Dry-Run
        InsideIntegrationService.log_request(
            db=db,
            company_id=company_id,
            endpoint="/dry-run/sales-budget",
            http_method="SIMULATION",
            status_code=200 if is_valid else 422,
            request_payload={"budget_id": str(budget_id)},
            response_payload={
                "is_valid": is_valid,
                "itens_analisados": total_itens,
                "itens_pendentes": itens_pendentes,
            },
            latency_ms=1,
            error_message="Existem itens com mapeamento pendente" if not is_valid else None,
            user_id=user_id,
        )

        msg = "Simulação concluída com sucesso! Todos os itens estão correlacionados para integração." if is_valid else f"Simulação identificou {itens_pendentes} item(ns) com mapeamento pendente para o Inside ERP."

        return InsideDryRunResponse(
            is_valid=is_valid,
            status_conexao=is_config_active,
            mensagem=msg,
            itens_analisados=total_itens,
            itens_pendentes=itens_pendentes,
            checklist=checklist,
            payloads={
                "prospect": prospect_payload,
                "orcamento": orcamento_payload,
                "produtos": produtos_payload if produtos_list else None,
                "servicos": servicos_payload if servicos_list else None,
                "antecipacao": antecipacao_payload,
            },
        )

    @staticmethod
    def _normalize_fiscal_code(val: Optional[Any], digits_only: bool = True) -> Optional[str]:
        if val is None:
            return None
        txt = str(val).strip()
        if not txt:
            return None
        if digits_only:
            digits = "".join(ch for ch in txt if ch.isdigit())
            return digits or None
        return txt

    @staticmethod
    def _apply_inside_fiscal_fields(
        db: Session,
        product: Product,
        raw_payload: Dict[str, Any],
        is_validated_override: Optional[bool] = None,
    ) -> None:
        """
        Atualiza NCM/NBS/CEST do produto a partir dos dados da Inside ERP,
        respeitando produtos que já possuem evidência fiscal VALIDADO manualmente.
        Também lê defensivamente eventuais campos futuros de CBS/IBS da Inside.
        """
        from src.modules.products.models import ProductFiscalEvidence

        if is_validated_override is None:
            is_validated = (
                db.query(ProductFiscalEvidence.id)
                .filter(
                    ProductFiscalEvidence.product_id == product.id,
                    ProductFiscalEvidence.status == "VALIDADO",
                )
                .first()
                is not None
            )
        else:
            is_validated = is_validated_override

        atual = raw_payload.get("atualizacao") if isinstance(raw_payload.get("atualizacao"), dict) else {}

        ncm_clean = InsideIntegrationService._normalize_fiscal_code(
            raw_payload.get("ncm") or atual.get("ncm"), digits_only=True
        )
        nbs_clean = InsideIntegrationService._normalize_fiscal_code(
            raw_payload.get("nbs") or raw_payload.get("nbsCodigo") or atual.get("nbs"), digits_only=True
        )
        cest_clean = InsideIntegrationService._normalize_fiscal_code(
            raw_payload.get("cest") or raw_payload.get("cestCodigo") or atual.get("cest"), digits_only=True
        )
        gtin_clean = InsideIntegrationService._normalize_fiscal_code(
            raw_payload.get("codigoBarras") or atual.get("codigoBarras"), digits_only=True
        )
        un_trib = (
            str(raw_payload.get("unidadeMedida") or atual.get("unidadeMedida") or raw_payload.get("unidade") or "").strip().upper()
            or None
        )

        if not is_validated:
            if ncm_clean and len(ncm_clean) == 8 and product.ncm_codigo != ncm_clean:
                product.ncm_codigo = ncm_clean
            elif ncm_clean and not product.ncm_codigo:
                product.ncm_codigo = ncm_clean
            if nbs_clean and product.nbs_codigo != nbs_clean:
                product.nbs_codigo = nbs_clean
            if cest_clean and product.cest_codigo != cest_clean:
                product.cest_codigo = cest_clean
            if gtin_clean and not product.gtin:
                product.gtin = gtin_clean
            if un_trib and not product.unidade_tributavel:
                product.unidade_tributavel = un_trib

        cst_inside = str(
            raw_payload.get("cstIbsCbs") or raw_payload.get("cst_ibscbs") or atual.get("cstIbsCbs") or ""
        ).strip() or None
        cclass_inside = str(
            raw_payload.get("cClassTribIbsCbs")
            or raw_payload.get("cClassTrib")
            or raw_payload.get("cclasstrib")
            or atual.get("cClassTribIbsCbs")
            or atual.get("cClassTrib")
            or ""
        ).strip() or None
        reducao_inside = raw_payload.get("reducaoIbsCbs")
        if reducao_inside is None:
            reducao_inside = atual.get("reducaoIbsCbs")

        if cst_inside or cclass_inside:
            red_txt = f" | Redução: {reducao_inside}%" if reducao_inside is not None else ""
            obs_text = f"Sincronizado via Inside ERP: CST {cst_inside or '-'} | cClassTrib {cclass_inside or '-'}{red_txt}"
            existing_ev = (
                db.query(ProductFiscalEvidence)
                .filter(
                    ProductFiscalEvidence.product_id == product.id,
                    ProductFiscalEvidence.responsavel_validacao == "SYNC_INSIDE_ERP",
                )
                .first()
            )
            target_status = "VALIDADO" if (cst_inside and cclass_inside and not is_validated) else (
                "DIVERGENTE_FORNECEDOR" if is_validated else "PENDENTE"
            )
            if existing_ev:
                existing_ev.ncm_codigo = ncm_clean or product.ncm_codigo
                existing_ev.nbs_codigo = nbs_clean or product.nbs_codigo
                existing_ev.observacoes = obs_text
                if existing_ev.status != "VALIDADO" and target_status == "VALIDADO":
                    existing_ev.status = "VALIDADO"
            else:
                db.add(
                    ProductFiscalEvidence(
                        tenant_id=product.tenant_id,
                        product_id=product.id,
                        ncm_codigo=ncm_clean or product.ncm_codigo,
                        nbs_codigo=nbs_clean or product.nbs_codigo,
                        responsavel_validacao="SYNC_INSIDE_ERP",
                        status=target_status,
                        observacoes=obs_text,
                    )
                )

    @staticmethod
    def sync_product_stock(
        db: Session,
        company_id: UUID,
        product_id: UUID,
        user_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        product = db.query(Product).filter(
            Product.id == product_id,
            Product.company_id == company_id,
        ).first()
        if not product:
            raise HTTPException(status_code=404, detail="Produto não encontrado nesta empresa.")

        data = None
        if product.codigo_service:
            results = InsideIntegrationService.consultar_estoque_realtime(
                db=db,
                company_id=company_id,
                cod_produto=str(product.codigo_service),
                user_id=user_id,
            )
            if results:
                data = results[0]

        if not data and product.nome:
            results = InsideIntegrationService.consultar_estoque_realtime(
                db=db,
                company_id=company_id,
                nome=product.nome,
                user_id=user_id,
            )
            if results:
                for item in results:
                    if item.get("descricao", "").strip().upper() == product.nome.strip().upper():
                        data = item
                        break
                if not data and len(results) == 1:
                    data = results[0]

        if not data:
            raise HTTPException(
                status_code=404,
                detail=f"Nenhum registro correspondente encontrado no Inside ERP para o produto '{product.nome}' (Cód. Service: {product.codigo_service or 'Não informado'})."
            )

        now = datetime.now(timezone.utc)
        if not product.codigo_service and data.get("codProduto"):
            try:
                product.codigo_service = int(data["codProduto"])
            except Exception:
                pass

        ncm_raw = str(data.get("ncm") or "").strip()
        data_entrada_raw = data.get("dataUltimaEntrada")
        dt_entrada = None
        if data_entrada_raw:
            try:
                dt_entrada = datetime.fromisoformat(str(data_entrada_raw).replace("Z", "+00:00"))
            except Exception:
                pass

        InsideIntegrationService._apply_inside_fiscal_fields(db, product, data)
        if dt_entrada:
            product.data_ultima_entrada = dt_entrada

        product.inside_cached_custo = data.get("custo")
        product.inside_cached_saldo = data.get("saldo")
        product.inside_cached_preco = data.get("preco")
        product.inside_cached_raw = data
        product.inside_last_sync_at = now
        db.commit()
        db.refresh(product)

        return {
            "success": True,
            "product_id": str(product.id),
            "codigo_service": product.codigo_service,
            "ncm": product.ncm_codigo,
            "data_ultima_entrada": product.data_ultima_entrada.isoformat() if product.data_ultima_entrada else None,
            "custo": float(product.inside_cached_custo or 0),
            "saldo": float(product.inside_cached_saldo or 0),
            "preco": float(product.inside_cached_preco or 0),
            "inside_last_sync_at": product.inside_last_sync_at.isoformat() if product.inside_last_sync_at else None,
            "raw": data,
        }

    @staticmethod
    def get_correlation_analysis(
        db: Session,
        company_id: UUID,
        filter_stock_only: bool = False,
    ) -> Dict[str, Any]:
        from difflib import SequenceMatcher

        def _norm(text: str) -> str:
            if not text:
                return ""
            t = unicodedata.normalize('NFKD', text).encode('ASCII', 'ignore').decode('ASCII')
            t = re.sub(r'[^a-zA-Z0-9]', ' ', t.upper())
            return ' '.join(t.split())

        inside_items = InsideIntegrationService.consultar_estoque_realtime(
            db=db,
            company_id=company_id,
            tipo_estoque="NOVOS",
        )

        if filter_stock_only:
            inside_items = [i for i in inside_items if (i.get("saldo") or 0) > 0]

        products = db.query(Product).filter(Product.company_id == company_id).all()
        products_by_cod_service = {p.codigo_service: p for p in products if p.codigo_service}
        products_by_exact_name = {p.nome.strip().upper(): p for p in products if p.nome}
        products_by_norm = {_norm(p.nome): p for p in products if p.nome}

        correlated_items = []
        summary = {
            "total_inside": len(inside_items),
            "linked_count": 0,
            "exact_match_count": 0,
            "high_similarity_count": 0,
            "medium_similarity_count": 0,
            "low_similarity_count": 0,
            "unmatched_count": 0,
        }

        for item in inside_items:
            cod_str = str(item.get("codProduto", "")).strip()
            cod_int = int(cod_str) if cod_str.isdigit() else None
            desc = item.get("descricao", "").strip()
            desc_upper = desc.upper()
            desc_norm = _norm(desc)

            matched_product = None
            tier = "UNMATCHED"
            ratio = 0.0

            if cod_int and cod_int in products_by_cod_service:
                matched_product = products_by_cod_service[cod_int]
                tier = "LINKED"
                ratio = 1.0
                summary["linked_count"] += 1
            elif desc_upper in products_by_exact_name:
                matched_product = products_by_exact_name[desc_upper]
                tier = "EXACT_MATCH"
                ratio = 1.0
                summary["exact_match_count"] += 1
            elif desc_norm in products_by_norm:
                matched_product = products_by_norm[desc_norm]
                tier = "EXACT_MATCH"
                ratio = 0.99
                summary["exact_match_count"] += 1
            else:
                best_ratio = 0.0
                best_p = None
                for p in products:
                    p_norm = _norm(p.nome)
                    r = SequenceMatcher(None, desc_norm, p_norm).ratio()
                    if r > best_ratio:
                        best_ratio = r
                        best_p = p

                ratio = round(best_ratio, 4)
                matched_product = best_p
                if ratio >= 0.80:
                    tier = "HIGH_SIMILARITY"
                    summary["high_similarity_count"] += 1
                elif ratio >= 0.50:
                    tier = "MEDIUM_SIMILARITY"
                    summary["medium_similarity_count"] += 1
                elif ratio >= 0.25:
                    tier = "LOW_SIMILARITY"
                    summary["low_similarity_count"] += 1
                else:
                    tier = "UNMATCHED"
                    summary["unmatched_count"] += 1
                    matched_product = None

            correlated_items.append({
                "inside": item,
                "tier": tier,
                "similarity_ratio": ratio,
                "is_linked": tier == "LINKED",
                "suggested_product": {
                    "id": str(matched_product.id),
                    "codigo": matched_product.codigo,
                    "nome": matched_product.nome,
                    "codigo_service": matched_product.codigo_service,
                    "ncm_codigo": matched_product.ncm_codigo,
                    "data_ultima_entrada": matched_product.data_ultima_entrada.isoformat() if matched_product.data_ultima_entrada else None,
                    "categoria": matched_product.categoria,
                    "part_number": matched_product.part_number,
                    "ultimo_preco_compra": float(matched_product.ultimo_preco_compra) if matched_product.ultimo_preco_compra else None,
                } if matched_product else None,
            })

        return {
            "summary": summary,
            "items": correlated_items,
        }

    @staticmethod
    def link_product_manually(
        db: Session,
        company_id: UUID,
        product_id: UUID,
        cod_produto: int,
        user_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        product = db.query(Product).filter(
            Product.id == product_id,
            Product.company_id == company_id,
        ).first()
        if not product:
            raise HTTPException(status_code=404, detail="Produto não encontrado.")

        product.codigo_service = cod_produto
        db.commit()
        return InsideIntegrationService.sync_product_stock(db, company_id, product_id, user_id=user_id)

    @staticmethod
    def auto_link_exact(
        db: Session,
        company_id: UUID,
        user_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        analysis = InsideIntegrationService.get_correlation_analysis(db, company_id)
        linked_count = 0
        errors = []

        for item_data in analysis.get("items", []):
            if item_data.get("tier") == "EXACT_MATCH" and item_data.get("suggested_product"):
                prod_id = UUID(item_data["suggested_product"]["id"])
                cod_prod_str = str(item_data["inside"].get("codProduto", ""))
                if cod_prod_str.isdigit():
                    try:
                        InsideIntegrationService.link_product_manually(
                            db=db,
                            company_id=company_id,
                            product_id=prod_id,
                            cod_produto=int(cod_prod_str),
                            user_id=user_id,
                        )
                        linked_count += 1
                    except Exception as e:
                        errors.append(f"Erro ao vincular {prod_id}: {str(e)}")

        return {
            "success": True,
            "linked_count": linked_count,
            "errors": errors,
            "message": f"{linked_count} produtos foram vinculados e sincronizados com o Inside ERP com sucesso."
        }

    @staticmethod
    def batch_link_products(
        db: Session,
        company_id: UUID,
        items: List[Any],
        user_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        linked_count = 0
        errors = []

        prod_map: Dict[UUID, int] = {}
        for it in items:
            p_id = getattr(it, "product_id", None) or (it.get("product_id") if isinstance(it, dict) else None)
            cod_prod = getattr(it, "cod_produto", None) or (it.get("cod_produto") if isinstance(it, dict) else None)
            if not p_id or cod_prod is None:
                continue
            try:
                p_uuid = UUID(str(p_id))
                prod_map[p_uuid] = int(cod_prod)
            except Exception as ex:
                errors.append(f"Item inválido ({p_id}): {str(ex)}")

        if prod_map:
            products = db.query(Product).filter(
                Product.id.in_(list(prod_map.keys())),
                Product.company_id == company_id,
            ).all()

            for p in products:
                p.codigo_service = prod_map[p.id]
                linked_count += 1

            db.commit()

            # Sincroniza o estoque individualmente
            for p in products:
                try:
                    InsideIntegrationService.sync_product_stock(db, company_id, p.id, user_id=user_id)
                except Exception:
                    pass

        return {
            "success": True,
            "linked_count": linked_count,
            "errors": errors,
            "message": f"{linked_count} produtos foram vinculados e sincronizados com sucesso."
        }

    @staticmethod
    def import_product_from_inside(
        db: Session,
        company_id: UUID,
        cod_produto: int,
        tenant_id: str,
        user_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        results = InsideIntegrationService.consultar_estoque_realtime(
            db=db,
            company_id=company_id,
            cod_produto=str(cod_produto),
            user_id=user_id,
        )
        if not results:
            raise HTTPException(status_code=404, detail="Produto não encontrado na API do Inside.")
        data = results[0]

        from src.modules.products.service import ProductService
        prod_service = ProductService(db)
        sku = prod_service._generate_sku(tenant_id)

        now = datetime.now(timezone.utc)
        marca, fab = InsideIntegrationService.extract_brand_manufacturer(data.get("descricao"))
        ncm_raw = str(data.get("ncm") or "").strip()
        data_entrada_raw = data.get("dataUltimaEntrada")
        dt_entrada = None
        if data_entrada_raw:
            try:
                dt_entrada = datetime.fromisoformat(str(data_entrada_raw).replace("Z", "+00:00"))
            except Exception:
                pass

        new_product = Product(
            tenant_id=tenant_id,
            company_id=company_id,
            codigo=sku,
            codigo_service=cod_produto,
            ncm_codigo=ncm_raw if ncm_raw else None,
            data_ultima_entrada=dt_entrada,
            nome=data.get("descricao", f"PRODUTO INSIDE {cod_produto}").strip().upper()[:300],
            descricao=data.get("descricao"),
            marca=marca,
            fabricante=fab,
            tipo="EQUIPAMENTO",
            finalidade="REVENDA",
            unidade="UN",
            ativo=True,
            inside_cached_custo=data.get("custo"),
            inside_cached_saldo=data.get("saldo"),
            inside_cached_preco=data.get("preco"),
            inside_cached_raw=data,
            inside_last_sync_at=now,
        )
        db.add(new_product)
        db.commit()
        db.refresh(new_product)

        return {
            "success": True,
            "product_id": str(new_product.id),
            "codigo": new_product.codigo,
            "nome": new_product.nome,
            "codigo_service": new_product.codigo_service,
            "ncm": new_product.ncm_codigo,
            "data_ultima_entrada": new_product.data_ultima_entrada.isoformat() if new_product.data_ultima_entrada else None,
            "custo": float(new_product.inside_cached_custo or 0),
            "saldo": float(new_product.inside_cached_saldo or 0),
        }

    @staticmethod
    def get_multi_stock_summary(
        db: Session,
        company_id: UUID,
    ) -> Dict[str, Any]:
        """Retorna o resumo estatístico dos estoques correlacionados e posições de ERP."""
        from sqlalchemy import func as sa_func

        # Totais de product_inside_stocks agrupados por (empresa_erp, tipo_estoque)
        stock_groups = db.query(
            ProductInsideStock.empresa_erp,
            ProductInsideStock.tipo_estoque,
            sa_func.count(ProductInsideStock.id).label("total_itens"),
            sa_func.sum(ProductInsideStock.saldo).label("saldo_total"),
            sa_func.count(sa_func.nullif(ProductInsideStock.saldo <= 0, True)).label("com_saldo_positivo"),
        ).join(Product, Product.id == ProductInsideStock.product_id).filter(
            Product.company_id == company_id
        ).group_by(
            ProductInsideStock.empresa_erp,
            ProductInsideStock.tipo_estoque
        ).all()

        stocks_summary = {}
        for row in stock_groups:
            key = f"empresa_{row.empresa_erp}_{row.tipo_estoque.lower().replace(' ', '_')}"
            stocks_summary[key] = {
                "empresa_erp": row.empresa_erp,
                "tipo_estoque": row.tipo_estoque,
                "total_itens": row.total_itens or 0,
                "saldo_total": float(row.saldo_total or 0),
                "com_saldo_positivo": row.com_saldo_positivo or 0,
            }

        total_produtos = db.query(sa_func.count(Product.id)).filter(
            Product.company_id == company_id,
            Product.tipo != "SERVICO"
        ).scalar() or 0

        total_servicos = db.query(sa_func.count(Product.id)).filter(
            Product.company_id == company_id,
            Product.tipo == "SERVICO"
        ).scalar() or 0

        produtos_vinculados = db.query(sa_func.count(sa_func.distinct(ProductInsideStock.product_id))).join(
            Product, Product.id == ProductInsideStock.product_id
        ).filter(
            Product.company_id == company_id
        ).scalar() or 0

        servicos_erp_vinculados = db.query(sa_func.count(Product.id)).filter(
            Product.company_id == company_id,
            Product.tipo == "SERVICO",
            Product.codigo_service != None
        ).scalar() or 0

        # Última sincronização registrada
        last_sync = db.query(sa_func.max(ProductInsideStock.last_sync_at)).join(
            Product, Product.id == ProductInsideStock.product_id
        ).filter(
            Product.company_id == company_id
        ).scalar()

        return {
            "stocks": stocks_summary,
            "total_produtos_catalogo": total_produtos,
            "total_servicos_catalogo": total_servicos,
            "produtos_com_vinculo_erp": produtos_vinculados,
            "servicos_com_vinculo_erp": servicos_erp_vinculados,
            "last_sync_at": last_sync.isoformat() if last_sync else None,
        }

    @staticmethod
    def sync_multi_stock_complete(
        db: Session,
        company_id: UUID,
        user_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """
        Executa a sincronização completa e correlação em 3 fases:
        1. Empresa 02 (Stelseg) - Tipo 'ESTOQUE SECUNDARIO' (primário)
        2. Empresa 01 (Stelmat) - Tipo 'NOVOS'
        3. Serviços do ERP (Ambiente A) -> Criados em products como tipo='SERVICO' e categoria='SERVIÇOS ERP'
        """
        import time
        from difflib import SequenceMatcher
        from src.modules.products.service import ProductService

        start_time = time.perf_counter()
        now = datetime.now(timezone.utc)

        # 1. Obter empresa e tenant
        company = db.query(Company).filter(Company.id == company_id).first()
        if not company:
            raise HTTPException(status_code=404, detail="Empresa não encontrada.")
        tenant_id = company.tenant_id

        # 2. Obter clientes da integração (Estoque :44923 + Catálogo/Serviços :9394)
        estoque_client = InsideIntegrationService.get_estoque_client(db, company_id, allow_inactive=False)
        catalogo_client = None
        try:
            catalogo_client = InsideIntegrationService.get_client(db, company_id, target_env="DEFAULT", allow_inactive=True)
        except Exception:
            catalogo_client = None
        servico_client = None
        try:
            servico_client = InsideIntegrationService.get_client(db, company_id, target_env="SERVICOS", allow_inactive=True)
        except Exception:
            servico_client = catalogo_client

        prod_service = ProductService(db)
        next_sku = prod_service.create_sku_allocator(tenant_id)

        def _norm(text: str) -> str:
            if not text:
                return ""
            t = unicodedata.normalize('NFKD', text).encode('ASCII', 'ignore').decode('ASCII')
            t = re.sub(r'[^a-zA-Z0-9]', ' ', t.upper())
            return ' '.join(t.split())

        def _spec_tokens(norm_text: str) -> set:
            """Extrai tokens alfanuméricos de especificação (ex: 7AH vs 45AH, 6X40, 5002) para detectar colisão legada."""
            toks = set()
            for tok in norm_text.split():
                if any(ch.isdigit() for ch in tok):
                    clean_tok = str(int(tok)) if tok.isdigit() else tok
                    toks.add(clean_tok)
            return toks

        def _is_conflicting_legacy_collision(prod_name: str, erp_desc: str) -> bool:
            n_prod = _norm(prod_name)
            n_erp = _norm(erp_desc)
            if not n_prod or not n_erp or n_prod == n_erp:
                return False
            sp_prod = _spec_tokens(n_prod)
            sp_erp = _spec_tokens(n_erp)
            # Se ambos possuem especificações numéricas (ex: 45AH vs 7AH) e há divergência mútua de números
            if sp_prod and sp_erp and sp_prod != sp_erp:
                only_prod = sp_prod - sp_erp
                only_erp = sp_erp - sp_prod
                if only_prod and only_erp:
                    return True
            if SequenceMatcher(None, n_prod, n_erp).ratio() < 0.65:
                return True
            return False

        # =========================================================================
        # FASE DE COLETA UNIFICADA — EMPRESA 01 (STELMAT / UNIDADE 2606)
        # Combina 100% do Catálogo Ativo da Empresa 01 (/integracoes-terceiros/produtos)
        # com a posição real de Estoque/Custos da Empresa 01 (/consulta-produto)
        # =========================================================================
        created_stelseg = [0]
        linked_stelseg = [0]
        stelseg_items: List[Dict[str, Any]] = []

        created_stelmat = [0]
        linked_stelmat = [0]
        uncollided_legacy = [0]
        unified_emp1_items: List[Dict[str, Any]] = []

        try:
            # 1) Coletar todo o catálogo ativo da Empresa 01 (codUnidade == 2606) na API :9394
            catalog_by_code: Dict[int, Dict[str, Any]] = {}
            if catalogo_client:
                raw_unit = int(catalogo_client.cod_unidade) if getattr(catalogo_client, "cod_unidade", None) else 2606
                target_unidade = 2606 if raw_unit in (0, 1) else raw_unit
                page_num = 1
                max_pages = 50
                while page_num <= max_pages:
                    st_cat, res_cat, _, _ = catalogo_client.listar_produtos(pagina=page_num, tamanho_pagina=500)
                    if st_cat != 200 or not isinstance(res_cat, dict):
                        break
                    batch_items = InsideIntegrationService._extract_inside_list(res_cat)
                    if not batch_items:
                        break
                    for cit in batch_items:
                        c_raw = cit.get("codProduto")
                        if c_raw is None or not str(c_raw).strip().isdigit():
                            continue
                        c_int = int(str(c_raw).strip())
                        c_unit = int(cit.get("codUnidade") or 0)
                        is_cancelled = bool(cit.get("cancelado", False))
                        is_blocked = bool(cit.get("produtoBloqueado", False))
                        if c_unit == target_unidade and not is_cancelled and not is_blocked:
                            catalog_by_code[c_int] = cit
                    total_pages = int((res_cat.get("data") or {}).get("paginas") or 1)
                    if page_num >= total_pages:
                        break
                    page_num += 1

            # 2) Coletar posição de estoque/custos da Empresa 01 na API :44923
            novos_by_code: Dict[int, Dict[str, Any]] = {}
            other_emp1_by_code: Dict[int, Dict[str, Any]] = {}

            status_code, raw_data, lat, err = estoque_client.consultar(tipo_estoque="TODOS", empresa_id="1")
            if status_code == 200 and isinstance(raw_data, list):
                for d in raw_data:
                    if str(d.get("empresa", "")).strip() != "1":
                        continue
                    c_str = str(d.get("codProduto", "")).strip()
                    if not c_str.isdigit():
                        continue
                    c_int = int(c_str)
                    t_est = str(d.get("tipoEstoque", "")).strip().upper()
                    if t_est in ("NOVOS", "NOVO", "ESTOQUE NOVOS"):
                        novos_by_code[c_int] = d
                    elif c_int not in other_emp1_by_code:
                        other_emp1_by_code[c_int] = d

            # 3) Montar lista unificada 1:1 por codProduto da Empresa 01
            all_emp1_codes = sorted(set(catalog_by_code.keys()) | set(novos_by_code.keys()) | set(other_emp1_by_code.keys()))

            if all_emp1_codes:
                for c_int in all_emp1_codes:
                    cat_row = catalog_by_code.get(c_int)
                    novos_row = novos_by_code.get(c_int)
                    alt_row = other_emp1_by_code.get(c_int)
                    alt_upd = (alt_row.get("atualizacao") or {}) if isinstance(alt_row, dict) and isinstance(alt_row.get("atualizacao"), dict) else {}
                    nov_upd = (novos_row.get("atualizacao") or {}) if isinstance(novos_row, dict) and isinstance(novos_row.get("atualizacao"), dict) else {}

                    if novos_row:
                        desc_final = str((cat_row or {}).get("descricao") or novos_row.get("descricao") or "").strip()
                        unidade_final = str((cat_row or {}).get("unidade") or nov_upd.get("unidadeMedida") or "UN").strip()[:20] or "UN"
                        merged = dict(novos_row)
                        merged["codProduto"] = str(c_int)
                        merged["descricao"] = desc_final
                        merged["unidade"] = unidade_final
                        merged["empresa"] = "1"
                        merged["tipoEstoque"] = "NOVOS"
                        unified_emp1_items.append(merged)
                    else:
                        # Produto cadastrado na Empresa 01 mas sem entrada/movimentação em NOVOS -> saldo NOVOS = 0.0
                        desc_final = str((cat_row or {}).get("descricao") or (alt_row or {}).get("descricao") or "").strip()
                        unidade_final = str((cat_row or {}).get("unidade") or alt_upd.get("unidadeMedida") or "UN").strip()[:20] or "UN"
                        ncm_final = str((alt_row or {}).get("ncm") or alt_upd.get("ncm") or "").strip()
                        custo_ref = float(alt_upd.get("valorUnitario") or (alt_row or {}).get("custo") or 0.0)
                        preco_ref = float(alt_upd.get("precoVenda") or (alt_row or {}).get("preco") or 0.0)
                        unified_emp1_items.append({
                            "empresa": "1",
                            "tipoEstoque": "NOVOS",
                            "codEstoque": "1",
                            "codProduto": str(c_int),
                            "descricao": desc_final,
                            "unidade": unidade_final,
                            "ncm": ncm_final,
                            "saldo": 0.0,
                            "custo": custo_ref,
                            "preco": preco_ref,
                            "dataUltimaEntrada": (alt_row or {}).get("dataUltimaEntrada"),
                            "origem_catalogo_sem_movimento_novos": True,
                        })

            # Remove posições legadas de outras empresas/estoques (ou vinculadas por engano a SERVICO) para manter apenas Stelmat - NOVOS 1:1
            db.query(ProductInsideStock).filter(
                ProductInsideStock.product_id.in_(
                    db.query(Product.id).filter(Product.company_id == company_id)
                ),
                (ProductInsideStock.empresa_erp != "1")
                | (~ProductInsideStock.tipo_estoque.in_(["NOVOS", "NOVO"]))
                | ProductInsideStock.product_id.in_(
                    db.query(Product.id).filter(Product.company_id == company_id, Product.tipo == "SERVICO")
                )
            ).delete(synchronize_session=False)
            db.flush()

            # 4) Carregar produtos existentes e sanear colisões legadas preservando histórico de cálculo
            products = db.query(Product).filter(Product.company_id == company_id).order_by(Product.created_at.asc()).all()
            existing_stocks = db.query(ProductInsideStock).join(
                Product, Product.id == ProductInsideStock.product_id
            ).filter(Product.company_id == company_id).all()

            # Fallback caso ambas APIs externas estejam temporariamente inacessíveis
            if not unified_emp1_items:
                unified_emp1_items = [
                    s.raw_data for s in existing_stocks
                    if str(s.empresa_erp) == "1"
                    and str(s.tipo_estoque).upper() in ["NOVOS", "NOVO"]
                    and isinstance(s.raw_data, dict)
                ]

            emp1_desc_by_code: Dict[int, str] = {
                int(it["codProduto"]): str(it.get("descricao") or "").strip()
                for it in unified_emp1_items
                if str(it.get("codProduto", "")).isdigit()
            }

            # Identificar produtos já referenciados em orçamentos/kits/licitações (para preservação total de histórico)
            from src.modules.sales_budgets.models import SalesBudgetItem, RentalBudgetItem
            from src.modules.purchase_budgets.models import PurchaseBudgetItem
            from src.modules.opportunity_kits.models import OpportunityKitItem, OpportunityKitCost
            from src.modules.licitacoes.models import LicitacaoItem

            referenced_prod_ids = set()
            for model_cls in (SalesBudgetItem, RentalBudgetItem, PurchaseBudgetItem, OpportunityKitItem, OpportunityKitCost, LicitacaoItem):
                if hasattr(model_cls, "product_id"):
                    rows_ref = db.query(model_cls.product_id).filter(model_cls.product_id.isnot(None)).distinct().all()
                    for (r_pid,) in rows_ref:
                        if r_pid:
                            referenced_prod_ids.add(r_pid)

            # Saneamento prévio de:
            # (a) duplicidades de codigo_service em produtos físicos;
            # (b) divergência entre Product.codigo_service e ProductInsideStock.cod_produto_erp;
            # (c) colisões difusas antigas (ex: PRD-0916 '12V 45AH' vinculado por engano ao #8611 '12V 7AH').
            stocks_by_prod_id: Dict[UUID, List[ProductInsideStock]] = {}
            for s in existing_stocks:
                stocks_by_prod_id.setdefault(s.product_id, []).append(s)

            prods_by_cod_service: Dict[int, Product] = {}
            prods_unlinked_by_norm: Dict[str, Product] = {}

            for p in products:
                if p.tipo == "SERVICO":
                    continue

                if p.codigo_service is not None:
                    erp_desc = emp1_desc_by_code.get(int(p.codigo_service))
                    # Se outro produto já ocupou este codigo_service, desvincula o excedente
                    if int(p.codigo_service) in prods_by_cod_service:
                        p.codigo_service = None
                        for st_old in stocks_by_prod_id.pop(p.id, []):
                            db.delete(st_old)
                        uncollided_legacy[0] += 1
                    elif erp_desc and _is_conflicting_legacy_collision(p.nome or "", erp_desc):
                        if p.id in referenced_prod_ids or (p.categoria or "").upper() != "PRODUTOS ERP":
                            # Preserva o produto histórico intacto (ex: PRD-0916 45AH) e libera o código #8611 para criar o item 7AH correto
                            p.codigo_service = None
                            p.inside_last_sync_at = None
                            p.inside_cached_saldo = None
                            p.inside_cached_custo = None
                            p.inside_cached_preco = None
                            p.inside_cached_raw = None
                            for st_old in stocks_by_prod_id.pop(p.id, []):
                                db.delete(st_old)
                            uncollided_legacy[0] += 1
                        else:
                            # Produto ERP órfão sem histórico: corrige nome/descrição oficial e mantém o código
                            p.nome = erp_desc.upper()[:300]
                            p.descricao = erp_desc
                            prods_by_cod_service[int(p.codigo_service)] = p
                    else:
                        prods_by_cod_service[int(p.codigo_service)] = p

                # Limpa registros de estoque cujo cod_produto_erp divergia de p.codigo_service
                if p.codigo_service is not None and p.id in stocks_by_prod_id:
                    kept_stocks = []
                    for st_row in stocks_by_prod_id[p.id]:
                        if int(st_row.cod_produto_erp or 0) != int(p.codigo_service):
                            db.delete(st_row)
                            uncollided_legacy[0] += 1
                        else:
                            kept_stocks.append(st_row)
                    stocks_by_prod_id[p.id] = kept_stocks
                elif p.codigo_service is None and p.id in stocks_by_prod_id:
                    # Caso tivesse stock sem codigo_service, verifica se o código já está alocado ou conflita
                    st_first = stocks_by_prod_id[p.id][0]
                    st_code = int(st_first.cod_produto_erp or 0)
                    erp_desc = emp1_desc_by_code.get(st_code, "")
                    if st_code > 0 and st_code not in prods_by_cod_service and not _is_conflicting_legacy_collision(p.nome or "", erp_desc):
                        p.codigo_service = st_code
                        prods_by_cod_service[st_code] = p
                    else:
                        for st_old in stocks_by_prod_id.pop(p.id, []):
                            db.delete(st_old)

                if p.codigo_service is None and p.nome:
                    norm_n = _norm(p.nome)
                    if norm_n and norm_n not in prods_unlinked_by_norm:
                        prods_unlinked_by_norm[norm_n] = p

            db.flush()

            from src.modules.products.models import ProductFiscalEvidence
            validated_evidence_product_ids = {
                row[0]
                for row in db.query(ProductFiscalEvidence.product_id)
                .filter(
                    ProductFiscalEvidence.tenant_id == tenant_id,
                    ProductFiscalEvidence.status == "VALIDADO",
                )
                .all()
            }

            stocks_by_key: Dict[Tuple[UUID, str, str], ProductInsideStock] = {}
            for p_id_k, st_list in stocks_by_prod_id.items():
                for s in st_list:
                    stocks_by_key[(p_id_k, str(s.empresa_erp), str(s.tipo_estoque).upper())] = s

            # 5) Sincronização estrita 1:1 (1 codProduto Empresa 01 == 1 Product + 1 ProductInsideStock)
            for it in unified_emp1_items:
                cod_str = str(it.get("codProduto", "")).strip()
                if not cod_str.isdigit():
                    continue
                cod_int = int(cod_str)
                desc = str(it.get("descricao", "")).strip()
                desc_norm = _norm(desc)
                unidade_it = str(it.get("unidade") or "UN").strip().upper()[:20] or "UN"

                matched_product = prods_by_cod_service.get(cod_int)
                if matched_product is None and desc_norm and desc_norm in prods_unlinked_by_norm:
                    # Apenas vincula por nome se for 100% idêntico E o produto ainda NÃO pertencer a outro código ERP
                    matched_product = prods_unlinked_by_norm.pop(desc_norm)

                custo_val = float(it.get("custo") or 0.0)
                saldo_val = float(it.get("saldo") or 0.0)
                preco_val = float(it.get("preco") or 0.0)
                cod_est = str(it.get("codEstoque") or "1")
                ncm_raw = str(it.get("ncm") or "").strip()
                data_entrada_raw = it.get("dataUltimaEntrada")
                dt_entrada = None
                if data_entrada_raw:
                    try:
                        dt_entrada = datetime.fromisoformat(str(data_entrada_raw).replace("Z", "+00:00"))
                    except Exception:
                        pass

                if matched_product:
                    linked_stelmat[0] += 1
                    matched_product.codigo_service = cod_int
                    prods_by_cod_service[cod_int] = matched_product

                    if not matched_product.ativo:
                        matched_product.ativo = True
                    if unidade_it and not matched_product.unidade:
                        matched_product.unidade = unidade_it
                    InsideIntegrationService._apply_inside_fiscal_fields(
                        db,
                        matched_product,
                        it,
                        is_validated_override=(matched_product.id in validated_evidence_product_ids),
                    )
                    if not matched_product.marca or not matched_product.fabricante:
                        m_ext, f_ext = InsideIntegrationService.extract_brand_manufacturer(desc)
                        if m_ext and not matched_product.marca:
                            matched_product.marca = m_ext
                        if f_ext and not matched_product.fabricante:
                            matched_product.fabricante = f_ext
                    if dt_entrada:
                        dt_new = dt_entrada.astimezone(timezone.utc) if dt_entrada.tzinfo else dt_entrada.replace(tzinfo=timezone.utc)
                        curr_dt = matched_product.data_ultima_entrada
                        dt_curr = (curr_dt.astimezone(timezone.utc) if curr_dt.tzinfo else curr_dt.replace(tzinfo=timezone.utc)) if curr_dt else None
                        if not dt_curr or dt_new >= dt_curr:
                            matched_product.data_ultima_entrada = dt_entrada
                            matched_product.data_ultimo_preco = dt_entrada

                    if custo_val > 0:
                        matched_product.ultimo_preco_compra = custo_val

                    matched_product.inside_cached_saldo = saldo_val
                    matched_product.inside_cached_custo = custo_val
                    matched_product.inside_cached_preco = preco_val
                    matched_product.inside_last_sync_at = now
                    matched_product.inside_cached_raw = it
                else:
                    created_stelmat[0] += 1
                    sku = next_sku()
                    marca, fab = InsideIntegrationService.extract_brand_manufacturer(desc)
                    matched_product = Product(
                        tenant_id=tenant_id,
                        company_id=company_id,
                        codigo=sku,
                        codigo_service=cod_int,
                        ncm_codigo=InsideIntegrationService._normalize_fiscal_code(ncm_raw, digits_only=True) if ncm_raw else None,
                        data_ultima_entrada=dt_entrada,
                        ultimo_preco_compra=custo_val if custo_val > 0 else None,
                        data_ultimo_preco=dt_entrada,
                        nome=desc.upper()[:300] if desc else f"PRODUTO ERP {cod_str}",
                        descricao=desc,
                        marca=marca,
                        fabricante=fab,
                        tipo="EQUIPAMENTO",
                        finalidade="REVENDA",
                        categoria="PRODUTOS ERP",
                        unidade=unidade_it,
                        ativo=True,
                        inside_cached_custo=custo_val,
                        inside_cached_saldo=saldo_val,
                        inside_cached_preco=preco_val,
                        inside_cached_raw=it,
                        inside_last_sync_at=now,
                    )
                    db.add(matched_product)
                    db.flush()
                    prods_by_cod_service[cod_int] = matched_product

                stock_key = (matched_product.id, "1", "NOVOS")
                if stock_key in stocks_by_key:
                    stock_record = stocks_by_key[stock_key]
                    stock_record.saldo = saldo_val
                    stock_record.custo = custo_val
                    stock_record.preco = preco_val
                    stock_record.cod_estoque = cod_est
                    stock_record.cod_produto_erp = cod_int
                    stock_record.tipo_estoque = "NOVOS"
                    if dt_entrada:
                        stock_record.data_ultima_entrada = dt_entrada
                    stock_record.last_sync_at = now
                    stock_record.raw_data = it
                else:
                    stock_record = ProductInsideStock(
                        product_id=matched_product.id,
                        empresa_erp="1",
                        tipo_estoque="NOVOS",
                        cod_estoque=cod_est,
                        cod_produto_erp=cod_int,
                        saldo=saldo_val,
                        custo=custo_val,
                        preco=preco_val,
                        data_ultima_entrada=dt_entrada,
                        last_sync_at=now,
                        raw_data=it,
                    )
                    db.add(stock_record)
                    stocks_by_key[stock_key] = stock_record

            stelmat_items = unified_emp1_items
            db.commit()
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"Erro durante a sincronização do Catálogo e Estoque Empresa 01 (Stelmat): {str(e)}"
            )

        # =========================================================================
        # FASE 3: SERVIÇOS DO ERP (Ambiente A) -> Categoria 'SERVIÇOS ERP', tipo='SERVICO'
        # =========================================================================
        created_services = 0
        linked_services = 0
        total_services_erp = 0
        try:
            if servico_client:
                st_serv, serv_data, lat_serv, err_serv = servico_client.listar_servicos(pagina=1, tamanho_pagina=500)
            else:
                st_serv, serv_data = 0, None
            if st_serv == 200 and serv_data:
                raw_inner = serv_data.get("data") if isinstance(serv_data, dict) else serv_data
                if isinstance(raw_inner, dict):
                    serv_list = raw_inner.get("itens") or raw_inner.get("data") or raw_inner.get("items") or []
                elif isinstance(raw_inner, list):
                    serv_list = raw_inner
                else:
                    serv_list = []
                total_services_erp = len(serv_list)

                # Mapa de serviços existentes na tabela products
                services_in_db = db.query(Product).filter(
                    Product.company_id == company_id,
                    Product.tipo == "SERVICO"
                ).all()
                srv_by_code: Dict[int, Product] = {p.codigo_service: p for p in services_in_db if p.codigo_service}
                srv_by_norm: Dict[str, Product] = {_norm(p.nome): p for p in services_in_db if p.nome}

                for s_item in serv_list:
                    cod_serv = s_item.get("codServico")
                    desc_serv = str(s_item.get("descricao", "")).strip()
                    desc_serv_norm = _norm(desc_serv)
                    custo_serv = float(s_item.get("custo") or 0.0)
                    preco_serv = float(s_item.get("valorUnitario") or 0.0)

                    matched_service = None
                    if cod_serv and cod_serv in srv_by_code:
                        matched_service = srv_by_code[cod_serv]
                    elif desc_serv_norm in srv_by_norm:
                        matched_service = srv_by_norm[desc_serv_norm]

                    if matched_service:
                        linked_services += 1
                        matched_service.codigo_service = cod_serv
                        matched_service.inside_cached_custo = custo_serv
                        matched_service.inside_cached_preco = preco_serv
                        matched_service.inside_last_sync_at = now
                        matched_service.inside_cached_raw = s_item
                    else:
                        created_services += 1
                        sku = next_sku()
                        new_srv = Product(
                            tenant_id=tenant_id,
                            company_id=company_id,
                            codigo=sku,
                            codigo_service=cod_serv,
                            nome=desc_serv.upper()[:300] if desc_serv else f"SERVIÇO ERP {cod_serv}",
                            descricao=desc_serv,
                            tipo="SERVICO",
                            finalidade="REVENDA",
                            categoria="SERVIÇOS ERP",
                            unidade="UN",
                            ativo=True,
                            inside_cached_custo=custo_serv,
                            inside_cached_saldo=0.0,
                            inside_cached_preco=preco_serv,
                            inside_cached_raw=s_item,
                            inside_last_sync_at=now,
                        )
                        db.add(new_srv)
                        srv_by_code[cod_serv] = new_srv
                        srv_by_norm[desc_serv_norm] = new_srv

                db.commit()
        except Exception as e:
            db.rollback()
            # Se a API de serviços falhar ou não estiver configurada, não aborta os estoques já salvos
            print(f"[WARN] Sincronização de serviços do Inside falhou: {e}")

        total_elapsed = round(time.perf_counter() - start_time, 2)
        com_saldo_pos = sum(1 for i in stelmat_items if float(i.get("saldo") or 0.0) > 0)

        return {
            "success": True,
            "message": "Sincronização integral da Empresa 01 (Catálogo + Estoque Novos) concluída com sucesso.",
            "execution_time_seconds": total_elapsed,
            "stelseg_secundario": {
                "total_erp": len(stelseg_items),
                "vinculados": linked_stelseg[0],
                "criados": created_stelseg[0],
                "saldo_total": sum(float(i.get("saldo") or 0.0) for i in stelseg_items),
            },
            "stelmat_novos": {
                "total_erp": len(stelmat_items),
                "vinculados": linked_stelmat[0],
                "criados": created_stelmat[0],
                "com_saldo_positivo": com_saldo_pos,
                "desvinculados_colisao": uncollided_legacy[0],
                "saldo_total": sum(float(i.get("saldo") or 0.0) for i in stelmat_items),
            },
            "servicos_erp": {
                "total_erp": total_services_erp,
                "vinculados": linked_services,
                "criados": created_services,
            },
        }

    # =========================================================================
    # CATÁLOGO SEPARADO E CORRELAÇÃO EXPLÍCITA (PRODUTOS x SERVIÇOS)
    # =========================================================================

    @staticmethod
    def _extract_inside_list(res_json: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if not isinstance(res_json, dict):
            return []
        data = res_json.get("data")
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        if isinstance(data, dict):
            for key in ("itens", "lista", "items", "data"):
                val = data.get(key)
                if isinstance(val, list):
                    return [x for x in val if isinstance(x, dict)]
            if "codCliente" in data or "codProduto" in data or "codServico" in data:
                return [data]
        return []

    @staticmethod
    def search_inside_catalog_produtos(
        db: Session,
        company_id: UUID,
        search: Optional[str] = None,
        cod_produto: Optional[int] = None,
        page: int = 1,
        size: int = 30,
    ) -> Dict[str, Any]:
        client = InsideIntegrationService.get_client(db, company_id, target_env="DEFAULT", allow_inactive=True)
        code_param = cod_produto
        desc_param = search.strip() if search else None
        if desc_param and desc_param.isdigit() and code_param is None:
            code_param = int(desc_param)
            desc_param = None

        st, res_json, _, err = client.listar_produtos(
            pagina=page,
            tamanho_pagina=size,
            descricao=desc_param,
            cod_produto=code_param,
        )
        if st != 200:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Falha ao consultar catálogo de Produtos no Inside ERP: {err or 'Erro desconhecido'}"
            )

        raw_items = InsideIntegrationService._extract_inside_list(res_json)
        items = []
        for it in raw_items:
            cancelado = bool(it.get("cancelado", False))
            bloqueado = bool(it.get("produtoBloqueado", False))
            items.append({
                "cod_produto": it.get("codProduto"),
                "descricao": (it.get("descricao") or "").strip(),
                "unidade": it.get("unidade") or "UN",
                "grupo_orcamento": it.get("grupoOrcamento"),
                "cancelado": cancelado,
                "produto_bloqueado": bloqueado,
                "em_operacao": (not cancelado) and (not bloqueado),
            })

        total = (res_json.get("data") or {}).get("total", len(items)) if isinstance(res_json, dict) and isinstance(res_json.get("data"), dict) else len(items)
        return {"items": items, "total": total, "page": page, "size": size}

    @staticmethod
    def search_inside_catalog_servicos(
        db: Session,
        company_id: UUID,
        search: Optional[str] = None,
        cod_servico: Optional[int] = None,
        page: int = 1,
        size: int = 30,
    ) -> Dict[str, Any]:
        client = InsideIntegrationService.get_client(db, company_id, target_env="DEFAULT", allow_inactive=True)
        code_param = cod_servico
        desc_param = search.strip() if search else None
        if desc_param and desc_param.isdigit() and code_param is None:
            code_param = int(desc_param)
            desc_param = None

        st, res_json, _, err = client.listar_servicos(
            pagina=page,
            tamanho_pagina=size,
            descricao=desc_param,
            cod_servico=code_param,
        )
        if st != 200:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Falha ao consultar catálogo de Serviços no Inside ERP: {err or 'Erro desconhecido'}"
            )

        raw_items = InsideIntegrationService._extract_inside_list(res_json)
        items = []
        for it in raw_items:
            inativo = bool(it.get("inativo", False))
            items.append({
                "cod_servico": it.get("codServico"),
                "descricao": (it.get("descricao") or "").strip(),
                "valor_unitario": float(it.get("valorUnitario") or 0.0),
                "inativo": inativo,
                "altera_descricao": bool(it.get("alteraDescricao", False)),
                "em_operacao": not inativo,
            })

        total = (res_json.get("data") or {}).get("total", len(items)) if isinstance(res_json, dict) and isinstance(res_json.get("data"), dict) else len(items)
        return {"items": items, "total": total, "page": page, "size": size}

    @staticmethod
    def list_products_for_correlation(
        db: Session,
        company_id: UUID,
        search: Optional[str] = None,
        only_pending: bool = False,
        limit: int = 80,
    ) -> List[Dict[str, Any]]:
        query = db.query(Product).filter(
            Product.company_id == company_id,
            Product.tipo != "SERVICO",
        )
        if search and search.strip():
            term = f"%{search.strip()}%"
            from sqlalchemy import or_, cast, String
            query = query.filter(
                or_(
                    Product.nome.ilike(term),
                    Product.codigo.ilike(term),
                    cast(Product.codigo_service, String).ilike(term),
                )
            )
        if only_pending:
            query = query.filter(Product.codigo_service.is_(None))

        prods = query.order_by(Product.ativo.desc(), Product.nome.asc()).limit(limit).all()
        result = []
        for p in prods:
            stock_emp1 = next((s for s in (p.inside_stocks or []) if str(s.empresa_erp) == "1"), None)
            cod_erp = p.codigo_service or (stock_emp1.cod_produto_erp if stock_emp1 and stock_emp1.cod_produto_erp else None)
            result.append({
                "product_id": str(p.id),
                "codigo": p.codigo,
                "nome": p.nome,
                "ativo": bool(p.ativo),
                "cod_produto_inside": cod_erp,
                "saldo_stelmat": float(stock_emp1.saldo) if stock_emp1 else float(p.inside_cached_saldo or 0.0),
                "is_correlated": bool(cod_erp and cod_erp > 0 and p.ativo),
            })
        return result

    @staticmethod
    def link_product_correlation_validated(
        db: Session,
        company_id: UUID,
        product_id: UUID,
        cod_produto: Optional[int],
        user_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        product = db.query(Product).filter(
            Product.id == product_id,
            Product.company_id == company_id,
            Product.tipo != "SERVICO",
        ).first()
        if not product:
            raise HTTPException(status_code=404, detail="Produto físico não encontrado no Cerberus.")

        if cod_produto is None or cod_produto <= 0:
            product.codigo_service = None
            db.commit()
            return {"success": True, "message": f"Correlação removida do produto {product.nome}.", "cod_produto": None}

        client = InsideIntegrationService.get_client(db, company_id, target_env="DEFAULT", allow_inactive=True)
        st, res_json, lat, err = client.listar_produtos(pagina=1, tamanho_pagina=10, cod_produto=cod_produto)
        InsideIntegrationService.log_request(
            db=db,
            company_id=company_id,
            endpoint="/api/integracoes-terceiros/produtos",
            http_method="GET",
            status_code=st,
            request_payload={"codProduto": cod_produto},
            response_payload=res_json,
            latency_ms=lat,
            error_message=err,
            user_id=user_id,
        )
        items = InsideIntegrationService._extract_inside_list(res_json)
        matched = next((x for x in items if int(x.get("codProduto") or 0) == int(cod_produto)), None)
        if not matched:
            raise HTTPException(
                status_code=400,
                detail=f"O código #{cod_produto} não existe no catálogo de Produtos do Inside ERP."
            )
        if bool(matched.get("cancelado", False)) or bool(matched.get("produtoBloqueado", False)):
            raise HTTPException(
                status_code=400,
                detail=f"O produto #{cod_produto} ({matched.get('descricao')}) está cancelado ou bloqueado no Inside ERP e não está em operação."
            )

        product.codigo_service = int(cod_produto)
        db.commit()
        return {
            "success": True,
            "message": f"Produto '{product.nome}' correlacionado ao Produto Inside #{cod_produto} ({matched.get('descricao')}).",
            "cod_produto": int(cod_produto),
            "inside_descricao": matched.get("descricao"),
        }

    @staticmethod
    def list_services_for_correlation(
        db: Session,
        company_id: UUID,
        search: Optional[str] = None,
        only_pending: bool = False,
    ) -> List[Dict[str, Any]]:
        from src.modules.opportunity_kits.models import OpportunityKit
        from src.modules.own_services.models import OwnService

        # Busca mapa de serviços do Inside para enriquecer status operacional
        inside_srv_map: Dict[int, Dict[str, Any]] = {}
        try:
            client = InsideIntegrationService.get_client(db, company_id, target_env="DEFAULT", allow_inactive=True)
            st, res_json, _, _ = client.listar_servicos(pagina=1, tamanho_pagina=200)
            if st == 200:
                for s_it in InsideIntegrationService._extract_inside_list(res_json):
                    c_id = s_it.get("codServico")
                    if c_id is not None:
                        inside_srv_map[int(c_id)] = {
                            "descricao": (s_it.get("descricao") or "").strip(),
                            "inativo": bool(s_it.get("inativo", False)),
                            "em_operacao": not bool(s_it.get("inativo", False)),
                        }
        except Exception:
            pass

        term_lower = search.strip().lower() if search and search.strip() else None
        results: List[Dict[str, Any]] = []

        # 1. Kits Globais de Recorrência Mensal / Instalação (ou sem itens físicos)
        global_kits = db.query(OpportunityKit).filter(
            OpportunityKit.company_id == company_id,
            OpportunityKit.sales_budget_id.is_(None),
            OpportunityKit.sales_proposal_id.is_(None),
            OpportunityKit.licitacao_id.is_(None),
        ).order_by(OpportunityKit.nome_kit.asc()).all()

        for k in global_kits:
            is_service_kit = (k.tipo_contrato in ("COMODATO", "LOCACAO", "INSTALACAO")) or (len(k.items or []) == 0)
            if not is_service_kit:
                continue
            cod = getattr(k, "codigo_service", None)
            k_ativo = bool(getattr(k, "ativo", True))
            if only_pending and cod:
                continue
            if term_lower and term_lower not in (k.nome_kit or "").lower() and term_lower not in str(cod or ""):
                continue
            ins_info = inside_srv_map.get(int(cod)) if cod else None
            results.append({
                "entity_type": "KIT",
                "entity_type_label": f"Kit ({k.tipo_contrato})",
                "entity_id": str(k.id),
                "codigo": "KIT",
                "nome": k.nome_kit,
                "ativo": k_ativo,
                "cod_servico_inside": cod,
                "inside_descricao": ins_info["descricao"] if ins_info else None,
                "inside_em_operacao": ins_info["em_operacao"] if ins_info else (None if not cod else True),
                "is_correlated": bool(cod and cod > 0 and k_ativo and (ins_info["em_operacao"] if ins_info else True)),
            })

        # 2. Serviços Próprios (OwnService)
        own_svcs = db.query(OwnService).filter(OwnService.company_id == company_id).order_by(OwnService.nome_servico.asc()).all()
        for s in own_svcs:
            cod = s.codigo_service
            s_ativo = bool(s.ativo)
            if only_pending and cod:
                continue
            if term_lower and term_lower not in (s.nome_servico or "").lower() and term_lower not in str(cod or ""):
                continue
            ins_info = inside_srv_map.get(int(cod)) if cod else None
            results.append({
                "entity_type": "OWN_SERVICE",
                "entity_type_label": "Serviço Próprio",
                "entity_id": str(s.id),
                "codigo": f"SRV-{s.vigencia}",
                "nome": s.nome_servico,
                "ativo": s_ativo,
                "cod_servico_inside": cod,
                "inside_descricao": ins_info["descricao"] if ins_info else None,
                "inside_em_operacao": ins_info["em_operacao"] if ins_info else (None if not cod else True),
                "is_correlated": bool(cod and cod > 0 and s_ativo and (ins_info["em_operacao"] if ins_info else True)),
            })

        # 3. Itens de Catálogo com tipo = 'SERVICO'
        prod_svcs = db.query(Product).filter(
            Product.company_id == company_id,
            Product.tipo == "SERVICO",
        ).order_by(Product.nome.asc()).all()
        for p in prod_svcs:
            cod = p.codigo_service
            p_ativo = bool(p.ativo)
            if only_pending and cod:
                continue
            if term_lower and term_lower not in (p.nome or "").lower() and term_lower not in (p.codigo or "").lower() and term_lower not in str(cod or ""):
                continue
            ins_info = inside_srv_map.get(int(cod)) if cod else None
            results.append({
                "entity_type": "PRODUCT_SERVICE",
                "entity_type_label": "Serviço Catálogo",
                "entity_id": str(p.id),
                "codigo": p.codigo,
                "nome": p.nome,
                "ativo": p_ativo,
                "cod_servico_inside": cod,
                "inside_descricao": ins_info["descricao"] if ins_info else None,
                "inside_em_operacao": ins_info["em_operacao"] if ins_info else (None if not cod else True),
                "is_correlated": bool(cod and cod > 0 and p_ativo and (ins_info["em_operacao"] if ins_info else True)),
            })

        return results

    @staticmethod
    def link_service_correlation_validated(
        db: Session,
        company_id: UUID,
        entity_type: str,
        entity_id: UUID,
        cod_servico: Optional[int],
        user_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        from src.modules.opportunity_kits.models import OpportunityKit
        from src.modules.own_services.models import OwnService

        etype = (entity_type or "").strip().upper()
        target_obj = None
        target_name = ""

        if etype == "KIT":
            target_obj = db.query(OpportunityKit).filter(
                OpportunityKit.id == entity_id,
                OpportunityKit.company_id == company_id,
            ).first()
            if target_obj:
                target_name = target_obj.nome_kit
        elif etype == "OWN_SERVICE":
            target_obj = db.query(OwnService).filter(
                OwnService.id == entity_id,
                OwnService.company_id == company_id,
            ).first()
            if target_obj:
                target_name = target_obj.nome_servico
        elif etype == "PRODUCT_SERVICE":
            target_obj = db.query(Product).filter(
                Product.id == entity_id,
                Product.company_id == company_id,
                Product.tipo == "SERVICO",
            ).first()
            if target_obj:
                target_name = target_obj.nome
        else:
            raise HTTPException(status_code=400, detail=f"Tipo de entidade de serviço inválido: {entity_type}")

        if not target_obj:
            raise HTTPException(status_code=404, detail="Registro de serviço não encontrado no Cerberus.")

        if cod_servico is None or cod_servico <= 0:
            target_obj.codigo_service = None
            if etype == "KIT" and target_obj.sales_budget_id is None:
                # Limpa também clones em vendas ainda não sincronizadas
                clones = db.query(OpportunityKit).join(
                    SalesBudget, SalesBudget.id == OpportunityKit.sales_budget_id
                ).filter(
                    OpportunityKit.company_id == company_id,
                    OpportunityKit.nome_kit == target_obj.nome_kit,
                    SalesBudget.inside_orcamento_id.is_(None),
                ).all()
                for cl in clones:
                    cl.codigo_service = None
            db.commit()
            return {"success": True, "message": f"Correlação removida de '{target_name}'.", "cod_servico": None}

        # Valida em tempo real no catálogo de Serviços do Inside ERP
        client = InsideIntegrationService.get_client(db, company_id, target_env="DEFAULT", allow_inactive=True)
        st, res_json, lat, err = client.listar_servicos(pagina=1, tamanho_pagina=10, cod_servico=cod_servico)
        InsideIntegrationService.log_request(
            db=db,
            company_id=company_id,
            endpoint="/api/integracoes-terceiros/servicos",
            http_method="GET",
            status_code=st,
            request_payload={"codServico": cod_servico},
            response_payload=res_json,
            latency_ms=lat,
            error_message=err,
            user_id=user_id,
        )
        items = InsideIntegrationService._extract_inside_list(res_json)
        matched = next((x for x in items if int(x.get("codServico") or 0) == int(cod_servico)), None)
        if not matched:
            raise HTTPException(
                status_code=400,
                detail=f"O código #{cod_servico} não existe no catálogo de Serviços do Inside ERP."
            )
        if bool(matched.get("inativo", False)):
            raise HTTPException(
                status_code=400,
                detail=f"O serviço #{cod_servico} ({matched.get('descricao')}) está INATIVO no Inside ERP e não está em operação."
            )

        target_obj.codigo_service = int(cod_servico)
        if etype == "KIT" and target_obj.sales_budget_id is None:
            # Propaga a correlação para clones do mesmo Kit em vendas ainda não enviadas ao ERP
            clones = db.query(OpportunityKit).join(
                SalesBudget, SalesBudget.id == OpportunityKit.sales_budget_id
            ).filter(
                OpportunityKit.company_id == company_id,
                OpportunityKit.nome_kit == target_obj.nome_kit,
                SalesBudget.inside_orcamento_id.is_(None),
            ).all()
            for cl in clones:
                cl.codigo_service = int(cod_servico)

        db.commit()
        return {
            "success": True,
            "message": f"Serviço '{target_name}' correlacionado ao Serviço Inside #{cod_servico} ({matched.get('descricao')}).",
            "cod_servico": int(cod_servico),
            "inside_descricao": matched.get("descricao"),
        }

    # =========================================================================
    # ENVIO REAL AO INSIDE ERP — EMPRESA 1 (STELMAT) ADERENTE AO ARTIGO KB 592118
    # =========================================================================

    @staticmethod
    def _format_doc_inside(raw_doc: str) -> Tuple[str, str]:
        """Retorna (doc_formatado, doc_limpo_alfanumerico)."""
        raw = (raw_doc or "").strip()
        digits = re.sub(r"\D", "", raw)
        alnum = re.sub(r"[^0-9A-Za-z]", "", raw).upper()
        if len(digits) == 11:
            return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}", digits
        if len(alnum) == 14:
            return f"{alnum[:2]}.{alnum[2:5]}.{alnum[5:8]}/{alnum[8:12]}-{alnum[12:]}", alnum
        return raw, alnum

    @staticmethod
    def _format_cep_inside(raw_cep: Optional[str]) -> Optional[str]:
        digits = re.sub(r"\D", "", str(raw_cep or ""))
        if len(digits) == 8:
            return f"{digits[:5]}-{digits[5:]}"
        return None

    @staticmethod
    def _parse_cod_interno_orcamento(res_json: Optional[Dict[str, Any]]) -> Optional[int]:
        if not isinstance(res_json, dict):
            return None
        data = res_json.get("data")
        if isinstance(data, int) and data > 0:
            return data
        if isinstance(data, dict):
            for k in ("codInterno", "codInternoOrcamento", "id", "codigo"):
                if data.get(k) and str(data.get(k)).isdigit():
                    return int(data[k])
        if isinstance(data, str):
            m = re.search(r"CodInterno\s*:\s*(\d+)", data, flags=re.IGNORECASE)
            if m:
                return int(m.group(1))
            nums = re.findall(r"\b(\d+)\b", data)
            if nums:
                return int(nums[-1])
        return None

    @staticmethod
    def send_sales_budget_to_inside(
        db: Session,
        company_id: UUID,
        budget_id: UUID,
        user_id: Optional[UUID] = None,
        dry_run: bool = False,
        dia_vencimento: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Envia Produtos e Serviços de uma venda aprovada para o Inside ERP (Empresa 1 - Stelmat):
        1. Desmembra estritamente Produtos (codProduto) x Serviços/Recorrência (codServico).
        2. Bloqueia se não estiver 100% correlacionado, ativo no Cerberus e em operação no Inside ERP.
        3. Resolve Cliente existente (codCliente) OU Prospect (codProspect) na Unidade 1.
        4. Cadastra Orçamento sem enviar o campo orcamentoLiberado (Status 'A').
        5. Vincula Produtos (/orcamento/produto) e Serviços (/orcamento/servico).

        Com dry_run=True executa apenas a pré-validação (nenhuma escrita no Inside) e retorna o relatório de pendências.
        """
        from src.modules.opportunity_kits.models import OpportunityKit
        from src.modules.opportunity_kits.service import OpportunityKitService

        budget = db.query(SalesBudget).filter(
            SalesBudget.id == budget_id,
            SalesBudget.company_id == company_id,
        ).first()
        if not budget:
            raise HTTPException(status_code=404, detail="Orçamento / Venda não encontrada.")

        if budget.inside_orcamento_id and budget.inside_synced_at:
            raise HTTPException(
                status_code=400,
                detail=f"Esta venda já foi enviada ao Inside ERP (Orçamento CodInterno #{budget.inside_orcamento_id})."
            )
        if budget.inside_orcamento_id and not budget.inside_synced_at and not dry_run:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Envio parcial anterior detectado (Orçamento CodInterno #{budget.inside_orcamento_id}). "
                    "Cancele/exclua esse orçamento no Inside ERP e clique em 'Descartar Envio Parcial' para liberar novo envio."
                ),
            )

        customer = budget.customer
        header_issues: List[Dict[str, Any]] = []
        if not customer or not customer.cnpj:
            msg_cli = "Cliente com CPF/CNPJ cadastrado é obrigatório antes de enviar ao Inside ERP."
            if not dry_run:
                raise HTTPException(status_code=400, detail=msg_cli)
            header_issues.append({
                "code": "CUSTOMER_DOCUMENT",
                "title": "Cliente sem CPF/CNPJ",
                "message": msg_cli,
                "fix_type": "NONE",
            })

        vend = budget.vendedor
        if not vend or not vend.codigo_service or vend.codigo_service <= 0:
            header_issues.append({
                "code": "VENDEDOR_CODE",
                "title": "Vendedor sem código no Inside ERP",
                "message": f"O vendedor '{vend.name if vend else 'não informado'}' não possui o código de vendedor do Inside ERP (campo obrigatório).",
                "fix_type": "VENDEDOR_CODE",
            })

        fp = budget.forma_pagamento
        if not fp or not fp.codigo_service or fp.codigo_service <= 0:
            header_issues.append({
                "code": "FORMA_PAGAMENTO_CODE",
                "title": "Forma de pagamento sem código no Inside ERP",
                "message": f"A forma de pagamento '{fp.descricao if fp else 'não informada'}' não está correlacionada a uma forma de pagamento do Inside ERP (campo obrigatório).",
                "fix_type": "FORMA_PAGAMENTO_CODE",
            })

        config = InsideIntegrationService.get_config(db, company_id)
        empresa_erp = 1  # Premissa inicial: Empresa 1 - Stelmat
        raw_unidade = config.cod_unidade or config.servicos_cod_unidade
        # No Inside ERP deste servidor, codUnidade é o ID interno da unidade (2606 = Empresa 1 Stelmat, 2603 = Empresa 2 Stelseg)
        if not raw_unidade or raw_unidade == 1:
            cod_unidade = 2606
        elif raw_unidade == 2:
            cod_unidade = 2603
        else:
            cod_unidade = int(raw_unidade)
        client = InsideIntegrationService.get_client(db, company_id, target_env="DEFAULT", allow_inactive=False)
        client.cod_unidade = cod_unidade

        kit_service = OpportunityKitService(db)
        nome_cliente_limpo = (
            (customer.razao_social or customer.nome_fantasia) if customer else (budget.cliente_nome_avulso or "Cliente Cerberus")
        ).strip()
        titulo_envio_erp = (
            f"{budget.numero_orcamento} - {nome_cliente_limpo}"
            if budget.numero_orcamento else nome_cliente_limpo
        )[:100]

        # Caches em memória por requisição para evitar chamadas repetidas ao Inside
        prod_erp_cache: Dict[int, Optional[Dict[str, Any]]] = {}
        serv_erp_cache: Dict[int, Optional[Dict[str, Any]]] = {}

        def _check_inside_prod(cod_p: int) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
            if cod_p not in prod_erp_cache:
                st, rj, lat, err = client.listar_produtos(pagina=1, tamanho_pagina=10, cod_produto=cod_p)
                InsideIntegrationService.log_request(
                    db=db, company_id=company_id, endpoint="/api/integracoes-terceiros/produtos",
                    http_method="GET", status_code=st, request_payload={"codProduto": cod_p},
                    response_payload=rj, latency_ms=lat, error_message=err, user_id=user_id,
                )
                if st != 200:
                    return False, None, f"Erro ao validar produto #{cod_p} no Inside ERP ({err or st})"
                found = next((x for x in InsideIntegrationService._extract_inside_list(rj) if int(x.get("codProduto") or 0) == int(cod_p)), None)
                prod_erp_cache[cod_p] = found
            p_info = prod_erp_cache[cod_p]
            if not p_info:
                return False, None, f"código de produto #{cod_p} não encontrado no Inside ERP"
            if bool(p_info.get("cancelado", False)) or bool(p_info.get("produtoBloqueado", False)):
                return False, p_info, f"produto #{cod_p} ({p_info.get('descricao')}) está cancelado/bloqueado no Inside ERP"
            return True, p_info, None

        def _check_inside_serv(cod_s: int) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
            if cod_s not in serv_erp_cache:
                st, rj, lat, err = client.listar_servicos(pagina=1, tamanho_pagina=10, cod_servico=cod_s)
                InsideIntegrationService.log_request(
                    db=db, company_id=company_id, endpoint="/api/integracoes-terceiros/servicos",
                    http_method="GET", status_code=st, request_payload={"codServico": cod_s},
                    response_payload=rj, latency_ms=lat, error_message=err, user_id=user_id,
                )
                if st != 200:
                    return False, None, f"Erro ao validar serviço #{cod_s} no Inside ERP ({err or st})"
                found = next((x for x in InsideIntegrationService._extract_inside_list(rj) if int(x.get("codServico") or 0) == int(cod_s)), None)
                serv_erp_cache[cod_s] = found
            s_info = serv_erp_cache[cod_s]
            if not s_info:
                return False, None, f"código de serviço #{cod_s} não encontrado no Inside ERP"
            if bool(s_info.get("inativo", False)):
                return False, s_info, f"serviço #{cod_s} ({s_info.get('descricao')}) está INATIVO no Inside ERP"
            return True, s_info, None

        def _resolve_kit_service_code(kit_obj: OpportunityKit) -> Tuple[Optional[int], bool]:
            cod = getattr(kit_obj, "codigo_service", None)
            ativo_flag = bool(getattr(kit_obj, "ativo", True))
            if cod and cod > 0:
                return int(cod), ativo_flag
            # Fallback para o Kit Global de mesmo nome caso o clone seja anterior à correlação
            global_k = db.query(OpportunityKit).filter(
                OpportunityKit.company_id == company_id,
                OpportunityKit.sales_budget_id.is_(None),
                OpportunityKit.sales_proposal_id.is_(None),
                OpportunityKit.licitacao_id.is_(None),
                OpportunityKit.nome_kit == kit_obj.nome_kit,
            ).first()
            if global_k and getattr(global_k, "codigo_service", None):
                return int(global_k.codigo_service), bool(getattr(global_k, "ativo", True)) and ativo_flag
            return None, ativo_flag

        def _resolve_product_erp_code(prod_obj: Product) -> Optional[int]:
            if prod_obj.codigo_service and prod_obj.codigo_service > 0:
                return int(prod_obj.codigo_service)
            st1 = next((s for s in (prod_obj.inside_stocks or []) if str(s.empresa_erp) == "1" and s.cod_produto_erp), None)
            if st1 and st1.cod_produto_erp > 0:
                return int(st1.cod_produto_erp)
            return None

        pending_errors: List[str] = []
        raw_produtos: List[Dict[str, Any]] = []
        raw_servicos: List[Dict[str, Any]] = []
        total_mensal_recorrencia = 0.0
        total_venda_unica = 0.0

        # ── 1A. Processar Itens de Venda / Instalação (budget.items) ──
        for it in (budget.items or []):
            qtd_parent = float(it.quantidade or 1)
            val_total_parent = float(it.total_venda if it.total_venda is not None else (float(it.venda_unit or 0) * qtd_parent))
            total_venda_unica += val_total_parent

            if it.opportunity_kit:
                k = it.opportunity_kit
                if not bool(getattr(k, "ativo", True)):
                    pending_errors.append(f"[Kit Venda] '{k.nome_kit}' está inativo no Cerberus.")
                    continue

                if k.items and len(k.items) > 0:
                    # Calcula pesos proporcionais dos sub-itens para preservar centavo a centavo o total negociado do kit
                    item_weights: List[float] = []
                    try:
                        fin = kit_service.calculate_financials(k, tenant_id=budget.tenant_id, sales_budget_id=str(budget.id))
                        summ_by_id = {str(sm.get("id")): sm for sm in (fin.get("item_summaries") or []) if sm.get("id")}
                        for ki in k.items:
                            sm = summ_by_id.get(str(ki.id))
                            w = float(sm.get("venda_total_item") or sm.get("custo_total_item") or 0.0) if sm else 0.0
                            if w <= 0 and ki.product:
                                w = float(ki.product.inside_cached_custo or ki.product.ultimo_preco_compra or 1.0) * float(ki.quantidade_no_kit or 1)
                            item_weights.append(max(w, 0.01))
                    except Exception:
                        item_weights = [float(ki.quantidade_no_kit or 1.0) for ki in k.items]

                    sum_weights = sum(item_weights) or 1.0
                    allocated_so_far = 0.0

                    for idx_ki, ki in enumerate(k.items):
                        qtd_sub = float(ki.quantidade_no_kit or 1) * qtd_parent
                        if idx_ki == len(k.items) - 1:
                            val_sub = round(max(0.0, val_total_parent - allocated_so_far), 2)
                        else:
                            val_sub = round(val_total_parent * (item_weights[idx_ki] / sum_weights), 2)
                            allocated_so_far += val_sub

                        if ki.product and ki.product.tipo != "SERVICO":
                            p = ki.product
                            if not bool(p.ativo):
                                pending_errors.append(f"[Produto] [{p.codigo}] {p.nome} (Kit '{k.nome_kit}') está inativo no Cerberus.")
                                continue
                            cod_p = _resolve_product_erp_code(p)
                            if not cod_p:
                                pending_errors.append(f"[Produto] [{p.codigo}] {p.nome} (Kit '{k.nome_kit}') sem correlação com Produto do Inside ERP.")
                                continue
                            ok_p, p_info, err_p = _check_inside_prod(cod_p)
                            if not ok_p:
                                pending_errors.append(f"[Produto] [{p.codigo}] {p.nome}: {err_p}.")
                                continue
                            raw_produtos.append({
                                "codProduto": cod_p,
                                "descricao": p.nome,
                                "quantidade": qtd_sub,
                                "valor_total": val_sub,
                                "cobraLocado": False,
                            })
                        else:
                            # Sub-item de Serviço dentro do Kit
                            svc_ref = ki.own_service or ki.product
                            svc_label = (ki.own_service.nome_servico if ki.own_service else (ki.product.nome if ki.product else ki.descricao_item)) or "Serviço do Kit"
                            svc_ativo = bool(getattr(svc_ref, "ativo", True)) if svc_ref else True
                            if not svc_ativo:
                                pending_errors.append(f"[Serviço] '{svc_label}' (Kit '{k.nome_kit}') está inativo no Cerberus.")
                                continue
                            cod_s = getattr(svc_ref, "codigo_service", None) if svc_ref else None
                            if not cod_s:
                                cod_s, _ = _resolve_kit_service_code(k)
                            if not cod_s:
                                pending_errors.append(f"[Serviço] '{svc_label}' (Kit '{k.nome_kit}') sem correlação com Serviço do Inside ERP.")
                                continue
                            ok_s, s_info, err_s = _check_inside_serv(int(cod_s))
                            if not ok_s:
                                pending_errors.append(f"[Serviço] '{svc_label}': {err_s}.")
                                continue
                            raw_servicos.append({
                                "codServico": int(cod_s),
                                "descricao": svc_label,
                                "altera_descricao": bool(s_info.get("alteraDescricao", False)) if s_info else False,
                                "quantidade": qtd_sub,
                                "valor_total": val_sub,
                            })
                else:
                    # Kit sem sub-itens físicos -> tratado como Serviço
                    cod_s, k_ativo = _resolve_kit_service_code(k)
                    if not k_ativo:
                        pending_errors.append(f"[Kit Serviço] '{k.nome_kit}' está inativo no Cerberus.")
                        continue
                    if not cod_s:
                        pending_errors.append(f"[Kit Serviço] '{k.nome_kit}' sem correlação com Serviço do Inside ERP.")
                        continue
                    ok_s, s_info, err_s = _check_inside_serv(cod_s)
                    if not ok_s:
                        pending_errors.append(f"[Kit Serviço] '{k.nome_kit}': {err_s}.")
                        continue
                    raw_servicos.append({
                        "codServico": cod_s,
                        "descricao": k.nome_kit,
                        "altera_descricao": bool(s_info.get("alteraDescricao", False)) if s_info else False,
                        "quantidade": qtd_parent,
                        "valor_total": val_total_parent,
                    })
            elif it.product:
                p = it.product
                if p.tipo != "SERVICO":
                    if not bool(p.ativo):
                        pending_errors.append(f"[Produto] [{p.codigo}] {p.nome} está inativo no Cerberus.")
                        continue
                    cod_p = _resolve_product_erp_code(p)
                    if not cod_p:
                        pending_errors.append(f"[Produto] [{p.codigo}] {p.nome} sem correlação com Produto do Inside ERP.")
                        continue
                    ok_p, p_info, err_p = _check_inside_prod(cod_p)
                    if not ok_p:
                        pending_errors.append(f"[Produto] [{p.codigo}] {p.nome}: {err_p}.")
                        continue
                    raw_produtos.append({
                        "codProduto": cod_p,
                        "descricao": p.nome,
                        "quantidade": qtd_parent,
                        "valor_total": val_total_parent,
                        "cobraLocado": False,
                    })
                else:
                    if not bool(p.ativo):
                        pending_errors.append(f"[Serviço] [{p.codigo}] {p.nome} está inativo no Cerberus.")
                        continue
                    cod_s = p.codigo_service
                    if not cod_s:
                        pending_errors.append(f"[Serviço] [{p.codigo}] {p.nome} sem correlação com Serviço do Inside ERP.")
                        continue
                    ok_s, s_info, err_s = _check_inside_serv(int(cod_s))
                    if not ok_s:
                        pending_errors.append(f"[Serviço] [{p.codigo}] {p.nome}: {err_s}.")
                        continue
                    raw_servicos.append({
                        "codServico": int(cod_s),
                        "descricao": p.nome,
                        "altera_descricao": bool(s_info.get("alteraDescricao", False)) if s_info else False,
                        "quantidade": qtd_parent,
                        "valor_total": val_total_parent,
                    })
            else:
                desc_av = it.descricao_servico or "Item Avulso"
                pending_errors.append(f"[Serviço Avulso] '{desc_av}' não está vinculado a cadastro correlacionado com o Inside ERP.")

        # ── 1B. Processar Itens de Recorrência Mensal / Locação / Comodato (budget.rental_items) ──
        # Importante: no Inside ERP, itens de recorrência mensal configuram a Mensalidade via
        # valorMonitoramento + dadosFaturamento (NÃO entram em POST /orcamento/servico, que é para serviços de cobrança única).
        raw_recorrencias: List[Dict[str, Any]] = []
        for rit in (budget.rental_items or []):
            qtd_rit = float(rit.quantidade or 1)
            mensal_unit = float(rit.kit_valor_mensal if rit.kit_valor_mensal is not None and float(rit.kit_valor_mensal) > 0 else (rit.valor_mensal or 0))
            val_mensal_tot = round(mensal_unit * qtd_rit, 2)
            total_mensal_recorrencia += val_mensal_tot

            if rit.opportunity_kit:
                rk = rit.opportunity_kit
                cod_s, rk_ativo = _resolve_kit_service_code(rk)
                if not rk_ativo:
                    pending_errors.append(f"[Recorrência Mensal] '{rk.nome_kit}' está inativo no Cerberus.")
                    continue
                if not cod_s:
                    pending_errors.append(f"[Recorrência Mensal] '{rk.nome_kit}' sem correlação com Serviço do Inside ERP.")
                    continue
                ok_s, s_info, err_s = _check_inside_serv(cod_s)
                if not ok_s:
                    pending_errors.append(f"[Recorrência Mensal] '{rk.nome_kit}': {err_s}.")
                    continue
                raw_recorrencias.append({
                    "codServico": cod_s,
                    "descricao": rk.nome_kit,
                    "quantidade": qtd_rit,
                    "valor_total": val_mensal_tot,
                })
            elif rit.product:
                rp = rit.product
                if rp.tipo == "SERVICO":
                    if not bool(rp.ativo):
                        pending_errors.append(f"[Recorrência Mensal] [{rp.codigo}] {rp.nome} está inativo no Cerberus.")
                        continue
                    if not rp.codigo_service:
                        pending_errors.append(f"[Recorrência Mensal] [{rp.codigo}] {rp.nome} sem correlação com Serviço do Inside ERP.")
                        continue
                    ok_s, s_info, err_s = _check_inside_serv(int(rp.codigo_service))
                    if not ok_s:
                        pending_errors.append(f"[Recorrência Mensal] [{rp.codigo}] {rp.nome}: {err_s}.")
                        continue
                    raw_recorrencias.append({
                        "codServico": int(rp.codigo_service),
                        "descricao": rp.nome,
                        "quantidade": qtd_rit,
                        "valor_total": val_mensal_tot,
                    })
                else:
                    if not bool(rp.ativo):
                        pending_errors.append(f"[Ativo Locação] [{rp.codigo}] {rp.nome} está inativo no Cerberus.")
                        continue
                    cod_p = _resolve_product_erp_code(rp)
                    if not cod_p:
                        pending_errors.append(f"[Ativo Locação] [{rp.codigo}] {rp.nome} sem correlação com Produto do Inside ERP.")
                        continue
                    ok_p, p_info, err_p = _check_inside_prod(cod_p)
                    if not ok_p:
                        pending_errors.append(f"[Ativo Locação] [{rp.codigo}] {rp.nome}: {err_p}.")
                        continue
                    raw_produtos.append({
                        "codProduto": cod_p,
                        "descricao": rp.nome,
                        "quantidade": qtd_rit,
                        "valor_total": val_mensal_tot,
                        "cobraLocado": True,
                    })
            else:
                pending_errors.append("[Recorrência Mensal] Item recorrente sem kit ou serviço vinculado.")

        # ── 2. Bloqueio Total caso não esteja 100% correlacionado e em operação ──
        if dry_run:
            issues = list(header_issues) + [
                {"code": "ITEM_CORRELATION", "title": "Item sem correlação / inativo", "message": pe, "fix_type": "CORRELATION_PANEL"}
                for pe in pending_errors
            ]
            is_ready = len(issues) == 0 and bool(raw_produtos or raw_servicos or raw_recorrencias)
            if is_ready and budget.inside_last_error:
                # Erro de tentativa anterior ficou obsoleto: pendências já corrigidas
                budget.inside_last_error = None
                db.commit()
            return {
                "ready": is_ready,
                "destino": f"Inside ERP — Empresa {empresa_erp} (Stelmat) • Unidade {cod_unidade}",
                "titulo_orcamento": titulo_envio_erp,
                "customer": {
                    "nome": (customer.razao_social if customer else None),
                    "documento": (InsideIntegrationService._format_doc_inside(customer.cnpj)[0] if customer and customer.cnpj else None),
                },
                "produtos": [
                    {"codigo": p["codProduto"], "descricao": p["descricao"], "quantidade": p["quantidade"], "valor_total": round(float(p["valor_total"] or 0), 2)}
                    for p in raw_produtos
                ],
                "servicos": [
                    {"codigo": s["codServico"], "descricao": s["descricao"], "quantidade": s["quantidade"], "valor_total": round(float(s["valor_total"] or 0), 2)}
                    for s in raw_servicos
                ],
                "recorrencias": [
                    {"codigo": r["codServico"], "descricao": r["descricao"], "quantidade": r["quantidade"], "valor_total": round(float(r["valor_total"] or 0), 2)}
                    for r in raw_recorrencias
                ],
                "dias_vencimento_opcoes": [5, 10, 15, 25],
                "issues": issues,
                "totals": {
                    "produtos": len(raw_produtos),
                    "servicos": len(raw_servicos),
                    "recorrencias": len(raw_recorrencias),
                    "valor_venda_unica": round(total_venda_unica, 2),
                    "valor_mensal_recorrencia": round(total_mensal_recorrencia, 2),
                },
                "vendedor": {
                    "id": str(vend.id) if vend else None,
                    "name": vend.name if vend else None,
                    "codigo_service": vend.codigo_service if vend else None,
                },
                "forma_pagamento": {
                    "id": str(fp.id) if fp else None,
                    "descricao": fp.descricao if fp else None,
                    "codigo_service": fp.codigo_service if fp else None,
                },
            }

        if header_issues:
            err_detail = "Envio bloqueado antes de contatar o Inside ERP. Corrija: " + " | ".join(h["message"] for h in header_issues)
            budget.inside_last_error = err_detail
            db.commit()
            raise HTTPException(status_code=400, detail=err_detail)

        if pending_errors:
            err_detail = (
                "Envio bloqueado: 100% dos produtos e serviços da venda precisam estar correlacionados, ativos e em operação no Inside ERP. "
                "Pendências encontradas: " + " | ".join(pending_errors)
            )
            budget.inside_last_error = err_detail
            db.commit()
            raise HTTPException(status_code=400, detail=err_detail)

        if not raw_produtos and not raw_servicos and not raw_recorrencias:
            raise HTTPException(status_code=400, detail="A venda não possui produtos nem serviços válidos para enviar ao Inside ERP.")

        if total_mensal_recorrencia > 0 and dia_vencimento not in (5, 10, 15, 25):
            raise HTTPException(
                status_code=400,
                detail="Selecione o dia de vencimento da mensalidade (5, 10, 15 ou 25) antes de enviar ao Inside ERP."
            )

        # ── 3. Resolver Cliente Existente (codCliente) OU Prospect (codProspect) na Unidade 1 ──
        doc_fmt, doc_clean = InsideIntegrationService._format_doc_inside(customer.cnpj)
        cod_cliente_inside: Optional[int] = customer.codigo_cliente_service if (customer.codigo_cliente_service and customer.codigo_cliente_service > 0) else None
        cod_prospect_inside: Optional[int] = None

        if not cod_cliente_inside:
            unidades_busca_cli = [cod_unidade] + ([2603] if cod_unidade != 2603 else [2606])
            for unid_cand in unidades_busca_cli:
                for doc_candidate in ([doc_fmt, doc_clean] if doc_fmt != doc_clean else [doc_fmt]):
                    st_c, rj_c, lat_c, err_c = client.consultar_clientes(documento=doc_candidate, cod_unidade=unid_cand)
                    InsideIntegrationService.log_request(
                        db=db, company_id=company_id, endpoint="/api/integracoes-terceiros/cliente/consultar-clientes",
                        http_method="GET", status_code=st_c, request_payload={"documento": doc_candidate, "codUnidade": unid_cand},
                        response_payload=rj_c, latency_ms=lat_c, error_message=err_c, user_id=user_id,
                    )
                    if st_c == 200:
                        for c_item in InsideIntegrationService._extract_inside_list(rj_c):
                            c_doc_raw = str(c_item.get("cgcCpf") or c_item.get("cpfCnpj") or c_item.get("documento") or "")
                            _, c_doc_clean = InsideIntegrationService._format_doc_inside(c_doc_raw)
                            cid_found = c_item.get("codCliente") or c_item.get("codigo")
                            if c_doc_clean and c_doc_clean == doc_clean and cid_found:
                                cod_cliente_inside = int(cid_found)
                                customer.codigo_cliente_service = cod_cliente_inside
                                db.add(customer)
                                db.flush()
                                break
                    if cod_cliente_inside:
                        break
                if cod_cliente_inside:
                    break

        # Regra operacional (validada com o Inside): orçamento aberto (Status 'A') só nasce a partir de um Prospect.
        # Orçamento criado direto com codCliente já nasce Fechado/Liberado e rejeita a vinculação de produtos/serviços.
        # Para clientes já existentes, o Prospect é criado/reaproveitado já vinculado ao codCliente.
        if not cod_prospect_inside:
            nome_busca = (customer.razao_social or customer.nome_fantasia or "")[:40].strip()
            st_lp, rj_lp, lat_lp, err_lp = client.listar_prospects(
                nome=nome_busca if nome_busca else None,
                convertido=False,
                cod_unidade=cod_unidade,
                tamanho_pagina=100,
            )
            InsideIntegrationService.log_request(
                db=db, company_id=company_id, endpoint="/api/integracoes-terceiros/prospects/listar-prospects",
                http_method="GET", status_code=st_lp, request_payload={"nome": nome_busca, "codUnidade": cod_unidade},
                response_payload=rj_lp, latency_ms=lat_lp, error_message=err_lp, user_id=user_id,
            )
            if st_lp == 200:
                for p_item in InsideIntegrationService._extract_inside_list(rj_lp):
                    _, p_doc_clean = InsideIntegrationService._format_doc_inside(str(p_item.get("cpf") or ""))
                    if p_doc_clean and p_doc_clean == doc_clean and p_item.get("codProspect"):
                        cod_prospect_inside = int(p_item["codProspect"])
                        break

            # Fallback: busca nos últimos 100 prospects ativos sem filtro de nome/unidade caso razão social tenha mudado
            if not cod_prospect_inside:
                st_lp2, rj_lp2, _, _ = client.listar_prospects(convertido=False, cod_unidade=0, tamanho_pagina=100)
                if st_lp2 == 200:
                    for p_item in InsideIntegrationService._extract_inside_list(rj_lp2):
                        _, p_doc_clean = InsideIntegrationService._format_doc_inside(str(p_item.get("cpf") or ""))
                        if p_doc_clean and p_doc_clean == doc_clean and p_item.get("codProspect"):
                            cod_prospect_inside = int(p_item["codProspect"])
                            break

            if not cod_prospect_inside:
                # Consulta códigos válidos obrigatórios (atividade, origem, interesse) em /api/prospect-mobile/configuracoes
                st_cfg, rj_cfg, lat_cfg, err_cfg = client.consultar_configuracoes_prospect(cod_unidade=cod_unidade)
                InsideIntegrationService.log_request(
                    db=db, company_id=company_id, endpoint="/api/prospect-mobile/configuracoes",
                    http_method="GET", status_code=st_cfg, request_payload={"codUnidade": cod_unidade},
                    response_payload=rj_cfg, latency_ms=lat_cfg, error_message=err_cfg, user_id=user_id,
                )
                cfg_data = (rj_cfg.get("data") or {}) if isinstance(rj_cfg, dict) else {}
                atividades = cfg_data.get("atividades") or []
                origens = cfg_data.get("origens") or []
                interesses = cfg_data.get("interesses") or []

                def _pick_code(lst: List[Dict[str, Any]], preferred_ids: List[int], fallback: int) -> int:
                    by_id = {int(x["codInterno"]): int(x["codInterno"]) for x in lst if isinstance(x, dict) and x.get("codInterno")}
                    for pid in preferred_ids:
                        if pid in by_id:
                            return pid
                    return next(iter(by_id.values()), fallback)

                cod_atividade = _pick_code(atividades, [45, 2204], 45)
                cod_origem = _pick_code(origens, [2225, 624, 2218], 624)
                cod_interesse = _pick_code(interesses, [23042, 620, 618], 618)

                fc_data = customer.ficha_cadastral_data if isinstance(customer.ficha_cadastral_data, dict) else {}
                cidade_str = (customer.city.nome if customer.city else fc_data.get("end_mun")) or "CUIABA"
                uf_str = ((customer.state.sigla if customer.state else fc_data.get("end_uf")) or "MT").strip().upper()[:2]
                cep_fmt = InsideIntegrationService._format_cep_inside(customer.cep or fc_data.get("end_cep"))
                fone_raw = (customer.telefone or fc_data.get("pj_tel") or fc_data.get("pf_cel") or fc_data.get("rep_cel") or "").strip()[:20]
                email_candidates = [
                    p.strip()
                    for p in re.split(r"[;,\s]+", (customer.email or fc_data.get("email_fin") or fc_data.get("rep_email") or fc_data.get("pf_email") or ""))
                    if p.strip() and re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$", p.strip())
                ]
                email_raw = ";".join(dict.fromkeys(email_candidates))[:500]
                comp_raw = str(customer.complemento or fc_data.get("end_comp") or "").strip()[:60]

                prospect_item: Dict[str, Any] = {
                    "codUnidade": cod_unidade,
                    "nome": (customer.razao_social or customer.nome_fantasia or "Cliente Cerberus").strip()[:100],
                    "cpf": doc_fmt,
                    "codCliente": cod_cliente_inside or 0,
                    "interesse": cod_interesse,
                    "atividade": cod_atividade,
                    "origem": cod_origem,
                    "ficha": f"Venda Express Cerberus {budget.numero_orcamento or ''}".strip()[:200],
                }
                if email_raw:
                    prospect_item["email"] = email_raw
                if fone_raw:
                    prospect_item["fone1"] = fone_raw
                if customer.logradouro or fc_data.get("end_log"):
                    prospect_item["endereco"] = str(customer.logradouro or fc_data.get("end_log"))[:100]
                if customer.numero or fc_data.get("end_num"):
                    prospect_item["numCasa"] = str(customer.numero or fc_data.get("end_num"))[:20]
                if comp_raw:
                    prospect_item["complemento"] = comp_raw
                if customer.bairro or fc_data.get("end_bairro"):
                    prospect_item["bairro"] = str(customer.bairro or fc_data.get("end_bairro"))[:60]
                if cidade_str:
                    prospect_item["cidade"] = str(cidade_str)[:60]
                if len(uf_str) == 2:
                    prospect_item["estado"] = uf_str
                if cep_fmt:
                    prospect_item["cep"] = cep_fmt
                if budget.vendedor and budget.vendedor.codigo_service and budget.vendedor.codigo_service > 0:
                    prospect_item["vendedor"] = int(budget.vendedor.codigo_service)

                prospect_payload = {"prospects": [prospect_item]}
                st_pr, rj_pr, lat_pr, err_pr = client.cadastrar_prospect(prospect_payload)
                InsideIntegrationService.log_request(
                    db=db, company_id=company_id, endpoint="/api/integracoes-terceiros/prospects/cadastrar-prospect",
                    http_method="POST", status_code=st_pr, request_payload=prospect_payload,
                    response_payload=rj_pr, latency_ms=lat_pr, error_message=err_pr, user_id=user_id,
                )
                if st_pr not in (200, 201) or not isinstance(rj_pr, dict) or not rj_pr.get("success", True):
                    notif = "; ".join(rj_pr.get("notifications") or []) if isinstance(rj_pr, dict) else ""
                    msg_err = f"Falha ao cadastrar Prospect no Inside ERP: {notif or err_pr or (rj_pr.get('message') if isinstance(rj_pr, dict) else 'Erro desconhecido')}"
                    budget.inside_last_error = msg_err
                    db.commit()
                    raise HTTPException(status_code=400, detail=msg_err)

                pr_data = rj_pr.get("data")
                if isinstance(pr_data, list) and len(pr_data) > 0:
                    cod_prospect_inside = int(pr_data[0])
                elif isinstance(pr_data, int):
                    cod_prospect_inside = int(pr_data)

                if not cod_prospect_inside:
                    msg_err = "Inside ERP não retornou o código do Prospect gerado."
                    budget.inside_last_error = msg_err
                    db.commit()
                    raise HTTPException(status_code=502, detail=msg_err)

        # ── 4. Cadastrar Orçamento no Inside ERP (Status = 'A' via codProspect) ──
        now_dt = datetime.now()
        base_emissao = budget.data_orcamento.replace(tzinfo=None) if getattr(budget.data_orcamento, "tzinfo", None) else (budget.data_orcamento or now_dt)
        base_validade = budget.data_vencimento_inicial.replace(tzinfo=None) if getattr(budget.data_vencimento_inicial, "tzinfo", None) else budget.data_vencimento_inicial
        if not base_validade or base_validade.date() <= base_emissao.date():
            base_validade = max(now_dt, base_emissao) + timedelta(days=15)
        dt_emissao = base_emissao.strftime("%Y-%m-%dT00:00:00")
        dt_validade = base_validade.strftime("%Y-%m-%dT00:00:00")

        orcamento_payload: Dict[str, Any] = {
            "codUnidade": cod_unidade,
            "empresa": empresa_erp,
            "titulo": titulo_envio_erp,
            "modalidade": "V",
            "emissao": dt_emissao,
            "validade": dt_validade,
            "valorMonitoramento": round(total_mensal_recorrencia, 2) if total_mensal_recorrencia > 0 else round(total_venda_unica, 2),
            "valorComodato": 0,
        }
        # Regra KB 592118: codCliente e codProspect são mutuamente exclusivos — usamos sempre codProspect
        orcamento_payload["codProspect"] = cod_prospect_inside

        if budget.vendedor and budget.vendedor.codigo_service and budget.vendedor.codigo_service > 0:
            orcamento_payload["vendedor"] = int(budget.vendedor.codigo_service)

        fp_code = None
        if budget.forma_pagamento and budget.forma_pagamento.codigo_service and budget.forma_pagamento.codigo_service > 0:
            fp_code = int(budget.forma_pagamento.codigo_service)
        if fp_code:
            orcamento_payload["formaPagamento"] = fp_code

        # Configura a Mensalidade Recorrente (Venda com Monitoramento Mensal — modalidade 'V') via diaVencimento + dadosFaturamento
        if total_mensal_recorrencia > 0 and dia_vencimento in (5, 10, 15, 25):
            val_mensal_round = round(total_mensal_recorrencia, 2)
            orcamento_payload["diaVencimento"] = int(dia_vencimento)
            dados_fat: Dict[str, Any] = {
                "empresa": empresa_erp,
                "faturamentoAtivo": True,
                "diaDeVencimento": int(dia_vencimento),
                "inicioMonitoramento": dt_emissao,
                "valorNotaFiscal": val_mensal_round,
                "valorMensal": val_mensal_round,
                "modalidade": "V",
                "tipoFaturamento": 1,
            }
            if fp_code:
                dados_fat["formaPagamento"] = fp_code
            orcamento_payload["dadosFaturamento"] = dados_fat

        st_orc, rj_orc, lat_orc, err_orc = client.cadastrar_orcamento(orcamento_payload)
        InsideIntegrationService.log_request(
            db=db, company_id=company_id, endpoint="/api/integracoes-terceiros/orcamento/cadastrar-orcamento",
            http_method="POST", status_code=st_orc, request_payload=orcamento_payload,
            response_payload=rj_orc, latency_ms=lat_orc, error_message=err_orc, user_id=user_id,
        )
        if st_orc not in (200, 201) or (isinstance(rj_orc, dict) and rj_orc.get("success") is False):
            notif = "; ".join(rj_orc.get("notifications") or []) if isinstance(rj_orc, dict) else ""
            msg_err = f"Falha ao cadastrar Orçamento no Inside ERP: {notif or err_orc or (rj_orc.get('message') if isinstance(rj_orc, dict) else 'Erro desconhecido')}"
            budget.inside_last_error = msg_err
            db.commit()
            raise HTTPException(status_code=400, detail=msg_err)

        cod_orcamento = InsideIntegrationService._parse_cod_interno_orcamento(rj_orc)
        if not cod_orcamento:
            msg_err = f"Orçamento enviado, mas não foi possível extrair o CodInterno retornado pelo Inside ERP ({rj_orc})."
            budget.inside_last_error = msg_err
            db.commit()
            raise HTTPException(status_code=502, detail=msg_err)

        # Persiste imediatamente o codInternoOrcamento para evitar duplicidade em eventual falha posterior
        budget.inside_orcamento_id = cod_orcamento
        budget.inside_cliente_id = cod_cliente_inside
        budget.inside_prospect_id = cod_prospect_inside
        db.add(budget)
        db.flush()

        # ── 5A. Vincular Produtos Consolidados (POST /orcamento/produto) ──
        produtos_enviados_list: List[Dict[str, Any]] = []
        if raw_produtos:
            grouped_prods: Dict[Tuple[int, bool], Dict[str, Any]] = {}
            for rp in raw_produtos:
                key = (int(rp["codProduto"]), bool(rp.get("cobraLocado", False)))
                if key not in grouped_prods:
                    grouped_prods[key] = {
                        "codProduto": key[0],
                        "descricao": rp["descricao"],
                        "cobraLocado": key[1],
                        "quantidade_float": 0.0,
                        "valor_total": 0.0,
                    }
                grouped_prods[key]["quantidade_float"] += float(rp["quantidade"] or 1)
                grouped_prods[key]["valor_total"] += float(rp["valor_total"] or 0)

            for gp in grouped_prods.values():
                qtd_int = max(1, int(round(gp["quantidade_float"])))
                unit_val = round(gp["valor_total"] / qtd_int, 2)
                produtos_enviados_list.append({
                    "codProduto": gp["codProduto"],
                    "quantidade": qtd_int,
                    "unitario": unit_val,
                    "cobraLocado": gp["cobraLocado"],
                })

            prod_payload = {
                "codInternoOrcamento": cod_orcamento,
                "produtos": produtos_enviados_list,
            }
            st_vp, rj_vp, lat_vp, err_vp = client.vincular_produtos(prod_payload)
            InsideIntegrationService.log_request(
                db=db, company_id=company_id, endpoint="/api/integracoes-terceiros/orcamento/produto",
                http_method="POST", status_code=st_vp, request_payload=prod_payload,
                response_payload=rj_vp, latency_ms=lat_vp, error_message=err_vp, user_id=user_id,
            )
            if st_vp not in (200, 201) or (isinstance(rj_vp, dict) and rj_vp.get("success") is False):
                notif = "; ".join(rj_vp.get("notifications") or []) if isinstance(rj_vp, dict) else ""
                msg_err = f"Orçamento #{cod_orcamento} criado no Inside, mas houve falha ao vincular Produtos: {notif or err_vp}"
                budget.inside_last_error = msg_err
                db.commit()
                raise HTTPException(status_code=400, detail=msg_err)

        # ── 5B. Vincular Serviços Consolidados (POST /orcamento/servico) ──
        servicos_enviados_list: List[Dict[str, Any]] = []
        if raw_servicos:
            grouped_servs: Dict[int, Dict[str, Any]] = {}
            for rs in raw_servicos:
                c_srv = int(rs["codServico"])
                if c_srv not in grouped_servs:
                    grouped_servs[c_srv] = {
                        "codServico": c_srv,
                        "descricoes": [],
                        "altera_descricao": bool(rs.get("altera_descricao", False)),
                        "quantidade_float": 0.0,
                        "valor_total": 0.0,
                    }
                if rs.get("descricao") and rs["descricao"] not in grouped_servs[c_srv]["descricoes"]:
                    grouped_servs[c_srv]["descricoes"].append(rs["descricao"])
                grouped_servs[c_srv]["quantidade_float"] += float(rs["quantidade"] or 1)
                grouped_servs[c_srv]["valor_total"] += float(rs["valor_total"] or 0)

            for gs in grouped_servs.values():
                # Quando múltiplos serviços apontam para o mesmo codServico (ex: 203), consolida qtd=1 com soma exata
                qtd_int = max(1, int(round(gs["quantidade_float"]))) if len(gs["descricoes"]) <= 1 else 1
                unit_val = round(gs["valor_total"] / qtd_int, 2)
                srv_entry: Dict[str, Any] = {
                    "codServico": gs["codServico"],
                    "quantidade": qtd_int,
                    "unitario": unit_val,
                }
                if gs["altera_descricao"] and gs["descricoes"]:
                    srv_entry["descricao"] = " + ".join(gs["descricoes"])[:120]
                servicos_enviados_list.append(srv_entry)

            serv_payload = {
                "codInternoOrcamento": cod_orcamento,
                "servicos": servicos_enviados_list,
            }
            st_vs, rj_vs, lat_vs, err_vs = client.vincular_servicos(serv_payload)
            InsideIntegrationService.log_request(
                db=db, company_id=company_id, endpoint="/api/integracoes-terceiros/orcamento/servico",
                http_method="POST", status_code=st_vs, request_payload=serv_payload,
                response_payload=rj_vs, latency_ms=lat_vs, error_message=err_vs, user_id=user_id,
            )
            if st_vs not in (200, 201) or (isinstance(rj_vs, dict) and rj_vs.get("success") is False):
                notif = "; ".join(rj_vs.get("notifications") or []) if isinstance(rj_vs, dict) else ""
                msg_err = f"Orçamento #{cod_orcamento} criado no Inside, mas houve falha ao vincular Serviços: {notif or err_vs}"
                budget.inside_last_error = msg_err
                db.commit()
                raise HTTPException(status_code=400, detail=msg_err)

        budget.inside_synced_at = datetime.now(timezone.utc)
        budget.inside_last_error = None
        db.add(budget)
        db.commit()
        db.refresh(budget)

        origem_cli_msg = (
            f"Prospect #{cod_prospect_inside} vinculado ao Cliente #{cod_cliente_inside}"
            if cod_cliente_inside else f"Prospect #{cod_prospect_inside}"
        )
        mensal_msg = (
            f", mensalidade R$ {round(total_mensal_recorrencia, 2):.2f} (venc. dia {dia_vencimento})"
            if total_mensal_recorrencia > 0 and dia_vencimento else ""
        )
        return {
            "success": True,
            "message": (
                f"Enviado com sucesso ao Inside ERP (Empresa 1 - Stelmat)! "
                f"Orçamento CodInterno #{cod_orcamento} ({origem_cli_msg}) — "
                f"{len(produtos_enviados_list)} produto(s), {len(servicos_enviados_list)} serviço(s) de implantação{mensal_msg}."
            ),
            "inside_orcamento_id": cod_orcamento,
            "inside_cliente_id": cod_cliente_inside,
            "inside_prospect_id": cod_prospect_inside,
            "produtos_enviados": produtos_enviados_list,
            "servicos_enviados": servicos_enviados_list,
        }

    # =========================================================================
    # PRÉ-VALIDAÇÃO DO ENVIO (DRY-RUN) E CORREÇÕES CADASTRAIS SEM ALTERAR VALORES
    # =========================================================================

    @staticmethod
    def precheck_sales_budget(
        db: Session,
        company_id: UUID,
        budget_id: UUID,
        user_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """Pré-validação completa do envio: nenhuma escrita no Inside ERP nem alteração de valores da venda."""
        report = InsideIntegrationService.send_sales_budget_to_inside(
            db=db, company_id=company_id, budget_id=budget_id, user_id=user_id, dry_run=True
        )
        formas: List[Dict[str, Any]] = []
        try:
            client = InsideIntegrationService.get_client(db, company_id, target_env="DEFAULT", allow_inactive=True)
            st, rj, _, _ = client.listar_formas_pagamento()
            if st == 200:
                for it in InsideIntegrationService._extract_inside_list(rj):
                    cod = it.get("codigoFormaPagamento") or it.get("codInterno") or it.get("codigo")
                    if cod:
                        formas.append({"codigo": int(cod), "descricao": (it.get("descricao") or "").strip()})
        except Exception:
            pass
        report["inside_formas_pagamento"] = formas
        return report

    @staticmethod
    def fix_sales_budget_registration(
        db: Session,
        company_id: UUID,
        budget_id: UUID,
        vendedor_codigo_service: Optional[int] = None,
        forma_pagamento_codigo_service: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Grava apenas os códigos do Inside no cadastro do vendedor / forma de pagamento. Não altera preços, itens nem condições."""
        from src.modules.professionals.models import Professional

        budget = db.query(SalesBudget).filter(
            SalesBudget.id == budget_id,
            SalesBudget.company_id == company_id,
        ).first()
        if not budget:
            raise HTTPException(status_code=404, detail="Orçamento / Venda não encontrada.")
        if budget.inside_orcamento_id:
            raise HTTPException(status_code=400, detail="Venda já enviada ao Inside ERP; não é possível alterar a correlação.")

        changes: List[str] = []

        if vendedor_codigo_service is not None:
            if vendedor_codigo_service <= 0:
                raise HTTPException(status_code=400, detail="O código do vendedor no Inside deve ser maior que zero.")
            if not budget.vendedor:
                raise HTTPException(status_code=400, detail="A venda não possui vendedor informado.")
            dup = db.query(Professional).filter(
                Professional.tenant_id == budget.tenant_id,
                Professional.codigo_service == vendedor_codigo_service,
                Professional.id != budget.vendedor.id,
            ).first()
            if dup:
                raise HTTPException(
                    status_code=400,
                    detail=f"O código de vendedor #{vendedor_codigo_service} já está vinculado a '{dup.name}'.",
                )
            budget.vendedor.codigo_service = vendedor_codigo_service
            changes.append(f"Vendedor '{budget.vendedor.name}' → código Inside #{vendedor_codigo_service}")

        if forma_pagamento_codigo_service is not None:
            if forma_pagamento_codigo_service <= 0:
                raise HTTPException(status_code=400, detail="O código da forma de pagamento no Inside deve ser maior que zero.")
            if not budget.forma_pagamento:
                raise HTTPException(status_code=400, detail="A venda não possui forma de pagamento informada.")
            client = InsideIntegrationService.get_client(db, company_id, target_env="DEFAULT", allow_inactive=True)
            st, rj, _, err = client.listar_formas_pagamento()
            if st != 200:
                raise HTTPException(status_code=502, detail=f"Falha ao validar forma de pagamento no Inside ERP: {err or st}")
            valid = {
                int(x.get("codigoFormaPagamento") or x.get("codInterno") or x.get("codigo") or 0)
                for x in InsideIntegrationService._extract_inside_list(rj)
            }
            if forma_pagamento_codigo_service not in valid:
                raise HTTPException(
                    status_code=400,
                    detail=f"A forma de pagamento #{forma_pagamento_codigo_service} não existe no Inside ERP.",
                )
            budget.forma_pagamento.codigo_service = forma_pagamento_codigo_service
            changes.append(f"Forma de pagamento '{budget.forma_pagamento.descricao}' → código Inside #{forma_pagamento_codigo_service}")

        if not changes:
            raise HTTPException(status_code=400, detail="Nenhum dado informado para correção.")

        budget.inside_last_error = None
        db.commit()
        return {"success": True, "message": "Correção aplicada: " + "; ".join(changes), "changes": changes}

    @staticmethod
    def reset_partial_sync(db: Session, company_id: UUID, budget_id: UUID) -> Dict[str, Any]:
        """Descarta o vínculo de um envio parcial (orçamento criado no Inside sem itens) para permitir novo envio."""
        budget = db.query(SalesBudget).filter(
            SalesBudget.id == budget_id,
            SalesBudget.company_id == company_id,
        ).first()
        if not budget:
            raise HTTPException(status_code=404, detail="Orçamento / Venda não encontrada.")
        if not budget.inside_orcamento_id:
            raise HTTPException(status_code=400, detail="Não há envio parcial registrado nesta venda.")
        if budget.inside_synced_at:
            raise HTTPException(status_code=400, detail="O envio desta venda foi concluído; não pode ser descartado.")
        old = budget.inside_orcamento_id
        budget.inside_orcamento_id = None
        budget.inside_prospect_id = None
        budget.inside_cliente_id = None
        budget.inside_last_error = None
        db.commit()
        return {
            "success": True,
            "message": f"Vínculo com o Orçamento Inside #{old} descartado. Cancele esse orçamento no Inside (se ainda não fez) e envie novamente.",
        }

    @staticmethod
    def retry_partial_sync_items(
        db: Session,
        company_id: UUID,
        budget_id: UUID,
        user_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """
        Tenta vincular apenas Produtos (/orcamento/produto) e Serviços (/orcamento/servico)
        a um orçamento já criado parcialmente no Inside ERP (ex: após reabri-lo para Status 'A' no Inside).
        """
        from src.modules.opportunity_kits.service import OpportunityKitService

        budget = db.query(SalesBudget).filter(
            SalesBudget.id == budget_id,
            SalesBudget.company_id == company_id,
        ).first()
        if not budget:
            raise HTTPException(status_code=404, detail="Orçamento / Venda não encontrada.")
        if not budget.inside_orcamento_id:
            raise HTTPException(status_code=400, detail="Nenhum orçamento parcial registrado para reenvio de itens.")
        if budget.inside_synced_at:
            raise HTTPException(status_code=400, detail="Os itens desta venda já foram sincronizados com o Inside ERP.")

        pre = InsideIntegrationService.send_sales_budget_to_inside(
            db=db, company_id=company_id, budget_id=budget_id, user_id=user_id, dry_run=True
        )
        if not pre.get("ready"):
            msgs = " | ".join(i["message"] for i in (pre.get("issues") or []))
            raise HTTPException(status_code=400, detail=f"Pendências impedem vincular itens: {msgs}")

        cod_orcamento = int(budget.inside_orcamento_id)
        client = InsideIntegrationService.get_client(db, company_id, target_env="DEFAULT", allow_inactive=False)

        # Monta listas consolidadas a partir do dry_run validado
        produtos_enviados_list: List[Dict[str, Any]] = []
        raw_prods = pre.get("produtos") or []
        if raw_prods:
            grouped_prods: Dict[int, Dict[str, Any]] = {}
            for rp in raw_prods:
                cp = int(rp["codigo"])
                if cp not in grouped_prods:
                    grouped_prods[cp] = {"codProduto": cp, "qtd": 0.0, "total": 0.0}
                grouped_prods[cp]["qtd"] += float(rp["quantidade"] or 1)
                grouped_prods[cp]["total"] += float(rp["valor_total"] or 0)
            for gp in grouped_prods.values():
                q_int = max(1, int(round(gp["qtd"])))
                produtos_enviados_list.append({
                    "codProduto": gp["codProduto"],
                    "quantidade": q_int,
                    "unitario": round(gp["total"] / q_int, 2),
                    "cobraLocado": False,
                })

            prod_payload = {"codInternoOrcamento": cod_orcamento, "produtos": produtos_enviados_list}
            st_vp, rj_vp, lat_vp, err_vp = client.vincular_produtos(prod_payload)
            InsideIntegrationService.log_request(
                db=db, company_id=company_id, endpoint="/api/integracoes-terceiros/orcamento/produto",
                http_method="POST", status_code=st_vp, request_payload=prod_payload,
                response_payload=rj_vp, latency_ms=lat_vp, error_message=err_vp, user_id=user_id,
            )
            if st_vp not in (200, 201) or (isinstance(rj_vp, dict) and rj_vp.get("success") is False):
                notif = "; ".join(rj_vp.get("notifications") or []) if isinstance(rj_vp, dict) else ""
                msg_err = f"Falha ao vincular Produtos no Orçamento #{cod_orcamento}: {notif or err_vp}"
                budget.inside_last_error = msg_err
                db.commit()
                raise HTTPException(status_code=400, detail=msg_err)

        servicos_enviados_list: List[Dict[str, Any]] = []
        raw_servs = pre.get("servicos") or []
        if raw_servs:
            grouped_servs: Dict[int, Dict[str, Any]] = {}
            for rs in raw_servs:
                cs = int(rs["codigo"])
                if cs not in grouped_servs:
                    grouped_servs[cs] = {"codServico": cs, "qtd": 0.0, "total": 0.0, "descs": []}
                if rs.get("descricao") and rs["descricao"] not in grouped_servs[cs]["descs"]:
                    grouped_servs[cs]["descs"].append(rs["descricao"])
                grouped_servs[cs]["qtd"] += float(rs["quantidade"] or 1)
                grouped_servs[cs]["total"] += float(rs["valor_total"] or 0)
            for gs in grouped_servs.values():
                q_int = max(1, int(round(gs["qtd"]))) if len(gs["descs"]) <= 1 else 1
                servicos_enviados_list.append({
                    "codServico": gs["codServico"],
                    "quantidade": q_int,
                    "unitario": round(gs["total"] / q_int, 2),
                })

            serv_payload = {"codInternoOrcamento": cod_orcamento, "servicos": servicos_enviados_list}
            st_vs, rj_vs, lat_vs, err_vs = client.vincular_servicos(serv_payload)
            InsideIntegrationService.log_request(
                db=db, company_id=company_id, endpoint="/api/integracoes-terceiros/orcamento/servico",
                http_method="POST", status_code=st_vs, request_payload=serv_payload,
                response_payload=rj_vs, latency_ms=lat_vs, error_message=err_vs, user_id=user_id,
            )
            if st_vs not in (200, 201) or (isinstance(rj_vs, dict) and rj_vs.get("success") is False):
                notif = "; ".join(rj_vs.get("notifications") or []) if isinstance(rj_vs, dict) else ""
                msg_err = f"Falha ao vincular Serviços no Orçamento #{cod_orcamento}: {notif or err_vs}"
                budget.inside_last_error = msg_err
                db.commit()
                raise HTTPException(status_code=400, detail=msg_err)

        budget.inside_synced_at = datetime.now(timezone.utc)
        budget.inside_last_error = None
        budget.status = "ENVIADO_ERP"
        db.commit()
        return {
            "success": True,
            "message": f"Produtos ({len(produtos_enviados_list)}) e Serviços ({len(servicos_enviados_list)}) vinculados com sucesso ao Orçamento Inside #{cod_orcamento}!",
            "inside_orcamento_id": cod_orcamento,
        }
