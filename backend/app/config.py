from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:admin@localhost:5432/benefit"
    DATABASE_URL_SYNC: str = "postgresql://postgres:admin@localhost:5432/benefit"

    # Auth
    JWT_SECRET: str = "super-secret-key-change-in-prod"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    # Storage
    DUCKDB_PATH: str = "./warehouse.duckdb"
    UPLOAD_DIR: str = "./uploads"

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()