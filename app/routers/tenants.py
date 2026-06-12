from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from typing import List
from pydantic import BaseModel, EmailStr
import re

from app.core.database import get_db
from app.models.tenant import Tenant
from app.models.usuario import Usuario
from app.models.taller import Taller
from app.models.tecnico import Tecnico
from app.core.security import get_password_hash

router = APIRouter(prefix="/tenants", tags=["tenants"])

class TenantOut(BaseModel):
    id: str
    nombre: str

    model_config = {
        "from_attributes": True
    }

class TenantCreate(BaseModel):
    id: str
    nombre: str
    admin_nombre: str
    admin_email: EmailStr
    admin_telefono: str
    admin_password: str

class TenantResponse(BaseModel):
    id: str
    nombre: str
    admin_email: str

    model_config = {
        "from_attributes": True
    }

@router.get("/", response_model=List[TenantOut])
async def list_tenants(db: AsyncSession = Depends(get_db)):
    stmt = select(Tenant)
    result = await db.execute(stmt)
    tenants = result.scalars().all()
    return tenants

@router.post("/", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
async def create_tenant(tenant_in: TenantCreate, db: AsyncSession = Depends(get_db)):
    # 1. Normalize and validate tenant slug (id)
    tenant_id = tenant_in.id.strip().lower()
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El identificador de inquilino (ID) no puede estar vacío."
        )
    
    # Allow alphanumeric and hyphens
    if not re.match(r"^[a-z0-9\-]+$", tenant_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El identificador de inquilino (ID) solo puede contener letras minúsculas, números y guiones."
        )

    # 2. Check if Tenant already exists
    result = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
    if result.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El identificador de inquilino (ID) ya está registrado."
        )

    # 3. Check if admin email already exists globally
    admin_email = tenant_in.admin_email.strip().lower()
    result_user = await db.execute(select(Usuario).where(Usuario.email == admin_email))
    if result_user.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El correo electrónico del administrador ya está registrado en el sistema."
        )

    try:
        # 4. Create Tenant
        new_tenant = Tenant(id=tenant_id, nombre=tenant_in.nombre.strip())
        db.add(new_tenant)

        # 5. Create Admin User
        hashed_password = get_password_hash(tenant_in.admin_password)
        new_admin = Usuario(
            nombre=tenant_in.admin_nombre.strip(),
            email=admin_email,
            telefono=tenant_in.admin_telefono.strip(),
            password_hash=hashed_password,
            tipo="admin",
            tenant_id=tenant_id
        )
        db.add(new_admin)
        await db.flush()  # flush to generate IDs and enforce constraints

        # 6. Create Seed Workshops (2 workshops)
        h_taller_default = get_password_hash("taller")  # default password for workshop users
        
        workshops_to_create = [
            {
                "nombre": f"Taller Central - {tenant_in.nombre.strip()}",
                "email": f"taller1-{tenant_id}@emergencias.com",
                "telefono": tenant_in.admin_telefono.strip(),
                "direccion": "Av. Principal, Edificio Central",
                "latitud": -17.7833,
                "longitud": -63.1821,
                "especialidades": ["motor", "frenos", "batería", "llanta"],
                "techs": ["Carlos Mamani", "Pedro López"]
            },
            {
                "nombre": f"Taller Rápido - {tenant_in.nombre.strip()}",
                "email": f"taller2-{tenant_id}@emergencias.com",
                "telefono": tenant_in.admin_telefono.strip(),
                "direccion": "Av. Periférica, Local 12",
                "latitud": -17.7650,
                "longitud": -63.1950,
                "especialidades": ["remolque", "motor", "llanta"],
                "techs": ["Miguel Rojas", "José Flores"]
            }
        ]

        for ws in workshops_to_create:
            # Create user for the workshop
            ws_user = Usuario(
                nombre=ws["nombre"],
                email=ws["email"],
                telefono=ws["telefono"],
                password_hash=h_taller_default,
                tipo="taller",
                tenant_id=tenant_id
            )
            db.add(ws_user)
            await db.flush()

            # Create Taller profile (matching ws_user.id)
            taller_profile = Taller(
                id=ws_user.id,
                nombre=ws["nombre"],
                email=ws["email"],
                telefono=ws["telefono"],
                direccion=ws["direccion"],
                latitud=ws["latitud"],
                longitud=ws["longitud"],
                especialidades=ws["especialidades"],
                comision_porcentaje=10.0,
                activo=True,
                rating=4.5,
                tenant_id=tenant_id
            )
            db.add(taller_profile)
            await db.flush()

            # Create Technicians for this workshop
            for tech_name in ws["techs"]:
                tech = Tecnico(
                    taller_id=taller_profile.id,
                    nombre=tech_name,
                    telefono="+59170000000",
                    disponible=True,
                    latitud=ws["latitud"],
                    longitud=ws["longitud"],
                    tenant_id=tenant_id
                )
                db.add(tech)

        # Commit all changes
        await db.commit()
        return TenantResponse(
            id=tenant_id,
            nombre=new_tenant.nombre,
            admin_email=admin_email
        )

    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al crear el inquilino en la base de datos: {str(e)}"
        )

