"""The tools of reelbox for the OrgMe assistant and /mcp (contract rule 17).

GET /tools answers this list. Each tool names one route of
shared/openapi.json. OrgMe calls the route with the arguments of the model:
path arguments in the path, query parameters for GET, the JSON body for POST.
A download and a sync reach a host outside the machine, so they are external:
OrgMe runs them only after the owner confirms, and /mcp of OrgMe does not
offer them. A sync has no address among its arguments, so each source is its
own tool, whose hosts name the site for the dialog of OrgMe.
"""

from __future__ import annotations

from typing import Any

_MEDIA_PATH = {
    "type": "string",
    "minLength": 1,
    "description": "The media file, relative to the downloads folder, as list_media answers it.",
}

_LIMIT = {
    "type": "integer",
    "minimum": 1,
    "maximum": 500,
    "description": "The most new files of this run. Leave out for 50.",
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_media",
        "description": (
            "Lists the newest 2000 downloaded video, audio, and image files, newest first. "
            "The total counts every file. "
            "Each item has its path, its title, its creator, its kind, "
            "and whether it has a transcript."
        ),
        "input": {"type": "object", "properties": {}},
        "method": "GET",
        "path": "/media",
        "kind": "read",
        "external": False,
    },
    {
        "name": "search_media",
        "description": (
            "Finds downloaded files whose title and transcript hold every word of q. "
            "Answers at most 20 hits with title, text, and href."
        ),
        "input": {
            "type": "object",
            "required": ["q"],
            "properties": {
                "q": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The words to find.",
                }
            },
        },
        "method": "GET",
        "path": "/search",
        "kind": "read",
        "external": False,
    },
    {
        "name": "read_transcript",
        "description": "Answers the text of the transcript of one video or audio file.",
        "input": {
            "type": "object",
            "required": ["path"],
            "properties": {"path": _MEDIA_PATH},
        },
        "method": "GET",
        "path": "/transcripts/text",
        "kind": "read",
        "external": False,
    },
    {
        "name": "list_jobs",
        "description": (
            "Lists the download and transcription jobs since the start of reelbox, "
            "newest first, each with its state and progress."
        ),
        "input": {"type": "object", "properties": {}},
        "method": "GET",
        "path": "/jobs",
        "kind": "read",
        "external": False,
    },
    {
        "name": "job_state",
        "description": (
            "Answers the state of one job: queued, running, done, or failed, "
            "with its progress from 0 to 1, its result, and its error."
        ),
        "input": {
            "type": "object",
            "required": ["id"],
            "properties": {
                "id": {
                    "type": "string",
                    "pattern": "^[0-9a-f]{32}$",
                    "description": "The job id that a start answered.",
                }
            },
        },
        "method": "GET",
        "path": "/jobs/{id}",
        "kind": "read",
        "external": False,
    },
    {
        "name": "transcribe",
        "description": (
            "Starts a job that transcribes one downloaded video or audio file "
            "with the local Whisper model. Answers the job id. Downloads no model."
        ),
        "input": {
            "type": "object",
            "required": ["path"],
            "properties": {
                "path": _MEDIA_PATH,
                "model": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The Whisper model. Leave out for the default.",
                },
                "language": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The language code, such as de. Leave out to detect it.",
                },
                "force": {
                    "type": "boolean",
                    "description": "True to write a transcript again that exists.",
                },
            },
        },
        "method": "POST",
        "path": "/jobs/transcribe",
        "kind": "write",
        "external": False,
    },
    {
        "name": "download",
        "description": (
            "Starts a job that downloads the video, audio, or image of a web address "
            "with yt-dlp. The host must be in the list of allowed hosts of reelbox. "
            "Answers the job id."
        ),
        "input": {
            "type": "object",
            "required": ["url"],
            "properties": {
                "url": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The web address, starting with https:// or http://.",
                }
            },
        },
        "method": "POST",
        "path": "/jobs/download",
        "kind": "write",
        "external": True,
    },
    {
        "name": "sync_instagram",
        "description": (
            "Starts a job that downloads the new saved posts of the owner's Instagram "
            "account. Skips each post that is already downloaded. Ask the owner for the "
            "username when you do not know it. Answers the job id."
        ),
        "input": {
            "type": "object",
            "required": ["source", "username"],
            "properties": {
                "source": {"type": "string", "enum": ["instagram"]},
                "username": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The Instagram username of the owner.",
                },
                "collection": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The name of one saved collection. Leave out for all saved posts.",
                },
                "include": {
                    "type": "string",
                    "enum": ["reels", "videos", "all"],
                    "description": "Which posts to download. Leave out for videos and photos.",
                },
                "limit": _LIMIT,
            },
        },
        "method": "POST",
        "path": "/jobs/sync",
        "kind": "write",
        "external": True,
        "hosts": ["instagram.com"],
    },
    {
        "name": "sync_youtube",
        "description": (
            "Starts a job that downloads the new videos of a YouTube playlist of the "
            "owner, such as Watch Later. Skips each video that is already downloaded. "
            "Answers the job id."
        ),
        "input": {
            "type": "object",
            "required": ["source"],
            "properties": {
                "source": {"type": "string", "enum": ["youtube"]},
                "playlist": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "watch-later, liked, or the web address of a playlist. "
                        "Leave out for watch-later."
                    ),
                },
                "limit": _LIMIT,
            },
        },
        "method": "POST",
        "path": "/jobs/sync",
        "kind": "write",
        "external": True,
        "hosts": ["youtube.com"],
    },
]


def tool_list() -> dict[str, Any]:
    """The body of GET /tools (contract rule 17)."""
    return {"tools": TOOLS}
