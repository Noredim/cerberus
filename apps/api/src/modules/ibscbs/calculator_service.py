from datetime import date
from decimal import Decimal
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session

try:
    from engines.tax_engine.ibscbs_engine import (
        IbsCbsItemInput,
        IbsCbsMatrixRuleSpec,
        IbsCbsCalendarRates,
        calcular_item_ibscbs,
        ratear_parcelas_cabecalho,
        _d,
        _r2,
    )
except ModuleNotFoundError:
    from src.modules.ibscbs.ibscbs_engine_core import (
        IbsCbsItemInput,
        IbsCbsMatrixRuleSpec,
        IbsCbsCalendarRates,
        calcular_item_ibscbs,
        ratear_parcelas_cabecalho,
        _d,
        _r2,
    )

from src.modules.ibscbs.models import IbsCbsRateCalendar, IbsCbsFiscalMatrix


def load_calendar_rates(db: Session, tenant_id: str, data_fato_gerador: date) -> IbsCbsCalendarRates:
    ano = data_fato_gerador.year
    rows = (
        db.query(IbsCbsRateCalendar)
        .filter(
            IbsCbsRateCalendar.tenant_id == tenant_id,
            IbsCbsRateCalendar.ativo == True,
            IbsCbsRateCalendar.vigencia_inicio <= data_fato_gerador,
        )
        .all()
    )
    active = [r for r in rows if r.vigencia_fim is None or r.vigencia_fim >= data_fato_gerador]
    if not active:
        active = (
            db.query(IbsCbsRateCalendar)
            .filter(
                IbsCbsRateCalendar.tenant_id == tenant_id,
                IbsCbsRateCalendar.ano == ano,
                IbsCbsRateCalendar.ativo == True,
            )
            .all()
        )

    rates = IbsCbsCalendarRates(ano=ano)
    for r in active:
        trib = (r.esfera_ou_tributo or "").upper()
        if trib == "CBS":
            rates.cbs_ref = _d(r.aliquota_referencia)
            rates.cbs_apl = _d(r.aliquota_aplicacao)
            if r.dispensa_recolhimento_2026:
                rates.dispensa_recolhimento_2026 = True
        elif trib == "IBS_UF":
            rates.ibs_uf_apl = _d(r.aliquota_aplicacao)
            if r.dispensa_recolhimento_2026:
                rates.dispensa_recolhimento_2026 = True
        elif trib == "IBS_MUN":
            rates.ibs_mun_apl = _d(r.aliquota_aplicacao)
        elif trib == "TRANSICAO_ICMS_ISS":
            rates.fator_transicao_icms_iss = _d(r.fator_transicao_vigente, "1")
    return rates


def load_matrix_rules(db: Session, tenant_id: str) -> List[IbsCbsMatrixRuleSpec]:
    rows = (
        db.query(IbsCbsFiscalMatrix)
        .filter(
            IbsCbsFiscalMatrix.tenant_id == tenant_id,
            IbsCbsFiscalMatrix.ativo == True,
        )
        .all()
    )
    return [
        IbsCbsMatrixRuleSpec(
            id=str(r.id),
            nome_regra=r.nome_regra,
            ncm_padrao=r.ncm_padrao,
            ncm_exclusoes=list(r.ncm_exclusoes or []),
            nbs_codigo=r.nbs_codigo,
            direcao=r.direcao or "AMBAS",
            finalidade=r.finalidade,
            regime_emitente=r.regime_emitente,
            condicao_adquirente=r.condicao_adquirente,
            cst_codigo=r.cst_codigo,
            cclasstrib_codigo=r.cclasstrib_codigo,
            tratamento=r.tratamento or "INTEGRAL",
            perc_reducao_cbs=_d(r.perc_reducao_cbs),
            perc_reducao_ibs=_d(r.perc_reducao_ibs),
            c_cred_pres=r.c_cred_pres,
            exige_estorno=bool(r.exige_estorno),
            prioridade=int(r.prioridade or 100),
            versao=r.versao or "1.0",
            dispositivo_legal=r.dispositivo_legal,
            vigencia_inicio=r.vigencia_inicio,
            vigencia_fim=r.vigencia_fim,
        )
        for r in rows
    ]


def _serialize_calc(res: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "item_id": res["item_id"],
        "ano": res["ano"],
        "local_operacao": res["local_operacao"],
        "enquadramento": res["enquadramento"],
        "base_calculo": float(res["base_calculo"]),
        "aliquotas": {k: float(v) for k, v in res["aliquotas"].items()},
        "valores": {k: float(v) for k, v in res["valores"].items()},
        "is_demonstrativo_2026": res["is_demonstrativo_2026"],
        "incorpora_financeiro": res["incorpora_financeiro"],
        "gera_credito_ordinario": res["gera_credito_ordinario"],
    }


def calculate_single_item(db: Session, tenant_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    dt = payload.get("data_fato_gerador") or date(2027, 1, 1)
    if isinstance(dt, str):
        dt = date.fromisoformat(dt)

    rates = load_calendar_rates(db, tenant_id, dt)
    rules = load_matrix_rules(db, tenant_id)
    inp = IbsCbsItemInput(
        item_id=str(payload.get("item_id") or "1"),
        ncm_codigo=payload.get("ncm_codigo"),
        nbs_codigo=payload.get("nbs_codigo"),
        direcao=payload.get("direcao") or "SAIDA",
        finalidade=payload.get("finalidade"),
        regime_emitente=payload.get("regime_emitente") or "REGULAR",
        condicao_adquirente=payload.get("condicao_adquirente") or "PADRAO",
        data_fato_gerador=dt,
        is_presencial=bool(payload.get("is_presencial", False)),
        municipio_ibge_origem=payload.get("municipio_ibge_origem"),
        uf_origem=payload.get("uf_origem"),
        municipio_ibge_destino=payload.get("municipio_ibge_destino"),
        uf_destino=payload.get("uf_destino"),
        valor_mercadoria=_d(payload.get("valor_mercadoria")),
        frete_fornecedor=_d(payload.get("frete_fornecedor")),
        seguro=_d(payload.get("seguro")),
        juros=_d(payload.get("juros")),
        multas=_d(payload.get("multas")),
        encargos=_d(payload.get("encargos")),
        descontos_condicionais=_d(payload.get("descontos_condicionais")),
        descontos_incondicionais=_d(payload.get("descontos_incondicionais")),
        ipi=_d(payload.get("ipi")),
        icms=_d(payload.get("icms")),
        iss=_d(payload.get("iss")),
        pis=_d(payload.get("pis")),
        cofins=_d(payload.get("cofins")),
        ibs_cbs_proprio_embutido=_d(payload.get("ibs_cbs_proprio_embutido")),
        redutor_gov_cbs_perc=_d(payload.get("redutor_gov_cbs_perc")),
        esfera_gov_destino=payload.get("esfera_gov_destino"),
    )
    return _serialize_calc(calcular_item_ibscbs(inp, rates, rules))


def calculate_batch_items(db: Session, tenant_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    dt = payload.get("data_fato_gerador") or date(2027, 1, 1)
    if isinstance(dt, str):
        dt = date.fromisoformat(dt)

    rates = load_calendar_rates(db, tenant_id, dt)
    rules = load_matrix_rules(db, tenant_id)
    items_raw = payload.get("items") or []

    valores_merc = [_d(i.get("valor_mercadoria")) for i in items_raw]
    fretes = ratear_parcelas_cabecalho(valores_merc, _d(payload.get("frete_cabecalho")))
    seguros = ratear_parcelas_cabecalho(valores_merc, _d(payload.get("seguro_cabecalho")))
    descs = ratear_parcelas_cabecalho(valores_merc, _d(payload.get("desconto_incondicional_cabecalho")))

    results = []
    tot_base = Decimal("0")
    tot_cbs = Decimal("0")
    tot_ibs_uf = Decimal("0")
    tot_ibs_mun = Decimal("0")
    tot_ibs = Decimal("0")

    for idx, it in enumerate(items_raw):
        inp = IbsCbsItemInput(
            item_id=str(it.get("item_id") or (idx + 1)),
            ncm_codigo=it.get("ncm_codigo"),
            nbs_codigo=it.get("nbs_codigo"),
            direcao=it.get("direcao") or payload.get("direcao") or "SAIDA",
            finalidade=it.get("finalidade") or payload.get("finalidade"),
            regime_emitente=it.get("regime_emitente") or payload.get("regime_emitente") or "REGULAR",
            condicao_adquirente=it.get("condicao_adquirente") or payload.get("condicao_adquirente") or "PADRAO",
            data_fato_gerador=dt,
            is_presencial=bool(it.get("is_presencial", payload.get("is_presencial", False))),
            municipio_ibge_origem=it.get("municipio_ibge_origem") or payload.get("municipio_ibge_origem"),
            uf_origem=it.get("uf_origem") or payload.get("uf_origem"),
            municipio_ibge_destino=it.get("municipio_ibge_destino") or payload.get("municipio_ibge_destino"),
            uf_destino=it.get("uf_destino") or payload.get("uf_destino"),
            valor_mercadoria=_d(it.get("valor_mercadoria")),
            frete_fornecedor=_d(it.get("frete_fornecedor")) + fretes[idx],
            seguro=_d(it.get("seguro")) + seguros[idx],
            juros=_d(it.get("juros")),
            multas=_d(it.get("multas")),
            encargos=_d(it.get("encargos")),
            descontos_condicionais=_d(it.get("descontos_condicionais")),
            descontos_incondicionais=_d(it.get("descontos_incondicionais")) + descs[idx],
            ipi=_d(it.get("ipi")),
            icms=_d(it.get("icms")),
            iss=_d(it.get("iss")),
            pis=_d(it.get("pis")),
            cofins=_d(it.get("cofins")),
            ibs_cbs_proprio_embutido=_d(it.get("ibs_cbs_proprio_embutido")),
            redutor_gov_cbs_perc=_d(it.get("redutor_gov_cbs_perc", payload.get("redutor_gov_cbs_perc"))),
            esfera_gov_destino=it.get("esfera_gov_destino") or payload.get("esfera_gov_destino"),
        )
        calc = calcular_item_ibscbs(inp, rates, rules)
        tot_base += calc["base_calculo"]
        tot_cbs += calc["valores"]["cbs"]
        tot_ibs_uf += calc["valores"]["ibs_uf"]
        tot_ibs_mun += calc["valores"]["ibs_mun"]
        tot_ibs += calc["valores"]["ibs_total"]
        results.append(_serialize_calc(calc))

    return {
        "ano": rates.ano,
        "totais": {
            "base_calculo": float(_r2(tot_base)),
            "cbs": float(_r2(tot_cbs)),
            "ibs_uf": float(_r2(tot_ibs_uf)),
            "ibs_mun": float(_r2(tot_ibs_mun)),
            "ibs_total": float(_r2(tot_ibs)),
            "total_ibscbs": float(_r2(tot_cbs + tot_ibs)),
        },
        "items": results,
    }
