from sqladmin.authentication import AuthenticationBackend
from starlette.requests import Request
from starlette.responses import RedirectResponse
from sqlalchemy import select
from app.core.database import async_session_maker
from app.models.usuario import Usuario
from app.core.security import verify_password
from app.core.config import settings

class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        email = form.get("username")
        password = form.get("password")

        if not email or not password:
            return False

        async with async_session_maker() as session:
            try:
                result = await session.execute(
                    select(Usuario).where(Usuario.email == email)
                )
                user = result.scalars().first()
                if user and verify_password(password, user.password_hash):
                    if user.tipo == "admin":
                        request.session.update({
                            "user_id": str(user.id),
                            "user_email": user.email,
                            "user_nombre": user.nombre
                        })
                        return True
            except Exception as e:
                print(f"Error during admin login: {e}")
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool | RedirectResponse:
        user_id = request.session.get("user_id")
        
        # If not logged in, redirect to login page
        if not user_id:
            return RedirectResponse(request.url_for("admin:login"))
            
        return True

admin_auth = AdminAuth(secret_key=settings.SQLADMIN_SECRET_KEY)
