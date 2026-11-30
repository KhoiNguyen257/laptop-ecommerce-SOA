from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    JWT_SECRET_KEY: str = "laptop_soa_super_secret_jwt_key_2026_32chars_min"
    JWT_ALGORITHM: str = "HS256"

    AUTH_SERVICE_URL: str = "http://127.0.0.1:8001"
    PRODUCT_SERVICE_URL: str = "http://127.0.0.1:8002"
    ORDER_SERVICE_URL: str = "http://127.0.0.1:8003"
    PAYMENT_SERVICE_URL: str = "http://127.0.0.1:8004"
    DELIVERY_SERVICE_URL: str = "http://127.0.0.1:8005"

    PROXY_TIMEOUT_SECONDS: float = 10.0

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def service_urls(self) -> dict[str, str]:
        return {
            "auth": self.AUTH_SERVICE_URL.rstrip("/"),
            "product": self.PRODUCT_SERVICE_URL.rstrip("/"),
            "order": self.ORDER_SERVICE_URL.rstrip("/"),
            "payment": self.PAYMENT_SERVICE_URL.rstrip("/"),
            "delivery": self.DELIVERY_SERVICE_URL.rstrip("/"),
        }


settings = Settings()
