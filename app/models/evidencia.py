from sqlalchemy import Column, String, ForeignKey, JSON, Text
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import GUID, get_uuid

class Evidencia(Base):
    __tablename__ = "evidencias"

    id = Column(GUID, primary_key=True, default=get_uuid)
    tenant_id = Column(String, default="auxilio-norte", nullable=False, index=True)
    incidente_id = Column(GUID, ForeignKey("incidentes.id", ondelete="CASCADE"), nullable=False)
    
    # tipo: imagen | audio | texto
    tipo = Column(String, nullable=False)
    url_gcs = Column(String, nullable=False)
    
    # Transcriptions (for audio)
    transcripcion = Column(Text, nullable=True)
    
    # Analysis JSON (from Gemini)
    analisis_ia = Column(JSON, nullable=True)

    # Relationships
    incidente = relationship("Incidente", back_populates="evidencias")
