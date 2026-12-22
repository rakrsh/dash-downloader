import asyncio
from pathlib import Path
from typing import Any

from dash_downloader import DownloaderConfig, DownloadManager
from dash_downloader.adapters.asgi import DownloadASGI


def test_asgi_adapter_streams_range_response(tmp_path: Path) -> None:
    (tmp_path / "data.bin").write_bytes(b"abcdef")
    manager = DownloadManager(
        DownloaderConfig("test-secret-key-that-is-at-least-32-bytes"), local_root=tmp_path
    )
    descriptor = manager.stream_file("data.bin")
    app = DownloadASGI(manager)
    messages: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        messages.append(message)

    asyncio.run(
        app(
            {
                "type": "http",
                "method": "GET",
                "path": descriptor["url"],
                "headers": [(b"range", b"bytes=2-4")],
            },
            receive,
            send,
        )
    )

    assert messages[0]["status"] == 206
    assert b"".join(message["body"] for message in messages[1:]) == b"cde"
