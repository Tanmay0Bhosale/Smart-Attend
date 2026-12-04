from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")
    secret_key: str = "development-only-change-me"
    access_token_expire_minutes: int = 720
    database_url: str = "sqlite:///./smartattend.db"
    bootstrap_admin_email: str = "admin@smartattend.local"
    bootstrap_admin_password: str = "ChangeMe123!"
    cors_origins: str = "http://localhost:5173"
    face_model_name: str = "buffalo_l"
    face_match_threshold: float = 0.48
settings = Settings()
