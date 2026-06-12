from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from typing import List

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.usuario import Usuario
from app.models.cotizacion import Cotizacion
from app.models.incidente import Incidente
from app.models.taller import Taller
from app.models.tecnico import Tecnico
from app.models.estado_log import EstadoLog
from app.schemas.cotizacion import CotizacionCreate, CotizacionOut
from app.services.notificaciones import notification_manager
from app.core.tenant import get_current_tenant

router = APIRouter(prefix="/cotizaciones", tags=["cotizaciones"])

@router.post("/", response_model=CotizacionOut, status_code=status.HTTP_201_CREATED)
async def crear_cotizacion(
    cot_in: CotizacionCreate,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Workshop submits a service quote for a specific incident.
    """
    if current_user.tipo != "taller":
        raise HTTPException(status_code=403, detail="Acceso denegado. Se requiere cuenta de taller.")

    current_tenant = get_current_tenant()

    # Validate incident exists and belongs to active tenant
    inc_res = await db.execute(
        select(Incidente).where(Incidente.id == cot_in.incidente_id, Incidente.tenant_id == current_tenant)
    )
    incidente = inc_res.scalar_one_or_none()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado.")

    # Create Cotizacion record
    db_cot = Cotizacion(
        tenant_id=current_tenant,
        incidente_id=cot_in.incidente_id,
        taller_id=current_user.id,
        monto=cot_in.monto,
        descripcion=cot_in.descripcion,
        tiempo_estimado=cot_in.tiempo_estimado,
        estado="pendiente"
    )
    db.add(db_cot)

    # Transition incident state to 'cotizado' to indicate offers have arrived
    old_estado = incidente.estado
    if incidente.estado in ["pendiente", "en_proceso"]:
        incidente.estado = "cotizado"
        db_log = EstadoLog(
            incidente_id=incidente.id,
            tenant_id=current_tenant,
            estado_anterior=old_estado,
            estado_nuevo="cotizado",
            nota=f"Nueva cotización recibida de taller: {current_user.nombre} por un monto de {cot_in.monto} BOB.",
            actor_id=current_user.id
        )
        db.add(db_log)

    await db.commit()
    await db.refresh(db_cot)

    # Notify client of the new quotation bid
    ws_msg = {
        "event": "nueva_cotizacion_recibida",
        "incidente_id": incidente.id,
        "cotizacion_id": db_cot.id,
        "monto": db_cot.monto,
        "taller_nombre": current_user.nombre
    }
    await notification_manager.broadcast_to_group(f"incidente_{incidente.id}", ws_msg, tenant_id=current_tenant)

    return db_cot

@router.get("/incidente/{incidente_id}", response_model=List[CotizacionOut])
async def list_cotizaciones_incidente(
    incidente_id: str,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Lists all quotes received for a specific incident.
    """
    current_tenant = get_current_tenant()

    # Validate incident first
    inc_res = await db.execute(
        select(Incidente).where(Incidente.id == incidente_id, Incidente.tenant_id == current_tenant)
    )
    incidente = inc_res.scalar_one_or_none()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado.")

    # Restrict to participants
    if current_user.tipo == "cliente" and incidente.cliente_id != current_user.id:
        raise HTTPException(status_code=403, detail="No tienes acceso a las cotizaciones de este incidente.")
    elif current_user.tipo == "taller" and incidente.taller_id != current_user.id:
        # If it's a workshop requesting, they should only see quotes they submitted themselves
        stmt = select(Cotizacion).where(
            Cotizacion.incidente_id == incidente_id,
            Cotizacion.taller_id == current_user.id,
            Cotizacion.tenant_id == current_tenant
        ).options(selectinload(Cotizacion.taller))
        res = await db.execute(stmt)
        return res.scalars().all()

    stmt = select(Cotizacion).where(
        Cotizacion.incidente_id == incidente_id,
        Cotizacion.tenant_id == current_tenant
    ).options(selectinload(Cotizacion.taller)).order_by(Cotizacion.monto.asc())
    
    res = await db.execute(stmt)
    return res.scalars().all()

@router.post("/{id}/aceptar", response_model=CotizacionOut)
async def aceptar_cotizacion(
    id: str,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Client accepts a quote. Marks quote as accepted, rejects others,
    assigns the workshop and technician, and transitions incident to 'en_camino'.
    """
    current_tenant = get_current_tenant()

    # Fetch quote with incident details
    cot_res = await db.execute(
        select(Cotizacion)
        .where(Cotizacion.id == id, Cotizacion.tenant_id == current_tenant)
        .options(selectinload(Cotizacion.taller))
    )
    cotizacion = cot_res.scalar_one_or_none()
    if not cotizacion:
        raise HTTPException(status_code=404, detail="Cotización no encontrada.")

    # Verify incident owner
    inc_res = await db.execute(
        select(Incidente).where(Incidente.id == cotizacion.incidente_id, Incidente.tenant_id == current_tenant)
    )
    incidente = inc_res.scalar_one_or_none()
    if not incidente or incidente.cliente_id != current_user.id:
        raise HTTPException(status_code=403, detail="Operación no permitida.")

    if cotizacion.estado != "pendiente":
        raise HTTPException(status_code=400, detail="Esta cotización ya fue procesada.")

    # 1. Update this quote to 'aceptado'
    cotizacion.estado = "aceptado"

    # 2. Reject all other quotes for this incident
    await db.execute(
        select(Cotizacion)
        .where(
            Cotizacion.incidente_id == incidente.id,
            Cotizacion.id != id,
            Cotizacion.tenant_id == current_tenant
        )
    )
    # Update other quotes
    other_quotes_res = await db.execute(
        select(Cotizacion).where(
            Cotizacion.incidente_id == incidente.id,
            Cotizacion.id != id,
            Cotizacion.tenant_id == current_tenant
        )
    )
    for other in other_quotes_res.scalars().all():
        other.estado = "rechazado"

    # 3. Find an available technician in the accepted workshop
    tech_res = await db.execute(
        select(Tecnico).where(
            Tecnico.taller_id == cotizacion.taller_id,
            Tecnico.disponible == True,
            Tecnico.tenant_id == current_tenant
        )
    )
    tecnico = tech_res.scalars().first()
    if not tecnico:
        # Leave tecnico_id as None and transition state to "sin_tecnico"
        old_estado = incidente.estado
        incidente.taller_id = cotizacion.taller_id
        incidente.tecnico_id = None
        incidente.estado = "sin_tecnico"
        incidente.monto_acordado = cotizacion.monto
        
        db_log = EstadoLog(
            incidente_id=incidente.id,
            tenant_id=current_tenant,
            estado_anterior=old_estado,
            estado_nuevo="sin_tecnico",
            nota=f"Cliente aceptó cotización de {cotizacion.taller.nombre}. No hay técnicos disponibles en el taller. Requiere asignación manual por admin.",
            actor_id=str(current_user.id)
        )
        db.add(db_log)
        await db.commit()
        
        # Notify admin via WebSocket
        ws_admin_msg = {
            "event": "incidente_sin_tecnico",
            "incidente_id": incidente.id,
            "taller_nombre": cotizacion.taller.nombre,
            "nota": "El incidente requiere asignación manual de técnico por falta de disponibilidad."
        }
        await notification_manager.broadcast_to_group("taller_broadcast", ws_admin_msg, tenant_id=current_tenant)
        
        return cotizacion

    # 4. Formally assign workshop & technician, and set state to 'en_camino'
    old_estado = incidente.estado
    incidente.taller_id = cotizacion.taller_id
    incidente.tecnico_id = tecnico.id
    incidente.estado = "en_camino"
    incidente.monto_acordado = cotizacion.monto

    # Set technician position to workshop position initially
    tecnico.latitud = cotizacion.taller.latitud
    tecnico.longitud = cotizacion.taller.longitud
    tecnico.disponible = False

    # 5. Save logs
    db_log = EstadoLog(
        incidente_id=incidente.id,
        tenant_id=current_tenant,
        estado_anterior=old_estado,
        estado_nuevo="en_camino",
        nota=f"Cliente aceptó la cotización de {cotizacion.taller.nombre}. Técnico {tecnico.nombre} en camino.",
        actor_id=current_user.id
    )
    db.add(db_log)
    await db.commit()

    # 6. WebSocket Notifications
    ws_msg = {
        "event": "cotizacion_aceptada",
        "incidente_id": incidente.id,
        "cotizacion_id": cotizacion.id,
        "taller_nombre": cotizacion.taller.nombre,
        "tecnico_nombre": tecnico.nombre,
        "estado": incidente.estado
    }
    await notification_manager.broadcast_to_group(f"incidente_{incidente.id}", ws_msg, tenant_id=current_tenant)
    await notification_manager.broadcast_to_group(f"taller_{cotizacion.taller_id}", {
        "event": "cotizacion_ganada",
        "incidente_id": incidente.id,
        "tecnico_id": tecnico.id
    }, tenant_id=current_tenant)

    return cotizacion

@router.post("/{id}/rechazar", response_model=CotizacionOut)
async def rechazar_cotizacion(
    id: str,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Client rejects a specific quote bid.
    """
    current_tenant = get_current_tenant()

    cot_res = await db.execute(
        select(Cotizacion).where(Cotizacion.id == id, Cotizacion.tenant_id == current_tenant)
    )
    cotizacion = cot_res.scalar_one_or_none()
    if not cotizacion:
        raise HTTPException(status_code=404, detail="Cotización no encontrada.")

    # Verify incident owner
    inc_res = await db.execute(
        select(Incidente).where(Incidente.id == cotizacion.incidente_id, Incidente.tenant_id == current_tenant)
    )
    incidente = inc_res.scalar_one_or_none()
    if not incidente or incidente.cliente_id != current_user.id:
        raise HTTPException(status_code=403, detail="Operación no permitida.")

    if cotizacion.estado != "pendiente":
        raise HTTPException(status_code=400, detail="Esta cotización ya fue procesada.")

    cotizacion.estado = "rechazado"
    
    db_log = EstadoLog(
        incidente_id=incidente.id,
        tenant_id=current_tenant,
        estado_anterior=None,
        estado_nuevo=incidente.estado,
        nota=f"Cliente rechazó cotización de taller ID: {cotizacion.taller_id}.",
        actor_id=current_user.id
    )
    db.add(db_log)
    await db.commit()

    return cotizacion
