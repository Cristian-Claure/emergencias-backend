from datetime import datetime
from sqlalchemy import Column, String, DateTime, JSON
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import GUID, get_uuid

class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(GUID, primary_key=True, default=get_uuid)
    tenant_id = Column(String, default="auxilio-norte", nullable=False, index=True)
    nombre = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    telefono = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    tipo = Column(String, default="cliente")  # cliente | admin | taller
    created_at = Column(DateTime, default=datetime.utcnow)
    push_subscription = Column(JSON, nullable=True)

    @property
    def has_push_subscription(self) -> bool:
        return self.push_subscription is not None

    # Relationships
    vehiculos = relationship("Vehiculo", back_populates="usuario", cascade="all, delete-orphan")
    incidentes = relationship("Incidente", back_populates="cliente", cascade="all, delete-orphan")

