"""The HTTP API builds the same ./reelbox invocations the CLI already accepts."""

import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server import api  # noqa: E402
from server.api import build_invocation  # noqa: E402
from shared.validate_openapi import load_spec, validate_response  # noqa: E402


class BuildInvocationTests(unittest.TestCase):
    def test_doctor_without_dry_run(self):
        """id: ADR-0004"""
        argv, env, command = build_invocation("/doctor", {})
        self.assertEqual(argv, ["doctor"])
        self.assertEqual(env, {})
        self.assertEqual(command, "doctor")

    def test_download_keeps_the_url_last(self):
        """id: ADR-0004"""
        argv, env, command = build_invocation(
            "/download",
            {
                "url": "https://example.com/video.mp4",
                "extra": ["-x", "--audio-format", "mp3"],
                "dry_run": True,
            },
        )
        self.assertEqual(
            argv,
            [
                "--dry-run",
                "download",
                "-x",
                "--audio-format",
                "mp3",
                "https://example.com/video.mp4",
            ],
        )
        self.assertEqual(env, {})
        self.assertEqual(command, "download")

    def test_saved_passes_include_in_the_environment(self):
        """id: ADR-0004"""
        argv, env, command = build_invocation(
            "/instagram/saved",
            {
                "target": "ada",
                "collection": "My Reels",
                "include": "all",
                "extra": ["--playlist-end", "2"],
                "dry_run": True,
            },
        )
        self.assertEqual(
            argv,
            [
                "--dry-run",
                "instagram-saved",
                "ada",
                "My Reels",
                "--playlist-end",
                "2",
            ],
        )
        self.assertEqual(env, {"INCLUDE": "all"})
        self.assertEqual(command, "instagram-saved")
        self.assertNotIn("--extractor-args", argv)

    def test_account_and_collections(self):
        """id: ADR-0004"""
        argv, env, command = build_invocation(
            "/instagram/account",
            {
                "username": "nasa",
                "include": "videos",
                "dry_run": False,
            },
        )
        self.assertEqual(argv, ["instagram-account", "nasa"])
        self.assertEqual(env, {"INCLUDE": "videos"})
        self.assertEqual(command, "instagram-account")
        argv, env, command = build_invocation(
            "/instagram/collections",
            {
                "username": "ada",
                "dry_run": True,
            },
        )
        self.assertEqual(argv, ["--dry-run", "instagram-collections", "ada"])
        self.assertEqual(command, "instagram-collections")

    def test_youtube_commands(self):
        """id: ADR-0004"""
        argv, env, command = build_invocation(
            "/youtube/saved",
            {
                "extra": ["--playlist-end", "2"],
                "dry_run": True,
            },
        )
        self.assertEqual(argv, ["--dry-run", "youtube-saved", "--playlist-end", "2"])
        self.assertEqual(command, "youtube-saved")
        argv, env, command = build_invocation(
            "/youtube/saved",
            {
                "playlist": "Road Trips",
                "extra": ["--playlist-end", "2"],
            },
        )
        self.assertEqual(argv, ["youtube-saved", "Road Trips", "--playlist-end", "2"])
        argv, env, command = build_invocation(
            "/youtube/account",
            {
                "channel": "@nasa",
                "dry_run": True,
            },
        )
        self.assertEqual(argv, ["--dry-run", "youtube-account", "@nasa"])
        self.assertEqual(command, "youtube-account")

    def test_run_transcribe_and_cookies(self):
        """id: ADR-0004"""
        argv, env, command = build_invocation(
            "/run", {"args": ["--help"], "dry_run": True}
        )
        self.assertEqual(argv, ["--dry-run", "run", "--help"])
        self.assertEqual(command, "run")
        argv, env, command = build_invocation(
            "/transcribe",
            {
                "model": "small",
                "language": "en",
                "force": True,
                "no_download": True,
                "paths": ["downloads/a.mp4"],
                "dry_run": True,
            },
        )
        self.assertEqual(
            argv,
            [
                "--dry-run",
                "transcribe",
                "--model",
                "small",
                "--language",
                "en",
                "--force",
                "--no-download",
                "downloads/a.mp4",
            ],
        )
        self.assertEqual(command, "transcribe")
        argv, env, command = build_invocation(
            "/transcribe", {"force": False, "no_download": False}
        )
        self.assertEqual(argv, ["transcribe"])
        argv, env, command = build_invocation("/instagram/cookies", {})
        self.assertEqual(argv, ["instagram-check-cookies"])
        self.assertEqual(command, "instagram-check-cookies")


if __name__ == "__main__":
    unittest.main()


class CapturedOutputTests(unittest.TestCase):
    def test_a_stream_keeps_only_its_last_bytes(self):
        """id: ADR-0004"""
        with (
            mock.patch.object(api, "MAX_STREAM_BYTES", 8),
            tempfile.TemporaryFile() as stream,
        ):
            stream.write(b"0123456789abcdefgh\r\n")
            text = api.read_stream_tail(stream)
        self.assertTrue(text.startswith(api.TRUNCATED_NOTICE))
        self.assertEqual(text[len(api.TRUNCATED_NOTICE) :], "cdefgh\n")

    def test_a_short_stream_is_returned_whole(self):
        """id: ADR-0004"""
        with tempfile.TemporaryFile() as stream:
            stream.write(b"short\n")
            self.assertEqual(api.read_stream_tail(stream), "short\n")

    def test_run_command_returns_both_streams_and_the_exit_code(self):
        """id: ADR-0004"""
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "reelbox"
            script.write_text("#!/bin/sh\necho out\necho err >&2\nexit 3\n")
            script.chmod(0o755)
            with mock.patch.object(api, "REPO_ROOT", Path(tmp)):
                self.assertEqual(api.run_command([], {}), ("out\n", "err\n", 3))


def process_is_running(pid: int) -> bool:
    """A zombie that nobody collected, as in a container, counts as ended."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    state = Path(f"/proc/{pid}/stat")
    if state.exists():
        return state.read_text().rsplit(")", 1)[1].split()[0] != "Z"
    return True


class OneRunAtATimeTests(unittest.TestCase):
    """A stub reelbox command stands in for the real one."""

    def stub_command(self, body: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        script = Path(tmp.name) / "reelbox"
        script.write_text("#!/bin/sh\n" + body)
        script.chmod(0o755)
        patch = mock.patch.object(api, "REPO_ROOT", Path(tmp.name))
        patch.start()
        self.addCleanup(patch.stop)
        return Path(tmp.name)

    def test_the_default_limit_is_3600_seconds_and_0_means_no_limit(self):
        """id: ADR-0004"""
        with mock.patch.dict(os.environ):
            os.environ.pop("REELBOX_HTTP_TIMEOUT", None)
            self.assertEqual(api.timeout_seconds(), 3600)
            os.environ["REELBOX_HTTP_TIMEOUT"] = "0"
            self.assertIsNone(api.timeout_seconds())
            os.environ["REELBOX_HTTP_TIMEOUT"] = "1.5"
            self.assertEqual(api.timeout_seconds(), 1.5)

    def test_a_limit_that_is_not_a_number_is_refused(self):
        """id: ADR-0004"""
        for bad in ("soon", "-1", "nan"):
            with mock.patch.dict(os.environ, {"REELBOX_HTTP_TIMEOUT": bad}):
                with self.assertRaises(ValueError):
                    api.timeout_seconds()

    def test_main_stops_at_start_for_a_bad_limit(self):
        """id: ADR-0004"""
        with mock.patch.dict(os.environ, {"REELBOX_HTTP_TIMEOUT": "soon"}):
            with mock.patch("sys.stderr"), self.assertRaises(SystemExit) as stop:
                api.main(["--port", "0"])
        self.assertEqual(stop.exception.code, 2)

    def test_a_run_that_passes_the_limit_is_killed_with_exit_code_124(self):
        """id: ADR-0004"""
        tmp = self.stub_command("echo started\nsleep 30 &\nwait\n")
        marker = tmp / "child-pid"
        (tmp / "reelbox").write_text(
            f"#!/bin/sh\necho started\nsleep 30 &\necho $! > {marker}\nwait\n"
        )
        started = time.monotonic()
        with mock.patch.dict(os.environ, {"REELBOX_HTTP_TIMEOUT": "1"}):
            stdout, stderr, code = api.run_command([], {})
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual(code, 124)
        self.assertEqual(stdout, "started\n")
        self.assertIn("passed the time limit of 1 seconds", stderr)
        child = int(marker.read_text())
        time.sleep(0.2)
        self.assertFalse(process_is_running(child))

    def test_a_run_with_limit_0_is_not_stopped(self):
        """id: ADR-0004"""
        self.stub_command("sleep 1\necho done\n")
        with mock.patch.dict(os.environ, {"REELBOX_HTTP_TIMEOUT": "0"}):
            self.assertEqual(api.run_command([], {}), ("done\n", "", 0))

    def test_two_runs_never_overlap(self):
        """id: ADR-0004"""
        tmp = self.stub_command("")
        log = tmp / "log"
        (tmp / "reelbox").write_text(
            f"#!/bin/sh\necho start >> {log}\nsleep 0.5\necho end >> {log}\n"
        )
        threads = [
            threading.Thread(target=api.run_command, args=([], {})) for _ in range(3)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(log.read_text().split(), ["start", "end"] * 3)

    def test_the_http_answer_for_a_timeout_matches_the_contract(self):
        """id: ADR-0004"""
        self.stub_command("echo started\nsleep 30\n")
        httpd = api.make_server("127.0.0.1", 0)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        host, port = httpd.server_address[:2]
        request = urllib.request.Request(
            f"http://{host}:{port}/doctor",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with mock.patch.dict(os.environ, {"REELBOX_HTTP_TIMEOUT": "1"}):
            with urllib.request.urlopen(request, timeout=20) as response:
                status = response.status
                payload = json.load(response)
        self.assertEqual(status, 200)
        self.assertEqual(payload["exit_code"], 124)
        self.assertIn("time limit", payload["stderr"])
        self.assertEqual(
            validate_response(load_spec(), "/doctor", "post", "200", payload), []
        )

    def test_a_wrong_limit_gives_a_500_error_body(self):
        """id: ADR-0004"""
        self.stub_command("echo ok\n")
        httpd = api.make_server("127.0.0.1", 0)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        host, port = httpd.server_address[:2]
        request = urllib.request.Request(
            f"http://{host}:{port}/doctor",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with mock.patch.dict(os.environ, {"REELBOX_HTTP_TIMEOUT": "soon"}):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(request, timeout=20)
        self.assertEqual(caught.exception.code, 500)
        self.assertEqual(json.load(caught.exception)["error"], "internal")
