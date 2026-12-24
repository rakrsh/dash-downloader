from pathlib import Path

from flask import Flask

from dash_downloader import DownloaderConfig, DownloadManager
from dash_downloader.adapters.flask import create_blueprint


def test_flask_adapter_streams_ranges_and_rejects_bad_tickets(tmp_path: Path) -> None:
    (tmp_path / "data.bin").write_bytes(b"abcdef")
    manager = DownloadManager(
        DownloaderConfig("test-secret-key-that-is-at-least-32-bytes"), local_root=str(tmp_path)
    )
    app = Flask(__name__)
    app.register_blueprint(create_blueprint(manager))
    client = app.test_client()
    descriptor = manager.stream_file("data.bin", filename="data.bin")

    response = client.get(descriptor["url"], headers={"Range": "bytes=1-3"})
    assert response.status_code == 206
    assert response.data == b"bcd"
    assert response.headers["Content-Range"] == "bytes 1-3/6"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert client.get("/_dash_downloader/not-a-ticket").status_code == 403
    assert client.get(descriptor["url"], headers={"Range": "bytes=8-"}).status_code == 416


def test_flask_adapter_supports_head_and_maps_expired_or_missing_sources() -> None:
    manager = DownloadManager(DownloaderConfig("test-secret-key-that-is-at-least-32-bytes"))
    app = Flask(__name__)
    app.register_blueprint(create_blueprint(manager))
    client = app.test_client()
    descriptor = manager.stream_generator(
        lambda: [b"body"],
        filename="body.bin",
        size_bytes=4,
    )

    head = client.head(descriptor["url"])
    expired = manager.signer.sign({"provider": "generator", "key": "missing"}, -1)
    missing = manager.signer.sign({"provider": "generator", "key": "missing"}, 60)

    assert head.status_code == 200
    assert head.data == b""
    assert head.headers["Content-Length"] == "4"
    assert client.get(f"/_dash_downloader/{expired}").status_code == 410
    assert client.get(f"/_dash_downloader/{missing}").status_code == 404
    assert client.post(descriptor["url"]).status_code == 405
    assert client.get("/_dash_downloader/extra/path").status_code == 404
