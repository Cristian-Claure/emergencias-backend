from pydantic import BaseModel, Field, field_validator, ConfigDict
from typing import Optional, List, Any
from datetime import datetime
from uuid import UUID
from app.schemas.taller import TallerOut, TecnicoOut
from app.schemas.auth import UserOut
from app.schemas.cliente import VehiculoOut

class EvidenciaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    incidente_id: UUID
    tipo: str
    url_gcs: str
    transcripcion: Optional[str] = None
    analisis_ia: Optional[Any] = None

class EstadoLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    incidente_id: UUID
    estado_anterior: Optional[str] = None
    estado_nuevo: str
    timestamp: datetime
    nota: Optional[str] = None
    actor_id: Optional[str] = None

class PagoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    incidente_id: UUID
    monto_total: float
    comision_plataforma: float
    stripe_payment_intent_id: Optional[str] = None
    estado: str
    created_at: datetime

class IncidenteCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    vehiculo_id: UUID
    latitud: float
    longitud: float
    descripcion_texto: Optional[str] = None

    @field_validator('latitud')
    @classmethod
    def validate_latitude(cls, v: float) -> float:
        if v == 0.0:
            raise ValueError("Coordenadas inválidas")
        if not (-90.0 <= v <= 90.0):
            raise ValueError("La latitud debe estar entre -90 y 90 grados")
        return v

    @field_validator('longitud')
    @classmethod
    def validate_longitude(cls, v: float) -> float:
        if v == 0.0:
            raise ValueError("Coordenadas inválidas")
        if not (-180.0 <= v <= 180.0):
            raise ValueError("La longitud debe estar entre -180 y 180 grados")
        return v

class IncidenteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    tenant_id: str
    local_id: Optional[str] = None
    cliente_id: UUID
    vehiculo_id: UUID
    latitud: float
    longitud: float
    descripcion_texto: Optional[str] = None
    estado: str
    tipo_problema: str
    prioridad: str
    confianza_ia: float
    taller_id: Optional[UUID] = None
    tecnico_id: Optional[UUID] = None
    resumen_ia: Optional[Any] = None
    costo_final: Optional[float] = None
    created_at: datetime
    updated_at: datetime

    cliente: Optional[UserOut] = None
    vehiculo: Optional[VehiculoOut] = None
    taller: Optional[TallerOut] = None
    tecnico: Optional[TecnicoOut] = None
    pagos: List[PagoOut] = []

class IncidenteDetalleOut(IncidenteOut):
    model_config = ConfigDict(from_attributes=True)
    
    evidencias: List[EvidenciaOut] = []
    taller: Optional[TallerOut] = None
    tecnico: Optional[TecnicoOut] = None
    pagos: List[PagoOut] = []
    estado_logs: List[EstadoLogOut] = []

class IncidenteUbicacionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    incidente_id: UUID
    incidente_latitud: float
    incidente_longitud: float
    tecnico_id: Optional[UUID] = None
    tecnico_latitud: Optional[float] = None
    tecnico_longitud: Optional[float] = None
    taller_latitud: Optional[float] = None
    taller_longitud: Optional[float] = None
    estado: str
    eta_minutos: Optional[int] = None

class OfflineIncidenteSync(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    local_id: str
    vehiculo_id: UUID
    latitud: float
    longitud: float
    descripcion_texto: Optional[str] = None
    tipo_problema: Optional[str] = "incierto"
    prioridad: Optional[str] = "baja"
    device_id: Optional[str] = None

    @field_validator('latitud')
    @classmethod
    def validate_latitude(cls, v: float) -> float:
        if v == 0.0:
            raise ValueError("Coordenadas inválidas")
        if not (-90.0 <= v <= 90.0):
            raise ValueError("La latitud debe estar entre -90 y 90 grados")
        return v

    @field_validator('longitud')
    @classmethod
    def validate_longitude(cls, v: float) -> float:
        if v == 0.0:
            raise ValueError("Coordenadas inválidas")
        if not (-180.0 <= v <= 180.0):
            raise ValueError("La longitud debe estar entre -180 y 180 grados")
        return v
