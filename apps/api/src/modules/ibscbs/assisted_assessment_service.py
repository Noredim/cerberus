from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, Any, List
from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.modules.ibscbs.models import IbsCbsAssistedAssessment

TOLERANCIA = Decimal("0.02")


def reconcile_assisted_assessment(db: Session, tenant_id: str, payload: Dict[str, Any], user_label: str) -> Dict[str, Any]:
    """
    Fase 7 (Seção 9 do MD):
    Concilia separadamente posições e pagamentos de CBS (RFB) e IBS (CGIBS)
    por competência, estabelecimento, chave NF-e, item e evento.
    Proíbe compensação cruzada entre CBS e IBS.
    """
    tributo_esfera = str(payload.get("tributo_esfera") or "CBS").upper()
    if tributo_esfera not in ("CBS", "IBS"):
        raise HTTPException(status_code=400, detail="tributo_esfera deve ser CBS ou IBS (compensação cruzada proibida).")

    if payload.get("compensar_cruzado"):
        raise HTTPException(status_code=400, detail="Compensação cruzada entre CBS e IBS é vedada pela legislação.")

    v_cerb = Decimal(str(payload.get("valor_cerberus") or 0))
    v_ofic = Decimal(str(payload.get("valor_oficial") or 0))
    diff = v_cerb - v_ofic

    if payload.get("motivo_ajuste"):
        status_conc = "AJUSTE_MANUAL"
    elif abs(diff) <= TOLERANCIA:
        status_conc = "CONCILIADO"
    else:
        status_conc = "DIVERGENTE"

    rec = IbsCbsAssistedAssessment(
        tenant_id=tenant_id,
        competencia=str(payload.get("competencia") or "2027-01"),
        estabelecimento_cnpj=str(payload.get("estabelecimento_cnpj") or "00000000000000"),
        tributo_esfera=tributo_esfera,
        chave_nfe=payload.get("chave_nfe"),
        n_item=payload.get("n_item"),
        evento_id=payload.get("evento_id"),
        tipo_registro=str(payload.get("tipo_registro") or "DEBITO").upper(),
        valor_cerberus=v_cerb,
        valor_oficial=v_ofic,
        diferenca=diff,
        status_conciliacao=status_conc,
        origem_oficial=payload.get("origem_oficial") or ("RFB_CBS_API" if tributo_esfera == "CBS" else "CGIBS_IBS_API"),
        data_consulta_oficial=datetime.now(timezone.utc),
        responsavel_ajuste=user_label if payload.get("motivo_ajuste") else None,
        motivo_ajuste=payload.get("motivo_ajuste"),
        referencia_ajuste=payload.get("referencia_ajuste"),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)

    return {
        "id": str(rec.id),
        "tributo_esfera": rec.tributo_esfera,
        "status_conciliacao": rec.status_conciliacao,
        "valor_cerberus": float(rec.valor_cerberus),
        "valor_oficial": float(rec.valor_oficial),
        "diferenca": float(rec.diferenca),
        "origem_oficial": rec.origem_oficial,
    }


def list_assisted_summary(db: Session, tenant_id: str, competencia: str = None) -> Dict[str, Any]:
    q = db.query(IbsCbsAssistedAssessment).filter(IbsCbsAssistedAssessment.tenant_id == tenant_id)
    if competencia:
        q = q.filter(IbsCbsAssistedAssessment.competencia == competencia)
    rows = q.order_by(IbsCbsAssistedAssessment.created_at.desc()).limit(200).all()

    cbs_saldo = Decimal("0.00")
    ibs_saldo = Decimal("0.00")
    for r in rows:
        val = Decimal(str(r.valor_cerberus or 0))
        if r.tributo_esfera == "CBS":
            cbs_saldo += val if r.tipo_registro == "DEBITO" else -val
        elif r.tributo_esfera == "IBS":
            ibs_saldo += val if r.tipo_registro == "DEBITO" else -val

    return {
        "resumo_separado": {
            "cbs_saldo_liquido": float(cbs_saldo),
            "ibs_saldo_liquido": float(ibs_saldo),
            "compensacao_cruzada_permitida": False,
        },
        "items": [
            {
                "id": str(r.id),
                "competencia": r.competencia,
                "estabelecimento_cnpj": r.estabelecimento_cnpj,
                "tributo_esfera": r.tributo_esfera,
                "chave_nfe": r.chave_nfe,
                "n_item": r.n_item,
                "tipo_registro": r.tipo_registro,
                "valor_cerberus": float(r.valor_cerberus),
                "valor_oficial": float(r.valor_oficial),
                "diferenca": float(r.diferenca),
                "status_conciliacao": r.status_conciliacao,
                "origem_oficial": r.origem_oficial,
            }
            for r in rows
        ],
    }
