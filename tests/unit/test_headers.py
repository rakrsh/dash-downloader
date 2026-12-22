import pytest

from dash_downloader.headers import (
    RangeNotSatisfiable,
    content_disposition,
    parse_range_header,
)


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("bytes=2-5", (2, 5)),
        ("bytes=8-", (8, 9)),
        ("bytes=-3", (7, 9)),
        ("bytes=-30", (0, 9)),
    ],
)
def test_parse_byte_ranges(header: str, expected: tuple[int, int]) -> None:
    assert parse_range_header(header, 10) == expected


@pytest.mark.parametrize("header", ["items=0-1", "bytes=10-", "bytes=4-2", "bytes=0-1,4-5"])
def test_reject_unsatisfiable_or_multiple_ranges(header: str) -> None:
    with pytest.raises(RangeNotSatisfiable):
        parse_range_header(header, 10)


def test_rejects_extremely_large_range_numbers() -> None:
    with pytest.raises(RangeNotSatisfiable):
        parse_range_header(f"bytes={'9' * 5000}-", 10)


def test_content_disposition_sanitizes_and_preserves_utf8() -> None:
    header = content_disposition("../résumé\r\n.csv")

    assert "filename*=UTF-8''r%C3%A9sum%C3%A9.csv" in header
    assert "\r" not in header and "\n" not in header
