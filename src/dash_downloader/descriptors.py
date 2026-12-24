from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dash_downloader.config import DownloaderConfig
from dash_downloader.providers.base import StorageProvider
from dash_downloader.providers.generator import ChunkSource, GeneratorProvider
from dash_downloader.providers.local import LocalFileProvider
from dash_downloader.signing import TicketSigner


@dataclass(slots=True)
class DownloadTransfer:
    claims: dict[str, Any]
    provider: Any
    size_bytes: int | None
    start: int | None
    end: int | None
    status_code: int


class DownloadManager:
    """Facade for issuing signed descriptors and serving their content."""

    def __init__(
        self,
        config: DownloaderConfig,
        *,
        local_root: str | Path | None = None,
    ) -> None:
        self.config = config
        self.signer = TicketSigner(config.secret_key)
        generator_provider = GeneratorProvider(config.chunk_size)
        generator_provider.registry_ttl_seconds = config.ticket_ttl_seconds + 1
        self.providers: dict[str, StorageProvider] = {"generator": generator_provider}
        self.local_provider: LocalFileProvider | None = None
        if local_root is not None:
            self.local_provider = LocalFileProvider(local_root, config.chunk_size)
            self.providers["local"] = self.local_provider

    def register_provider(self, provider: StorageProvider) -> None:
        """Register a custom StorageProvider implementation."""
        if not isinstance(getattr(provider, "name", None), str) or not provider.name:
            raise TypeError("provider must define a non-empty name")
        if provider.name in self.providers:
            raise ValueError(f"A provider named {provider.name!r} is already registered")
        self.providers[provider.name] = provider

    def _descriptor(
        self,
        provider: StorageProvider,
        source: Any,
        filename: str,
        size_bytes: int | None = None,
    ) -> dict[str, Any]:
        claims = provider.create(source, filename=filename)
        claims["filename"] = filename
        if size_bytes is not None:
            if size_bytes < 0:
                raise ValueError("size_bytes cannot be negative")
            claims["size_bytes"] = size_bytes
        ticket = self.signer.sign(claims, self.config.ticket_ttl_seconds)
        resolved_size = provider.size_bytes(claims)
        return {
            "url": f"{self.config.url_prefix}/{ticket}",
            "filename": filename,
            "request_id": str(uuid.uuid4()),
            "size_bytes": size_bytes if size_bytes is not None else resolved_size,
        }

    def stream_file(self, path: str | Path, *, filename: str | None = None) -> dict[str, Any]:
        """Create a descriptor for a file beneath the configured local root."""
        if self.local_provider is None:
            raise RuntimeError("Configure local_root before requesting a local file")
        return self._descriptor(self.local_provider, path, filename or Path(path).name)

    def stream_generator(
        self, source: ChunkSource, *, filename: str, size_bytes: int | None = None
    ) -> dict[str, Any]:
        """Create a descriptor for a byte/text iterable or a repeatable factory."""
        return self.stream_from_provider(
            "generator", source, filename=filename, size_bytes=size_bytes
        )

    def stream_from_provider(
        self,
        provider_name: str,
        source: Any,
        *,
        filename: str,
        size_bytes: int | None = None,
    ) -> dict[str, Any]:
        """Create a descriptor using a registered storage provider."""
        if size_bytes is not None and size_bytes < 0:
            raise ValueError("size_bytes cannot be negative")
        try:
            provider = self.providers[provider_name]
        except KeyError as exc:
            raise ValueError(f"No provider named {provider_name!r} is registered") from exc
        return self._descriptor(provider, source, filename, size_bytes)

    def stream_dataframe(
        self, dataframe: Any, *, filename: str, chunk_rows: int = 10_000
    ) -> dict[str, Any]:
        """Stream a pandas-like dataframe as CSV without building one large string."""
        if chunk_rows <= 0:
            raise ValueError("chunk_rows must be positive")
        if not hasattr(dataframe, "iloc") or not hasattr(dataframe, "to_csv"):
            raise TypeError("dataframe must provide iloc and to_csv")

        def csv_chunks() -> Iterable[str]:
            row_count = len(dataframe)
            if row_count == 0:
                yield dataframe.to_csv(index=False, lineterminator="\n")
                return
            for start in range(0, row_count, chunk_rows):
                yield dataframe.iloc[start : start + chunk_rows].to_csv(
                    index=False,
                    header=start == 0,
                    lineterminator="\n",
                )

        return self.stream_generator(csv_chunks, filename=filename)

    def serve(self, ticket: str, range_header: str | None = None) -> DownloadTransfer:
        """Verify a ticket and prepare a streaming response."""
        from dash_downloader.headers import RangeNotSatisfiable, parse_range_header
        from dash_downloader.signing import InvalidTicket

        claims = self.signer.verify(ticket)
        provider = self.providers.get(claims["provider"])
        if provider is None:
            raise InvalidTicket("Unknown storage provider")
        size = provider.size_bytes(claims)
        start = end = None
        status = 200
        if range_header and provider.supports_range and size is not None:
            try:
                start, end = parse_range_header(range_header, size)
            except RangeNotSatisfiable:
                raise
            status = 206
        return DownloadTransfer(claims, provider, size, start, end, status)


def signed_url_download(
    url: str, *, filename: str, size_bytes: int | None = None
) -> dict[str, Any]:
    """Build a browser-direct descriptor for an already authorized URL."""
    from urllib.parse import urlsplit

    parsed = urlsplit(url)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise ValueError("url must be an absolute HTTP(S) URL")
    if any(ord(char) < 32 or ord(char) == 127 for char in url):
        raise ValueError("url cannot contain control characters")
    if size_bytes is not None and size_bytes < 0:
        raise ValueError("size_bytes cannot be negative")
    return {
        "url": url,
        "filename": filename,
        "request_id": str(uuid.uuid4()),
        "size_bytes": size_bytes,
        "mode": "native",
    }
