from datetime import datetime
from sqlalchemy import Column, String, ForeignKey, Float, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import GUID, get_uuid

class Pago(Base):
    __tablename__ = "pagos"

    id = Column(GUID, primary_key=True, default=get_uuid)
    tenant_id = Column(String, default="auxilio-norte", nullable=False, index=True)
    incidente_id = Column(GUID, ForeignKey("incidentes.id", ondelete="CASCADE"), nullable=False)
    
    monto_total = Column(Float, nullable=False)
    comision_plataforma = Column(Float, default=10.0)  # 10%
    
    stripe_payment_intent_id = Column(String, unique=True, index=True, nullable=True)
    
    # estado: pendiente | completado | fallido
    estado = Column(String, default="pendiente", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    incidente = relationship("Incidente", back_populates="pagos")
