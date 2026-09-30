"""
Benefit - API Principal
Sistema de gestión y analítica predictiva para gimnasios.
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.database import engine, Base
from app.routers import auth, socios, planes, membresias, asistencias, pagos, clases, gastos, ejercicios
from app.routers import configuracion, notificaciones

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: crea las tablas que no existan (create_all no modifica tablas existentes)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    # Shutdown
    await engine.dispose()


app = FastAPI(
    title="Benefit API",
    description="Sistema de gestión y analítica predictiva para gimnasios",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(auth.router, prefix="/api/auth", tags=["Autenticación"])
app.include_router(socios.router, prefix="/api/socios", tags=["Socios"])
app.include_router(planes.router, prefix="/api/planes", tags=["Planes"])
app.include_router(membresias.router, prefix="/api/membresias", tags=["Membresías"])
app.include_router(asistencias.router, prefix="/api/asistencias", tags=["Asistencias"])
app.include_router(pagos.router, prefix="/api/pagos", tags=["Pagos"])
app.include_router(clases.router, prefix="/api/clases", tags=["Clases"])
app.include_router(gastos.router, prefix="/api/gastos", tags=["Gastos"])
app.include_router(ejercicios.router, prefix="/api/ejercicios", tags=["Ejercicios y rutinas"])
app.include_router(configuracion.router, prefix="/api/configuracion", tags=["Configuración"])
app.include_router(notificaciones.router, prefix="/api/notificaciones", tags=["Notificaciones"])


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "benefit"}
