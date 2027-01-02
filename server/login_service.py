"""The API as a client of the login service rbe/orgme-login (rule 20 of rbe/orgme-contract).

ORGME_LOGIN_CLIENT_DIR names a folder with the secret of reelbox and the
certificate of the service. Both are read at each request. The secret and a
token go into no log line and no answer.
"""

from __future__ import annotations

import base64
import http.client
import json
import re
import ssl
import threading
import time
import urllib.parse
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path
from typing import Any

from server.subsystem import SUBSYSTEM_NAME

CLIENT_DIR_ENV = "ORGME_LOGIN_CLIENT_DIR"
ADDRESS_ENV = "ORGME_LOGIN_URL"
DEFAULT_ADDRESS = "https://host.containers.internal:8453"
TIMEOUT_SECONDS = 5
MAX_ANSWER_BYTES = 100_000
#: How long an answer about a token counts.
KEEP_SECONDS = 60
#: Anybody on this machine can send a cookie, so the list of answers has an end.
MAX_KEPT_ANSWERS = 200
#: The characters of a token, which goes into a header (RFC 6750).
_TOKEN = re.compile(r"[A-Za-z0-9._~+/-]+=*")


class LoginServiceSilent(Exception):
    """The service gives no answer, or not the one that it promises."""


class LoginService:
    """Exchanges a code for a token, and asks whether a token is active."""

    def __init__(
        self, folder: Path, address: str, clock: Callable[[], float] = time.monotonic
    ) -> None:
        parts = urllib.parse.urlsplit(address)
        if parts.scheme != "https" or not parts.hostname:
            raise ValueError(f"{ADDRESS_ENV} is not an https address")
        self._folder = folder
        self._host, self._port = parts.hostname, parts.port or 443
        self._clock = clock
        self._lock = threading.Lock()
        self._kept: dict[str, tuple[Future[bool], float]] = {}

    def check(self) -> None:
        """Raises LoginServiceSilent when nobody can sign in now."""
        status, _text = self._send("GET", "/health")
        if status != 200:
            raise LoginServiceSilent(f"status {status}")

    def token_of_code(self, code: str, verifier: str, callback: str) -> str | None:
        """The access token for a code, or None when the service refuses the code."""
        status, fields = self._post(
            "/token",
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": callback,
            },
        )
        if status == 400:
            return None
        token = fields.get("access_token")
        if status != 200 or not isinstance(token, str) or not _TOKEN.fullmatch(token):
            raise LoginServiceSilent(f"status {status} without a token")
        return token

    def is_active(self, token: str) -> bool:
        """Requests at the same time share one question. A failure is not kept."""
        answer, is_mine = self._kept_answer(token)
        if is_mine:
            try:
                answer.set_result(self._ask_is_active(token))
            except BaseException as error:
                with self._lock:
                    self._kept.pop(token, None)
                answer.set_exception(error)
        return answer.result()

    def _kept_answer(self, token: str) -> tuple[Future[bool], bool]:
        """The answer about a token, and whether this thread must ask for it."""
        with self._lock:
            now = self._clock()
            answer, until = self._kept.pop(token, (None, now))
            is_mine = answer is None or until <= now
            if is_mine:
                answer, until = Future(), now + KEEP_SECONDS
            self._kept[token] = (answer, until)
            if len(self._kept) > MAX_KEPT_ANSWERS:
                del self._kept[next(iter(self._kept))]
            return answer, is_mine

    def _ask_is_active(self, token: str) -> bool:
        status, fields = self._post("/introspection", {"token": token})
        if status != 200:
            raise LoginServiceSilent(f"status {status}")
        return fields.get("active") is True

    def _post(self, route: str, form: dict[str, str]) -> tuple[int, dict[str, Any]]:
        status, text = self._send("POST", route, form)
        try:
            fields = json.loads(text)
        except (ValueError, RecursionError):
            fields = None
        if not isinstance(fields, dict):
            raise LoginServiceSilent(f"status {status} without JSON")
        return status, fields

    def _send(
        self, method: str, route: str, form: dict[str, str] | None = None
    ) -> tuple[int, bytes]:
        secret, trusted = self._read_access()
        connection = http.client.HTTPSConnection(
            self._host, self._port, timeout=TIMEOUT_SECONDS, context=trusted
        )
        headers, body = {}, None
        if form is not None:
            name = f"{SUBSYSTEM_NAME}:{secret}".encode()
            headers["Authorization"] = f"Basic {base64.b64encode(name).decode()}"
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            body = urllib.parse.urlencode(form)
        try:
            connection.request(method, route, body, headers)
            answer = connection.getresponse()
            text = read_in_time(answer)
        except (OSError, http.client.HTTPException) as error:
            raise LoginServiceSilent(f"no answer ({type(error).__name__})") from error
        finally:
            connection.close()
        return answer.status, text

    def _read_access(self) -> tuple[str, ssl.SSLContext]:
        """The secret, and a TLS context that trusts only the certificate of the service."""
        try:
            secret = (self._folder / "secret").read_text(encoding="utf-8").strip()
            trusted = ssl.create_default_context(cafile=str(self._folder / "cert.pem"))
        except (OSError, ValueError) as error:
            reason = type(error).__name__
            raise LoginServiceSilent(f"its files cannot be read ({reason})") from error
        return secret, trusted


def read_in_time(answer: http.client.HTTPResponse) -> bytes:
    """The body. The limit of the socket counts for each part, and this one for all."""
    end = time.monotonic() + TIMEOUT_SECONDS
    text = b""
    while part := answer.read1(MAX_ANSWER_BYTES):
        text += part
        if len(text) > MAX_ANSWER_BYTES:
            raise LoginServiceSilent("the answer is too long")
        if time.monotonic() > end:
            raise LoginServiceSilent("the answer is too slow")
    return text


def login_service_from(env: dict[str, str]) -> LoginService | None:
    """The service of ORGME_LOGIN_CLIENT_DIR, or None when the API runs without one."""
    folder = (env.get(CLIENT_DIR_ENV) or "").strip()
    if not folder:
        return None
    return LoginService(Path(folder), env.get(ADDRESS_ENV) or DEFAULT_ADDRESS)
