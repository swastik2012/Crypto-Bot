import warnings
import logging

# Suppress LangChain / Google GenAI Automatic Function Calling (AFC) SDK logger warning
warnings.filterwarnings("ignore", message=".*Direct use of automatic function calling.*")
warnings.filterwarnings("ignore", category=RuntimeWarning, message=".*ClientResponse.json.*")
try:
    from google.genai.models import Models, AsyncModels
    Models._logged_afc_warning = True
    AsyncModels._logged_afc_warning = True
except Exception:
    pass

logging.getLogger("google.genai").setLevel(logging.ERROR)
logging.getLogger("google_genai").setLevel(logging.ERROR)

import uvicorn
import time
from typing import Optional
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.config import settings
from backend.api.routes_auth import router as auth_router
from backend.api.routes_search import router as search_router
from backend.api.routes_paper import router as paper_router
from backend.api.routes_analysis import router as analysis_router
from backend.api.routes_learning import router as learning_router
from backend.api.websocket_stream import router as ws_router
from backend.services.auth_service import require_admin, require_authenticated_user
from backend.services.auto_scheduler import auto_scheduler
from backend.services.telemetry import telemetry_service

import os

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Only start background autonomous loop if NOT running in serverless environment
    is_serverless = os.environ.get("VERCEL") == "1" or os.environ.get("AWS_LAMBDA_FUNCTION_NAME") is not None
    if not is_serverless:
        auto_scheduler.start()
    yield
    if not is_serverless:
        auto_scheduler.stop()

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Multi-Agent AI Crypto Trading Assistant Backend with LangGraph Consensus Debate, 30-Minute Auto-Trading Loop, and Persistent Virtual Paper Engine.",
    lifespan=lifespan,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
)

# Strict Origin CORS Policy (no wildcard + credentials combination)
_allowed_origins = [o.strip() for o in (settings.ALLOWED_ORIGINS or "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response

# Include API Routers
app.include_router(auth_router)
app.include_router(search_router)
app.include_router(paper_router)
app.include_router(analysis_router)
app.include_router(learning_router)
app.include_router(ws_router)

# Autonomous 30-Minute Trading Engine Endpoints
@app.get("/api/auto-trader/status", dependencies=[Depends(require_authenticated_user)])
async def get_auto_trader_status():
    return auto_scheduler.get_status()

@app.post("/api/auto-trader/toggle", dependencies=[Depends(require_admin)])
async def toggle_auto_trader():
    is_active = auto_scheduler.toggle()
    return {"status": "success", "is_running": is_active, "state": auto_scheduler.get_status()}

@app.post("/api/auto-trader/trigger-now", dependencies=[Depends(require_admin)])
async def trigger_auto_trader_now():
    result = await auto_scheduler.trigger_cycle_now()
    return {"status": "success", "cycle_report": result}

@app.post("/api/auto-trader/reset-timer", dependencies=[Depends(require_admin)])
async def reset_auto_trader_timer():
    status = auto_scheduler.reset_timer()
    return {"status": "success", "state": status}

# Agent API Diagnostics & Telemetry Endpoints (Admin-Only: contains internal prompts & errors)
@app.get("/api/telemetry/logs", dependencies=[Depends(require_admin)])
async def get_telemetry_logs(limit: int = 100, provider: Optional[str] = None):
    logs = telemetry_service.get_logs(limit=limit, provider=provider)
    summary = telemetry_service.get_summary()
    return {"status": "success", "summary": summary, "logs": logs}

@app.get("/api/telemetry/summary", dependencies=[Depends(require_admin)])
async def get_telemetry_summary():
    return telemetry_service.get_summary()

@app.post("/api/telemetry/clear", dependencies=[Depends(require_admin)])
async def clear_telemetry_logs():
    telemetry_service.clear()
    return {"status": "success", "message": "Telemetry logs cleared"}

@app.get("/")
async def root():
    return {
        "status": "online",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "endpoints": {
            "fuzzy_search": "/api/search-symbol",
            "paper_trading_state": "/api/paper-trading/state",
            "paper_trading_order": "/api/paper-trading/order",
            "analyze_and_trade": "/api/analyze-and-trade",
            "auto_trader_status": "/api/auto-trader/status",
            "auto_trader_toggle": "/api/auto-trader/toggle",
            "auto_trader_trigger": "/api/auto-trader/trigger-now",
            "live_websocket": "/ws/live-stream",
            "docs": "/docs",
        },
    }

@app.get("/api/forex/rates")
async def get_forex_rates():
    from backend.services.symbol_resolver import symbol_resolver
    rates = symbol_resolver.refresh_live_forex_rates()
    return {
        "status": "success",
        "base": "USD",
        "rates": rates,
        "timestamp": time.time(),
    }

@app.get("/api/macro-calendar/status", dependencies=[Depends(require_authenticated_user)])
async def get_macro_calendar_status():
    """
    Real-Time Macroeconomic Event Circuit Breaker Status.
    Returns whether lockout is active, upcoming high-impact events (CPI, PPI, FOMC, NFP),
    and risk directives for automated trading.
    """
    from backend.services.macro_calendar_service import macro_calendar_service
    status = macro_calendar_service.check_circuit_breaker()
    return status.to_schema()

@app.get("/api/macro-calendar/events", dependencies=[Depends(require_authenticated_user)])
async def get_macro_calendar_events(limit: int = 10):
    """
    Upcoming institutional macroeconomic schedule.
    """
    from backend.services.macro_calendar_service import macro_calendar_service
    events = macro_calendar_service.get_upcoming_events(limit=limit)
    return [e.model_dump() if hasattr(e, "model_dump") else e.dict() for e in events]

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": settings.APP_NAME}

if __name__ == "__main__":
    uvicorn.run(
        "backend.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )
