from typing import Any

import pytest

from dash_downloader.providers.s3 import create_presigned_url


class FakeS3Client:
    def __init__(self) -> None:
        self.call: tuple[str, dict[str, Any], int, str] | None = None

    def generate_presigned_url(
        self,
        operation: str,
        *,
        Params: dict[str, str],
        ExpiresIn: int,
        HttpMethod: str,
    ) -> str:
        self.call = (operation, Params, ExpiresIn, HttpMethod)
        return "https://objects.example.test/signed"


def test_s3_helper_uses_injected_client_and_safe_filename() -> None:
    client = FakeS3Client()

    url = create_presigned_url(
        bucket="exports",
        key="monthly.csv",
        expires_in=120,
        client=client,
        filename="../résumé.csv",
    )

    assert url == "https://objects.example.test/signed"
    assert client.call is not None
    operation, params, expires_in, method = client.call
    assert operation == "get_object"
    assert params["Bucket"] == "exports"
    assert params["Key"] == "monthly.csv"
    assert "filename*=UTF-8''r%C3%A9sum%C3%A9.csv" in params["ResponseContentDisposition"]
    assert (expires_in, method) == (120, "GET")


@pytest.mark.parametrize("expires_in", [0, -1, 7 * 24 * 60 * 60 + 1])
def test_s3_helper_rejects_out_of_bounds_expiration(expires_in: int) -> None:
    with pytest.raises(ValueError, match="between 1 second and 7 days"):
        create_presigned_url(
            bucket="exports",
            key="monthly.csv",
            expires_in=expires_in,
            client=FakeS3Client(),
        )
