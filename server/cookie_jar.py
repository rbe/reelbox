"""Checks a cookie jar before a sync starts (ADR-0001).

A jar is a Netscape cookie file. The texts name a cookie and never hold its
value.
"""

from __future__ import annotations

import stat
import time
from dataclasses import dataclass
from pathlib import Path

from server.allowed_hosts import host_allowed

HTTP_ONLY_PREFIX = "#HttpOnly_"
JAR_COLUMNS = 7


class JarRefused(ValueError):
    """The jar is missing or holds no usable login. The text is for the owner."""


@dataclass(frozen=True)
class LoginRule:
    """The cookies of one login. One name of each group must be in the jar."""

    site: str
    domain: str
    groups: tuple[tuple[str, ...], ...]
    expiry_cookie: str | None


LOGIN_RULES = {
    "instagram": LoginRule(
        site="Instagram",
        domain="instagram.com",
        groups=(("sessionid",), ("csrftoken",), ("ds_user_id",)),
        expiry_cookie="sessionid",
    ),
    "youtube": LoginRule(
        site="YouTube",
        domain="youtube.com",
        groups=(
            ("LOGIN_INFO",),
            ("SAPISID", "__Secure-1PAPISID", "__Secure-3PAPISID"),
        ),
        expiry_cookie=None,
    ),
}


def cookie_expiries(text: str, domain: str) -> dict[str, int]:
    """The expiry of each cookie of domain by its name. 0 is a session cookie."""
    expiries: dict[str, int] = {}
    for raw in text.splitlines():
        line = raw.removeprefix(HTTP_ONLY_PREFIX)
        columns = line.split("\t")
        if line.startswith("#") or len(columns) < JAR_COLUMNS:
            continue
        host = columns[0].removeprefix(".").lower()
        if not host_allowed(host, [domain]):
            continue
        expiry = int(columns[4]) if columns[4].isdigit() else 0
        name = columns[5]
        expiries[name] = max(expiry, expiries.get(name, 0))
    return expiries


def readable_by_others(jar: Path) -> bool:
    return bool(stat.S_IMODE(jar.stat().st_mode) & (stat.S_IRWXG | stat.S_IRWXO))


def check_login(jar: Path, provider: str, now: float | None = None) -> None:
    """Raise JarRefused when jar holds no usable login of provider."""
    rule = LOGIN_RULES[provider]
    shown = f"{provider}/{jar.name}"
    export = (
        f"Export the cookies of {rule.domain} from a browser where you are logged in, "
        f"and save them as {shown} in the data folder of reelbox with mode 600."
    )
    if not jar.is_file():
        raise JarRefused(f"The {rule.site} login is missing. {export}")
    if readable_by_others(jar):
        raise JarRefused(f"Other users can read {shown}. Set its mode to 600.")
    cookies = cookie_expiries(
        jar.read_text(encoding="utf-8", errors="replace"), rule.domain
    )
    for names in rule.groups:
        if not any(name in cookies for name in names):
            raise JarRefused(
                f"The {rule.site} login in {shown} has no cookie {names[0]}. {export}"
            )
    expiry = cookies.get(rule.expiry_cookie or "", 0)
    if 0 < expiry <= (time.time() if now is None else now):
        raise JarRefused(f"The {rule.site} login in {shown} has expired. {export}")
