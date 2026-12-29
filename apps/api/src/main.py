import traceback
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi import HTTPException
from fastapi.staticfiles import StaticFiles
import os

from src.modules.auth.router import router as auth_router
from src.modules.tenants.router import router as tenants_router
from src.modules.fiscal.router import router as fiscal_router
from src.modules.ibscbs.apuracao_router import router as apuracao_assistida_router
from src.modules.ibscbs.homologation_router import router as homologacao_router
from src.modules.ibscbs.router import router as ibscbs_router
from src.modules.dashboards.router import router as dashboards_router
from src.modules.catalog.router import router as catalog_router
from src.modules.users.router import router as users_router
from src.modules.cnpj_public.router import router as cnpj_public_router
from src.modules.companies.router import router as companies_router
from src.modules.tax_benefits.router import router as tax_benefits_router
from src.modules.utils.router import router as utils_router
from src.modules.domains.cnae.router import router as cnae_domains_router
from src.modules.ncm.router import router as ncm_router
from src.modules.ncm_st.router import router as ncm_st_router
from src.modules.ncm_tipi.router import router as ncm_tipi_router
from src.modules.suppliers.router import router as suppliers_router
from src.modules.products.router import router as products_router
from src.modules.customers.router import router as customers_router
from src.modules.purchase_budgets.router import router as purchase_budgets_router
from src.modules.sales_budgets.router import router as sales_budgets_router
from src.modules.opportunity_kits.router import router as opportunity_kits_router
from src.modules.profiles.router import router as profiles_router
from src.modules.roles.router import router as roles_router
from src.modules.professionals.router import router as professionals_router
from src.modules.solution_analysis.router import router as solution_analysis_router
from src.modules.man_hours.router import router as man_hours_router
from src.modules.own_services.router import router as own_services_router
from src.modules.hst_services.router import router as hst_services_router
from src.modules.sales_proposals.router import router as sales_proposals_router
from src.modules.payment_methods.router import router as payment_methods_router
from src.modules.document_templates.router import router as document_templates_router
from src.modules.notifications.router import router as notifications_router
from src.modules.licitacoes.router import router as licitacoes_router
from src.modules.messaging.router import router as messaging_router
from src.modules.backup.router import router as backup_router
from src.modules.tax_recovery.router import router as tax_recovery_router
from src.modules.leads.router import router as leads_router
from src.modules.integrations.google.router import router as google_integrations_router
from src.modules.integrations.inside.router import router as inside_integrations_router
from src.modules.integrations.wars_lab.router import router as wars_lab_integrations_router
from src.modules.integrations.inside.scheduler import start_inside_sync_scheduler, stop_inside_sync_scheduler
from src.modules.marketing.router import router as marketing_router
from src.modules.backup.scheduler import start_backup_scheduler, stop_backup_scheduler
from src.modules.messaging.bounce_checker import start_email_bounce_scheduler, stop_email_bounce_scheduler

from contextlib import asynccontextmanager
from sqlalchemy.orm import configure_mappers

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Configurar todos os mappers do SQLAlchemy após importação de todos os roteadores/modelos
    try:
        configure_mappers()
    except Exception as map_err:
        print(f"[MAPPER WARNING] Error configuring ORM mappers: {map_err}")

    # Executar migrações do Alembic automaticamente ao iniciar a aplicação
    try:
        from alembic.config import Config
        from alembic import command
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        alembic_ini_path = os.path.join(root_dir, "alembic.ini")
        if os.path.exists(alembic_ini_path):
            alembic_cfg = Config(alembic_ini_path)
            command.upgrade(alembic_cfg, "head")
            print("[MIGRATION] Alembic migrations applied successfully.")
    except Exception as e:
        print(f"[MIGRATION WARNING] Error applying alembic migrations: {e}")

    # Inicializar o agendador de backups
    try:
        start_backup_scheduler()
    except Exception as sched_err:
        print(f"[BACKUP SCHEDULER WARNING] Error starting backup scheduler: {sched_err}")

    # Inicializar o agendador de sincronização automática Inside ERP (00:00 e 12:00)
    try:
        start_inside_sync_scheduler()
    except Exception as inside_sched_err:
        print(f"[INSIDE SCHEDULER WARNING] Error starting Inside ERP scheduler: {inside_sched_err}")

    # Inicializar o verificador IMAP de bounces de e-mail (a cada 2 minutos)
    try:
        start_email_bounce_scheduler()
    except Exception as bounce_err:
        print(f"[EMAIL BOUNCE SCHEDULER WARNING] Error starting bounce checker: {bounce_err}")

    yield

    try:
        stop_email_bounce_scheduler()
    except Exception:
        pass

    # Encerrar o agendador do Inside ERP
    try:
        stop_inside_sync_scheduler()
    except Exception as inside_close_err:
        print(f"[INSIDE SCHEDULER WARNING] Error stopping Inside ERP scheduler: {inside_close_err}")

    # Encerrar o agendador de backups
    try:
        stop_backup_scheduler()
    except Exception as sched_close_err:
        print(f"[BACKUP SCHEDULER WARNING] Error stopping backup scheduler: {sched_close_err}")


ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
]
env_origins = os.getenv("ALLOWED_ORIGINS")
if env_origins:
    ALLOWED_ORIGINS.extend([origin.strip() for origin in env_origins.split(",") if origin.strip()])

app = FastAPI(
    title="Cerberus - Sales Engine API",
    description="Backend Multi-Tenant Services",
    version="1.0.0",
    lifespan=lifespan,
)

class CachedStaticFiles(StaticFiles):
    """StaticFiles com cabeçalhos de Cache-Control para alta performance e cache de navegador."""
    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=2592000, stale-while-revalidate=86400"
        return response


# Servir arquivos estáticos (Uploads com Cache-Control)
os.makedirs("uploads", exist_ok=True)
app.mount("/uploads", CachedStaticFiles(directory="uploads"), name="uploads")

# CORS configuration — must be first middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["x-total-count", "X-Total-Count"],
)

# --------------------------------------------------------------------------- #
# Custom exception handlers — ensure CORS headers are present on all errors.  #
# FastAPI's default 422 handler can bypass CORSMiddleware on some ASGI stacks  #
# --------------------------------------------------------------------------- #

FIELD_LABELS = {
    "cnpj": "CNPJ",
    "razao_social": "Razão Social",
    "municipality_id": "Município",
    "state_id": "Estado (UF)",
    "regime_tributario": "Regime Tributário",
    "vigencia_inicio": "Início da Vigência",
    "cnae_codigo": "Código CNAE",
}

def _human_message(error: dict) -> str:
    loc = error.get("loc", [])
    field = loc[-1] if loc else "campo"
    label = FIELD_LABELS.get(str(field), str(field))
    msg = error.get("msg", "valor inválido")
    return f"{label}: {msg}"


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    messages = [_human_message(e) for e in errors]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": errors,                    # raw for programmatic use
            "mensagens": messages,               # human-readable PT-BR list
            "erro": "Dados inválidos ou incompletos. Verifique os campos: " + ", ".join(messages),
        },
        headers={"Access-Control-Allow-Origin": request.headers.get("origin", "*")},
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers={"Access-Control-Allow-Origin": request.headers.get("origin", "*")},
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    """Catch-all: garante CORS headers em erros 500 não tratados."""
    traceback.print_exc()
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": "Erro interno do servidor.",
            "erro": str(exc),
        },
        headers={
            "Access-Control-Allow-Origin": request.headers.get("origin", "*"),
            "Access-Control-Allow-Credentials": "true",
        },
    )


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "cerberus-api"}

# Authentication and Authorization
app.include_router(auth_router)

# Multi-Tenant Core Services
app.include_router(tenants_router)
app.include_router(fiscal_router)
app.include_router(apuracao_assistida_router)
app.include_router(homologacao_router)
app.include_router(ibscbs_router)
app.include_router(dashboards_router)
app.include_router(catalog_router)
app.include_router(users_router)
app.include_router(cnpj_public_router)
app.include_router(companies_router)
app.include_router(tax_benefits_router)
app.include_router(utils_router)
app.include_router(cnae_domains_router)
app.include_router(ncm_router)
app.include_router(ncm_st_router)
app.include_router(ncm_tipi_router)
app.include_router(suppliers_router)
app.include_router(products_router)
app.include_router(customers_router)
app.include_router(purchase_budgets_router)
app.include_router(sales_budgets_router)
app.include_router(opportunity_kits_router)
app.include_router(profiles_router)
app.include_router(roles_router)
app.include_router(professionals_router)
app.include_router(solution_analysis_router)
app.include_router(man_hours_router)
app.include_router(own_services_router)
app.include_router(hst_services_router)
app.include_router(sales_proposals_router)
app.include_router(payment_methods_router)
app.include_router(document_templates_router)
app.include_router(notifications_router)
app.include_router(licitacoes_router)
app.include_router(messaging_router)
app.include_router(backup_router)
app.include_router(tax_recovery_router)
app.include_router(leads_router)
app.include_router(google_integrations_router)
app.include_router(inside_integrations_router)
app.include_router(wars_lab_integrations_router)
app.include_router(marketing_router)

