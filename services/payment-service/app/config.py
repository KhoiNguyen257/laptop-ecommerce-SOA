from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

_parents = Path(__file__).resolve().parents
ROOT_ENV = (_parents[3] / ".env") if len(_parents) > 3 else Path(".env")

class Settings(BaseSettings):
    PAYMENT_DB_URL: str = "postgresql://soa_admin:soa_secret_123@127.0.0.1:5433/payment_db"
    ORDER_SERVICE_URL: str = "http://127.0.0.1:8003"
    INTERNAL_API_KEY: str = "khoa_bi_mat_xac_thuc_giao_tiep_noi_bo_giua_cac_service"
    PAYMENT_MODE: str = "mock"

    VNPAY_TMN_CODE: str = "DEMO_TMN_CODE"
    VNPAY_HASH_SECRET: str = "DEMO_HASH_SECRET_KEY_123456"
    VNPAY_PAYMENT_URL: str = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
    VNPAY_RETURN_URL: str = "http://localhost:8000/api/v1/payments/vnpay-return"

    model_config = SettingsConfigDict(
        env_file=(".env", str(ROOT_ENV)),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
