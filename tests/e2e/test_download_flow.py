from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright


def test_stream_download_cancel_and_repeat(dash_server: str, tmp_path: Path) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(accept_downloads=True)
        page.goto(dash_server)

        with page.expect_download() as download_info:
            page.get_by_role("button", name="Prepare download").click()
        first_download = download_info.value
        first_path = tmp_path / first_download.suggested_filename
        first_download.save_as(first_path)
        assert first_download.suggested_filename == "sample.bin"
        assert first_path.stat().st_size == 8 * 64 * 1024
        page.get_by_test_id("status").wait_for(state="visible")
        page.wait_for_function(
            "() => document.querySelector('#status')?.textContent?.startsWith('completed:')"
        )

        with page.expect_download() as repeated_info:
            page.get_by_role("button", name="Prepare download").click()
        repeated_download = repeated_info.value
        repeated_path = tmp_path / f"repeat-{repeated_download.suggested_filename}"
        repeated_download.save_as(repeated_path)
        assert repeated_path.read_bytes() == first_path.read_bytes()

        page.get_by_label("Slow mode").check()
        page.get_by_role("button", name="Prepare download").click()
        page.wait_for_function(
            "() => /^(pending|downloading):/.test("
            "document.querySelector('#status')?.textContent || '')"
        )
        page.get_by_role("button", name="Cancel download").click()
        page.wait_for_function(
            "() => document.querySelector('#status')?.textContent?.startsWith('aborted:')"
        )
        browser.close()


def test_native_auto_and_presigned_url_downloads(dash_server: str, tmp_path: Path) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(accept_downloads=True)
        page.goto(dash_server)

        with page.expect_download() as native_info:
            page.get_by_role("button", name="Prepare native download").click()
        native_download = native_info.value
        native_path = tmp_path / native_download.suggested_filename
        native_download.save_as(native_path)
        assert native_download.suggested_filename == "native.bin"
        assert native_path.read_bytes() == b"native payload"
        page.get_by_test_id("native-status").get_by_text("completed").wait_for()

        with page.expect_download() as small_auto_info:
            page.get_by_role("button", name="Prepare small auto download").click()
        small_auto = small_auto_info.value
        small_path = tmp_path / small_auto.suggested_filename
        small_auto.save_as(small_path)
        assert small_auto.suggested_filename == "auto-8.bin"
        assert small_path.read_bytes() == b"x" * 8
        page.get_by_test_id("auto-status").get_by_text("completed").wait_for()
        page.get_by_test_id("auto-details").get_by_text("stream:8:8:active").wait_for()

        with page.expect_download() as large_auto_info:
            page.get_by_role("button", name="Prepare large auto download").click()
        large_auto = large_auto_info.value
        large_path = tmp_path / large_auto.suggested_filename
        large_auto.save_as(large_path)
        assert large_auto.suggested_filename == "auto-128.bin"
        assert large_path.read_bytes() == b"x" * 128
        page.get_by_test_id("auto-details").get_by_text("native:0:None:0").wait_for()
        with page.expect_response(
            lambda response: (
                "/_dash-update-component" in response.url
                and response.request.post_data_json.get("output") == "auto-downloader.abort_count"
            )
        ):
            page.get_by_role("button", name="Cancel auto download").click()
        page.get_by_test_id("auto-status").get_by_text("completed").wait_for()

        with page.expect_download() as direct_info:
            page.get_by_role("button", name="Prepare direct download").click()
        direct_download = direct_info.value
        direct_path = tmp_path / direct_download.suggested_filename
        direct_download.save_as(direct_path)
        assert direct_download.suggested_filename == "direct.bin"
        assert direct_path.read_bytes() == b"presigned payload"
        page.get_by_test_id("direct-status").get_by_text("completed").wait_for()

        browser.close()


def test_stream_download_reports_http_failure(dash_server: str) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(dash_server)
        page.get_by_role("button", name="Prepare failing download").click()

        page.wait_for_function(
            "() => document.querySelector('[data-testid=\"error-status\"]')"
            "?.textContent?.startsWith('error:')"
        )
        assert "403" in (page.get_by_test_id("error-status").text_content() or "")
        browser.close()


def test_native_completed_only_means_download_started(dash_server: str, tmp_path: Path) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(accept_downloads=True)
        page.goto(dash_server)
        with page.expect_download() as download_info:
            page.get_by_role("button", name="Prepare delayed native download").click()
            page.get_by_test_id("native-status").get_by_text("completed").wait_for()
            assert page.request.post(f"{dash_server}/release-unknown").status == 204
        path = tmp_path / "delayed.bin"
        download_info.value.save_as(path)
        assert path.read_bytes() == b"firstlast!"
        browser.close()


@pytest.mark.parametrize(
    ("button", "expected_total"),
    [
        ("Prepare unknown-length download", "unknown"),
        ("Prepare declared-length download", "10"),
    ],
)
def test_stream_without_content_length(
    dash_server: str, tmp_path: Path, button: str, expected_total: str
) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(accept_downloads=True)
        page.goto(dash_server)
        page.get_by_role("button", name=button).click()
        page.wait_for_function(
            "expected => document.querySelector('[data-testid=\"unknown-status\"]')"
            "?.textContent === `downloading:${expected}`",
            arg=expected_total,
            timeout=5000,
        )
        with page.expect_download() as download_info:
            assert page.request.post(f"{dash_server}/release-unknown").status == 204
        path = tmp_path / "unknown.bin"
        download_info.value.save_as(path)
        assert path.read_bytes() == b"firstlast!"
        page.get_by_test_id("unknown-status").get_by_text("completed:10").wait_for()
        browser.close()
