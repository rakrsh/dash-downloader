from __future__ import annotations

import gzip
import io
import runpy
import threading
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from playwright.sync_api import Page, expect, sync_playwright
from werkzeug.serving import WSGIRequestHandler, make_server


class QuietRequestHandler(WSGIRequestHandler):
    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        pass


def find_component(node: Any, component_id: str) -> Any:
    if getattr(node, "id", None) == component_id:
        return node
    children = getattr(node, "children", None)
    if children is None:
        return None
    if not isinstance(children, (list, tuple)):
        children = [children]
    for child in children:
        found = find_component(child, component_id)
        if found is not None:
            return found
    return None


@pytest.fixture
def large_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[str, dict[str, Any]]]:
    monkeypatch.setenv("DASH_DOWNLOADER_SECRET", "test-secret-key-that-is-at-least-32-bytes")
    example_path = Path(__file__).resolve().parents[2] / "examples" / "large_download_app.py"
    example = runpy.run_path(str(example_path))
    monkeypatch.setitem(example["dataframe_chunks"].__globals__, "CHUNK_ROWS", 100)
    app = example["app"]
    slider = find_component(app.layout, "row-count-slider")
    slider.min = 1000
    slider.max = 1003
    slider.step = 1
    slider.value = 1003
    slider.marks = {1000: "1000", 1003: "1003"}
    selector = find_component(app.layout, "stream-rows")
    selector.options = [{"label": "1003 rows", "value": 1003}]
    selector.value = 1003
    find_component(app.layout, "shard-count").value = 4
    server = make_server(
        "127.0.0.1", 0, app.server, threaded=True, request_handler=QuietRequestHandler
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", example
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


def test_large_export_scenarios(large_server: tuple[str, dict[str, Any]], tmp_path: Path) -> None:
    url, _ = large_server
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(accept_downloads=True)
        page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
        page.goto(url)

        name, csv = save_download(page, "#btn-dl-rawcsv", tmp_path)
        assert name == "telemetry_1003.csv"
        expect(page.locator("#dl-rawcsv-status")).to_contain_text("Handed off to your browser")
        expect(page.locator("#dl-rawcsv-cancel")).to_be_disabled()
        expect(page.locator("#dl-rawcsv-progress")).to_be_hidden()
        data = pd.read_csv(io.BytesIO(csv))
        assert len(data) == 1003
        assert data["event_id"].tolist() == list(range(1, 1004))
        assert save_download(page, "#btn-dl-rawcsv", tmp_path)[1] == csv

        name, compressed = save_download(page, "#btn-dl-csvgz", tmp_path)
        assert name == "telemetry_1003.csv.gz"
        assert gzip.decompress(compressed) == csv

        name, parquet = save_download(page, "#btn-dl-parquet", tmp_path)
        assert name == "telemetry_1003.parquet"
        parquet_data = pd.read_parquet(io.BytesIO(parquet))
        assert parquet_data["event_id"].tolist() == data["event_id"].tolist()
        assert parquet_data["region"].tolist() == data["region"].tolist()

        name, streamed = save_download(page, "#btn-dl-stream", tmp_path)
        assert name == "streamed_1003_rows.csv"
        assert len(pd.read_csv(io.BytesIO(streamed))) == 1003

        expect(page.locator("#btn-dl-job-zip")).to_be_disabled()
        page.locator("#btn-start-job").click()
        expect(page.locator("#job-status-text")).to_contain_text("Ready!", timeout=30000)
        name, archive_bytes = save_download(page, "#btn-dl-job-zip", tmp_path)
        assert name.startswith("telemetry_shards_") and name.endswith(".zip")
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            shards = sorted(name for name in archive.namelist() if name.endswith(".csv"))
            assert len(shards) == 4
            assert [len(pd.read_csv(io.BytesIO(archive.read(name)))) for name in shards] == [
                251,
                251,
                251,
                250,
            ]
            assert b"total_rows=1003" in archive.read("MANIFEST.txt")
        browser.close()


def test_missing_job_archive_reports_error(large_server: tuple[str, dict[str, Any]]) -> None:
    url, example = large_server
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
        page.goto(url)
        page.locator("#btn-start-job").click()
        expect(page.locator("#job-status-text")).to_contain_text("Ready!", timeout=30000)
        with example["JOBS_LOCK"]:
            job = next(iter(example["JOBS"].values()))
            Path(job["path"]).unlink()
        page.locator("#btn-dl-job-zip").click()
        expect(page.locator("#job-status-text")).to_have_text("Archive is no longer available.")
        browser.close()


def test_csv_source_is_lazy_and_repeatable(
    large_server: tuple[str, dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, example = large_server
    module = example["dataframe_chunks"].__globals__
    generate = module["generate_large_df"]
    generated = []

    def record_generation(n_rows: int, seed: int = 42, start_row: int = 0) -> pd.DataFrame:
        generated.append((n_rows, start_row))
        return generate(n_rows, seed=seed, start_row=start_row)

    monkeypatch.setitem(module, "generate_large_df", record_generation)
    descriptor, _, _ = example["dl_raw_csv"](1, 1003, "native")
    assert not generated
    ticket = descriptor["url"].rsplit("/", 1)[1]
    transfer = example["downloads"].serve(ticket)
    chunks = transfer.provider.iter_bytes(transfer.claims, None, None)
    first = next(chunks)
    assert generated == [(100, 0)]
    content = first + b"".join(chunks)
    assert len(generated) == 11
    assert len(pd.read_csv(io.BytesIO(content))) == 1003
    assert b"".join(transfer.provider.iter_bytes(transfer.claims, None, None)) == content


def test_old_unsigned_download_routes_are_not_registered(
    large_server: tuple[str, dict[str, Any]],
) -> None:
    _, example = large_server
    routes = {rule.rule for rule in example["app"].server.url_map.iter_rules()}
    assert "/stream/csv/<int:n_rows>" not in routes
    assert "/download/job/<job_id>" not in routes


def test_job_failure_is_visible(
    large_server: tuple[str, dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, example = large_server
    module = example["dataframe_chunks"].__globals__

    def fail_generation(n_rows: int, seed: int = 42, start_row: int = 0) -> pd.DataFrame:
        raise ValueError("Generation failed")

    monkeypatch.setitem(module, "generate_large_df", fail_generation)
    with example["JOBS_LOCK"]:
        example["JOBS"]["failed-job"] = {"status": "running", "progress": 0}
    with pytest.raises(ValueError, match="Generation failed"):
        example["build_zip_job"]("failed-job", 1003, 4)
    status = example["poll_zip_job"](1, "failed-job")
    assert status[1] == "Error: Archive generation failed; see server logs."
    assert status[2:] == (True, True)


def test_live_progress_and_cancel(
    large_server: tuple[str, dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    url, example = large_server
    released = threading.Event()

    def controlled_chunks(n_rows: int, seed: int = 42) -> Iterator[bytes]:
        yield b"first chunk"
        if not released.wait(timeout=15):
            raise TimeoutError("Test did not release the stream")
        yield b"last chunk"

    monkeypatch.setitem(example["dl_raw_csv"].__globals__, "csv_chunks", controlled_chunks)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page()
            page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
            page.goto(url)
            page.get_by_label("Live progress", exact=False).check()
            page.locator("#btn-dl-rawcsv").click()
            expect(page.locator("#dl-rawcsv-status")).to_have_text("Downloading...")
            expect(page.locator("#dl-rawcsv-details")).to_contain_text(
                "11 bytes received; total size unknown"
            )
            expect(page.locator("#dl-rawcsv-progress")).to_be_visible()
            expect(page.locator("#dl-rawcsv-progress")).not_to_have_attribute("value", "0")
            page.get_by_label("Browser-managed", exact=False).check()
            expect(page.locator("#dl-rawcsv-cancel")).to_be_enabled()
            page.locator("#dl-rawcsv-cancel").click()
            expect(page.locator("#dl-rawcsv-status")).to_have_text("Transfer cancelled.")
            expect(page.locator("#dl-rawcsv-progress")).to_be_hidden()
            expect(page.locator("#dl-rawcsv-cancel")).to_be_disabled()
            browser.close()
    finally:
        released.set()


def test_live_progress_reports_http_error(large_server: tuple[str, dict[str, Any]]) -> None:
    url, _ = large_server
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
        page.route("**/_dash_downloader/**", lambda route: route.fulfill(status=403))
        page.goto(url)
        page.get_by_label("Live progress", exact=False).check()
        page.locator("#btn-dl-stream").click()
        expect(page.locator("#dl-stream-status")).to_contain_text("Download failed:")
        expect(page.locator("#dl-stream-status")).to_contain_text("403")
        expect(page.locator("#dl-stream-cancel")).to_be_disabled()
        browser.close()


def test_known_size_progress_and_completion(
    large_server: tuple[str, dict[str, Any]], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    url, example = large_server
    released = threading.Event()
    manager = example["downloads"]
    stream_generator = manager.stream_generator

    def controlled_chunks(n_rows: int, seed: int = 42) -> Iterator[bytes]:
        yield b"first chunk"
        if not released.wait(timeout=15):
            raise TimeoutError("Test did not release the stream")
        yield b"last chunk"

    def known_size(source: Any, *, filename: str, size_bytes: int | None = None) -> dict[str, Any]:
        return stream_generator(source, filename=filename, size_bytes=21)

    monkeypatch.setitem(example["dl_raw_csv"].__globals__, "csv_chunks", controlled_chunks)
    monkeypatch.setattr(manager, "stream_generator", known_size)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(accept_downloads=True)
            page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
            page.goto(url)
            page.get_by_label("Live progress", exact=False).check()
            page.locator("#btn-dl-rawcsv").click()
            expect(page.locator("#dl-rawcsv-details")).to_contain_text("11 / 21 bytes (52%)")
            expect(page.locator("#dl-rawcsv-progress")).to_have_attribute(
                "value", "52.38095238095238"
            )
            with page.expect_download() as download_info:
                released.set()
            download_info.value.save_as(tmp_path / "completed.csv")
            assert (tmp_path / "completed.csv").read_bytes() == b"first chunklast chunk"
            expect(page.locator("#dl-rawcsv-status")).to_have_text(
                "Download ready. Your browser was asked to save it."
            )
            expect(page.locator("#dl-rawcsv-cancel")).to_be_disabled()
            browser.close()
    finally:
        released.set()


def test_parquet_preparation_feedback(
    large_server: tuple[str, dict[str, Any]], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    url, example = large_server
    started = threading.Event()
    released = threading.Event()
    original = example["dataframe_chunks"]

    def delayed_chunks(n_rows: int, seed: int = 42) -> Iterator[pd.DataFrame]:
        started.set()
        if not released.wait(timeout=15):
            raise TimeoutError("Test did not release preparation")
        yield from original(n_rows, seed)

    monkeypatch.setitem(example["dl_parquet"].__globals__, "dataframe_chunks", delayed_chunks)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(accept_downloads=True)
            page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
            page.goto(url)
            page.locator("#btn-dl-parquet").click()
            assert started.wait(timeout=5)
            expect(page.locator("#dl-parquet-preparing")).to_have_text("Preparing Parquet file...")
            expect(page.locator("#btn-dl-parquet")).to_be_disabled()
            with page.expect_download() as download_info:
                released.set()
            download_info.value.save_as(tmp_path / "prepared.parquet")
            expect(page.locator("#dl-parquet-preparing")).to_be_empty()
            expect(page.locator("#dl-parquet-status")).to_contain_text("Handed off")
            expect(page.locator("#btn-dl-parquet")).to_be_enabled()
            browser.close()
    finally:
        released.set()


def test_parquet_preparation_error_is_visible(
    large_server: tuple[str, dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    url, example = large_server

    def fail_chunks(n_rows: int, seed: int = 42) -> Iterator[pd.DataFrame]:
        raise ValueError("Preparation failed")
        yield

    monkeypatch.setitem(example["dl_parquet"].__globals__, "dataframe_chunks", fail_chunks)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.route("https://cdn.jsdelivr.net/**", lambda route: route.abort())
        page.goto(url)
        page.locator("#btn-dl-parquet").click()
        expect(page.locator("#heavy-loading-sink")).to_have_text("Export failed.")
        expect(page.locator("#telemetry-box")).to_have_text(
            "Parquet export failed; see server logs."
        )
        expect(page.locator("#btn-dl-parquet")).to_be_enabled()
        browser.close()
