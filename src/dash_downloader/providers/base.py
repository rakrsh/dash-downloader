from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping
from typing import Any


class StorageProvider(ABC):
    """Backend contract for creating and streaming a ticket's stored content."""

    name: str
    supports_range: bool = False

    @abstractmethod
    def create(self, source: Any, *, filename: str) -> dict[str, Any]:
        """Register a source and return serializable claims for its ticket."""

    @abstractmethod
    def size_bytes(self, claims: Mapping[str, Any]) -> int | None:
        """Return the known content length, or None when it is not known."""

    @abstractmethod
    def iter_bytes(
        self, claims: Mapping[str, Any], start: int | None, end: int | None
    ) -> Iterator[bytes]:
        """Yield the requested byte interval, or the whole object."""
