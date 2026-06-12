import os
from typing import List
from pydantic import AnyHttpUrl, EmailStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "Plataforma Inteligente de Emergencias Vehiculares"
    API_V1_STR: str = "/api/v1"
    
    # Database Settings
    # Default is SQLite for super simple local execution without setups
    DATABASE_URL: str = "sqlite+aiosqlite:///./emergencias.db"
    
    # Redis for Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_TASK_ALWAYS_EAGER: bool = False  # Set to True locally if Redis is not running
    
    # JWT Security
    JWT_SECRET_KEY: str = "supersecretkeyforlocalemergenciasvehicularestokenvalidation"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    
    # Web Push VAPID Settings
    VAPID_PUBLIC_KEY: str = "BJJFZUAcvCNugOTLfxaDogLtN8SSQVUelrORKIDh8twaU4xwQ-46n0WGQappdMEKnHiZ83tW1r6Q9k-KBJxzKOk"
    VAPID_PRIVATE_KEY: str = "BKOKvzp3a7A963CND0-evpYiLgyXJgFs4qBPD9HK8nI"
    VAPID_CLAIM_EMAIL: str = "mailto:httprene2021@gmail.com"
    
    # Google Cloud
    GEMINI_API_KEY: str = ""
    GCP_PROJECT_ID: str = ""
    GCP_LOCATION: str = "us-central1"
    GOOGLE_MAPS_API_KEY: str = ""
    GCS_BUCKET_NAME: str = "si2-uagrm-emergencias-media"
    GOOGLE_APPLICATION_CREDENTIALS: str = ""
    DISABLE_IA: bool = True
    DISABLE_IA_MEDIA: bool = False


    
    # Stripe
    STRIPE_SECRET_KEY: str = ""
    STRIPE_PUBLISHABLE_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    
    # SQLAdmin
    SQLADMIN_SECRET_KEY: str = "supersecretkeyforsqladminsessioncookievalidation"
    
    CORS_ORIGINS: List[str] = [
        "http://localhost:4200",
        "http://127.0.0.1:4200",
        "http://localhost:8000",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://frontend-si2-taller-802405415251.us-central1.run.app",
        "https://taller-front-sw.vercel.app"
    ]
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

settings = Settings()

# Parse comma or semicolon-separated FRONTEND_URL dynamically to allow CORS origins
frontend_env = os.getenv("FRONTEND_URL")
if frontend_env:
    # Normalize separators (semicolons to commas)
    frontend_env_normalized = frontend_env.replace(";", ",")
    for url in frontend_env_normalized.split(","):
        stripped = url.strip()
        if stripped:
            if stripped not in settings.CORS_ORIGINS:
                settings.CORS_ORIGINS.append(stripped)
            no_slash = stripped.rstrip("/")
            if no_slash not in settings.CORS_ORIGINS:
                settings.CORS_ORIGINS.append(no_slash)


def stripe_secret_key_valid() -> bool:
    key = (settings.STRIPE_SECRET_KEY or "").strip()
    return key.startswith("sk_")


def stripe_publishable_key_valid() -> bool:
    key = (settings.STRIPE_PUBLISHABLE_KEY or "").strip()
    return key.startswith("pk_")


# Dynamic auto-detection of Google Cloud Project ID for Vertex AI on Cloud Run
if not settings.GCP_PROJECT_ID:
    gcp_project = os.environ.get("GCP_PROJECT_ID") or os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("PROJECT_ID")
    if gcp_project:
        settings.GCP_PROJECT_ID = gcp_project
    else:
        try:
            import google.auth
            _, credentials_project = google.auth.default()
            if credentials_project:
                settings.GCP_PROJECT_ID = credentials_project
                print(f"Auto-detected Google Cloud Project ID via google-auth: {settings.GCP_PROJECT_ID}")
        except Exception:
            pass
