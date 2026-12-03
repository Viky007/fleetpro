import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api.routes import (
    auth,
    bookings,
    customers,
    dashboard,
    drivers,
    expenses,
    fuel,
    maintenance,
    notifications,
    payments,
    pnl,
    reports,
    salaries,
    settings as settings_routes,
    uploads,
    vehicles,
)
from app.core.cache import invalidate_response_cache
from app.core.config import get_settings
from app.core.database import warm_connection_pools

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=warm_connection_pools, daemon=True).start()
    yield


app = FastAPI(
    title="FleetPro – Vehicle Fleet & Business Management System",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def cache_invalidation_middleware(request: Request, call_next):
    response = await call_next(request)
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and response.status_code < 400:
        invalidate_response_cache()
    return response


app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["Health"])
def health_check():
    return {"status": "ok", "app": settings.APP_NAME}


app.include_router(auth.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(vehicles.router, prefix="/api")
app.include_router(drivers.router, prefix="/api")
app.include_router(customers.router, prefix="/api")
app.include_router(bookings.router, prefix="/api")
app.include_router(payments.router, prefix="/api")
app.include_router(fuel.router, prefix="/api")
app.include_router(maintenance.router, prefix="/api")
app.include_router(salaries.router, prefix="/api")
app.include_router(expenses.router, prefix="/api")
app.include_router(pnl.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(notifications.router, prefix="/api")
app.include_router(settings_routes.router, prefix="/api")
app.include_router(uploads.router, prefix="/api")
