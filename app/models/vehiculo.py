from sqlalchemy import Column, String, ForeignKey
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import GUID, get_uuid

class Vehiculo(Base):
    __tablename__ = "vehiculos"

    id = Column(GUID, primary_key=True, default=get_uuid)
    tenant_id = Column(String, default="auxilio-norte", nullable=False, index=True)
    usuario_id = Column(GUID, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    marca = Column(String, nullable=False)
    modelo = Column(String, nullable=False)
    año = Column(String, nullable=False)
    placa = Column(String, unique=True, index=True, nullable=False)
    color = Column(String, nullable=False)

    # Relationships
    usuario = relationship("Usuario", back_populates="vehiculos")
    incidentes = relationship("Incidente", back_populates="vehiculo", cascade="all, delete-orphan")
