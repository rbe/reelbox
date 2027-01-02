"""HTTP API of reelbox.

The command routes run ./reelbox (ADR-0004). In the image that script runs the
command in the same container, without Podman (ADR-2026-12-23-8ka).
The OrgMe routes, GET /health,
the jobs, the allowed hosts, the media, and the search, follow contract
version 4 of rbe/orgme-contract (ADR-2026-12-14-vyu). With ORGME_TOKEN_FILE
every route needs the bearer token. With ORGME_LOGIN_CLIENT_DIR a browser that is
signed in may call the routes too. Cookie files stay on the machine.
"""

from __future__ import annotations

import argparse
import errno
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from collections.abc import Callable
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from server import allowed_hosts, job_commands, library, saved_posts, tools
from server.cookie_jar import JarRefused, check_login
from server.jobs import (
    TIMEOUT_EXIT_CODE,
    Job,
    JobQueue,
    scratch_folder,
    stop_group,
)
from server.login_gate import LoginGate, PageAnswer, Refused, Visit
from server.login_service import login_service_from
from server.media_catalog import MAX_MEDIA_PAGE, MediaCatalog
from server.media_range import ByteRange, RangeNotSatisfiable, requested_range
from server.subsystem import (
    HOST_PORT,
    REPO_ROOT,
    SUBSYSTEM_HOST,
    SUBSYSTEM_PORT,
    Folders,
    bearer_accepted,
    folders_from,
    health_body,
    token_from,
)
from server.sync_job import SyncJob
from server.tls import (
    CertificateNotReady,
    certificate_files,
    default_tls_dir,
    server_context,
)
from shared.validate_openapi import (
    load_spec,
    validate_instance,
    validate_request,
    validate_response,
)

MAX_BODY = 1_048_576
#: The most bytes of an unread body that are read and dropped before the close,
#: and the most seconds that one of these reads waits.
MAX_DISCARD = 2 * MAX_BODY
DISCARD_TIMEOUT_SECONDS = 2
#: Fields of a request that become arguments of a program.
ARGUMENT_FIELDS = ("url", "model", "language")
#: GET /media/file answers the bytes of a file, not JSON.
MEDIA_FILE_PATH = "/media/file"
#: The bytes that one write to the socket sends.
FILE_CHUNK = 1_048_576

# Path to the ./reelbox command name. These are the commands the CLI already has.
PATH_COMMAND = {
    "/doctor": "doctor",
    "/download": "download",
    "/instagram/saved": "instagram-saved",
    "/instagram/account": "instagram-account",
    "/instagram/collections": "instagram-collections",
    "/youtube/saved": "youtube-saved",
    "/youtube/account": "youtube-account",
    "/run": "run",
    "/transcribe": "transcribe",
    "/instagram/cookies": "instagram-check-cookies",
}

_SPEC = None


def cached_spec() -> dict[str, Any]:
    global _SPEC
    if _SPEC is None:
        _SPEC = load_spec()
    return _SPEC


def _optional_flag(body: dict[str, Any], key: str, flag: str) -> list[str]:
    return [flag, body[key]] if key in body else []


def _saved_arguments(body: dict[str, Any], extra: list[str]) -> list[str]:
    return [
        body["target"],
        *([body["collection"]] if "collection" in body else []),
        *extra,
    ]


def _youtube_saved_arguments(body: dict[str, Any], extra: list[str]) -> list[str]:
    return [*([body["playlist"]] if "playlist" in body else []), *extra]


def _transcribe_arguments(body: dict[str, Any], extra: list[str]) -> list[str]:
    return [
        *_optional_flag(body, "model", "--model"),
        *_optional_flag(body, "language", "--language"),
        *(["--force"] if body.get("force") is True else []),
        *(["--no-download"] if body.get("no_download") is True else []),
        *list(body.get("paths") or []),
    ]


# Path to the arguments that follow the command name.
PATH_ARGUMENTS = {
    "/doctor": lambda body, extra: [],
    "/download": lambda body, extra: [*extra, body["url"]],
    "/instagram/saved": _saved_arguments,
    "/instagram/account": lambda body, extra: [body["username"], *extra],
    "/instagram/collections": lambda body, extra: [body["username"]],
    "/youtube/saved": _youtube_saved_arguments,
    "/youtube/account": lambda body, extra: [body["channel"], *extra],
    "/run": lambda body, extra: list(body.get("args") or []),
    "/transcribe": _transcribe_arguments,
    "/instagram/cookies": lambda body, extra: [],
}

# Paths whose body may name the INCLUDE mode.
INCLUDE_PATHS = ("/instagram/saved", "/instagram/account")


def build_invocation(
    path: str, body: dict[str, Any] | None
) -> tuple[list[str], dict[str, str], str]:
    """Return argv for ./reelbox, environment overrides, and the command name."""
    body = body or {}
    if path not in PATH_COMMAND:
        raise KeyError(path)
    command = PATH_COMMAND[path]
    extra = list(body.get("extra") or [])
    argv = ["--dry-run"] if body.get("dry_run") is True else []
    argv += [command, *PATH_ARGUMENTS[path](body, extra)]
    env = {}
    if path in INCLUDE_PATHS and "include" in body:
        env["INCLUDE"] = body["include"]
    return argv, env, command


# Each stream of a command keeps its last bytes. The API holds no more.
MAX_STREAM_BYTES = 256 * 1024
TRUNCATED_NOTICE = f"[reelbox-http kept only the last {MAX_STREAM_BYTES // 1024} KB]\n"


def read_stream_tail(stream: Any) -> str:
    size = stream.seek(0, os.SEEK_END)
    start = max(0, size - MAX_STREAM_BYTES)
    stream.seek(start)
    text = stream.read().decode("utf-8", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return TRUNCATED_NOTICE + text if start else text


# One command runs at a time. A second request waits for the lock.
RUN_LOCK = threading.Lock()

# REELBOX_HTTP_TIMEOUT is the most seconds that one command may run. 0 sets no limit.
DEFAULT_TIMEOUT_SECONDS = 3600


def timeout_seconds() -> float | None:
    """Return the time limit of one command from REELBOX_HTTP_TIMEOUT, or None for no limit."""
    raw = os.environ.get("REELBOX_HTTP_TIMEOUT", str(DEFAULT_TIMEOUT_SECONDS))
    try:
        seconds = float(raw)
    except ValueError:
        seconds = -1.0
    if not seconds >= 0:
        raise ValueError(
            f"REELBOX_HTTP_TIMEOUT must be a number of seconds, 0 or more, not {raw!r}."
        )
    return seconds or None


def timeout_notice(seconds: float) -> str:
    return f"[reelbox-http: the run passed the time limit of {seconds:g} seconds and was stopped]\n"


def run_command(argv: list[str], env_overrides: dict[str, str]) -> tuple[str, str, int]:
    run_env = os.environ.copy()
    run_env.update(env_overrides)
    limit = timeout_seconds()
    with (
        RUN_LOCK,
        scratch_folder(run_env),
        tempfile.TemporaryFile() as out,
        tempfile.TemporaryFile() as err,
    ):
        proc = subprocess.Popen(
            [str(REPO_ROOT / "reelbox"), *argv],
            cwd=str(REPO_ROOT),
            env=run_env,
            stdout=out,
            stderr=err,
            start_new_session=True,
        )
        timed_out = False
        try:
            proc.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            timed_out = True
            stop_group(proc)
            proc.wait()
        except BaseException:
            stop_group(proc)
            proc.wait()
            raise
        stdout = read_stream_tail(out)
        stderr = read_stream_tail(err)
    if timed_out:
        return stdout, stderr + timeout_notice(limit), TIMEOUT_EXIT_CODE
    code = proc.returncode
    if code < 0:
        code = 1
    return stdout, stderr, code


def is_json_content_type(value: str | None) -> bool:
    if not value:
        return False
    media = value.split(";", 1)[0].strip().lower()
    return media == "application/json"


class ApiError(Exception):
    """An answer with an error body: status, code, and a text for a person."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers or {}


def refuse_unprintable(body: dict[str, Any]) -> None:
    """400 when a field that becomes a program argument holds a control character."""
    for name in ARGUMENT_FIELDS:
        value = body.get(name, "")
        # White space around an address is dropped before its use.
        if saved_posts.UNPRINTABLE.search(value.strip() if name == "url" else value):
            raise ApiError(
                400, "bad_request", f"{name} must not hold a control character."
            )


class Service:
    """What the handler needs: the folders, the token, the sign-in, and the jobs."""

    def __init__(
        self, folders: Folders, token: str, login: LoginGate | None = None
    ) -> None:
        self.folders = folders
        self.token = token
        self.login = login
        self.media = MediaCatalog(folders.downloads, folders.media_index)
        self.jobs = JobQueue(timeout=timeout_seconds, finished=self.media.look_again)


def print_line(text: str) -> None:
    print(f"reelbox-http: {text}", flush=True)


def login_gate_from(env: dict[str, str], folders: Folders) -> LoginGate | None:
    """In pod mode only OrgMe asks, with the token, so no browser signs in."""
    service = None if folders.pod_mode else login_service_from(env)
    return LoginGate(service, print_line) if service else None


def service_from(env: dict[str, str]) -> Service:
    folders = folders_from(env)
    return Service(folders, token_from(env), login_gate_from(env, folders))


def query_values(query: str, name: str) -> list[str]:
    """Each value of the query parameter name, an empty value too."""
    return urllib.parse.parse_qs(query, keep_blank_values=True).get(name, [])


def query_value(query: str, name: str) -> str:
    values = query_values(query, name)
    return values[0] if values else ""


# GET routes of the OrgMe contract. Each takes the service and the query.
def get_health(service: Service, query: str) -> dict[str, Any]:
    return health_body()


def get_jobs(service: Service, query: str) -> dict[str, Any]:
    return {"jobs": service.jobs.bodies()}


def query_number(query: str, name: str, default: int, least: int, most: int) -> int:
    """The whole number of the query parameter name, default when it is missing, or 400."""
    given = query_values(query, name)
    if not given:
        return default
    text = given[0]
    if NUMBER.fullmatch(text) and least <= int(text) <= most:
        return int(text)
    raise ApiError(
        400, "bad_request", f"Give {name} as a whole number from {least} to {most}."
    )


def query_kinds(query: str) -> frozenset[str]:
    """The kinds of each query parameter kind, every kind when it is missing, or 400."""
    kinds = frozenset(query_values(query, "kind") or library.EVERY_KIND)
    if not kinds <= library.EVERY_KIND:
        raise ApiError(400, "bad_request", "Give kind as video, audio, or image.")
    return kinds


def query_name(query: str) -> str:
    """The words of the query parameter q, "" when it is missing, or 400."""
    given = query_values(query, "q")
    if not given:
        return ""
    if not given[0].strip() or len(given[0]) > MAX_NAME_CHARS:
        raise ApiError(
            400, "bad_request", f"Give q as 1 to {MAX_NAME_CHARS} characters."
        )
    return given[0]


def get_media(service: Service, query: str) -> dict[str, Any]:
    paths = query_values(query, "path")
    if paths:
        return service.media.named(paths[0])
    return service.media.page(
        kinds=query_kinds(query),
        name=query_name(query),
        offset=query_number(query, "offset", 0, 0, MAX_OFFSET),
        limit=query_number(query, "limit", MAX_MEDIA_PAGE, 1, MAX_MEDIA_PAGE),
    )


def get_transcript(service: Service, query: str) -> dict[str, Any]:
    path = query_value(query, "path")
    try:
        transcript = library.transcript_text(service.folders.downloads, path)
    except FileNotFoundError as exc:
        raise ApiError(404, "not_found", "This file has no transcript.") from exc
    listed = service.media.named(path)["items"]
    return transcript | ({"title": listed[0]["title"]} if listed else {})


def get_export(service: Service, query: str) -> dict[str, Any]:
    path = query_value(query, "path")
    try:
        return library.export_record(service.folders.downloads, path)
    except FileNotFoundError as exc:
        raise ApiError(404, "not_found", "No such file.") from exc


def get_search(service: Service, query: str) -> dict[str, Any]:
    text = query_value(query, "q")
    if not text.strip():
        raise ApiError(400, "bad_request", "Give the words to search in q.")
    return {"hits": library.search(service.folders.downloads, text)}


def query_day(query: str, name: str) -> date:
    """The date YYYY-MM-DD of the query parameter name, or 400."""
    text = query_value(query, name)
    try:
        if not DAY.fullmatch(text):
            raise ValueError(text)
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ApiError(
            400, "bad_request", f"Give {name} as a date YYYY-MM-DD."
        ) from exc


def get_timeline(service: Service, query: str) -> dict[str, Any]:
    first, last = query_day(query, "from"), query_day(query, "to")
    if first > last:
        raise ApiError(400, "bad_request", "from must not be after to.")
    return {"items": library.timeline(service.folders.downloads, first, last)}


HOST_LIST_UNREADABLE = (
    "The list of allowed hosts cannot be read. "
    "Delete the file allowed-hosts.json and add the hosts again."
)


def saved_hosts(service: Service) -> list[str]:
    """The list of allowed hosts, or 500 when its file is damaged."""
    try:
        return allowed_hosts.read_hosts(service.folders.allowed_hosts)
    except allowed_hosts.HostListInvalid as exc:
        raise ApiError(500, "internal", HOST_LIST_UNREADABLE) from exc


def get_allowed_hosts(service: Service, query: str) -> dict[str, Any]:
    return {"hosts": saved_hosts(service)}


def get_models(service: Service, query: str) -> dict[str, Any]:
    return {
        "models": library.model_list(service.folders.models),
        "host": "huggingface.co",
    }


def get_tools(service: Service, query: str) -> dict[str, Any]:
    return tools.tool_list()


GET_ROUTES = {
    "/health": get_health,
    "/tools": get_tools,
    "/jobs": get_jobs,
    "/media": get_media,
    "/transcripts/text": get_transcript,
    "/search": get_search,
    "/export": get_export,
    "/timeline": get_timeline,
    "/settings/allowed-hosts": get_allowed_hosts,
    "/models": get_models,
}
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
#: A whole number of a query, with a bound on its length.
NUMBER = re.compile(r"[0-9]{1,9}")
MAX_OFFSET = 999_999_999
#: The most characters of q of GET /media.
MAX_NAME_CHARS = 200
JOB_PATH = re.compile(r"^/jobs/([0-9a-f]{32})$")


# POST routes that start a job. Each answers the job.
def require_allowed_host(service: Service, url: str) -> None:
    """400 when url is no web address, 403 when the owner did not allow its host."""
    host = allowed_hosts.url_host(url)
    if host is None:
        raise ApiError(
            400, "bad_request", "The address must start with http:// or https://."
        )
    if not allowed_hosts.host_allowed(host, saved_hosts(service)):
        raise ApiError(
            403,
            "host_not_allowed",
            f"The host {host} is not in the list of allowed hosts. Add it in the settings first.",
        )


def start_download(service: Service, body: dict[str, Any]) -> Job:
    url = body["url"].strip()
    require_allowed_host(service, url)
    if service.folders.pod_mode:
        command = job_commands.pod_download(service.folders, url)
    else:
        command = job_commands.host_download(service.folders, url)
    return Job(kind="download", title=url, command=command)


def start_sync(service: Service, body: dict[str, Any]) -> Job:
    try:
        saved = saved_posts.saved_list(body)
    except saved_posts.SyncRefused as exc:
        raise ApiError(400, "bad_request", str(exc)) from exc
    require_allowed_host(service, saved.url)
    if service.folders.pod_mode:
        require_login(service, saved)
        command = saved_posts.pod_sync(service.folders, saved)
    else:
        command = saved_posts.host_sync(service.folders, saved)
    return SyncJob(kind="sync", title=saved.title, command=command, limit=saved.limit)


def require_login(service: Service, saved: saved_posts.SavedList) -> None:
    """409 when the list needs a login and the jar holds none."""
    if not saved.needs_login:
        return
    try:
        check_login(service.folders.jar(saved.provider), saved.provider)
    except JarRefused as exc:
        raise ApiError(409, "login_missing", str(exc)) from exc


def start_transcribe(service: Service, body: dict[str, Any]) -> Job:
    downloads = service.folders.downloads
    media = library.relative_media(downloads, body["path"])
    if not media.is_file() or not library.transcriber().is_media(media):
        raise ApiError(404, "not_found", "No video or audio file has this path.")
    model, language = body.get("model"), body.get("language")
    force = body.get("force") is True
    relative = library.shown(downloads, media)
    if service.folders.pod_mode:
        command = job_commands.pod_transcribe(
            service.folders, media, model, language, force
        )
    else:
        command = job_commands.host_transcribe(relative, model, language, force)
    return Job(kind="transcribe", title=relative, command=command)


def start_model(service: Service, body: dict[str, Any]) -> Job:
    model = body["model"]
    if service.folders.pod_mode:
        command = job_commands.pod_model(service.folders, model)
    else:
        command = job_commands.host_model(model)
    return Job(kind="model", title=model, command=command)


JOB_ROUTES = {
    "/jobs/download": start_download,
    "/jobs/sync": start_sync,
    "/jobs/transcribe": start_transcribe,
    "/jobs/model": start_model,
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    @property
    def service(self) -> Service:
        return self.server.service

    def handle_one_request(self) -> None:
        self.headers = None
        self.body_read = False
        self.response_started = False
        super().handle_one_request()
        if self.body_left():
            self.discard_body()

    def body_left(self) -> bool:
        """True while the connection still holds bytes of the body of this request."""
        if self.headers is None:
            return False
        if self.headers.defects or "Transfer-Encoding" in self.headers:
            return True
        lengths = set(self.headers.get_all("Content-Length", []))
        if not lengths or lengths == {"0"}:
            return False
        return len(lengths) > 1 or not self.body_read

    def send_response(self, code: int, message: str | None = None) -> None:
        """An answer before the whole body was read ends the connection.

        The bytes that are left would be read as the next request.
        """
        super().send_response(code, message)
        self.response_started = True
        if self.body_left():
            self.send_header("Connection", "close")

    def discard_body(self) -> None:
        """Read and drop the body before the close.

        A close with unread bytes resets the connection, and the client can
        lose the answer.
        """
        try:
            left = min(int(self.headers.get("Content-Length", "0")), MAX_DISCARD)
            self.connection.settimeout(DISCARD_TIMEOUT_SECONDS)
            while left > 0:
                chunk = self.rfile.read1(min(left, FILE_CHUNK))
                if not chunk:
                    return
                left -= len(chunk)
        except (OSError, ValueError):
            # The answer is sent and the connection closes next in any case.
            return

    def do_GET(self) -> None:
        if self.split_path()[0] == MEDIA_FILE_PATH:
            self.answer_file()
            return
        self.answer(self.handle_get)

    def do_POST(self) -> None:
        self.answer(self.handle_post)

    def do_PUT(self) -> None:
        self.answer(self.handle_put)

    def do_PATCH(self) -> None:
        self.answer(self.method_not_allowed)

    do_DELETE = do_PATCH
    do_HEAD = do_PATCH

    def answer(self, handle: Any) -> None:
        """Run handle, and send its status and its JSON body."""
        self.respond(lambda: self.send_json(*handle()))

    def answer_file(self) -> None:
        """Send the asked bytes of one file."""
        self.respond(lambda: self.send_file(*self.requested_file()))

    def respond(self, send: Callable[[], None]) -> None:
        """Check who asks, then send the answer, or the error body of a failure."""
        try:
            page = self.check_caller()
            if page is None:
                send()
            else:
                self.send_page(page)
        except ApiError as exc:
            self.fail(exc.status, exc.code, exc.message, exc.headers)
        except Refused as exc:
            self.fail(exc.status, exc.code, exc.message)
        except library.PathRefused as exc:
            self.fail(400, "bad_request", str(exc))
        except (ConnectionError, ssl.SSLError):
            # The client is gone. TlsServer.handle_error prints one line.
            raise
        except Exception as exc:
            self.fail_unexpected(exc)

    def fail_unexpected(self, exc: Exception) -> None:
        """Answer 500, or only close when an answer has already started.

        A path that is too long for the file system names no file: 404. The log
        line names only the type, because the text of exc can hold private data.
        """
        too_long = isinstance(exc, OSError) and exc.errno == errno.ENAMETOOLONG
        if not too_long:
            print(
                f"reelbox-http: an unexpected {type(exc).__name__} ended a request",
                flush=True,
            )
        if self.response_started:
            self.close_connection = True
        elif too_long:
            self.fail(404, "not_found", "No such file.")
        else:
            self.fail(500, "internal", "The server could not answer this request.")

    def requested_file(self) -> tuple[Path, ByteRange]:
        """The file of ?path= and the part that the Range header asks for."""
        path, query = self.split_path()
        self.operation(path, "get")
        try:
            media = library.downloaded_file(
                self.service.folders.downloads, query_value(query, "path")
            )
            size = media.stat().st_size
        except FileNotFoundError as exc:
            raise ApiError(404, "not_found", "No such file.") from exc
        try:
            return media, requested_range(self.headers.get("Range"), size)
        except RangeNotSatisfiable as exc:
            raise ApiError(
                416,
                "range_not_satisfiable",
                "The range lies outside the file.",
                {"Content-Range": f"bytes */{size}"},
            ) from exc

    def send_file(self, path: Path, part: ByteRange) -> None:
        self.send_response(206 if part.partial else 200)
        self.send_header("Content-Type", library.content_type(path))
        self.send_header("Content-Length", str(part.length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, no-cache")
        if part.partial:
            self.send_header("Content-Range", part.content_range())
        self.end_headers()
        self.copy_part(path, part)

    def copy_part(self, path: Path, part: ByteRange) -> None:
        """Write the bytes of part to the socket. A player that stops reading ends it."""
        left = part.length
        with path.open("rb") as source:
            source.seek(part.first)
            while left > 0:
                chunk = source.read(min(FILE_CHUNK, left))
                if not chunk:
                    # The file shrank. Only the close tells the client.
                    self.close_connection = True
                    return
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
                    self.close_connection = True
                    return
                left -= len(chunk)

    def check_caller(self) -> PageAnswer | None:
        """None when the request may pass. A browser can get a page of the sign-in."""
        token = self.service.token
        if token and bearer_accepted(self.headers.get("Authorization"), token):
            return None
        if self.service.login is not None:
            path, query = self.split_path()
            return self.service.login.answer(
                Visit(self.command, path, query, self.headers)
            )
        if token:
            raise ApiError(401, "unauthorized", "This request needs the bearer token.")
        return None

    def send_page(self, page: PageAnswer) -> None:
        raw = page.html.encode("utf-8")
        self.send_response(page.status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        for name, value in page.headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(raw)

    def split_path(self) -> tuple[str, str]:
        parsed = urllib.parse.urlsplit(self.path)
        return parsed.path, parsed.query

    def operation(self, path: str, method: str) -> dict[str, Any]:
        """The operation of the contract, or 404 and 405 as the contract says."""
        paths = cached_spec()["paths"]
        if "{" in path:
            raise ApiError(404, "not_found", "No such API path.")
        if JOB_PATH.match(path):
            path = "/jobs/{id}"
        if path not in paths:
            raise ApiError(404, "not_found", "No such API path.")
        if method not in paths[path]:
            raise ApiError(
                405, "method_not_allowed", "This path does not take this method."
            )
        if path in PATH_COMMAND and self.service.folders.pod_mode:
            raise ApiError(
                404, "not_found", "Pod mode does not serve the command routes."
            )
        return paths[path][method]

    def method_not_allowed(self) -> tuple[int, dict[str, Any]]:
        path, _query = self.split_path()
        self.operation(path, "patch")
        raise ApiError(
            405, "method_not_allowed", "This path does not take this method."
        )

    def handle_get(self) -> tuple[int, dict[str, Any]]:
        path, query = self.split_path()
        self.operation(path, "get")
        match = JOB_PATH.match(path)
        if match:
            job = self.service.jobs.get(match.group(1))
            if job is None:
                raise ApiError(404, "not_found", "No job has this id.")
            return 200, job.body()
        return 200, GET_ROUTES[path](self.service, query)

    def handle_put(self) -> tuple[int, dict[str, Any]]:
        path, query = self.split_path()
        if query:
            raise ApiError(
                400, "bad_request", "This API does not use query strings here."
            )
        self.operation(path, "put")
        body = self.valid_body(path, "put")
        try:
            hosts = allowed_hosts.write_hosts(
                self.service.folders.allowed_hosts, body["hosts"]
            )
        except allowed_hosts.HostListInvalid as exc:
            raise ApiError(400, "validation", str(exc)) from exc
        return 200, {"hosts": hosts}

    def handle_post(self) -> tuple[int, dict[str, Any]]:
        path, query = self.split_path()
        if query:
            raise ApiError(400, "bad_request", "This API does not use query strings.")
        self.operation(path, "post")
        body = self.valid_body(path, "post")
        if path in JOB_ROUTES:
            job = self.service.jobs.add(JOB_ROUTES[path](self.service, body))
            return 202, {"id": job.id}
        return 200, self.run_command_route(path, body)

    def valid_body(self, path: str, method: str) -> dict[str, Any]:
        body, problem = self.read_body()
        if problem:
            raise ApiError(400, "bad_request", problem)
        try:
            errors = validate_request(cached_spec(), path, method, body)
        except (KeyError, ValueError) as exc:
            raise ApiError(500, "internal", "Could not validate the request.") from exc
        if errors:
            raise ApiError(
                400,
                "validation",
                "Request does not match the OpenAPI schema: " + "; ".join(errors),
            )
        refuse_unprintable(body)
        return body

    def run_command_route(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        argv, env, command = build_invocation(path, body)
        try:
            stdout, stderr, code = run_command(argv, env)
        except ValueError as exc:
            raise ApiError(
                500, "internal", f"The server setting is wrong: {exc}"
            ) from exc
        payload = {
            "command": command,
            "exit_code": code,
            "stdout": stdout,
            "stderr": stderr,
        }
        try:
            response_errors = validate_response(
                cached_spec(), path, "post", "200", payload
            )
        except (KeyError, ValueError) as exc:
            raise ApiError(500, "internal", "Could not validate the response.") from exc
        if response_errors:
            raise ApiError(
                500, "internal", "The command result does not match the OpenAPI schema."
            )
        return payload

    def read_body(self) -> tuple[Any, str | None]:
        raw_length = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_length)
        except ValueError:
            return None, "Content-Length is not an integer."
        if length < 0:
            return None, "Content-Length is not an integer."
        if length > MAX_BODY:
            return None, "Request body is too large."
        if length == 0:
            return {}, None
        if not is_json_content_type(self.headers.get("Content-Type")):
            return None, "Content-Type must be application/json."
        raw = self.rfile.read(length)
        self.body_read = len(raw) == length
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, "Request body is not JSON."
        return parsed, None

    def fail(
        self,
        status: int,
        code: str,
        message: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        payload = {"error": message, "code": code}
        errors = validate_instance(
            cached_spec(), {"$ref": "#/components/schemas/Error"}, payload
        )
        if errors:
            payload = {
                "error": "Could not build an error response.",
                "code": "internal",
            }
        headers = {"WWW-Authenticate": "Bearer"} if status == 401 else {}
        self.send_json(status, payload, {**headers, **(extra_headers or {})})

    def send_json(
        self,
        status: int,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(raw)


class TlsServer(ThreadingHTTPServer):
    """The HTTPS server. A failed handshake prints one line, no traceback."""

    service: Service

    def handle_error(self, request, client_address) -> None:
        error = sys.exc_info()[1]
        if isinstance(error, (ssl.SSLError, ConnectionError)):
            print(f"reelbox-http: a TLS connection failed: {error}", flush=True)
            return
        super().handle_error(request, client_address)


def make_server(
    host: str,
    port: int,
    tls_context: ssl.SSLContext,
    service: Service | None = None,
) -> TlsServer:
    """The listening HTTPS server; there is no plain HTTP (ADR-2026-12-13-43x).

    The TLS handshake runs in the thread of the request, so a slow client
    does not hold the accept loop. Without a service, the environment of
    this process gives the folders and the token.
    """
    httpd = TlsServer((host, port), Handler)
    httpd.service = service or service_from(dict(os.environ))
    httpd.socket = tls_context.wrap_socket(
        httpd.socket, server_side=True, do_handshake_on_connect=False
    )
    return httpd


def listen_address(args: argparse.Namespace, folders: Folders) -> tuple[str, int]:
    """Pod mode listens on the fixed port of contract rule 8, whatever the flags say."""
    if folders.pod_mode:
        return SUBSYSTEM_HOST, SUBSYSTEM_PORT
    return args.host, args.port


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the reelbox HTTP API.")
    parser.add_argument(
        "--host", default=os.environ.get("REELBOX_HTTP_HOST", "127.0.0.1")
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("REELBOX_HTTP_PORT", str(HOST_PORT))),
    )
    parser.add_argument(
        "--tls-dir",
        default=None,
        help=(
            "Folder of cert.pem and key.pem (default REELBOX_TLS_DIR, else "
            "$XDG_DATA_HOME/reelbox/tls or ~/.local/share/reelbox/tls). "
            "With ORGME_SUBSYSTEM_DIR it is tls/ of that folder."
        ),
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check the settings, the token file, and the certificate, then stop.",
    )
    args = parser.parse_args(argv)
    try:
        timeout_seconds()
    except ValueError as exc:
        parser.error(str(exc))
    try:
        service = service_from(dict(os.environ))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    folders = service.folders
    folder = folders.tls or (Path(args.tls_dir) if args.tls_dir else default_tls_dir())
    try:
        cert, key = certificate_files(folder)
        tls_context = server_context(cert, key)
    except CertificateNotReady as exc:
        parser.error(str(exc))
    if args.check:
        return 0
    host, port = listen_address(args, folders)
    httpd = make_server(host, port, tls_context, service)
    host, port = httpd.server_address[:2]
    print(f"reelbox-http certificate {cert}", flush=True)
    if folders.pod_mode:
        print(f"reelbox-http data folder {folders.data}", flush=True)
    else:
        print(f"reelbox-http downloads folder {folders.downloads}", flush=True)
        print(f"reelbox-http config {folders.allowed_hosts.parent}", flush=True)
    print(f"reelbox-http listening https://{host}:{port}", flush=True)
    service.media.look()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0
