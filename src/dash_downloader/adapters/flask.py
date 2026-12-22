from __future__ import annotations

from collections.abc import Iterator

from flask import Blueprint, Response, abort, request

from dash_downloader.descriptors import DownloadManager
from dash_downloader.headers import RangeNotSatisfiable, base_response_headers
from dash_downloader.signing import ExpiredTicket, InvalidTicket


def create_blueprint(manager: DownloadManager, name: str = "dash_downloader") -> Blueprint:
    """Create a Flask blueprint serving signed download tickets."""
    blueprint = Blueprint(name, __name__, url_prefix=manager.config.url_prefix)

    @blueprint.get("/<ticket>")
    def download(ticket: str) -> Response:
        try:
            transfer = manager.serve(ticket, request.headers.get("Range"))
        except ExpiredTicket:
            abort(410, description="Download ticket has expired")
        except InvalidTicket:
            abort(403, description="Invalid download ticket")
        except FileNotFoundError:
            abort(404, description="Download is no longer available")
        except PermissionError:
            abort(403, description="Download is not permitted")
        except RangeNotSatisfiable as exc:
            response = Response(status=416, headers=base_response_headers("download"))
            response.headers["Content-Range"] = f"bytes */{exc.size_bytes}"
            return response

        filename = str(transfer.claims.get("filename") or "download")
        headers = base_response_headers(filename)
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

        body: Iterator[bytes] = transfer.provider.iter_bytes(
            transfer.claims, transfer.start, transfer.end
        )
        return Response(body, status=transfer.status_code, headers=headers, direct_passthrough=True)

    return blueprint
