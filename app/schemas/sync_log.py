from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class SyncLogOut(BaseModel):
    id: str
    tenant_id: str
    device_id: Optional[str] = None
    incidente_id: Optional[str] = None
    local_id: str
    status: str
    timestamp: datetime

    class Config:
        from_attributes = True
