from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Iterator

import pytest
from dash import Dash, Input, Output, State, ctx, dcc, html
from flask import Response, request
from werkzeug.serving import make_server

from dash_downloader import Downloader, DownloaderConfig, DownloadManager, signed_url_download
from dash_downloader.adapters.flask import create_blueprint

CHUNK_SIZE = 64 * 1024


@pytest.fixture(scope="session")
def dash_server() -> Iterator[str]:
    app = Dash(__name__)
    manager = DownloadManager(
        DownloaderConfig("e2e-secret-key-that-is-at-least-32-bytes"),
    )
    app.server.register_blueprint(create_blueprint(manager))
    app.layout = html.Div(
        [
            html.Button("Prepare download", id="start"),
            html.Button("Cancel download", id="cancel"),
            html.Button("Prepare native download", id="native-start"),
            html.Button("Prepare small auto download", id="auto-small"),
            html.Button("Prepare large auto download", id="auto-large"),
            html.Button("Prepare direct download", id="direct-start"),
            html.Button("Prepare failing download", id="error-start"),
            dcc.Checklist(
                id="slow",
                options=[{"label": "Slow mode", "value": "slow"}],
                value=[],
            ),
            Downloader(id="downloader", mode="stream"),
            Downloader(id="native-downloader", mode="native"),
            Downloader(id="auto-downloader", mode="auto", auto_threshold_bytes=16),
            Downloader(id="direct-downloader"),
            Downloader(id="error-downloader", mode="stream"),
            html.Div(id="status", **{"data-testid": "status"}),
            html.Div(id="native-status", **{"data-testid": "native-status"}),
            html.Div(id="auto-status", **{"data-testid": "auto-status"}),
            html.Div(id="direct-status", **{"data-testid": "direct-status"}),
            html.Div(id="error-status", **{"data-testid": "error-status"}),
        ]
    )

    @app.callback(
        Output("downloader", "download"),
        Input("start", "n_clicks"),
        State("slow", "value"),
        prevent_initial_call=True,
    )
    def create_download(_: int, slow_values: list[str] | None) -> dict[str, object]:
        is_slow = "slow" in (slow_values or [])
        chunk_count = 80 if is_slow else 8

        def chunks() -> Iterator[bytes]:
            for _ in range(chunk_count):
                if is_slow:
                    time.sleep(0.1)
                yield b"x" * CHUNK_SIZE

        return manager.stream_generator(
            chunks,
            filename="sample.bin",
            size_bytes=chunk_count * CHUNK_SIZE,
        )

    @app.callback(
        Output("downloader", "abort_count"),
        Input("cancel", "n_clicks"),
        State("downloader", "abort_count"),
        prevent_initial_call=True,
    )
    def increment_abort(_: int, abort_count: int | None) -> int:
        return (abort_count or 0) + 1

    @app.callback(
        Output("native-downloader", "download"),
        Input("native-start", "n_clicks"),
        prevent_initial_call=True,
    )
    def create_native_download(_: int) -> dict[str, object]:
        return manager.stream_generator(
            lambda: [b"native payload"],
            filename="native.bin",
            size_bytes=14,
        )

    @app.callback(
        Output("auto-downloader", "download"),
        Input("auto-small", "n_clicks"),
        Input("auto-large", "n_clicks"),
        prevent_initial_call=True,
    )
    def create_auto_download(_: int | None, __: int | None) -> dict[str, object]:
        size = 8 if ctx.triggered_id == "auto-small" else 128
        return manager.stream_generator(
            lambda: [b"x" * size],
            filename=f"auto-{size}.bin",
            size_bytes=size,
        )

    @app.server.get("/direct-download")
    def direct_download() -> Response:
        return Response(
            b"presigned payload",
            headers={"Content-Disposition": 'attachment; filename="direct.bin"'},
        )

    @app.callback(
        Output("direct-downloader", "download"),
        Input("direct-start", "n_clicks"),
        prevent_initial_call=True,
    )
    def create_direct_download(_: int) -> dict[str, object]:
        url = f"{request.host_url.rstrip('/')}/direct-download"
        return signed_url_download(url, filename="direct.bin")

    @app.callback(
        Output("error-downloader", "download"),
        Input("error-start", "n_clicks"),
        prevent_initial_call=True,
    )
    def create_failing_download(_: int) -> dict[str, object]:
        return {
            "url": "/_dash_downloader/not-a-ticket",
            "filename": "failed.bin",
            "request_id": str(uuid.uuid4()),
        }

    @app.callback(
        Output("status", "children"),
        Input("downloader", "status"),
        Input("downloader", "progress_bytes"),
    )
    def render_status(status: str | None, progress: int | None) -> str:
        return f"{status or 'idle'}:{progress or 0}"

    @app.callback(
        Output("native-status", "children"),
        Input("native-downloader", "status"),
    )
    def render_native_status(status: str | None) -> str:
        return status or "idle"

    @app.callback(
        Output("auto-status", "children"),
        Input("auto-downloader", "status"),
    )
    def render_auto_status(status: str | None) -> str:
        return status or "idle"

    @app.callback(
        Output("direct-status", "children"),
        Input("direct-downloader", "status"),
    )
    def render_direct_status(status: str | None) -> str:
        return status or "idle"

    @app.callback(
        Output("error-status", "children"),
        Input("error-downloader", "status"),
        Input("error-downloader", "error"),
    )
    def render_error_status(status: str | None, error: str | None) -> str:
        return f"{status or 'idle'}:{error or ''}"

    server = make_server("127.0.0.1", 0, app.server, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(timeout=5)
