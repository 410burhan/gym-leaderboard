from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Both come from your Supabase project.
    database_url: str  # "Connect" button (top of dashboard) -> Connection String -> Session pooler
    supabase_url: str  # Project Settings -> API -> Project URL. Used to verify JWTs via Supabase's JWKS endpoint.
    supabase_anon_key: str = ""  # same public anon key the frontend uses; enables sign-in by username
    cors_origins: str = "http://localhost:5173"

    # Web push (optional - push is simply off when the keys are empty).
    # Generate once with: python -m app.push_keys
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@settogether.site"

    # Shared secret for the scheduled jobs (streak reminders, challenge results).
    # Empty means the /cron endpoints are disabled.
    cron_secret: str = ""

    # "Today" for streaks/reminders on the server side.
    app_timezone: str = "America/Chicago"

    class Config:
        env_file = ".env"


settings = Settings()
