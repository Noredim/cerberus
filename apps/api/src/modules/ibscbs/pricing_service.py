from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

try:
    from engines.tax_engine.ibscbs_engine import (
        IbsCbsItemInput,
        calcular_item_ibscbs,
        _d,
        _r2,
        CEM,
    )
except ModuleNotFoundError:
    from src.modules.ibscbs.ibscbs_engine_core import (
        IbsCbsItemInput,
        calcular_item_ibscbs,
        _d,
        _r2,
        CEM,
    )

from src.modules.ibscbs.calculator_service import load_calendar_rates, load_matrix_rules


def simulate_commercial_pricing(db: Session, tenant_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Seção 7 & 8.4 (Cerberus_Regras_CBS_IBS.md):
    - A_PARTIR_DO_CUSTO: calcula preço-base comercial por Margem sobre preço líquido (Custo / (1 - M))
      ou Markup sobre custo (Custo * (1 + M)), e soma CBS/IBS sobre o preço-base (exceto 2026 demonstrativo).
    - TOTAL_FECHADO: decompõe preço-base a partir do total fechado (Total / (1 + aliq_ef_total))
      deduzindo eventuais parcelas fixas (IPI/frete) quando informadas.
    - Compara carga anterior (PIS/COFINS/ICMS/ISS) vs transição (art. 374 reequilíbrio).
    """
    dt = payload.get("data_fato_gerador") or date(2027, 1, 1)
    if isinstance(dt, str):
        dt = date.fromisoformat(dt)

    rates = load_calendar_rates(db, tenant_id, dt)
    rules = load_matrix_rules(db, tenant_id)

    modo = (payload.get("modo_preco") or "A_PARTIR_DO_CUSTO").upper()
    metrica = (payload.get("metrica") or "MARGEM_LIQUIDA").upper()
    custo_liq = _d(payload.get("custo_liquido"))
    perc_alvo = _d(payload.get("margem_ou_markup_perc"))
    total_fechado = _d(payload.get("preco_total_fechado"))

    # Probe calculation on base 100.00 to obtain exact effective rates and legal classification
    probe_inp = IbsCbsItemInput(
        item_id=str(payload.get("item_id") or "1"),
        ncm_codigo=payload.get("ncm_codigo"),
        nbs_codigo=payload.get("nbs_codigo"),
        direcao="SAIDA",
        finalidade=payload.get("finalidade") or "REVENDA",
        regime_emitente=payload.get("regime_emitente") or "REGULAR",
        condicao_adquirente=payload.get("condicao_adquirente") or "PADRAO",
        data_fato_gerador=dt,
        is_presencial=bool(payload.get("is_presencial", False)),
        municipio_ibge_origem=payload.get("municipio_ibge_origem"),
        uf_origem=payload.get("uf_origem"),
        municipio_ibge_destino=payload.get("municipio_ibge_destino"),
        uf_destino=payload.get("uf_destino"),
        valor_mercadoria=Decimal("100.00"),
        redutor_gov_cbs_perc=_d(payload.get("redutor_gov_cbs_perc")),
        esfera_gov_destino=payload.get("esfera_gov_destino"),
    )
    probe = calcular_item_ibscbs(probe_inp, rates, rules)
    aliq_cbs_ef = _d(probe["aliquotas"]["cbs_efetiva"])
    aliq_ibs_uf_ef = _d(probe["aliquotas"]["ibs_uf_efetiva"])
    aliq_ibs_mun_ef = _d(probe["aliquotas"]["ibs_mun_efetiva"])
    aliq_total_ef = aliq_cbs_ef + aliq_ibs_uf_ef + aliq_ibs_mun_ef
    incorpora_fin = bool(probe["incorpora_financeiro"])

    if modo == "TOTAL_FECHADO":
        divisor = Decimal("1") + (aliq_total_ef / CEM if incorpora_fin else Decimal("0"))
        preco_base = _r2(total_fechado / divisor) if divisor > 0 else total_fechado
    else:
        if metrica == "MARKUP_SOBRE_CUSTO":
            preco_base = _r2(custo_liq * (Decimal("1") + perc_alvo / CEM))
        else:
            fator_div = Decimal("1") - (perc_alvo / CEM)
            if fator_div <= Decimal("0"):
                fator_div = Decimal("0.01")
            preco_base = _r2(custo_liq / fator_div)

    final_inp = IbsCbsItemInput(
        item_id=probe_inp.item_id,
        ncm_codigo=probe_inp.ncm_codigo,
        nbs_codigo=probe_inp.nbs_codigo,
        direcao="SAIDA",
        finalidade=probe_inp.finalidade,
        regime_emitente=probe_inp.regime_emitente,
        condicao_adquirente=probe_inp.condicao_adquirente,
        data_fato_gerador=dt,
        is_presencial=probe_inp.is_presencial,
        municipio_ibge_origem=probe_inp.municipio_ibge_origem,
        uf_origem=probe_inp.uf_origem,
        municipio_ibge_destino=probe_inp.municipio_ibge_destino,
        uf_destino=probe_inp.uf_destino,
        valor_mercadoria=preco_base,
        redutor_gov_cbs_perc=probe_inp.redutor_gov_cbs_perc,
        esfera_gov_destino=probe_inp.esfera_gov_destino,
    )
    calc = calcular_item_ibscbs(final_inp, rates, rules)
    cbs_val = _d(calc["valores"]["cbs"])
    ibs_uf_val = _d(calc["valores"]["ibs_uf"])
    ibs_mun_val = _d(calc["valores"]["ibs_mun"])
    total_ibscbs = cbs_val + ibs_uf_val + ibs_mun_val

    total_cliente = _r2(preco_base + total_ibscbs) if incorpora_fin else preco_base
    lucro_liquido = _r2(preco_base - custo_liq)
    margem_real = _r2((lucro_liquido / preco_base) * CEM) if preco_base > 0 else Decimal("0.00")

    # Comparativo carga tributária anterior vs transição (art. 374)
    carga_ant_icms_iss = _d(payload.get("carga_anterior_icms_iss_perc"))
    carga_ant_pis_cofins = _d(payload.get("carga_anterior_pis_cofins_perc"))
    tributo_anterior_val = _r2(preco_base * ((carga_ant_icms_iss + carga_ant_pis_cofins) / CEM))

    # Na transição 2027-2032: PIS/COFINS saem em 2027, ICMS/ISS aplicam fator_transicao_icms_iss
    icms_iss_transicao = _r2(preco_base * ((carga_ant_icms_iss * _d(rates.fator_transicao_icms_iss)) / CEM)) if rates.ano >= 2027 else _r2(preco_base * (carga_ant_icms_iss / CEM))
    pis_cofins_transicao = _r2(preco_base * (carga_ant_pis_cofins / CEM)) if rates.ano == 2026 else Decimal("0.00")
    tributo_novo_total = _r2((total_ibscbs if incorpora_fin else Decimal("0")) + icms_iss_transicao + pis_cofins_transicao)
    delta_reequilibrio = _r2(tributo_novo_total - tributo_anterior_val)

    return {
        "ano": rates.ano,
        "modo_preco": modo,
        "metrica": metrica,
        "tipo_fornecimento": payload.get("tipo_fornecimento") or "PRODUTO",
        "enquadramento": calc["enquadramento"],
        "preco_base_liquido": float(preco_base),
        "custo_liquido": float(custo_liq),
        "lucro_bruto_base": float(lucro_liquido),
        "margem_sobre_base_perc": float(margem_real),
        "cbs_valor": float(cbs_val),
        "ibs_uf_valor": float(ibs_uf_val),
        "ibs_mun_valor": float(ibs_mun_val),
        "total_ibscbs": float(total_ibscbs),
        "total_cliente": float(total_cliente),
        "is_demonstrativo_2026": calc["is_demonstrativo_2026"],
        "incorpora_financeiro": incorpora_fin,
        "reequilibrio_art_374": {
            "fator_icms_iss_vigente": float(rates.fator_transicao_icms_iss),
            "carga_anterior_valor": float(tributo_anterior_val),
            "carga_nova_total_valor": float(tributo_novo_total),
            "delta_tributario": float(delta_reequilibrio),
        },
    }
