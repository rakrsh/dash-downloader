# dash-downloader

Secure, streaming downloads for Dash and Python web applications. `dash-downloader`
keeps file bytes out of Dash callback payloads and provides signed, expiring download
links, local-file range requests, generator streaming, and a headless React component
that reports progress and supports cancellation.

## Install

```shell
pip install dash-downloader
```

For development, install the JavaScript toolchain with `npm ci` and the Python
development dependencies with `uv sync --extra dev`.

## Quick start (Dash / Flask)

Use a persistent secret of at least 32 bytes. Keep it outside source control and use
the same value on every application worker:

```python
import os
from pathlib import Path

from dash import Dash, Input, Output, html

from dash_downloader import DownloadManager, Downloader, DownloaderConfig
from dash_downloader.adapters.flask import create_blueprint

app = Dash(__name__)
manager = DownloadManager(
    DownloaderConfig(secret_key=os.environ["DASH_DOWNLOADER_SECRET"]),
    local_root=Path("exports"),
)
app.server.register_blueprint(create_blueprint(manager))

app.layout = html.Div(
    [
        html.Button("Export CSV", id="export"),
        Downloader(id="download"),
    ]
)


@app.callback(
    Output("download", "download"),
    Input("export", "n_clicks"),
    prevent_initial_call=True,
)
def export_report(_: int) -> dict[str, object]:
    return manager.stream_file("report.csv")
```

The browser fetches `/_dash_downloader/<signed-ticket>` directly. The endpoint
streams bytes without base64 encoding, sets safe download headers, and supports
single byte ranges for local files. File paths passed to `stream_file` must be
inside the configured `local_root`; symlinks escaping that root are rejected.

```python
descriptor = manager.stream_file("report.csv", filename="monthly-report.csv")
descriptor = manager.stream_generator(
    (line.encode("utf-8") for line in iter_lines()),
    filename="events.jsonl",
)
descriptor = manager.stream_dataframe(dataframe, filename="report.csv")
```

For generator downloads that must be repeatable, pass a callable that creates a
fresh iterable each time. Direct generator objects are one-shot and remain so after
the first download. Generator descriptors are process-local; use shared storage or
presigned URLs in multi-worker or multi-pod deployments.

`Downloader` is headless. Bind `status`, `progress_bytes`, `total_bytes`,
`speed_bps`, `error`, and `abort_count` to the app's own status UI. Set a new
`download` descriptor to start; increment `abort_count` to cancel. Its `mode` can
be `stream`, `native`, or `auto`. `auto` streams when the size is unknown or at most
`auto_threshold_bytes`, and uses a native browser download for larger files.
In native mode `completed` means the browser download was triggered; the browser
does not expose transfer completion to the page for ordinary native downloads.

## ASGI

The framework-independent ASGI app can be mounted at the same endpoint:

```python
from dash_downloader.adapters.asgi import DownloadASGI

download_app = DownloadASGI(manager)
```

Mount `download_app` at the root of your application, or set `path_prefix` when
mounting under a subpath. The Flask adapter is available from
`dash_downloader.adapters.flask`.

## Presigned URLs

Use `signed_url_download(url, filename=..., size_bytes=...)` when an object store
or another trusted service has already generated a presigned URL. That descriptor
downloads directly from the supplied URL and does not pass through the Python
adapter. Add the storage origin to the application's CSP `connect-src` policy.
The optional `s3` extra provides a boto3-based URL helper.

## Security and deployment

* Generate and rotate the signing secret through your deployment secret manager;
  never use the development environment's value in production.
* Tickets are bearer credentials. Their default lifetime is five minutes; keep
  descriptors private and avoid logging ticket URLs.
* Generator storage is in-process and is not shared across workers.
* Configure reverse proxies to forward `Range` and `Accept-Ranges`, disable
  buffering for streaming responses, and set suitable idle timeouts. The response
  includes `X-Accel-Buffering: no`.
* Presigned URL origins must be allowed by the browser's CSP and CORS policy.

## Development

```shell
uv sync --extra dev
uv run pytest tests/unit tests/integration
uv run ruff check .
uv run ruff format --check .
uv run mypy src/dash_downloader
npm ci
npm run typecheck
npm run build
uv run playwright install chromium
uv run pytest tests/e2e
uv build
```

Compare the streaming endpoint with Dash's base64 helper using
`uv run python benchmarks/bench_vs_dcc_download.py --size-mb 64`.

See [implementation-plan.md](implementation-plan.md) for the architecture and
release roadmap.
