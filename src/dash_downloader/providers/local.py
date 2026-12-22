from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path, PurePosixPath
from typing import Any

from dash_downloader.providers.base import StorageProvider


class LocalFileProvider(StorageProvider):
    """Serve files confined to a configured local root, including safe ranges."""

    name = "local"
    supports_range = True

    def __init__(self, root: str | Path, chunk_size: int = 64 * 1024) -> None:
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise NotADirectoryError(self.root)
        self.chunk_size = chunk_size

    def _resolve(self, key: str) -> Path:
        candidate = (self.root / Path(*PurePosixPath(key).parts)).resolve(strict=True)
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise PermissionError("Requested file is outside the configured storage root") from exc
        if not candidate.is_file():
            raise FileNotFoundError("Requested download is not a regular file")
        return candidate

    def create(self, source: Any, *, filename: str) -> dict[str, Any]:
        input_path = Path(source)
        path = (input_path if input_path.is_absolute() else self.root / input_path).resolve(
            strict=True
        )
        try:
            relative = path.relative_to(self.root)
        except ValueError as exc:
            raise PermissionError("File is outside the configured storage root") from exc
        if not path.is_file():
            raise FileNotFoundError("Requested download is not a regular file")
        return {"provider": self.name, "key": PurePosixPath(*relative.parts).as_posix()}

    def size_bytes(self, claims: Mapping[str, Any]) -> int:
        return self._resolve(str(claims["key"])).stat().st_size

    def iter_bytes(
        self, claims: Mapping[str, Any], start: int | None, end: int | None
    ) -> Iterator[bytes]:
        path = self._resolve(str(claims["key"]))
        if start is None:
            remaining = None
        elif end is None:
            raise ValueError("An end offset is required for a ranged download")
        else:
            remaining = end - start + 1
        with path.open("rb") as file:
            if start is not None:
                file.seek(start)
            while remaining is None or remaining > 0:
                amount = self.chunk_size if remaining is None else min(self.chunk_size, remaining)
                chunk = file.read(amount)
                if not chunk:
                    break
                if remaining is not None:
                    remaining -= len(chunk)
                yield chunk
