import json
import asyncio
from typing import Dict, List, Set, Optional
from fastapi import WebSocket

async def trigger_push_notifications_for_group(group: str, message: dict, tenant_id: Optional[str] = None):
    """
    Background worker that intercepts websocket broadcasts and sends actual browser Web Push notifications
    to the target user if they have registered a push subscription from their PWA.
    """
    event = message.get("event")
    title = ""
    body = ""
    target_user_id = None
    incidente_id = None
    
    if event == "nueva_cotizacion_recibida":
        title = "¡Un taller aceptó tu solicitud! 🛠️"
        body = f"El taller '{message.get('taller_nombre', 'Socio Autorizado')}' ha enviado una propuesta de cotización."
    elif event == "incidente_aceptado":
        title = "¡Servicio aceptado por taller! ✅"
        body = f"El taller '{message.get('incidente', {}).get('taller_nombre', 'Asignado')}' aceptó atender tu emergencia."
    elif event == "incidente_declinado":
        title = "¡Taller declinó el servicio! ⚠️"
        body = "El taller asignado ha cancelado tu atención por fuerza mayor. Reasignando de inmediato."
    elif event == "incidente_estado_actualizado" or event == "incidente_aceptado":
        new_status = message.get("incidente", {}).get("estado") or message.get("estado")
        if new_status == "en_camino":
            title = "¡El auxilio vial está en camino! 🚚💨"
            body = "El mecánico asignado ya se dirige hacia tu ubicación."
        elif new_status in ["atendido", "completado"]:
            title = "¡Servicio finalizado con éxito! 🎉"
            body = "El auxilio vial ha finalizado. Por favor, califica tu experiencia."
        elif new_status == "pendiente":
            title = "Tu emergencia ha sido re-clasificada 🔧"
            body = "El reporte ha regresado al estado de búsqueda activa de mecánicos."
            
    # Check workshop specific events
    if event == "nueva_asignacion_manual":
        title = "¡Nueva asignación manual! 🔧"
        body = "Se te ha asignado de manera directa un reporte de emergencia."
    elif event == "cotizacion_ganada":
        title = "¡Cotización ganada! 🏆"
        body = "El cliente ha aceptado tu propuesta. Envía al técnico de inmediato."
    elif event == "pago_completado":
        title = "¡Pago completado! 💰"
        cliente = message.get("cliente_nombre") or "El cliente"
        monto = message.get("monto_total")
        if monto:
            body = f"{cliente} ha completado el pago de {monto} exitosamente."
        else:
            body = f"{cliente} ha completado el pago exitosamente."

    if not title:
        return
        
    from app.core.database import async_session_maker
    from app.models.incidente import Incidente
    from app.models.usuario import Usuario
    from sqlalchemy.future import select
    
    # Identify target user
    if group.startswith("incidente_"):
        incidente_id = group.replace("incidente_", "")
        async with async_session_maker() as db:
            try:
                inc_res = await db.execute(select(Incidente).where(Incidente.id == incidente_id))
                incidente = inc_res.scalar_one_or_none()
                if incidente:
                    target_user_id = incidente.cliente_id
            except Exception as e:
                print(f"Error fetching incident for push: {e}")
                
    elif group.startswith("taller_"):
        taller_id = group.replace("taller_", "")
        target_user_id = taller_id
        incidente_id = message.get("incidente_id")

    if target_user_id:
        async with async_session_maker() as db:
            try:
                user_res = await db.execute(select(Usuario).where(Usuario.id == target_user_id))
                user = user_res.scalar_one_or_none()
                if user and user.push_subscription:
                    from pywebpush import webpush, WebPushException
                    from app.core.config import settings
                    
                    payload = {
                        "title": title,
                        "body": body,
                        "tag": event,
                        "url": "/dashboard/taller" if group.startswith("taller_") else (f"/dashboard/cliente/emergencia/{incidente_id}" if incidente_id else "/dashboard/cliente")
                    }
                    
                    webpush(
                        subscription_info=user.push_subscription,
                        data=json.dumps(payload),
                        vapid_private_key=settings.VAPID_PRIVATE_KEY,
                        vapid_claims={
                            "sub": settings.VAPID_CLAIM_EMAIL,
                        }
                    )
                    print(f"[Web Push] Notification successfully sent to {user.nombre}")
            except WebPushException as ex:
                print(f"[Web Push] Failed with exception: {ex}")
            except Exception as e:
                print(f"[Web Push] Unexpected error: {e}")


class ConnectionManager:
    def __init__(self):
        # Maps a tenant-namespaced group name "tenant_id:group" to active WebSockets
        self.active_connections: Dict[str, Set[WebSocket]] = {}

    def _get_tenant_group(self, group: str, tenant_id: Optional[str] = None) -> str:
        """Helper to prefix group with the active tenant ID if not already namespaced."""
        if ":" in group:
            return group
        if not tenant_id:
            from app.core.tenant import get_current_tenant
            tenant_id = get_current_tenant()
        return f"{tenant_id}:{group}"

    async def connect(self, websocket: WebSocket, group: str, tenant_id: Optional[str] = None, accept: bool = True):
        from starlette.websockets import WebSocketState
        if accept and websocket.client_state == WebSocketState.CONNECTING:
            await websocket.accept()
        tenant_group = self._get_tenant_group(group, tenant_id)
        if tenant_group not in self.active_connections:
            self.active_connections[tenant_group] = set()
        self.active_connections[tenant_group].add(websocket)
        print(f"WS Client connected to group: {tenant_group}. Total active groups: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket, group: str, tenant_id: Optional[str] = None):
        tenant_group = self._get_tenant_group(group, tenant_id)
        if tenant_group in self.active_connections:
            self.active_connections[tenant_group].discard(websocket)
            if not self.active_connections[tenant_group]:
                del self.active_connections[tenant_group]
        print(f"WS Client disconnected from group: {tenant_group}")

    async def send_personal_message(self, message: dict, websocket: WebSocket):
        await websocket.send_text(json.dumps(message))

    async def broadcast_to_group(self, group: str, message: dict, tenant_id: Optional[str] = None):
        tenant_group = self._get_tenant_group(group, tenant_id)
        if tenant_group in self.active_connections:
            payload = json.dumps(message)
            disconnected_sockets = set()
            for connection in self.active_connections[tenant_group]:
                try:
                    await connection.send_text(payload)
                except Exception as e:
                    print(f"Error broadcasting to socket in {tenant_group}: {e}")
                    disconnected_sockets.add(connection)
            
            # Clean up dead sockets
            for socket in disconnected_sockets:
                self.active_connections[tenant_group].discard(socket)
            if not self.active_connections[tenant_group]:
                del self.active_connections[tenant_group]

        # Trigger Web Push notification in the background
        asyncio.create_task(trigger_push_notifications_for_group(group, message, tenant_id))

# Global manager instance
notification_manager = ConnectionManager()
