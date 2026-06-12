import sys
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings

# Adjust PostgreSQL URL for async driver if necessary
db_url = settings.DATABASE_URL
if db_url.startswith("postgresql://"):
    db_url = db_url.replace("postgresql://", "postgresql+asyncpg://")

# Create engine
engine = create_async_engine(
    db_url,
    echo=False,
    future=True,
    # SQLite doesn't support pool_pre_ping or connection pooling options in the same way
    **({"pool_pre_ping": True} if "postgresql" in db_url else {})
)

# Create async session factory
async_session_maker = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False
)

from fastapi import Request
from app.core.tenant import tenant_var

# Base class for models
class Base(DeclarativeBase):
    pass

# Dependency to get db session with tenant isolation
async def get_db(request: Request = None):
    tenant_id = None
    if request:
        # 1. Check custom X-Tenant-ID header
        header_tenant = request.headers.get("X-Tenant-ID")
        
        # 2. Extract tenant_id from JWT Authorization token if present
        token_tenant = None
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
            try:
                from jose import jwt
                from app.core.config import settings
                payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
                token_tenant = payload.get("tenant_id")
            except Exception:
                pass  # Ignore decode issues here; let get_current_user handle it
        
        # 3. Security Cross-Check: If both token and header are present, they MUST match.
        # If they don't, it is a cross-tenant spoofing attempt. We reject it with a 401 Unauthorized.
        if token_tenant and header_tenant and token_tenant != header_tenant:
            from fastapi import HTTPException
            raise HTTPException(status_code=401, detail="No se pudo validar las credenciales")
            
        # 4. Resolve final tenant ID: prefer token, then header, then query parameter
        tenant_id = token_tenant or header_tenant or request.query_params.get("tenant_id")
            
    # 5. Ultimate fallback: Default to 'auxilio-norte' to ensure the application never crashes
    if not tenant_id:
        tenant_id = "auxilio-norte"
    
    # Set context variable for this database session's life
    token = tenant_var.set(tenant_id)
    try:
        async with async_session_maker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()
    finally:
        # Reset context variable
        tenant_var.reset(token)

