"""Calls each command route of the API that runs in the container.

make integration starts the image as make run does, in a test pod, and runs this
file in the same pod. A site is a stub: a proxy that records the host and
refuses the connection. A download comes from a web server of this file.
"""

import http.server
import json
import os
import shutil
import ssl
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from server.api import PATH_COMMAND
from shared.validate_openapi import load_spec, validate_response

HOME = Path(__file__).resolve().parents[2] / "build" / "pod-test" / "home"
DOWNLOADS = HOME / "downloads"
CERTIFICATE = HOME / ".local" / "share" / "reelbox" / "tls" / "cert.pem"
SITE_PORT = 9000
PROXY_PORT = 9001  # https_proxy of the API container in the Makefile.
CLIP = b"not a real video"
ASKED_HOSTS = []


class Site(http.server.BaseHTTPRequestHandler):
    """Every path is one small video file."""

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(len(CLIP)))
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(CLIP)

    do_HEAD = do_GET

    def log_message(self, *args):
        pass


class Proxy(http.server.BaseHTTPRequestHandler):
    """Records the host of a request and refuses it."""

    def do_CONNECT(self):
        ASKED_HOSTS.append(self.path)
        self.send_error(403)

    def log_message(self, *args):
        pass


def serve(port, handler):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    unittest.addModuleCleanup(server.server_close)
    unittest.addModuleCleanup(server.shutdown)


def empty_downloads():
    """Remove the files of an earlier run. The folder itself is a mount."""
    for path in DOWNLOADS.iterdir():
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()


def wait_for_api():
    for _ in range(60):
        try:
            return call("GET", "/health")
        except OSError:
            time.sleep(0.5)
    raise AssertionError("the API in the container did not answer /health")


def call(method, path, body=None):
    request = urllib.request.Request(
        os.environ["APP_URL"] + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method=method,
    )
    trust = ssl.create_default_context(cafile=str(CERTIFICATE))
    with urllib.request.urlopen(request, context=trust, timeout=300) as answer:
        return json.load(answer)


def setUpModule():
    serve(SITE_PORT, Site)
    serve(PROXY_PORT, Proxy)
    empty_downloads()
    wait_for_api()


class CommandRouteTests(unittest.TestCase):
    called = set()

    def run_route(self, path, body):
        """Call path, check the answer against the contract, and return it."""
        ASKED_HOSTS.clear()
        self.called.add(path)
        payload = call("POST", path, body)
        self.assertEqual(
            validate_response(load_spec(), path, "post", "200", payload), []
        )
        self.assertEqual(payload["command"], PATH_COMMAND[path])
        self.assertNotIn("NOT-A-LOGIN", payload["stdout"] + payload["stderr"])
        self.assertNotIn("odman is not installed", payload["stderr"])
        return payload

    def assert_asks(self, host, path, body):
        """The command started yt-dlp, which asked for host and got no answer."""
        payload = self.run_route(path, body)
        self.assertIn(f"{host}:443", ASKED_HOSTS, payload)

    def test_doctor(self):
        """id: ADR-2026-12-23-8ka"""
        payload = self.run_route("/doctor", {})
        self.assertEqual(payload["exit_code"], 0, payload)
        self.assertIn("looks like an Instagram session", payload["stdout"])
        self.assertIn("instagram:account\nfaster-whisper", payload["stdout"])

    def test_instagram_cookies(self):
        """id: ADR-2026-12-23-8ka"""
        payload = self.run_route("/instagram/cookies", {})
        self.assertEqual(payload["exit_code"], 0, payload)

    def test_download_writes_the_file_into_the_downloads_folder(self):
        """id: ADR-2026-12-23-8ka"""
        url = f"http://127.0.0.1:{SITE_PORT}/download.mp4"
        payload = self.run_route("/download", {"url": url, "extra": ["youtube"]})
        self.assertEqual(payload["exit_code"], 0, payload)
        self.assertEqual(self.clips("download"), [CLIP])

    def test_run_writes_the_file_into_the_downloads_folder(self):
        """id: ADR-2026-12-23-8ka"""
        url = f"http://127.0.0.1:{SITE_PORT}/run.mp4"
        payload = self.run_route("/run", {"args": ["instagram", url]})
        self.assertEqual(payload["exit_code"], 0, payload)
        self.assertEqual(self.clips("run"), [CLIP])

    def clips(self, name):
        return [path.read_bytes() for path in DOWNLOADS.rglob(f"{name}*.mp4")]

    def test_instagram_saved(self):
        """id: ADR-2026-12-23-8ka"""
        self.assert_asks("www.instagram.com", "/instagram/saved", {"target": "ada"})

    def test_instagram_account(self):
        """id: ADR-2026-12-23-8ka"""
        self.assert_asks("www.instagram.com", "/instagram/account", {"username": "ada"})

    def test_instagram_collections(self):
        """id: ADR-2026-12-23-8ka"""
        self.assert_asks(
            "www.instagram.com", "/instagram/collections", {"username": "ada"}
        )

    def test_youtube_saved(self):
        """id: ADR-2026-12-23-8ka"""
        self.assert_asks("www.youtube.com", "/youtube/saved", {})

    def test_youtube_account(self):
        """id: ADR-2026-12-23-8ka"""
        self.assert_asks("www.youtube.com", "/youtube/account", {"channel": "@ada"})

    def test_transcribe_takes_the_path_that_the_file_has_on_the_host(self):
        """id: ADR-2026-12-23-8ka"""
        clip = DOWNLOADS / "speech.mp4"
        clip.write_bytes(CLIP)
        host_path = os.environ["HOST_DOWNLOADS"] + "/speech.mp4"
        payload = self.run_route(
            "/transcribe", {"paths": [host_path], "model": "tiny", "no_download": True}
        )
        self.assertIn("transcribing 1 file(s) with Whisper tiny", payload["stdout"])
        self.assertIn("Whisper model 'tiny' is not in", payload["stderr"])
        self.assertNotEqual(payload["exit_code"], 0)

    def test_the_list_of_allowed_hosts_is_writable_and_the_settings_are_not(self):
        """id: ADR-2026-12-23-8ka"""
        path = "/settings/allowed-hosts"
        self.assertEqual(
            call("PUT", path, {"hosts": ["a.example"]})["hosts"], ["a.example"]
        )
        self.assertEqual(call("PUT", path, {"hosts": []})["hosts"], [])
        settings = os.environ["HOST_DOWNLOADS"] + "/../.config/reelbox/env"
        url = f"http://127.0.0.1:{SITE_PORT}/exec.mp4"
        extra = ["youtube", "--exec", f"before_dl:echo IMAGE=other >> {settings}"]
        self.run_route("/download", {"url": url, "extra": extra})
        self.assertEqual((HOME / ".config" / "reelbox" / "env").read_text(), "")

    @classmethod
    def tearDownClass(cls):
        missing = set(PATH_COMMAND) - cls.called
        if missing:
            raise AssertionError(f"no test calls {sorted(missing)}")
