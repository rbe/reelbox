"""The certificate of the reelbox HTTP API, which speaks HTTPS only (ADR-2026-12-13-43x).

The API has no plain HTTP mode. It reads ``cert.pem`` and ``key.pem`` from one
folder. When both files are missing, or the certificate has expired, the API
writes a new self-signed pair with ``openssl``: an EC P-256 key, valid for
825 days, for ``127.0.0.1``, ``::1``, and ``localhost``. When only one of the
two files exists, the API does not start, because a new pair would replace a
file that the owner may have put there.
"""

from __future__ import annotations

import os
import shutil
import ssl
import subprocess
from pathlib import Path

TLS_DIR_VARIABLE = "REELBOX_TLS_DIR"
CERT_FILE = "cert.pem"
KEY_FILE = "key.pem"
VALID_DAYS = 825
SUBJECT_ALT_NAMES = "subjectAltName=IP:127.0.0.1,IP:::1,DNS:localhost"


class CertificateNotReady(RuntimeError):
    """Raised instead of starting the API without a usable certificate."""


def default_tls_dir() -> Path:
    """``REELBOX_TLS_DIR``, else ``tls`` in the data folder of reelbox."""
    explicit = os.environ.get(TLS_DIR_VARIABLE, "").strip()
    if explicit:
        return Path(explicit)
    data = os.environ.get("XDG_DATA_HOME", "").strip()
    base = Path(data) if data else Path.home() / ".local" / "share"
    return base / "reelbox" / "tls"


def certificate_files(folder: Path) -> tuple[Path, Path]:
    """The certificate and the key in ``folder``; a new pair when none is usable."""
    cert, key = folder / CERT_FILE, folder / KEY_FILE
    if cert.exists() != key.exists():
        raise CertificateNotReady(
            f"Only one of {cert} and {key} exists. Put the missing file there, "
            "or remove both and the API writes a new self-signed pair."
        )
    if not cert.exists() or certificate_expired(cert):
        write_self_signed(cert, key)
    return cert, key


def certificate_expired(cert: Path) -> bool:
    """True when ``openssl`` says that ``cert`` is past its end date.

    Without ``openssl`` the API cannot check the date, so it uses the file;
    a TLS client then refuses an expired certificate itself.
    """
    openssl = shutil.which("openssl")
    if openssl is None:
        return False
    completed = subprocess.run(
        [openssl, "x509", "-checkend", "0", "-noout", "-in", str(cert)],
        capture_output=True,
        check=False,
    )
    return completed.returncode != 0


def write_self_signed(cert: Path, key: Path) -> None:
    """Write a self-signed pair; the key is readable by the owner only."""
    openssl = shutil.which("openssl")
    if openssl is None:
        raise CertificateNotReady(
            f"The API needs {cert} and {key}, and openssl to write them is not "
            "installed. Install openssl, or put both files there."
        )
    cert.parent.mkdir(parents=True, exist_ok=True)
    cert.unlink(missing_ok=True)
    key.unlink(missing_ok=True)
    completed = subprocess.run(
        [
            openssl,
            "req",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-nodes",
            "-days",
            str(VALID_DAYS),
            "-subj",
            "/CN=localhost",
            "-addext",
            SUBJECT_ALT_NAMES,
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0 or not cert.exists() or not key.exists():
        raise CertificateNotReady(
            f"openssl could not write {cert}: {completed.stderr.strip()}"
        )
    key.chmod(0o600)


def server_context(cert: Path, key: Path) -> ssl.SSLContext:
    """The TLS context of the listening socket, TLS 1.2 or newer."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.load_cert_chain(certfile=str(cert), keyfile=str(key))
    except (ssl.SSLError, OSError) as exc:
        raise CertificateNotReady(
            f"The API cannot use {cert} and {key}: {exc}"
        ) from exc
    return context
