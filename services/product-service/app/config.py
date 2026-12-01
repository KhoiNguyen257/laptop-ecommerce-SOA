from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PRODUCT_DB_URL: str = "mongodb://soa_admin:soa_secret_123@127.0.0.1:27017/product_db?authSource=admin"
    PRODUCT_DB_NAME: str = "product_db"
    INTERNAL_API_KEY: str = "khoa_bi_mat_xac_thuc_giao_tiep_noi_bo_giua_cac_service"
    RESERVATION_EXPIRE_MINUTES: int = 15
    AUTO_SEED_LAPTOPS: bool = True

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()