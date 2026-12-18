"""PayShield API entry point."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from payshield.core.config import get_settings
from payshield.core.database import database_is_up
from payshield.risk.api import router as risk_router
from payshield.ieee.api import router as ieee_router
from payshield.risk.evidence_api import router as evidence_router
from payshield.risk.insights_api import router as insights_router
from payshield.returns.api import router as returns_router
from payshield.risk.rings_api import router as rings_router
from payshield.risk.pulse_api import router as pulse_router
from payshield.payments import models as payment_models  # noqa: F401  (registers the table)
from payshield.payments.api import router as payments_router
from payshield.chargebacks import models as chargeback_models  # noqa: F401  (registers the tables)
from payshield.chargebacks.api import router as chargebacks_router

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Tables are created and changed by Alembic migrations (scripts/migrate.py runs before the API starts).
    yield


app = FastAPI(
    title="PayShield API",
    description="Fraud decisions before payment, AI recovery after failure.",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["system"])
def health():
    db_ok = database_is_up()
    return {
        "service": settings.app_name,
        "status": "ok" if db_ok else "degraded",
        "database": "up" if db_ok else "down",
        "environment": settings.app_env,
    }


app.include_router(risk_router)
app.include_router(payments_router)
app.include_router(pulse_router)
app.include_router(rings_router)
app.include_router(chargebacks_router)
app.include_router(returns_router)
app.include_router(insights_router)
app.include_router(evidence_router)
app.include_router(ieee_router)
