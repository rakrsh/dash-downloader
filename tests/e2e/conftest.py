from __future__ import annotations

import threading
import time
from collections.abc import Iterator

import pytest
from dash import Dash, Input, Output, State, dcc, html
from werkzeug.serving import make_server

from dash_downloader import Downloader, DownloaderConfig, DownloadManager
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
            dcc.Checklist(
                id="slow",
                options=[{"label": "Slow mode", "value": "slow"}],
                value=[],
            ),
            Downloader(id="downloader", mode="stream"),
            html.Div(id="status", **{"data-testid": "status"}),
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
        Output("status", "children"),
        Input("downloader", "status"),
        Input("downloader", "progress_bytes"),
    )
    def render_status(status: str | None, progress: int | None) -> str:
        return f"{status or 'idle'}:{progress or 0}"

    server = make_server("127.0.0.1", 0, app.server, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(timeout=5)
