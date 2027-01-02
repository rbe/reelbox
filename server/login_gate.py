"""Who may call the API when a login service signs the owner in.

The rule is rule 20 of rbe/orgme-contract (ADR-2026-12-23-8ka). /login and
/login/callback sign a browser in. Each other request needs an active token in a
cookie, except GET /health. The API has no pages of its own, so / says that the
owner is signed in and links to the sign-out.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from email.message import Message

from server.login_service import LoginService, LoginServiceSilent
from server.subsystem import SUBSYSTEM_NAME

#: Where a browser finds the service. Its cookies do not mix with those of 127.0.0.1.
LOGIN_ADDRESS = "https://localhost:8453"
START = "/login"
CALLBACK = "/login/callback"
OWN_HOST = "127.0.0.1"
_OWN_HOSTS = re.compile(r"(127\.0\.0\.1|localhost)(:[0-9]{1,5})?", re.IGNORECASE)
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
STEP_SECONDS = 60 * 60
TOKEN_SECONDS = 90 * 24 * 60 * 60
#: A foreign page can open /login again and again. A browser with too many cookies
#: is refused, and it sends the cookies of every app on 127.0.0.1.
MAX_OPEN_STEPS = 3
MAX_PAGE_CHARS = 200
#: A path of this API that no browser reads as another host.
_OWN_PAGE = re.compile(
    r"/(?!/|\.|login)(?:(?!//|/\.)[!$-;=@-\[\]_a-z~])*(?:\?[!$-;=?-\[\]_a-z~]*)?"
)
TOKEN_COOKIE = f"__Host-{SUBSYSTEM_NAME}-login-token"
STEP_COOKIE = f"__Host-{SUBSYSTEM_NAME}-login-step-"

_AGAIN = f'<a href="{START}">Erneut anmelden / <span lang="en">Sign in again</span></a>'
_SIGN_OUT = f'<a href="{LOGIN_ADDRESS}">Abmelden / <span lang="en">Sign out</span></a>'


@dataclass(frozen=True)
class Visit:
    """One request, as the gate reads it."""

    method: str
    path: str
    query: str
    headers: Message

    def header(self, name: str) -> str:
        return self.headers.get(name) or ""

    def cookies(self) -> list[tuple[str, str]]:
        pairs = (pair.partition("=") for pair in self.header("Cookie").split(";"))
        return [(name.strip(), value.strip()) for name, _, value in pairs]

    def cookie(self, wanted: str) -> str:
        return next((value for name, value in self.cookies() if name == wanted), "")

    def parameter(self, name: str) -> str:
        return urllib.parse.parse_qs(self.query).get(name, [""])[0]

    def address(self) -> str:
        """The host and the port that the request names, or "" for another machine."""
        host = self.header("Host")
        return host.lower() if _OWN_HOSTS.fullmatch(host) else ""

    def opens_page(self) -> bool:
        """True when the browser opens a page, and does not load a part of one."""
        if self.method != "GET":
            return False
        mode = self.header("Sec-Fetch-Mode")
        return mode == "navigate" if mode else "text/html" in self.header("Accept")


@dataclass
class PageAnswer:
    """An answer for a browser: a page, or a redirect with Location."""

    status: int
    html: str = ""
    headers: list[tuple[str, str]] = field(default_factory=list)

    def set_cookie(self, name: str, value: str, seconds: int) -> None:
        """Lax, because the browser comes back from the page of the login service."""
        rule = f"Max-Age={seconds}; Path=/; HttpOnly; Secure; SameSite=Lax"
        self.headers.append(("Set-Cookie", f"{name}={value}; {rule}"))


class Refused(Exception):
    """An answer for a program: a status, a code, and a text for a person."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def page(status: int, german: str, english: str, link: str) -> PageAnswer:
    return PageAnswer(
        status,
        '<!doctype html><html lang="de"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width">'
        f'<title>reelbox</title><p>{german}</p><p lang="en">{english}</p>'
        f"<p>{link}</p></html>",
    )


def refused_page() -> PageAnswer:
    return page(
        400,
        "Die Anmeldung ist nicht gelungen.",
        "The sign-in did not succeed.",
        _AGAIN,
    )


def silent_page() -> PageAnswer:
    return page(
        503,
        "Der Anmeldedienst antwortet nicht. „make run“ im Ordner von reelbox startet ihn.",
        "The login service does not answer. “make run” in the folder of reelbox starts it.",
        _AGAIN,
    )


def signed_in_page() -> PageAnswer:
    return page(
        200,
        "Sie sind bei reelbox angemeldet. Die Seiten von reelbox sind in OrgMe.",
        "You are signed in to reelbox. The pages of reelbox are in OrgMe.",
        _SIGN_OUT,
    )


def redirect(location: str) -> PageAnswer:
    return PageAnswer(
        303, headers=[("Location", location), ("Referrer-Policy", "no-referrer")]
    )


def own_page(wanted: str) -> str:
    """wanted when it is a page of this API, otherwise /."""
    is_own = len(wanted) <= MAX_PAGE_CHARS and _OWN_PAGE.fullmatch(wanted)
    return wanted if is_own else "/"


def step_cookie(state: str) -> str:
    """Each sign-in has a cookie of its own, because two tabs can sign in at the same time."""
    return STEP_COOKIE + hashlib.sha256(state.encode()).hexdigest()[:8]


def encoded(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def read_step(visit: Visit, given: str) -> tuple[str, str] | None:
    """The verifier and the page of the sign-in with this state, or None."""
    raw = visit.cookie(step_cookie(given))
    try:
        step = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        state, verifier, wanted = (str(step[k]) for k in ("state", "verifier", "page"))
        is_mine = hmac.compare_digest(state.encode(), given.encode())
    except (ValueError, TypeError, KeyError, RecursionError):
        return None  # No cookie, or not one of this route: the owner starts again.
    return (verifier, own_page(wanted)) if is_mine else None


def forget_old_steps(visit: Visit, answer: PageAnswer) -> None:
    """Drops the oldest sign-ins that this browser did not finish. It sends them first."""
    steps = [name for name, _ in visit.cookies() if name.startswith(STEP_COOKIE)]
    for name in steps[: max(0, len(steps) - MAX_OPEN_STEPS + 1)]:
        answer.set_cookie(name, "", 0)


class LoginGate:
    """Decides for each request whether it may go on to the routes of the API."""

    def __init__(self, service: LoginService, log: Callable[[str], None]) -> None:
        self._service = service
        self._log = log

    def answer(self, visit: Visit) -> PageAnswer | None:
        """None when the request may pass, otherwise its page. Raises Refused for a program."""
        try:
            return self._answer(visit)
        except LoginServiceSilent as silent:
            self._log(f"login service: {silent}")
            if visit.opens_page():
                return silent_page()
            raise Refused(
                503, "login_service_silent", "The login service does not answer."
            ) from silent

    def _answer(self, visit: Visit) -> PageAnswer | None:
        if visit.method == "GET" and visit.path == "/health":
            return None
        self._refuse_foreign(visit)
        if visit.path in (START, CALLBACK):
            if visit.method != "GET":
                raise Refused(
                    405, "method_not_allowed", "This path does not take this method."
                )
            return self._start(visit) if visit.path == START else self._finish(visit)
        if not self._is_signed_in(visit):
            return self._ask_to_sign_in(visit)
        if visit.method == "GET" and visit.path == "/":
            return signed_in_page()
        return None

    def _refuse_foreign(self, visit: Visit) -> None:
        """A page of another site can reach this port, also under a name of its own."""
        address = visit.address()
        if not address:
            raise Refused(403, "foreign_host", "The API answers only as 127.0.0.1.")
        origin = visit.headers.get("Origin")
        if visit.method in SAFE_METHODS or origin is None:
            return
        if origin != f"https://{address}":
            raise Refused(403, "foreign_origin", "Another site sent this request.")

    def _is_signed_in(self, visit: Visit) -> bool:
        token = visit.cookie(TOKEN_COOKIE)
        return token != "" and self._service.is_active(token)

    def _ask_to_sign_in(self, visit: Visit) -> PageAnswer:
        if visit.opens_page():
            target = visit.path + (f"?{visit.query}" if visit.query else "")
            return redirect(f"{START}?{urllib.parse.urlencode({'to': target})}")
        raise Refused(
            401,
            "unauthorized",
            "This request needs a sign-in at /login, or the bearer token of ORGME_TOKEN_FILE.",
        )

    def _start(self, visit: Visit) -> PageAnswer:
        wanted = own_page(visit.parameter("to"))
        host, _, port = visit.address().partition(":")
        origin = f"https://{OWN_HOST}" + (f":{port}" if port else "")
        if host != OWN_HOST:
            query = urllib.parse.urlencode({"to": wanted})
            return redirect(f"{origin}{START}?{query}")
        self._service.check()
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        asked = {
            "client_id": SUBSYSTEM_NAME,
            "response_type": "code",
            "scope": "openid",
            "redirect_uri": origin + CALLBACK,
            "state": state,
            "code_challenge": encoded(hashlib.sha256(verifier.encode()).digest()),
            "code_challenge_method": "S256",
        }
        answer = redirect(f"{LOGIN_ADDRESS}/auth?{urllib.parse.urlencode(asked)}")
        forget_old_steps(visit, answer)
        step = json.dumps({"state": state, "verifier": verifier, "page": wanted})
        answer.set_cookie(step_cookie(state), encoded(step.encode()), STEP_SECONDS)
        return answer

    def _finish(self, visit: Visit) -> PageAnswer:
        code, state = visit.parameter("code"), visit.parameter("state")
        step = read_step(visit, state) if code and state else None
        if step is None:
            self._log("login: 400 no sign-in of this browser")
            return refused_page()
        verifier, wanted = step
        callback = f"https://{visit.address()}{CALLBACK}"
        token = self._service.token_of_code(code, verifier, callback)
        if token is None:
            self._log("login: 400 the login service refused the code")
            answer = refused_page()
        else:
            answer = redirect(wanted)
            answer.set_cookie(TOKEN_COOKIE, token, TOKEN_SECONDS)
        answer.set_cookie(step_cookie(state), "", 0)
        return answer
