from sqlalchemy import Column, String
from app.core.database import Base

class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(String, primary_key=True)  # unique string identifier like 'auxilio-norte'
    nombre = Column(String, nullable=False)  # human-readable name like 'Auxilio Norte'
