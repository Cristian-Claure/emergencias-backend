from datetime import datetime
from sqlalchemy import Column, String, ForeignKey, Float, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import GUID, get_uuid

class Cotizacion(Base):
    __tablename__ = "cotizaciones"

    id = Column(GUID, primary_key=True, default=get_uuid)
    tenant_id = Column(String, default="auxilio-norte", nullable=False, index=True)
    incidente_id = Column(GUID, ForeignKey("incidentes.id", ondelete="CASCADE"), nullable=False)
    taller_id = Column(GUID, ForeignKey("talleres.id", ondelete="CASCADE"), nullable=False)
    
    monto = Column(Float, nullable=False)
    descripcion = Column(String, nullable=False)
    tiempo_estimado = Column(String, nullable=False)  # e.g., "30 min", "1 hora"
    
    # estado: pendiente | aceptada | rechazada
    estado = Column(String, default="pendiente", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    incidente = relationship("Incidente", backref="cotizaciones")
    taller = relationship("Taller", backref="cotizaciones")
