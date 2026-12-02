try:
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger
    HAS_APSCHEDULER = True
except ImportError:
    HAS_APSCHEDULER = False
    BackgroundScheduler = None
    CronTrigger = None

import traceback
from sqlalchemy.orm import Session
from src.core.database import SessionLocal
from src.modules.companies.models import CompanyInsideConfig
from src.modules.integrations.inside.service import InsideIntegrationService

inside_scheduler = BackgroundScheduler() if HAS_APSCHEDULER else None
INSIDE_SYNC_JOB_ID = "scheduled_inside_stelmat_sync"


def execute_scheduled_inside_sync():
    """
    Executa a sincronização automática diária (00:00 e 12:00) do estoque
    Stelmat (Empresa 01 - Estoque NOVOS) para todas as empresas com integração ativa.
    """
    print("[INSIDE SCHEDULER] Iniciando sincronização automática do estoque Stelmat (NOVOS)...")
    db: Session = SessionLocal()
    try:
        active_configs = db.query(CompanyInsideConfig).filter(
            CompanyInsideConfig.estoque_is_active == True,
            CompanyInsideConfig.estoque_base_url.isnot(None),
            CompanyInsideConfig.estoque_api_key.isnot(None),
        ).all()

        if not active_configs:
            print("[INSIDE SCHEDULER] Nenhuma empresa com integração Inside Estoque ativa no momento.")
            return

        for cfg in active_configs:
            try:
                res = InsideIntegrationService.sync_multi_stock_complete(
                    db=db,
                    company_id=cfg.company_id,
                    user_id=None,
                )
                stelmat_info = res.get("stelmat_novos", {})
                print(
                    f"[INSIDE SCHEDULER SUCCESS] Empresa {cfg.company_id}: "
                    f"Total ERP={stelmat_info.get('total_erp', 0)}, "
                    f"Vinculados={stelmat_info.get('vinculados', 0)}, "
                    f"Criados={stelmat_info.get('criados', 0)}"
                )
            except Exception as comp_err:
                print(f"[INSIDE SCHEDULER ERROR] Falha ao sincronizar empresa {cfg.company_id}: {comp_err}")
                traceback.print_exc()
    except Exception as e:
        print(f"[INSIDE SCHEDULER ERROR] Erro geral na sincronização agendada: {e}")
        traceback.print_exc()
    finally:
        db.close()


def start_inside_sync_scheduler():
    if not HAS_APSCHEDULER or inside_scheduler is None:
        print("[INSIDE SCHEDULER WARNING] APScheduler não disponível. Sincronização automática desativada.")
        return

    if not inside_scheduler.running:
        inside_scheduler.start()

    if inside_scheduler.get_job(INSIDE_SYNC_JOB_ID):
        inside_scheduler.remove_job(INSIDE_SYNC_JOB_ID)

    # Executa todos os dias às 00:00 e às 12:00
    trigger = CronTrigger(hour="0,12", minute="0")
    inside_scheduler.add_job(
        execute_scheduled_inside_sync,
        trigger=trigger,
        id=INSIDE_SYNC_JOB_ID,
        replace_existing=True,
        name="Sincronização Automática Inside ERP - Stelmat (Estoque Novos) 00:00 e 12:00",
    )
    print("[INSIDE SCHEDULER] Sincronização automática Inside ERP (Stelmat - Novos) agendada para 00:00 e 12:00.")


def stop_inside_sync_scheduler():
    if not HAS_APSCHEDULER or inside_scheduler is None:
        return
    if inside_scheduler.running:
        inside_scheduler.shutdown(wait=False)
        print("[INSIDE SCHEDULER] Scheduler do Inside ERP finalizado.")
