from pydantic import BaseModel, Field
from typing import Optional, List
from app.schemas.auth import UserOut

class VehiculoCreate(BaseModel):
    marca: str
    modelo: str
    año: str
    placa: str
    color: str

class VehiculoOut(BaseModel):
    id: str
    usuario_id: str
    marca: str
    modelo: str
    año: str
    placa: str
    color: str

    class Config:
        from_attributes = True

class ClientePerfilUpdate(BaseModel):
    nombre: Optional[str] = None
    telefono: Optional[str] = None

class ClientePerfilOut(BaseModel):
    id: str
    nombre: str
    email: str
    telefono: str
    tipo: str
    vehiculos: List[VehiculoOut] = []
    has_push_subscription: bool = False

    class Config:
        from_attributes = True
