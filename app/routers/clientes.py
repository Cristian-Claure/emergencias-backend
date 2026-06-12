from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from typing import List

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.usuario import Usuario
from app.models.vehiculo import Vehiculo
from app.models.taller import Taller
from app.schemas.cliente import VehiculoCreate, VehiculoOut, ClientePerfilUpdate, ClientePerfilOut
from app.schemas.taller import TallerOut

from app.core.tenant import get_current_tenant

router = APIRouter(prefix="/clientes", tags=["clientes"])

@router.get("/perfil", response_model=ClientePerfilOut)
async def get_perfil(
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    current_tenant = get_current_tenant()
    stmt = select(Usuario).where(Usuario.id == current_user.id, Usuario.tenant_id == current_tenant).options(
        selectinload(Usuario.vehiculos)
    )
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return user

@router.put("/perfil", response_model=ClientePerfilOut)
async def update_perfil(
    profile_in: ClientePerfilUpdate,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if profile_in.nombre is not None:
        current_user.nombre = profile_in.nombre
    if profile_in.telefono is not None:
        current_user.telefono = profile_in.telefono
        
    await db.commit()
    await db.refresh(current_user)
    
    # Reload with vehicles and tenant scope
    current_tenant = get_current_tenant()
    stmt = select(Usuario).where(Usuario.id == current_user.id, Usuario.tenant_id == current_tenant).options(
        selectinload(Usuario.vehiculos)
    )
    result = await db.execute(stmt)
    return result.scalar_one()

@router.post("/vehiculos", response_model=VehiculoOut, status_code=status.HTTP_201_CREATED)
async def add_vehiculo(
    vehiculo_in: VehiculoCreate,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Check if plate already registered within active tenant
    current_tenant = get_current_tenant()
    plate_res = await db.execute(
        select(Vehiculo).where(Vehiculo.placa == vehiculo_in.placa, Vehiculo.tenant_id == current_tenant)
    )
    if plate_res.scalars().first():
        raise HTTPException(
            status_code=400,
            detail="Un vehículo con esta placa ya está registrado."
        )
        
    db_vehiculo = Vehiculo(
        usuario_id=current_user.id,
        tenant_id=current_tenant,
        marca=vehiculo_in.marca,
        modelo=vehiculo_in.modelo,
        año=vehiculo_in.año,
        placa=vehiculo_in.placa,
        color=vehiculo_in.color
    )
    db.add(db_vehiculo)
    await db.commit()
    await db.refresh(db_vehiculo)
    return db_vehiculo

@router.get("/vehiculos", response_model=List[VehiculoOut])
async def list_vehiculos(
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    current_tenant = get_current_tenant()
    result = await db.execute(
        select(Vehiculo).where(Vehiculo.usuario_id == current_user.id, Vehiculo.tenant_id == current_tenant)
    )
    return result.scalars().all()

@router.get("/talleres", response_model=List[TallerOut])
async def list_talleres_para_cliente(
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Lists all active workshops within the active tenant, so that clients
    can manually select them.
    """
    from app.schemas.taller import TallerOut
    from app.models.tecnico import Tecnico
    from sqlalchemy.sql import func
    
    current_tenant = get_current_tenant()
    
    result = await db.execute(
        select(Taller).where(Taller.activo == True, Taller.tenant_id == current_tenant)
    )
    talleres = result.scalars().all()
    
    response = []
    for t in talleres:
        techs_res = await db.execute(
            select(Tecnico.disponible, func.count(Tecnico.id))
            .where(Tecnico.taller_id == t.id, Tecnico.tenant_id == current_tenant)
            .group_by(Tecnico.disponible)
        )
        techs_counts = {r[0]: r[1] for r in techs_res.all()}
        
        total = sum(techs_counts.values())
        disponibles = techs_counts.get(True, 0)
        
        t_out = TallerOut(
            id=str(t.id),
            nombre=t.nombre,
            email=t.email,
            telefono=t.telefono,
            direccion=t.direccion,
            latitud=t.latitud,
            longitud=t.longitud,
            especialidades=t.especialidades,
            comision_porcentaje=t.comision_porcentaje,
            activo=t.activo,
            rating=t.rating,
            total_tecnicos=total,
            tecnicos_disponibles=disponibles
        )
        response.append(t_out)
        
    return response


from pydantic import BaseModel

class DiagnosticChatRequest(BaseModel):
    message: str

@router.post("/chat-diagnostico")
async def chat_diagnostico(
    request: DiagnosticChatRequest,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Diagnostic chat endpoint that interacts with Gemini using client history context.
    """
    from app.models.incidente import Incidente
    from app.services.ia.diagnostico import gemini_diagnostico_service
    
    current_tenant = get_current_tenant()
    
    # Fetch user's incident history
    stmt = (
        select(Incidente)
        .where(
            Incidente.cliente_id == current_user.id,
            Incidente.tenant_id == current_tenant
        )
        .options(selectinload(Incidente.vehiculo))
        .order_by(Incidente.created_at.desc())
    )
    res = await db.execute(stmt)
    db_incidents = res.scalars().all()
    
    historial_list = []
    for inc in db_incidents:
        vehiculo_str = "Vehículo desconocido"
        if inc.vehiculo:
            vehiculo_str = f"{inc.vehiculo.marca} {inc.vehiculo.modelo} ({inc.vehiculo.color}) Placa: {inc.vehiculo.placa}"
        
        historial_list.append({
            "id": str(inc.id),
            "created_at": inc.created_at.strftime("%Y-%m-%d %H:%M") if inc.created_at else "Fecha desconocida",
            "vehiculo": vehiculo_str,
            "descripcion": inc.descripcion_texto or "",
            "tipo_problema": inc.tipo_problema,
            "prioridad": inc.prioridad,
            "estado": inc.estado
        })
        
    ai_response = await gemini_diagnostico_service.responder_consulta(
        mensaje_usuario=request.message,
        historial_incidentes=historial_list
    )
    return ai_response


