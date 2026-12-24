from __future__ import annotations

import io
import json
import runpy
import threading
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.io as pio
import pytest
from playwright.sync_api import Page, expect, sync_playwright
from werkzeug.serving import WSGIRequestHandler, make_server


class QuietRequestHandler(WSGIRequestHandler):
    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        pass


@pytest.fixture
def export_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("DASH_DOWNLOADER_SECRET", "test-secret-key-that-is-at-least-32-bytes")
    data = pd.DataFrame(
        [
            {
                "country": "India",
                "continent": "Asia",
                "year": 2007,
                "lifeExp": 65,
                "pop": 10,
                "gdpPercap": 100,
            },
            {
                "country": "Japan",
                "continent": "Asia",
                "year": 2007,
                "lifeExp": 82,
                "pop": 5,
                "gdpPercap": 500,
            },
            {
                "country": "Germany",
                "continent": "Europe",
                "year": 2007,
                "lifeExp": 79,
                "pop": 7,
                "gdpPercap": 400,
            },
        ]
    )
    monkeypatch.setattr(px.data, "gapminder", lambda: data.copy())
    with sync_playwright() as playwright:
        monkeypatch.setenv("BROWSER_PATH", playwright.chromium.executable_path)
    example_path = Path(__file__).resolve().parents[2] / "examples" / "download_app.py"
    example = runpy.run_path(str(example_path))
    server = make_server(
        "127.0.0.1", 0, example["app"].server, threaded=True, request_handler=QuietRequestHandler
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(timeout=5)
        example["_TEMP_DIR"].cleanup()


def save_download(page: Page, selector: str, tmp_path: Path) -> tuple[str, bytes]:
    with page.expect_download() as download_info:
        page.locator(selector).click()
    download = download_info.value
    path = tmp_path / download.suggested_filename
    download.save_as(path)
    return download.suggested_filename, path.read_bytes()


def test_export_scenarios(export_server: str, tmp_path: Path) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(accept_downloads=True)
        page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
        page.goto(export_server)
        page.locator("#continent-filter").click()
        page.get_by_role("listbox").get_by_text("Asia", exact=True).click()
        expect(page.locator("#preview-table")).to_contain_text("Japan")
        expect(page.locator("#preview-table")).not_to_contain_text("Germany")

        name, csv = save_download(page, "#btn-dl-csv", tmp_path)
        assert name == "gapminder_filtered.csv"
        assert list(pd.read_csv(io.BytesIO(csv))["country"]) == ["India", "Japan"]
        assert save_download(page, "#btn-dl-csv", tmp_path)[1] == csv

        name, excel = save_download(page, "#btn-dl-xlsx", tmp_path)
        assert name == "gapminder_report.xlsx"
        with pd.ExcelFile(io.BytesIO(excel)) as workbook:
            assert workbook.sheet_names == ["Filtered_Data", "Continent_Summary"]
            assert list(pd.read_excel(workbook, sheet_name="Filtered_Data")["country"]) == [
                "India",
                "Japan",
            ]

        name, payload = save_download(page, "#btn-dl-json", tmp_path)
        assert name == "gapminder_filtered.json"
        report = json.loads(payload)
        assert report["row_count"] == 2
        assert {item["country"] for item in report["records"]} == {"India", "Japan"}

        name, payload = save_download(page, "#btn-dl-zip", tmp_path)
        assert name == "gapminder_bundle.zip"
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            assert set(archive.namelist()) == {"data.csv", "data.json", "README.txt"}
            assert list(pd.read_csv(io.BytesIO(archive.read("data.csv")))["country"]) == [
                "India",
                "Japan",
            ]

        page.locator("#custom-text-input").fill("Example note")
        assert save_download(page, "#btn-dl-txt", tmp_path) == (
            "custom_note.txt",
            b"Example note",
        )
        name, payload = save_download(page, "#btn-dl-disk", tmp_path)
        assert name == "server_report.log"
        assert b"[INFO] Total countries loaded: 3" in payload
        name, png = save_download(page, "#btn-dl-png", tmp_path)
        assert name == "gapminder_chart.png"
        assert png.startswith(b"\x89PNG\r\n\x1a\n")

        pattern_payloads = {}
        for description, filename in [
            ("Application JSON config", "app_config.json"),
            ("Markdown changelog", "release_notes.md"),
            ("Aggregated KPI table", "summary_metrics.csv"),
        ]:
            with page.expect_download() as download_info:
                page.locator(".list-group-item").filter(has_text=description).get_by_role(
                    "button", name="Download"
                ).click()
            download = download_info.value
            assert download.suggested_filename == filename
            path = tmp_path / filename
            download.save_as(path)
            pattern_payloads[filename] = path.read_bytes()

        assert json.loads(pattern_payloads["app_config.json"])["env"] == "dev"
        assert pattern_payloads["release_notes.md"].startswith(b"# Release Notes")
        metrics = pd.read_csv(io.BytesIO(pattern_payloads["summary_metrics.csv"]))
        assert set(metrics["continent"]) == {"Asia", "Europe"}

        name, payload = save_download(page, "#btn-dl-shared", tmp_path)
        assert name == "export.csv"
        assert list(pd.read_csv(io.BytesIO(payload))["country"]) == ["India", "Japan"]
        page.locator("#shared-format-select").click()
        page.get_by_text("TSV (Tab-separated)", exact=True).click()
        name, payload = save_download(page, "#btn-dl-shared", tmp_path)
        assert name == "export.tsv"
        assert list(pd.read_csv(io.BytesIO(payload), sep="\t")["country"]) == ["India", "Japan"]
        page.locator("#shared-format-select").click()
        page.get_by_role("listbox").get_by_text("JSON", exact=True).click()
        name, payload = save_download(page, "#btn-dl-shared", tmp_path)
        assert name == "export.json"
        assert {item["country"] for item in json.loads(payload)} == {"India", "Japan"}
        browser.close()


def test_png_generation_error_is_visible(
    export_server: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_image(*args: object, **kwargs: object) -> bytes:
        raise RuntimeError("Chrome is unavailable")

    monkeypatch.setattr(pio, "to_image", fail_image)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
        page.goto(export_server)
        page.locator("#btn-dl-png").click()
        expect(page.locator("#download-status")).to_contain_text("Chrome is unavailable")
        browser.close()
