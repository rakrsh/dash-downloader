import pytest
from dash import Dash, html

from dash_downloader import Downloader


def test_component_serializes_props_for_dash() -> None:
    component = Downloader(id="download", mode="stream", abort_count=2)
    props = component.to_plotly_json()["props"]

    assert props["mode"] == "stream"
    assert props["abort_count"] == 2


def test_component_accepts_pattern_matching_id() -> None:
    component_id = {"type": "download", "index": "report"}
    component = Downloader(id=component_id)

    assert component.to_plotly_json()["props"]["id"] == component_id


def test_dash_includes_and_serves_component_bundle() -> None:
    app = Dash(__name__)
    app.layout = html.Div([Downloader(id="download")])
    scripts = app._generate_scripts_html()
    component_script = next(
        line.strip() for line in scripts.splitlines() if "dash_downloader" in line
    )
    asset_path = component_script.split('src="', 1)[1].split('"', 1)[0]

    response = app.server.test_client().get(asset_path)

    assert response.status_code == 200
    assert b"dash_downloader" in response.data


def test_component_rejects_invalid_transfer_options() -> None:
    with pytest.raises(ValueError, match="mode"):
        Downloader(id="download", mode="invalid")
    with pytest.raises(ValueError, match="auto_threshold_bytes"):
        Downloader(id="download", auto_threshold_bytes=-1)
