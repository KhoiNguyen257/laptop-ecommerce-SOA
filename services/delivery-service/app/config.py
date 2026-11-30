from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    DELIVERY_DB_URL: str = "postgresql://soa_admin:soa_secret_123@127.0.0.1:5434/delivery_db"
    ORDER_SERVICE_URL: str = "http://127.0.0.1:8003"
    INTERNAL_API_KEY: str = "khoa_bi_mat_xac_thuc_giao_tiep_noi_bo_giua_cac_service"
    DELIVERY_MODE: str = "mock"

    GHN_API_URL: str = "https://dev-online-gateway.ghn.vn/shiip/public-api"
    GHN_TOKEN: str = ""
    GHN_SHOP_ID: str = ""
    GHN_FROM_DISTRICT_ID: int = 1442
    GHN_WEBHOOK_TOKEN: str = "dev-ghn-webhook-secret"

    model_config = SettingsConfigDict(
        env_file=(".env", str(ROOT_ENV)),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
