from sqlalchemy import Column, String, ForeignKey, Boolean, Float
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import GUID, get_uuid, get_geometry_column

class Tecnico(Base):
    __tablename__ = "tecnicos"

    id = Column(GUID, primary_key=True, default=get_uuid)
    tenant_id = Column(String, default="auxilio-norte", nullable=False, index=True)
    taller_id = Column(GUID, ForeignKey("talleres.id", ondelete="CASCADE"), nullable=False)
    nombre = Column(String, nullable=False)
    telefono = Column(String, nullable=False)
    disponible = Column(Boolean, default=True)
    
    # Real-time coordinates
    latitud = Column(Float, nullable=True)
    longitud = Column(Float, nullable=True)
    
    # Real-time PostGIS location
    ubicacion_actual = get_geometry_column()

    # Relationships
    taller = relationship("Taller", back_populates="tecnicos")
    incidentes = relationship("Incidente", back_populates="tecnico")

from sqlalchemy import event
from app.models.base import set_geometry_point

@event.listens_for(Tecnico, "before_insert")
@event.listens_for(Tecnico, "before_update")
def set_tecnico_geometry(mapper, connection, target):
    target.ubicacion_actual = set_geometry_point(target.latitud, target.longitud)

