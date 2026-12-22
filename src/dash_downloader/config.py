from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DownloaderConfig:
    """Security and transfer settings shared by download adapters."""

    secret_key: str | bytes
    ticket_ttl_seconds: int = 300
    chunk_size: int = 64 * 1024
    url_prefix: str = "/_dash_downloader"

    def __post_init__(self) -> None:
        key = (
            self.secret_key.encode("utf-8") if isinstance(self.secret_key, str) else self.secret_key
        )
        if len(key) < 32:
            raise ValueError("secret_key must contain at least 32 bytes")
        if self.ticket_ttl_seconds <= 0:
            raise ValueError("ticket_ttl_seconds must be positive")
        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if not self.url_prefix.startswith("/") or self.url_prefix.endswith("/"):
            raise ValueError("url_prefix must start with '/' and must not end with '/'")

    @classmethod
    def from_env(
        cls, variable: str = "DASH_DOWNLOADER_SECRET", **kwargs: object
    ) -> DownloaderConfig:
        """Create a config from a deployment-provided environment variable."""
        secret = os.environ.get(variable)
        if not secret:
            raise RuntimeError(f"Required environment variable {variable!r} is not set")
        return cls(secret_key=secret, **kwargs)  # type: ignore[arg-type]
