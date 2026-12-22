from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import unquote

from dash_downloader.descriptors import DownloadManager
from dash_downloader.headers import RangeNotSatisfiable, base_response_headers
from dash_downloader.signing import ExpiredTicket, InvalidTicket

ASGIReceive = Callable[[], Awaitable[dict[str, Any]]]
ASGISend = Callable[[dict[str, Any]], Awaitable[None]]


class DownloadASGI:
    """Minimal ASGI 3 application for signed download responses."""

    def __init__(self, manager: DownloadManager, path_prefix: str | None = None) -> None:
        self.manager = manager
        self.path_prefix = path_prefix or manager.config.url_prefix

    async def __call__(self, scope: dict[str, Any], receive: ASGIReceive, send: ASGISend) -> None:
        if scope["type"] != "http":
            raise RuntimeError("DownloadASGI only supports HTTP scopes")
        if scope.get("method") not in {"GET", "HEAD"}:
            await self._respond(send, 405, {"Allow": "GET, HEAD"}, b"Method not allowed")
            return
        path = unquote(str(scope.get("path", "")))
        prefix = self.path_prefix.rstrip("/") + "/"
        if not path.startswith(prefix) or "/" in path[len(prefix) :]:
            await self._respond(send, 404, {}, b"Not found")
            return
        ticket = path[len(prefix) :]
        request_headers = {key.lower(): value for key, value in scope.get("headers", [])}
        try:
            transfer = self.manager.serve(
                ticket, request_headers.get(b"range", b"").decode("latin-1") or None
            )
        except ExpiredTicket:
            await self._respond(send, 410, {}, b"Download ticket has expired")
            return
        except InvalidTicket:
            await self._respond(send, 403, {}, b"Invalid download ticket")
            return
        except FileNotFoundError:
            await self._respond(send, 404, {}, b"Download is no longer available")
            return
        except PermissionError:
            await self._respond(send, 403, {}, b"Download is not permitted")
            return
        except RangeNotSatisfiable as exc:
            await self._respond(
                send,
                416,
                {
                    **base_response_headers("download"),
                    "Content-Range": f"bytes */{exc.size_bytes}",
                },
                b"",
            )
            return

        headers = base_response_headers(str(transfer.claims.get("filename") or "download"))
        if transfer.size_bytes is not None:
            headers["Accept-Ranges"] = "bytes" if transfer.provider.supports_range else "none"
        if transfer.status_code == 206:
            assert transfer.start is not None and transfer.end is not None
            headers["Content-Range"] = (
                f"bytes {transfer.start}-{transfer.end}/{transfer.size_bytes}"
            )
            headers["Content-Length"] = str(transfer.end - transfer.start + 1)
        elif transfer.size_bytes is not None:
            headers["Content-Length"] = str(transfer.size_bytes)
        await send(
            {
                "type": "http.response.start",
                "status": transfer.status_code,
                "headers": [
                    (key.lower().encode("latin-1"), value.encode("latin-1"))
                    for key, value in headers.items()
                ],
            }
        )
        if scope["method"] == "HEAD":
            await send({"type": "http.response.body", "body": b"", "more_body": False})
            return
        for chunk in transfer.provider.iter_bytes(transfer.claims, transfer.start, transfer.end):
            await send({"type": "http.response.body", "body": chunk, "more_body": True})
        await send({"type": "http.response.body", "body": b"", "more_body": False})

    @staticmethod
    async def _respond(send: ASGISend, status: int, headers: dict[str, str], body: bytes) -> None:
        headers = {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            **headers,
        }
        if body:
            headers["Content-Length"] = str(len(body))
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (key.lower().encode("latin-1"), value.encode("latin-1"))
                    for key, value in headers.items()
                ],
            }
        )
        await send({"type": "http.response.body", "body": body, "more_body": False})
