import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.environ.get("DATABASE_URL", ""))
    confirmation_ttl_seconds: int = field(
        default_factory=lambda: int(os.environ.get("CONFIRMATION_TTL_SECONDS", "600"))
    )
    sim_speed: float = field(default_factory=lambda: float(os.environ.get("SIM_SPEED", "10")))
    # Render, the host in render.yaml, sets RENDER_EXTERNAL_URL and PORT by itself.
    public_url: str = field(
        default_factory=lambda: os.environ.get("PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "http://localhost:8000"
    )
    gemini_api_key: str = field(default_factory=lambda: os.environ.get("GEMINI_API_KEY", ""), repr=False)
    gemini_model: str = field(default_factory=lambda: os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite")
    mcp_url: str = field(
        default_factory=lambda: os.environ.get("MCP_URL") or f"http://localhost:{os.environ.get('PORT') or 8000}/mcp"
    )
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()
        )
    )


settings = Settings()

HIGH_VALUE_THRESHOLD = 2000
"""Orders above this many rupees need a second, separate confirmation."""
