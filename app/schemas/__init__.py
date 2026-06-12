from app.schemas.auth import (
    Token,
    TokenData,
    UserLogin,
    UserRegisterCliente,
    UserRegisterTaller,
    UserOut
)
from app.schemas.cliente import (
    VehiculoCreate,
    VehiculoOut,
    ClientePerfilUpdate,
    ClientePerfilOut
)
from app.schemas.taller import (
    TallerOut,
    TallerUpdate,
    TecnicoCreate,
    TecnicoOut,
    TecnicoUbicacionUpdate,
    TallerDisponibilidadUpdate
)
from app.schemas.incidente import (
    EvidenciaOut,
    EstadoLogOut,
    PagoOut,
    IncidenteCreate,
    IncidenteOut,
    IncidenteDetalleOut,
    IncidenteUbicacionOut
)

__all__ = [
    "Token",
    "TokenData",
    "UserLogin",
    "UserRegisterCliente",
    "UserRegisterTaller",
    "UserOut",
    "VehiculoCreate",
    "VehiculoOut",
    "ClientePerfilUpdate",
    "ClientePerfilOut",
    "TallerOut",
    "TallerUpdate",
    "TecnicoCreate",
    "TecnicoOut",
    "TecnicoUbicacionUpdate",
    "TallerDisponibilidadUpdate",
    "EvidenciaOut",
    "EstadoLogOut",
    "PagoOut",
    "IncidenteCreate",
    "IncidenteOut",
    "IncidenteDetalleOut",
    "IncidenteUbicacionOut"
]
