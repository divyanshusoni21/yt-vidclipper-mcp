"""Configuration and backend limit constants for yt-vidclipper-mcp."""

import os
from pathlib import Path

DEFAULT_API_URL = "https://35.207.229.193.nip.io"
DEFAULT_DOWNLOAD_DIR = Path.home() / "Downloads" / "yt-vidclipper"

DEFAULT_HTTP_TIMEOUT_SECONDS = 30.0
# Uploads and MP4 downloads can take longer than regular JSON API calls.
TRANSFER_TIMEOUT_SECONDS = 60.0

DEFAULT_POLL_INTERVAL_SECONDS = 3.0

DEFAULT_WAIT_TIMEOUT_SECONDS = 30.0

MIN_CLIP_DURATION_SEC = 5
MAX_CLIP_DURATION_SEC = 300

def get_api_base_url() -> str:
    """Return the configured YT-Vidclipper backend base URL without a trailing slash."""
    rawUrl = os.environ.get("YT_CLIPPER_API_URL", "").strip()
    baseUrl = rawUrl if rawUrl else DEFAULT_API_URL
    return baseUrl.rstrip("/")


def get_download_dir() -> Path:
    """Return the local directory where downloaded clips and speed-edited videos are saved."""
    rawDir = os.environ.get("YT_CLIPPER_DOWNLOAD_DIR", "").strip()
    if rawDir:
        return Path(rawDir).expanduser()
    return DEFAULT_DOWNLOAD_DIR


def get_http_timeout() -> float:
    """Return the HTTP request timeout in seconds, falling back safely on invalid env values."""
    rawTimeout = os.environ.get("YT_CLIPPER_HTTP_TIMEOUT", "").strip()
    if not rawTimeout:
        return DEFAULT_HTTP_TIMEOUT_SECONDS
    try:
        parsedTimeout = float(rawTimeout)
        return parsedTimeout if parsedTimeout > 0 else DEFAULT_HTTP_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_HTTP_TIMEOUT_SECONDS
