import glob
import os
import re
import sqlite3
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from src.modules.ibscbs.models import IbsCbsClassTrib, IbsCbsCst

try:
    from engines.tax_engine.ibscbs_engine import _d, _r2
except ModuleNotFoundError:
    from src.modules.ibscbs.ibscbs_engine_core import _d, _r2


RTC_SQLITE_PATH = "/tmp/cerberus_rtc_official.db"
RTC_FLYWAY_DIR = os.path.join(os.path.dirname(__file__), "../../../rtc_flyway_sql")


def _rtc_url() -> str:
    return os.getenv("RTC_CALCULATOR_URL", "http://rtc-calculadora:8080/api/calculadora").rstrip("/")


def _version_key(path: str):
    name = os.path.basename(path)
    m = re.match(r"^[BV](\d+(?:_\d+)*)__", name)
    return tuple(int(x) for x in m.group(1).split("_")) if m else (0,)


def _ensure_rtc_sqlite() -> sqlite3.Connection:
    if not os.path.exists(RTC_SQLITE_PATH) or os.path.getsize(RTC_SQLITE_PATH) < 10240:
        tmp_path = RTC_SQLITE_PATH + ".building"
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        conn = sqlite3.connect(tmp_path)
        conn.execute("PRAGMA foreign_keys = OFF;")

        base_dir = os.path.abspath(RTC_FLYWAY_DIR)
        criacao = sorted(
            [p for p in glob.glob(os.path.join(base_dir, "criacao/*.sql")) if os.path.basename(p).startswith(("B", "V"))],
            key=_version_key,
        )
        manutencao = sorted(
            [p for p in glob.glob(os.path.join(base_dir, "manutencao/*.sql")) if os.path.basename(p).startswith("V")],
            key=_version_key,
        )
        for f in criacao + manutencao:
            with open(f, "r", encoding="utf-8") as fh:
                sql = re.sub(r"PRAGMA\s+foreign_keys\s*=\s*ON\s*;", "", fh.read(), flags=re.IGNORECASE)
            conn.executescript(sql)
        conn.commit()
        conn.close()
        os.replace(tmp_path, RTC_SQLITE_PATH)

    conn = sqlite3.connect(RTC_SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_rtc_status() -> Dict[str, Any]:
    url = _rtc_url()
    online_container = False
    try:
        r = httpx.get(f"{url}/dados-abertos/aliquota-uniao", timeout=2.0)
        online_container = r.status_code == 200
    except Exception:
        online_container = False

    versao_db = None
    data_db = None
    ncm_count = 0
    cclass_count = 0
    try:
        conn = _ensure_rtc_sqlite()
        row = conn.execute(
            "SELECT VRBD_VERSAO_BASE_DADO, VRBD_DATA FROM VERSAO_BASE_DADO ORDER BY VRBD_ID DESC LIMIT 1"
        ).fetchone()
        if row:
            versao_db = row["VRBD_VERSAO_BASE_DADO"]
            data_db = row["VRBD_DATA"]
        ncm_count = conn.execute("SELECT COUNT(*) FROM NCM").fetchone()[0]
        cclass_count = conn.execute("SELECT COUNT(*) FROM CLASSIFICACAO_TRIBUTARIA").fetchone()[0]
        conn.close()
    except Exception:
        pass

    return {
        "container_online": online_container,
        "modo": "CONTAINER_HTTP" if online_container else "BASE_OFICIAL_EMBARCADA",
        "url_configurada": url,
        "versao_base_rfb": versao_db,
        "data_base_rfb": data_db,
        "ncm_oficiais": ncm_count,
        "cclasstrib_oficiais": cclass_count,
    }


def sync_dados_abertos_to_cerberus(db: Session, tenant_id: str) -> Dict[str, Any]:
    """
    Sincroniza CSTs (SITUACAO_TRIBUTARIA) e cClassTribs (CLASSIFICACAO_TRIBUTARIA + PERCENTUAL_REDUCAO)
    da base oficial da Receita Federal (Calculadora RTC) para as tabelas do Cerberus.
    """
    conn = _ensure_rtc_sqlite()
    try:
        v_row = conn.execute(
            "SELECT VRBD_VERSAO_BASE_DADO FROM VERSAO_BASE_DADO ORDER BY VRBD_ID DESC LIMIT 1"
        ).fetchone()
        versao_rfb = v_row["VRBD_VERSAO_BASE_DADO"] if v_row else "RFB-RTC"

        # 1. CSTs
        cst_rows = conn.execute("SELECT * FROM SITUACAO_TRIBUTARIA").fetchall()
        existing_csts = {
            c.codigo: c
            for c in db.query(IbsCbsCst).filter(IbsCbsCst.tenant_id == tenant_id).all()
        }
        cst_ins = 0
        cst_upd = 0
        for r in cst_rows:
            cod = str(r["SITR_CD"]).strip()
            desc = str(r["SITR_DESCRICAO"]).strip()
            ind_ibscbs = bool(r["SITR_IND_GIBSCBS"])
            ind_red = bool(r["SITR_IND_GRED"])
            ind_dif = bool(r["SITR_IND_GDIF"])
            ind_mono = bool(r["SITR_IND_GIBSCBSMONO"])
            if cod in existing_csts:
                obj = existing_csts[cod]
                obj.descricao = desc[:300]
                obj.exige_g_ibscbs = ind_ibscbs
                obj.exige_g_red = ind_red
                obj.exige_g_dif = ind_dif
                obj.versao = versao_rfb
                obj.fonte = "RFB_CALCULADORA_RTC"
                cst_upd += 1
            else:
                db.add(
                    IbsCbsCst(
                        tenant_id=tenant_id,
                        codigo=cod,
                        descricao=desc[:300],
                        exige_g_ibscbs=ind_ibscbs,
                        exige_g_red=ind_red,
                        exige_g_dif=ind_dif,
                        versao=versao_rfb,
                        fonte="RFB_CALCULADORA_RTC",
                        vigencia_inicio=date(2026, 1, 1),
                    )
                )
                cst_ins += 1

        # 2. Percentuais de redução por CLTR_ID (TBTO 2=CBS, 1=IBS na RFB)
        red_map: Dict[int, Dict[str, Decimal]] = {}
        for pr in conn.execute("SELECT PERE_CLTR_ID, PERE_TBTO_ID, PERE_VALOR FROM PERCENTUAL_REDUCAO").fetchall():
            cid = int(pr["PERE_CLTR_ID"])
            entry = red_map.setdefault(cid, {"cbs": Decimal("0"), "ibs": Decimal("0")})
            if int(pr["PERE_TBTO_ID"]) == 2:
                entry["cbs"] = _d(pr["PERE_VALOR"])
            elif int(pr["PERE_TBTO_ID"]) == 1:
                entry["ibs"] = _d(pr["PERE_VALOR"])

        # 3. Classificações Tributárias (cClassTrib)
        cst_by_id = {int(r["SITR_ID"]): str(r["SITR_CD"]).strip() for r in cst_rows}
        cclass_rows = conn.execute("SELECT * FROM CLASSIFICACAO_TRIBUTARIA").fetchall()
        existing_cclass = {
            c.codigo: c
            for c in db.query(IbsCbsClassTrib).filter(IbsCbsClassTrib.tenant_id == tenant_id).all()
        }
        cc_ins = 0
        cc_upd = 0
        for r in cclass_rows:
            cod = str(r["CLTR_CD"]).strip()
            cst_cod = cst_by_id.get(int(r["CLTR_SITR_ID"]), "000")
            desc = str(r["CLTR_DESCRICAO"]).strip()[:500]
            reds = red_map.get(int(r["CLTR_ID"]), {"cbs": Decimal("0"), "ibs": Decimal("0")})
            anexo_txt = f"Anexo {r['CLTR_ANEXO']}" if r["CLTR_ANEXO"] else None
            perm_cred = bool(r["CLTR_IN_APROPRIACAO_CREDITOS_ADQUIRENTES_CBS"] or r["CLTR_IN_APROPRIACAO_CREDITOS_ADQUIRENTES_IBS"])
            if cod in existing_cclass:
                obj = existing_cclass[cod]
                obj.cst_codigo = cst_cod
                obj.descricao = desc
                obj.perc_reducao_cbs = reds["cbs"]
                obj.perc_reducao_ibs = reds["ibs"]
                obj.anexo = anexo_txt or obj.anexo
                obj.permite_credito = perm_cred
                obj.versao = versao_rfb
                obj.fonte = "RFB_CALCULADORA_RTC"
                cc_upd += 1
            else:
                db.add(
                    IbsCbsClassTrib(
                        tenant_id=tenant_id,
                        codigo=cod,
                        cst_codigo=cst_cod,
                        descricao=desc,
                        perc_reducao_cbs=reds["cbs"],
                        perc_reducao_ibs=reds["ibs"],
                        anexo=anexo_txt,
                        permite_credito=perm_cred,
                        versao=versao_rfb,
                        fonte="RFB_CALCULADORA_RTC",
                        vigencia_inicio=date(2026, 1, 1),
                    )
                )
                cc_ins += 1

        db.commit()
        return {
            "versao_base_rfb": versao_rfb,
            "cst_inseridos": cst_ins,
            "cst_atualizados": cst_upd,
            "cclasstrib_inseridos": cc_ins,
            "cclasstrib_atualizados": cc_upd,
        }
    finally:
        conn.close()


def lookup_ncm_nbs_oficial(ncm_codigo: Optional[str] = None, nbs_codigo: Optional[str] = None) -> Dict[str, Any]:
    conn = _ensure_rtc_sqlite()
    try:
        out: Dict[str, Any] = {
            "ncm_valido_rfb": None,
            "ncm_descricao_rfb": None,
            "nbs_valido_rfb": None,
            "nbs_descricao_rfb": None,
            "sujeito_imposto_seletivo": False,
            "aliquota_is_pct": 0.0,
            "anexos_lc214": [],
        }
        ncm_clean = re.sub(r"\D", "", ncm_codigo or "")
        if ncm_clean:
            row = conn.execute(
                "SELECT NCM_CD, NCM_DESCRICAO FROM NCM WHERE NCM_CD = ? LIMIT 1",
                (ncm_clean,),
            ).fetchone()
            if not row and len(ncm_clean) >= 4:
                # Try longest prefix
                for ln in (8, 6, 4, 2):
                    if len(ncm_clean) >= ln:
                        row = conn.execute(
                            "SELECT NCM_CD, NCM_DESCRICAO FROM NCM WHERE NCM_CD = ? LIMIT 1",
                            (ncm_clean[:ln],),
                        ).fetchone()
                        if row:
                            break
            out["ncm_valido_rfb"] = row is not None
            out["ncm_descricao_rfb"] = row["NCM_DESCRICAO"] if row else None

            # Check Imposto Seletivo (ALIQUOTA_AD_VALOREM_PRODUTO -> ALIQUOTA_AD_VALOREM)
            is_row = conn.execute(
                """
                SELECT av.AADV_VALOR
                FROM ALIQUOTA_AD_VALOREM_PRODUTO avp
                JOIN ALIQUOTA_AD_VALOREM av ON av.AADV_ID = avp.AAVP_AADV_ID
                WHERE avp.AAVP_NCM_CD = ?
                LIMIT 1
                """,
                (ncm_clean,),
            ).fetchone()
            if is_row:
                out["sujeito_imposto_seletivo"] = True
                out["aliquota_is_pct"] = float(is_row["AADV_VALOR"] or 0)

            # Check Anexos LC 214 (NCM_APLICAVEL -> ANEXO)
            anx_rows = conn.execute(
                """
                SELECT DISTINCT a.ANXO_NUMERO, a.ANXO_DESCRICAO
                FROM NCM_APLICAVEL na
                JOIN ANEXO a ON a.ANXO_ID = na.NCMA_ANXO_ID
                WHERE ? LIKE na.NCMA_NCM_CD || '%'
                LIMIT 5
                """,
                (ncm_clean,),
            ).fetchall()
            out["anexos_lc214"] = [
                {"anexo": r["ANXO_NUMERO"], "descricao": r["ANXO_DESCRICAO"]}
                for r in anx_rows
            ]

        nbs_clean = re.sub(r"\D", "", nbs_codigo or "")
        if nbs_clean:
            nrow = conn.execute(
                "SELECT NBS_CD, NBS_DESCRICAO FROM NBS WHERE NBS_CD = ? LIMIT 1",
                (nbs_clean,),
            ).fetchone()
            out["nbs_valido_rfb"] = nrow is not None
            out["nbs_descricao_rfb"] = nrow["NBS_DESCRICAO"] if nrow else None

        return out
    finally:
        conn.close()


def compare_item_with_rtc(
    base_calculo: Decimal,
    ano: int,
    cclasstrib_codigo: Optional[str],
    ncm_codigo: Optional[str],
    cerberus_cbs: Decimal,
    cerberus_ibs: Decimal,
) -> Dict[str, Any]:
    """
    Auditoria cruzada (Cerberus vs Referência Oficial Calculadora RTC RFB),
    calculando CBS, IBS e Imposto Seletivo a partir das tabelas oficiais da RFB.
    """
    conn = _ensure_rtc_sqlite()
    try:
        # Alíquotas padrão RFB por ano (2026 teste: CBS 0.9%, IBS 0.1%; 2027+: tabela referência)
        if ano <= 2026:
            cbs_ref_pct = Decimal("0.90")
            ibs_ref_pct = Decimal("0.10")
        elif ano == 2027:
            cbs_ref_pct = Decimal("10.40")
            ibs_ref_pct = Decimal("0.10")
        else:
            cbs_ref_pct = Decimal("8.80")
            ibs_ref_pct = Decimal("17.70")

        red_cbs = Decimal("0")
        red_ibs = Decimal("0")
        if cclasstrib_codigo:
            crow = conn.execute(
                "SELECT CLTR_ID FROM CLASSIFICACAO_TRIBUTARIA WHERE CLTR_CD = ? LIMIT 1",
                (cclasstrib_codigo,),
            ).fetchone()
            if crow:
                for pr in conn.execute(
                    "SELECT PERE_TBTO_ID, PERE_VALOR FROM PERCENTUAL_REDUCAO WHERE PERE_CLTR_ID = ?",
                    (crow["CLTR_ID"],),
                ).fetchall():
                    if int(pr["PERE_TBTO_ID"]) == 2:
                        red_cbs = _d(pr["PERE_VALOR"])
                    elif int(pr["PERE_TBTO_ID"]) == 1:
                        red_ibs = _d(pr["PERE_VALOR"])

        cbs_efet = cbs_ref_pct * (Decimal("1") - red_cbs / Decimal("100"))
        ibs_efet = ibs_ref_pct * (Decimal("1") - red_ibs / Decimal("100"))

        rtc_cbs = _r2(base_calculo * (cbs_efet / Decimal("100")))
        rtc_ibs = _r2(base_calculo * (ibs_efet / Decimal("100")))

        ncm_info = lookup_ncm_nbs_oficial(ncm_codigo=ncm_codigo)
        rtc_is = _r2(base_calculo * (_d(ncm_info["aliquota_is_pct"]) / Decimal("100"))) if ncm_info["sujeito_imposto_seletivo"] else Decimal("0.00")

        diff_cbs = _r2(abs(cerberus_cbs - rtc_cbs))
        diff_ibs = _r2(abs(cerberus_ibs - rtc_ibs))

        return {
            "fonte": "RFB_CALCULADORA_RTC",
            "rtc_cbs": float(rtc_cbs),
            "rtc_ibs": float(rtc_ibs),
            "rtc_imposto_seletivo": float(rtc_is),
            "diferenca_cbs": float(diff_cbs),
            "diferenca_ibs": float(diff_ibs),
            "conforme_rfb": diff_cbs <= Decimal("0.02") and diff_ibs <= Decimal("0.02"),
            "ncm_valido_rfb": ncm_info["ncm_valido_rfb"],
            "ncm_descricao_rfb": ncm_info["ncm_descricao_rfb"],
            "sujeito_imposto_seletivo": ncm_info["sujeito_imposto_seletivo"],
            "anexos_lc214": ncm_info["anexos_lc214"],
        }
    finally:
        conn.close()
