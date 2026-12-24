from __future__ import annotations

from typing import Any

from dash.development.base_component import Component


class Downloader(Component):
    """Headless Dash component that executes download descriptors."""

    _children_props: list[str] = []
    _base_nodes = ["children"]
    _namespace = "dash_downloader"
    _type = "Downloader"
    _prop_names = [
        "id",
        "download",
        "mode",
        "effective_mode",
        "auto_threshold_bytes",
        "progress_throttle_ms",
        "abort_count",
        "status",
        "progress_bytes",
        "total_bytes",
        "speed_bps",
        "error",
    ]
    _valid_wildcard_attributes: list[str] = []

    def __init__(
        self,
        id: str | dict[str, str | int | float | bool],
        download: dict[str, Any] | None = None,
        mode: str = "auto",
        auto_threshold_bytes: int = 50 * 1024 * 1024,
        progress_throttle_ms: int = 200,
        abort_count: int = 0,
        status: str | None = None,
        progress_bytes: int | None = None,
        total_bytes: int | None = None,
        speed_bps: float | None = None,
        error: str | None = None,
        effective_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        if mode not in {"auto", "stream", "native"}:
            raise ValueError("mode must be 'auto', 'stream', or 'native'")
        if auto_threshold_bytes < 0:
            raise ValueError("auto_threshold_bytes cannot be negative")
        if progress_throttle_ms <= 0:
            raise ValueError("progress_throttle_ms must be positive")
        super().__init__(  # type: ignore[no-untyped-call]
            id=id,
            download=download,
            mode=mode,
            effective_mode=effective_mode,
            auto_threshold_bytes=auto_threshold_bytes,
            progress_throttle_ms=progress_throttle_ms,
            abort_count=abort_count,
            status=status,
            progress_bytes=progress_bytes,
            total_bytes=total_bytes,
            speed_bps=speed_bps,
            error=error,
            **kwargs,
        )
