from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.database import get_db
from app.core.config import settings
from app.core.security import verify_password, get_password_hash, create_access_token, get_current_user
from app.models.usuario import Usuario
from app.models.taller import Taller
from app.schemas.auth import Token, UserRegisterCliente, UserRegisterTaller, UserOut, UserLogin, PushSubscriptionModel

from app.core.tenant import get_current_tenant

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/register/cliente", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register_cliente(user_in: UserRegisterCliente, db: AsyncSession = Depends(get_db)):
    # Check if email exists within active tenant
    current_tenant = get_current_tenant()
    result = await db.execute(
        select(Usuario).where(Usuario.email == user_in.email, Usuario.tenant_id == current_tenant)
    )
    if result.scalars().first():
        raise HTTPException(
            status_code=400,
            detail="El correo electrónico ya está registrado en este tenant."
        )
        
    db_user = Usuario(
        nombre=user_in.nombre,
        email=user_in.email,
        telefono=user_in.telefono,
        password_hash=get_password_hash(user_in.password),
        tipo="cliente",
        tenant_id=current_tenant
    )
    db.add(db_user)
    await db.commit()
    await db.refresh(db_user)
    return db_user

@router.post("/register/taller", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register_taller(taller_in: UserRegisterTaller, db: AsyncSession = Depends(get_db)):
    # Check if email exists within active tenant
    current_tenant = get_current_tenant()
    result = await db.execute(
        select(Usuario).where(Usuario.email == taller_in.email, Usuario.tenant_id == current_tenant)
    )
    if result.scalars().first():
        raise HTTPException(
            status_code=400,
            detail="El correo electrónico ya está registrado en este tenant."
        )
        
    # Create the user credentials
    db_user = Usuario(
        nombre=taller_in.nombre,
        email=taller_in.email,
        telefono=taller_in.telefono,
        password_hash=get_password_hash(taller_in.password),
        tipo="taller",
        tenant_id=current_tenant
    )
    db.add(db_user)
    await db.commit()
    await db.refresh(db_user)
    
    # Create the workshop profile matching the user id as workshop id (1:1 mapping)
    db_taller = Taller(
        id=db_user.id,  # Match workshop UUID to user UUID for simplicity
        tenant_id=current_tenant,
        nombre=taller_in.nombre,
        email=taller_in.email,
        telefono=taller_in.telefono,
        direccion=taller_in.direccion,
        latitud=taller_in.latitud,
        longitud=taller_in.longitud,
        especialidades=taller_in.especialidades,
        activo=True,
        rating=5.0
    )
    db.add(db_taller)
    await db.commit()
    
    # Create a default available technician so the workshop is immediately operational
    from app.models.tecnico import Tecnico
    db_tecnico = Tecnico(
        taller_id=db_taller.id,
        tenant_id=current_tenant,
        nombre=f"Mecánico de {taller_in.nombre}",
        telefono=taller_in.telefono,
        disponible=True,
        latitud=taller_in.latitud,
        longitud=taller_in.longitud
    )
    db.add(db_tecnico)
    await db.commit()
    
    return db_user

@router.post("/login", response_model=Token)
async def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db)
):
    # Retrieve user globally by email first (since email is unique globally in our database)
    result = await db.execute(
        select(Usuario).where(Usuario.email == form_data.username)
    )
    user = result.scalars().first()
    
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Correo o contraseña incorrectos."
        )
        
    # Cross-Tenant Login Scoping Check: If the client explicitly requested a tenant
    # (via X-Tenant-ID header or query parameter), it MUST match the user's database tenant.
    request_tenant = request.headers.get("X-Tenant-ID") or request.query_params.get("tenant_id")
    if request_tenant and request_tenant != user.tenant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El correo electrónico no está registrado en este inquilino."
        )
        
    # Dynamically set the active tenant context to this user's correct tenant
    from app.core.tenant import set_current_tenant
    set_current_tenant(user.tenant_id)
        
    access_token = create_access_token(
        subject=user.id, 
        user_type=user.tipo,
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user_type": user.tipo
    }

@router.post("/login-json", response_model=Token)
async def login_json(
    request: Request,
    user_in: UserLogin,
    db: AsyncSession = Depends(get_db)
):
    # Retrieve user globally by email first (since email is unique globally in our database)
    result = await db.execute(
        select(Usuario).where(Usuario.email == user_in.email)
    )
    user = result.scalars().first()
    
    if not user or not verify_password(user_in.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Correo o contraseña incorrectos."
        )
        
    # Cross-Tenant Login Scoping Check: If the client explicitly requested a tenant
    # (via X-Tenant-ID header or query parameter), it MUST match the user's database tenant.
    request_tenant = request.headers.get("X-Tenant-ID") or request.query_params.get("tenant_id")
    if request_tenant and request_tenant != user.tenant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El correo electrónico no está registrado en este inquilino."
        )
        
    # Dynamically set the active tenant context to this user's correct tenant
    from app.core.tenant import set_current_tenant
    set_current_tenant(user.tenant_id)
        
    access_token = create_access_token(
        subject=user.id, 
        user_type=user.tipo,
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user_type": user.tipo
    }

@router.post("/refresh", response_model=UserOut)
async def refresh(current_user: Usuario = Depends(get_current_user)):
    return current_user

@router.post("/push-subscription")
async def save_push_subscription(
    subscription: PushSubscriptionModel,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    current_user.push_subscription = subscription.model_dump()
    db.add(current_user)
    await db.commit()
    return {"status": "success", "message": "Suscripción guardada correctamente."}

