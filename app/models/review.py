from datetime import datetime
from sqlalchemy import Column, String, ForeignKey, Float, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import GUID, get_uuid

class Review(Base):
    __tablename__ = "reviews"

    id = Column(GUID, primary_key=True, default=get_uuid)
    tenant_id = Column(String, default="auxilio-norte", nullable=False, index=True)
    incidente_id = Column(GUID, ForeignKey("incidentes.id", ondelete="CASCADE"), nullable=False)
    taller_id = Column(GUID, ForeignKey("talleres.id", ondelete="CASCADE"), nullable=False)
    cliente_id = Column(GUID, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    
    calificacion = Column(Float, nullable=False)  # Rating from 1.0 to 5.0
    comentario = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    incidente = relationship("Incidente", backref="reviews")
    taller = relationship("Taller", backref="reviews")
    cliente = relationship("Usuario", backref="reviews")
