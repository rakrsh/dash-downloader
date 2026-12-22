from __future__ import annotations

import re
from urllib.parse import quote


class RangeNotSatisfiable(ValueError):
    """A requested byte range cannot be served."""

    def __init__(self, size_bytes: int) -> None:
        super().__init__("Requested byte range is not satisfiable")
        self.size_bytes = size_bytes


def content_disposition(filename: str) -> str:
    """Build a safe attachment header with an ASCII fallback and UTF-8 name."""
    basename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    safe_name = "".join(
        char for char in basename if char >= " " and char not in {"\x7f", "\r", "\n"}
    ).strip()
    if not safe_name or safe_name in {".", ".."}:
        safe_name = "download"
    fallback = safe_name.encode("ascii", "replace").decode("ascii")
    fallback = re.sub(r'["\\]', "_", fallback)
    encoded = quote(safe_name, safe="!#$&+-.^_`|~")
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{encoded}"


def parse_range_header(value: str, size_bytes: int) -> tuple[int, int]:
    """Parse a single RFC 7233 byte range into inclusive start/end offsets."""
    if size_bytes < 0:
        raise ValueError("size_bytes cannot be negative")
    if not value.lower().startswith("bytes=") or "," in value:
        raise RangeNotSatisfiable(size_bytes)
    range_value = value[6:].strip()
    match = re.fullmatch(r"(\d*)-(\d*)", range_value)
    if not match or size_bytes == 0:
        raise RangeNotSatisfiable(size_bytes)
    first, last = match.groups()
    try:
        if not first:
            suffix_length = int(last) if last else 0
            if suffix_length <= 0:
                raise RangeNotSatisfiable(size_bytes)
            return max(size_bytes - suffix_length, 0), size_bytes - 1
        start = int(first)
        end = int(last) if last else size_bytes - 1
    except ValueError as exc:
        raise RangeNotSatisfiable(size_bytes) from exc
    if start >= size_bytes or end < start:
        raise RangeNotSatisfiable(size_bytes)
    return start, min(end, size_bytes - 1)


def base_response_headers(filename: str) -> dict[str, str]:
    return {
        "Content-Disposition": content_disposition(filename),
        "Cache-Control": "no-store",
        "Content-Type": "application/octet-stream",
        "X-Content-Type-Options": "nosniff",
        "X-Accel-Buffering": "no",
    }
