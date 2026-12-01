from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    ORDER_DB_URL: str = "postgresql://soa_admin:soa_secret_123@127.0.0.1:5435/order_db"
    PRODUCT_SERVICE_URL: str = "http://127.0.0.1:8002"
    INTERNAL_API_KEY: str = "khoa_bi_mat_xac_thuc_giao_tiep_noi_bo_giua_cac_service"
    INTERNAL_HTTP_TIMEOUT: float = 5.0

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()