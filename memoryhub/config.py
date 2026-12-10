"""Environment-based runtime configuration for MemoryHub."""

from dataclasses import dataclass, field
import os


def _csv_setting(name: str, default: str) -> list[str]:
    return [value.strip() for value in os.getenv(name, default).split(",") if value.strip()]


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "MEMORYHUB_DATABASE_URL",
        "sqlite:////var/lib/memoryhub/memory.db",
    )
    host: str = os.getenv("MEMORYHUB_HOST", "127.0.0.1")
    port: int = int(os.getenv("MEMORYHUB_PORT", "8765"))
    allowed_hosts: list[str] = field(
        default_factory=lambda: _csv_setting(
            "MEMORYHUB_ALLOWED_HOSTS",
            "localhost,localhost:*,127.0.0.1,127.0.0.1:*",
        )
    )
    allowed_origins: list[str] = field(
        default_factory=lambda: _csv_setting(
            "MEMORYHUB_ALLOWED_ORIGINS",
            "http://localhost:8765,http://127.0.0.1:8765",
        )
    )
    public_resource_url: str = os.getenv(
        "MEMORYHUB_PUBLIC_RESOURCE_URL", "http://127.0.0.1:8765/mcp"
    )
    oauth_issuer_url: str = os.getenv("MEMORYHUB_OAUTH_ISSUER_URL", "")
    oauth_introspection_url: str = os.getenv(
        "MEMORYHUB_OAUTH_INTROSPECTION_URL", ""
    )
    oauth_client_id: str = os.getenv("MEMORYHUB_OAUTH_CLIENT_ID", "")
    oauth_client_secret: str = os.getenv("MEMORYHUB_OAUTH_CLIENT_SECRET", "")

    def validate_oauth(self) -> None:
        required = {
            "MEMORYHUB_OAUTH_ISSUER_URL": self.oauth_issuer_url,
            "MEMORYHUB_OAUTH_INTROSPECTION_URL": self.oauth_introspection_url,
            "MEMORYHUB_OAUTH_CLIENT_ID": self.oauth_client_id,
            "MEMORYHUB_OAUTH_CLIENT_SECRET": self.oauth_client_secret,
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise RuntimeError(
                "OAuth is not configured. Set: " + ", ".join(missing)
            )


settings = Settings()
