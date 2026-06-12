from pydantic import BaseModel, Field, EmailStr
from typing import Optional, List

class TallerOut(BaseModel):
    id: str
    nombre: str
    email: EmailStr
    telefono: str
    direccion: str
    latitud: float
    longitud: float
    especialidades: List[str]
    comision_porcentaje: float
    activo: bool
    rating: float
    total_tecnicos: Optional[int] = 0
    tecnicos_disponibles: Optional[int] = 0

    class Config:
        from_attributes = True

class TallerUpdate(BaseModel):
    nombre: Optional[str] = None
    telefono: Optional[str] = None
    direccion: Optional[str] = None
    latitud: Optional[float] = None
    longitud: Optional[float] = None
    especialidades: Optional[List[str]] = None
    activo: Optional[bool] = None

class TecnicoCreate(BaseModel):
    nombre: str
    telefono: str
    disponible: Optional[bool] = True
    taller_id: Optional[str] = None

class TecnicoOut(BaseModel):
    id: str
    taller_id: str
    nombre: str
    telefono: str
    disponible: bool
    latitud: Optional[float] = None
    longitud: Optional[float] = None

    class Config:
        from_attributes = True

class TecnicoUbicacionUpdate(BaseModel):
    latitud: float
    longitud: float

class TallerDisponibilidadUpdate(BaseModel):
    activo: bool
