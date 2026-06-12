from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from app.services.notificaciones import notification_manager

router = APIRouter(prefix="/ws", tags=["websockets"])

@router.websocket("/incidente/{incidente_id}")
async def ws_incidente_endpoint(websocket: WebSocket, incidente_id: str):
    """
    WebSocket endpoint for clients to receive real-time tracking updates,
    such as technician movement, ETA recalculations, and state updates.
    """
    tenant_id = websocket.query_params.get("tenant_id") or websocket.headers.get("X-Tenant-ID")
    if not tenant_id:
        raise HTTPException(status_code=400, detail="Tenant requerido")
        
    group_name = f"incidente_{incidente_id}"
    await notification_manager.connect(websocket, group_name, tenant_id=tenant_id)
    try:
        # Keep connection open and listen for client messages if any
        while True:
            data = await websocket.receive_text()
            print(f"Received from client WS {incidente_id} ({tenant_id}): {data}")
    except WebSocketDisconnect:
        notification_manager.disconnect(websocket, group_name, tenant_id=tenant_id)
    except Exception as e:
        print(f"WebSocket error in {group_name} ({tenant_id}): {e}")
        notification_manager.disconnect(websocket, group_name, tenant_id=tenant_id)

@router.websocket("/taller/{taller_id}")
async def ws_taller_endpoint(websocket: WebSocket, taller_id: str):
    """
    WebSocket endpoint for workshops to listen to their private queue
    AND the global 'taller_broadcast' group for manual claims.
    """
    tenant_id = websocket.query_params.get("tenant_id") or websocket.headers.get("X-Tenant-ID")
    if not tenant_id:
        raise HTTPException(status_code=400, detail="Tenant requerido")
        
    private_group = f"taller_{taller_id}"
    broadcast_group = "taller_broadcast"
    
    # Connect workshop to both private and broadcast group
    await notification_manager.connect(websocket, private_group, tenant_id=tenant_id, accept=True)
    await notification_manager.connect(websocket, broadcast_group, tenant_id=tenant_id, accept=False)
    
    try:
        while True:
            data = await websocket.receive_text()
            print(f"Received from workshop WS {taller_id} ({tenant_id}): {data}")
    except WebSocketDisconnect:
        notification_manager.disconnect(websocket, private_group, tenant_id=tenant_id)
        notification_manager.disconnect(websocket, broadcast_group, tenant_id=tenant_id)
    except Exception as e:
        print(f"WebSocket error in workshop {taller_id} ({tenant_id}): {e}")
        notification_manager.disconnect(websocket, private_group, tenant_id=tenant_id)
        notification_group = "taller_broadcast"
        notification_manager.disconnect(websocket, broadcast_group, tenant_id=tenant_id)
