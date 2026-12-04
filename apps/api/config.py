from functools import lru_cache

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ForgeUI"
    app_version: str = "0.1.0"
    environment: str = "development"

    groq_api_key: SecretStr
    gemini_api_key: SecretStr = Field(
        validation_alias=AliasChoices("gemini_api_key", "google_api_key")
    )
    mistral_api_key: SecretStr
    openrouter_api_key: SecretStr
    supabase_url: str
    supabase_secret_key: SecretStr = Field(
        validation_alias=AliasChoices("supabase_secret_key", "supabase_service_role_key")
    )
    supabase_bucket: str = "forge-ui-documents"
    openai_api_key: SecretStr
    supabase_db_url: str
    frontend_url: str = "http://localhost:3000"
    admin_emails: str = "shivamarise68@gmail.com"
    max_repair_attempts: int = 5
    sandbox_provider: str = "sandpack"
    nv_api_key: SecretStr

    # Model Swapping Configurations (Optional Overrides for Paid / Frontier Models)
    coder_model: str | None = None       # e.g. "claude-3-7-sonnet", "gpt-4o", "gemini-2.5-pro", or "openrouter/anthropic/claude-3.7-sonnet"
    critic_model: str | None = None      # e.g. "claude-3-5-sonnet", "gpt-4o", "gemini-2.5-flash"
    fast_model_name: str | None = None   # e.g. "mistral-tiny", "gemini-flash-lite-latest", "gpt-4o-mini"
    anthropic_api_key: SecretStr | None = None

    @property
    def supabase_service_role_key(self) -> SecretStr:
        return self.supabase_secret_key

    @property
    def admin_email_set(self) -> set[str]:
        return {
            e.strip().lower()
            for e in (self.admin_emails or "").split(",")
            if e.strip()
        }

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]