import math
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from typing import List, Optional

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.usuario import Usuario
from app.models.taller import Taller
from app.models.tecnico import Tecnico
from app.models.incidente import Incidente
from app.models.estado_log import EstadoLog
from app.schemas.taller import TallerOut, TallerUpdate, TecnicoCreate, TecnicoOut, TecnicoUbicacionUpdate, TallerDisponibilidadUpdate
from app.schemas.incidente import IncidenteOut
from app.services.notificaciones import notification_manager
from app.services.maps import maps_service
from app.core.tenant import get_current_tenant

router = APIRouter(prefix="/talleres", tags=["talleres"])

from sqlalchemy.sql import func
from app.models.pago import Pago
from app.models.review import Review

@router.get("/dashboard")
async def get_taller_dashboard(
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Retorna las métricas, facturación, técnicos y reviews de un taller específico,
    restringido al tenant activo y usuario logueado.
    """
    if current_user.tipo != "taller":
        raise HTTPException(status_code=403, detail="Acceso denegado. Se requiere cuenta de taller.")
        
    taller_id = current_user.id
    current_tenant = get_current_tenant()
    
    # 1. Obtener detalles del Taller
    taller_res = await db.execute(
        select(Taller).where(Taller.id == taller_id, Taller.tenant_id == current_tenant)
    )
    taller = taller_res.scalar_one_or_none()
    if not taller:
        raise HTTPException(status_code=404, detail="Taller no encontrado.")
        
    # 2. Estadísticas de Incidentes
    inc_query = await db.execute(
        select(Incidente.estado, func.count(Incidente.id))
        .where(Incidente.taller_id == taller_id, Incidente.tenant_id == current_tenant)
        .group_by(Incidente.estado)
    )
    status_counts = {r[0]: r[1] for r in inc_query.all()}
    
    total_incidentes = sum(status_counts.values())
    incidentes_activos = sum([status_counts.get(st, 0) for st in ["en_proceso", "en_camino", "en_sitio", "cotizado"]])
    incidentes_completados = sum([status_counts.get(st, 0) for st in ["atendido", "pagado"]])
    incidentes_cancelados = status_counts.get("cancelado", 0)
    
    # 3. Ingresos (Facturación) de los incidentes atendidos por este taller
    billing_query = await db.execute(
        select(func.sum(Pago.monto_total), func.sum(Pago.comision_plataforma))
        .join(Incidente)
        .where(
            Incidente.taller_id == taller_id,
            Pago.estado == "completado",
            Pago.tenant_id == current_tenant
        )
    )
    billing_res = billing_query.first()
    total_facturado = round(float(billing_res[0] or 0.0), 2)
    total_comision = round(float(billing_res[1] or 0.0), 2)
    ingresos_netos = round(total_facturado - total_comision, 2)
    
    # 4. Técnicos del taller (Totales, Disponibles, Ocupados)
    techs_query = await db.execute(
        select(Tecnico.disponible, func.count(Tecnico.id))
        .where(Tecnico.taller_id == taller_id, Tecnico.tenant_id == current_tenant)
        .group_by(Tecnico.disponible)
    )
    techs_counts = {r[0]: r[1] for r in techs_query.all()}
    total_tecnicos = sum(techs_counts.values())
    tecnicos_disponibles = techs_counts.get(True, 0)
    tecnicos_ocupados = techs_counts.get(False, 0)
    
    # 5. Reviews de incidentes de este taller
    reviews_query = await db.execute(
        select(Review)
        .join(Incidente)
        .where(
            Incidente.taller_id == taller_id,
            Review.tenant_id == current_tenant
        )
        .order_by(Review.created_at.desc())
        .limit(5)
    )
    recent_reviews = reviews_query.scalars().all()
    reviews_list = [
        {
            "id": str(r.id),
            "calificacion": r.calificacion,
            "comentario": r.comentario,
            "created_at": r.created_at.isoformat() if r.created_at else None
        }
        for r in recent_reviews
    ]
    
    # 6. Incidentes recientes asignados
    recent_incidents_query = await db.execute(
        select(Incidente)
        .where(Incidente.taller_id == taller_id, Incidente.tenant_id == current_tenant)
        .options(
            selectinload(Incidente.cliente),
            selectinload(Incidente.vehiculo)
        )
        .order_by(Incidente.created_at.desc())
        .limit(5)
    )
    recent_incidents = recent_incidents_query.scalars().all()
    incidents_list = [
        {
            "id": str(inc.id),
            "cliente_nombre": inc.cliente.nombre if inc.cliente else "Desconocido",
            "vehiculo": f"{inc.vehiculo.marca} {inc.vehiculo.modelo} ({inc.vehiculo.placa})" if inc.vehiculo else "N/A",
            "estado": inc.estado,
            "tipo_problema": inc.tipo_problema,
            "prioridad": inc.prioridad,
            "created_at": inc.created_at.isoformat() if inc.created_at else None
        }
        for inc in recent_incidents
    ]
    
    return {
        "taller": {
            "id": str(taller.id),
            "nombre": taller.nombre,
            "email": taller.email,
            "telefono": taller.telefono,
            "direccion": taller.direccion,
            "rating": taller.rating,
            "activo": taller.activo,
            "especialidades": taller.especialidades
        },
        "kpis": {
            "total_incidentes": total_incidentes,
            "incidentes_activos": incidentes_activos,
            "incidentes_completados": incidentes_completados,
            "incidentes_cancelados": incidentes_cancelados,
            "facturacion_bruta": total_facturado,
            "comision_plataforma": total_comision,
            "ingresos_netos": ingresos_netos,
            "total_tecnicos": total_tecnicos,
            "tecnicos_disponibles": tecnicos_disponibles,
            "tecnicos_ocupados": tecnicos_ocupados
        },
        "recent_reviews": reviews_list,
        "recent_incidents": incidents_list
    }


@router.get("/solicitudes", response_model=List[IncidenteOut])
async def list_solicitudes(
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns:
    1. Pending incidents that match the workshop's specialties (for manual claim).
    2. Incidents already assigned to this workshop that are in progress.
    """
    if current_user.tipo != "taller":
        raise HTTPException(status_code=403, detail="Acceso denegado. Se requiere cuenta de taller.")
        
    taller_id = current_user.id
    current_tenant = get_current_tenant()
    
    taller_res = await db.execute(
        select(Taller).where(Taller.id == taller_id, Taller.tenant_id == current_tenant)
    )
    taller = taller_res.scalar_one_or_none()
    if not taller:
        raise HTTPException(status_code=404, detail="Taller no encontrado.")
        
    # Get assigned in-progress/en-route/en-site incidents within tenant
    assigned_stmt = select(Incidente).where(
        Incidente.taller_id == taller_id,
        Incidente.estado.in_(["en_proceso", "en_camino", "en_sitio", "cotizado"]),
        Incidente.tenant_id == current_tenant
    ).options(
        selectinload(Incidente.cliente),
        selectinload(Incidente.vehiculo),
        selectinload(Incidente.taller),
        selectinload(Incidente.tecnico),
        selectinload(Incidente.pagos)
    )
    res_assigned = await db.execute(assigned_stmt)
    assigned_incidents = res_assigned.scalars().all()
    
    # Get pending incidents within tenant
    pending_stmt = select(Incidente).where(
        Incidente.estado == "pendiente",
        Incidente.taller_id == None,
        Incidente.tenant_id == current_tenant
    ).options(
        selectinload(Incidente.cliente),
        selectinload(Incidente.vehiculo),
        selectinload(Incidente.taller),
        selectinload(Incidente.tecnico),
        selectinload(Incidente.pagos)
    )
    res_pending = await db.execute(pending_stmt)
    pending_incidents = res_pending.scalars().all()
    
    # Show ALL pending incidents to all workshops in the tenant.
    # Any workshop can bid competitively — specialty filtering was hiding
    # image-classified incidents (e.g. "choque") from workshops that didn't
    # list that specialty, even though the bidding system is open.
    return list(assigned_incidents) + list(pending_incidents)

@router.post("/solicitudes/{id}/aceptar", response_model=IncidenteOut)
async def aceptar_solicitud(
    id: str,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Claims/accepts a pending incident. Assigns the workshop and the first available technician.
    """
    if current_user.tipo != "taller":
        raise HTTPException(status_code=403, detail="Acceso denegado.")
        
    taller_id = current_user.id
    current_tenant = get_current_tenant()
    
    # Fetch incident within tenant
    inc_res = await db.execute(
        select(Incidente).where(Incidente.id == id, Incidente.tenant_id == current_tenant)
    )
    incidente = inc_res.scalar_one_or_none()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado.")
        
    if incidente.estado != "pendiente" or incidente.taller_id is not None:
        raise HTTPException(status_code=400, detail="Este incidente ya ha sido tomado o no está pendiente.")
        
    # Find available technician in this workshop and tenant
    tech_res = await db.execute(
        select(Tecnico).where(
            Tecnico.taller_id == taller_id,
            Tecnico.disponible == True,
            Tecnico.tenant_id == current_tenant
        )
    )
    tecnico = tech_res.scalars().first()
    if not tecnico:
        raise HTTPException(
            status_code=400,
            detail="No tienes técnicos disponibles para asignar en este momento."
        )
        
    # Assign
    tecnico.disponible = False
    
    # Fetch workshop coordinates within tenant
    taller_res = await db.execute(
        select(Taller).where(Taller.id == taller_id, Taller.tenant_id == current_tenant)
    )
    taller = taller_res.scalar_one()
    
    tecnico.latitud = taller.latitud
    tecnico.longitud = taller.longitud
    
    incidente.taller_id = taller_id
    incidente.tecnico_id = tecnico.id
    incidente.estado = "en_proceso"
    
    # Log trace
    db_log = EstadoLog(
        incidente_id=incidente.id,
        tenant_id=current_tenant,
        estado_anterior="pendiente",
        estado_nuevo="en_proceso",
        nota=f"Incidente aceptado manualmente por taller: {taller.nombre}. Técnico asignado: {tecnico.nombre}",
        actor_id=current_user.id
    )
    db.add(db_log)
    await db.commit()
    await db.refresh(incidente)
    
    # Eagerly load relationships before returning
    res_inc = await db.execute(
        select(Incidente)
        .where(Incidente.id == incidente.id)
        .options(
            selectinload(Incidente.cliente),
            selectinload(Incidente.vehiculo),
            selectinload(Incidente.taller),
            selectinload(Incidente.tecnico),
            selectinload(Incidente.pagos)
        )
    )
    incidente = res_inc.scalar_one()
    
    # Notify client via WebSocket
    ws_msg = {
        "event": "incidente_aceptado",
        "incidente": {
            "id": incidente.id,
            "estado": incidente.estado,
            "taller_nombre": taller.nombre,
            "taller_telefono": taller.telefono,
            "tecnico_nombre": tecnico.nombre,
            "tecnico_telefono": tecnico.telefono
        }
    }
    await notification_manager.broadcast_to_group(f"incidente_{incidente.id}", ws_msg, tenant_id=current_tenant)
    
    return incidente

@router.post("/solicitudes/{id}/rechazar", response_model=IncidenteOut)
async def rechazar_solicitud(
    id: str,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Rejects or drops an incident. Resets the incident back to pending status.
    """
    if current_user.tipo != "taller":
        raise HTTPException(status_code=403, detail="Acceso denegado.")
        
    current_tenant = get_current_tenant()
    
    inc_res = await db.execute(
        select(Incidente).where(Incidente.id == id, Incidente.tenant_id == current_tenant)
    )
    incidente = inc_res.scalar_one_or_none()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado.")
        
    # Can only reject if currently assigned to this workshop
    if incidente.taller_id != current_user.id:
        raise HTTPException(status_code=400, detail="Este incidente no está asignado a tu taller.")
        
    # Free the technician if assigned
    if incidente.tecnico_id:
        tech_res = await db.execute(
            select(Tecnico).where(Tecnico.id == incidente.tecnico_id, Tecnico.tenant_id == current_tenant)
        )
        tecnico = tech_res.scalar_one_or_none()
        if tecnico:
            tecnico.disponible = True
            
    # Reset incident properties to make it claimable again
    old_estado = incidente.estado
    incidente.taller_id = None
    incidente.tecnico_id = None
    incidente.estado = "pendiente"
    
    db_log = EstadoLog(
        incidente_id=incidente.id,
        tenant_id=current_tenant,
        estado_anterior=old_estado,
        estado_nuevo="pendiente",
        nota=f"El taller {current_user.nombre} declinó/rechazó el servicio. Reclasificado a pendiente.",
        actor_id=current_user.id
    )
    db.add(db_log)
    await db.commit()
    await db.refresh(incidente)
    
    # Eagerly load relationships before returning
    res_inc = await db.execute(
        select(Incidente)
        .where(Incidente.id == incidente.id)
        .options(
            selectinload(Incidente.cliente),
            selectinload(Incidente.vehiculo),
            selectinload(Incidente.taller),
            selectinload(Incidente.tecnico),
            selectinload(Incidente.pagos)
        )
    )
    incidente = res_inc.scalar_one()
    
    # Notify client of rejection (returns to waiting state)
    ws_msg = {
        "event": "incidente_declinado",
        "incidente": {
            "id": incidente.id,
            "estado": incidente.estado
        }
    }
    await notification_manager.broadcast_to_group(f"incidente_{incidente.id}", ws_msg, tenant_id=current_tenant)
    
    return incidente

@router.put("/servicio/{id}/estado", response_model=IncidenteOut)
async def update_servicio_estado(
    id: str,
    nuevo_estado: str,  # cotizado | en_camino | en_sitio | atendido | pagado | cancelado
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.tipo != "taller":
        raise HTTPException(status_code=403, detail="Acceso denegado.")
        
    current_tenant = get_current_tenant()
    
    inc_res = await db.execute(
        select(Incidente).where(Incidente.id == id, Incidente.tenant_id == current_tenant)
    )
    incidente = inc_res.scalar_one_or_none()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado.")
        
    if incidente.taller_id != current_user.id:
        raise HTTPException(status_code=400, detail="Este incidente no pertenece a tu taller.")
        
    # Strict State Machine Transition Validation
    transiciones_validas = {
        "pendiente": ["cotizado", "en_camino", "en_proceso", "cancelado"],
        "en_proceso": ["cotizado", "en_camino", "atendido", "cancelado"],
        "cotizado": ["en_camino", "atendido", "cancelado"],
        "en_camino": ["atendido", "en_sitio", "cancelado"],
        "en_sitio": ["atendido", "cancelado"],
        "sin_tecnico": ["en_camino", "en_proceso", "atendido", "cancelado"],
        "atendido": ["pagado"],
        "pagado": [],
        "cancelado": []
    }
    
    estado_actual = incidente.estado
    
    if estado_actual in ["pagado", "cancelado"]:
        raise HTTPException(
            status_code=400,
            detail=f"Transición de estado inválida: {estado_actual} → {nuevo_estado}"
        )
        
    permitidos = transiciones_validas.get(estado_actual, [])
    if nuevo_estado not in permitidos:
        raise HTTPException(
            status_code=400,
            detail=f"Transición de estado inválida: {estado_actual} → {nuevo_estado}"
        )
        
    old_estado = estado_actual
    incidente.estado = nuevo_estado
    
    # Free the technician if completed or cancelled
    if nuevo_estado in ["atendido", "pagado", "cancelado"] and incidente.tecnico_id:
        tech_res = await db.execute(
            select(Tecnico).where(Tecnico.id == incidente.tecnico_id, Tecnico.tenant_id == current_tenant)
        )
        tecnico = tech_res.scalar_one_or_none()
        if tecnico:
            tecnico.disponible = True
            
    # Save log
    db_log = EstadoLog(
        incidente_id=incidente.id,
        tenant_id=current_tenant,
        estado_anterior=old_estado,
        estado_nuevo=nuevo_estado,
        nota=f"Estado de servicio actualizado por el taller a: {nuevo_estado}.",
        actor_id=current_user.id
    )
    db.add(db_log)
    await db.commit()
    await db.refresh(incidente)
    
    # Eagerly load relationships before returning
    res_inc = await db.execute(
        select(Incidente)
        .where(Incidente.id == incidente.id)
        .options(
            selectinload(Incidente.cliente),
            selectinload(Incidente.vehiculo),
            selectinload(Incidente.taller),
            selectinload(Incidente.tecnico),
            selectinload(Incidente.pagos)
        )
    )
    incidente = res_inc.scalar_one()
    
    # Notify client of state change
    ws_msg = {
        "event": f"incidente_estado_actualizado",
        "incidente": {
            "id": incidente.id,
            "estado": incidente.estado
        }
    }
    await notification_manager.broadcast_to_group(f"incidente_{incidente.id}", ws_msg, tenant_id=current_tenant)
    
    return incidente

@router.get("/historial", response_model=List[IncidenteOut])
async def list_historial(
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.tipo != "taller":
        raise HTTPException(status_code=403, detail="Acceso denegado.")
        
    current_tenant = get_current_tenant()
    
    stmt = select(Incidente).where(
        Incidente.taller_id == current_user.id,
        Incidente.estado.in_(["atendido", "pagado", "cancelado"]),
        Incidente.tenant_id == current_tenant
    ).options(
        selectinload(Incidente.cliente),
        selectinload(Incidente.vehiculo),
        selectinload(Incidente.taller),
        selectinload(Incidente.tecnico),
        selectinload(Incidente.pagos)
    ).order_by(Incidente.created_at.desc())
    
    res = await db.execute(stmt)
    return res.scalars().all()

@router.put("/disponibilidad")
async def update_disponibilidad(
    disp: TallerDisponibilidadUpdate,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.tipo != "taller":
        raise HTTPException(status_code=403, detail="Acceso denegado.")
        
    current_tenant = get_current_tenant()
    
    taller_res = await db.execute(
        select(Taller).where(Taller.id == current_user.id, Taller.tenant_id == current_tenant)
    )
    taller = taller_res.scalar_one()
    taller.activo = disp.activo
    await db.commit()
    return {"status": "success", "activo": taller.activo}

@router.put("/tecnico/{id}/ubicacion")
async def update_tecnico_ubicacion(
    id: str,
    coords: TecnicoUbicacionUpdate,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Technician updates their GPS location in real-time.
    If they are currently working on an active incident,
    broadcast their new location and dynamic ETA to the tracking client.
    """
    current_tenant = get_current_tenant()
    
    # Fetch technician within tenant
    tech_res = await db.execute(
        select(Tecnico).where(Tecnico.id == id, Tecnico.tenant_id == current_tenant)
    )
    tecnico = tech_res.scalar_one_or_none()
    if not tecnico:
        raise HTTPException(status_code=404, detail="Técnico no encontrado.")
        
    # Update coordinates
    tecnico.latitud = coords.latitud
    tecnico.longitud = coords.longitud
    await db.commit()
    
    # Find if technician is assigned to an active 'en_proceso' / 'en_camino' / 'en_sitio' incident
    inc_res = await db.execute(select(Incidente).where(
        Incidente.tecnico_id == tecnico.id,
        Incidente.estado.in_(["en_proceso", "en_camino", "en_sitio"]),
        Incidente.tenant_id == current_tenant
    ))
    incidente = inc_res.scalar_one_or_none()
    
    if incidente:
        # Calculate distance in meters using Haversine formula
        lat1, lon1 = tecnico.latitud, tecnico.longitud
        lat2, lon2 = incidente.latitud, incidente.longitud
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = (math.sin(dlat / 2) ** 2 +
             math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
             math.sin(dlon / 2) ** 2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        distance_meters = 6371000 * c

        if distance_meters <= 200:
            # Auto-arrive transition!
            old_estado = incidente.estado
            incidente.estado = "atendido"
            tecnico.disponible = True
            
            db_log = EstadoLog(
                incidente_id=incidente.id,
                tenant_id=current_tenant,
                estado_anterior=old_estado,
                estado_nuevo="atendido",
                nota=f"Auto-arribo GPRS por proximidad ({int(distance_meters)}m). Técnico llegó al destino.",
                actor_id=str(tecnico.id)
            )
            db.add(db_log)
            await db.commit()
            
            # Broadcast state update to both client and workshop
            ws_state_msg = {
                "event": "estado_actualizado",
                "incidente_id": incidente.id,
                "nuevo_estado": "atendido",
                "nota": "Técnico en sitio (Auto-Arribo GPRS)"
            }
            await notification_manager.broadcast_to_group(
                f"incidente_{incidente.id}", ws_state_msg, tenant_id=current_tenant
            )
            await notification_manager.broadcast_to_group(
                "taller_broadcast", ws_state_msg, tenant_id=current_tenant
            )
        else:
            # Calculate driving ETA via Google Routes or math fallback
            route = await maps_service.get_route_eta(
                origin_lat=tecnico.latitud,
                origin_lng=tecnico.longitud,
                dest_lat=incidente.latitud,
                dest_lng=incidente.longitud
            )
            duration_sec = route.get("duracion_segundos", 0.0)
            eta_minutos = int(math.ceil(duration_sec / 60.0))
            
            # Broadcast real-time location event to client via WebSockets with tenant context
            ws_msg = {
                "event": "ubicacion_tecnico_actualizada",
                "incidente_id": incidente.id,
                "tecnico_id": tecnico.id,
                "latitud": tecnico.latitud,
                "longitud": tecnico.longitud,
                "eta_minutos": eta_minutos,
                "points": route.get("points", [])  # Returns simulated routing polyline points
            }
            await notification_manager.broadcast_to_group(
                f"incidente_{incidente.id}", ws_msg, tenant_id=current_tenant
            )
        
    return {"status": "success", "latitud": tecnico.latitud, "longitud": tecnico.longitud}

@router.post("/tecnicos", response_model=TecnicoOut, status_code=201)
async def add_tecnico(
    tech_in: TecnicoCreate,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.tipo not in ["taller", "admin"]:
        raise HTTPException(status_code=403, detail="Acceso denegado.")
        
    current_tenant = get_current_tenant()
    
    taller_id = current_user.id
    if current_user.tipo == "admin":
        if not tech_in.taller_id:
            raise HTTPException(status_code=400, detail="taller_id es requerido para administradores.")
        taller_id = tech_in.taller_id
        
    db_tech = Tecnico(
        taller_id=taller_id,
        tenant_id=current_tenant,
        nombre=tech_in.nombre,
        telefono=tech_in.telefono,
        disponible=tech_in.disponible
    )
    db.add(db_tech)
    await db.commit()
    await db.refresh(db_tech)
    return db_tech

@router.get("/tecnicos", response_model=List[TecnicoOut])
async def list_tecnicos(
    taller_id: Optional[str] = None,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.tipo not in ["taller", "admin"]:
        raise HTTPException(status_code=403, detail="Acceso denegado.")
        
    current_tenant = get_current_tenant()
    
    if current_user.tipo == "admin":
        if taller_id:
            stmt = select(Tecnico).where(Tecnico.taller_id == taller_id, Tecnico.tenant_id == current_tenant)
        else:
            stmt = select(Tecnico).where(Tecnico.tenant_id == current_tenant)
    else:
        stmt = select(Tecnico).where(Tecnico.taller_id == current_user.id, Tecnico.tenant_id == current_tenant)
        
    res = await db.execute(stmt)
    return res.scalars().all()

@router.delete("/tecnicos/{id}", status_code=204)
async def delete_tecnico(
    id: str,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.tipo not in ["taller", "admin"]:
        raise HTTPException(status_code=403, detail="Acceso denegado.")
    current_tenant = get_current_tenant()
    
    if current_user.tipo == "admin":
        tech_res = await db.execute(
            select(Tecnico).where(Tecnico.id == id, Tecnico.tenant_id == current_tenant)
        )
    else:
        tech_res = await db.execute(
            select(Tecnico).where(Tecnico.id == id, Tecnico.taller_id == current_user.id, Tecnico.tenant_id == current_tenant)
        )
    tech = tech_res.scalar_one_or_none()
    if not tech:
        raise HTTPException(status_code=404, detail="Técnico no encontrado.")
        
    await db.delete(tech)
    await db.commit()
    return

@router.put("/tecnicos/{id}/disponibilidad", response_model=TecnicoOut)
async def toggle_tecnico_disponibilidad(
    id: str,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.tipo not in ["taller", "admin"]:
        raise HTTPException(status_code=403, detail="Acceso denegado.")
    current_tenant = get_current_tenant()
    
    if current_user.tipo == "admin":
        tech_res = await db.execute(
            select(Tecnico).where(Tecnico.id == id, Tecnico.tenant_id == current_tenant)
        )
    else:
        tech_res = await db.execute(
            select(Tecnico).where(Tecnico.id == id, Tecnico.taller_id == current_user.id, Tecnico.tenant_id == current_tenant)
        )
    tech = tech_res.scalar_one_or_none()
    if not tech:
        raise HTTPException(status_code=404, detail="Técnico no encontrado.")
        
    tech.disponible = not tech.disponible
    await db.commit()
    await db.refresh(tech)
    return tech

@router.put("/admin/talleres/{taller_id}/disponibilidad")
async def admin_update_taller_disponibilidad(
    taller_id: str,
    disp: TallerDisponibilidadUpdate,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acceso denegado. Se requiere cuenta de administrador.")
        
    current_tenant = get_current_tenant()
    
    taller_res = await db.execute(
        select(Taller).where(Taller.id == taller_id, Taller.tenant_id == current_tenant)
    )
    taller = taller_res.scalar_one_or_none()
    if not taller:
        raise HTTPException(status_code=404, detail="Taller no encontrado.")
        
    taller.activo = disp.activo
    await db.commit()
    return {"status": "success", "taller_id": taller.id, "activo": taller.activo}

from pydantic import BaseModel, EmailStr
from app.core.security import get_password_hash

class TallerCreate(BaseModel):
    nombre: str
    email: EmailStr
    telefono: str
    direccion: str
    latitud: float
    longitud: float
    especialidades: List[str]
    password: str
    comision_porcentaje: Optional[float] = 10.0

@router.post("/", response_model=TallerOut, status_code=status.HTTP_201_CREATED)
async def create_taller(
    taller_in: TallerCreate,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Crea un nuevo taller y su cuenta de usuario dentro del tenant activo. Requiere rol de admin.
    """
    if current_user.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acceso denegado. Se requiere cuenta de administrador.")
        
    current_tenant = get_current_tenant()
    
    # Verificar si el email de usuario ya existe
    email_check = await db.execute(select(Usuario).where(Usuario.email == taller_in.email))
    if email_check.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="El correo electrónico ya está registrado.")
        
    # 1. Crear el Usuario para el taller
    hashed_password = get_password_hash(taller_in.password)
    new_user = Usuario(
        nombre=taller_in.nombre,
        email=taller_in.email,
        telefono=taller_in.telefono,
        password_hash=hashed_password,
        tipo="taller",
        tenant_id=current_tenant
    )
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    
    # 2. Crear el perfil de Taller
    new_taller = Taller(
        id=new_user.id,
        tenant_id=current_tenant,
        nombre=taller_in.nombre,
        email=taller_in.email,
        telefono=taller_in.telefono,
        direccion=taller_in.direccion,
        latitud=taller_in.latitud,
        longitud=taller_in.longitud,
        especialidades=taller_in.especialidades,
        comision_porcentaje=taller_in.comision_porcentaje,
        activo=True,
        rating=5.0
    )
    db.add(new_taller)
    await db.commit()
    await db.refresh(new_taller)
    
    return new_taller

@router.get("/", response_model=List[TallerOut])
async def list_talleres_admin(
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.tipo not in ["admin", "cliente", "taller"]:
        raise HTTPException(status_code=403, detail="Acceso denegado.")
        
    current_tenant = get_current_tenant()
    
    if current_user.tipo == "admin":
        stmt = select(Taller).where(Taller.tenant_id == current_tenant)
    else:
        stmt = select(Taller).where(Taller.activo == True, Taller.tenant_id == current_tenant)
        
    result = await db.execute(stmt)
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
        
        response.append(TallerOut(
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
        ))
    return response

@router.put("/{taller_id}", response_model=TallerOut)
async def update_taller(
    taller_id: str,
    taller_in: TallerUpdate,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.tipo != "admin" and (current_user.tipo != "taller" or current_user.id != taller_id):
        raise HTTPException(status_code=403, detail="Acceso denegado.")
        
    current_tenant = get_current_tenant()
    
    taller_res = await db.execute(
        select(Taller).where(Taller.id == taller_id, Taller.tenant_id == current_tenant)
    )
    taller = taller_res.scalar_one_or_none()
    if not taller:
        raise HTTPException(status_code=404, detail="Taller no encontrado.")
        
    if taller_in.nombre is not None:
        taller.nombre = taller_in.nombre
    if taller_in.telefono is not None:
        taller.telefono = taller_in.telefono
    if taller_in.direccion is not None:
        taller.direccion = taller_in.direccion
    if taller_in.latitud is not None:
        taller.latitud = taller_in.latitud
    if taller_in.longitud is not None:
        taller.longitud = taller_in.longitud
    if taller_in.especialidades is not None:
        taller.especialidades = taller_in.especialidades
    if taller_in.activo is not None:
        taller.activo = taller_in.activo
        
    await db.commit()
    await db.refresh(taller)
    return taller

@router.delete("/{taller_id}", status_code=204)
async def delete_taller(
    taller_id: str,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.tipo != "admin":
        raise HTTPException(status_code=403, detail="Acceso denegado.")
        
    current_tenant = get_current_tenant()
    
    taller_res = await db.execute(
        select(Taller).where(Taller.id == taller_id, Taller.tenant_id == current_tenant)
    )
    taller = taller_res.scalar_one_or_none()
    if not taller:
        raise HTTPException(status_code=404, detail="Taller no encontrado.")
        
    user_res = await db.execute(
        select(Usuario).where(Usuario.id == taller_id, Usuario.tenant_id == current_tenant)
    )
    user = user_res.scalar_one_or_none()
    if user:
        await db.delete(user)
        
    await db.delete(taller)
    await db.commit()
    return

