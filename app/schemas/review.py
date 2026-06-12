from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

class ReviewCreate(BaseModel):
    incidente_id: str
    taller_id: str
    calificacion: float = Field(..., ge=1.0, le=5.0)
    comentario: Optional[str] = None

class ReviewOut(BaseModel):
    id: str
    tenant_id: str
    incidente_id: str
    taller_id: str
    cliente_id: str
    calificacion: float
    comentario: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
