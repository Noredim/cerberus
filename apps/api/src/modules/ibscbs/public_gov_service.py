from datetime import date
from decimal import Decimal
from typing import Dict, Any, Optional
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.modules.ibscbs.models import IbsCbsPublicContractEval, IbsCbsPublicSupplyPayment
from src.modules.ibscbs.calculator_service import calculate_single_item


def _cbs_destinacao_perc(ano: int) -> Decimal:
    """Seção 8.2: destinação especial da CBS começa em 2029 (10%, 20%, 30%, 40%, 100%)."""
    if ano <= 2028:
        return Decimal("0")
    if ano == 2029:
        return Decimal("10")
    if ano == 2030:
        return Decimal("20")
    if ano == 2031:
        return Decimal("30")
    if ano == 2032:
        return Decimal("40")
    return Decimal("100")


def evaluate_public_contract(db: Session, tenant_id: str, payload: Dict[str, Any], persist: bool = True) -> Dict[str, Any]:
    """Avalia separadamente elegibilidade ao redutor (arts. 370/472), destinação (arts. 372/473) e calcula gCompraGov."""
    dt = payload.get("data_fato_gerador") or date(2027, 1, 1)
    if isinstance(dt, str):
        dt = date.fromisoformat(dt)
    ano = dt.year

    tp_ente = (payload.get("tp_ente_gov") or "MUNICIPIO").upper()
    is_presencial = bool(payload.get("is_presencial", False))
    is_dispensa = bool(payload.get("is_dispensa_licitacao", False))
    is_intermediario = bool(payload.get("is_venda_intermediario_privado", False))
    regime_emitente = (payload.get("regime_emitente_efetivo") or "REGULAR").upper()

    # Testes legais independentes
    presencial_e_dispensada = is_presencial and is_dispensa
    ente_publico_valido = tp_ente in ("UNIAO", "ESTADO", "DF", "MUNICIPIO", "CONSORCIO")

    # 1. Elegibilidade ao Redutor (arts. 370 e 472)
    if is_intermediario:
        elegivel_redutor = False
        just_red = "Venda para integradora privada (não elegível ao redutor na 1ª operação)."
    elif presencial_e_dispensada:
        elegivel_redutor = False
        just_red = "Aquisição simultaneamente presencial e dispensada de licitação afasta o redutor (art. 472)."
    elif not ente_publico_valido:
        elegivel_redutor = False
        just_red = "Natureza jurídica não enquadrada nos arts. 472/473 (ex.: empresa pública/SEM)."
    elif regime_emitente in ("SIMPLES_DAS", "MEI"):
        elegivel_redutor = False
        just_red = "Emitente no Simples DAS / MEI (exceção do parágrafo único do art. 472)."
    else:
        elegivel_redutor = True
        just_red = "Elegível ao redutor uniforme de 39,7% na CBS e no IBS (art. 472 LC 214/2025 / Resolução SF nº 61/2026)."

    # 2. Elegibilidade à Destinação Especial (arts. 372 e 473) — avaliada em separado
    if is_intermediario or presencial_e_dispensada or not ente_publico_valido or ano <= 2026:
        elegivel_destinacao = False
        just_dest = "Sem destinação especial (2026, exceção legal ou ente não elegível)."
    else:
        elegivel_destinacao = True
        just_dest = f"Destinação especial do IBS para {tp_ente} (art. 473); CBS destinada: {_cbs_destinacao_perc(ano)}%."

    p_redutor_cbs = Decimal("39.70") if (elegivel_redutor and ano >= 2027) else Decimal("0.00")
    dest_cbs_perc = _cbs_destinacao_perc(ano) if elegivel_destinacao else Decimal("0.00")

    # Mapeamento de esfera para o motor
    esfera_motor = None
    if elegivel_destinacao:
        if tp_ente in ("MUNICIPIO", "CONSORCIO"):
            esfera_motor = "MUNICIPAL"
        elif tp_ente == "ESTADO":
            esfera_motor = "ESTADUAL"
        elif tp_ente == "UNIAO":
            esfera_motor = "UNIAO"

    valor_base = Decimal(str(payload.get("valor_base") or 100000))
    calc = calculate_single_item(
        db,
        tenant_id,
        {
            "item_id": "GOV-1",
            "ncm_codigo": payload.get("ncm_codigo"),
            "direcao": "SAIDA",
            "finalidade": "CONTRATO_PUBLICO",
            "regime_emitente": regime_emitente,
            "condicao_adquirente": "ORGAO_PUBLICO" if elegivel_redutor else "PADRAO",
            "data_fato_gerador": dt.isoformat(),
            "is_presencial": is_presencial,
            "valor_mercadoria": float(valor_base),
            "redutor_gov_cbs_perc": float(p_redutor_cbs),
            "esfera_gov_destino": esfera_motor,
        },
    )

    eval_id = None
    if persist:
        ev = IbsCbsPublicContractEval(
            tenant_id=tenant_id,
            licitacao_id=payload.get("licitacao_id"),
            sales_budget_id=payload.get("sales_budget_id"),
            cnpj_adquirente=payload.get("cnpj_adquirente") or "00000000000000",
            tp_ente_gov=tp_ente,
            unidade_destinataria=payload.get("unidade_destinataria"),
            numero_contrato=payload.get("numero_contrato"),
            numero_empenho=payload.get("numero_empenho"),
            modalidade=payload.get("modalidade"),
            is_presencial=is_presencial,
            is_dispensa_licitacao=is_dispensa,
            is_venda_intermediario_privado=is_intermediario,
            regime_emitente_efetivo=regime_emitente,
            elegivel_redutor_art_472=elegivel_redutor,
            elegivel_destinacao_art_473=elegivel_destinacao,
            p_redutor_cbs=p_redutor_cbs,
            destinacao_cbs_perc_vigente=dest_cbs_perc,
            justificativa_redutor=just_red,
            justificativa_destinacao=just_dest,
        )
        db.add(ev)
        db.commit()
        db.refresh(ev)
        eval_id = str(ev.id)

    return {
        "eval_id": eval_id,
        "ano": ano,
        "tp_ente_gov": tp_ente,
        "elegivel_redutor_art_472": elegivel_redutor,
        "elegivel_destinacao_art_473": elegivel_destinacao,
        "p_redutor_cbs": float(p_redutor_cbs),
        "destinacao_cbs_perc_vigente": float(dest_cbs_perc),
        "justificativa_redutor": just_red,
        "justificativa_destinacao": just_dest,
        "gCompraGov": {
            "tpEnteGov": tp_ente,
            "pRedutor": float(p_redutor_cbs),
            "tpOperGov": int(payload.get("tp_oper_gov") or 1),
        },
        "calculo": calc,
    }


def register_public_supply_payment(db: Session, tenant_id: str, eval_id: UUID, payload: Dict[str, Any]) -> Dict[str, Any]:
    ev = db.query(IbsCbsPublicContractEval).filter(
        IbsCbsPublicContractEval.id == eval_id,
        IbsCbsPublicContractEval.tenant_id == tenant_id,
    ).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Avaliação de contrato público não encontrada.")

    tp_oper = int(payload.get("tp_oper_gov") or 1)
    if tp_oper not in (1, 2, 3, 4):
        raise HTTPException(status_code=400, detail="tpOperGov deve ser 1, 2, 3 ou 4.")

    dt_rec = payload.get("data_efetivo_recebimento")
    dt_emi = payload.get("data_emissao_nfe")
    dt_ref = dt_rec or dt_emi or date(2027, 1, 1)
    if isinstance(dt_ref, str):
        dt_ref = date.fromisoformat(dt_ref)

    calc_res = evaluate_public_contract(
        db,
        tenant_id,
        {
            "tp_ente_gov": ev.tp_ente_gov,
            "is_presencial": ev.is_presencial,
            "is_dispensa_licitacao": ev.is_dispensa_licitacao,
            "is_venda_intermediario_privado": ev.is_venda_intermediario_privado,
            "regime_emitente_efetivo": ev.regime_emitente_efetivo,
            "data_fato_gerador": dt_ref.isoformat(),
            "valor_base": payload.get("valor_parcela") or 0,
            "tp_oper_gov": tp_oper,
        },
        persist=False,
    )
    vals = calc_res["calculo"]["valores"]
    status_ap = "APURADO_PAGAMENTO" if dt_rec or tp_oper in (2, 3, 4) else "PENDENTE_PAGAMENTO"

    rec = IbsCbsPublicSupplyPayment(
        tenant_id=tenant_id,
        eval_id=ev.id,
        tp_oper_gov=tp_oper,
        ref_dfe_ant=payload.get("ref_dfe_ant"),
        data_entrega=date.fromisoformat(payload["data_entrega"]) if isinstance(payload.get("data_entrega"), str) and payload.get("data_entrega") else payload.get("data_entrega"),
        data_ateste=date.fromisoformat(payload["data_ateste"]) if isinstance(payload.get("data_ateste"), str) and payload.get("data_ateste") else payload.get("data_ateste"),
        data_emissao_nfe=date.fromisoformat(dt_emi) if isinstance(dt_emi, str) and dt_emi else dt_emi,
        data_efetivo_recebimento=date.fromisoformat(dt_rec) if isinstance(dt_rec, str) and dt_rec else dt_rec,
        valor_parcela=Decimal(str(payload.get("valor_parcela") or 0)),
        cbs_apurada=Decimal(str(vals["cbs"])),
        ibs_uf_apurada=Decimal(str(vals["ibs_uf"])),
        ibs_mun_apurada=Decimal(str(vals["ibs_mun"])),
        exercicio_competencia=dt_ref.year,
        status_apuracao=status_ap,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return {
        "id": str(rec.id),
        "tp_oper_gov": rec.tp_oper_gov,
        "status_apuracao": rec.status_apuracao,
        "valor_parcela": float(rec.valor_parcela),
        "cbs_apurada": float(rec.cbs_apurada),
        "ibs_uf_apurada": float(rec.ibs_uf_apurada),
        "ibs_mun_apurada": float(rec.ibs_mun_apurada),
    }
