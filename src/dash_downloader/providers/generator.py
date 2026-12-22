from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import Any

from dash_downloader.providers.base import StorageProvider

ChunkSource = Iterable[str | bytes] | Callable[[], Iterable[str | bytes]]


class GeneratorProvider(StorageProvider):
    """Stream generated chunks from process-local factories."""

    name = "generator"
    supports_range = False

    def __init__(self, chunk_size: int = 64 * 1024) -> None:
        self.chunk_size = chunk_size
        self.registry_ttl_seconds = 3600
        self._sources: dict[str, tuple[ChunkSource, float]] = {}
        self._lock = threading.Lock()

    def _purge_expired(self) -> None:
        now = time.time()
        expired = [key for key, (_, expiry) in self._sources.items() if expiry <= now]
        for key in expired:
            del self._sources[key]

    def create(self, source: Any, *, filename: str) -> dict[str, Any]:
        if not callable(source) and not hasattr(source, "__iter__"):
            raise TypeError("source must be an iterable or a factory returning an iterable")
        if isinstance(source, (str, bytes)):
            source = (source,)
        key = uuid.uuid4().hex
        with self._lock:
            self._purge_expired()
            self._sources[key] = (source, time.time() + self.registry_ttl_seconds)
        return {"provider": self.name, "key": key}

    def _get_source(self, claims: Mapping[str, Any]) -> ChunkSource:
        with self._lock:
            self._purge_expired()
            item = self._sources.get(str(claims["key"]))
        if item is None:
            raise FileNotFoundError("Generated download is no longer available")
        return item[0]

    def size_bytes(self, claims: Mapping[str, Any]) -> int | None:
        self._get_source(claims)
        size_bytes = claims.get("size_bytes")
        return size_bytes if isinstance(size_bytes, int) else None

    def iter_bytes(
        self, claims: Mapping[str, Any], start: int | None, end: int | None
    ) -> Iterator[bytes]:
        source = self._get_source(claims)
        chunks = source() if callable(source) else source
        for chunk in chunks:
            encoded = chunk.encode("utf-8") if isinstance(chunk, str) else chunk
            if not isinstance(encoded, bytes):
                raise TypeError("Generated chunks must be str or bytes")
            for offset in range(0, len(encoded), self.chunk_size):
                yield encoded[offset : offset + self.chunk_size]
