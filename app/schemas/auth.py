from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List
from datetime import datetime

class Token(BaseModel):
    access_token: str
    token_type: str
    user_type: str

class TokenData(BaseModel):
    email: Optional[str] = None
    user_id: Optional[str] = None
    user_type: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserRegisterCliente(BaseModel):
    nombre: str = Field(..., min_length=2)
    email: EmailStr
    telefono: str
    password: str = Field(..., min_length=6)

class UserRegisterTaller(BaseModel):
    nombre: str = Field(..., min_length=2)
    email: EmailStr
    telefono: str
    password: str = Field(..., min_length=6)
    direccion: str
    latitud: float
    longitud: float
    especialidades: List[str] = Field(default_factory=list)

class UserOut(BaseModel):
    id: str
    nombre: str
    email: EmailStr
    telefono: str
    tipo: str
    created_at: datetime

    class Config:
        from_attributes = True

class PushKeys(BaseModel):
    p256dh: str
    auth: str

class PushSubscriptionModel(BaseModel):
    endpoint: str
    keys: PushKeys

