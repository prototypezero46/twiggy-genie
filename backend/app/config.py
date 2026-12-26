import os
from dataclasses import dataclass, field


def _own_address() -> str:
    """Vercel, where this is hosted, says which domain it gave the project."""
    domain = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL")
    return f"https://{domain}" if domain else "http://localhost:8000"


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.environ.get("DATABASE_URL", ""))
    confirmation_ttl_seconds: int = field(
        default_factory=lambda: int(os.environ.get("CONFIRMATION_TTL_SECONDS", "600"))
    )
    sim_speed: float = field(default_factory=lambda: float(os.environ.get("SIM_SPEED", "10")))
    public_url: str = field(default_factory=lambda: os.environ.get("PUBLIC_URL") or _own_address())
    gemini_api_key: str = field(default_factory=lambda: os.environ.get("GEMINI_API_KEY", ""), repr=False)
    gemini_model: str = field(default_factory=lambda: os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite")
    run_simulator: bool = field(default_factory=lambda: "VERCEL" not in os.environ)
    """Off on Vercel, which can pause the server in the middle of a query. Orders still move whenever they are read."""
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()
        )
    )


settings = Settings()

HIGH_VALUE_THRESHOLD = 2000
"""Orders above this many rupees need a second, separate confirmation."""
