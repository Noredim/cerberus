import hashlib
import hmac
import re
import secrets
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, List, Dict, Any, Tuple
from uuid import UUID

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.core.config import settings
from src.modules.companies.models import Company, SalesTeam
from src.modules.customers.models import Customer
from src.modules.opportunity_kits.models import OpportunityKit, OpportunityKitItem
from src.modules.opportunity_kits.schemas import OpportunityKitCreate, OpportunityKitItemCreate
from src.modules.opportunity_kits.service import OpportunityKitService
from src.modules.payment_methods.models import FormaPagamento
from src.modules.products.models import Product, ProductInsideStock
from src.modules.sales_budgets.express_service import save_express_sale, get_applicable_commercial_policies, calculate_express_pricing
from src.modules.sales_budgets.models import SalesBudget, SalesBudgetItem, RentalBudgetItem
from src.modules.sales_budgets.schemas import ExpressSaleSaveRequest, ExpressSaleItemInput, ExpressKitPricingRequest
from src.modules.users.models import User

from .models import WarsLabConfig, WarsLabOpportunity, WarsLabLog
from .schemas import (
    WarsLabConfigUpdate,
    WarsLabGeneratedCredentials,
    WarsLabInboundRequest,
)


def _d(val: Any) -> Decimal:
    if val is None:
        return Decimal("0.00")
    return Decimal(str(val))


def _round2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _fernet() -> Fernet:
    return Fernet(settings.EMAIL_ENCRYPTION_KEY.encode("utf-8"))


def _encrypt_secret(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    return _fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def _decrypt_secret(token: Optional[str]) -> Optional[str]:
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return None


def _only_digits(val: Optional[str]) -> str:
    return re.sub(r"\D", "", val or "")


class WarsLabIntegrationService:

    @staticmethod
    def build_inbound_url(request_base_url: Optional[str] = None) -> str:
        base = (request_base_url or getattr(settings, "FRONTEND_URL", "") or "https://cerberus.stelseg.com.br").rstrip("/")
        return f"{base}/api/integrations/wars-lab/oportunidades"

    @staticmethod
    def get_or_create_config(db: Session, tenant_id: str, company_id: UUID) -> WarsLabConfig:
        cfg = db.query(WarsLabConfig).filter(WarsLabConfig.company_id == company_id).first()
        if not cfg:
            cfg = WarsLabConfig(
                tenant_id=tenant_id,
                company_id=company_id,
                inbound_header_name="X-API-KEY",
                segment_team_map={},
                is_active=False,
            )
            db.add(cfg)
            db.commit()
            db.refresh(cfg)
        return cfg

    @staticmethod
    def update_config(
        db: Session,
        tenant_id: str,
        company_id: UUID,
        data: WarsLabConfigUpdate,
    ) -> WarsLabConfig:
        cfg = WarsLabIntegrationService.get_or_create_config(db, tenant_id, company_id)
        cfg.inbound_header_name = (data.inbound_header_name or "X-API-KEY").strip() or "X-API-KEY"
        cfg.outbound_return_url = data.outbound_return_url.strip() if data.outbound_return_url else None
        if data.outbound_key is not None and data.outbound_key.strip():
            cfg.outbound_key_enc = _encrypt_secret(data.outbound_key.strip())
        if data.outbound_token is not None and data.outbound_token.strip():
            cfg.outbound_token_enc = _encrypt_secret(data.outbound_token.strip())
        cfg.segment_team_map = data.segment_team_map or {}
        cfg.default_sales_team_id = data.default_sales_team_id
        cfg.default_payment_method_id = data.default_payment_method_id
        cfg.is_active = bool(data.is_active)
        db.commit()
        db.refresh(cfg)
        return cfg

    @staticmethod
    def generate_inbound_credentials(
        db: Session,
        tenant_id: str,
        company_id: UUID,
        inbound_url: str,
    ) -> WarsLabGeneratedCredentials:
        cfg = WarsLabIntegrationService.get_or_create_config(db, tenant_id, company_id)
        raw_key = f"clk_{secrets.token_urlsafe(24)}"
        raw_token = f"clt_{secrets.token_urlsafe(32)}"
        preview = f"{raw_key[:8]}...{raw_key[-4:]}"

        cfg.inbound_key_hash = _hash_secret(raw_key)
        cfg.inbound_token_hash = _hash_secret(raw_token)
        cfg.inbound_key_preview = preview
        cfg.is_active = True
        db.commit()
        db.refresh(cfg)

        return WarsLabGeneratedCredentials(
            header_name=cfg.inbound_header_name or "X-API-KEY",
            api_key=raw_key,
            bearer_token=raw_token,
            inbound_url=inbound_url,
            key_preview=preview,
        )

    @staticmethod
    def authenticate_inbound(
        db: Session,
        headers: Dict[str, str],
    ) -> WarsLabConfig:
        """Valida X-API-KEY (ou cabeçalho configurado) e Authorization: Bearer <token> contra hashes no banco."""
        norm_headers = {k.lower(): v for k, v in headers.items()}
        auth_header = norm_headers.get("authorization", "")
        bearer_token = ""
        if auth_header.lower().startswith("bearer "):
            bearer_token = auth_header[7:].strip()

        if not bearer_token:
            raise HTTPException(
                status_code=401,
                detail={"mensagem": "Cabeçalho Authorization Bearer ausente ou inválido."},
            )

        token_hash = _hash_secret(bearer_token)
        active_configs = db.query(WarsLabConfig).filter(
            WarsLabConfig.is_active == True,
            WarsLabConfig.inbound_key_hash.isnot(None),
            WarsLabConfig.inbound_token_hash.isnot(None),
        ).all()

        for cfg in active_configs:
            header_name = (cfg.inbound_header_name or "X-API-KEY").lower()
            api_key = (norm_headers.get(header_name) or "").strip()
            if not api_key:
                continue
            key_hash = _hash_secret(api_key)
            if hmac.compare_digest(key_hash, cfg.inbound_key_hash or "") and hmac.compare_digest(
                token_hash, cfg.inbound_token_hash or ""
            ):
                return cfg

        raise HTTPException(
            status_code=401,
            detail={"mensagem": "Credenciais inválidas (X-API-KEY ou Bearer Token incorretos)."},
        )

    @staticmethod
    def log_event(
        db: Session,
        tenant_id: str,
        company_id: UUID,
        direction: str,
        endpoint: str,
        status_code: Optional[int],
        request_payload: Any,
        response_payload: Any,
        latency_ms: int = 0,
        idempotency_key: Optional[str] = None,
        id_externo: Optional[str] = None,
        sales_budget_id: Optional[UUID] = None,
        error_message: Optional[str] = None,
    ) -> None:
        try:
            entry = WarsLabLog(
                tenant_id=tenant_id,
                company_id=company_id,
                sales_budget_id=sales_budget_id,
                direction=direction,
                endpoint=endpoint,
                http_method="POST",
                status_code=status_code,
                idempotency_key=idempotency_key,
                id_externo=id_externo,
                request_payload=request_payload,
                response_payload=response_payload,
                latency_ms=latency_ms,
                error_message=error_message,
            )
            db.add(entry)
            db.commit()
        except Exception:
            db.rollback()

    @staticmethod
    def _validate_discounts(payload: WarsLabInboundRequest) -> Dict[str, float]:
        """Valida que alterações de preço ocorram exclusivamente por % de desconto [0, 100)."""
        d = payload.descontos
        geral = float(d.geral) if (d and d.geral is not None) else None
        venda = float(d.venda) if (d and d.venda is not None) else None
        instalacao = float(d.instalacao) if (d and d.instalacao is not None) else None
        servicos_mensais = float(d.servicos_mensais) if (d and d.servicos_mensais is not None) else None

        for label, val in (
            ("geral", geral),
            ("venda", venda),
            ("instalacao", instalacao),
            ("servicos_mensais", servicos_mensais),
        ):
            if val is not None and (val < 0 or val >= 100):
                raise HTTPException(
                    status_code=400,
                    detail={
                        "mensagem": f"Percentual de desconto '{label}' inválido ({val}%). Informe valor entre 0 e 99,99%."
                    },
                )

        return {
            "geral": geral,
            "venda": venda if venda is not None else (geral or 0.0),
            "instalacao": instalacao if instalacao is not None else (geral or 0.0),
            "servicos_mensais": servicos_mensais if servicos_mensais is not None else (geral or 0.0),
        }

    @staticmethod
    def _resolve_products_strict(
        db: Session,
        company_id: UUID,
        tenant_id: str,
        itens: List[Any],
    ) -> List[Tuple[Any, Product, Decimal]]:
        """
        Regra de Ouro: NÃO aceita cod_erp nulo ou inexistente na Empresa 01 (Stelmat).
        Qualquer item inválido aborta com HTTP 400 informando o nome exato do material.
        """
        if not itens:
            raise HTTPException(
                status_code=400,
                detail={"mensagem": "A lista de materiais não pode estar vazia."},
            )

        cods = [int(it.cod_erp) for it in itens if it.cod_erp is not None and int(it.cod_erp) > 0]
        products_by_code: Dict[int, Product] = {}
        if cods:
            prods = (
                db.query(Product)
                .filter(
                    Product.tenant_id == tenant_id,
                    Product.codigo_service.in_(cods),
                    Product.ativo == True,
                )
                .all()
            )
            for p in prods:
                if p.codigo_service is not None:
                    # Prefere produto da mesma company_id se houver
                    if int(p.codigo_service) not in products_by_code or str(p.company_id) == str(company_id):
                        products_by_code[int(p.codigo_service)] = p

        invalid_items: List[Dict[str, Any]] = []
        resolved: List[Tuple[Any, Product, Decimal]] = []

        for it in itens:
            if it.cod_erp is None or int(it.cod_erp) <= 0:
                invalid_items.append({
                    "nome": it.nome,
                    "cod_erp": it.cod_erp,
                    "motivo": f'O material "{it.nome}" está com o COD_ERP inválido.',
                })
                continue

            prod = products_by_code.get(int(it.cod_erp))
            if not prod:
                invalid_items.append({
                    "nome": it.nome,
                    "cod_erp": it.cod_erp,
                    "motivo": f'O material "{it.nome}" está com o COD_ERP inválido (código {it.cod_erp} não encontrado no catálogo Empresa 01).',
                })
                continue

            # Custo unitário base: estoque Stelmat Novos -> inside_cached_preco -> ultimo_preco_compra -> preco
            stock_novos = (
                db.query(ProductInsideStock)
                .filter(
                    ProductInsideStock.product_id == prod.id,
                    ProductInsideStock.tipo_estoque == "NOVOS",
                )
                .first()
            )
            base_cost = _d(
                (stock_novos.custo if stock_novos and _d(stock_novos.custo) > 0 else None)
                or (prod.inside_cached_preco if _d(prod.inside_cached_preco) > 0 else None)
                or (prod.ultimo_preco_compra if _d(prod.ultimo_preco_compra) > 0 else None)
                or (stock_novos.preco if stock_novos and _d(stock_novos.preco) > 0 else None)
                or 0
            )
            resolved.append((it, prod, base_cost))

        if invalid_items:
            first_msg = invalid_items[0]["motivo"]
            if len(invalid_items) > 1:
                nomes = ", ".join(f'"{x["nome"]}"' for x in invalid_items[:5])
                first_msg = f"Existem {len(invalid_items)} materiais com COD_ERP inválido: {nomes}."
            raise HTTPException(
                status_code=400,
                detail={
                    "mensagem": first_msg,
                    "itens_invalidos": invalid_items,
                },
            )

        return resolved

    @staticmethod
    def _resolve_sales_team(db: Session, cfg: WarsLabConfig, segmento: Optional[str]) -> SalesTeam:
        seg_key = (segmento or "").strip().lower()
        mapped_id = (cfg.segment_team_map or {}).get(seg_key)
        team = None
        if mapped_id:
            try:
                team = db.query(SalesTeam).filter(SalesTeam.id == UUID(str(mapped_id))).first()
            except Exception:
                team = None
        if not team and cfg.default_sales_team_id:
            team = db.query(SalesTeam).filter(SalesTeam.id == cfg.default_sales_team_id).first()
        if not team:
            team = (
                db.query(SalesTeam)
                .filter(
                    SalesTeam.company_id == cfg.company_id,
                    SalesTeam.permite_venda_express == True,
                    SalesTeam.ativo == True,
                )
                .first()
            )
        if not team:
            raise HTTPException(
                status_code=400,
                detail={"mensagem": "Nenhuma Equipe de Venda Express ativa configurada para a integração Wars Lab."},
            )
        return team

    @staticmethod
    def _resolve_user(db: Session, tenant_id: str, email: Optional[str]) -> Optional[User]:
        if email and email.strip():
            user = db.query(User).filter(
                User.tenant_id == tenant_id,
                User.email.ilike(email.strip()),
                User.is_active == True,
            ).first()
            if user:
                return user
        return db.query(User).filter(User.tenant_id == tenant_id, User.is_active == True).first()

    @staticmethod
    def _lookup_cnpj_for_customer(db: Session, cnpj_digits: str) -> Optional[Dict[str, Any]]:
        """Busca dados cadastrais de CNPJ na base local (cnpj_public), cache ou ReceitaWS."""
        if len(cnpj_digits) != 14:
            return None

        # 1. Base local ETL (cnpj_public)
        try:
            from sqlalchemy import text
            row = db.execute(
                text("""
                    SELECT emp.razao_social, e.nome_fantasia, e.uf, e.municipio_ibge,
                           e.cep, e.logradouro, e.numero, e.complemento, e.bairro,
                           e.ddd1, e.telefone1, e.email
                    FROM cnpj_public.estabelecimentos e
                    JOIN cnpj_public.empresas emp ON e.cnpj_basico = emp.cnpj_basico
                    WHERE e.cnpj = :cnpj
                    LIMIT 1
                """),
                {"cnpj": cnpj_digits},
            ).mappings().first()
            if row and (row.get("razao_social") or row.get("nome_fantasia")):
                ddd = (row.get("ddd1") or "").strip()
                tel = (row.get("telefone1") or "").strip()
                telefone = f"{ddd}{tel}" if (ddd or tel) else None
                return {
                    "razao_social": (row.get("razao_social") or row.get("nome_fantasia") or "").strip(),
                    "nome_fantasia": (row.get("nome_fantasia") or "").strip() or None,
                    "uf": (row.get("uf") or "").strip().upper() or None,
                    "municipio_ibge": (row.get("municipio_ibge") or "").strip() or None,
                    "cep": _only_digits(row.get("cep")) or None,
                    "logradouro": (row.get("logradouro") or "").strip() or None,
                    "numero": (row.get("numero") or "").strip() or None,
                    "complemento": (row.get("complemento") or "").strip() or None,
                    "bairro": (row.get("bairro") or "").strip() or None,
                    "telefone": telefone,
                    "email": (row.get("email") or "").strip() or None,
                    "rfb_raw_json": None,
                }
        except Exception:
            pass

        # 2. Cache local (CnpjQueryCache)
        try:
            from src.modules.companies.models import CnpjQueryCache
            cached = db.query(CnpjQueryCache).filter(CnpjQueryCache.cnpj == cnpj_digits).first()
            raw = (cached.raw_body_json or cached.mapped_body_json) if cached else None
            if isinstance(raw, dict):
                razao = (raw.get("nome") or raw.get("razaoSocial") or raw.get("fantasia") or raw.get("nomeFantasia") or "").strip()
                if razao and razao.upper() != "ERROR":
                    return {
                        "razao_social": razao,
                        "nome_fantasia": (raw.get("fantasia") or raw.get("nomeFantasia") or "").strip() or None,
                        "uf": (raw.get("uf") or "").strip().upper() or None,
                        "municipio_ibge": None,
                        "cep": _only_digits(raw.get("cep")) or None,
                        "logradouro": (raw.get("logradouro") or "").strip() or None,
                        "numero": (raw.get("numero") or "").strip() or None,
                        "complemento": (raw.get("complemento") or "").strip() or None,
                        "bairro": (raw.get("bairro") or "").strip() or None,
                        "telefone": (raw.get("telefone") or "").strip() or None,
                        "email": (raw.get("email") or "").strip() or None,
                        "rfb_raw_json": raw if cached.raw_body_json else None,
                    }
        except Exception:
            pass

        # 3. ReceitaWS
        try:
            with httpx.Client(timeout=4.0) as client:
                resp = client.get(
                    f"https://www.receitaws.com.br/v1/cnpj/{cnpj_digits}",
                    headers={"User-Agent": "Cerberus-WarsLab/1.0"},
                )
                if resp.is_success:
                    data = resp.json()
                    if isinstance(data, dict) and str(data.get("status", "")).upper() != "ERROR":
                        razao = (data.get("nome") or data.get("fantasia") or "").strip()
                        if razao:
                            return {
                                "razao_social": razao,
                                "nome_fantasia": (data.get("fantasia") or "").strip() or None,
                                "uf": (data.get("uf") or "").strip().upper() or None,
                                "municipio_ibge": None,
                                "cep": _only_digits(data.get("cep")) or None,
                                "logradouro": (data.get("logradouro") or "").strip() or None,
                                "numero": (data.get("numero") or "").strip() or None,
                                "complemento": (data.get("complemento") or "").strip() or None,
                                "bairro": (data.get("bairro") or "").strip() or None,
                                "telefone": (data.get("telefone") or "").strip() or None,
                                "email": (data.get("email") or "").strip() or None,
                                "rfb_raw_json": data,
                            }
        except Exception:
            pass

        return None

    @staticmethod
    def _resolve_customer(
        db: Session,
        tenant_id: str,
        cliente: Any,
    ) -> Tuple[Optional[UUID], Optional[str]]:
        if not cliente:
            return None, "Cliente Wars Lab"
        doc_digits = _only_digits(getattr(cliente, "documento", None))
        if doc_digits:
            # Busca por CNPJ/CPF exato (com ou sem máscara)
            candidates = db.query(Customer).filter(Customer.tenant_id == tenant_id).all()
            for c in candidates:
                if _only_digits(c.cnpj) == doc_digits:
                    return c.id, None

            # Se for CNPJ (14 dígitos) e não existir cadastro, tenta consultar e cadastrar automaticamente
            if len(doc_digits) == 14:
                info = WarsLabIntegrationService._lookup_cnpj_for_customer(db, doc_digits)
                if info and info.get("razao_social"):
                    from src.modules.catalog.models import City, State
                    uf = info.get("uf") or (getattr(cliente, "uf", None) or "").strip().upper() or None
                    state_obj = db.query(State).filter(State.sigla == uf).first() if uf else None
                    city_obj = None
                    if info.get("municipio_ibge"):
                        city_obj = db.query(City).filter(City.ibge_code == info["municipio_ibge"]).first()
                    if not city_obj and state_obj and getattr(cliente, "cidade", None):
                        city_obj = (
                            db.query(City)
                            .filter(City.state_id == state_obj.id, City.nome.ilike(cliente.cidade.strip()))
                            .first()
                        )

                    new_customer = Customer(
                        tenant_id=tenant_id,
                        company_id=None,  # Visível para todas as empresas do tenant
                        cnpj=doc_digits,  # Formato predominante na base (somente dígitos)
                        razao_social=info["razao_social"],
                        nome_fantasia=info.get("nome_fantasia"),
                        tipo="PRIVADO",
                        email=info.get("email") or getattr(cliente, "email", None) or None,
                        telefone=info.get("telefone") or getattr(cliente, "telefone", None) or None,
                        cep=info.get("cep") or _only_digits(getattr(cliente, "cep", None)) or None,
                        logradouro=info.get("logradouro") or getattr(cliente, "endereco", None) or None,
                        numero=info.get("numero"),
                        complemento=info.get("complemento"),
                        bairro=info.get("bairro"),
                        state_id=state_obj.id if state_obj else None,
                        municipality_id=city_obj.id if city_obj else None,
                        municipio_ibge=info.get("municipio_ibge"),
                    )
                    db.add(new_customer)
                    db.flush()
                    if info.get("rfb_raw_json"):
                        try:
                            from src.modules.ibscbs.rfb_enrichment_service import apply_receitaws_to_customer
                            apply_receitaws_to_customer(db, new_customer, info["rfb_raw_json"], commit=False)
                        except Exception:
                            pass
                    return new_customer.id, None

        return None, (getattr(cliente, "nome", None) or "Cliente Wars Lab").strip()

    @staticmethod
    def _distribute_unit_prices(
        kit_items: List[Tuple[Any, Product, Decimal]],
        kit_total_final: Decimal,
        is_comodato: bool,
    ) -> List[Dict[str, Any]]:
        """
        Distribui o total calculado pelo motor Express proporcionalmente pelos custos-base de cada item
        para retornar o preço unitário readequado por cod_erp.
        """
        weighted_costs: List[Decimal] = []
        for it, _prod, base_cost in kit_items:
            qty = _d(it.quantidade)
            w = (base_cost if base_cost > 0 else Decimal("1.00")) * qty
            weighted_costs.append(w)

        sum_weights = sum(weighted_costs, Decimal("0.00"))
        out_items: List[Dict[str, Any]] = []

        for idx, (it, _prod, _base_cost) in enumerate(kit_items):
            qty = _d(it.quantidade)
            share = (weighted_costs[idx] / sum_weights) if sum_weights > 0 else (Decimal("1") / Decimal(len(kit_items)))
            item_total = kit_total_final * share
            unit_price = _round2(item_total / qty) if qty > 0 else Decimal("0.00")

            entry: Dict[str, Any] = {
                "cod_erp": int(it.cod_erp),
                "quantidade": float(it.quantidade),
            }
            if is_comodato:
                entry["preco_comodato_mensal"] = float(unit_price)
            else:
                entry["preco_venda"] = float(unit_price)
            out_items.append(entry)

        return out_items

    @staticmethod
    def process_inbound_opportunity(
        db: Session,
        cfg: WarsLabConfig,
        payload: WarsLabInboundRequest,
        idempotency_key: Optional[str],
        endpoint_path: str,
    ) -> Dict[str, Any]:
        t0 = time.monotonic()
        raw_req_dict = payload.model_dump(mode="json")

        # 1. Replay idempotente exato se mesma Idempotency-Key já processada
        existing_link = (
            db.query(WarsLabOpportunity)
            .filter(
                WarsLabOpportunity.tenant_id == cfg.tenant_id,
                WarsLabOpportunity.company_id == cfg.company_id,
                WarsLabOpportunity.id_externo == payload.projeto.id_externo,
            )
            .first()
        )
        if (
            idempotency_key
            and existing_link
            and existing_link.last_idempotency_key == idempotency_key
            and existing_link.last_response_json
        ):
            cached = dict(existing_link.last_response_json)
            WarsLabIntegrationService.log_event(
                db=db,
                tenant_id=cfg.tenant_id,
                company_id=cfg.company_id,
                direction="INBOUND",
                endpoint=endpoint_path,
                status_code=200,
                request_payload=raw_req_dict,
                response_payload=cached,
                latency_ms=int((time.monotonic() - t0) * 1000),
                idempotency_key=idempotency_key,
                id_externo=payload.projeto.id_externo,
                sales_budget_id=existing_link.sales_budget_id,
            )
            return cached

        # Se veio oportunidade_id explícito e não achou por id_externo, tenta localizar pelo numero_orcamento
        if not existing_link and payload.oportunidade_id:
            existing_link = (
                db.query(WarsLabOpportunity)
                .filter(
                    WarsLabOpportunity.tenant_id == cfg.tenant_id,
                    WarsLabOpportunity.company_id == cfg.company_id,
                    WarsLabOpportunity.oportunidade_codigo == payload.oportunidade_id.strip(),
                )
                .first()
            )

        try:
            # 2. Validações bloqueantes: descontos + cod_erp estrito (Empresa 01)
            discounts = WarsLabIntegrationService._validate_discounts(payload)
            resolved_items = WarsLabIntegrationService._resolve_products_strict(
                db, cfg.company_id, cfg.tenant_id, payload.itens
            )
            sales_team = WarsLabIntegrationService._resolve_sales_team(db, cfg, payload.projeto.segmento)
            user_obj = WarsLabIntegrationService._resolve_user(
                db, cfg.tenant_id, payload.vendedor.email if payload.vendedor else None
            )
            customer_id, customer_nome_avulso = WarsLabIntegrationService._resolve_customer(
                db, cfg.tenant_id, payload.cliente
            )

            forma_pagamento_id = cfg.default_payment_method_id
            if not forma_pagamento_id:
                fp = db.query(FormaPagamento).filter(FormaPagamento.tenant_id == cfg.tenant_id).first()
                forma_pagamento_id = fp.id if fp else None

            # 3. Agrupar itens por tipo de kit conforme regra (venda/instalacao/servicos_mensais ou comodato)
            tipo_norm = (payload.tipo or "venda").strip().lower()
            kit_groups: Dict[str, List[Tuple[Any, Product, Decimal]]] = {}
            if tipo_norm == "comodato":
                kit_groups["servicos_mensais"] = resolved_items
            else:
                for tuple_it in resolved_items:
                    tk = (tuple_it[0].tipo_kit or "venda").strip().lower()
                    if tk not in ("venda", "instalacao", "servicos_mensais"):
                        tk = "venda"
                    kit_groups.setdefault(tk, []).append(tuple_it)

            # 4. Criar/Limpar kits vinculados ao SalesBudget e executar save_express_sale
            budget_id = existing_link.sales_budget_id if existing_link else None
            if budget_id:
                existing_budget = db.query(SalesBudget).filter(SalesBudget.id == budget_id).first()
                if not existing_budget:
                    budget_id = None
            if budget_id:
                old_kits = db.query(OpportunityKit).filter(OpportunityKit.sales_budget_id == budget_id).all()
                for ok in old_kits:
                    db.delete(ok)
                db.flush()

            kit_svc = OpportunityKitService(db)
            created_kits: List[Tuple[str, OpportunityKit, List[Tuple[Any, Product, Decimal]], float]] = []

            policies = get_applicable_commercial_policies(
                db, str(cfg.company_id), sales_team.id, user_id=user_obj.id if user_obj else None, tenant_id=cfg.tenant_id
            )
            base_factor = max((_d(p.fator_limite) for p in policies), default=Decimal("2.20"))
            if base_factor < Decimal("1.50"):
                base_factor = Decimal("1.50")

            prazo_meses = int(payload.prazo_meses or (36 if tipo_norm == "comodato" else 1))

            for group_key, group_items in kit_groups.items():
                if group_key == "servicos_mensais":
                    tipo_contrato = "COMODATO" if tipo_norm == "comodato" else "LOCACAO"
                    nome_kit = f"Wars Lab — {'Comodato' if tipo_norm == 'comodato' else 'Serviços Mensais'}"
                    desc_pct = float(discounts["servicos_mensais"])
                elif group_key == "instalacao":
                    tipo_contrato = "INSTALACAO"
                    nome_kit = "Wars Lab — Instalação"
                    desc_pct = float(discounts["instalacao"])
                else:
                    tipo_contrato = "VENDA_EQUIPAMENTOS"
                    nome_kit = "Wars Lab — Venda de Equipamentos"
                    desc_pct = float(discounts["venda"])

                kit_items_create = [
                    OpportunityKitItemCreate(
                        product_id=prod.id,
                        tipo_item="PRODUTO",
                        descricao_item=prod.nome or it.nome,
                        quantidade_no_kit=Decimal(str(it.quantidade)),
                        ordem_exibicao=idx + 1,
                    )
                    for idx, (it, prod, _cost) in enumerate(group_items)
                ]

                kit_create = OpportunityKitCreate(
                    sales_budget_id=budget_id,
                    is_express_exclusive=True,
                    nome_kit=nome_kit,
                    descricao_kit=f"Projeto Wars Lab: {payload.projeto.nome or payload.projeto.id_externo}",
                    ativo=True,
                    quantidade_kits=1,
                    tipo_contrato=tipo_contrato,
                    tipo_precificacao="DINAMICO_CUSTO",
                    prazo_contrato_meses=prazo_meses,
                    fator_margem_locacao=base_factor,
                    fator_margem_instalacao=base_factor,
                    fator_margem_servicos_produtos=base_factor,
                    items=kit_items_create,
                    sales_teams=[sales_team.id],
                )
                created_kit = kit_svc.create_kit(
                    tenant_id=cfg.tenant_id,
                    company_id=str(cfg.company_id),
                    data=kit_create,
                    current_user=None,
                )
                created_kits.append((group_key, created_kit, group_items, desc_pct))

            express_items_input = []
            for _gk, ck, _gi, desc_pct in created_kits:
                p_preview = calculate_express_pricing(
                    db=db,
                    tenant_id=cfg.tenant_id,
                    company_id=str(cfg.company_id),
                    req=ExpressKitPricingRequest(
                        opportunity_kit_id=ck.id,
                        sales_budget_id=budget_id,
                        sales_team_id=sales_team.id,
                        desconto_percentual=desc_pct,
                        acrescimo_percentual=0.0,
                        quantidade=1,
                    ),
                    current_user=user_obj,
                )
                express_items_input.append(
                    ExpressSaleItemInput(
                        opportunity_kit_id=ck.id,
                        quantidade=1,
                        valor_final=float(p_preview.valor_unitario_final),
                        desconto_percentual=desc_pct,
                        acrescimo_percentual=0.0,
                        origem_preco="DESCONTO" if desc_pct > 0 else "TABELA",
                    )
                )

            proj_nome = payload.projeto.nome or payload.projeto.id_externo
            titulo = f"[Wars Lab] {proj_nome}"[:250]
            obs_lines = [f"Origem: Wars Lab Projetos | ID Externo: {payload.projeto.id_externo} | Versão: {payload.versao}"]
            if payload.projeto.sistema:
                obs_lines.append(f"Sistema: {payload.projeto.sistema}")

            express_req = ExpressSaleSaveRequest(
                budget_id=budget_id,
                customer_id=str(customer_id) if customer_id else None,
                customer_nome=customer_nome_avulso,
                sales_team_id=sales_team.id,
                vendedor_id=str(user_obj.id) if user_obj else None,
                forma_pagamento_id=forma_pagamento_id,
                titulo=titulo,
                observacoes=" | ".join(obs_lines),
                items=express_items_input,
            )

            saved_budget = save_express_sale(
                db=db,
                tenant_id=cfg.tenant_id,
                company_id=str(cfg.company_id),
                req=express_req,
                current_user=user_obj,
            )

            # Remove only if any kit remained unlinked
            if not budget_id:
                for _gk, ck, _gi, _dp in created_kits:
                    if ck.sales_budget_id is None:
                        db.delete(ck)
                db.flush()

            # 5. Montar resposta síncrona com preços unitários e totais da Venda Express
            totais_venda = Decimal("0.00")
            totais_instalacao = Decimal("0.00")
            totais_comodato_mensal = Decimal("0.00")
            response_itens: List[Dict[str, Any]] = []

            # Map calculated totals by tipo_contrato from saved_budget.items & saved_budget.rental_items
            venda_by_tipo: Dict[str, Decimal] = {}
            for sbi in (saved_budget.items or []):
                kit_obj = db.query(OpportunityKit).filter(OpportunityKit.id == sbi.opportunity_kit_id).first() if sbi.opportunity_kit_id else None
                tk = kit_obj.tipo_contrato if kit_obj else "VENDA_EQUIPAMENTOS"
                venda_by_tipo[tk] = venda_by_tipo.get(tk, Decimal("0.00")) + _d(getattr(sbi, "total_venda", None) or getattr(sbi, "venda_unit", 0))

            rental_by_tipo: Dict[str, Decimal] = {}
            for rbi in (saved_budget.rental_items or []):
                tk = getattr(rbi, "tipo_contrato_kit", None) or "COMODATO"
                rental_by_tipo[tk] = rental_by_tipo.get(tk, Decimal("0.00")) + _d(getattr(rbi, "kit_valor_mensal", None) or getattr(rbi, "valor_mensal", 0))

            for group_key, ck, group_items, _desc_pct in created_kits:
                is_comodato_kit = group_key == "servicos_mensais"
                if is_comodato_kit:
                    tk = "COMODATO" if tipo_norm == "comodato" else "LOCACAO"
                    kit_total = rental_by_tipo.get(tk, Decimal("0.00"))
                    totais_comodato_mensal += kit_total
                elif group_key == "instalacao":
                    kit_total = venda_by_tipo.get("INSTALACAO") or rental_by_tipo.get("INSTALACAO") or Decimal("0.00")
                    totais_instalacao += kit_total
                else:
                    kit_total = venda_by_tipo.get("VENDA_EQUIPAMENTOS", Decimal("0.00"))
                    totais_venda += kit_total

                response_itens.extend(
                    WarsLabIntegrationService._distribute_unit_prices(group_items, kit_total, is_comodato_kit)
                )

            response_payload: Dict[str, Any] = {
                "oportunidade_id": saved_budget.numero_orcamento,
                "status": "precificado",
                "observacao": f"Proposta {saved_budget.numero_orcamento} criada/atualizada e precificada na Venda Express.",
                "itens": response_itens,
                "totais": {
                    "venda": float(_round2(totais_venda)),
                    "comodato_mensal": float(_round2(totais_comodato_mensal)),
                    "instalacao": float(_round2(totais_instalacao)),
                },
            }

            # 6. Persistir vínculo e cache idempotente
            if not existing_link:
                existing_link = WarsLabOpportunity(
                    tenant_id=cfg.tenant_id,
                    company_id=cfg.company_id,
                    sales_budget_id=saved_budget.id,
                    id_externo=payload.projeto.id_externo,
                    oportunidade_codigo=saved_budget.numero_orcamento,
                )
                db.add(existing_link)
            else:
                existing_link.sales_budget_id = saved_budget.id

            existing_link.oportunidade_codigo = saved_budget.numero_orcamento
            existing_link.projeto_nome = payload.projeto.nome
            existing_link.segmento = payload.projeto.segmento
            existing_link.sistema = payload.projeto.sistema
            existing_link.tipo = tipo_norm
            existing_link.prazo_meses = payload.prazo_meses
            existing_link.last_evento = payload.evento
            existing_link.last_versao = int(payload.versao or 1)
            existing_link.wars_lab_status = "precificado"
            existing_link.descontos_aplicados = discounts
            existing_link.last_idempotency_key = idempotency_key
            existing_link.last_response_json = response_payload
            existing_link.last_inbound_payload = raw_req_dict
            existing_link.last_returned_at = datetime.now(timezone.utc)
            db.commit()

            WarsLabIntegrationService.log_event(
                db=db,
                tenant_id=cfg.tenant_id,
                company_id=cfg.company_id,
                direction="INBOUND",
                endpoint=endpoint_path,
                status_code=200,
                request_payload=raw_req_dict,
                response_payload=response_payload,
                latency_ms=int((time.monotonic() - t0) * 1000),
                idempotency_key=idempotency_key,
                id_externo=payload.projeto.id_externo,
                sales_budget_id=saved_budget.id,
            )
            return response_payload

        except HTTPException as exc:
            db.rollback()
            err_body = exc.detail if isinstance(exc.detail, dict) else {"mensagem": str(exc.detail)}
            WarsLabIntegrationService.log_event(
                db=db,
                tenant_id=cfg.tenant_id,
                company_id=cfg.company_id,
                direction="INBOUND",
                endpoint=endpoint_path,
                status_code=exc.status_code,
                request_payload=raw_req_dict,
                response_payload=err_body,
                latency_ms=int((time.monotonic() - t0) * 1000),
                idempotency_key=idempotency_key,
                id_externo=payload.projeto.id_externo,
                sales_budget_id=existing_link.sales_budget_id if existing_link else None,
                error_message=err_body.get("mensagem"),
            )
            raise
        except Exception as exc:
            db.rollback()
            err_msg = f"Erro interno ao processar projeto Wars Lab: {str(exc)}"
            WarsLabIntegrationService.log_event(
                db=db,
                tenant_id=cfg.tenant_id,
                company_id=cfg.company_id,
                direction="INBOUND",
                endpoint=endpoint_path,
                status_code=500,
                request_payload=raw_req_dict,
                response_payload={"mensagem": err_msg},
                latency_ms=int((time.monotonic() - t0) * 1000),
                idempotency_key=idempotency_key,
                id_externo=payload.projeto.id_externo,
                sales_budget_id=existing_link.sales_budget_id if existing_link else None,
                error_message=err_msg,
            )
            raise HTTPException(status_code=500, detail={"mensagem": err_msg})

    @staticmethod
    def build_return_payload_from_budget(
        db: Session,
        link: WarsLabOpportunity,
        status_value: str = "precificado",
        observacao: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Lê os valores atuais da Venda Express no banco (readequados via % de desconto) e monta o payload de retorno."""
        budget_obj = db.query(SalesBudget).filter(SalesBudget.id == link.sales_budget_id).first()
        kits = db.query(OpportunityKit).filter(OpportunityKit.sales_budget_id == link.sales_budget_id).all()
        sb_items = (budget_obj.items or []) if budget_obj else []
        rb_items = (budget_obj.rental_items or []) if budget_obj else []

        venda_by_kit: Dict[UUID, Decimal] = {}
        for sbi in sb_items:
            if sbi.opportunity_kit_id:
                venda_by_kit[sbi.opportunity_kit_id] = venda_by_kit.get(sbi.opportunity_kit_id, Decimal("0.00")) + _d(getattr(sbi, "total_venda", None) or getattr(sbi, "venda_unit", 0))

        rental_by_kit: Dict[UUID, Decimal] = {}
        for rbi in rb_items:
            if rbi.opportunity_kit_id:
                rental_by_kit[rbi.opportunity_kit_id] = rental_by_kit.get(rbi.opportunity_kit_id, Decimal("0.00")) + _d(getattr(rbi, "kit_valor_mensal", None) or getattr(rbi, "valor_mensal", 0))

        totais_venda = Decimal("0.00")
        totais_instalacao = Decimal("0.00")
        totais_comodato_mensal = Decimal("0.00")
        itens_out: List[Dict[str, Any]] = []

        for kit in kits:
            is_comodato_kit = kit.tipo_contrato in ("COMODATO", "LOCACAO")
            if is_comodato_kit:
                kit_total = rental_by_kit.get(kit.id, Decimal("0.00"))
                totais_comodato_mensal += kit_total
            elif kit.tipo_contrato == "INSTALACAO":
                kit_total = venda_by_kit.get(kit.id) or rental_by_kit.get(kit.id) or Decimal("0.00")
                totais_instalacao += kit_total
            else:
                kit_total = venda_by_kit.get(kit.id, Decimal("0.00"))
                totais_venda += kit_total

            k_items = (
                db.query(OpportunityKitItem)
                .filter(OpportunityKitItem.opportunity_kit_id == kit.id)
                .order_by(OpportunityKitItem.ordem_exibicao.asc())
                .all()
            )
            weighted_items: List[Tuple[Any, Product, Decimal]] = []
            for ki in k_items:
                if not ki.product_id:
                    continue
                prod = db.query(Product).filter(Product.id == ki.product_id).first()
                if not prod or not prod.codigo_service:
                    continue
                stock_novos = (
                    db.query(ProductInsideStock)
                    .filter(
                        ProductInsideStock.product_id == prod.id,
                        ProductInsideStock.tipo_estoque == "NOVOS",
                    )
                    .first()
                )
                base_cost = _d(
                    (stock_novos.custo if stock_novos and _d(stock_novos.custo) > 0 else None)
                    or (prod.inside_cached_preco if _d(prod.inside_cached_preco) > 0 else None)
                    or (prod.ultimo_preco_compra if _d(prod.ultimo_preco_compra) > 0 else None)
                    or (stock_novos.preco if stock_novos and _d(stock_novos.preco) > 0 else None)
                    or 0
                )

                class _ItemProxy:
                    def __init__(self, cod_erp: int, quantidade: Decimal):
                        self.cod_erp = cod_erp
                        self.quantidade = float(quantidade)

                weighted_items.append((_ItemProxy(int(prod.codigo_service), _d(ki.quantidade_no_kit)), prod, base_cost))

            if weighted_items:
                itens_out.extend(
                    WarsLabIntegrationService._distribute_unit_prices(weighted_items, kit_total, is_comodato_kit)
                )

        body: Dict[str, Any] = {
            "id_externo": link.id_externo,
            "oportunidade_id": link.oportunidade_codigo,
            "status": status_value or "precificado",
            "tipo": link.tipo or "venda",
            "itens": itens_out,
            "totais": {
                "venda": float(_round2(totais_venda)),
                "comodato_mensal": float(_round2(totais_comodato_mensal)),
                "instalacao": float(_round2(totais_instalacao)),
            },
        }
        if observacao:
            body["observacao"] = observacao.strip()[:500]
        return body

    @staticmethod
    def send_return_to_wars_lab(
        db: Session,
        tenant_id: str,
        company_id: UUID,
        sales_budget_id: UUID,
        status_value: str = "precificado",
        observacao: Optional[str] = None,
    ) -> Dict[str, Any]:
        cfg = WarsLabIntegrationService.get_or_create_config(db, tenant_id, company_id)
        if not cfg.outbound_return_url:
            raise HTTPException(status_code=400, detail="URL de retorno do Wars Lab não configurada.")
        out_key = _decrypt_secret(cfg.outbound_key_enc)
        out_token = _decrypt_secret(cfg.outbound_token_enc)
        if not out_key or not out_token:
            raise HTTPException(status_code=400, detail="Credenciais de retorno (wlk_/wlt_) do Wars Lab não configuradas.")

        link = (
            db.query(WarsLabOpportunity)
            .filter(
                WarsLabOpportunity.company_id == company_id,
                WarsLabOpportunity.sales_budget_id == sales_budget_id,
            )
            .first()
        )
        if not link:
            raise HTTPException(status_code=404, detail="Esta Venda Express não possui vínculo com o Wars Lab Projetos.")

        payload = WarsLabIntegrationService.build_return_payload_from_budget(
            db, link, status_value=status_value, observacao=observacao
        )

        t0 = time.monotonic()
        url = cfg.outbound_return_url.strip()
        headers = {
            "Content-Type": "application/json",
            "X-API-KEY": out_key,
            "Authorization": f"Bearer {out_token}",
        }

        try:
            with httpx.Client(timeout=20.0, verify=True) as client:
                resp = client.post(url, json=payload, headers=headers)
            latency_ms = int((time.monotonic() - t0) * 1000)
            try:
                resp_json = resp.json()
            except Exception:
                resp_json = {"raw": resp.text[:1000]}

            WarsLabIntegrationService.log_event(
                db=db,
                tenant_id=tenant_id,
                company_id=company_id,
                direction="OUTBOUND",
                endpoint=url,
                status_code=resp.status_code,
                request_payload=payload,
                response_payload=resp_json,
                latency_ms=latency_ms,
                id_externo=link.id_externo,
                sales_budget_id=sales_budget_id,
                error_message=None if resp.status_code < 400 else str(resp_json),
            )

            if resp.status_code >= 400:
                err_msg = (
                    (resp_json.get("error") or {}).get("message")
                    if isinstance(resp_json, dict)
                    else None
                ) or f"Erro HTTP {resp.status_code} ao enviar retorno ao Wars Lab."
                raise HTTPException(status_code=resp.status_code if resp.status_code in (400, 401, 404, 429) else 502, detail=err_msg)

            link.wars_lab_status = status_value or "precificado"
            link.last_returned_at = datetime.now(timezone.utc)
            db.commit()
            return resp_json

        except HTTPException:
            raise
        except Exception as exc:
            latency_ms = int((time.monotonic() - t0) * 1000)
            err_msg = f"Falha de conexão com o Wars Lab: {str(exc)}"
            WarsLabIntegrationService.log_event(
                db=db,
                tenant_id=tenant_id,
                company_id=company_id,
                direction="OUTBOUND",
                endpoint=url,
                status_code=502,
                request_payload=payload,
                response_payload=None,
                latency_ms=latency_ms,
                id_externo=link.id_externo,
                sales_budget_id=sales_budget_id,
                error_message=err_msg,
            )
            raise HTTPException(status_code=502, detail=err_msg)

    @staticmethod
    def test_connection(
        db: Session,
        tenant_id: str,
        company_id: UUID,
        outbound_url_override: Optional[str] = None,
        outbound_key_override: Optional[str] = None,
        outbound_token_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        cfg = WarsLabIntegrationService.get_or_create_config(db, tenant_id, company_id)

        has_inbound = bool(cfg.inbound_key_hash and cfg.inbound_token_hash)
        inbound_ok = bool(cfg.is_active and has_inbound)
        inbound_msg = (
            "Credenciais de entrada ativas e prontas para receber requisições do Wars Lab."
            if inbound_ok
            else (
                "Integração marcada como inativa."
                if has_inbound and not cfg.is_active
                else "Credenciais de entrada ainda não geradas (clique em Gerar Credenciais)."
            )
        )

        url = (outbound_url_override or cfg.outbound_return_url or "").strip()
        out_key = (outbound_key_override or "").strip() or _decrypt_secret(cfg.outbound_key_enc)
        out_token = (outbound_token_override or "").strip() or _decrypt_secret(cfg.outbound_token_enc)

        outbound_result: Dict[str, Any] = {
            "ok": False,
            "url": url or None,
            "status_code": None,
            "latency_ms": None,
            "mensagem": "URL de retorno do Wars Lab não informada.",
            "detalhe": None,
        }

        if url:
            if not out_key or not out_token:
                outbound_result["mensagem"] = "Credenciais de retorno (X-API-KEY wlk_ / Bearer Token wlt_) não configuradas."
            else:
                t0 = time.monotonic()
                headers = {
                    "Content-Type": "application/json",
                    "X-API-KEY": out_key,
                    "Authorization": f"Bearer {out_token}",
                }
                ping_payload = {"ping": True, "origem": "cerberus", "teste_conexao": True}
                try:
                    with httpx.Client(timeout=8.0, verify=False) as client:
                        resp = client.post(url, json=ping_payload, headers=headers)
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    raw_txt = resp.text[:400] if resp.text else ""
                    outbound_result["status_code"] = resp.status_code
                    outbound_result["latency_ms"] = latency_ms
                    outbound_result["detalhe"] = raw_txt

                    if resp.status_code in (401, 403):
                        outbound_result["ok"] = False
                        outbound_result["mensagem"] = (
                            f"Servidor acessível ({latency_ms}ms), mas credenciais recusadas (HTTP {resp.status_code}). Verifique X-API-KEY e Bearer Token."
                        )
                    elif resp.status_code == 404:
                        outbound_result["ok"] = False
                        outbound_result["mensagem"] = (
                            f"Servidor acessível ({latency_ms}ms), porém rota não encontrada (HTTP 404). Confira a URL de Retorno."
                        )
                    elif resp.status_code < 500:
                        outbound_result["ok"] = True
                        outbound_result["mensagem"] = (
                            f"Conexão e autenticação estabelecidas com o Wars Lab (HTTP {resp.status_code} em {latency_ms}ms)."
                        )
                    else:
                        outbound_result["ok"] = False
                        outbound_result["mensagem"] = f"Wars Lab respondeu com erro interno (HTTP {resp.status_code} em {latency_ms}ms)."

                    WarsLabIntegrationService.log_event(
                        db=db,
                        tenant_id=tenant_id,
                        company_id=company_id,
                        direction="OUTBOUND",
                        endpoint=f"[TESTE] {url}",
                        status_code=resp.status_code,
                        request_payload=ping_payload,
                        response_payload={"raw": raw_txt},
                        latency_ms=latency_ms,
                        error_message=None if outbound_result["ok"] else outbound_result["mensagem"],
                    )
                except Exception as exc:
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    err_txt = str(exc)
                    outbound_result["ok"] = False
                    outbound_result["status_code"] = 502
                    outbound_result["latency_ms"] = latency_ms
                    outbound_result["detalhe"] = err_txt
                    outbound_result["mensagem"] = f"Falha de rede ao conectar em {url}: {err_txt}"
                    WarsLabIntegrationService.log_event(
                        db=db,
                        tenant_id=tenant_id,
                        company_id=company_id,
                        direction="OUTBOUND",
                        endpoint=f"[TESTE] {url}",
                        status_code=502,
                        request_payload=ping_payload,
                        response_payload=None,
                        latency_ms=latency_ms,
                        error_message=outbound_result["mensagem"],
                    )

        return {
            "inbound": {
                "ok": inbound_ok,
                "is_active": bool(cfg.is_active),
                "has_credentials": has_inbound,
                "header_name": cfg.inbound_header_name or "X-API-KEY",
                "mensagem": inbound_msg,
            },
            "outbound": outbound_result,
        }
