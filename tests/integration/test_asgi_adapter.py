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


def test_asgi_adapter_supports_head_and_maps_errors() -> None:
    manager = DownloadManager(DownloaderConfig("test-secret-key-that-is-at-least-32-bytes"))
    app = DownloadASGI(manager)
    descriptor = manager.stream_generator(lambda: [b"body"], filename="body.bin", size_bytes=4)
    expired = manager.signer.sign({"provider": "generator", "key": "missing"}, -1)
    missing = manager.signer.sign({"provider": "generator", "key": "missing"}, 60)

    async def invoke(path: str, method: str = "GET") -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []

        async def receive() -> dict[str, Any]:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message: dict[str, Any]) -> None:
            messages.append(message)

        await app(
            {"type": "http", "method": method, "path": path, "headers": []},
            receive,
            send,
        )
        return messages

    head, expired_response, missing_response, invalid_response, method_response, path_response = (
        asyncio.run(invoke(descriptor["url"], "HEAD")),
        asyncio.run(invoke(f"/_dash_downloader/{expired}")),
        asyncio.run(invoke(f"/_dash_downloader/{missing}")),
        asyncio.run(invoke("/_dash_downloader/not-a-ticket")),
        asyncio.run(invoke(descriptor["url"], "POST")),
        asyncio.run(invoke("/elsewhere")),
    )

    assert head[0]["status"] == 200
    assert head[1]["body"] == b""
    assert expired_response[0]["status"] == 410
    assert missing_response[0]["status"] == 404
    assert invalid_response[0]["status"] == 403
    assert method_response[0]["status"] == 405
    assert path_response[0]["status"] == 404
