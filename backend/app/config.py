from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # Supabase. Leave empty to run fully local with the JSON files in backend/data/.
    supabase_url: str = ""
    supabase_service_key: str = ""  # server-side only, never ship to the browser

    # Claude, for mock interviews (console.anthropic.com -> API keys). Server-side only.
    anthropic_api_key: str = ""

    # Comma-separated origins allowed to call the API (your Vercel URL in production)
    cors_origins: str = "http://localhost:3000"

    data_dir: Path = BACKEND_DIR / "data"
    max_upload_mb: int = 5

    @property
    def use_supabase(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_key)

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
