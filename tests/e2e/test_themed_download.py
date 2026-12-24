from __future__ import annotations

import importlib.util
import runpy
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from dash_downloader import DownloaderConfig, DownloadManager


@pytest.fixture(params=["dbc", "dmc", "ddk"])
def themed_server(request: pytest.FixtureRequest) -> Iterator[str]:
    theme = str(request.param)
    if theme == "ddk" and importlib.util.find_spec("dash_design_kit") is None:
        pytest.skip("Dash Design Kit is not installed")

    example_path = Path(__file__).resolve().parents[2] / "examples" / "themed_download.py"
    example = runpy.run_path(str(example_path))
    manager = DownloadManager(DownloaderConfig("e2e-secret-key-that-is-at-least-32-bytes"))
    release_stream = threading.Event()
    stream_generator = manager.stream_generator

    def controlled_generator(
        source: Any, *, filename: str, size_bytes: int | None = None
    ) -> dict[str, Any]:
        if filename != "report.txt":
            return stream_generator(source, filename=filename, size_bytes=size_bytes)

        def chunks() -> Iterator[bytes]:
            yield b"alpha: 1\n"
            if not release_stream.wait(timeout=15):
                raise TimeoutError("Test download was not released")
            yield b"beta: 2\n"

        return stream_generator(chunks, filename=filename)

    manager.stream_generator = controlled_generator  # type: ignore[method-assign]
    app = example["create_app"](theme, manager)
    server = make_server("127.0.0.1", 0, app.server, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        release_stream.set()
        server.shutdown()
        thread.join(timeout=5)


def test_themed_wizard_download(themed_server: str, tmp_path: Path) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(accept_downloads=True)
        page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
        page.goto(themed_server)
        expect(page.locator("#step-label")).to_have_text("Step 1 of 2")
        page.get_by_role("button", name="Next").click()
        expect(page.locator("#step-label")).to_have_text("Step 2 of 2")
        expect(page.locator("#selection")).to_have_text("Format: csv")
        page.get_by_role("button", name="Back").click()
        expect(page.locator("#step-label")).to_have_text("Step 1 of 2")
        page.get_by_role("button", name="Next").click()

        with page.expect_download() as download_info:
            page.get_by_role("button", name="Download").click()
        download = download_info.value
        path = tmp_path / download.suggested_filename
        download.save_as(path)
        assert download.suggested_filename == "report.csv"
        assert path.read_bytes() == b"name,value\nalpha,1\nbeta,2\n"
        expect(page.locator("#status")).to_contain_text("completed:")
        expect(page.get_by_role("button", name="Cancel")).to_be_disabled()
        browser.close()


def test_themed_wizard_reports_error(themed_server: str) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
        page.route(
            "**/_dash_downloader/**",
            lambda route: route.fulfill(status=403, body="Forbidden"),
        )
        page.goto(themed_server)
        page.get_by_role("button", name="Next").click()
        page.get_by_role("button", name="Download").click()
        expect(page.locator("#status")).to_contain_text("error:")
        expect(page.locator("#status")).to_contain_text("403")
        browser.close()


def test_themed_wizard_cancels_stream(themed_server: str) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
        page.goto(themed_server)
        page.locator("#format").click()
        page.get_by_text("Text", exact=True).click()
        page.get_by_role("button", name="Next").click()
        expect(page.locator("#selection")).to_have_text("Format: text")
        page.get_by_role("button", name="Download").click()
        expect(page.locator("#status")).to_contain_text("downloading:")
        expect(page.locator("#status")).to_contain_text("/ unknown bytes")
        expect(page.locator("#progress")).to_be_hidden()
        cancel = page.get_by_role("button", name="Cancel")
        expect(cancel).to_be_enabled()
        cancel.click()
        expect(page.locator("#status")).to_contain_text("aborted:")
        expect(cancel).to_be_disabled()
        browser.close()
