from dash_downloader.config import DownloaderConfig
from dash_downloader.descriptors import DownloadManager, signed_url_download
from dash_downloader.ui import Downloader

_js_dist = [
    {
        "relative_package_path": "dash_downloader.min.js",
        "namespace": "dash_downloader",
    }
]
_css_dist: list[dict[str, object]] = []

__all__ = [
    "DownloadManager",
    "Downloader",
    "DownloaderConfig",
    "signed_url_download",
]

__version__ = "0.1.0"
