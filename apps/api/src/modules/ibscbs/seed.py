from datetime import date
from decimal import Decimal
from sqlalchemy.orm import Session

from src.modules.ibscbs.models import (
    IbsCbsRateCalendar,
    IbsCbsCst,
    IbsCbsClassTrib,
    IbsCbsSchemaVersion,
)


def seed_ibscbs_official_tables(db: Session, tenant_id: str) -> dict:
    """Popula de forma idempotente o calendário 2026–2033+, CSTs, cClassTrib base e NT 2025.002 v1.61."""
    inserted = {"calendar": 0, "cst": 0, "cclasstrib": 0, "schemas": 0}

    # 1. Calendário oficial (LC 214/2025 + Resolução SF nº 61/2026)
    if db.query(IbsCbsRateCalendar).filter(IbsCbsRateCalendar.tenant_id == tenant_id).count() == 0:
        calendar_rows = [
            # 2026 Teste
            (2026, "CBS", "0.90", "0.90", "0.00", "1.00", True, "LC 214/2025 art. 343", date(2026, 1, 1), date(2026, 12, 31), "Alíquota-teste 2026; recolhimento dispensado p/ quem cumprir obrigações acessórias; não gera crédito."),
            (2026, "IBS_UF", "0.10", "0.10", "0.00", "1.00", True, "LC 214/2025 art. 343", date(2026, 1, 1), date(2026, 12, 31), "Alíquota-teste estadual 2026; não se aplica ao Simples Nacional."),
            (2026, "IBS_MUN", "0.00", "0.00", "0.00", "1.00", True, "LC 214/2025 art. 343", date(2026, 1, 1), date(2026, 12, 31), "Alíquota-teste municipal 2026 = 0%."),
            # 2027 Regime Regular (CBS substitui PIS/COFINS)
            (2027, "CBS", "10.50", "10.40", "0.10", "1.00", False, "Resolução SF nº 61/2026 + LC 214/2025 art. 347", date(2027, 1, 1), date(2027, 12, 31), "Referência 10,50% menos 0,10 p.p. (art. 347) = 10,40% de aplicação."),
            (2027, "IBS_UF", "0.05", "0.05", "0.00", "1.00", False, "LC 214/2025 art. 344", date(2027, 1, 1), date(2027, 12, 31), "IBS estadual em 2027."),
            (2027, "IBS_MUN", "0.05", "0.05", "0.00", "1.00", False, "LC 214/2025 art. 344", date(2027, 1, 1), date(2027, 12, 31), "IBS municipal em 2027."),
            # 2028
            (2028, "CBS", "10.50", "10.40", "0.10", "1.00", False, "LC 214/2025 art. 347 (provisório até ato 2028)", date(2028, 1, 1), date(2028, 12, 31), "Atualizar quando publicado ato de referência de 2028."),
            (2028, "IBS_UF", "0.05", "0.05", "0.00", "1.00", False, "LC 214/2025", date(2028, 1, 1), date(2028, 12, 31), "IBS estadual 2028."),
            (2028, "IBS_MUN", "0.05", "0.05", "0.00", "1.00", False, "LC 214/2025", date(2028, 1, 1), date(2028, 12, 31), "IBS municipal 2028."),
            # 2029–2032 Transição ICMS/ISS
            (2029, "TRANSICAO_ICMS_ISS", "0.00", "0.00", "0.00", "0.90", False, "EC 132/2023 + LC 214/2025", date(2029, 1, 1), date(2029, 12, 31), "ICMS e ISS passam a 90% das alíquotas previstas."),
            (2030, "TRANSICAO_ICMS_ISS", "0.00", "0.00", "0.00", "0.80", False, "EC 132/2023 + LC 214/2025", date(2030, 1, 1), date(2030, 12, 31), "ICMS e ISS passam a 80% das alíquotas previstas."),
            (2031, "TRANSICAO_ICMS_ISS", "0.00", "0.00", "0.00", "0.70", False, "EC 132/2023 + LC 214/2025", date(2031, 1, 1), date(2031, 12, 31), "ICMS e ISS passam a 70% das alíquotas previstas."),
            (2032, "TRANSICAO_ICMS_ISS", "0.00", "0.00", "0.00", "0.60", False, "EC 132/2023 + LC 214/2025", date(2032, 1, 1), date(2032, 12, 31), "ICMS e ISS passam a 60% das alíquotas previstas."),
            # 2033+ Pleno
            (2033, "TRANSICAO_ICMS_ISS", "0.00", "0.00", "0.00", "0.00", False, "EC 132/2023 + LC 214/2025", date(2033, 1, 1), None, "Regime pleno: IBS substitui integralmente ICMS e ISS."),
        ]
        for ano, trib, ref, apl, red, fat, disp, ato, vi, vf, obs in calendar_rows:
            db.add(
                IbsCbsRateCalendar(
                    tenant_id=tenant_id,
                    ano=ano,
                    esfera_ou_tributo=trib,
                    aliquota_referencia=Decimal(ref),
                    aliquota_aplicacao=Decimal(apl),
                    redutor_legal_pp=Decimal(red),
                    fator_transicao_vigente=Decimal(fat),
                    dispensa_recolhimento_2026=disp,
                    ato_legal=ato,
                    versao="2026.12",
                    fonte="LC 214/2025 + Res. SF 61/2026",
                    vigencia_inicio=vi,
                    vigencia_fim=vf,
                    observacoes=obs,
                )
            )
            inserted["calendar"] += 1

    # 2. CSTs oficiais base
    if db.query(IbsCbsCst).filter(IbsCbsCst.tenant_id == tenant_id).count() == 0:
        csts = [
            ("000", "Tributação integral", True, False, False),
            ("010", "Tributação com alíquotas uniformes", True, False, False),
            ("200", "Alíquota reduzida", True, True, False),
            ("400", "Isenção", False, False, False),
            ("410", "Imunidade e não incidência", False, False, False),
            ("510", "Diferimento", True, False, True),
            ("550", "Suspensão", False, False, False),
            ("620", "Tributação monofásica", True, False, False),
            ("800", "Transferência de crédito", False, False, False),
        ]
        for cod, desc, g_ibs, g_red, g_dif in csts:
            db.add(
                IbsCbsCst(
                    tenant_id=tenant_id,
                    codigo=cod,
                    descricao=desc,
                    exige_g_ibscbs=g_ibs,
                    exige_g_red=g_red,
                    exige_g_dif=g_dif,
                    versao="NT 2025.002 v1.61",
                    fonte="Portal NF-e",
                    vigencia_inicio=date(2026, 1, 1),
                )
            )
            inserted["cst"] += 1

    # 3. cClassTrib base (exemplos normativos)
    if db.query(IbsCbsClassTrib).filter(IbsCbsClassTrib.tenant_id == tenant_id).count() == 0:
        classtrib_rows = [
            ("000", "000001", "Situações tributadas integralmente pelo IBS e CBS", "LC 214/2025", None, "INTEGRAL", "0", "0", True),
            ("200", "200001", "Redução de 60% nas alíquotas (Anexos LC 214/2025)", "LC 214/2025 arts. 125/135/142", "Anexos IV/VIII/XI", "REDUZIDA", "60", "60", True),
            ("200", "200003", "Alíquota zero — Cesta básica / Anexo I / Art. 144 II", "LC 214/2025 arts. 125 e 144, II", "Anexo I / IV", "ZERO", "100", "100", False),
            ("400", "400001", "Isenção prevista em lei", "LC 214/2025", None, "ISENCAO", "100", "100", False),
            ("410", "410001", "Imunidade ou não incidência", "LC 214/2025", None, "IMUNIDADE", "100", "100", False),
            ("510", "510001", "Diferimento", "LC 214/2025", None, "DIFERIMENTO", "0", "0", False),
            ("550", "550001", "Suspensão", "LC 214/2025", None, "SUSPENSAO", "0", "0", False),
        ]
        for cst, cod, desc, disp, anexo, tipo, rcbs, ribs, cred in classtrib_rows:
            db.add(
                IbsCbsClassTrib(
                    tenant_id=tenant_id,
                    cst_codigo=cst,
                    codigo=cod,
                    descricao=desc,
                    dispositivo_legal=disp,
                    anexo=anexo,
                    tipo_aliquota=tipo,
                    perc_reducao_cbs=Decimal(rcbs),
                    perc_reducao_ibs=Decimal(ribs),
                    permite_credito=cred,
                    versao="NT 2025.002 v1.61",
                    fonte="Portal NF-e",
                    vigencia_inicio=date(2026, 1, 1),
                )
            )
            inserted["cclasstrib"] += 1

    # 4. Schema Version (NT 2025.002 v1.61)
    if db.query(IbsCbsSchemaVersion).filter(IbsCbsSchemaVersion.tenant_id == tenant_id).count() == 0:
        db.add(
            IbsCbsSchemaVersion(
                tenant_id=tenant_id,
                documento_modelo="NFE",
                nota_tecnica="NT 2025.002",
                versao_schema="v1.61",
                regra_validacao="W60-05 (vNFTot)",
                vigencia_homologacao=date(2026, 12, 9),
                vigencia_producao=date(2027, 4, 26),
                observacoes="Publicada em 09/12/2026; exigência automática W60-05 prevista para produção em 26/04/2027.",
            )
        )
        inserted["schemas"] += 1

    db.commit()
    return inserted
