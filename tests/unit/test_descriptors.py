from pathlib import Path

import pytest

from dash_downloader import DownloaderConfig, DownloadManager, signed_url_download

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
