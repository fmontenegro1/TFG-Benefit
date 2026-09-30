import logging
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# El archivo .env se busca en la raíz del repositorio, sin importar desde qué
# carpeta se levante el backend.
ROOT_DIR = Path(__file__).resolve().parents[2]

logger = logging.getLogger("benefit.config")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    # Base de datos: obligatorias, se leen del archivo .env (ver .env.example).
    # No hay credenciales por defecto en el código.
    DATABASE_URL: str
    DATABASE_URL_SYNC: str

    # Autenticación
    JWT_SECRET: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    # Orígenes permitidos para CORS (el dashboard Streamlit)
    CORS_ORIGINS: str = "http://localhost:8501,http://127.0.0.1:8501"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.JWT_SECRET:
        # Sin secreto configurado se genera uno aleatorio por ejecución: los tokens
        # dejan de ser válidos al reiniciar la API, pero nunca hay un secreto fijo
        # versionado en el repositorio.
        settings.JWT_SECRET = secrets.token_urlsafe(48)
        logger.warning("JWT_SECRET no está definido en .env: se generó uno temporal.")
    return settings
