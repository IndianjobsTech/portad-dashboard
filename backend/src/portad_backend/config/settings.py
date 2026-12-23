from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PORTAD_",
        case_sensitive=False,
        env_file=".env",
    )

    app_name: str = "PortaD Backend"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    firebase_project_id: str | None = None
    firebase_credentials_path: str | None = None
    firebase_credentials_json: str | None = None

    core_api_url: str = "https://portad-production.up.railway.app"

    database_url: str | None = None
    database_pool_size: int = 5
    database_max_overflow: int = 10

    job_upload_limit: int = 10
    job_upload_window_seconds: int = 600


settings = Settings()
