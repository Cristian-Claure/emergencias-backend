from contextvars import ContextVar
from fastapi import Request
from typing import Optional

# Thread-safe ContextVar to hold the active tenant_id for the current request context.
# Default is "auxilio-norte".
tenant_var: ContextVar[str] = ContextVar("tenant_id", default="auxilio-norte")

def get_current_tenant() -> str:
    """Retrieve the tenant_id in the current request context."""
    return tenant_var.get()

def set_current_tenant(tenant_id: str):
    """Set the tenant_id for the current request context."""
    tenant_var.set(tenant_id)
