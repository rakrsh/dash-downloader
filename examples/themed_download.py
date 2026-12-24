"""Run with: uv run --group examples python examples/themed_download.py dbc|dmc|ddk.

Set DASH_DOWNLOADER_SECRET to a secret of at least 32 bytes before starting.
See docs/guides/ui-integrations.rst for PowerShell and shell setup commands.
"""

from __future__ import annotations

import argparse
import logging
from typing import Any

from dash import Dash, Input, Output, State, ctx, dcc, html
from dash.exceptions import PreventUpdate

from dash_downloader import Downloader, DownloaderConfig, DownloadManager
from dash_downloader.adapters.flask import create_blueprint

REPORTS = {
    "csv": ("report.csv", b"name,value\nalpha,1\nbeta,2\n"),
    "text": ("report.txt", b"alpha: 1\nbeta: 2\n"),
}


def create_app(theme: str, manager: DownloadManager) -> Dash:
    """Create an example app; all controls and icons belong to the host app."""
    stylesheets: list[str] = []
    if theme == "dbc":
        import dash_bootstrap_components as dbc

        stylesheets = [dbc.themes.BOOTSTRAP]
        button = dbc.Button
        progress = dbc.Progress(id="progress", value=0)
    elif theme == "dmc":
        import dash_mantine_components as dmc

        button = dmc.Button
        progress = dmc.Progress(id="progress", value=0)
    elif theme == "ddk":
        import dash_design_kit as ddk

        button = html.Button
        progress = html.Progress(id="progress", value=0, max=100)
    else:
        raise ValueError(f"Unknown theme: {theme}")

    app = Dash(__name__, external_stylesheets=stylesheets)
    app.server.register_blueprint(create_blueprint(manager))
    content = html.Div(
        [
            html.H1("Export report"),
            dcc.Store(id="step", data=0),
            html.Div(id="step-label"),
            html.Div(
                [
                    html.Label("Format", htmlFor="format"),
                    dcc.Dropdown(
                        id="format",
                        options=[
                            {"label": "CSV", "value": "csv"},
                            {"label": "Text", "value": "text"},
                        ],
                        value="csv",
                        clearable=False,
                    ),
                    button("Next", id="next"),
                ],
                id="choose-panel",
            ),
            html.Div(
                [
                    html.P(id="selection"),
                    button("Back", id="back"),
                    button(
                        [html.Span("↓", **{"aria-hidden": "true"}), " Download"],
                        id="start",
                    ),
                    button("Cancel", id="cancel", disabled=True),
                ],
                id="confirm-panel",
                style={"display": "none"},
            ),
            Downloader(id="downloader", mode="stream"),
            progress,
            html.Div(id="status", role="status", **{"aria-live": "polite"}),
        ]
    )
    if theme == "dbc":
        app.layout = dbc.Container(content, fluid=True)
    elif theme == "dmc":
        app.layout = dmc.MantineProvider(dmc.Container(content))
    else:
        app.layout = ddk.App(ddk.Card(content))

    @app.callback(
        Output("step", "data"),
        Input("next", "n_clicks"),
        Input("back", "n_clicks"),
        prevent_initial_call=True,
    )
    def update_step(_: int | None, __: int | None) -> int:
        return 1 if ctx.triggered_id == "next" else 0

    @app.callback(
        Output("choose-panel", "style"),
        Output("confirm-panel", "style"),
        Output("step-label", "children"),
        Output("selection", "children"),
        Input("step", "data"),
        Input("format", "value"),
    )
    def render_step(step: int, selected: str) -> tuple[dict[str, str], dict[str, str], str, str]:
        choose_style = {} if step == 0 else {"display": "none"}
        confirm_style = {} if step == 1 else {"display": "none"}
        return choose_style, confirm_style, f"Step {step + 1} of 2", f"Format: {selected}"

    @app.callback(
        Output("downloader", "download"),
        Input("start", "n_clicks"),
        State("format", "value"),
        prevent_initial_call=True,
    )
    def start_download(_: int, selected: str) -> dict[str, Any]:
        if selected not in REPORTS:
            raise PreventUpdate
        filename, data = REPORTS[selected]
        return manager.stream_generator(lambda: [data], filename=filename, size_bytes=len(data))

    @app.callback(
        Output("downloader", "abort_count"),
        Input("cancel", "n_clicks"),
        State("downloader", "abort_count"),
        prevent_initial_call=True,
    )
    def cancel_download(_: int, count: int | None) -> int:
        return (count or 0) + 1

    @app.callback(
        Output("progress", "value"),
        Output("progress", "style"),
        Output("status", "children"),
        Output("cancel", "disabled"),
        Input("downloader", "status"),
        Input("downloader", "progress_bytes"),
        Input("downloader", "total_bytes"),
        Input("downloader", "error"),
    )
    def render_download(
        status: str | None, received: int | None, total: int | None, error: str | None
    ) -> tuple[float, dict[str, str], str, bool]:
        status = status or "idle"
        received = received or 0
        value = min(100.0, received * 100.0 / total) if total else 0.0
        if status == "completed" and total == 0:
            value = 100.0
        style = {} if total is not None else {"display": "none"}
        total_label = str(total) if total is not None else "unknown"
        message = f"{status}: {received} / {total_label} bytes"
        if error:
            message = f"{message} — {error}"
        return value, style, message, status not in {"pending", "downloading"}

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", choices=("dbc", "dmc", "ddk"))
    args = parser.parse_args()
    downloads = DownloadManager(DownloaderConfig.from_env())
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    create_app(args.theme, downloads).run()
