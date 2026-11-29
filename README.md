# YT-Vidclipper MCP Server

A lightweight local [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server for **YT-Vidclipper**, allowing AI assistants (Claude Desktop, Cursor, Antigravity, etc.) to extract YouTube clips, monitor background jobs, cancel active tasks and download `.mp4` files straight to your machine.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (for `uvx`) or Python 3.11+

## Quickstart (GitHub via `uvx`)

Add this to your MCP client configuration (Claude Desktop, Cursor, or Antigravity):

```json
{
  "mcpServers": {
    "yt-vidclipper": {
      "command": "uvx",
      "args": [
        "--refresh-package",
        "yt-vidclipper-mcp",
        "--from",
        "git+https://github.com/divyanshusoni21/yt-vidclipper-mcp",
        "yt-vidclipper-mcp"
      ]
    }
  }
}
```

## Available Tools & Resources

| Tool | Description |
| :--- | :--- |
| `create_clip` | Start clipping a YouTube URL between `start_time` and `end_time` (`HH:MM:SS`, `MM:SS`, or seconds). Supports `wait=True` to poll until done. |
| `get_clip_status` | Check status (`pending`, `processing`, `completed`, `failed`, `cancelled`) and retrieve 720p/480p clip IDs. |
| `download_clip` | Download a completed clip MP4 to disk. |
| `cancel_request` | Cancel a `pending` or `processing` clip job. |

- **Resource `yt-vidclipper://limits`**: Exposes clip duration limits, and rate limits.

## Example Prompts

- *"Clip `01:15` to `01:45` from `https://www.youtube.com/watch?v=...`, wait for it to finish, and download the 720p file."*
- *"Check the status of clip request `<clip_request_id>`."*
- *"Cancel clip request `<clip_request_id>`."*

## How it works under the hood
Once user asks AI assistants to create and download a clip, the `create_clip` tool is called, this tool creates a clip request via `/clip-request/` endpoint. Once we get the clip request id in api response, we start a 3 seconds polling to `/task_status/` api, when we get a `completed` status, llm then calls `download_clip` tool, which downloads the clipped video to user's workspace directory.


## Polling Machenism
The `create_clip` tool starts a 3 seconds polling to `/task_status/` api to get status of clip task, once we get `clip request id`. The reason we have done this, each tool call adds 1 extra LLM round-trip :
```text
User prompt ─▶ LLM (requests tool) ─▶ assistent runs tool ─▶ LLM (reads result & replies)
```
so `N` external get_clip_status calls cost `N` extra LLM round-trips compared to polling inside `create_clip`.

## Why `get_clip_status` and `cancel_request` exists 
While most of work is done with `download_clip` and `create_clip` tools, these tools are used when the polling timesout, so the llm can mannually get the status of clip request or cancel the task (if user prompts).

## Progress Reporting
`create_clip` uses `ctx.report_progress(...)` on each poll so MCP clients that support progress notifications can show live status updates to the user.