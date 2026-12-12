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
    cors_origins: str = ""  # Optional comma-separated additional origins (e.g. custom domain)
    cors_origin_regex: str | None = r"https://.*\.vercel\.app"
    admin_emails: str = "shivamarise68@gmail.com"
    max_repair_attempts: int = 5
    sandbox_provider: str = "sandpack"
    nv_api_key: SecretStr = Field(
        validation_alias=AliasChoices("nvidia_api_key", "nv_api_key")
    )

    # Model Swapping Configurations (Optional Overrides for Paid / Frontier Models)
    coder_model: str | None = None       # e.g. "openrouter/deepseek/deepseek-v4.1-flash"
    pro_coder_model: str | None = None   # Optional heavier Pro-only override (e.g. "claude-3-7-sonnet", "gpt-5")
    critic_model: str | None = None      # e.g. "claude-3-5-sonnet", "gpt-4o", "gemini-2.5-flash"
    fast_model_name: str | None = None   # e.g. "mistral-tiny", "gemini-flash-lite-latest", "gpt-4o-mini"
    anthropic_api_key: SecretStr | None = None

    # Optional Branded Email Delivery (falls back to built-in Supabase Auth mailer if unset)
    resend_api_key: SecretStr | None = None
    email_from: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_pass: SecretStr | None = None

    # Optional GitHub Sync OAuth Integration
    github_client_id: str | None = None
    github_client_secret: SecretStr | None = None
    github_token_encryption_key: SecretStr | None = None
    github_redirect_uri: str | None = None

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

    @property
    def cors_origin_list(self) -> list[str]:
        origins: list[str] = []
        candidates = [
            self.frontend_url,
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            *(self.cors_origins or "").split(","),
        ]
        for raw in candidates:
            cleaned = (raw or "").strip().rstrip("/")
            if cleaned and cleaned not in origins:
                origins.append(cleaned)
        return origins

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]