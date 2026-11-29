"""Async HTTP client wrapping the YT-Vidclipper Django REST API."""

from typing import Any

import httpx

from yt_vidclipper_mcp.config import (
    TRANSFER_TIMEOUT_SECONDS,
    get_api_base_url,
    get_http_timeout,
)
from yt_vidclipper_mcp.helpers import (
    normalize_timestamp,
    parse_content_disposition_filename,
    resolve_download_path,
)


class YtClipperApiError(Exception):
    """Raised when the YT-Vidclipper API returns an error or cannot be reached."""


class YtClipperClient:
    """Async client for YT-Vidclipper backend endpoints."""

    def __init__(self, baseUrl: str | None = None, httpTimeout: float | None = None) -> None:
        self.baseUrl = (baseUrl or get_api_base_url()).rstrip("/")
        self.httpTimeout = httpTimeout if httpTimeout is not None else get_http_timeout()

    def _extract_error_message(self, response: httpx.Response) -> str:
        """Convert HTTP/DRF error payloads into concise, user-friendly error messages."""
        if response.status_code == 429:
            retryAfter = response.headers.get("Retry-After")
            waitHint = f" Retry after {retryAfter}s." if retryAfter else ""
            return f"Rate limit reached on YT-Vidclipper API.{waitHint}".strip()

        try:
            payload = response.json()
        except ValueError:
            rawText = response.text.strip()
            return rawText or f"HTTP {response.status_code} error from API."

        if isinstance(payload, dict):
            errorPart = payload.get("error")
            detailsPart = payload.get("details") or payload.get("detail")
            if errorPart and detailsPart:
                return f"{errorPart}: {detailsPart}"
            if errorPart:
                return str(errorPart)
            if detailsPart:
                return str(detailsPart)
            return str(payload)

        return str(payload)

    async def _request_json(
        self,
        method: str,
        path: str,
        timeoutSeconds: float | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Execute an HTTP request against the Django API and return parsed JSON."""
        effectiveTimeout = timeoutSeconds if timeoutSeconds is not None else self.httpTimeout

        try:
            async with httpx.AsyncClient(base_url=self.baseUrl, timeout=effectiveTimeout) as httpClient:
                response = await httpClient.request(method, path, **kwargs)
        except httpx.ConnectError as exc:
            raise YtClipperApiError(
                f"Could not connect to YT-Vidclipper API at {self.baseUrl}. "
                "Make sure the backend server is running or set YT_CLIPPER_API_URL."
            ) from exc
        except httpx.TimeoutException as exc:
            raise YtClipperApiError(
                f"Request to {self.baseUrl}{path} timed out after {effectiveTimeout}s."
            ) from exc
        except httpx.HTTPError as exc:
            raise YtClipperApiError(f"HTTP error while calling {path}: {exc}") from exc

        if response.status_code >= 400:
            raise YtClipperApiError(self._extract_error_message(response))

        if not response.content:
            return {"status": "ok"}

        try:
            data = response.json()
        except ValueError as exc:
            raise YtClipperApiError(f"API returned non-JSON response for {path}.") from exc

        return data if isinstance(data, dict) else {"result": data}

    async def create_clip(self, youtubeUrl: str, startTime: str, endTime: str) -> dict[str, Any]:
        """Queue a new YouTube clip request."""
        normalizedStart = normalize_timestamp(startTime)
        normalizedEnd = normalize_timestamp(endTime)
        return await self._request_json(
            "POST",
            "/api/clip-request/",
            json={
                "youtube_url": youtubeUrl.strip(),
                "start_time": normalizedStart,
                "end_time": normalizedEnd,
            },
        )

    async def get_clip_status(self, clipRequestId: str) -> dict[str, Any]:
        """Fetch current status, video metadata, and generated clip IDs for a clip request."""
        return await self._request_json(
            "GET",
            "/api/clip-request/task_status/",
            params={"clip_request_id": clipRequestId.strip()},
        )

    async def cancel_request(self, requestType: str, requestId: str) -> dict[str, Any]:
        """Cancel a pending or processing clip_request or speed_edit job."""
        normalizedType = requestType.strip().lower()
        if normalizedType not in {"clip_request", "speed_edit"}:
            raise ValueError("request_type must be 'clip_request' or 'speed_edit'.")

        return await self._request_json(
            "POST",
            "/api/cancel-request/",
            json={
                "request_type": normalizedType,
                "request_id": requestId.strip(),
            },
        )

    async def download_file(
        self,
        fileId: str,
        fileType: str = "clip",
        outputDir: str | None = None,
        fileName: str | None = None,
    ) -> dict[str, Any]:
        """Stream a completed clip or speed-edited video to disk."""
        normalizedType = fileType.strip().lower()
        if normalizedType not in {"clip", "speed_edit"}:
            raise ValueError("file_type must be 'clip' or 'speed_edit'.")

        effectiveTimeout = max(self.httpTimeout, TRANSFER_TIMEOUT_SECONDS)
        cleanId = fileId.strip()
        fallbackName = f"{normalizedType}_{cleanId}.mp4"

        try:
            async with (
                httpx.AsyncClient(base_url=self.baseUrl, timeout=effectiveTimeout) as httpClient,
                httpClient.stream(
                    "GET",
                    f"/api/download-clip/{cleanId}/",
                    params={"file_type": normalizedType},
                ) as response,
            ):
                if response.status_code >= 400:
                    await response.aread()
                    raise YtClipperApiError(self._extract_error_message(response))

                resolvedName = (
                    fileName.strip()
                    if fileName and fileName.strip()
                    else parse_content_disposition_filename(
                        response.headers.get("Content-Disposition"),
                        fallbackName,
                    )
                )
                targetPath = resolve_download_path(outputDir, resolvedName)

                # Stream in chunks so large video downloads do not spike process memory.
                totalBytes = 0
                with targetPath.open("wb") as outFile:
                    async for chunk in response.aiter_bytes(chunk_size=65536):
                        outFile.write(chunk)
                        totalBytes += len(chunk)
        except httpx.ConnectError as exc:
            raise YtClipperApiError(
                f"Could not connect to YT-Vidclipper API at {self.baseUrl}. "
                "Make sure the backend server is running or set YT_CLIPPER_API_URL."
            ) from exc
        except httpx.TimeoutException as exc:
            raise YtClipperApiError(
                f"Download timed out after {effectiveTimeout}s."
            ) from exc
        except httpx.HTTPError as exc:
            raise YtClipperApiError(f"HTTP error while downloading {cleanId}: {exc}") from exc

        return {
            "file_path": str(targetPath),
            "file_name": targetPath.name,
            "size_mb": round(totalBytes / (1024 * 1024), 2),
        }
