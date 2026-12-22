from __future__ import annotations

from importlib import import_module
from typing import Any


def create_presigned_url(
    *,
    bucket: str,
    key: str,
    expires_in: int = 300,
    client: Any | None = None,
    filename: str | None = None,
) -> str:
    """Create an S3 GET URL; boto3 is imported only when no client is injected."""
    if expires_in <= 0 or expires_in > 7 * 24 * 60 * 60:
        raise ValueError("expires_in must be between 1 second and 7 days")
    if client is None:
        try:
            boto3 = import_module("boto3")
        except ModuleNotFoundError as exc:
            raise RuntimeError("Install dash-downloader[s3] to use the S3 helper") from exc
        client = boto3.client("s3")
    params: dict[str, str] = {"Bucket": bucket, "Key": key}
    if filename:
        from dash_downloader.headers import content_disposition

        params["ResponseContentDisposition"] = content_disposition(filename)
    return str(
        client.generate_presigned_url(
            "get_object", Params=params, ExpiresIn=expires_in, HttpMethod="GET"
        )
    )
