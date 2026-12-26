import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.environ.get("DATABASE_URL", ""))
    confirmation_ttl_seconds: int = field(
        default_factory=lambda: int(os.environ.get("CONFIRMATION_TTL_SECONDS", "600"))
    )
    sim_speed: float = field(default_factory=lambda: float(os.environ.get("SIM_SPEED", "10")))
    public_url: str = field(default_factory=lambda: os.environ.get("PUBLIC_URL", "http://localhost:8000"))
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()
        )
    )


settings = Settings()

HIGH_VALUE_THRESHOLD = 2000
"""Orders above this many rupees need a second, separate confirmation."""
