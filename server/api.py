"""HTTP API for the existing reelbox commands.

Each path runs ./reelbox. The process does not add an authentication scheme:
the command line has none. Cookie files stay on the machine.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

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

REPO_ROOT = Path(__file__).resolve().parents[1]
MAX_BODY = 1_048_576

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
TIMEOUT_EXIT_CODE = 124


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


def stop_process_group(proc: subprocess.Popen) -> None:
    """Kill the command and everything it started, then collect it."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        # The group ended between the timeout and the kill. wait() collects it.
        pass
    proc.wait()


def run_command(argv: list[str], env_overrides: dict[str, str]) -> tuple[str, str, int]:
    run_env = os.environ.copy()
    run_env.update(env_overrides)
    limit = timeout_seconds()
    with RUN_LOCK, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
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
            stop_process_group(proc)
        except BaseException:
            stop_process_group(proc)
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


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        self.fail(405, "method_not_allowed", "POST is the only method.")

    do_PUT = do_GET
    do_PATCH = do_GET
    do_DELETE = do_GET
    do_HEAD = do_GET

    def do_POST(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.query:
            self.fail(400, "bad_request", "This API does not use query strings.")
            return
        path = parsed.path
        spec = cached_spec()
        if path not in spec["paths"] or "post" not in spec["paths"][path]:
            self.fail(404, "not_found", "No such API path.")
            return
        body, problem = self.read_body()
        if problem:
            self.fail(400, "bad_request", problem)
            return
        try:
            errors = validate_request(spec, path, "post", body)
        except (KeyError, ValueError) as exc:
            self.fail(500, "internal", f"Could not validate the request: {exc}")
            return
        if errors:
            self.fail(
                400,
                "validation",
                "Request does not match the OpenAPI schema: " + "; ".join(errors),
            )
            return
        argv, env, command = build_invocation(path, body)
        try:
            stdout, stderr, code = run_command(argv, env)
        except ValueError as exc:
            self.fail(500, "internal", f"The server setting is wrong: {exc}")
            return
        payload = {
            "command": command,
            "exit_code": code,
            "stdout": stdout,
            "stderr": stderr,
        }
        try:
            response_errors = validate_response(spec, path, "post", "200", payload)
        except (KeyError, ValueError) as exc:
            self.fail(500, "internal", f"Could not validate the response: {exc}")
            return
        if response_errors:
            self.fail(
                500,
                "internal",
                "Command result does not match the OpenAPI schema: "
                + "; ".join(response_errors),
            )
            return
        self.send_json(200, payload)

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
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, "Request body is not JSON."
        return parsed, None

    def fail(self, status: int, code: str, message: str) -> None:
        payload = {"error": code, "message": message}
        errors = validate_instance(
            cached_spec(), {"$ref": "#/components/schemas/Error"}, payload
        )
        if errors:
            payload = {
                "error": "internal",
                "message": "Could not build an error response.",
            }
        self.send_json(status, payload)

    def send_json(self, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class TlsServer(ThreadingHTTPServer):
    """The HTTPS server. A failed handshake prints one line, no traceback."""

    def handle_error(self, request, client_address) -> None:
        error = sys.exc_info()[1]
        if isinstance(error, (ssl.SSLError, ConnectionError)):
            print(f"reelbox-http: a TLS connection failed: {error}", flush=True)
            return
        super().handle_error(request, client_address)


def make_server(host: str, port: int, tls_context: ssl.SSLContext) -> TlsServer:
    """The listening HTTPS server; there is no plain HTTP (ADR-2026-12-13-43x).

    The TLS handshake runs in the thread of the request, so a slow client
    does not hold the accept loop.
    """
    httpd = TlsServer((host, port), Handler)
    httpd.socket = tls_context.wrap_socket(
        httpd.socket, server_side=True, do_handshake_on_connect=False
    )
    return httpd


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the reelbox HTTP API.")
    parser.add_argument(
        "--host", default=os.environ.get("REELBOX_HTTP_HOST", "127.0.0.1")
    )
    parser.add_argument(
        "--port", type=int, default=int(os.environ.get("REELBOX_HTTP_PORT", "8450"))
    )
    parser.add_argument(
        "--tls-dir",
        default=None,
        help=(
            "Folder of cert.pem and key.pem (default REELBOX_TLS_DIR, else "
            "$XDG_DATA_HOME/reelbox/tls or ~/.local/share/reelbox/tls)"
        ),
    )
    args = parser.parse_args(argv)
    try:
        timeout_seconds()
    except ValueError as exc:
        parser.error(str(exc))
    folder = Path(args.tls_dir) if args.tls_dir else default_tls_dir()
    try:
        cert, key = certificate_files(folder)
        tls_context = server_context(cert, key)
    except CertificateNotReady as exc:
        parser.error(str(exc))
    httpd = make_server(args.host, args.port, tls_context)
    host, port = httpd.server_address[:2]
    print(f"reelbox-http certificate {cert}", flush=True)
    print(f"reelbox-http listening https://{host}:{port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0
