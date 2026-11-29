from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    AUTH_DB_URL: str = "postgresql://soa_admin:soa_secret_123@localhost:5431/auth_db"
    JWT_SECRET: str = "super-secret-jwt-key-change-in-prod"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 120
    DEFAULT_ADMIN_EMAIL: str = "admin@laptopsoa.vn"
    DEFAULT_ADMIN_PASSWORD: str = "Admin@123"

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()