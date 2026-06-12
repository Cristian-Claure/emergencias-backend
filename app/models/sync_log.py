from datetime import datetime
from sqlalchemy import Column, String, DateTime
from app.core.database import Base
from app.models.base import GUID, get_uuid

class SyncLog(Base):
    __tablename__ = "sync_logs"

    id = Column(GUID, primary_key=True, default=get_uuid)
    tenant_id = Column(String, default="auxilio-norte", nullable=False, index=True)
    device_id = Column(String, nullable=True)
    incidente_id = Column(String, nullable=True)  # Server-side incident UUID
    local_id = Column(String, nullable=False, index=True)  # Offline client UUID
    status = Column(String, default="success", nullable=False)  # success | failed
    timestamp = Column(DateTime, default=datetime.utcnow)
