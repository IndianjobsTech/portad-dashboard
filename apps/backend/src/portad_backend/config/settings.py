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

    cors_allow_origins: str = "http://localhost:3000,https://portad.vishmuka.in"
    cors_allow_origin_regex: str = (
        r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
        r"|^https://porta-d\.vercel\.app$"
        r"|^https://porta-d(-[a-z0-9.]+)*-indianjobstechs-projects\.vercel\.app$"
    )

    database_url: str | None = None
    database_pool_size: int = 5
    database_max_overflow: int = 10

    job_upload_limit: int = 10
    job_upload_window_seconds: int = 600

    @property
    def cors_origins_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_allow_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
