"""Large downloads; set DASH_DOWNLOADER_SECRET before running this app."""

import io
import logging
import os
import tempfile
import threading
import time
import uuid
import zipfile
import zlib
from datetime import datetime
from pathlib import Path

import dash_bootstrap_components as dbc
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from dash import Dash, Input, Output, State, dcc, html, no_update

from dash_downloader import Downloader, DownloaderConfig, DownloadManager
from dash_downloader.adapters.flask import create_blueprint

# ---------------------------------------------------------------------------
# Background Job Registry (for async large archive generation)
# ---------------------------------------------------------------------------
JOBS = {}
JOBS_LOCK = threading.Lock()
_TEMP_DIR = tempfile.TemporaryDirectory(prefix="dash_large_dl_")
TEMP_DIR = _TEMP_DIR.name
CHUNK_ROWS = 50_000


def generate_large_df(n_rows: int, seed: int = 42, start_row: int = 0) -> pd.DataFrame:
    """Generates a realistic synthetic telemetry/sales dataset."""
    rng = np.random.default_rng(seed)
    return pd.DataFrame(
        {
            "event_id": np.arange(start_row + 1, start_row + n_rows + 1, dtype=np.int64),
            "timestamp": pd.date_range("2025-01-01", periods=n_rows, freq="s")
            + pd.to_timedelta(start_row, unit="s"),
            "region": rng.choice(["APAC", "EMEA", "AMER", "LATAM"], size=n_rows),
            "service": rng.choice(
                ["auth-api", "billing", "ingest", "ml-worker", "gateway"], size=n_rows
            ),
            "latency_ms": np.round(rng.gamma(shape=2.5, scale=18.0, size=n_rows), 2),
            "bytes_out": rng.integers(256, 65536, size=n_rows, dtype=np.int32),
            "status_code": rng.choice([200, 200, 200, 201, 400, 404, 500], size=n_rows),
            "amount_usd": np.round(rng.uniform(1.0, 2500.0, size=n_rows), 2),
        }
    )


def bounded_rows(n_rows: int) -> int:
    return min(max(int(n_rows), 1_000), 2_000_000)


def dataframe_chunks(n_rows: int, seed: int = 42):
    for start in range(0, n_rows, CHUNK_ROWS):
        size = min(CHUNK_ROWS, n_rows - start)
        yield generate_large_df(size, seed=seed + start // CHUNK_ROWS, start_row=start)


def csv_chunks(n_rows: int, seed: int = 42):
    for index, frame in enumerate(dataframe_chunks(n_rows, seed)):
        yield frame.to_csv(index=False, header=index == 0)


def gzip_csv_chunks(n_rows: int):
    compressor = zlib.compressobj(level=6, wbits=16 + zlib.MAX_WBITS)
    for text in csv_chunks(n_rows):
        chunk = compressor.compress(text.encode("utf-8"))
        if chunk:
            yield chunk
    yield compressor.flush()


def build_zip_job(job_id: str, n_rows: int, n_shards: int):
    """Runs in a background thread to generate a multi-shard ZIP on disk."""
    zip_path = os.path.join(TEMP_DIR, f"telemetry_bundle_{job_id}.zip")
    completed = False
    try:
        rows_per_shard, remainder = divmod(n_rows, n_shards)
        with zipfile.ZipFile(
            zip_path, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as zf:
            for i in range(n_shards):
                shard_rows = rows_per_shard + (i < remainder)
                with zf.open(f"shard_{i + 1:02d}_of_{n_shards:02d}.csv", "w") as member:
                    with io.TextIOWrapper(member, encoding="utf-8", newline="") as text:
                        for chunk in csv_chunks(shard_rows, seed=100 + i):
                            text.write(chunk)
                with JOBS_LOCK:
                    JOBS[job_id]["progress"] = int(((i + 1) / n_shards) * 100)

            manifest = (
                f"job_id={job_id}\n"
                f"total_rows={n_rows}\n"
                f"shards={n_shards}\n"
                f"generated_at={datetime.now().isoformat()}\n"
            )
            zf.writestr("MANIFEST.txt", manifest)

        with JOBS_LOCK:
            JOBS[job_id].update(
                {"path": zip_path, "size": os.path.getsize(zip_path), "status": "done"}
            )
        completed = True
    finally:
        if not completed:
            with JOBS_LOCK:
                JOBS[job_id].update(
                    {"status": "error", "error": "Archive generation failed; see server logs."}
                )


# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------
app = Dash(__name__, external_stylesheets=[dbc.themes.FLATLY])
app.title = "Large Downloads with dash-downloader"
downloads = DownloadManager(DownloaderConfig.from_env(), local_root=TEMP_DIR)
app.server.register_blueprint(create_blueprint(downloads))


def feedback_panel(download_id: str):
    return html.Div(
        [
            html.Div(id=f"{download_id}-preparing", role="status", className="small mt-2"),
            html.Div(
                [
                    html.Div(
                        "Ready",
                        id=f"{download_id}-status",
                        role="status",
                        **{"aria-live": "polite"},
                        className="small mt-2",
                    ),
                    html.Div(id=f"{download_id}-details", className="small text-muted"),
                    html.Progress(
                        id=f"{download_id}-progress",
                        max=100,
                        style={"display": "none", "width": "100%"},
                        **{"aria-label": "Download progress"},
                    ),
                    dbc.Button(
                        "Cancel transfer",
                        id=f"{download_id}-cancel",
                        color="secondary",
                        size="sm",
                        disabled=True,
                        className="mt-1",
                    ),
                ],
                id=f"{download_id}-transfer-feedback",
            ),
        ],
        className="mb-3",
    )


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------
app.layout = dbc.Container(
    fluid=True,
    className="py-4 px-4",
    children=[
        html.H2("Large-File Downloads (dash-downloader)", className="fw-bold mb-1"),
        html.P(
            "Download compressed CSV, Parquet, background ZIP archives, and chunked CSV "
            "without base64 callback payloads.",
            className="text-muted mb-4",
        ),
        html.Fieldset(
            [
                html.Legend("Download feedback", className="fs-6 fw-semibold"),
                dcc.RadioItems(
                    id="transfer-mode",
                    options=[
                        {
                            "label": " Browser-managed (recommended for large files)",
                            "value": "native",
                        },
                        {
                            "label": " Live progress (buffers the file in browser memory)",
                            "value": "stream",
                        },
                    ],
                    value="native",
                ),
                html.P(
                    "Browser-managed downloads show handoff only; check your browser's "
                    "downloads for progress and completion. Live progress can use "
                    "substantial memory for large files.",
                    className="text-muted small",
                ),
            ],
        ),
        # Global Row-Count Control
        dbc.Card(
            className="mb-4 shadow-sm",
            children=dbc.CardBody(
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                html.Label(
                                    "Dataset Size (rows)", className="form-label fw-semibold"
                                ),
                                dcc.Slider(
                                    id="row-count-slider",
                                    min=50_000,
                                    max=500_000,
                                    step=50_000,
                                    value=150_000,
                                    marks={
                                        50_000: "50k",
                                        150_000: "150k",
                                        250_000: "250k",
                                        350_000: "350k",
                                        500_000: "500k",
                                    },
                                ),
                            ],
                            md=8,
                        ),
                        dbc.Col(
                            [
                                html.Div(
                                    "Telemetry Output", className="text-muted small fw-semibold"
                                ),
                                html.Div(
                                    id="telemetry-box",
                                    className="font-monospace small text-primary",
                                    children="Waiting for export...",
                                ),
                            ],
                            md=4,
                        ),
                    ],
                    className="align-items-center",
                )
            ),
        ),
        dbc.Row(
            [
                # Scenario 1 & 2: Compressed / columnar downloads
                dbc.Col(
                    dbc.Card(
                        className="h-100 shadow-sm",
                        children=[
                            dbc.CardHeader(html.Strong("A. Compressed & Columnar Exports")),
                            dbc.CardBody(
                                [
                                    html.P(
                                        "Streams CSV and gzip in chunks. Parquet is built in "
                                        "a temporary file and then served from disk.",
                                        className="text-muted small",
                                    ),
                                    dbc.Button(
                                        "Download Gzipped CSV (.csv.gz)",
                                        id="btn-dl-csvgz",
                                        color="primary",
                                        className="w-100 mb-2",
                                    ),
                                    feedback_panel("dl-csvgz"),
                                    dbc.Button(
                                        "Download Apache Parquet (.parquet)",
                                        id="btn-dl-parquet",
                                        color="success",
                                        className="w-100 mb-2",
                                    ),
                                    feedback_panel("dl-parquet"),
                                    dbc.Button(
                                        "Download Raw CSV",
                                        id="btn-dl-rawcsv",
                                        color="outline-danger",
                                        className="w-100",
                                    ),
                                    feedback_panel("dl-rawcsv"),
                                    dcc.Loading(
                                        html.Div(
                                            id="heavy-loading-sink",
                                            className="mt-2 small text-muted",
                                        )
                                    ),
                                ]
                            ),
                        ],
                    ),
                    md=4,
                    className="mb-4",
                ),
                # Scenario 3: Async Background Multi-Shard ZIP Job
                dbc.Col(
                    dbc.Card(
                        className="h-100 shadow-sm",
                        children=[
                            dbc.CardHeader(
                                html.Strong("B. Async Multi-Shard ZIP Job (Non-Blocking)")
                            ),
                            dbc.CardBody(
                                [
                                    html.P(
                                        "Builds CSV shards in a background thread. Polls "
                                        "progress without blocking Dash workers.",
                                        className="text-muted small",
                                    ),
                                    dbc.InputGroup(
                                        [
                                            dbc.InputGroupText("Shards"),
                                            dbc.Input(
                                                id="shard-count",
                                                type="number",
                                                min=2,
                                                max=20,
                                                value=5,
                                            ),
                                            dbc.Button(
                                                "Start Build", id="btn-start-job", color="dark"
                                            ),
                                        ],
                                        className="mb-3",
                                    ),
                                    dbc.Progress(
                                        id="job-progress",
                                        value=0,
                                        striped=True,
                                        animated=True,
                                        className="mb-2",
                                    ),
                                    html.Div(
                                        id="job-status-text",
                                        className="small text-muted mb-3",
                                        children="Idle",
                                    ),
                                    dbc.Button(
                                        "Download Completed ZIP",
                                        id="btn-dl-job-zip",
                                        color="info",
                                        className="w-100",
                                        disabled=True,
                                    ),
                                    feedback_panel("dl-job-zip"),
                                ]
                            ),
                        ],
                    ),
                    md=4,
                    className="mb-4",
                ),
                # Scenario 4: Chunked generator
                dbc.Col(
                    dbc.Card(
                        className="h-100 shadow-sm",
                        children=[
                            dbc.CardHeader(html.Strong("C. Chunked CSV Stream")),
                            dbc.CardBody(
                                [
                                    html.P(
                                        "Generates and serves CSV in bounded chunks using "
                                        "a signed download descriptor.",
                                        className="text-muted small",
                                    ),
                                    html.Label(
                                        "Stream Row Count", className="form-label small fw-semibold"
                                    ),
                                    dcc.Dropdown(
                                        id="stream-rows",
                                        options=[
                                            {"label": "250,000 rows (~18 MB)", "value": 250_000},
                                            {"label": "500,000 rows (~36 MB)", "value": 500_000},
                                            {
                                                "label": "1,000,000 rows (~72 MB)",
                                                "value": 1_000_000,
                                            },
                                        ],
                                        value=500_000,
                                        clearable=False,
                                        className="mb-3",
                                    ),
                                    dbc.Button(
                                        "Stream CSV (HTTP Chunked)",
                                        id="btn-dl-stream",
                                        color="warning",
                                        className="w-100",
                                    ),
                                    feedback_panel("dl-stream"),
                                ]
                            ),
                        ],
                    ),
                    md=4,
                    className="mb-4",
                ),
            ]
        ),
        # Individual descriptors capture the chosen transfer mode.
        Downloader(id="dl-csvgz", mode="native"),
        Downloader(id="dl-parquet", mode="native"),
        Downloader(id="dl-rawcsv", mode="native"),
        Downloader(id="dl-job-zip", mode="native"),
        Downloader(id="dl-stream", mode="native"),
        dcc.Store(id="active-job-id"),
        dcc.Interval(id="job-poll-interval", interval=400, disabled=True),
    ],
)


def register_feedback(download_id: str) -> None:
    @app.callback(
        Output(f"{download_id}-status", "children"),
        Output(f"{download_id}-details", "children"),
        Output(f"{download_id}-progress", "value"),
        Output(f"{download_id}-progress", "style"),
        Output(f"{download_id}-cancel", "disabled"),
        Input(download_id, "status"),
        Input(download_id, "effective_mode"),
        Input(download_id, "progress_bytes"),
        Input(download_id, "total_bytes"),
        Input(download_id, "speed_bps"),
        Input(download_id, "error"),
    )
    def show_feedback(status, mode, received, total, speed, error):
        hidden = {"display": "none", "width": "100%"}
        visible = {"width": "100%"}
        if status == "error":
            return f"Download failed: {error or 'Unknown error'}", "", None, hidden, True
        if status == "aborted":
            return "Transfer cancelled.", "", None, hidden, True
        if mode == "native" and status == "completed":
            return (
                "Handed off to your browser. Check its downloads for progress and completion.",
                "",
                None,
                hidden,
                True,
            )
        if mode == "stream" and status in {"pending", "downloading"}:
            received = received or 0
            if total is not None:
                percent = min(100, received * 100 / total) if total else 0
                details = f"{received:,} / {total:,} bytes ({percent:.0f}%)"
            else:
                percent = None
                details = f"{received:,} bytes received; total size unknown"
            if speed:
                details += f" | {speed / 1_048_576:.1f} MiB/s"
            label = "Connecting..." if status == "pending" else "Downloading..."
            return label, details, percent, visible, False
        if mode == "stream" and status == "completed":
            return "Download ready. Your browser was asked to save it.", "", 100, visible, True
        return "Ready", "", None, hidden, True

    @app.callback(
        Output(download_id, "abort_count"),
        Input(f"{download_id}-cancel", "n_clicks"),
        State(download_id, "abort_count"),
        prevent_initial_call=True,
    )
    def cancel_transfer(_, count):
        return (count or 0) + 1


for _download_id in ("dl-csvgz", "dl-parquet", "dl-rawcsv", "dl-job-zip", "dl-stream"):
    register_feedback(_download_id)


def preparation_running(download_id: str, button_id: str, message: str):
    return [
        (Output(f"{download_id}-preparing", "children"), message, ""),
        (Output(f"{download_id}-transfer-feedback", "style"), {"display": "none"}, {}),
        (Output(button_id, "disabled"), True, False),
    ]


# ---------------------------------------------------------------------------
# Callback A1: Gzipped CSV
# ---------------------------------------------------------------------------
@app.callback(
    Output("dl-csvgz", "download"),
    Output("telemetry-box", "children", allow_duplicate=True),
    Output("heavy-loading-sink", "children", allow_duplicate=True),
    Input("btn-dl-csvgz", "n_clicks"),
    State("row-count-slider", "value"),
    State("transfer-mode", "value"),
    prevent_initial_call=True,
    running=preparation_running("dl-csvgz", "btn-dl-csvgz", "Preparing download..."),
)
def dl_csv_gz(_, n_rows, mode):
    n_rows = bounded_rows(n_rows)
    descriptor = downloads.stream_generator(
        lambda: gzip_csv_chunks(n_rows), filename=f"telemetry_{n_rows}.csv.gz"
    )
    descriptor["mode"] = mode
    return descriptor, f"CSV.GZ | {n_rows:,} rows | prepared", "Last export: Gzipped CSV"


# ---------------------------------------------------------------------------
# Callback A2: Parquet written to a temporary file
# ---------------------------------------------------------------------------
@app.callback(
    Output("dl-parquet", "download"),
    Output("telemetry-box", "children", allow_duplicate=True),
    Output("heavy-loading-sink", "children", allow_duplicate=True),
    Input("btn-dl-parquet", "n_clicks"),
    State("row-count-slider", "value"),
    State("transfer-mode", "value"),
    prevent_initial_call=True,
    running=preparation_running("dl-parquet", "btn-dl-parquet", "Preparing Parquet file..."),
)
def dl_parquet(_, n_rows, mode):
    n_rows = bounded_rows(n_rows)
    t0 = time.perf_counter()
    file_path = None
    keep_file = False
    try:
        fd, file_path = tempfile.mkstemp(dir=TEMP_DIR, suffix=".parquet")
        os.close(fd)
        frames = iter(dataframe_chunks(n_rows))
        first = pa.Table.from_pandas(next(frames), preserve_index=False)
        with pq.ParquetWriter(file_path, first.schema, compression="snappy") as writer:
            writer.write_table(first)
            for frame in frames:
                writer.write_table(pa.Table.from_pandas(frame, preserve_index=False))
        descriptor = downloads.stream_file(file_path, filename=f"telemetry_{n_rows}.parquet")
        descriptor["mode"] = mode
        keep_file = True
    except (OSError, ValueError, pa.ArrowException):
        logging.exception("Could not prepare the Parquet export")
        return no_update, "Parquet export failed; see server logs.", "Export failed."
    finally:
        if not keep_file and file_path is not None:
            Path(file_path).unlink(missing_ok=True)
    dt = time.perf_counter() - t0
    msg = f"Parquet | {n_rows:,} rows | {descriptor['size_bytes'] / 1e6:.2f} MB | {dt:.2f}s"
    return descriptor, msg, "Last export: Parquet (Snappy)"


# ---------------------------------------------------------------------------
# Callback A3: Raw CSV
# ---------------------------------------------------------------------------
@app.callback(
    Output("dl-rawcsv", "download"),
    Output("telemetry-box", "children", allow_duplicate=True),
    Output("heavy-loading-sink", "children", allow_duplicate=True),
    Input("btn-dl-rawcsv", "n_clicks"),
    State("row-count-slider", "value"),
    State("transfer-mode", "value"),
    prevent_initial_call=True,
    running=preparation_running("dl-rawcsv", "btn-dl-rawcsv", "Preparing download..."),
)
def dl_raw_csv(_, n_rows, mode):
    n_rows = bounded_rows(n_rows)
    descriptor = downloads.stream_generator(
        lambda: csv_chunks(n_rows), filename=f"telemetry_{n_rows}.csv"
    )
    descriptor["mode"] = mode
    return descriptor, f"Raw CSV | {n_rows:,} rows | prepared", "Last export: Raw CSV"


# ---------------------------------------------------------------------------
# Callback B1: Start Async Multi-Shard ZIP Job
# ---------------------------------------------------------------------------
@app.callback(
    Output("active-job-id", "data"),
    Output("job-poll-interval", "disabled"),
    Output("btn-dl-job-zip", "disabled"),
    Output("job-status-text", "children"),
    Input("btn-start-job", "n_clicks"),
    State("row-count-slider", "value"),
    State("shard-count", "value"),
    prevent_initial_call=True,
)
def start_zip_job(_, n_rows, n_shards):
    n_rows = bounded_rows(n_rows)
    job_id = str(uuid.uuid4())
    n_shards = max(2, min(int(n_shards or 5), 20))
    with JOBS_LOCK:
        JOBS[job_id] = {"status": "running", "progress": 0, "path": None, "size": 0, "error": None}
    threading.Thread(target=build_zip_job, args=(job_id, n_rows, n_shards), daemon=True).start()
    return job_id, False, True, f"Building {n_shards} shards for {n_rows:,} rows..."


# ---------------------------------------------------------------------------
# Callback B2: Poll Job Progress & Enable Download
# ---------------------------------------------------------------------------
@app.callback(
    Output("job-progress", "value"),
    Output("job-status-text", "children", allow_duplicate=True),
    Output("job-poll-interval", "disabled", allow_duplicate=True),
    Output("btn-dl-job-zip", "disabled", allow_duplicate=True),
    Input("job-poll-interval", "n_intervals"),
    State("active-job-id", "data"),
    prevent_initial_call=True,
)
def poll_zip_job(_, job_id):
    with JOBS_LOCK:
        current = JOBS.get(job_id)
        job = current.copy() if current else None
    if not job:
        return 0, "No active job.", True, True
    if job["status"] == "running":
        return job["progress"], f"Compressing shards... {job['progress']}%", False, True
    if job["status"] == "done":
        size_mb = job["size"] / 1e6
        return 100, f"Ready! Archive size: {size_mb:.2f} MB", True, False
    return 0, f"Error: {job['error']}", True, True


@app.callback(
    Output("dl-job-zip", "download"),
    Output("job-status-text", "children", allow_duplicate=True),
    Input("btn-dl-job-zip", "n_clicks"),
    State("active-job-id", "data"),
    State("transfer-mode", "value"),
    prevent_initial_call=True,
    running=preparation_running("dl-job-zip", "btn-dl-job-zip", "Preparing download..."),
)
def download_zip_job(_, job_id, mode):
    with JOBS_LOCK:
        current = JOBS.get(job_id)
        job = current.copy() if current else None
    if not job or job["status"] != "done":
        return no_update, "Archive is not ready."
    try:
        descriptor = downloads.stream_file(
            job["path"], filename=f"telemetry_shards_{job_id[:8]}.zip"
        )
    except (FileNotFoundError, PermissionError):
        return no_update, "Archive is no longer available."
    descriptor["mode"] = mode
    return descriptor, "Archive ready."


@app.callback(
    Output("dl-stream", "download"),
    Input("btn-dl-stream", "n_clicks"),
    State("stream-rows", "value"),
    State("transfer-mode", "value"),
    prevent_initial_call=True,
    running=preparation_running("dl-stream", "btn-dl-stream", "Preparing download..."),
)
def download_stream(_, n_rows, mode):
    n_rows = bounded_rows(n_rows)
    descriptor = downloads.stream_generator(
        lambda: csv_chunks(n_rows, seed=1), filename=f"streamed_{n_rows}_rows.csv"
    )
    descriptor["mode"] = mode
    return descriptor


if __name__ == "__main__":
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    app.run(threaded=True)
