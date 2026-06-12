import asyncio
from celery import Celery
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import async_session_maker
from app.models.incidente import Incidente
from app.models.evidencia import Evidencia
from app.models.estado_log import EstadoLog
from app.services.ia.gemini_audio import gemini_audio_service
from app.services.ia.gemini_vision import gemini_vision_service
from app.services.ia.clasificador import gemini_clasificador_service
from app.services.ia.resumen import gemini_resumen_service
from app.services.asignacion import asignacion_service
from app.services.notificaciones import notification_manager

# Initialize Celery
celery_app = Celery("tasks", broker=settings.REDIS_URL, backend=settings.REDIS_URL)

celery_app.conf.update(
    task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER,
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)

@celery_app.task(name="app.tasks.pipeline_ia.procesar_incidente_pipeline")
def procesar_incidente_pipeline_celery(incidente_id: str):
    """
    Synchronous Celery task wrapper (retained for compatibility if needed).
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        import threading
        threading.Thread(target=lambda: asyncio.run(procesar_incidente_pipeline(incidente_id))).start()
    else:
        asyncio.run(procesar_incidente_pipeline(incidente_id))

async def procesar_incidente_pipeline(incidente_id: str):
    """
    High-performance asynchronous background task that runs the AI emergency pipeline.
    Runs on FastAPI's native event loop, avoiding database connection pool loop mismatch issues.
    Includes a robust fallback to local heuristic analysis if any AI service fails.
    """
    print(f"Starting async AI pipeline for incident: {incidente_id}")
    try:
        async with async_session_maker() as db:
            # 1. Fetch incident with relationships
            stmt = select(Incidente).where(Incidente.id == incidente_id).options(
                selectinload(Incidente.evidencias),
                selectinload(Incidente.cliente),
                selectinload(Incidente.vehiculo)
            )
            result = await db.execute(stmt)
            incidente: Incidente = result.scalar_one_or_none()
            
            if not incidente:
                print(f"Incident {incidente_id} not found in pipeline.")
                return
                
            transcripciones_audios = []
            image_urls = []
            
            # 2. Extract and process evidence data
            for evidencia in incidente.evidencias:
                if evidencia.tipo == "audio":
                    print(f"Processing audio evidence via Gemini Audio Service: {evidencia.id} URL: {evidencia.url_gcs}")
                    try:
                        audio_res = await gemini_audio_service.transcribe_audio(evidencia.url_gcs)
                        transcripcion = audio_res.get("transcripcion", "")
                        problema = audio_res.get("problema_mencionado", "")
                        
                        evidencia.transcripcion = transcripcion
                        evidencia.analisis_ia = {
                            "transcripcion": transcripcion,
                            "problema_mencionado": problema
                        }
                        if transcripcion:
                            transcripciones_audios.append(transcripcion)
                    except Exception as audio_err:
                        print(f"Error processing audio evidence {evidencia.id}: {audio_err}")
                        evidencia.transcripcion = "Mensaje de voz recibido (Error al transcribir)."
                        evidencia.analisis_ia = {
                            "transcripcion": "Mensaje de voz recibido (Error al transcribir).",
                            "error": str(audio_err)
                        }
                elif evidencia.tipo == "imagen":
                    image_urls.append(evidencia.url_gcs)
            
            # Combine written description and audio transcriptions
            descripcion_completa = incidente.descripcion_texto or ""
            if transcripciones_audios:
                audio_combined_text = " [Transcripción de audio: " + " | ".join(transcripciones_audios) + "]"
                if descripcion_completa:
                    descripcion_completa += audio_combined_text
                else:
                    descripcion_completa = audio_combined_text.strip()
            
            # 3. Call Unified AI Analyzer with robust retry / error handling
            try:
                print(f"Running Unified Gemini Analyzer. Input text: '{descripcion_completa}'")
                unified_res = await gemini_clasificador_service.clasificar_y_resumir_todo(
                    texto_usuario=descripcion_completa,
                    image_urls=image_urls
                )
            except Exception as ai_err:
                print(f"Gemini Unified Analyzer failed: {ai_err}. Falling back to heuristic analysis...")
                unified_res = gemini_clasificador_service._unified_heuristic_fallback(
                    texto_usuario=descripcion_completa,
                    image_urls=image_urls,
                    error_msg=str(ai_err)
                )
            
            # Populate evidence with vision details from response
            for evidencia in incidente.evidencias:
                if evidencia.tipo == "imagen":
                    evidencia.analisis_ia = {
                        "daños_visibles": unified_res.get("daños_visibles"),
                        "severidad": unified_res.get("prioridad"),
                        "tipo_probable": unified_res.get("tipo_problema")
                    }
            
            incidente.tipo_problema = unified_res.get("tipo_problema", "incierto")
            incidente.prioridad = unified_res.get("prioridad", "baja")
            incidente.confianza_ia = unified_res.get("confianza", 0.0)
            
            print(f"Classification: Type={incidente.tipo_problema}, Priority={incidente.prioridad}, Confidence={incidente.confianza_ia}")
            
            # 4. Populate technical summary card
            incidente.resumen_ia = {
                "problema_principal": unified_res.get("problema_principal"),
                "descripcion": unified_res.get("descripcion"),
                "evidencias_clave": unified_res.get("evidencias_clave"),
                "recomendacion_servicio": unified_res.get("recomendacion_servicio"),
                "nivel_urgencia": unified_res.get("nivel_urgencia")
            }
            
            # Save progress in state logs
            log_ai = EstadoLog(
                incidente_id=incidente.id,
                tenant_id=incidente.tenant_id,
                estado_anterior="pendiente",
                estado_nuevo="pendiente",
                nota=f"Análisis de IA completado. Confianza: {incidente.confianza_ia:.2f}. Justificación: {unified_res.get('justificacion')}",
                actor_id="gemini_pipeline"
            )
            db.add(log_ai)
            await db.commit()
            
            # 5. NO auto-assignment — leave incident in 'pendiente' so the client
            #    can choose a workshop manually or receive competitive quotes.
            #    The frontend will show the IA classification and let the user decide.
            await db.commit()
            
            # 6. WebSocket Notifications broadcast (always as unassigned/pending)
            await _broadcast_notifications(incidente, asignado=False, taller_asignado=None, tecnico_asignado=None)
            
    except Exception as outer_pipeline_err:
        print(f"CRITICAL ERROR in outer procesar_incidente_pipeline loop: {outer_pipeline_err}")
        # Run full rescue operation in a separate DB session to ensure fallback is saved
        try:
            await _rescue_failed_pipeline(incidente_id, outer_pipeline_err)
        except Exception as rescue_err:
            print(f"FATAL: Pipeline rescue failed: {rescue_err}")

async def _broadcast_notifications(incidente: Incidente, asignado: bool, taller_asignado, tecnico_asignado):
    """
    Broadcasts real-time WebSocket notifications to the client and appropriate workshops.
    """
    try:
        # A) Notify client
        ws_client_msg = {
            "event": "incidente_actualizado",
            "incidente": {
                "id": incidente.id,
                "estado": incidente.estado,
                "tipo_problema": incidente.tipo_problema,
                "prioridad": incidente.prioridad,
                "confianza_ia": incidente.confianza_ia,
                "resumen_ia": incidente.resumen_ia,
                "taller_id": incidente.taller_id,
                "tecnico_id": incidente.tecnico_id,
                "taller_nombre": taller_asignado.nombre if taller_asignado else None,
                "tecnico_nombre": tecnico_asignado.nombre if tecnico_asignado else None
            }
        }
        await notification_manager.broadcast_to_group(f"incidente_{incidente.id}", ws_client_msg, tenant_id=incidente.tenant_id)
        
        # B) Notify workshop if assigned, or ALL active workshops if pending/incierto
        if asignado and taller_asignado:
            ws_taller_msg = {
                "event": "nueva_asignacion",
                "incidente": {
                    "id": incidente.id,
                    "cliente_nombre": incidente.cliente.nombre if incidente.cliente else "Cliente",
                    "vehiculo_placa": incidente.vehiculo.placa if incidente.vehiculo else "S/P",
                    "latitud": incidente.latitud,
                    "longitud": incidente.longitud,
                    "tipo_problema": incidente.tipo_problema,
                    "prioridad": incidente.prioridad,
                    "resumen_ia": incidente.resumen_ia,
                    "estado": incidente.estado
                }
            }
            await notification_manager.broadcast_to_group(f"taller_{taller_asignado.id}", ws_taller_msg, tenant_id=incidente.tenant_id)
        else:
            # Broadcast alert to all active workshop sockets to support manual claim
            ws_broadcast_msg = {
                "event": "solicitud_pendiente_triage",
                "incidente": {
                    "id": incidente.id,
                    "cliente_nombre": incidente.cliente.nombre if incidente.cliente else "Cliente",
                    "vehiculo_placa": incidente.vehiculo.placa if incidente.vehiculo else "S/P",
                    "latitud": incidente.latitud,
                    "longitud": incidente.longitud,
                    "tipo_problema": incidente.tipo_problema,
                    "prioridad": incidente.prioridad,
                    "resumen_ia": incidente.resumen_ia
                }
            }
            await notification_manager.broadcast_to_group("taller_broadcast", ws_broadcast_msg, tenant_id=incidente.tenant_id)
        print(f"Successfully broadcasted WebSocket notifications for incident {incidente.id}")
    except Exception as ws_err:
        print(f"Failed to broadcast WebSocket notifications: {ws_err}")

async def _rescue_failed_pipeline(incidente_id: str, error: Exception):
    """
    Rescues a crashed pipeline by retrieving the incident in a fresh DB session,
    running local heuristic fallback analysis, writing it to the DB, and
    broadcasting websocket notifications.
    This guarantees the user is never stuck and can view their reported image/audio
    even when AI services fail.
    """
    print(f"Initiating rescue operation for incident: {incidente_id}")
    try:
        async with async_session_maker() as db:
            stmt = select(Incidente).where(Incidente.id == incidente_id).options(
                selectinload(Incidente.evidencias),
                selectinload(Incidente.cliente),
                selectinload(Incidente.vehiculo)
            )
            result = await db.execute(stmt)
            incidente: Incidente = result.scalar_one_or_none()
            
            if not incidente:
                print(f"Rescue failed: Incident {incidente_id} not found in database.")
                return
                
            image_urls = [ev.url_gcs for ev in incidente.evidencias if ev.tipo == "imagen"]
            
            # Heuristic local fallback
            fallback_res = gemini_clasificador_service._unified_heuristic_fallback(
                texto_usuario=incidente.descripcion_texto or "Asistencia solicitada",
                image_urls=image_urls,
                error_msg=f"Rescue fallback active (Exception: {str(error)})"
            )
            
            # Update incident fields
            incidente.tipo_problema = fallback_res.get("tipo_problema", "incierto")
            incidente.prioridad = fallback_res.get("prioridad", "baja")
            incidente.confianza_ia = 0.0  # Mark as fallback
            incidente.resumen_ia = {
                "problema_principal": fallback_res.get("problema_principal"),
                "descripcion": fallback_res.get("descripcion"),
                "evidencias_clave": fallback_res.get("evidencias_clave"),
                "recomendacion_servicio": fallback_res.get("recomendacion_servicio"),
                "nivel_urgencia": fallback_res.get("nivel_urgencia")
            }
            
            # Log state change
            log_rescue = EstadoLog(
                incidente_id=incidente.id,
                tenant_id=incidente.tenant_id,
                estado_anterior="pendiente",
                estado_nuevo="pendiente",
                nota=f"Análisis local (Heurística de Fallback). Motivo: Error en procesamiento IA. Detalles: {str(error)[:150]}",
                actor_id="fallback_pipeline_rescue"
            )
            db.add(log_rescue)
            await db.commit()
            
            print(f"Rescue successful for incident {incidente_id}. Saved with local fallback data.")
            
            # Broadcast notifications so the frontend transitions instantly
            await _broadcast_notifications(incidente, asignado=False, taller_asignado=None, tecnico_asignado=None)
            
    except Exception as rescue_err:
        print(f"FATAL: Rescue operation failed for incident {incidente_id}: {rescue_err}")
