from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    AUTH_DB_URL: str = "postgresql://soa_admin:soa_secret_123@127.0.0.1:5431/auth_db"
    JWT_SECRET_KEY: str = "laptop_soa_super_secret_jwt_key_2026_32chars_min"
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
