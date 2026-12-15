import base64
import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.modules.companies.models import Company
from src.modules.ibscbs.apuracao_models import (
    IbsCbsAssistedDocument,
    IbsCbsAssistedEvent,
    IbsCbsAssistedGuide,
    IbsCbsAssistedGuideItem,
    IbsCbsConnectorConfig,
    IbsCbsOfficialFile,
    IbsCbsSyncJob,
)
from src.modules.ibscbs.apuracao_service import recalculate_document_conciliation, _digits

try:
    from engines.tax_engine.ibscbs_engine import _d, _r2
except ModuleNotFoundError:
    from src.modules.ibscbs.ibscbs_engine_core import _d, _r2


RFB_DAILY_LIMIT_PER_API = 4


def _xor_mask(raw: str, secret: str) -> str:
    """Ofuscação reversível local vinculada à SECRET_KEY para não armazenar segredos em claro."""
    key = hashlib.sha256(secret.encode("utf-8")).digest()
    data = raw.encode("utf-8")
    xored = bytes(b ^ key[i % len(key)] for i, b in enumerate(data))
    return "enc:" + base64.urlsafe_b64encode(xored).decode("ascii")


def _xor_unmask(masked: Optional[str], secret: str) -> Optional[str]:
    if not masked:
        return None
    if not masked.startswith("enc:"):
        return masked
    try:
        key = hashlib.sha256(secret.encode("utf-8")).digest()
        raw_bytes = base64.urlsafe_b64decode(masked[4:].encode("ascii"))
        plain = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw_bytes))
        return plain.decode("utf-8")
    except (UnicodeDecodeError, ValueError):
        return None


def _app_secret() -> str:
    return os.getenv("SECRET_KEY", "cerberus-ibscbs-connector-key")


def upsert_connector_config(
    db: Session,
    tenant_id: str,
    company_id: UUID,
    payload: Dict[str, Any],
    user_label: str,
) -> Dict[str, Any]:
    esfera = str(payload.get("esfera") or "RFB_CBS").upper()
    ambiente = str(payload.get("ambiente") or "HOMOLOGACAO").upper()
    if esfera not in ("RFB_CBS", "CGIBS_IBS"):
        raise HTTPException(status_code=400, detail="Esfera inválida. Use RFB_CBS ou CGIBS_IBS.")
    if ambiente not in ("HOMOLOGACAO", "PRODUCAO"):
        raise HTTPException(status_code=400, detail="Ambiente inválido. Use HOMOLOGACAO ou PRODUCAO.")

    cfg = (
        db.query(IbsCbsConnectorConfig)
        .filter(
            IbsCbsConnectorConfig.tenant_id == tenant_id,
            IbsCbsConnectorConfig.company_id == company_id,
            IbsCbsConnectorConfig.esfera == esfera,
            IbsCbsConnectorConfig.ambiente == ambiente,
        )
        .first()
    )
    if not cfg:
        cfg = IbsCbsConnectorConfig(
            tenant_id=tenant_id,
            company_id=company_id,
            esfera=esfera,
            ambiente=ambiente,
        )
        db.add(cfg)

    secret = _app_secret()
    if payload.get("cnpj_base") is not None:
        cfg.cnpj_base = _digits(str(payload["cnpj_base"]))[:8]
    if payload.get("client_id") is not None:
        cfg.client_id = str(payload["client_id"]).strip() or None
    if payload.get("client_secret"):
        cfg.client_secret_enc = _xor_mask(str(payload["client_secret"]).strip(), secret)
    if payload.get("token_contrib"):
        cfg.token_contrib_enc = _xor_mask(str(payload["token_contrib"]).strip(), secret)
    if payload.get("certificado_pfx_b64"):
        cfg.certificado_pfx_enc = _xor_mask(str(payload["certificado_pfx_b64"]).strip(), secret)
    if payload.get("certificado_senha"):
        cfg.certificado_senha_enc = _xor_mask(str(payload["certificado_senha"]).strip(), secret)
    if payload.get("ativo") is not None:
        cfg.ativo = bool(payload["ativo"])

    has_creds = bool(cfg.client_id and cfg.client_secret_enc)
    cfg.configuracao_pendente = not has_creds
    cfg.updated_by = user_label
    db.commit()
    db.refresh(cfg)

    return _serialize_connector_config(cfg)


def _serialize_connector_config(cfg: IbsCbsConnectorConfig) -> Dict[str, Any]:
    return {
        "id": str(cfg.id),
        "esfera": cfg.esfera,
        "ambiente": cfg.ambiente,
        "cnpj_base": cfg.cnpj_base,
        "client_id": cfg.client_id,
        "has_client_secret": bool(cfg.client_secret_enc),
        "has_token_contrib": bool(cfg.token_contrib_enc),
        "has_certificado_pfx": bool(cfg.certificado_pfx_enc),
        "ativo": cfg.ativo,
        "configuracao_pendente": cfg.configuracao_pendente,
        "ultimo_sucesso_em": cfg.ultimo_sucesso_em.isoformat() if cfg.ultimo_sucesso_em else None,
        "ultimo_erro": cfg.ultimo_erro,
    }


def list_connector_configs(db: Session, tenant_id: str, company_id: UUID) -> List[Dict[str, Any]]:
    rows = (
        db.query(IbsCbsConnectorConfig)
        .filter(
            IbsCbsConnectorConfig.tenant_id == tenant_id,
            IbsCbsConnectorConfig.company_id == company_id,
        )
        .all()
    )
    return [_serialize_connector_config(r) for r in rows]


def _parse_dt(val: Any) -> Optional[datetime]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val
    try:
        return datetime.fromisoformat(str(val).replace("Z", "+00:00"))
    except Exception:
        return None


def _parse_date(val: Any):
    if not val:
        return None
    dt = _parse_dt(val)
    if dt:
        return dt.date()
    try:
        from datetime import date
        return date.fromisoformat(str(val)[:10])
    except Exception:
        return None


def process_official_payload(
    db: Session,
    tenant_id: str,
    company_id: UUID,
    tributo_esfera: str,
    origem: str,
    payload: Dict[str, Any],
    arquivo_id: Optional[UUID] = None,
) -> Dict[str, Any]:
    """
    Processa retornos JSON oficiais da RFB (CBS) ou do CGIBS (IBS) de forma idempotente:
    - Movimentos (débitos, créditos a apropriar, disponível, apropriação, utilização, recolhimentos)
    - Guias (RAD e PCONT), preservando contagem única e composição multi-notas.
    - Eventos sem nota local vão para a Fila de Conciliação (assisted_document_id = NULL).
    """
    tributo = tributo_esfera.upper()
    movimentos = payload.get("movimentos") or payload.get("eventos") or payload.get("lancamentos") or []
    guias = payload.get("guias") or payload.get("pagamentos") or []

    docs_by_key: Dict[str, IbsCbsAssistedDocument] = {
        d.access_key: d
        for d in db.query(IbsCbsAssistedDocument)
        .filter(
            IbsCbsAssistedDocument.tenant_id == tenant_id,
            IbsCbsAssistedDocument.company_id == company_id,
        )
        .all()
    }

    touched_docs = set()
    ev_inseridos = 0
    ev_ignorados = 0
    fila_sem_vinculo = 0

    for m in movimentos:
        ident = str(m.get("identificadorOficial") or m.get("id") or m.get("identificador") or "").strip()
        if not ident:
            continue

        exists = (
            db.query(IbsCbsAssistedEvent.id)
            .filter(
                IbsCbsAssistedEvent.tenant_id == tenant_id,
                IbsCbsAssistedEvent.company_id == company_id,
                IbsCbsAssistedEvent.tributo_esfera == tributo,
                IbsCbsAssistedEvent.identificador_oficial == ident,
            )
            .first()
        )
        if exists:
            ev_ignorados += 1
            continue

        chave = _digits(m.get("chaveDFe") or m.get("chaveNFe") or m.get("access_key"))
        if len(chave) != 44:
            chave = None
        doc = docs_by_key.get(chave) if chave else None
        if not doc:
            fila_sem_vinculo += 1

        ev = IbsCbsAssistedEvent(
            tenant_id=tenant_id,
            company_id=company_id,
            assisted_document_id=doc.id if doc else None,
            access_key=chave,
            tributo_esfera=tributo,
            origem=origem,
            tipo_movimento=str(m.get("tipoMovimento") or m.get("tipo") or "DEBITO").upper(),
            competencia=m.get("competencia"),
            data_evento=_parse_dt(m.get("dataEvento") or m.get("data")),
            data_referencia_saldo=_parse_date(m.get("dataReferenciaSaldo") or m.get("dataReferencia")),
            valor=_r2(_d(m.get("valor"))),
            identificador_oficial=ident,
            arquivo_origem_id=arquivo_id,
            contraparte_cnpj=_digits(m.get("contraparteCnpj"))[:14] or None,
            contraparte_nome=m.get("contraparteNome"),
            payload_resumo=m,
        )
        db.add(ev)
        ev_inseridos += 1
        if doc:
            touched_docs.add(doc)

    guias_inseridas = 0
    for g in guias:
        g_ident = str(g.get("identificadorOficial") or g.get("numeroGuia") or g.get("id") or "").strip()
        if not g_ident:
            continue

        guide = (
            db.query(IbsCbsAssistedGuide)
            .filter(
                IbsCbsAssistedGuide.tenant_id == tenant_id,
                IbsCbsAssistedGuide.company_id == company_id,
                IbsCbsAssistedGuide.tributo_esfera == tributo,
                IbsCbsAssistedGuide.identificador_oficial == g_ident,
            )
            .first()
        )
        if not guide:
            guide = IbsCbsAssistedGuide(
                tenant_id=tenant_id,
                company_id=company_id,
                tributo_esfera=tributo,
                modalidade=str(g.get("modalidade") or "PCONT").upper(),
                numero_guia=g.get("numeroGuia") or g_ident,
                identificador_oficial=g_ident,
                competencia=g.get("competencia"),
                vencimento=_parse_date(g.get("vencimento")),
                valor_principal=_r2(_d(g.get("valorPrincipal"))),
                juros=_r2(_d(g.get("juros"))),
                multa=_r2(_d(g.get("multa"))),
                valor_total=_r2(_d(g.get("valorTotal") or g.get("valorPrincipal"))),
                data_arrecadacao=_parse_dt(g.get("dataArrecadacao")),
                status_guia=str(g.get("statusGuia") or ("PAGA_CONFIRMADA" if g.get("dataArrecadacao") else "AGUARDANDO_CONFIRMACAO")).upper(),
                arquivo_origem_id=arquivo_id,
            )
            db.add(guide)
            db.flush()
            guias_inseridas += 1

            for item in (g.get("composicao") or g.get("itens") or []):
                k = _digits(item.get("chaveDFe") or item.get("access_key"))
                d_ref = docs_by_key.get(k) if len(k) == 44 else None
                db.add(
                    IbsCbsAssistedGuideItem(
                        guide_id=guide.id,
                        assisted_document_id=d_ref.id if d_ref else None,
                        access_key=k if len(k) == 44 else None,
                        valor_vinculado=_r2(_d(item.get("valor"))),
                        perspectiva=str(item.get("perspectiva") or "CONTRIBUINTE").upper(),
                    )
                )
        else:
            if g.get("dataArrecadacao") and not guide.data_arrecadacao:
                guide.data_arrecadacao = _parse_dt(g.get("dataArrecadacao"))
            if g.get("statusGuia"):
                guide.status_guia = str(g["statusGuia"]).upper()

    db.flush()
    for doc in touched_docs:
        recalculate_document_conciliation(db, doc)

    return {
        "eventos_inseridos": ev_inseridos,
        "eventos_duplicados_ignorados": ev_ignorados,
        "fila_sem_vinculo": fila_sem_vinculo,
        "guias_inseridas": guias_inseridas,
        "notas_atualizadas": len(touched_docs),
    }


RFB_TOKEN_URLS = {
    "PRODUCAO": "https://api.receitafederal.gov.br/token",
    "HOMOLOGACAO": "https://h-api.receitafederal.gov.br/token",
}
RFB_API_BASE_URLS = {
    "PRODUCAO": "https://api.receitafederal.gov.br/apuracao-cbs/v2",
    "HOMOLOGACAO": "https://api.receitafederal.gov.br/prr-apuracao-cbs/v2",
}
RFB_OP_PATHS = {
    "DEBITOS": "debitos",
    "CREDITOS": "creditos",
    "PAGAMENTOS": "pagamentos",
    "RECOLHIMENTOS": "recolhimentos",
}


_RFB_TOKEN_CACHE: Dict[str, tuple] = {}


def _fetch_rfb_token(client_id: str, client_secret: str, ambiente: str) -> str:
    amb = ambiente.upper()
    cache_key = f"{amb}:{client_id}"
    cached = _RFB_TOKEN_CACHE.get(cache_key)
    if cached and cached[1] > time.monotonic():
        return cached[0]

    token_url = RFB_TOKEN_URLS.get(amb, RFB_TOKEN_URLS["PRODUCAO"])
    r = httpx.post(
        token_url,
        data={"grant_type": "client_credentials"},
        auth=(client_id, client_secret),
        timeout=12.0,
    )
    if r.status_code == 429:
        raise HTTPException(
            status_code=429,
            detail="Limite temporário de geração de tokens na Receita Federal atingido. Aguarde alguns minutos antes de tentar novamente.",
        )
    if r.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail=f"Falha na autenticação OAuth 2.0 RFB ({amb}): HTTP {r.status_code}.",
        )
    data = r.json() or {}
    tok = data.get("access_token")
    if not tok:
        raise HTTPException(status_code=502, detail="RFB não retornou access_token.")
    ttl = max(60, int(data.get("expires_in") or 3600) - 300)
    _RFB_TOKEN_CACHE[cache_key] = (tok, time.monotonic() + ttl)
    return tok


def trigger_rfb_sync(
    db: Session,
    tenant_id: str,
    company_id: UUID,
    operacao: str = "DEBITOS",
    ambiente: str = "PRODUCAO",
    user_label: str = "sistema",
) -> Dict[str, Any]:
    """
    Dispara/acompanha consulta assíncrona RFB (CBS) via OAuth 2.0 Client Credentials,
    respeitando o limite de 4 solicitações diárias por credencial e API.
    """
    amb = ambiente.upper()
    op = operacao.upper()
    cfg = (
        db.query(IbsCbsConnectorConfig)
        .filter(
            IbsCbsConnectorConfig.tenant_id == tenant_id,
            IbsCbsConnectorConfig.company_id == company_id,
            IbsCbsConnectorConfig.esfera == "RFB_CBS",
            IbsCbsConnectorConfig.ambiente == amb,
        )
        .first()
    )

    if not cfg or cfg.configuracao_pendente or not cfg.ativo:
        return {
            "job_id": None,
            "configuracao_pendente": True,
            "status": "CONFIGURACAO_PENDENTE",
            "mensagem": f"Credenciais OAuth 2.0 da Receita Federal (CBS - {amb}) ainda não configuradas/ativadas.",
        }

    client_secret = _xor_unmask(cfg.client_secret_enc, _app_secret())
    cnpj_base = _digits(cfg.cnpj_base)[:8]
    if not cfg.client_id or not client_secret or len(cnpj_base) != 8:
        return {
            "job_id": None,
            "configuracao_pendente": True,
            "status": "CONFIGURACAO_PENDENTE",
            "mensagem": "Client ID, Client Secret ou CNPJ-base (8 dígitos) incompleto.",
        }

    base_url = RFB_API_BASE_URLS.get(amb, RFB_API_BASE_URLS["PRODUCAO"])
    op_path = RFB_OP_PATHS.get(op, "debitos")

    # Reaproveita job em andamento se já tiver tíquete
    in_flight = (
        db.query(IbsCbsSyncJob)
        .filter(
            IbsCbsSyncJob.tenant_id == tenant_id,
            IbsCbsSyncJob.company_id == company_id,
            IbsCbsSyncJob.esfera == "RFB_CBS",
            IbsCbsSyncJob.ambiente == amb,
            IbsCbsSyncJob.operacao == op,
            IbsCbsSyncJob.status.in_(["PENDENTE", "PROCESSANDO"]),
        )
        .first()
    )

    if in_flight and (not in_flight.ticket_rfb or (in_flight.expira_em and in_flight.expira_em < datetime.now(timezone.utc))):
        in_flight.status = "FALHA"
        in_flight.mensagem_erro = "Solicitação anterior sem tíquete ou expirada (>48h) encerrada."
        db.flush()
        in_flight = None

    token = _fetch_rfb_token(cfg.client_id, client_secret, amb)
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    if in_flight and in_flight.ticket_rfb:
        sit_url = f"{base_url}/{op_path}/situacao/{in_flight.ticket_rfb}"
        try:
            sr = httpx.get(sit_url, headers=headers, timeout=15.0)
            if sr.status_code >= 400:
                err_txt = f"RFB situacao HTTP {sr.status_code}: {sr.text[:200]}"
                in_flight.status = "FALHA"
                in_flight.mensagem_erro = err_txt
                cfg.ultimo_erro = err_txt
                db.commit()
                return {"job_id": str(in_flight.id), "status": "FALHA", "mensagem": err_txt}
            if sr.status_code == 200:
                sdata = sr.json() if sr.text else {}
                dl_url = sdata.get("urlDownload") or sdata.get("url") or sdata.get("urlArquivo")
                if dl_url:
                    dr = httpx.get(dl_url, timeout=30.0)
                    dr.raise_for_status()
                    raw_text = dr.text
                    payload_json = dr.json()
                    sha = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
                    f_rec = IbsCbsOfficialFile(
                        tenant_id=tenant_id,
                        company_id=company_id,
                        sync_job_id=in_flight.id,
                        esfera="RFB_CBS",
                        origem="RFB_URL_ASSINADA",
                        nome_arquivo=f"rfb_{op_path}_{in_flight.ticket_rfb}.json",
                        sha256=sha,
                        tamanho_bytes=len(raw_text.encode("utf-8")),
                        conteudo_raw=raw_text,
                        status_processamento="PENDENTE",
                        importado_por=user_label,
                    )
                    db.add(f_rec)
                    db.flush()
                    res = process_official_payload(db, tenant_id, company_id, "CBS", "RFB_API", payload_json, f_rec.id)
                    f_rec.status_processamento = "PROCESSADO"
                    in_flight.status = "CONCLUIDA"
                    cfg.ultimo_sucesso_em = datetime.now(timezone.utc)
                    cfg.ultimo_erro = None
                    db.commit()
                    return {"job_id": str(in_flight.id), "status": "CONCLUIDA", "mensagem": "Retorno oficial RFB importado com sucesso.", **res}
                return {"job_id": str(in_flight.id), "reaproveitado": True, "status": "PROCESSANDO", "mensagem": f"Tíquete {in_flight.ticket_rfb} ainda em processamento na RFB."}
        except Exception as exc:
            cfg.ultimo_erro = str(exc)[:300]
            db.commit()
            return {"job_id": str(in_flight.id), "status": "PROCESSANDO", "mensagem": f"Aguardando RFB ({str(exc)[:120]})."}

    since_24h = datetime.now(timezone.utc) - timedelta(hours=24)
    recent_count = (
        db.query(IbsCbsSyncJob.id)
        .filter(
            IbsCbsSyncJob.tenant_id == tenant_id,
            IbsCbsSyncJob.company_id == company_id,
            IbsCbsSyncJob.esfera == "RFB_CBS",
            IbsCbsSyncJob.ambiente == amb,
            IbsCbsSyncJob.operacao == op,
            IbsCbsSyncJob.created_at >= since_24h,
            IbsCbsSyncJob.ticket_rfb.isnot(None),
        )
        .count()
    )
    if recent_count >= RFB_DAILY_LIMIT_PER_API:
        raise HTTPException(
            status_code=429,
            detail=f"Limite diário da RFB atingido ({RFB_DAILY_LIMIT_PER_API} solicitações/dia para {op}).",
        )

    now = datetime.now(timezone.utc)
    req_url = f"{base_url}/{op_path}/{cnpj_base}"
    job = IbsCbsSyncJob(
        tenant_id=tenant_id,
        company_id=company_id,
        esfera="RFB_CBS",
        ambiente=amb,
        operacao=op,
        status="PROCESSANDO",
        data_inicio_janela=now - timedelta(days=8),
        data_fim_janela=now,
        expira_em=now + timedelta(hours=48),
        iniciado_por=user_label,
    )
    db.add(job)
    db.flush()

    try:
        resp = httpx.post(req_url, headers=headers, json={}, timeout=15.0)
        if resp.status_code >= 400:
            err_txt = f"RFB retornou HTTP {resp.status_code}: {resp.text[:250]}"
            job.status = "FALHA"
            job.mensagem_erro = err_txt
            cfg.ultimo_erro = err_txt
            db.commit()
            return {"job_id": str(job.id), "status": "FALHA", "mensagem": err_txt}

        rdata = resp.json() if resp.text else {}
        ticket = rdata.get("tiqueteSolicitacao") or rdata.get("tiquete") or rdata.get("ticket") or rdata.get("idSolicitacao")
        if ticket:
            job.ticket_rfb = str(ticket)
            cfg.ultimo_sucesso_em = now
            cfg.ultimo_erro = None
            db.commit()
            tea = int(rdata.get("tEASegundos") or 0)
            if 0 < tea <= 8:
                time.sleep(min(tea + 1, 6))
                sit_url = f"{base_url}/{op_path}/situacao/{job.ticket_rfb}"
                try:
                    sr = httpx.get(sit_url, headers=headers, timeout=15.0)
                    if sr.status_code == 200:
                        sdata = sr.json() if sr.text else {}
                        dl_url = sdata.get("urlDownload") or sdata.get("url") or sdata.get("urlArquivo")
                        if dl_url:
                            dr = httpx.get(dl_url, timeout=30.0)
                            dr.raise_for_status()
                            raw_text = dr.text
                            payload_json = dr.json()
                            sha = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
                            f_rec = IbsCbsOfficialFile(
                                tenant_id=tenant_id,
                                company_id=company_id,
                                sync_job_id=job.id,
                                esfera="RFB_CBS",
                                origem="RFB_URL_ASSINADA",
                                nome_arquivo=f"rfb_{op_path}_{job.ticket_rfb}.json",
                                sha256=sha,
                                tamanho_bytes=len(raw_text.encode("utf-8")),
                                conteudo_raw=raw_text,
                                status_processamento="PENDENTE",
                                importado_por=user_label,
                            )
                            db.add(f_rec)
                            db.flush()
                            res = process_official_payload(db, tenant_id, company_id, "CBS", "RFB_API", payload_json, f_rec.id)
                            f_rec.status_processamento = "PROCESSADO"
                            job.status = "CONCLUIDA"
                            db.commit()
                            return {"job_id": str(job.id), "status": "CONCLUIDA", "ticket_rfb": job.ticket_rfb, "mensagem": "Retorno oficial RFB sincronizado com sucesso.", **res}
                except Exception:
                    pass
            return {"job_id": str(job.id), "status": "PROCESSANDO", "ticket_rfb": job.ticket_rfb, "mensagem": f"Solicitação aceita pela RFB (Tíquete {job.ticket_rfb}). Clique novamente em Atualizar Situação para baixar."}

        # Caso a RFB devolva dados síncronos diretamente
        raw_text = resp.text
        sha = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
        f_rec = IbsCbsOfficialFile(
            tenant_id=tenant_id,
            company_id=company_id,
            sync_job_id=job.id,
            esfera="RFB_CBS",
            origem="RFB_API",
            nome_arquivo=f"rfb_{op_path}_{now.strftime('%Y%m%d%H%M%S')}.json",
            sha256=sha,
            tamanho_bytes=len(raw_text.encode("utf-8")),
            conteudo_raw=raw_text,
            status_processamento="PENDENTE",
            importado_por=user_label,
        )
        db.add(f_rec)
        db.flush()
        res = process_official_payload(db, tenant_id, company_id, "CBS", "RFB_API", rdata if isinstance(rdata, dict) else {"movimentos": rdata}, f_rec.id)
        f_rec.status_processamento = "PROCESSADO"
        job.status = "CONCLUIDA"
        cfg.ultimo_sucesso_em = now
        cfg.ultimo_erro = None
        db.commit()
        return {"job_id": str(job.id), "status": "CONCLUIDA", "mensagem": "Dados oficiais RFB sincronizados com sucesso.", **res}
    except Exception as exc:
        err_txt = f"Falha ao consultar RFB ({req_url}): {str(exc)}"
        job.status = "FALHA"
        job.mensagem_erro = err_txt
        cfg.ultimo_erro = err_txt
        db.commit()
        return {"job_id": str(job.id), "status": "FALHA", "mensagem": err_txt}


def import_cgibs_manual_file(
    db: Session,
    tenant_id: str,
    company_id: UUID,
    filename: str,
    raw_content: str,
    user_label: str,
) -> Dict[str, Any]:
    """
    Valida e importa arquivo oficial da apuração do IBS obtido no Portal de Serviços do CGIBS,
    usando exatamente o mesmo processador idempotente da integração automática.
    """
    if len(raw_content.encode("utf-8")) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Arquivo excede o limite de 25 MB.")

    try:
        payload = json.loads(raw_content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Arquivo CGIBS inválido (JSON malformado): {exc}")

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Leiaute CGIBS inválido: esperado objeto JSON raiz.")

    comp = db.query(Company).filter(Company.id == company_id, Company.tenant_id == tenant_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Empresa não encontrada.")

    file_cnpj = _digits(payload.get("cnpj") or payload.get("cnpjContribuinte") or payload.get("cnpjBase"))
    comp_cnpj = _digits(comp.cnpj)
    if file_cnpj and len(file_cnpj) == 14 and file_cnpj != comp_cnpj:
        raise HTTPException(
            status_code=400,
            detail=f"CNPJ do arquivo ({file_cnpj}) não corresponde à empresa selecionada ({comp_cnpj}).",
        )
    if file_cnpj and len(file_cnpj) == 8 and file_cnpj != comp_cnpj[:8]:
        raise HTTPException(
            status_code=400,
            detail=f"CNPJ-base do arquivo ({file_cnpj}) não corresponde à empresa selecionada ({comp_cnpj[:8]}).",
        )

    sha = hashlib.sha256(raw_content.encode("utf-8")).hexdigest()
    f_rec = IbsCbsOfficialFile(
        tenant_id=tenant_id,
        company_id=company_id,
        esfera="CGIBS_IBS",
        origem="CGIBS_MANUAL",
        nome_arquivo=filename[:255],
        sha256=sha,
        tamanho_bytes=len(raw_content.encode("utf-8")),
        conteudo_raw=raw_content,
        status_processamento="PENDENTE",
        importado_por=user_label,
    )
    db.add(f_rec)
    db.flush()

    res = process_official_payload(
        db=db,
        tenant_id=tenant_id,
        company_id=company_id,
        tributo_esfera="IBS",
        origem="CGIBS_IMPORTACAO_MANUAL",
        payload=payload,
        arquivo_id=f_rec.id,
    )
    f_rec.status_processamento = "PROCESSADO"
    db.commit()
    return {"file_id": str(f_rec.id), "sha256": sha, **res}


def receive_cgibs_webhook_part(
    db: Session,
    tenant_id: str,
    company_id: UUID,
    ambiente: str,
    token_contrib: str,
    correlation_id: str,
    parte_numero: int,
    partes_esperadas: int,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Recebe notificação/parte fatiada do CGIBS (mesmo fora de ordem), valida tokenContrib
    e só marca o job como CONCLUIDA após todas as partes esperadas serem importadas.
    """
    cfg = (
        db.query(IbsCbsConnectorConfig)
        .filter(
            IbsCbsConnectorConfig.tenant_id == tenant_id,
            IbsCbsConnectorConfig.company_id == company_id,
            IbsCbsConnectorConfig.esfera == "CGIBS_IBS",
            IbsCbsConnectorConfig.ambiente == ambiente.upper(),
        )
        .first()
    )
    if not cfg or not cfg.token_contrib_enc:
        raise HTTPException(status_code=401, detail="Webhook CGIBS não configurado para esta empresa/ambiente.")
    expected_token = _xor_unmask(cfg.token_contrib_enc, _app_secret())
    if token_contrib != expected_token:
        raise HTTPException(status_code=401, detail="tokenContrib inválido.")

    job = (
        db.query(IbsCbsSyncJob)
        .filter(
            IbsCbsSyncJob.tenant_id == tenant_id,
            IbsCbsSyncJob.company_id == company_id,
            IbsCbsSyncJob.esfera == "CGIBS_IBS",
            IbsCbsSyncJob.correlation_id_cgibs == correlation_id,
        )
        .first()
    )
    if not job:
        job = IbsCbsSyncJob(
            tenant_id=tenant_id,
            company_id=company_id,
            esfera="CGIBS_IBS",
            ambiente=ambiente.upper(),
            operacao="ARQUIVO_CGIBS",
            correlation_id_cgibs=correlation_id,
            partes_esperadas=max(1, int(partes_esperadas)),
            parts_state={},
            status="PROCESSANDO",
        )
        db.add(job)
        db.flush()

    raw_str = json.dumps(payload, ensure_ascii=False)
    sha = hashlib.sha256(raw_str.encode("utf-8")).hexdigest()
    f_rec = IbsCbsOfficialFile(
        tenant_id=tenant_id,
        company_id=company_id,
        sync_job_id=job.id,
        esfera="CGIBS_IBS",
        origem="CGIBS_PARTE",
        nome_arquivo=f"cgibs_{correlation_id}_part_{parte_numero}.json",
        parte_numero=parte_numero,
        sha256=sha,
        tamanho_bytes=len(raw_str.encode("utf-8")),
        conteudo_raw=raw_str,
        status_processamento="PENDENTE",
    )
    db.add(f_rec)
    db.flush()

    res = process_official_payload(
        db=db,
        tenant_id=tenant_id,
        company_id=company_id,
        tributo_esfera="IBS",
        origem="CGIBS_WEBHOOK",
        payload=payload,
        arquivo_id=f_rec.id,
    )
    f_rec.status_processamento = "PROCESSADO"

    state = dict(job.parts_state or {})
    state[str(parte_numero)] = "IMPORTADA"
    job.parts_state = state
    job.partes_baixadas = len(state)
    job.partes_importadas = sum(1 for v in state.values() if v == "IMPORTADA")
    job.status = "CONCLUIDA" if job.partes_importadas >= job.partes_esperadas else "PROCESSANDO"
    if job.status == "CONCLUIDA":
        cfg.ultimo_sucesso_em = datetime.now(timezone.utc)
    db.commit()

    return {
        "job_id": str(job.id),
        "job_status": job.status,
        "partes_importadas": job.partes_importadas,
        "partes_esperadas": job.partes_esperadas,
        **res,
    }
