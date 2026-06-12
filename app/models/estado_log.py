from datetime import datetime
from sqlalchemy import Column, String, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import GUID, get_uuid

class EstadoLog(Base):
    __tablename__ = "estado_logs"

    id = Column(GUID, primary_key=True, default=get_uuid)
    tenant_id = Column(String, default="auxilio-norte", nullable=False, index=True)
    incidente_id = Column(GUID, ForeignKey("incidentes.id", ondelete="CASCADE"), nullable=False)
    
    estado_anterior = Column(String, nullable=True)
    estado_nuevo = Column(String, nullable=False)
    
    timestamp = Column(DateTime, default=datetime.utcnow)
    nota = Column(String, nullable=True)
    
    # Can refer to a user ID or service/system identifier
    actor_id = Column(String, nullable=True)

    # Relationships
    incidente = relationship("Incidente", back_populates="estado_logs")
