# dash-downloader

Secure, streaming downloads for Dash and Python web applications. `dash-downloader`
keeps file bytes out of Dash callback payloads and provides signed, expiring download
links, local-file range requests, generator streaming, and a headless React component
that reports progress and supports cancellation.

## Visual references

The component is headless; these diagrams explain the data flow and illustrate
status UI that an application can build around it.

### Architecture and data flow

![Dash callback, signed descriptor, browser component, adapter, and storage architecture](docs/_static/architecture.svg)

*The callback returns a small descriptor. Download bytes travel directly through
the HTTP adapter rather than through callback JSON.*

### Example status panel

![Illustrative application download panel with downloading, completed, and error states](docs/_static/component-status.svg)

*Illustrative host-application UI; these visual controls are not rendered by the
Downloader component itself.*

### Browser transfer modes

![Stream, native, and auto download mode comparison](docs/_static/transfer-modes.svg)

### Ticket and byte-range flow

![HMAC ticket validation and local file HTTP range response flow](docs/_static/range-request.svg)

## Install

```shell
pip install dash-downloader
```

For development, install the JavaScript toolchain with `npm ci` and the Python
development dependencies with `uv sync --locked --group dev --group examples`.
The development and examples groups include Playwright and sample UI dependencies.
Install documentation dependencies with `uv sync --locked --group docs`.

## Documentation

The detailed Sphinx documentation uses the Furo theme. Build it locally with:

```shell
uv sync --group docs
uv run --group docs sphinx-build -b html -W --keep-going docs docs/_build/html
```

Open `docs/_build/html/index.html` to browse the generated site. The guide covers
installation, Dash setup, download sources, component status and cancellation,
Flask/ASGI adapters, security, deployment, and the Python API.

The development documentation displays the version as `dev`. Tagged stable
documentation displays its semantic package version, such as `v0.1.0`.

The published site contains a development edition from `main` and separate
editions for stable semantic-version tags. To build all versions locally, fetch
the relevant Git refs and run:

```shell
uv run --group docs python scripts/build_versioned_docs.py
```

The versioned site is written to `docs/_build/versioned`; its root page redirects
to the development edition.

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
Use `effective_mode` to tell stream feedback from native browser handoff in the
app-owned status UI.
For customizable DBC, DMC, and DDK layouts, see
[UI integrations and migration](docs/guides/ui-integrations.rst). The DDK example
requires a licensed installation and has not been verified in public CI.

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
uv sync --locked --group dev
uv run pytest tests/unit tests/integration
uv run ruff check .
uv run ruff format --check .
uv run mypy src/dash_downloader
npm ci
npm run typecheck
npm run build
uv sync --locked --group dev --group examples
uv run --group examples playwright install chromium
uv run --group examples pytest tests/e2e
uv build
```

Compare the streaming endpoint with Dash's base64 helper using
`uv run python benchmarks/bench_vs_dcc_download.py --size-mb 64`.

See the [Sphinx documentation](docs/index.rst) for detailed usage and API
reference. The repository includes [development and release checks](docs/development.rst),
plus release and testing guidance for contributors.

See [CHANGELOG.md](CHANGELOG.md) for release highlights and compatibility notes.
