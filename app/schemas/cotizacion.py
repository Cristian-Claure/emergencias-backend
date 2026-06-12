from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from app.schemas.taller import TallerOut

class CotizacionCreate(BaseModel):
    incidente_id: str
    monto: float
    descripcion: str
    tiempo_estimado: str

class CotizacionOut(BaseModel):
    id: str
    tenant_id: str
    incidente_id: str
    taller_id: str
    monto: float
    descripcion: str
    tiempo_estimado: str
    estado: str
    created_at: datetime
    taller: Optional[TallerOut] = None

    class Config:
        from_attributes = True
