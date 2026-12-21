from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Dict, Any


Q2 = Decimal("0.01")
Q4 = Decimal("0.0001")
Q6 = Decimal("0.000001")
CEM = Decimal("100")


def _d(val: Any, default: str = "0") -> Decimal:
    if val is None or val == "":
        return Decimal(default)
    if isinstance(val, Decimal):
        return val
    return Decimal(str(val))


def _r2(val: Decimal) -> Decimal:
    return val.quantize(Q2, rounding=ROUND_HALF_UP)


def _r6(val: Decimal) -> Decimal:
    return val.quantize(Q6, rounding=ROUND_HALF_UP)


@dataclass
class IbsCbsItemInput:
    item_id: str = "1"
    ncm_codigo: Optional[str] = None
    nbs_codigo: Optional[str] = None
    direcao: str = "SAIDA"  # ENTRADA | SAIDA
    finalidade: Optional[str] = None  # REVENDA | ATIVO | USO_CONSUMO | CONTRATO_PUBLICO
    regime_emitente: str = "REGULAR"  # REGULAR | SIMPLES_DAS | SIMPLES_OPCAO_REGULAR | MEI | NAO_CONTRIBUINTE
    condicao_adquirente: str = "PADRAO"  # PADRAO | ORGAO_PUBLICO | ART_144_II
    data_fato_gerador: date = field(default_factory=lambda: date(2027, 1, 1))

    # Local da operação (art. 11 LC 214/2025)
    is_presencial: bool = False
    municipio_ibge_origem: Optional[str] = None
    uf_origem: Optional[str] = None
    municipio_ibge_destino: Optional[str] = None
    uf_destino: Optional[str] = None

    # Valores financeiros do item (Decimal)
    valor_mercadoria: Decimal = Decimal("0")
    frete_fornecedor: Decimal = Decimal("0")
    seguro: Decimal = Decimal("0")
    juros: Decimal = Decimal("0")
    multas: Decimal = Decimal("0")
    encargos: Decimal = Decimal("0")
    descontos_condicionais: Decimal = Decimal("0")
    descontos_incondicionais: Decimal = Decimal("0")
    ipi: Decimal = Decimal("0")
    icms: Decimal = Decimal("0")
    iss: Decimal = Decimal("0")
    pis: Decimal = Decimal("0")
    cofins: Decimal = Decimal("0")
    ibs_cbs_proprio_embutido: Decimal = Decimal("0")

    # Compras governamentais (opcional)
    redutor_gov_cbs_perc: Decimal = Decimal("0")  # ex: 39.7 (Res. SF 61/2026)
    esfera_gov_destino: Optional[str] = None  # MUNICIPAL | ESTADUAL | DF | UNIAO


@dataclass
class IbsCbsMatrixRuleSpec:
    id: str
    nome_regra: str
    ncm_padrao: Optional[str] = None
    ncm_exclusoes: List[str] = field(default_factory=list)
    nbs_codigo: Optional[str] = None
    direcao: str = "AMBAS"
    finalidade: Optional[str] = None
    regime_emitente: Optional[str] = None
    condicao_adquirente: Optional[str] = None
    cst_codigo: str = "000"
    cclasstrib_codigo: str = "000001"
    tratamento: str = "INTEGRAL"
    perc_reducao_cbs: Decimal = Decimal("0")
    perc_reducao_ibs: Decimal = Decimal("0")
    c_cred_pres: Optional[str] = None
    exige_estorno: bool = False
    prioridade: int = 100
    versao: str = "1.0"
    dispositivo_legal: Optional[str] = None
    vigencia_inicio: date = field(default_factory=lambda: date(2026, 1, 1))
    vigencia_fim: Optional[date] = None


@dataclass
class IbsCbsCalendarRates:
    ano: int
    cbs_ref: Decimal = Decimal("0")
    cbs_apl: Decimal = Decimal("0")
    ibs_uf_apl: Decimal = Decimal("0")
    ibs_mun_apl: Decimal = Decimal("0")
    fator_transicao_icms_iss: Decimal = Decimal("1")
    dispensa_recolhimento_2026: bool = False


def resolve_local_operacao(inp: IbsCbsItemInput) -> Dict[str, Optional[str]]:
    """Art. 11 LC 214/2025: presencial -> origem/disponibilização; não presencial -> destino final."""
    if inp.is_presencial:
        return {
            "municipio_ibge": inp.municipio_ibge_origem or inp.municipio_ibge_destino,
            "uf": inp.uf_origem or inp.uf_destino,
            "criterio": "ART_11_PRESENCIAL_ORIGEM",
        }
    return {
        "municipio_ibge": inp.municipio_ibge_destino or inp.municipio_ibge_origem,
        "uf": inp.uf_destino or inp.uf_origem,
        "criterio": "ART_11_NAO_PRESENCIAL_DESTINO",
    }


def _ncm_matches(ncm_item: str, ncm_padrao: Optional[str], exclusoes: List[str]) -> int:
    """Retorna especificidade (comprimento do prefixo) se casar, ou 0 se não casar."""
    if not ncm_padrao:
        return 1
    clean_item = "".join(ch for ch in str(ncm_item or "") if ch.isdigit())
    clean_pat = "".join(ch for ch in str(ncm_padrao) if ch.isdigit())
    if not clean_item or not clean_pat:
        return 0
    for exc in (exclusoes or []):
        clean_exc = "".join(ch for ch in str(exc) if ch.isdigit())
        if clean_exc and clean_item.startswith(clean_exc):
            return 0
    if clean_item.startswith(clean_pat):
        return len(clean_pat) + 1
    return 0


def resolve_enquadramento(
    inp: IbsCbsItemInput,
    rules: List[IbsCbsMatrixRuleSpec],
) -> Dict[str, Any]:
    """Seleciona regra da matriz fiscal por especificidade + prioridade; sinaliza conflito se houver empate incompatível."""
    candidates = []
    for r in rules:
        if r.vigencia_inicio and inp.data_fato_gerador < r.vigencia_inicio:
            continue
        if r.vigencia_fim and inp.data_fato_gerador > r.vigencia_fim:
            continue
        if r.direcao not in ("AMBAS", inp.direcao):
            continue
        if r.finalidade and inp.finalidade and r.finalidade != inp.finalidade:
            continue
        if r.regime_emitente and r.regime_emitente != inp.regime_emitente:
            continue
        if r.condicao_adquirente and r.condicao_adquirente != inp.condicao_adquirente:
            continue

        spec = 0
        if r.nbs_codigo and inp.nbs_codigo and r.nbs_codigo == inp.nbs_codigo:
            spec = 10
        elif r.ncm_padrao:
            spec = _ncm_matches(inp.ncm_codigo or "", r.ncm_padrao, r.ncm_exclusoes)
            if spec == 0:
                continue
        else:
            spec = 1

        candidates.append((r.prioridade, -spec, r))

    if not candidates:
        return {
            "status_enquadramento": "OK_PADRAO",
            "regra_id": None,
            "nome_regra": "Regra Geral Padrão (Tributação Integral)",
            "cst_codigo": "000",
            "cclasstrib_codigo": "000001",
            "tratamento": "INTEGRAL",
            "perc_reducao_cbs": Decimal("0"),
            "perc_reducao_ibs": Decimal("0"),
            "c_cred_pres": None,
            "exige_estorno": False,
            "justificativa": "Nenhuma regra específica na matriz; aplicada tributação integral padrão.",
            "versao_regra": "1.0",
        }

    candidates.sort(key=lambda x: (x[0], x[1]))
    best_prio, best_spec, best = candidates[0]

    # Verifica conflito de regras incompatíveis com mesma prioridade e especificidade
    if len(candidates) > 1:
        second_prio, second_spec, second = candidates[1]
        if (second_prio, second_spec) == (best_prio, best_spec) and (
            second.cst_codigo != best.cst_codigo
            or second.cclasstrib_codigo != best.cclasstrib_codigo
            or second.perc_reducao_cbs != best.perc_reducao_cbs
            or second.perc_reducao_ibs != best.perc_reducao_ibs
        ):
            return {
                "status_enquadramento": "PENDENTE_VALIDACAO_FISCAL",
                "regra_id": best.id,
                "nome_regra": best.nome_regra,
                "cst_codigo": best.cst_codigo,
                "cclasstrib_codigo": best.cclasstrib_codigo,
                "tratamento": best.tratamento,
                "perc_reducao_cbs": _d(best.perc_reducao_cbs),
                "perc_reducao_ibs": _d(best.perc_reducao_ibs),
                "c_cred_pres": best.c_cred_pres,
                "exige_estorno": best.exige_estorno,
                "justificativa": f"Conflito entre regras '{best.nome_regra}' e '{second.nome_regra}' com mesma prioridade.",
                "versao_regra": best.versao,
            }

    return {
        "status_enquadramento": "OK",
        "regra_id": best.id,
        "nome_regra": best.nome_regra,
        "cst_codigo": best.cst_codigo,
        "cclasstrib_codigo": best.cclasstrib_codigo,
        "tratamento": best.tratamento,
        "perc_reducao_cbs": _d(best.perc_reducao_cbs),
        "perc_reducao_ibs": _d(best.perc_reducao_ibs),
        "c_cred_pres": best.c_cred_pres,
        "exige_estorno": best.exige_estorno,
        "justificativa": best.dispositivo_legal or best.nome_regra,
        "versao_regra": best.versao,
    }


def ratear_parcelas_cabecalho(
    itens_valores: List[Decimal],
    total_ratear: Decimal,
) -> List[Decimal]:
    """Rateia frete/seguro/desconto de cabeçalho proporcionalmente com ajuste determinístico de centavos."""
    n = len(itens_valores)
    if n == 0:
        return []
    total_ratear = _r2(_d(total_ratear))
    if total_ratear == Decimal("0.00"):
        return [Decimal("0.00")] * n

    soma_itens = sum((_d(v) for v in itens_valores), Decimal("0"))
    if soma_itens <= Decimal("0"):
        # Rateio igualitário se todos os itens tiverem valor 0
        base_each = _r2(total_ratear / Decimal(n))
        res = [base_each] * n
        diff = total_ratear - sum(res, Decimal("0.00"))
        res[-1] = _r2(res[-1] + diff)
        return res

    res = [_r2((_d(v) / soma_itens) * total_ratear) for v in itens_valores]
    diff = total_ratear - sum(res, Decimal("0.00"))
    if diff != Decimal("0.00"):
        # Ajusta determinísticamente no item de maior valor
        max_idx = max(range(n), key=lambda i: _d(itens_valores[i]))
        res[max_idx] = _r2(res[max_idx] + diff)
    return res


def calcular_item_ibscbs(
    inp: IbsCbsItemInput,
    rates: IbsCbsCalendarRates,
    rules: Optional[List[IbsCbsMatrixRuleSpec]] = None,
) -> Dict[str, Any]:
    """Motor determinístico por item para CBS e IBS (LC 214/2025, Seção 5 e Seção 8)."""
    enq = resolve_enquadramento(inp, rules or [])
    local = resolve_local_operacao(inp)

    # 1. Base de cálculo (valor integral cobrado menos exclusões legais, cada parcela uma única vez)
    acrescimos = (
        _d(inp.frete_fornecedor)
        + _d(inp.seguro)
        + _d(inp.juros)
        + _d(inp.multas)
        + _d(inp.encargos)
        + _d(inp.descontos_condicionais)
    )
    exclusoes_transicao = Decimal("0")
    if 2026 <= rates.ano <= 2032:
        exclusoes_transicao = _d(inp.icms) + _d(inp.iss) + _d(inp.pis) + _d(inp.cofins)

    base_calculo = _r2(
        _d(inp.valor_mercadoria)
        + acrescimos
        - _d(inp.descontos_incondicionais)
        - _d(inp.ipi)
        - _d(inp.ibs_cbs_proprio_embutido)
        - exclusoes_transicao
    )
    if base_calculo < Decimal("0"):
        base_calculo = Decimal("0.00")

    # 2. Alíquotas padrão e efetivas (tratando 2026 Simples Nacional e isenção/zero/imunidade)
    is_simples_das_2026 = rates.ano == 2026 and inp.regime_emitente == "SIMPLES_DAS"
    is_zero_or_exempt = enq["tratamento"] in ("ALIQUOTA_ZERO", "ISENCAO", "IMUNIDADE", "SUSPENSAO")

    if is_simples_das_2026 or is_zero_or_exempt:
        aliq_cbs_apl = Decimal("0")
        aliq_ibs_uf_apl = Decimal("0")
        aliq_ibs_mun_apl = Decimal("0")
    else:
        aliq_cbs_apl = _d(rates.cbs_apl)
        aliq_ibs_uf_apl = _d(rates.ibs_uf_apl)
        aliq_ibs_mun_apl = _d(rates.ibs_mun_apl)

    # Destinação IBS em compras governamentais elegíveis a partir de 2027 (art. 473)
    if rates.ano >= 2027 and not is_zero_or_exempt and inp.esfera_gov_destino:
        ibs_total_apl = aliq_ibs_uf_apl + aliq_ibs_mun_apl
        esfera = inp.esfera_gov_destino.upper()
        if esfera == "MUNICIPAL":
            aliq_ibs_uf_apl = Decimal("0")
            aliq_ibs_mun_apl = ibs_total_apl
        elif esfera == "ESTADUAL":
            aliq_ibs_uf_apl = ibs_total_apl
            aliq_ibs_mun_apl = Decimal("0")
        elif esfera == "UNIAO":
            aliq_ibs_uf_apl = Decimal("0")
            aliq_ibs_mun_apl = Decimal("0")

    red_cbs = _d(enq["perc_reducao_cbs"])
    red_ibs = _d(enq["perc_reducao_ibs"])
    red_gov_cbs = _d(inp.redutor_gov_cbs_perc)

    aliq_efetiva_cbs = _r6(aliq_cbs_apl * (Decimal("1") - red_cbs / CEM) * (Decimal("1") - red_gov_cbs / CEM))
    aliq_efetiva_ibs_uf = _r6(aliq_ibs_uf_apl * (Decimal("1") - red_ibs / CEM) * (Decimal("1") - red_gov_cbs / CEM))
    aliq_efetiva_ibs_mun = _r6(aliq_ibs_mun_apl * (Decimal("1") - red_ibs / CEM) * (Decimal("1") - red_gov_cbs / CEM))

    # 3. Valores por componente
    valor_cbs = _r2(base_calculo * (aliq_efetiva_cbs / CEM))
    valor_ibs_uf = _r2(base_calculo * (aliq_efetiva_ibs_uf / CEM))
    valor_ibs_mun = _r2(base_calculo * (aliq_efetiva_ibs_mun / CEM))
    valor_ibs_total = _r2(valor_ibs_uf + valor_ibs_mun)
    valor_total_ibscbs = _r2(valor_cbs + valor_ibs_total)

    is_demonstrativo = bool(rates.dispensa_recolhimento_2026 and rates.ano == 2026)

    return {
        "item_id": inp.item_id,
        "ano": rates.ano,
        "local_operacao": local,
        "enquadramento": {
            **enq,
            "perc_reducao_cbs": float(red_cbs),
            "perc_reducao_ibs": float(red_ibs),
            "redutor_gov_cbs_perc": float(red_gov_cbs),
        },
        "base_calculo": base_calculo,
        "aliquotas": {
            "cbs_aplicavel": aliq_cbs_apl,
            "ibs_uf_aplicavel": aliq_ibs_uf_apl,
            "ibs_mun_aplicavel": aliq_ibs_mun_apl,
            "cbs_efetiva": aliq_efetiva_cbs,
            "ibs_uf_efetiva": aliq_efetiva_ibs_uf,
            "ibs_mun_efetiva": aliq_efetiva_ibs_mun,
        },
        "valores": {
            "cbs": valor_cbs,
            "ibs_uf": valor_ibs_uf,
            "ibs_mun": valor_ibs_mun,
            "ibs_total": valor_ibs_total,
            "total_ibscbs": valor_total_ibscbs,
        },
        "is_demonstrativo_2026": is_demonstrativo,
        "incorpora_financeiro": not is_demonstrativo,
        "gera_credito_ordinario": (not is_demonstrativo) and (not is_zero_or_exempt) and inp.regime_emitente in ("REGULAR", "SIMPLES_OPCAO_REGULAR"),
    }
