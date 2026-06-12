import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from sqladmin import Admin

from app.core.config import settings
from app.core.database import engine
from app.routers.auth import router as auth_router
from app.routers.clientes import router as clientes_router
from app.routers.incidentes import router as incidentes_router
from app.routers.talleres import router as talleres_router
from app.routers.pagos import router as pagos_router
from app.routers.websockets import router as websockets_router
from app.routers.cotizaciones import router as cotizaciones_router
from app.routers.reviews import router as reviews_router
from app.routers.kpis import router as kpis_router
from app.routers.tenants import router as tenants_router

from app.admin.views import (
    UsuarioAdmin,
    VehiculoAdmin,
    TallerAdmin,
    TecnicoAdmin,
    IncidenteAdmin,
    EvidenciaAdmin,
    EstadoLogAdmin,
    PagoAdmin,
    CotizacionAdmin,
    ReviewAdmin,
    SyncLogAdmin,
    TenantAdmin
)

from contextlib import asynccontextmanager
from app.core.database import Base, engine, async_session_maker
from sqlalchemy import select
from app.models.usuario import Usuario

@asynccontextmanager
async def lifespan(app: FastAPI):
    import os
    force_seed = os.environ.get("FORCE_SEED", "false").lower() == "true"
    
    if force_seed:
        print("FORCE_SEED is true. Dropping and seeding database...")
        from seed import seed_data
        await seed_data(drop=True)
    else:
        # 1. Crear tablas si no existen
        async with engine.begin() as conn:
            if "postgresql" in settings.DATABASE_URL:
                from sqlalchemy import text
                try:
                    await conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
                except Exception as e:
                    print(f"Advertencia: No se pudo habilitar PostGIS automáticamente: {e}")
            await conn.run_sync(Base.metadata.create_all)
        
        # 2. Si la base de datos está vacía, sembrar datos de prueba
        async with async_session_maker() as db:
            try:
                result = await db.execute(select(Usuario).limit(1))
                user = result.scalars().first()
                if not user:
                    print("Database is empty. Seeding initial data...")
                    from seed import seed_data
                    await seed_data(drop=False)
            except Exception as e:
                print(f"Error checking/seeding database on startup: {e}")
            
    yield

# Initialize FastAPI App
app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# Configure CORS for Angular PWA
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|.*-802405415251\..*\.run\.app)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ProxyHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            headers = dict(scope.get("headers", []))
            proto = headers.get(b"x-forwarded-proto", b"").decode("utf-8")
            if proto == "https":
                scope["scheme"] = "https" if scope["type"] == "http" else "wss"
        await self.app(scope, receive, send)

app.add_middleware(ProxyHeadersMiddleware)

from starlette.middleware.sessions import SessionMiddleware
app.add_middleware(SessionMiddleware, secret_key=settings.SQLADMIN_SECRET_KEY)

# Create static directories for uploads
static_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static"))
uploads_dir = os.path.join(static_dir, "uploads")
os.makedirs(uploads_dir, exist_ok=True)

# Mount static files to serve uploads locally (e.g. /static/uploads/...)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# Root landing page
@app.get("/", response_class=HTMLResponse, tags=["root"])
async def root():
    html_content = """
    <!DOCTYPE html>
    <html>
        <head>
            <title>API de Emergencias Vehiculares</title>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <style>
                body {
                    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
                    background-color: #0b0f19;
                    color: #f3f4f6;
                    margin: 0;
                    padding: 0;
                    display: flex;
                    justify-content: center;
                    align-items: center;
                    min-height: 100vh;
                }
                .container {
                    background-color: #111827;
                    border: 1px solid #1f2937;
                    border-radius: 16px;
                    padding: 40px;
                    max-width: 500px;
                    width: 90%;
                    text-align: center;
                    box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.5), 0 10px 10px -5px rgba(0, 0, 0, 0.4);
                }
                h1 {
                    color: #6366f1;
                    font-size: 2.2rem;
                    margin-bottom: 16px;
                    font-weight: 800;
                }
                p {
                    color: #9ca3af;
                    font-size: 1.05rem;
                    line-height: 1.6;
                    margin-bottom: 30px;
                }
                .links {
                    display: flex;
                    flex-direction: column;
                    gap: 12px;
                }
                .btn {
                    display: block;
                    background-color: #4f46e5;
                    color: white;
                    padding: 14px;
                    border-radius: 10px;
                    text-decoration: none;
                    font-weight: 700;
                    font-size: 1rem;
                    transition: background-color 0.2s, transform 0.1s;
                    box-shadow: 0 4px 6px -1px rgba(99, 102, 241, 0.2);
                }
                .btn:hover {
                    background-color: #4338ca;
                    transform: translateY(-1px);
                }
                .btn:active {
                    transform: translateY(0);
                }
                .btn-secondary {
                    background-color: #1f2937;
                    color: #d1d5db;
                    border: 1px solid #374151;
                    box-shadow: none;
                }
                .btn-secondary:hover {
                    background-color: #374151;
                    color: white;
                }
            </style>
        </head>
        <body>
            <div class="container">
                <h1>Emergencias Vehiculares</h1>
                <p>El backend del sistema de información se ha desplegado correctamente en Google Cloud Run.</p>
                <div class="links">
                    <a href="/admin" class="btn">Panel de Control (Admin)</a>
                    <a href="/docs" class="btn btn-secondary">Documentación Swagger (API Docs)</a>
                </div>
            </div>
        </body>
    </html>
    """
    return HTMLResponse(content=html_content)

# Health check endpoint
@app.get("/health", tags=["health"])
async def health_check():
    return {
        "status": "healthy",
        "project": settings.PROJECT_NAME,
        "database": "connected"  # Simple status
    }

# Include API Routers
app.include_router(auth_router, prefix=settings.API_V1_STR)
app.include_router(clientes_router, prefix=settings.API_V1_STR)
app.include_router(incidentes_router, prefix=settings.API_V1_STR)
app.include_router(talleres_router, prefix=settings.API_V1_STR)
app.include_router(pagos_router, prefix=settings.API_V1_STR)
app.include_router(cotizaciones_router, prefix=settings.API_V1_STR)
app.include_router(reviews_router, prefix=settings.API_V1_STR)
app.include_router(kpis_router, prefix=settings.API_V1_STR)
app.include_router(tenants_router, prefix=settings.API_V1_STR)
app.include_router(websockets_router)  # Mounted directly for websocket prefixing

from app.admin.auth import admin_auth

# Initialize SQLAdmin panel
admin = Admin(
    app=app,
    engine=engine,
    base_url="/admin",
    title=f"Admin - {settings.PROJECT_NAME}",
    authentication_backend=admin_auth
)

# Register administrative views
admin.add_view(UsuarioAdmin)
admin.add_view(VehiculoAdmin)
admin.add_view(TallerAdmin)
admin.add_view(TecnicoAdmin)
admin.add_view(IncidenteAdmin)
admin.add_view(EvidenciaAdmin)
admin.add_view(EstadoLogAdmin)
admin.add_view(PagoAdmin)
admin.add_view(CotizacionAdmin)
admin.add_view(ReviewAdmin)
admin.add_view(SyncLogAdmin)
admin.add_view(TenantAdmin)


print(f"FastAPI Application '{settings.PROJECT_NAME}' successfully configured.")
