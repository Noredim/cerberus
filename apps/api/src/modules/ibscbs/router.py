from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.modules.auth.dependencies import get_current_user
from src.modules.users.models import User
from src.modules.suppliers.models import Supplier, SupplierTaxProfile
from src.modules.products.models import Product, ProductFiscalEvidence

from .models import (
    IbsCbsRateCalendar,
    IbsCbsCst,
    IbsCbsClassTrib,
    IbsCbsCredPres,
    IbsCbsSchemaVersion,
    IbsCbsFiscalMatrix,
    IbsCbsXmlConferencia,
    IbsCbsCreditLedger,
    IbsCbsPublicContractEval,
)
from .schemas import (
    RateCalendarCreate,
    RateCalendarOut,
    CstCreate,
    CstOut,
    ClassTribCreate,
    ClassTribOut,
    CredPresCreate,
    CredPresOut,
    SchemaVersionCreate,
    SchemaVersionOut,
    FiscalMatrixCreate,
    FiscalMatrixOut,
    SupplierTaxProfileIn,
    SupplierTaxProfileOut,
    ProductFiscalEvidenceIn,
    ProductFiscalEvidenceOut,
    CalculateItemIn,
    CalculateBatchIn,
    SimulatePricingIn,
    EvaluatePublicGovIn,
    PublicSupplyPaymentIn,
    XmlBuildPreviewIn,
    AdjustmentEventIn,
    AssistedReconcileIn,
)
from .seed import seed_ibscbs_official_tables
from .calculator_service import calculate_single_item, calculate_batch_items
from .conference_service import conferir_documento_fiscal, estimate_purchase_budget_ibscbs
from .pricing_service import simulate_commercial_pricing
from .public_gov_service import evaluate_public_contract, register_public_supply_payment
from .xml_builder_service import build_nfe_ibscbs_preview, register_adjustment_event
from .assisted_assessment_service import reconcile_assisted_assessment, list_assisted_summary

router = APIRouter(prefix="/ibscbs", tags=["IBS / CBS & Reforma Tributária"])


@router.post("/seed")
def run_seed(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    inserted = seed_ibscbs_official_tables(db, str(current_user.tenant_id))
    return {"status": "ok", "inserted": inserted}


# ── 1. Calendário de Alíquotas ──
@router.get("/calendar", response_model=List[RateCalendarOut])
def list_calendar(
    ano: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(IbsCbsRateCalendar).filter(IbsCbsRateCalendar.tenant_id == str(current_user.tenant_id))
    if ano is not None:
        q = q.filter(IbsCbsRateCalendar.ano == ano)
    return q.order_by(IbsCbsRateCalendar.ano.asc(), IbsCbsRateCalendar.esfera_ou_tributo.asc()).all()


@router.post("/calendar", response_model=RateCalendarOut)
def create_calendar_entry(
    payload: RateCalendarCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    obj = IbsCbsRateCalendar(tenant_id=str(current_user.tenant_id), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.put("/calendar/{item_id}", response_model=RateCalendarOut)
def update_calendar_entry(
    item_id: UUID,
    payload: RateCalendarCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    obj = db.query(IbsCbsRateCalendar).filter(
        IbsCbsRateCalendar.id == item_id,
        IbsCbsRateCalendar.tenant_id == str(current_user.tenant_id),
    ).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Registro de calendário não encontrado.")
    for k, v in payload.model_dump().items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/calendar/{item_id}")
def delete_calendar_entry(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    obj = db.query(IbsCbsRateCalendar).filter(
        IbsCbsRateCalendar.id == item_id,
        IbsCbsRateCalendar.tenant_id == str(current_user.tenant_id),
    ).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Registro não encontrado.")
    db.delete(obj)
    db.commit()
    return {"ok": True}


# ── 2. CST / cClassTrib / cCredPres / Schemas ──
@router.get("/cst", response_model=List[CstOut])
def list_cst(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return (
        db.query(IbsCbsCst)
        .filter(IbsCbsCst.tenant_id == str(current_user.tenant_id))
        .order_by(IbsCbsCst.codigo.asc())
        .all()
    )


@router.post("/cst", response_model=CstOut)
def create_cst(payload: CstCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    obj = IbsCbsCst(tenant_id=str(current_user.tenant_id), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/cclasstrib", response_model=List[ClassTribOut])
def list_cclasstrib(
    cst_codigo: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(IbsCbsClassTrib).filter(IbsCbsClassTrib.tenant_id == str(current_user.tenant_id))
    if cst_codigo:
        q = q.filter(IbsCbsClassTrib.cst_codigo == cst_codigo)
    return q.order_by(IbsCbsClassTrib.codigo.asc()).all()


@router.post("/cclasstrib", response_model=ClassTribOut)
def create_cclasstrib(
    payload: ClassTribCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    obj = IbsCbsClassTrib(tenant_id=str(current_user.tenant_id), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/cred-pres", response_model=List[CredPresOut])
def list_cred_pres(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return (
        db.query(IbsCbsCredPres)
        .filter(IbsCbsCredPres.tenant_id == str(current_user.tenant_id))
        .order_by(IbsCbsCredPres.codigo.asc())
        .all()
    )


@router.post("/cred-pres", response_model=CredPresOut)
def create_cred_pres(
    payload: CredPresCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    obj = IbsCbsCredPres(tenant_id=str(current_user.tenant_id), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/schemas", response_model=List[SchemaVersionOut])
def list_schemas(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return (
        db.query(IbsCbsSchemaVersion)
        .filter(IbsCbsSchemaVersion.tenant_id == str(current_user.tenant_id))
        .order_by(IbsCbsSchemaVersion.created_at.desc())
        .all()
    )


@router.post("/schemas", response_model=SchemaVersionOut)
def create_schema(
    payload: SchemaVersionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    obj = IbsCbsSchemaVersion(tenant_id=str(current_user.tenant_id), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


# ── 3. Matriz Fiscal IBS/CBS ──
@router.get("/matrix", response_model=List[FiscalMatrixOut])
def list_matrix(
    ncm: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(IbsCbsFiscalMatrix).filter(IbsCbsFiscalMatrix.tenant_id == str(current_user.tenant_id))
    if ncm:
        q = q.filter(IbsCbsFiscalMatrix.ncm_padrao.ilike(f"%{ncm.strip()}%"))
    return q.order_by(IbsCbsFiscalMatrix.prioridade.asc(), IbsCbsFiscalMatrix.nome_regra.asc()).all()


@router.post("/matrix", response_model=FiscalMatrixOut)
def create_matrix_rule(
    payload: FiscalMatrixCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    obj = IbsCbsFiscalMatrix(tenant_id=str(current_user.tenant_id), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.put("/matrix/{rule_id}", response_model=FiscalMatrixOut)
def update_matrix_rule(
    rule_id: UUID,
    payload: FiscalMatrixCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    obj = db.query(IbsCbsFiscalMatrix).filter(
        IbsCbsFiscalMatrix.id == rule_id,
        IbsCbsFiscalMatrix.tenant_id == str(current_user.tenant_id),
    ).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Regra da matriz fiscal não encontrada.")
    for k, v in payload.model_dump().items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/matrix/{rule_id}")
def delete_matrix_rule(
    rule_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    obj = db.query(IbsCbsFiscalMatrix).filter(
        IbsCbsFiscalMatrix.id == rule_id,
        IbsCbsFiscalMatrix.tenant_id == str(current_user.tenant_id),
    ).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Regra não encontrada.")
    db.delete(obj)
    db.commit()
    return {"ok": True}


# ── 4. Histórico de Perfil Fiscal do Fornecedor ──
@router.get("/suppliers/{supplier_id}/tax-profiles", response_model=List[SupplierTaxProfileOut])
def list_supplier_tax_profiles(
    supplier_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(SupplierTaxProfile)
        .filter(
            SupplierTaxProfile.supplier_id == supplier_id,
            SupplierTaxProfile.tenant_id == str(current_user.tenant_id),
        )
        .order_by(SupplierTaxProfile.vigencia_inicio.desc())
        .all()
    )


@router.post("/suppliers/{supplier_id}/tax-profiles", response_model=SupplierTaxProfileOut)
def create_supplier_tax_profile(
    supplier_id: str,
    payload: SupplierTaxProfileIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sup = db.query(Supplier).filter(
        Supplier.id == supplier_id,
        Supplier.tenant_id == str(current_user.tenant_id),
    ).first()
    if not sup:
        raise HTTPException(status_code=404, detail="Fornecedor não encontrado.")

    now = datetime.now(timezone.utc)
    prof = SupplierTaxProfile(
        tenant_id=str(current_user.tenant_id),
        supplier_id=supplier_id,
        data_consulta=now,
        **payload.model_dump(),
    )
    db.add(prof)

    # Espelha o perfil vigente no registro principal do fornecedor quando vigencia_fim is None
    if payload.vigencia_fim is None:
        sup.crt = payload.crt
        sup.contribuinte_ibscbs = payload.contribuinte_ibscbs
        sup.forma_apuracao_ibscbs = payload.forma_apuracao_ibscbs
        sup.status_comprovacao_ibscbs = payload.status_comprovacao
        sup.semestre_opcao_regular = payload.semestre_opcao_regular
        sup.fonte_confirmacao_ibscbs = payload.fonte_confirmacao
        sup.data_consulta_ibscbs = now

    db.commit()
    db.refresh(prof)
    return prof


# ── 5. Evidências de Classificação Fiscal do Produto ──
@router.get("/products/{product_id}/evidences", response_model=List[ProductFiscalEvidenceOut])
def list_product_evidences(
    product_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(ProductFiscalEvidence)
        .filter(
            ProductFiscalEvidence.product_id == product_id,
            ProductFiscalEvidence.tenant_id == str(current_user.tenant_id),
        )
        .order_by(ProductFiscalEvidence.created_at.desc())
        .all()
    )


@router.post("/products/{product_id}/evidences", response_model=ProductFiscalEvidenceOut)
def create_product_evidence(
    product_id: UUID,
    payload: ProductFiscalEvidenceIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    prod = db.query(Product).filter(
        Product.id == product_id,
        Product.tenant_id == str(current_user.tenant_id),
    ).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")

    now = datetime.now(timezone.utc)
    ev = ProductFiscalEvidence(
        tenant_id=str(current_user.tenant_id),
        product_id=product_id,
        data_validacao=now,
        responsavel_validacao=payload.responsavel_validacao or getattr(current_user, "name", None) or getattr(current_user, "email", None),
        **payload.model_dump(exclude={"responsavel_validacao"}),
    )
    db.add(ev)
    if payload.status == "VALIDADO":
        if payload.ncm_codigo:
            prod.ncm_codigo = payload.ncm_codigo
        if payload.nbs_codigo:
            prod.nbs_codigo = payload.nbs_codigo
    db.commit()
    db.refresh(ev)
    return ev


# ── 6. Motor de Cálculo por Item e Lote (Fase 2) ──
@router.post("/calculate-item")
def api_calculate_item(
    payload: CalculateItemIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    res = calculate_single_item(db, str(current_user.tenant_id), payload.model_dump())
    try:
        from decimal import Decimal
        from src.modules.ibscbs.rtc_client import compare_item_with_rtc
        res["rtc_auditoria"] = compare_item_with_rtc(
            base_calculo=Decimal(str(res["base_calculo"])),
            ano=int(res["ano"]),
            cclasstrib_codigo=res["enquadramento"].get("cclasstrib_codigo"),
            ncm_codigo=payload.ncm_codigo,
            cerberus_cbs=Decimal(str(res["valores"]["cbs"])),
            cerberus_ibs=Decimal(str(res["valores"]["ibs_total"])),
        )
    except Exception:
        res["rtc_auditoria"] = None
    return res


@router.get("/rtc/status")
def api_rtc_status(current_user: User = Depends(get_current_user)):
    from src.modules.ibscbs.rtc_client import get_rtc_status
    return get_rtc_status()


@router.post("/rtc/sync-dados-abertos")
def api_rtc_sync_dados_abertos(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from src.modules.ibscbs.rtc_client import sync_dados_abertos_to_cerberus
    return sync_dados_abertos_to_cerberus(db, str(current_user.tenant_id))


@router.get("/rtc/lookup-code")
def api_rtc_lookup_code(
    ncm: Optional[str] = Query(None),
    nbs: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
):
    from src.modules.ibscbs.rtc_client import lookup_ncm_nbs_oficial
    return lookup_ncm_nbs_oficial(ncm_codigo=ncm, nbs_codigo=nbs)


@router.post("/calculate-batch")
def api_calculate_batch(
    payload: CalculateBatchIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return calculate_batch_items(db, str(current_user.tenant_id), payload.model_dump())


# ── 7. Conferência XML NF-e, Máquina de Créditos e Cotações de Compra (Fase 3) ──
@router.post("/conferencia/nfe/{fiscal_document_id}")
def api_conferir_nfe(
    fiscal_document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return conferir_documento_fiscal(db, str(current_user.tenant_id), fiscal_document_id)


@router.get("/conferencia/nfe/{fiscal_document_id}")
def api_get_conferencia_nfe(
    fiscal_document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(IbsCbsXmlConferencia)
        .filter(
            IbsCbsXmlConferencia.fiscal_document_id == fiscal_document_id,
            IbsCbsXmlConferencia.tenant_id == str(current_user.tenant_id),
        )
        .order_by(IbsCbsXmlConferencia.n_item.asc())
        .all()
    )
    return rows


@router.get("/credits")
def api_list_credits(
    origem_id: Optional[str] = Query(None),
    estado: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(IbsCbsCreditLedger).filter(IbsCbsCreditLedger.tenant_id == str(current_user.tenant_id))
    if origem_id:
        q = q.filter(IbsCbsCreditLedger.origem_id == origem_id)
    if estado:
        q = q.filter(IbsCbsCreditLedger.estado == estado)
    return q.order_by(IbsCbsCreditLedger.created_at.desc()).limit(200).all()


@router.patch("/credits/{credit_id}/status")
def api_update_credit_status(
    credit_id: UUID,
    estado: str = Query(...),
    valor_apropriado: Optional[float] = Query(None),
    extincao_debito_comprovada: Optional[bool] = Query(None),
    observacoes: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    valid_states = {"ESTIMADO", "NAO_ELEGIVEL", "PENDENTE", "APROPRIADO", "AJUSTADO_ESTORNADO"}
    if estado not in valid_states:
        raise HTTPException(status_code=400, detail=f"Estado inválido. Use: {', '.join(sorted(valid_states))}")
    cred = db.query(IbsCbsCreditLedger).filter(
        IbsCbsCreditLedger.id == credit_id,
        IbsCbsCreditLedger.tenant_id == str(current_user.tenant_id),
    ).first()
    if not cred:
        raise HTTPException(status_code=404, detail="Lançamento de crédito não encontrado.")
    cred.estado = estado
    if valor_apropriado is not None:
        cred.valor_apropriado = valor_apropriado
    if extincao_debito_comprovada is not None:
        cred.extincao_debito_comprovada = extincao_debito_comprovada
    if observacoes is not None:
        cred.observacoes = observacoes
    cred.responsavel = getattr(current_user, "name", None) or getattr(current_user, "email", None)
    db.commit()
    db.refresh(cred)
    return cred


@router.post("/purchase-budgets/{budget_id}/estimate")
def api_estimate_purchase_budget(
    budget_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return estimate_purchase_budget_ibscbs(db, str(current_user.tenant_id), budget_id)


# ── 8. Precificação Comercial e Reequilíbrio Contratual (Fase 4) ──
@router.post("/simulate-pricing")
def api_simulate_pricing(
    payload: SimulatePricingIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return simulate_commercial_pricing(db, str(current_user.tenant_id), payload.model_dump())


# ── 9. Vendas para Órgãos Públicos e tpOperGov (Fase 5) ──
@router.post("/public-gov/evaluate")
def api_evaluate_public_gov(
    payload: EvaluatePublicGovIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return evaluate_public_contract(
        db,
        str(current_user.tenant_id),
        payload.model_dump(exclude={"persist"}),
        persist=payload.persist,
    )


@router.get("/public-gov/evaluations")
def api_list_public_gov_evaluations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(IbsCbsPublicContractEval)
        .filter(IbsCbsPublicContractEval.tenant_id == str(current_user.tenant_id))
        .order_by(IbsCbsPublicContractEval.created_at.desc())
        .limit(50)
        .all()
    )


@router.post("/public-gov/{eval_id}/events")
def api_register_public_gov_event(
    eval_id: UUID,
    payload: PublicSupplyPaymentIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return register_public_supply_payment(db, str(current_user.tenant_id), eval_id, payload.model_dump())


# ── 10. Faturamento XML NT 2025.002 v1.61 & Eventos (Fase 6) ──
@router.post("/xml/build-preview")
def api_xml_build_preview(
    payload: XmlBuildPreviewIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return build_nfe_ibscbs_preview(db, str(current_user.tenant_id), payload.model_dump())


@router.post("/events/adjustment")
def api_register_adjustment_event(
    payload: AdjustmentEventIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return register_adjustment_event(db, str(current_user.tenant_id), payload.model_dump())


# ── 11. Apuração Assistida RFB (CBS) e CGIBS (IBS) (Fase 7) ──
@router.post("/assisted/reconcile")
def api_reconcile_assisted(
    payload: AssistedReconcileIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user_label = getattr(current_user, "name", None) or getattr(current_user, "email", None) or "Usuário"
    return reconcile_assisted_assessment(db, str(current_user.tenant_id), payload.model_dump(), user_label)


@router.get("/assisted")
def api_list_assisted(
    competencia: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_assisted_summary(db, str(current_user.tenant_id), competencia=competencia)
