from pathlib import Path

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
