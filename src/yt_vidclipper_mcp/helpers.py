"""Timestamp normalization and safe local file path helpers."""

import os
import re
from pathlib import Path
from urllib.parse import unquote

from yt_vidclipper_mcp.config import get_download_dir


def normalize_timestamp(rawValue: str) -> str:
    """
    Normalize a timestamp string into HH:MM:SS for Django's TimeField.

    Why: Django's TimeField parses "01:15" as 01 hour 15 minutes rather than
    1 minute 15 seconds. Converting MM:SS and integer seconds explicitly prevents
    silent off-by-60x clipping errors.
    """
    cleaned = str(rawValue).strip()
    if not cleaned:
        raise ValueError("Timestamp cannot be empty.")

    # Plain integer seconds (e.g., "75" -> "00:01:15")
    if re.fullmatch(r"\d+", cleaned):
        totalSeconds = int(cleaned)
        if totalSeconds >= 24 * 3600:
            raise ValueError(f"Timestamp '{rawValue}' exceeds 23:59:59.")
        hours, remainder = divmod(totalSeconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    parts = cleaned.split(":")
    if len(parts) == 2:
        hoursStr, minutesStr, secondsStr = "0", parts[0], parts[1]
    elif len(parts) == 3:
        hoursStr, minutesStr, secondsStr = parts
    else:
        raise ValueError(
            f"Invalid timestamp '{rawValue}'. Use HH:MM:SS, MM:SS, or total seconds."
        )

    if not (hoursStr.isdigit() and minutesStr.isdigit() and secondsStr.isdigit()):
        raise ValueError(
            f"Invalid timestamp '{rawValue}'. Hours, minutes, and seconds must be integers."
        )

    hours = int(hoursStr)
    minutes = int(minutesStr)
    seconds = int(secondsStr)

    if not (0 <= hours < 24 and 0 <= minutes < 60 and 0 <= seconds < 60):
        raise ValueError(
            f"Timestamp '{rawValue}' is out of range (hours 0-23, minutes/seconds 0-59)."
        )

    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def parse_content_disposition_filename(headerValue: str | None, fallbackName: str) -> str:
    """
    Extract a safe local filename from a Content-Disposition header.

    Strips directory components so a crafted header cannot write outside the target folder.
    """
    extractedName = ""
    if headerValue:
        # Check RFC 5987 filename*=UTF-8''... first, then standard filename="..."
        utf8Match = re.search(r"filename\*\s*=\s*UTF-8''([^;]+)", headerValue, re.IGNORECASE)
        if utf8Match:
            extractedName = unquote(utf8Match.group(1).strip().strip('"'))
        else:
            basicMatch = re.search(r'filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;\s]+)', headerValue, re.IGNORECASE)
            if basicMatch:
                extractedName = (basicMatch.group(1) or basicMatch.group(2) or "").strip()

    candidate = extractedName or fallbackName
    # Normalize slashes and keep only the basename to prevent path traversal.
    safeName = os.path.basename(candidate.replace("\\", "/")).strip()
    return safeName or fallbackName


def resolve_download_path(outputDir: str | None, fileName: str) -> Path:
    """Resolve and create the destination directory, returning a safe file path inside it."""
    targetDir = Path(outputDir).expanduser() if outputDir else get_download_dir()
    targetDir.mkdir(parents=True, exist_ok=True)

    safeName = Path(fileName.replace("\\", "/")).name.strip()
    if not safeName:
        raise ValueError("Resolved download filename cannot be empty.")

    return targetDir / safeName
