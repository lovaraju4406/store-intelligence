import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.storage.database     import init_db
from app.storage.redis_client import close_redis, set_pipeline_status, ping_redis
from app.config               import get_settings
from app.utils.logger         import get_logger
from app.api.routes.health    import router as health_router
from app.api.routes.metrics   import router as metrics_router
from app.api.routes.funnel    import router as funnel_router
from app.api.routes.events    import router as events_router
from app.api.routes.anomalies import router as anomalies_router

logger   = get_logger(__name__)
settings = get_settings()

def _print_banner():
    W = "\033[0m"; B = "\033[1m"; P = "\033[35m"; G = "\033[32m"; C = "\033[36m"; Y = "\033[33m"
    print(f"\n{B}{P}{'='*62}{W}")
    print(f"{B}{P}   STORE INTELLIGENCE SYSTEM  v1.0.0{W}")
    print(f"{B}{P}{'='*62}{W}")
    print(f"\n  {B}Store{W}   : {settings.store_id} — {settings.store_name}")
    print(f"  {B}Mode{W}    : {'SIMULATION' if settings.simulation_mode else 'VIDEO'}")
    print(f"  {B}Status{W}  : {G}✔  Running{W}\n")
    print(f"  {B}Open in browser:{W}")
    print(f"  {B}┌{'─'*52}┐{W}")
    print(f"  {B}│{W}  {C}Dashboard{W}   →  {Y}http://localhost:8000/dashboard{W}{B}  │{W}")
    print(f"  {B}│{W}  {C}API Docs{W}    →  {Y}http://localhost:8000/docs{W}{B}      │{W}")
    print(f"  {B}│{W}  {C}Health{W}      →  {Y}http://localhost:8000/health{W}{B}    │{W}")
    print(f"  {B}│{W}  {C}Metrics{W}     →  {Y}http://localhost:8000/metrics{W}{B}   │{W}")
    print(f"  {B}│{W}  {C}Funnel{W}      →  {Y}http://localhost:8000/funnel{W}{B}    │{W}")
    print(f"  {B}│{W}  {C}Events{W}      →  {Y}http://localhost:8000/events{W}{B}    │{W}")
    print(f"  {B}│{W}  {C}Anomalies{W}   →  {Y}http://localhost:8000/anomalies{W}{B} │{W}")
    print(f"  {B}└{'─'*52}┘{W}\n")

@asynccontextmanager
async def lifespan(app: FastAPI):
    _print_banner()
    try:
        await init_db()
        logger.info("Database initialized")
    except Exception as e:
        logger.error(f"Database init failed: {e}")

    redis_ok = await ping_redis()
    if redis_ok:
        logger.info("Redis connected")
        try:
            await set_pipeline_status("simulation" if settings.simulation_mode else "starting")
        except Exception: pass
    else:
        logger.warning("Redis not available — live counters disabled")

    try:
        from app.services.sales_loader import get_sales_summary
        sales = get_sales_summary()
        if sales["data_available"]:
            logger.info(f"POS data loaded — buyers:{sales['unique_buyers']} revenue:{sales['total_revenue']}")
        else:
            logger.warning("POS CSV not found in data/sales/")
    except Exception as e:
        logger.warning(f"POS load error: {e}")

    yield

    logger.info("Shutting down")
    try: await set_pipeline_status("stopped")
    except Exception: pass
    await close_redis()

app = FastAPI(
    title="Store Intelligence System",
    description="End-to-end store analytics from CCTV footage, event streaming, and POS data.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

@app.get("/dashboard", include_in_schema=False)
async def dashboard():
    path = os.path.join(static_dir, "dashboard.html")
    return FileResponse(path, media_type="text/html") if os.path.exists(path) else {"error": "dashboard.html not found in static/"}

app.include_router(health_router,    tags=["Health"])
app.include_router(metrics_router,   tags=["Metrics"])
app.include_router(funnel_router,    tags=["Funnel"])
app.include_router(events_router,    tags=["Events"])
app.include_router(anomalies_router, tags=["Anomalies"])

@app.get("/", tags=["Root"])
async def root():
    return {
        "system": "Store Intelligence System", "version": "1.0.0", "status": "running",
        "links": {
            "dashboard": "http://localhost:8000/dashboard",
            "docs":      "http://localhost:8000/docs",
            "health":    "http://localhost:8000/health",
            "metrics":   "http://localhost:8000/metrics",
            "funnel":    "http://localhost:8000/funnel",
            "events":    "http://localhost:8000/events",
            "anomalies": "http://localhost:8000/anomalies",
        }
    }