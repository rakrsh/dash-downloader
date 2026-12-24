from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Iterator

import pytest
from dash import Dash, Input, Output, State, ctx, dcc, html
from flask import Response, request
from werkzeug.serving import WSGIRequestHandler, make_server

from dash_downloader import Downloader, DownloaderConfig, DownloadManager, signed_url_download
from dash_downloader.adapters.flask import create_blueprint

CHUNK_SIZE = 64 * 1024


class QuietRequestHandler(WSGIRequestHandler):
    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        pass


@pytest.fixture(scope="session")
def dash_server() -> Iterator[str]:
    app = Dash(__name__)
    release_unknown = threading.Event()
    manager = DownloadManager(
        DownloaderConfig("e2e-secret-key-that-is-at-least-32-bytes"),
    )
    app.server.register_blueprint(create_blueprint(manager))
    app.layout = html.Div(
        [
            html.Button("Prepare download", id="start"),
            html.Button("Cancel download", id="cancel"),
            html.Button("Prepare native download", id="native-start"),
            html.Button("Prepare delayed native download", id="native-delayed-start"),
            html.Button("Prepare small auto download", id="auto-small"),
            html.Button("Prepare large auto download", id="auto-large"),
            html.Button("Cancel auto download", id="auto-cancel"),
            html.Button("Prepare direct download", id="direct-start"),
            html.Button("Prepare failing download", id="error-start"),
            html.Button("Prepare unknown-length download", id="unknown-start"),
            html.Button("Prepare declared-length download", id="declared-start"),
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
            Downloader(id="unknown-downloader", mode="stream"),
            html.Div(id="status", **{"data-testid": "status"}),
            html.Div(id="native-status", **{"data-testid": "native-status"}),
            html.Div(id="auto-status", **{"data-testid": "auto-status"}),
            html.Div(id="auto-details", **{"data-testid": "auto-details"}),
            html.Div(id="direct-status", **{"data-testid": "direct-status"}),
            html.Div(id="error-status", **{"data-testid": "error-status"}),
            html.Div(id="unknown-status", **{"data-testid": "unknown-status"}),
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
        Input("native-delayed-start", "n_clicks"),
        prevent_initial_call=True,
    )
    def create_native_download(_: int | None, __: int | None) -> dict[str, object]:
        if ctx.triggered_id == "native-delayed-start":
            release_unknown.clear()
            return {
                "url": "/unknown-stream",
                "filename": "delayed.bin",
                "request_id": str(uuid.uuid4()),
            }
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

    @app.callback(
        Output("auto-downloader", "abort_count"),
        Input("auto-cancel", "n_clicks"),
        State("auto-downloader", "abort_count"),
        prevent_initial_call=True,
    )
    def cancel_auto_download(_: int, count: int | None) -> int:
        return (count or 0) + 1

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

    @app.server.get("/unknown-stream")
    def unknown_stream() -> Response:
        def chunks() -> Iterator[bytes]:
            yield b"first"
            if not release_unknown.wait(timeout=15):
                raise TimeoutError("Test download was not released")
            yield b"last!"

        return Response(chunks(), mimetype="application/octet-stream")

    @app.server.post("/release-unknown")
    def release_unknown_stream() -> Response:
        release_unknown.set()
        return Response(status=204)

    @app.callback(
        Output("unknown-downloader", "download"),
        Input("unknown-start", "n_clicks"),
        Input("declared-start", "n_clicks"),
        prevent_initial_call=True,
    )
    def create_unknown_download(_: int | None, __: int | None) -> dict[str, object]:
        release_unknown.clear()
        return {
            "url": "/unknown-stream",
            "filename": "unknown.bin",
            "request_id": str(uuid.uuid4()),
            "size_bytes": 10 if ctx.triggered_id == "declared-start" else None,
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
        Output("auto-details", "children"),
        Input("auto-downloader", "effective_mode"),
        Input("auto-downloader", "progress_bytes"),
        Input("auto-downloader", "total_bytes"),
        Input("auto-downloader", "speed_bps"),
    )
    def render_auto_details(
        mode: str | None, progress: int | None, total: int | None, speed: float | None
    ) -> str:
        return f"{mode}:{progress}:{total}:{speed if speed == 0 else 'active'}"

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

    @app.callback(
        Output("unknown-status", "children"),
        Input("unknown-downloader", "status"),
        Input("unknown-downloader", "total_bytes"),
    )
    def render_unknown_status(status: str | None, total: int | None) -> str:
        return f"{status or 'idle'}:{total if total is not None else 'unknown'}"

    server = make_server(
        "127.0.0.1", 0, app.server, threaded=True, request_handler=QuietRequestHandler
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        release_unknown.set()
        server.shutdown()
        thread.join(timeout=5)
