from datetime import date, datetime, timedelta, timezone
import logging
import re
from typing import Any, Dict, List, Optional
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.modules.companies.providers.cnpj_provider import ReceitaWsProvider
from src.modules.customers.models import Customer
from src.modules.suppliers.models import Supplier, SupplierTaxProfile


def _only_digits(val: Optional[str]) -> str:
    return re.sub(r"\D", "", val or "")


def _parse_br_date(val: Any) -> Optional[date]:
    if not val or not isinstance(val, str):
        return None
    s = val.strip()
    if not s:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    return None


def _parse_iso_datetime(val: Any) -> Optional[datetime]:
    if not val or not isinstance(val, str):
        return None
    s = val.strip().replace("Z", "+00:00")
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def _infer_esfera_from_efr(efr: str) -> str:
    upper = efr.upper()
    if "UNIAO" in upper or "UNIÃO" in upper or "FEDERAL" in upper:
        return "FEDERAL"
    if "ESTADO" in upper or "DISTRITO" in upper or "ESTADUAL" in upper:
        return "ESTADUAL"
    if "MUNICIP" in upper or "PREFEIT" in upper:
        return "MUNICIPAL"
    return "PUBLICO"


def _extract_rfb_fields(raw_data: Dict[str, Any]) -> Dict[str, Any]:
    simples = raw_data.get("simples") if isinstance(raw_data.get("simples"), dict) else {}
    simei = raw_data.get("simei") if isinstance(raw_data.get("simei"), dict) else {}
    efr_raw = (raw_data.get("efr") or "").strip() or None
    situacao = (raw_data.get("situacao") or raw_data.get("situacaoCadastral") or "").strip() or None

    return {
        "simples_optante": bool(simples.get("optante", False)) if simples else None,
        "simples_data_opcao": _parse_br_date(simples.get("data_opcao")),
        "simples_data_exclusao": _parse_br_date(simples.get("data_exclusao")),
        "simei_optante": bool(simei.get("optante", False)) if simei else None,
        "simei_data_opcao": _parse_br_date(simei.get("data_opcao")),
        "simei_data_exclusao": _parse_br_date(simei.get("data_exclusao")),
        "situacao_cadastral": situacao[:50] if situacao else None,
        "data_situacao": _parse_br_date(raw_data.get("data_situacao") or raw_data.get("dataSituacao")),
        "motivo_situacao": (raw_data.get("motivo_situacao") or raw_data.get("motivoSituacao") or "").strip()[:255] or None,
        "situacao_especial": (raw_data.get("situacao_especial") or raw_data.get("situacaoEspecial") or "").strip()[:120] or None,
        "data_situacao_especial": _parse_br_date(raw_data.get("data_situacao_especial") or raw_data.get("dataSituacaoEspecial")),
        "efr": efr_raw[:255] if efr_raw else None,
        "rfb_ultima_atualizacao": _parse_iso_datetime(
            raw_data.get("ultima_atualizacao") or raw_data.get("ultimaAtualizacao")
        ) or datetime.now(timezone.utc),
        "rfb_raw_json": raw_data,
    }


def apply_receitaws_to_supplier(
    db: Session,
    supplier: Supplier,
    raw_data: Dict[str, Any],
    commit: bool = False,
) -> Supplier:
    """Persist all ReceitaWS fields on Supplier and upsert its SupplierTaxProfile."""
    if not raw_data or not isinstance(raw_data, dict):
        return supplier

    fields = _extract_rfb_fields(raw_data)
    for k, v in fields.items():
        setattr(supplier, k, v)

    is_simples = bool(fields["simples_optante"]) or bool(fields["simei_optante"])
    crt_val = "1" if is_simples else "3"
    regime_val = "SIMPLES_NACIONAL" if is_simples else "REGULAR"
    now_utc = datetime.now(timezone.utc)

    supplier.crt = crt_val
    supplier.forma_apuracao_ibscbs = regime_val
    supplier.status_comprovacao_ibscbs = "COMPROVADO"
    supplier.fonte_confirmacao_ibscbs = "RECEITAWS"
    supplier.data_consulta_ibscbs = now_utc
    supplier.ultima_atualizacao = now_utc

    vigencia_inicio = fields["simples_data_opcao"] or date.today()
    existing_profile = (
        db.query(SupplierTaxProfile)
        .filter(
            SupplierTaxProfile.supplier_id == supplier.id,
            SupplierTaxProfile.fonte_confirmacao == "RECEITAWS",
            SupplierTaxProfile.vigencia_fim.is_(None),
        )
        .order_by(SupplierTaxProfile.vigencia_inicio.desc())
        .first()
    )

    if existing_profile:
        existing_profile.crt = crt_val
        existing_profile.regime_geral = regime_val
        existing_profile.forma_apuracao_ibscbs = regime_val
        existing_profile.status_comprovacao = "COMPROVADO"
        existing_profile.data_consulta = now_utc
        if fields["simples_data_opcao"]:
            existing_profile.vigencia_inicio = fields["simples_data_opcao"]
    else:
        db.add(
            SupplierTaxProfile(
                tenant_id=supplier.tenant_id,
                supplier_id=supplier.id,
                vigencia_inicio=vigencia_inicio,
                crt=crt_val,
                regime_geral=regime_val,
                contribuinte_ibscbs=True,
                forma_apuracao_ibscbs=regime_val,
                status_comprovacao="COMPROVADO",
                fonte_confirmacao="RECEITAWS",
                data_consulta=now_utc,
                observacoes="Enriquecido automaticamente via ReceitaWS.",
            )
        )

    if commit:
        db.commit()
        db.refresh(supplier)
    return supplier


def apply_receitaws_to_customer(
    db: Session,
    customer: Customer,
    raw_data: Dict[str, Any],
    commit: bool = False,
) -> Customer:
    """Persist all ReceitaWS fields on Customer and flag public entities (EFR / Art. 144 II)."""
    if not raw_data or not isinstance(raw_data, dict):
        return customer

    fields = _extract_rfb_fields(raw_data)
    for k, v in fields.items():
        setattr(customer, k, v)

    if fields["efr"]:
        customer.tipo = "PUBLICO"
        if not customer.esfera_ente_publico:
            customer.esfera_ente_publico = _infer_esfera_from_efr(fields["efr"])
        customer.elegivel_art_144_ii = True

    if commit:
        db.commit()
        db.refresh(customer)
    return customer


async def enrich_suppliers_batch(
    db: Session,
    tenant_id: str,
    company_id: Optional[str] = None,
    limit: int = 3,
) -> Dict[str, Any]:
    """Enrich suppliers missing ReceitaWS data (respecting 3 req/min free rate limit)."""
    safe_limit = max(1, min(limit, 20))
    base_q = db.query(Supplier).filter(
        Supplier.tenant_id == tenant_id,
        Supplier.active.is_(True),
        Supplier.cnpj.isnot(None),
        Supplier.rfb_ultima_atualizacao.is_(None),
    )
    if company_id:
        base_q = base_q.filter(Supplier.company_id == company_id)

    candidates = base_q.order_by(Supplier.created_at.desc()).all()
    valid_candidates = [s for s in candidates if len(_only_digits(s.cnpj)) == 14]
    total_pending = len(valid_candidates)

    provider = ReceitaWsProvider()
    updated = 0
    errors: List[Dict[str, str]] = []
    rate_limited = False

    for sup in valid_candidates[:safe_limit]:
        cnpj_digits = _only_digits(sup.cnpj)
        try:
            raw = await provider.consultar(cnpj_digits)
            apply_receitaws_to_supplier(db, sup, raw, commit=True)
            updated += 1
        except HTTPException as exc:
            db.rollback()
            if exc.status_code == 429:
                rate_limited = True
                errors.append({"cnpj": cnpj_digits, "error": str(exc.detail)})
                break
            errors.append({"cnpj": cnpj_digits, "error": str(exc.detail)})
        except Exception as exc:
            db.rollback()
            errors.append({"cnpj": cnpj_digits, "error": str(exc)})

    remaining = max(0, total_pending - updated)
    return {
        "updated": updated,
        "remaining": remaining,
        "rate_limited": rate_limited,
        "errors": errors,
    }


logger = logging.getLogger(__name__)


def is_supplier_rfb_stale(supplier: Optional[Supplier], max_age_days: int = 30) -> bool:
    if not supplier:
        return False
    last = supplier.ultima_atualizacao
    if not last:
        return True
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - last) > timedelta(days=max_age_days)


async def ensure_supplier_rfb_fresh(
    db: Session,
    supplier: Optional[Supplier],
    max_age_days: int = 30,
) -> bool:
    """Re-query ReceitaWS if supplier.ultima_atualizacao is missing or older than max_age_days."""
    if not supplier or not is_supplier_rfb_stale(supplier, max_age_days=max_age_days):
        return False
    cnpj_digits = _only_digits(supplier.cnpj)
    if len(cnpj_digits) != 14:
        return False
    try:
        raw = await ReceitaWsProvider().consultar(cnpj_digits)
        apply_receitaws_to_supplier(db, supplier, raw, commit=True)
        return True
    except Exception as exc:
        db.rollback()
        logger.warning("Reconsulta automática RFB ignorada para CNPJ %s: %s", cnpj_digits, exc)
        return False


async def ensure_supplier_rfb_fresh_by_id(
    db: Session,
    tenant_id: str,
    supplier_id: Any,
    max_age_days: int = 30,
) -> bool:
    if not supplier_id:
        return False
    sup = (
        db.query(Supplier)
        .filter(Supplier.tenant_id == tenant_id, Supplier.id == str(supplier_id))
        .first()
    )
    return await ensure_supplier_rfb_fresh(db, sup, max_age_days=max_age_days)


async def ensure_supplier_rfb_fresh_by_cnpj(
    db: Session,
    tenant_id: str,
    cnpj: Optional[str],
    company_id: Optional[str] = None,
    max_age_days: int = 30,
) -> bool:
    cnpj_digits = _only_digits(cnpj)
    if len(cnpj_digits) != 14:
        return False
    q = db.query(Supplier).filter(Supplier.tenant_id == tenant_id, Supplier.cnpj == cnpj_digits)
    if company_id:
        q = q.filter(Supplier.company_id == company_id)
    sup = q.first()
    return await ensure_supplier_rfb_fresh(db, sup, max_age_days=max_age_days)


def upsert_supplier_from_xml(
    db: Session,
    tenant_id: str,
    company_id: Optional[Any],
    emit_data: Optional[Dict[str, Any]],
) -> Optional[Supplier]:
    """Create or update a Supplier from NF-e XML <emit> data, skipping own company CNPJs."""
    if not emit_data or not isinstance(emit_data, dict):
        return None

    cnpj_digits = _only_digits(emit_data.get("cnpj"))
    if len(cnpj_digits) != 14:
        return None

    from src.modules.companies.models import Company
    from src.modules.catalog.models import City, State

    # Skip if emitente is one of the tenant's own companies (nota de emissão própria / saída)
    own_cnpjs = [
        _only_digits(c[0])
        for c in db.query(Company.cnpj).filter(Company.tenant_id == tenant_id).all()
        if c[0]
    ]
    if cnpj_digits in own_cnpjs:
        return None

    resolved_company_id = company_id
    if not resolved_company_id:
        comp = db.query(Company).filter(Company.tenant_id == tenant_id).first()
        resolved_company_id = comp.id if comp else None

    q = db.query(Supplier).filter(Supplier.tenant_id == tenant_id, Supplier.cnpj == cnpj_digits)
    if resolved_company_id:
        sup = q.filter(Supplier.company_id == resolved_company_id).first() or q.first()
    else:
        sup = q.first()

    uf_sigla = (emit_data.get("uf") or "").strip().upper() or None
    mun_ibge = _only_digits(emit_data.get("municipio_ibge")) or None

    state_id = None
    if uf_sigla:
        st = db.query(State).filter(State.sigla == uf_sigla).first()
        if st:
            state_id = st.id

    municipality_id = None
    if mun_ibge:
        ct = db.query(City).filter(City.ibge_id == int(mun_ibge)).first() if mun_ibge.isdigit() else None
        if ct:
            municipality_id = ct.id

    crt_xml = (emit_data.get("crt") or "").strip() or None
    razao = (emit_data.get("razao_social") or "").strip().upper() or None
    fantasia = (emit_data.get("nome_fantasia") or "").strip().upper() or None
    ie = (emit_data.get("inscricao_estadual") or "").strip() or None
    logradouro = (emit_data.get("logradouro") or "").strip().upper() or None
    numero = (emit_data.get("numero") or "").strip().upper() or None
    complemento = (emit_data.get("complemento") or "").strip().upper() or None
    bairro = (emit_data.get("bairro") or "").strip().upper() or None
    cep = _only_digits(emit_data.get("cep")) or None
    telefone = _only_digits(emit_data.get("telefone")) or None

    inferred_forma = None
    if crt_xml in ("1", "2"):
        inferred_forma = "SIMPLES_DAS"
    elif crt_xml == "3":
        inferred_forma = "REGULAR"

    if sup:
        if razao:
            sup.razao_social = razao
        if fantasia:
            sup.nome_fantasia = fantasia
        if ie:
            sup.inscricao_estadual = ie
        if crt_xml:
            sup.crt = crt_xml
        if logradouro:
            sup.logradouro = logradouro
        if numero:
            sup.numero = numero
        if complemento:
            sup.complemento = complemento
        if bairro:
            sup.bairro = bairro
        if cep:
            sup.cep = cep
        if mun_ibge:
            sup.municipio_ibge = mun_ibge
        if state_id:
            sup.state_id = state_id
        if municipality_id:
            sup.municipality_id = municipality_id
        if telefone:
            sup.telefone = telefone
        if inferred_forma and (not sup.forma_apuracao_ibscbs or sup.forma_apuracao_ibscbs == "PENDENTE_COMPROVACAO"):
            sup.forma_apuracao_ibscbs = inferred_forma
        db.commit()
        db.refresh(sup)
        return sup

    if not razao:
        razao = f"FORNECEDOR {cnpj_digits}"

    sup = Supplier(
        tenant_id=tenant_id,
        company_id=resolved_company_id,
        cnpj=cnpj_digits,
        razao_social=razao,
        nome_fantasia=fantasia,
        inscricao_estadual=ie,
        crt=crt_xml,
        logradouro=logradouro,
        numero=numero,
        complemento=complemento,
        bairro=bairro,
        cep=cep,
        municipio_ibge=mun_ibge,
        state_id=state_id,
        municipality_id=municipality_id,
        telefone=telefone,
        forma_apuracao_ibscbs=inferred_forma or "PENDENTE_COMPROVACAO",
        active=True,
    )
    db.add(sup)
    db.commit()
    db.refresh(sup)
    return sup


def sync_suppliers_from_nfe_xmls(
    db: Session,
    tenant_id: str,
    company_id: Optional[Any] = None,
) -> Dict[str, Any]:
    """Backfill/update all suppliers using the most recent stored NF-e XML per issuer CNPJ."""
    from src.modules.companies.models import Company
    from src.modules.fiscal.models import FiscalDocument, NfeAnalysis
    from src.modules.fiscal.parser import NFeXmlParser

    own_cnpjs = {
        _only_digits(c[0])
        for c in db.query(Company.cnpj).filter(Company.tenant_id == tenant_id).all()
        if c[0]
    }
    existing_cnpjs = {
        _only_digits(c[0])
        for c in db.query(Supplier.cnpj).filter(Supplier.tenant_id == tenant_id).all()
        if c[0]
    }

    rows = (
        db.query(FiscalDocument.issuer_cnpj, NfeAnalysis.xml_content)
        .join(NfeAnalysis, NfeAnalysis.id == FiscalDocument.nfe_analysis_id)
        .filter(
            FiscalDocument.tenant_id == tenant_id,
            FiscalDocument.issuer_cnpj.isnot(None),
            NfeAnalysis.xml_content.isnot(None),
        )
        .order_by(FiscalDocument.dhEmi.desc().nullslast(), FiscalDocument.created_at.desc())
        .all()
    )

    seen_cnpjs = set()
    created = 0
    updated = 0
    skipped_own = 0
    errors: List[Dict[str, str]] = []

    for issuer_cnpj, xml_content in rows:
        cnpj_digits = _only_digits(issuer_cnpj)
        if len(cnpj_digits) != 14 or cnpj_digits in seen_cnpjs:
            continue
        seen_cnpjs.add(cnpj_digits)

        if cnpj_digits in own_cnpjs:
            skipped_own += 1
            continue

        try:
            parsed = NFeXmlParser.parse_xml(xml_content)
            emit_data = parsed.get("emit_data")
            if not emit_data:
                continue
            was_existing = cnpj_digits in existing_cnpjs
            sup = upsert_supplier_from_xml(db, tenant_id, company_id, emit_data)
            if sup:
                if was_existing:
                    updated += 1
                else:
                    created += 1
                    existing_cnpjs.add(cnpj_digits)
        except Exception as exc:
            db.rollback()
            errors.append({"cnpj": cnpj_digits, "error": str(exc)})

    return {
        "processed_cnpjs": len(seen_cnpjs),
        "created": created,
        "updated": updated,
        "skipped_own": skipped_own,
        "errors": errors,
    }


async def enrich_customers_batch(
    db: Session,
    tenant_id: str,
    company_id: Optional[str] = None,
    limit: int = 3,
) -> Dict[str, Any]:
    """Enrich PJ customers missing ReceitaWS data (respecting 3 req/min free rate limit)."""
    safe_limit = max(1, min(limit, 20))
    base_q = db.query(Customer).filter(
        Customer.tenant_id == tenant_id,
        Customer.active.is_(True),
        Customer.cnpj.isnot(None),
        Customer.rfb_ultima_atualizacao.is_(None),
    )
    if company_id:
        base_q = base_q.filter(Customer.company_id == company_id)

    candidates = base_q.order_by(Customer.created_at.desc()).all()
    valid_candidates = [c for c in candidates if len(_only_digits(c.cnpj)) == 14]
    total_pending = len(valid_candidates)

    provider = ReceitaWsProvider()
    updated = 0
    errors: List[Dict[str, str]] = []
    rate_limited = False

    for cust in valid_candidates[:safe_limit]:
        cnpj_digits = _only_digits(cust.cnpj)
        try:
            raw = await provider.consultar(cnpj_digits)
            apply_receitaws_to_customer(db, cust, raw, commit=True)
            updated += 1
        except HTTPException as exc:
            db.rollback()
            if exc.status_code == 429:
                rate_limited = True
                errors.append({"cnpj": cnpj_digits, "error": str(exc.detail)})
                break
            errors.append({"cnpj": cnpj_digits, "error": str(exc.detail)})
        except Exception as exc:
            db.rollback()
            errors.append({"cnpj": cnpj_digits, "error": str(exc)})

    remaining = max(0, total_pending - updated)
    return {
        "updated": updated,
        "remaining": remaining,
        "rate_limited": rate_limited,
        "errors": errors,
    }



def sync_suppliers_from_nfe_xmls(
    db: Session,
    tenant_id: str,
    company_id: Optional[Any] = None,
) -> Dict[str, Any]:
    """Backfill/update all suppliers using the most recent stored NF-e XML per issuer CNPJ."""
    from src.modules.companies.models import Company
    from src.modules.fiscal.models import FiscalDocument, NfeAnalysis
    from src.modules.fiscal.parser import NFeXmlParser

    own_cnpjs = {
        _only_digits(c[0])
        for c in db.query(Company.cnpj).filter(Company.tenant_id == tenant_id).all()
        if c[0]
    }
    existing_cnpjs = {
        _only_digits(c[0])
        for c in db.query(Supplier.cnpj).filter(Supplier.tenant_id == tenant_id).all()
        if c[0]
    }

    rows = (
        db.query(FiscalDocument.issuer_cnpj, NfeAnalysis.xml_content)
        .join(NfeAnalysis, NfeAnalysis.id == FiscalDocument.nfe_analysis_id)
        .filter(
            FiscalDocument.tenant_id == tenant_id,
            FiscalDocument.issuer_cnpj.isnot(None),
            NfeAnalysis.xml_content.isnot(None),
        )
        .order_by(FiscalDocument.dhEmi.desc().nullslast(), FiscalDocument.created_at.desc())
        .all()
    )

    seen_cnpjs = set()
    created = 0
    updated = 0
    skipped_own = 0
    errors: List[Dict[str, str]] = []

    for issuer_cnpj, xml_content in rows:
        cnpj_digits = _only_digits(issuer_cnpj)
        if len(cnpj_digits) != 14 or cnpj_digits in seen_cnpjs:
            continue
        seen_cnpjs.add(cnpj_digits)

        if cnpj_digits in own_cnpjs:
            skipped_own += 1
            continue

        try:
            parsed = NFeXmlParser.parse_xml(xml_content)
            emit_data = parsed.get("emit_data")
            if not emit_data:
                continue
            was_existing = cnpj_digits in existing_cnpjs
            sup = upsert_supplier_from_xml(db, tenant_id, company_id, emit_data)
            if sup:
                if was_existing:
                    updated += 1
                else:
                    created += 1
                    existing_cnpjs.add(cnpj_digits)
        except Exception as exc:
            db.rollback()
            errors.append({"cnpj": cnpj_digits, "error": str(exc)})

    return {
        "processed_cnpjs": len(seen_cnpjs),
        "created": created,
        "updated": updated,
        "skipped_own": skipped_own,
        "errors": errors,
    }
