from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest

from dash_downloader import DownloaderConfig, DownloadManager, signed_url_download
from dash_downloader.providers.base import StorageProvider

SECRET = "test-secret-key-that-is-at-least-32-bytes"


def test_local_download_is_rooted_and_streams(tmp_path: Path) -> None:
    source = tmp_path / "report.csv"
    source.write_bytes(b"0123456789")
    manager = DownloadManager(DownloaderConfig(SECRET, chunk_size=3), local_root=str(tmp_path))
    descriptor = manager.stream_file("report.csv")
    ticket = descriptor["url"].rsplit("/", 1)[1]
    response = manager.serve(ticket, "bytes=2-6")

    assert descriptor["request_id"]
    assert response.status_code == 206
    assert (
        b"".join(response.provider.iter_bytes(response.claims, response.start, response.end))
        == b"23456"
    )


def test_local_download_rejects_outside_root(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    manager = DownloadManager(DownloaderConfig(SECRET), local_root=str(root))

    with pytest.raises(PermissionError):
        manager.stream_file(str(outside))


def test_generator_accepts_repeatable_stream_factory() -> None:
    manager = DownloadManager(DownloaderConfig(SECRET, chunk_size=2))
    descriptor = manager.stream_generator(lambda: ["hé", "llo"], filename="hello.txt")
    ticket = descriptor["url"].rsplit("/", 1)[1]
    response = manager.serve(ticket)

    assert b"".join(response.provider.iter_bytes(response.claims, None, None)) == "héllo".encode()


def test_signed_url_only_accepts_http_urls() -> None:
    with pytest.raises(ValueError):
        signed_url_download("file:///secret", filename="secret")


class CsvFrame:
    def __init__(self, rows: list[tuple[str, int]]) -> None:
        self.rows = rows
        self.iloc = self

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, selection: slice) -> CsvFrame:
        return CsvFrame(self.rows[selection])

    def to_csv(
        self,
        *,
        index: bool,
        lineterminator: str,
        header: bool = True,
    ) -> str:
        del index
        lines = ["name,value"] if header else []
        lines.extend(f"{name},{value}" for name, value in self.rows)
        return lineterminator.join(lines) + (lineterminator if lines else "")


def test_dataframe_stream_writes_one_header_across_chunks() -> None:
    manager = DownloadManager(DownloaderConfig(SECRET, chunk_size=3))
    descriptor = manager.stream_dataframe(
        CsvFrame([("a", 1), ("b", 2), ("c", 3)]),
        filename="report.csv",
        chunk_rows=2,
    )
    ticket = descriptor["url"].rsplit("/", 1)[1]
    transfer = manager.serve(ticket)

    content = b"".join(transfer.provider.iter_bytes(transfer.claims, None, None))

    assert content == b"name,value\na,1\nb,2\nc,3\n"


class MemoryProvider(StorageProvider):
    name = "memory"
    supports_range = True

    def __init__(self) -> None:
        self.content = b""

    def create(self, source: Any, *, filename: str) -> dict[str, Any]:
        self.content = source
        return {"provider": self.name, "key": filename}

    def size_bytes(self, claims: Mapping[str, Any]) -> int:
        return len(self.content)

    def iter_bytes(
        self, claims: Mapping[str, Any], start: int | None, end: int | None
    ) -> Iterator[bytes]:
        offset = start or 0
        stop = None if end is None else end + 1
        yield self.content[offset:stop]


def test_registered_provider_can_create_a_download_descriptor() -> None:
    manager = DownloadManager(DownloaderConfig(SECRET))
    provider = MemoryProvider()
    manager.register_provider(provider)

    descriptor = manager.stream_from_provider(
        provider.name,
        b"custom-source",
        filename="custom.bin",
    )
    ticket = descriptor["url"].rsplit("/", 1)[1]
    transfer = manager.serve(ticket, "bytes=1-3")

    assert transfer.status_code == 206
    content = b"".join(transfer.provider.iter_bytes(transfer.claims, transfer.start, transfer.end))
    assert content == b"ust"


def test_stream_from_provider_rejects_unknown_provider() -> None:
    manager = DownloadManager(DownloaderConfig(SECRET))

    with pytest.raises(ValueError, match="No provider named"):
        manager.stream_from_provider("missing", b"data", filename="data.bin")
