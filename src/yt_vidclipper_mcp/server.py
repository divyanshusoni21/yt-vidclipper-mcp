"""MCP server exposing YT-Vidclipper tools and limits."""

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from yt_vidclipper_mcp.client import YtClipperApiError, YtClipperClient
from yt_vidclipper_mcp.config import (
    DEFAULT_POLL_INTERVAL_SECONDS,
    DEFAULT_WAIT_TIMEOUT_SECONDS,
    MAX_CLIP_DURATION_SEC,
    MIN_CLIP_DURATION_SEC,
    get_download_dir,
)
from yt_vidclipper_mcp.instructions import INSTRUNCTIONS


mcp = MCPServer("yt-vidclipper", instructions=INSTRUNCTIONS)

TERMINAL_STATUSES = {"completed", "failed", "cancelled"}


async def _poll_until_terminal(
    fetchStatusFn: Callable[[], Awaitable[dict[str, Any]]],
    pollIntervalSeconds: float = DEFAULT_POLL_INTERVAL_SECONDS,
    waitTimeoutSeconds: float = DEFAULT_WAIT_TIMEOUT_SECONDS,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """
    Poll a status endpoint until the job reaches a terminal state or timeout expires.

    Returns the latest status payload; if the timeout is reached, includes `wait_timed_out: True`
    so the caller keeps the request ID and can continue polling or cancel.
    """
    deadline = time.monotonic() + max(1.0, float(waitTimeoutSeconds))
    latestData: dict[str, Any] = {}
    pollCount = 0

    while True:
        pollCount += 1
        latestData = await fetchStatusFn()
        currentStatus = str(latestData.get("status", "")).lower()
        if currentStatus in TERMINAL_STATUSES:
            if ctx is not None:
                await ctx.report_progress(pollCount, message=f"Job {currentStatus}")
            return latestData

        if ctx is not None:
            await ctx.report_progress(
                pollCount,
                message=f"Job status: {currentStatus or 'pending'}",
            )

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            timedOutPayload = dict(latestData)
            timedOutPayload["wait_timed_out"] = True
            timedOutPayload["note"] = (
                "Timed out waiting for job completion. "
                "Use the status tool with this request ID to check again or cancel_request to stop it."
            )
            return timedOutPayload

        await asyncio.sleep(min(pollIntervalSeconds, remaining))


@mcp.tool()
async def create_clip(
    youtube_url: str,
    start_time: str,
    end_time: str,
    wait: bool = True,
    wait_timeout_seconds: int = int(DEFAULT_WAIT_TIMEOUT_SECONDS),
    ctx: Context | None = None,
) -> dict[str, Any]:
    """
    Create a YouTube clip request for a given URL and time range (5s to 5m).
    Timestamps accept HH:MM:SS, MM:SS, or total seconds. `wait=True` starts polling until completion, 
    pass false to return immediately with the request ID for later polling.
    """
    client = YtClipperClient()
    try:
        created = await client.create_clip(youtube_url, start_time, end_time)
        if not wait:
            return created

        clipRequestId = str(created.get("id", ""))
        if not clipRequestId:
            return created

        return await _poll_until_terminal(
            lambda: client.get_clip_status(clipRequestId),
            waitTimeoutSeconds=float(wait_timeout_seconds),
            ctx=ctx,
        )
    except (YtClipperApiError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool()
async def get_clip_status(clip_request_id: str) -> dict[str, Any]:
    """Get the current processing status, video metadata, and 720p/480p clip IDs for a clip request."""
    client = YtClipperClient()
    try:
        return await client.get_clip_status(clip_request_id)
    except (YtClipperApiError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool()
async def download_clip(
    clip_id: str,
    output_dir: str | None = None,
    filename: str | None = None,
) -> dict[str, Any]:
    """
    Download a completed clip MP4 to the local machine.
    Pass a clip ID returned by get_clip_status.
    """
    client = YtClipperClient()
    try:
        return await client.download_file(
            fileId=clip_id,
            fileType="clip",
            outputDir=output_dir,
            fileName=filename,
        )
    except (YtClipperApiError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool()
async def cancel_request(request_id: str) -> dict[str, Any]:
    """Cancel a pending or processing clip job by its request ID."""
    client = YtClipperClient()
    try:
        return await client.cancel_request("clip_request", request_id)
    except (YtClipperApiError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.resource("yt-vidclipper://limits")
def get_app_limits() -> str:
    """Return active backend URL, download directory, and clip validation/rate limits."""
    limits = {
        "default_download_dir": str(get_download_dir()),
        "min_clip_duration_seconds": MIN_CLIP_DURATION_SEC,
        "max_clip_duration_seconds": MAX_CLIP_DURATION_SEC,
        "rate_limits": {
            "clip_requests": "2/min burst, 10/hour",
        },
    }
    return json.dumps(limits, indent=2)


def main() -> None:
    """Entry point for running the MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
