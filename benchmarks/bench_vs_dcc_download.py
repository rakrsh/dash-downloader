"""Compare Dash's base64 helper with the streaming Flask download endpoint."""

from __future__ import annotations

import argparse
import time
import tracemalloc

from dash import dcc
from flask import Flask

from dash_downloader import DownloaderConfig, DownloadManager
from dash_downloader.adapters.flask import create_blueprint


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size-mb", type=int, default=64)
    args = parser.parse_args()
    if args.size_mb <= 0:
        parser.error("--size-mb must be positive")

    size_bytes = args.size_mb * 1024 * 1024
    payload = b"x" * size_bytes
    tracemalloc.start()
    start = time.perf_counter()
    encoded_download = dcc.send_bytes(payload, "benchmark.bin")
    dcc_duration = time.perf_counter() - start
    _, dcc_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    manager = DownloadManager(DownloaderConfig("benchmark-secret-key-that-is-at-least-32-bytes"))
    app = Flask(__name__)
    app.register_blueprint(create_blueprint(manager))
    descriptor = manager.stream_generator(
        lambda: (b"x" * (64 * 1024) for _ in range(size_bytes // (64 * 1024))),
        filename="benchmark.bin",
        size_bytes=size_bytes,
    )
    client = app.test_client()
    tracemalloc.start()
    start = time.perf_counter()
    response = client.get(descriptor["url"], buffered=False)
    streamed_bytes = sum(len(chunk) for chunk in response.response)
    duration = time.perf_counter() - start
    _, stream_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    response.close()

    print(f"Payload: {size_bytes / 1024 / 1024:.1f} MiB")
    print(
        f"dcc.send_bytes: {dcc_duration:.3f}s, "
        f"{len(encoded_download['content']) / 1024 / 1024:.1f} MiB base64, "
        f"{dcc_peak / 1024 / 1024:.1f} MiB traced peak"
    )
    print(
        f"dash-downloader: {duration:.3f}s, {streamed_bytes / 1024 / 1024:.1f} MiB streamed, "
        f"{stream_peak / 1024 / 1024:.1f} MiB traced peak"
    )


if __name__ == "__main__":
    main()
