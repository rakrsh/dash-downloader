import pytest

from dash_downloader import DownloaderConfig


def test_config_from_env_uses_the_named_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_DOWNLOADER_SECRET", "test-secret-key-that-is-at-least-32-bytes")

    config = DownloaderConfig.from_env("TEST_DOWNLOADER_SECRET", chunk_size=128)

    assert config.secret_key == "test-secret-key-that-is-at-least-32-bytes"
    assert config.chunk_size == 128


def test_config_from_env_requires_a_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TEST_DOWNLOADER_SECRET", raising=False)

    with pytest.raises(RuntimeError, match="TEST_DOWNLOADER_SECRET"):
        DownloaderConfig.from_env("TEST_DOWNLOADER_SECRET")


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"secret_key": "short"}, "32 bytes"),
        ({"ticket_ttl_seconds": 0}, "ticket_ttl_seconds"),
        ({"chunk_size": 0}, "chunk_size"),
        ({"url_prefix": "downloads"}, "url_prefix"),
        ({"url_prefix": "/downloads/"}, "url_prefix"),
    ],
)
def test_config_rejects_invalid_values(kwargs: dict[str, object], message: str) -> None:
    options: dict[str, object] = {"secret_key": "test-secret-key-that-is-at-least-32-bytes"}
    options.update(kwargs)

    with pytest.raises(ValueError, match=message):
        DownloaderConfig(**options)  # type: ignore[arg-type]
