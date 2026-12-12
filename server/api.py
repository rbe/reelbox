"""HTTP API for the existing reelbox commands.

Each path runs ./reelbox. The process does not add an authentication scheme:
the command line has none. Cookie files stay on the machine.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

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


def build_invocation(
    path: str, body: dict[str, Any] | None
) -> tuple[list[str], dict[str, str], str]:
    """Return argv for ./reelbox, environment overrides, and the command name."""
    body = body or {}
    if path not in PATH_COMMAND:
        raise KeyError(path)
    command = PATH_COMMAND[path]
    argv = []
    if body.get("dry_run") is True:
        argv.append("--dry-run")
    env = {}
    extra = list(body.get("extra") or [])

    if path == "/doctor":
        argv.append("doctor")
    elif path == "/download":
        argv.extend(["download", *extra, body["url"]])
    elif path == "/instagram/saved":
        argv.extend(["instagram-saved", body["target"]])
        if "collection" in body:
            argv.append(body["collection"])
        argv.extend(extra)
        if "include" in body:
            env["INCLUDE"] = body["include"]
    elif path == "/instagram/account":
        argv.extend(["instagram-account", body["username"], *extra])
        if "include" in body:
            env["INCLUDE"] = body["include"]
    elif path == "/instagram/collections":
        argv.extend(["instagram-collections", body["username"]])
    elif path == "/youtube/saved":
        argv.append("youtube-saved")
        if "playlist" in body:
            argv.append(body["playlist"])
        argv.extend(extra)
    elif path == "/youtube/account":
        argv.extend(["youtube-account", body["channel"], *extra])
    elif path == "/run":
        argv.extend(["run", *list(body.get("args") or [])])
    elif path == "/transcribe":
        argv.append("transcribe")
        if "model" in body:
            argv.extend(["--model", body["model"]])
        if "language" in body:
            argv.extend(["--language", body["language"]])
        if body.get("force") is True:
            argv.append("--force")
        if body.get("no_download") is True:
            argv.append("--no-download")
        argv.extend(list(body.get("paths") or []))
    elif path == "/instagram/cookies":
        argv.append("instagram-check-cookies")
    return argv, env, command


def run_command(argv: list[str], env_overrides: dict[str, str]) -> tuple[str, str, int]:
    run_env = os.environ.copy()
    run_env.update(env_overrides)
    proc = subprocess.run(
        [str(REPO_ROOT / "reelbox"), *argv],
        cwd=str(REPO_ROOT),
        env=run_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    code = proc.returncode
    if code < 0:
        code = 1
    return proc.stdout or "", proc.stderr or "", code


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
        stdout, stderr, code = run_command(argv, env)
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


def make_server(host: str, port: int) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), Handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the reelbox HTTP API.")
    parser.add_argument(
        "--host", default=os.environ.get("REELBOX_HTTP_HOST", "127.0.0.1")
    )
    parser.add_argument(
        "--port", type=int, default=int(os.environ.get("REELBOX_HTTP_PORT", "8450"))
    )
    args = parser.parse_args(argv)
    httpd = make_server(args.host, args.port)
    host, port = httpd.server_address[:2]
    print(f"reelbox-http listening http://{host}:{port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0
