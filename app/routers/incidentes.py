from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
import math
from typing import List, Optional
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.storage import storage_service
from app.models.usuario import Usuario
from app.models.incidente import Incidente
from app.models.evidencia import Evidencia
from app.models.taller import Taller
from app.models.tecnico import Tecnico
from app.models.estado_log import EstadoLog
from app.models.sync_log import SyncLog
from app.schemas.incidente import IncidenteOut, IncidenteDetalleOut, IncidenteUbicacionOut, OfflineIncidenteSync
from app.tasks.pipeline_ia import procesar_incidente_pipeline
from app.services.maps import maps_service
from app.services.notificaciones import notification_manager
from app.core.tenant import get_current_tenant

router = APIRouter(prefix="/incidentes", tags=["incidentes"])

@router.post("/", response_model=IncidenteOut, status_code=status.HTTP_201_CREATED)
async def create_incidente(
    background_tasks: BackgroundTasks,
    vehiculo_id: str = Form(...),
    latitud: float = Form(...),
    longitud: float = Form(...),
    descripcion_texto: Optional[str] = Form(None),
    foto: Optional[UploadFile] = File(None),
    audio: Optional[UploadFile] = File(None),
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Creates a new incident, uploads photo/audio files to storage (GCS/local),
    enqueues the AI pipeline task, and returns immediately.
    """
    current_tenant = get_current_tenant()
    
    # 0. Validate files
    if foto:
        ext = foto.filename.split(".")[-1].lower() if foto.filename else ""
        if ext not in ["jpg", "jpeg", "png", "webp"]:
            raise HTTPException(
                status_code=422,
                detail=f"Formato de imagen inválido: {ext}. Permitidos: jpg, jpeg, png, webp"
            )
        # Get size safely
        size = getattr(foto, "size", None)
        if size is None:
            import asyncio
            await asyncio.to_thread(foto.file.seek, 0, 2)
            size = await asyncio.to_thread(foto.file.tell)
            await asyncio.to_thread(foto.file.seek, 0)
        if size > 10 * 1024 * 1024:
            raise HTTPException(
                status_code=422,
                detail="La foto supera el tamaño máximo permitido de 10MB."
            )
            
    if audio:
        ext = audio.filename.split(".")[-1].lower() if audio.filename else ""
        if ext not in ["mp3", "wav", "ogg", "m4a", "webm"]:
            raise HTTPException(
                status_code=422,
                detail=f"Formato de audio inválido: {ext}. Permitidos: mp3, wav, ogg, m4a, webm"
            )
        # Get size safely
        size = getattr(audio, "size", None)
        if size is None:
            import asyncio
            await asyncio.to_thread(audio.file.seek, 0, 2)
            size = await asyncio.to_thread(audio.file.tell)
            await asyncio.to_thread(audio.file.seek, 0)
        if size > 10 * 1024 * 1024:
            raise HTTPException(
                status_code=422,
                detail="El audio supera el tamaño máximo permitido de 10MB."
            )

    # 1. Create incident in 'pendiente' state
    db_incidente = Incidente(
        cliente_id=current_user.id,
        tenant_id=current_tenant,
        vehiculo_id=vehiculo_id,
        latitud=latitud,
        longitud=longitud,
        descripcion_texto=descripcion_texto,
        estado="pendiente",
        tipo_problema="incierto",
        prioridad="baja",
        confianza_ia=0.0
    )
    db.add(db_incidente)
    await db.commit()
    await db.refresh(db_incidente)
    
    # 2. Upload and record files
    evidencias = []
    if foto:
        foto_url = await storage_service.upload_file(foto, folder="evidencias")
        db_foto = Evidencia(
            incidente_id=db_incidente.id,
            tenant_id=current_tenant,
            tipo="imagen",
            url_gcs=foto_url
        )
        db.add(db_foto)
        evidencias.append(db_foto)
        
    if audio:
        audio_url = await storage_service.upload_file(audio, folder="evidencias")
        db_audio = Evidencia(
            incidente_id=db_incidente.id,
            tenant_id=current_tenant,
            tipo="audio",
            url_gcs=audio_url
        )
        db.add(db_audio)
        evidencias.append(db_audio)
        
    # Add textual description as an evidence if provided
    if descripcion_texto:
        db_desc = Evidencia(
            incidente_id=db_incidente.id,
            tenant_id=current_tenant,
            tipo="texto",
            url_gcs="",
            transcripcion=descripcion_texto
        )
        db.add(db_desc)
        evidencias.append(db_desc)

    # 3. Create initial log trace
    db_log = EstadoLog(
        incidente_id=db_incidente.id,
        tenant_id=current_tenant,
        estado_anterior=None,
        estado_nuevo="pendiente",
        nota="Incidente reportado por el cliente. Esperando procesamiento de IA.",
        actor_id=current_user.id
    )
    db.add(db_log)
    await db.commit()
    await db.refresh(db_incidente)

    # 4. Broadcast emergency alert immediately to all active workshop sockets
    # This ensures taller admins see the alert in real-time BEFORE IA processing completes
    try:
        ws_alert_msg = {
            "event": "solicitud_pendiente_triage",
            "incidente": {
                "id": db_incidente.id,
                "cliente_nombre": current_user.nombre if current_user else "Cliente",
                "vehiculo_placa": "Procesando...",  # Will be populated by IA pipeline
                "latitud": db_incidente.latitud,
                "longitud": db_incidente.longitud,
                "tipo_problema": "incierto",
                "prioridad": "baja",
                "resumen_ia": {"descripcion": descripcion_texto or "Emergencia reportada"}
            }
        }
        await notification_manager.broadcast_to_group("taller_broadcast", ws_alert_msg, tenant_id=current_tenant)
        print(f"Broadcasting emergency alert for incident {db_incidente.id} to taller_broadcast")
    except Exception as broadcast_err:
        print(f"Warning: Failed to broadcast emergency alert: {broadcast_err}")

    # 5. Dispatch high-speed background AI Pipeline task using FastAPI's high-performance native BackgroundTasks
    # This completely avoids blocking connection attempts to Redis in serverless/single-container environments
    background_tasks.add_task(procesar_incidente_pipeline, db_incidente.id)
    print(f"Dispatched high-speed background AI Pipeline for incident ID: {db_incidente.id}")

    # Eagerly load relationships before returning
    res = await db.execute(
        select(Incidente)
        .where(Incidente.id == db_incidente.id)
        .options(
            selectinload(Incidente.cliente),
            selectinload(Incidente.vehiculo),
            selectinload(Incidente.taller),
            selectinload(Incidente.tecnico),
            selectinload(Incidente.pagos),
            selectinload(Incidente.cotizaciones)
        )
    )
    db_incidente = res.scalar_one()

    return db_incidente

@router.get("/", response_model=List[IncidenteOut])
async def list_incident_history(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=50),
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Lists incident history for the authenticated client with pagination.
    """
    current_tenant = get_current_tenant()

    stmt = select(Incidente).where(Incidente.tenant_id == current_tenant)
    if current_user.tipo != "admin":
        stmt = stmt.where(Incidente.cliente_id == current_user.id)

    stmt = stmt.options(
        selectinload(Incidente.cliente),
        selectinload(Incidente.vehiculo),
        selectinload(Incidente.taller),
        selectinload(Incidente.tecnico),
        selectinload(Incidente.pagos),
        selectinload(Incidente.cotizaciones)
    ).order_by(Incidente.created_at.desc()).offset(skip).limit(limit)

    result = await db.execute(stmt)
    return result.scalars().all()

@router.get("/{id}", response_model=IncidenteDetalleOut)
async def get_incidente_detalle(
    id: str,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Gets detailed information of an incident, including evidence list,
    assigned workshop, technical details, and history logs.
    """
    current_tenant = get_current_tenant()
    
    stmt = (
        select(Incidente)
        .where(Incidente.id == id, Incidente.tenant_id == current_tenant)
        .options(
            selectinload(Incidente.evidencias),
            selectinload(Incidente.cliente),
            selectinload(Incidente.vehiculo),
            selectinload(Incidente.taller),
            selectinload(Incidente.tecnico),
            selectinload(Incidente.pagos),
            selectinload(Incidente.estado_logs),
            selectinload(Incidente.cotizaciones)
        )
    )
    result = await db.execute(stmt)
    incidente = result.scalar_one_or_none()
    
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado.")
        
    # Check permissions
    if current_user.tipo == "cliente" and incidente.cliente_id != current_user.id:
        raise HTTPException(status_code=403, detail="No tienes acceso a este incidente.")
    elif current_user.tipo == "taller" and incidente.taller_id != current_user.id:
        if incidente.estado not in ["pendiente", "clasificado", "cotizado"]:
            raise HTTPException(status_code=403, detail="Este incidente no está asignado a tu taller.")

    return incidente

@router.get("/{id}/ubicacion", response_model=IncidenteUbicacionOut)
async def get_realtime_tracking(
    id: str,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Computes and returns the real-time position of the assigned technician,
    the ETA using Google Routes API, and route coordinates.
    """
    current_tenant = get_current_tenant()
    
    stmt = (
        select(Incidente)
        .where(Incidente.id == id, Incidente.tenant_id == current_tenant)
        .options(
            selectinload(Incidente.taller),
            selectinload(Incidente.tecnico)
        )
    )
    result = await db.execute(stmt)
    incidente = result.scalar_one_or_none()
    
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado.")
        
    res_data = {
        "incidente_id": incidente.id,
        "incidente_latitud": incidente.latitud,
        "incidente_longitud": incidente.longitud,
        "tecnico_id": None,
        "tecnico_latitud": None,
        "tecnico_longitud": None,
        "taller_latitud": None,
        "taller_longitud": None,
        "estado": incidente.estado,
        "eta_minutos": None
    }
    
    if incidente.taller:
        res_data["taller_latitud"] = incidente.taller.latitud
        res_data["taller_longitud"] = incidente.taller.longitud
        
    if incidente.tecnico:
        tecnico = incidente.tecnico
        res_data["tecnico_id"] = tecnico.id
        res_data["tecnico_latitud"] = tecnico.latitud
        res_data["tecnico_longitud"] = tecnico.longitud
        
        # Calculate driving ETA via Google Routes or math fallback
        if tecnico.latitud is not None and tecnico.longitud is not None:
            route = await maps_service.get_route_eta(
                origin_lat=tecnico.latitud,
                origin_lng=tecnico.longitud,
                dest_lat=incidente.latitud,
                dest_lng=incidente.longitud
            )
            duration_sec = route.get("duracion_segundos", 0.0)
            res_data["eta_minutos"] = int(math.ceil(duration_sec / 60.0))
            
    return res_data

@router.post("/sync", response_model=List[IncidenteOut])
async def sync_offline_incidentes(
    background_tasks: BackgroundTasks,
    sync_items: List[OfflineIncidenteSync],
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Synchronizes offline incidents created by the PWA with robust anti-duplication logic.
    Identifies duplicate reports using local_id + tenant_id and skips creation.
    """
    current_tenant = get_current_tenant()
    synced_incidentes = []

    for item in sync_items:
        # Check if the incident was already synced (anti-duplicado check)
        stmt = select(Incidente).where(
            Incidente.local_id == item.local_id,
            Incidente.tenant_id == current_tenant
        ).options(
            selectinload(Incidente.cliente),
            selectinload(Incidente.vehiculo),
            selectinload(Incidente.taller),
            selectinload(Incidente.tecnico),
            selectinload(Incidente.pagos)
        )
        res = await db.execute(stmt)
        existing_incident = res.scalar_one_or_none()

        if existing_incident:
            # Already synced, just record sync log and collect
            sync_log = SyncLog(
                tenant_id=current_tenant,
                device_id=item.device_id,
                incidente_id=existing_incident.id,
                local_id=item.local_id,
                status="success"
            )
            db.add(sync_log)
            synced_incidentes.append(existing_incident)
            print(f"Skipped duplicate sync for local_id: {item.local_id} -> already ID: {existing_incident.id}")
            continue

        # Create new incident
        new_incidente = Incidente(
            cliente_id=current_user.id,
            tenant_id=current_tenant,
            local_id=item.local_id,
            vehiculo_id=item.vehiculo_id,
            latitud=item.latitud,
            longitud=item.longitud,
            descripcion_texto=item.descripcion_texto,
            estado="pendiente",
            tipo_problema=item.tipo_problema or "incierto",
            prioridad=item.prioridad or "baja",
            confianza_ia=0.0
        )
        db.add(new_incidente)
        await db.commit()
        await db.refresh(new_incidente)

        # Create textual evidence
        if item.descripcion_texto:
            db_desc = Evidencia(
                incidente_id=new_incidente.id,
                tenant_id=current_tenant,
                tipo="texto",
                url_gcs="",
                transcripcion=item.descripcion_texto
            )
            db.add(db_desc)

        # Create initial state log
        db_log = EstadoLog(
            incidente_id=new_incidente.id,
            tenant_id=current_tenant,
            estado_anterior=None,
            estado_nuevo="pendiente",
            nota="Incidente reportado offline (sincronizado). Esperando procesamiento de IA.",
            actor_id=current_user.id
        )
        db.add(db_log)

        # Record SyncLog
        sync_log = SyncLog(
            tenant_id=current_tenant,
            device_id=item.device_id,
            incidente_id=new_incidente.id,
            local_id=item.local_id,
            status="success"
        )
        db.add(sync_log)

        await db.commit()
        await db.refresh(new_incidente)
        
        # Load relationships for new incident
        res_new = await db.execute(
            select(Incidente)
            .where(Incidente.id == new_incidente.id)
            .options(
                selectinload(Incidente.cliente),
                selectinload(Incidente.vehiculo),
                selectinload(Incidente.taller),
                selectinload(Incidente.tecnico),
                selectinload(Incidente.pagos)
            )
        )
        new_incidente = res_new.scalar_one()
        synced_incidentes.append(new_incidente)

        # Dispatch high-speed background AI Pipeline task using FastAPI's high-performance native BackgroundTasks
        background_tasks.add_task(procesar_incidente_pipeline, new_incidente.id)
        print(f"Synced and dispatched background AI Pipeline for offline incident ID: {new_incidente.id} (local_id: {item.local_id})")

    return synced_incidentes

from pydantic import BaseModel
class TallerSeleccion(BaseModel):
    taller_id: str

@router.post("/{id}/seleccionar-taller", response_model=IncidenteOut)
async def seleccionar_taller_manual(
    id: str,
    seleccion: TallerSeleccion,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Client manually selects a workshop for their pending incident.
    Assigns the workshop, assigns an available technician, and transitions the state to 'en_camino'.
    """
    current_tenant = get_current_tenant()
    
    # Fetch incident
    inc_res = await db.execute(
        select(Incidente).where(Incidente.id == id, Incidente.tenant_id == current_tenant)
    )
    incidente = inc_res.scalar_one_or_none()
    if not incidente:
        raise HTTPException(status_code=404, detail="Incidente no encontrado.")
        
    # Verify role permissions
    if current_user.tipo == "taller":
        raise HTTPException(status_code=403, detail="Acceso denegado. Rol de taller no autorizado para esta acción.")
    elif current_user.tipo == "cliente":
        if str(incidente.cliente_id) != str(current_user.id):
            raise HTTPException(status_code=403, detail="No tienes permiso para modificar este incidente.")
    elif current_user.tipo == "admin":
        # Allow admin unconditionally
        pass
    else:
        raise HTTPException(status_code=403, detail="Rol no reconocido.")
        
    # Verify incident is in a customizable state
    if incidente.estado not in ["pendiente", "cotizado"]:
        raise HTTPException(status_code=400, detail="Este incidente ya está asignado o procesado.")
        
    # Verify workshop exists
    taller_res = await db.execute(
        select(Taller).where(Taller.id == seleccion.taller_id, Taller.tenant_id == current_tenant)
    )
    taller = taller_res.scalar_one_or_none()
    if not taller:
        raise HTTPException(status_code=404, detail="El taller seleccionado no existe.")
        
    # Find available technician in the workshop
    tech_res = await db.execute(
        select(Tecnico).where(
            Tecnico.taller_id == taller.id,
            Tecnico.disponible == True,
            Tecnico.tenant_id == current_tenant
        )
    )
    tecnico = tech_res.scalars().first()
    if not tecnico:
        # Fallback: get first technician or create a default one
        first_tech_res = await db.execute(
            select(Tecnico).where(Tecnico.taller_id == taller.id, Tecnico.tenant_id == current_tenant)
        )
        tecnico = first_tech_res.scalars().first()
        if not tecnico:
            # Create default technician
            tecnico = Tecnico(
                taller_id=taller.id,
                tenant_id=current_tenant,
                nombre="Técnico de Guardia",
                telefono=taller.telefono or "+591000000",
                disponible=False
            )
            db.add(tecnico)
            await db.commit()
            await db.refresh(tecnico)
            
    # Assign workshop and tech
    tecnico.disponible = False
    tecnico.latitud = taller.latitud
    tecnico.longitud = taller.longitud
    
    old_estado = incidente.estado
    incidente.taller_id = taller.id
    incidente.tecnico_id = tecnico.id
    incidente.estado = "en_camino"
    
    # Calculate initial telemetric cost
    import math
    try:
        lat1, lon1 = incidente.latitud, incidente.longitud
        lat2, lon2 = taller.latitud, taller.longitud
        R = 6371.0
        phi1 = math.radians(lat1)
        phi2 = math.radians(lat2)
        delta_phi = math.radians(lat2 - lat1)
        delta_lambda = math.radians(lon2 - lon1)
        a = math.sin(delta_phi / 2.0)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0)**2
        c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
        dist_km = round(R * c, 1) or 1.5
        base_mobilization = 50 if dist_km <= 3 else 50 + math.ceil((dist_km - 3) * 10)
        prob = (incidente.tipo_problema or "incierto").lower()
        if prob == "llanta":
            prob_cost = 80
        elif prob in ["batería", "bateria"]:
            prob_cost = 100
        elif prob == "motor":
            prob_cost = 250
        elif prob == "choque":
            prob_cost = 400
        else:
            prob_cost = 120
        initial_cost = float(base_mobilization + prob_cost)
    except Exception:
        initial_cost = 150.0

    incidente.monto_acordado = initial_cost
    
    # Create log trace
    db_log = EstadoLog(
        incidente_id=incidente.id,
        tenant_id=current_tenant,
        estado_anterior=old_estado,
        estado_nuevo="en_camino",
        nota=f"Taller seleccionado manualmente: {taller.nombre}. Técnico asignado: {tecnico.nombre}",
        actor_id=str(current_user.id)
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
            selectinload(Incidente.pagos),
            selectinload(Incidente.cotizaciones)
        )
    )
    incidente = res_inc.scalar_one()
    
    # Notify client and workshop via WebSockets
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
    await notification_manager.broadcast_to_group(f"taller_{taller.id}", {
        "event": "nueva_asignacion_manual",
        "incidente_id": incidente.id
    }, tenant_id=current_tenant)
    
    return incidente
class ReasignarTecnicoPayload(BaseModel):
    tecnico_id: str
    motivo: str = Field(min_length=8, max_length=240)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    value = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    return radius_km * (2.0 * math.atan2(math.sqrt(value), math.sqrt(1.0 - value)))


@router.get("/{id}/tecnicos-disponibles")
async def list_available_technicians_for_incident(
    id: str,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    CU46: lista técnicos disponibles del tenant, ordenados por proximidad
    respecto al incidente. El administrador puede usarlos como reemplazo
    operativo ante demoras, averías o falta de respuesta.
    """
    if current_user.tipo != "admin":
        raise HTTPException(
            status_code=403,
            detail="Solo un administrador puede gestionar reasignaciones operativas.",
        )

    current_tenant = get_current_tenant()
    incident_result = await db.execute(
        select(Incidente)
        .where(
            Incidente.id == id,
            Incidente.tenant_id == current_tenant,
        )
        .options(
            selectinload(Incidente.tecnico),
            selectinload(Incidente.taller),
        )
    )
    incident = incident_result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail="Incidente no encontrado.")

    allowed_states = {"en_camino", "en_proceso", "en_sitio", "sin_tecnico"}
    if incident.estado not in allowed_states:
        raise HTTPException(
            status_code=400,
            detail="La reasignación solo está disponible para incidentes operativos activos.",
        )

    technicians_result = await db.execute(
        select(Tecnico)
        .join(Taller, Tecnico.taller_id == Taller.id)
        .where(
            Tecnico.tenant_id == current_tenant,
            Tecnico.disponible == True,
            Taller.tenant_id == current_tenant,
            Taller.activo == True,
        )
        .options(selectinload(Tecnico.taller))
    )
    technicians = technicians_result.scalars().all()

    candidates = []
    for technician in technicians:
        if incident.tecnico_id and str(technician.id) == str(incident.tecnico_id):
            continue

        latitude = technician.latitud
        longitude = technician.longitud

        if (latitude is None or longitude is None) and technician.taller:
            latitude = technician.taller.latitud
            longitude = technician.taller.longitud

        if latitude is None or longitude is None:
            continue

        distance_km = _haversine_km(
            incident.latitud,
            incident.longitud,
            latitude,
            longitude,
        )
        eta_minutes = max(5, round((distance_km / 25.0) * 60.0 + 5))

        candidates.append(
            {
                "id": str(technician.id),
                "nombre": technician.nombre,
                "telefono": technician.telefono,
                "taller_id": str(technician.taller_id),
                "taller_nombre": technician.taller.nombre if technician.taller else "Taller afiliado",
                "latitud": latitude,
                "longitud": longitude,
                "distancia_km": round(distance_km, 1),
                "eta_minutos": int(eta_minutes),
                "mismo_taller": bool(
                    incident.taller_id
                    and str(incident.taller_id) == str(technician.taller_id)
                ),
            }
        )

    candidates.sort(
        key=lambda item: (
            not item["mismo_taller"],
            item["distancia_km"],
            item["nombre"],
        )
    )
    return candidates


@router.post("/{id}/reasignar-tecnico", response_model=IncidenteOut)
async def reassign_incident_technician(
    id: str,
    payload: ReasignarTecnicoPayload,
    current_user: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    CU46: libera al técnico anterior, asigna un reemplazo disponible,
    devuelve el caso a ``en_camino`` y registra el motivo en EstadoLog.
    """
    if current_user.tipo != "admin":
        raise HTTPException(
            status_code=403,
            detail="Solo un administrador puede gestionar reasignaciones operativas.",
        )

    current_tenant = get_current_tenant()
    incident_result = await db.execute(
        select(Incidente)
        .where(
            Incidente.id == id,
            Incidente.tenant_id == current_tenant,
        )
        .options(
            selectinload(Incidente.tecnico),
            selectinload(Incidente.taller),
        )
    )
    incident = incident_result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail="Incidente no encontrado.")

    allowed_states = {"en_camino", "en_proceso", "en_sitio", "sin_tecnico"}
    if incident.estado not in allowed_states:
        raise HTTPException(
            status_code=400,
            detail="El incidente no se encuentra en un estado operativo reasignable.",
        )

    replacement_result = await db.execute(
        select(Tecnico)
        .where(
            Tecnico.id == payload.tecnico_id,
            Tecnico.tenant_id == current_tenant,
        )
        .options(selectinload(Tecnico.taller))
    )
    replacement = replacement_result.scalar_one_or_none()
    if not replacement:
        raise HTTPException(status_code=404, detail="Técnico de reemplazo no encontrado.")

    if incident.tecnico_id and str(incident.tecnico_id) == str(replacement.id):
        raise HTTPException(
            status_code=400,
            detail="El técnico seleccionado ya está asignado al incidente.",
        )

    if not replacement.disponible:
        raise HTTPException(
            status_code=409,
            detail="El técnico seleccionado ya no se encuentra disponible.",
        )

    if not replacement.taller or not replacement.taller.activo:
        raise HTTPException(
            status_code=400,
            detail="El técnico pertenece a un taller inactivo.",
        )

    previous_technician = incident.tecnico
    previous_workshop = incident.taller
    previous_state = incident.estado

    if previous_technician:
        previous_technician.disponible = True

    replacement.disponible = False
    incident.tecnico_id = replacement.id
    incident.taller_id = replacement.taller_id
    incident.estado = "en_camino"

    previous_technician_name = (
        previous_technician.nombre if previous_technician else "Sin técnico asignado"
    )
    previous_workshop_name = (
        previous_workshop.nombre if previous_workshop else "Sin taller asignado"
    )

    log_entry = EstadoLog(
        incidente_id=incident.id,
        tenant_id=current_tenant,
        estado_anterior=previous_state,
        estado_nuevo="en_camino",
        nota=(
            "Reasignación operativa autorizada. "
            f"Anterior: {previous_technician_name} / {previous_workshop_name}. "
            f"Nuevo: {replacement.nombre} / {replacement.taller.nombre}. "
            f"Motivo: {payload.motivo.strip()}"
        ),
        actor_id=str(current_user.id),
    )
    db.add(log_entry)

    await db.commit()

    refreshed_result = await db.execute(
        select(Incidente)
        .where(Incidente.id == incident.id)
        .options(
            selectinload(Incidente.cliente),
            selectinload(Incidente.vehiculo),
            selectinload(Incidente.taller),
            selectinload(Incidente.tecnico),
            selectinload(Incidente.pagos),
            selectinload(Incidente.cotizaciones),
        )
    )
    refreshed_incident = refreshed_result.scalar_one()

    message = {
        "event": "tecnico_reasignado",
        "incidente_id": str(refreshed_incident.id),
        "estado": refreshed_incident.estado,
        "tecnico_anterior": previous_technician_name,
        "tecnico_nuevo": replacement.nombre,
        "taller_nuevo": replacement.taller.nombre,
        "motivo": payload.motivo.strip(),
    }
    await notification_manager.broadcast_to_group(
        f"incidente_{refreshed_incident.id}",
        message,
        tenant_id=current_tenant,
    )
    await notification_manager.broadcast_to_group(
        f"taller_{replacement.taller_id}",
        message,
        tenant_id=current_tenant,
    )

    return refreshed_incident
