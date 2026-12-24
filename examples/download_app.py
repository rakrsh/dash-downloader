"""Download examples; set DASH_DOWNLOADER_SECRET before running this app."""

import io
import json
import logging
import os
import tempfile
import zipfile
from datetime import datetime

import dash_bootstrap_components as dbc
import pandas as pd
import plotly.express as px
from dash import ALL, MATCH, Dash, Input, Output, State, ctx, dash_table, dcc, html, no_update

from dash_downloader import Downloader, DownloaderConfig, DownloadManager
from dash_downloader.adapters.flask import create_blueprint

# ---------------------------------------------------------------------------
# Sample data
# ---------------------------------------------------------------------------
df_gapminder = px.data.gapminder().query("year == 2007").copy()

# Pre-created dummy file in a dedicated local-provider root
_TEMP_DIR = tempfile.TemporaryDirectory(prefix="dash_download_demo_")
TEMP_DIR = _TEMP_DIR.name
DISK_SAMPLE_PATH = os.path.join(TEMP_DIR, "server_report.log")
with open(DISK_SAMPLE_PATH, "w", encoding="utf-8") as f:
    f.write(f"[INFO] Report generated at {datetime.now().isoformat()}\n")
    f.write(f"[INFO] Total countries loaded: {len(df_gapminder)}\n")
    f.write("[INFO] Status: OK\n")

# Simulated file catalog for pattern-matching downloads
FILE_CATALOG = [
    {"id": "cfg", "name": "app_config.json", "desc": "Application JSON config"},
    {"id": "notes", "name": "release_notes.md", "desc": "Markdown changelog"},
    {"id": "metrics", "name": "summary_metrics.csv", "desc": "Aggregated KPI table"},
]

# ---------------------------------------------------------------------------
# App Setup
# ---------------------------------------------------------------------------
app = Dash(__name__, external_stylesheets=[dbc.themes.FLATLY])
app.title = "dash-downloader – All Scenarios UI"
downloads = DownloadManager(DownloaderConfig.from_env(), local_root=TEMP_DIR)
app.server.register_blueprint(create_blueprint(downloads))

continents = sorted(df_gapminder["continent"].unique())

app.layout = dbc.Container(
    fluid=True,
    className="py-4 px-4",
    children=[
        # Header
        dbc.Row(
            dbc.Col(
                [
                    html.H2("dash-downloader — Comprehensive Scenarios", className="fw-bold mb-1"),
                    html.P(
                        "Demonstrating text and JSON, filtered CSV and Excel, disk files, "
                        "binary data, ZIP bundles, pattern-matching buttons, and shared downloads.",
                        className="text-muted mb-3",
                    ),
                ]
            )
        ),
        # Status Alert Banner
        dbc.Alert(
            id="download-status",
            color="light",
            className="border py-2 mb-4",
            children="Ready — click any download button below to trigger a file download.",
        ),
        # -------------------------------------------------------------------
        # Row 1: Filter Controls + Live Preview Table
        # -------------------------------------------------------------------
        dbc.Card(
            className="mb-4 shadow-sm",
            children=[
                dbc.CardHeader(
                    html.Strong("1. Filtered Dataset Exports (CSV, Multi-Sheet Excel, ZIP Bundle)")
                ),
                dbc.CardBody(
                    [
                        dbc.Row(
                            [
                                dbc.Col(
                                    [
                                        html.Label(
                                            "Filter by Continent",
                                            className="form-label fw-semibold",
                                        ),
                                        dcc.Dropdown(
                                            id="continent-filter",
                                            options=[{"label": c, "value": c} for c in continents],
                                            value=[],
                                            multi=True,
                                            placeholder="All continents...",
                                        ),
                                    ],
                                    md=5,
                                ),
                                dbc.Col(
                                    [
                                        html.Label(
                                            "Export Actions",
                                            className="form-label fw-semibold d-block",
                                        ),
                                        dbc.ButtonGroup(
                                            [
                                                dbc.Button(
                                                    "CSV (UTF-8)", id="btn-dl-csv", color="primary"
                                                ),
                                                dbc.Button(
                                                    "Excel (.xlsx Multi-Sheet)",
                                                    id="btn-dl-xlsx",
                                                    color="success",
                                                ),
                                                dbc.Button(
                                                    "JSON Records", id="btn-dl-json", color="info"
                                                ),
                                                dbc.Button(
                                                    "ZIP Bundle (All)",
                                                    id="btn-dl-zip",
                                                    color="dark",
                                                ),
                                            ],
                                            className="flex-wrap",
                                        ),
                                    ],
                                    md=7,
                                ),
                            ],
                            className="mb-3 align-items-end",
                        ),
                        dash_table.DataTable(
                            id="preview-table",
                            columns=[{"name": c, "id": c} for c in df_gapminder.columns],
                            data=df_gapminder.head(8).to_dict("records"),
                            page_size=6,
                            style_table={"overflowX": "auto"},
                            style_cell={
                                "textAlign": "left",
                                "padding": "6px 10px",
                                "fontSize": "0.9rem",
                            },
                            style_header={"backgroundColor": "#f1f5f9", "fontWeight": "bold"},
                        ),
                    ]
                ),
            ],
        ),
        # -------------------------------------------------------------------
        # Row 2: Text, Disk File & Binary/Image Downloads
        # -------------------------------------------------------------------
        dbc.Row(
            [
                dbc.Col(
                    dbc.Card(
                        className="h-100 shadow-sm",
                        children=[
                            dbc.CardHeader(
                                html.Strong("2. Direct String, Disk File & Binary Downloads")
                            ),
                            dbc.CardBody(
                                [
                                    html.P(
                                        "Download generated text, a local file, and a chart image.",
                                        className="text-muted small",
                                    ),
                                    dbc.InputGroup(
                                        [
                                            dbc.InputGroupText("Custom note:"),
                                            dbc.Input(
                                                id="custom-text-input",
                                                value="Hello from dash-downloader!",
                                                type="text",
                                            ),
                                            dbc.Button(
                                                "Download .txt", id="btn-dl-txt", color="secondary"
                                            ),
                                        ],
                                        className="mb-3",
                                    ),
                                    dbc.Row(
                                        [
                                            dbc.Col(
                                                dbc.Button(
                                                    "Download Disk Log",
                                                    id="btn-dl-disk",
                                                    color="warning",
                                                    className="w-100 mb-2",
                                                ),
                                                md=6,
                                            ),
                                            dbc.Col(
                                                dbc.Button(
                                                    "Download Chart PNG",
                                                    id="btn-dl-png",
                                                    color="danger",
                                                    className="w-100 mb-2",
                                                ),
                                                md=6,
                                            ),
                                        ]
                                    ),
                                    dcc.Graph(
                                        id="sample-chart",
                                        figure=px.scatter(
                                            df_gapminder,
                                            x="gdpPercap",
                                            y="lifeExp",
                                            size="pop",
                                            color="continent",
                                            hover_name="country",
                                            log_x=True,
                                            height=260,
                                            title="Gapminder 2007 (Filtered Live)",
                                        ),
                                        config={"displayModeBar": False},
                                    ),
                                ]
                            ),
                        ],
                    ),
                    md=7,
                    className="mb-4",
                ),
                # -----------------------------------------------------------
                # Row 2 Right: Pattern-Matching Dynamic Multi-File List
                # -----------------------------------------------------------
                dbc.Col(
                    dbc.Card(
                        className="h-100 shadow-sm",
                        children=[
                            dbc.CardHeader(
                                html.Strong("3. Pattern-Matching Multi-File List (MATCH)")
                            ),
                            dbc.CardBody(
                                [
                                    html.P(
                                        "Each row has its own button and Downloader using "
                                        "pattern-matching IDs.",
                                        className="text-muted small",
                                    ),
                                    dbc.ListGroup(
                                        [
                                            dbc.ListGroupItem(
                                                dbc.Row(
                                                    [
                                                        dbc.Col(
                                                            [
                                                                html.Div(
                                                                    item["name"],
                                                                    className="fw-semibold",
                                                                ),
                                                                html.Small(
                                                                    item["desc"],
                                                                    className="text-muted",
                                                                ),
                                                            ],
                                                            width=8,
                                                        ),
                                                        dbc.Col(
                                                            [
                                                                dbc.Button(
                                                                    "Download",
                                                                    id={
                                                                        "type": "pm-dl-btn",
                                                                        "index": item["id"],
                                                                    },
                                                                    size="sm",
                                                                    color="outline-primary",
                                                                    className="w-100",
                                                                ),
                                                                Downloader(
                                                                    id={
                                                                        "type": "pm-dl-target",
                                                                        "index": item["id"],
                                                                    }
                                                                ),
                                                            ],
                                                            width=4,
                                                            className="d-flex align-items-center",
                                                        ),
                                                    ]
                                                )
                                            )
                                            for item in FILE_CATALOG
                                        ],
                                        className="mb-3",
                                    ),
                                    html.Hr(),
                                    html.H6(
                                        "4. Single Shared Downloader (Dropdown Selector)",
                                        className="fw-semibold",
                                    ),
                                    dbc.InputGroup(
                                        [
                                            dcc.Dropdown(
                                                id="shared-format-select",
                                                options=[
                                                    {"label": "CSV", "value": "csv"},
                                                    {
                                                        "label": "TSV (Tab-separated)",
                                                        "value": "tsv",
                                                    },
                                                    {"label": "JSON", "value": "json"},
                                                ],
                                                value="csv",
                                                clearable=False,
                                                style={"flex": "1"},
                                            ),
                                            dbc.Button(
                                                "Export", id="btn-dl-shared", color="primary"
                                            ),
                                        ]
                                    ),
                                ]
                            ),
                        ],
                    ),
                    md=5,
                    className="mb-4",
                ),
            ]
        ),
        # -------------------------------------------------------------------
        # Headless download targets (scenario-specific)
        # -------------------------------------------------------------------
        Downloader(id="dl-csv"),
        Downloader(id="dl-xlsx"),
        Downloader(id="dl-json"),
        Downloader(id="dl-zip"),
        Downloader(id="dl-txt"),
        Downloader(id="dl-disk"),
        Downloader(id="dl-png"),
        Downloader(id="dl-shared"),
    ],
)


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------
def get_filtered_df(selected_continents):
    if not selected_continents:
        return df_gapminder.copy()
    return df_gapminder[df_gapminder["continent"].isin(selected_continents)].copy()


def stream_content(content, filename):
    payload = content.encode("utf-8") if isinstance(content, str) else content
    return downloads.stream_generator(
        lambda: (payload,), filename=filename, size_bytes=len(payload)
    )


# ---------------------------------------------------------------------------
# Live Table & Chart Filtering
# ---------------------------------------------------------------------------
@app.callback(
    Output("preview-table", "data"),
    Output("sample-chart", "figure"),
    Input("continent-filter", "value"),
)
def update_views(selected_continents):
    dff = get_filtered_df(selected_continents)
    fig = px.scatter(
        dff,
        x="gdpPercap",
        y="lifeExp",
        size="pop",
        color="continent",
        hover_name="country",
        log_x=True,
        height=260,
        title=f"Gapminder 2007 ({len(dff)} countries)",
    )
    return dff.to_dict("records"), fig


# ---------------------------------------------------------------------------
# Scenario 1A: Streaming CSV
# ---------------------------------------------------------------------------
@app.callback(
    Output("dl-csv", "download"),
    Input("btn-dl-csv", "n_clicks"),
    State("continent-filter", "value"),
    prevent_initial_call=True,
)
def download_csv(_, selected_continents):
    dff = get_filtered_df(selected_continents)
    return downloads.stream_dataframe(dff, filename="gapminder_filtered.csv")


# ---------------------------------------------------------------------------
# Scenario 1B: Multi-Sheet Excel
# ---------------------------------------------------------------------------
@app.callback(
    Output("dl-xlsx", "download"),
    Input("btn-dl-xlsx", "n_clicks"),
    State("continent-filter", "value"),
    prevent_initial_call=True,
)
def download_excel(_, selected_continents):
    dff = get_filtered_df(selected_continents)
    summary = dff.groupby("continent", as_index=False).agg(
        countries=("country", "count"), avg_lifeExp=("lifeExp", "mean"), total_pop=("pop", "sum")
    )

    def to_xlsx(bytes_io):
        with pd.ExcelWriter(bytes_io, engine="openpyxl") as writer:
            dff.to_excel(writer, sheet_name="Filtered_Data", index=False)
            summary.to_excel(writer, sheet_name="Continent_Summary", index=False)

    output = io.BytesIO()
    to_xlsx(output)
    return stream_content(output.getvalue(), "gapminder_report.xlsx")


# ---------------------------------------------------------------------------
# Scenario 1C: JSON String Payload
# ---------------------------------------------------------------------------
@app.callback(
    Output("dl-json", "download"),
    Input("btn-dl-json", "n_clicks"),
    State("continent-filter", "value"),
    prevent_initial_call=True,
)
def download_json(_, selected_continents):
    dff = get_filtered_df(selected_continents)
    payload = {
        "generated_at": datetime.now().isoformat(),
        "row_count": len(dff),
        "records": dff.to_dict("records"),
    }
    return stream_content(json.dumps(payload, indent=2), "gapminder_filtered.json")


# ---------------------------------------------------------------------------
# Scenario 1D: In-Memory ZIP Archive (multiple files bundled into 1 download)
# ---------------------------------------------------------------------------
@app.callback(
    Output("dl-zip", "download"),
    Input("btn-dl-zip", "n_clicks"),
    State("continent-filter", "value"),
    prevent_initial_call=True,
)
def download_zip(_, selected_continents):
    dff = get_filtered_df(selected_continents)

    def build_zip(bytes_io):
        with zipfile.ZipFile(bytes_io, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("data.csv", dff.to_csv(index=False))
            zf.writestr("data.json", dff.to_json(orient="records", indent=2))
            zf.writestr("README.txt", f"Exported {len(dff)} rows at {datetime.now().isoformat()}\n")

    output = io.BytesIO()
    build_zip(output)
    return stream_content(output.getvalue(), "gapminder_bundle.zip")


# ---------------------------------------------------------------------------
# Scenario 2A: Custom Plain Text
# ---------------------------------------------------------------------------
@app.callback(
    Output("dl-txt", "download"),
    Input("btn-dl-txt", "n_clicks"),
    State("custom-text-input", "value"),
    prevent_initial_call=True,
)
def download_txt(_, text_value):
    return stream_content(text_value or "", "custom_note.txt")


# ---------------------------------------------------------------------------
# Scenario 2B: File from Disk
# ---------------------------------------------------------------------------
@app.callback(
    Output("dl-disk", "download"),
    Input("btn-dl-disk", "n_clicks"),
    prevent_initial_call=True,
)
def download_disk_file(_):
    return downloads.stream_file(DISK_SAMPLE_PATH, filename="server_report.log")


# ---------------------------------------------------------------------------
# Scenario 2C: Binary Chart Image Export (Plotly -> PNG bytes)
# ---------------------------------------------------------------------------
@app.callback(
    Output("dl-png", "download"),
    Output("download-status", "children", allow_duplicate=True),
    Input("btn-dl-png", "n_clicks"),
    State("sample-chart", "figure"),
    prevent_initial_call=True,
)
def download_chart_png(_, fig_dict):
    try:
        import plotly.io as pio

        img_bytes = pio.to_image(fig_dict, format="png", width=900, height=500, scale=2)
        return stream_content(img_bytes, "gapminder_chart.png"), "Triggered chart PNG download."
    except (ValueError, RuntimeError) as exc:
        return no_update, f"PNG export failed: {exc}"


# ---------------------------------------------------------------------------
# Scenario 3: Pattern-Matching Individual Row Downloads (MATCH)
# ---------------------------------------------------------------------------
@app.callback(
    Output({"type": "pm-dl-target", "index": MATCH}, "download"),
    Input({"type": "pm-dl-btn", "index": MATCH}, "n_clicks"),
    State({"type": "pm-dl-btn", "index": MATCH}, "id"),
    prevent_initial_call=True,
)
def download_pattern_match(_, btn_id):
    file_id = btn_id["index"]
    if file_id == "cfg":
        return stream_content(
            json.dumps({"env": "dev", "retries": 3, "debug": True}, indent=2),
            "app_config.json",
        )
    if file_id == "notes":
        md = "# Release Notes\n\n- Added multi-sheet Excel export\n- Added ZIP bundle support\n"
        return stream_content(md, "release_notes.md")
    if file_id == "metrics":
        metrics = df_gapminder.groupby("continent", as_index=False)["gdpPercap"].mean()
        return downloads.stream_dataframe(metrics, filename="summary_metrics.csv")
    return no_update


# ---------------------------------------------------------------------------
# Scenario 4: Single Shared Downloader driven by a Dropdown
# ---------------------------------------------------------------------------
@app.callback(
    Output("dl-shared", "download"),
    Input("btn-dl-shared", "n_clicks"),
    State("shared-format-select", "value"),
    State("continent-filter", "value"),
    prevent_initial_call=True,
)
def download_shared(_, fmt, selected_continents):
    dff = get_filtered_df(selected_continents)
    if fmt == "csv":
        return downloads.stream_dataframe(dff, filename="export.csv")
    if fmt == "tsv":
        return stream_content(dff.to_csv(sep="\t", index=False), "export.tsv")
    if fmt == "json":
        return stream_content(dff.to_json(orient="records", indent=2), "export.json")
    return no_update


# ---------------------------------------------------------------------------
# Unified Status Banner Update
# ---------------------------------------------------------------------------
@app.callback(
    Output("download-status", "children"),
    Input("btn-dl-csv", "n_clicks"),
    Input("btn-dl-xlsx", "n_clicks"),
    Input("btn-dl-json", "n_clicks"),
    Input("btn-dl-zip", "n_clicks"),
    Input("btn-dl-txt", "n_clicks"),
    Input("btn-dl-disk", "n_clicks"),
    Input("btn-dl-shared", "n_clicks"),
    Input({"type": "pm-dl-btn", "index": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def update_status(*_):
    triggered = ctx.triggered_id
    return f"Triggered download via: {triggered} at {datetime.now().strftime('%H:%M:%S')}"


if __name__ == "__main__":
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    app.run()
