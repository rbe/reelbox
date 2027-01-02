"""scripts/login-service.sh, which make run calls, with a stand-in for podman."""

import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "login-service.sh"

#: Writes one line for each call that starts a container.
FAKE_PODMAN = """#!/bin/sh
case "$1 $2" in
  "image exists") test -n "$IMAGE_ID" ;;
  "image inspect") echo "$IMAGE_ID" ;;
  "container inspect") test -n "$RUNNING" && echo "$RUNNING" ;;
  "run -d") echo start >> "$CALLS" ;;
  "run --rm") echo link >> "$CALLS"; echo the-link; exit "${LINK_STATUS:-0}" ;;
esac
"""


class LoginScriptTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="reelbox login ")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.write_podman(FAKE_PODMAN)

    def write_podman(self, text):
        podman = self.folder / "podman"
        podman.write_text(text)
        podman.chmod(0o755)

    def start(self, port="8450", **settings):
        """The exit status, the output, and the calls of one run."""
        calls = self.folder / "calls"
        calls.write_text("")
        env = {
            "PATH": f"{self.folder}:{os.environ['PATH']}",
            "CALLS": str(calls),
            "LOGIN_IMAGE": "localhost/orgme-login:local",
            "LOGIN_STATE_DIR": str(self.folder / "state"),
            "IMAGE_ID": "new",
            "RUNNING": "",
            **settings,
        }
        run = subprocess.run(
            ["sh", str(SCRIPT), "reelbox", port, "8450"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        return run.returncode, run.stdout, run.stderr, calls.read_text().split()

    def test_it_starts_the_service_and_names_the_folder_of_reelbox(self):
        """id: ADR-2026-12-23-8ka"""
        folder = f"{self.folder}/state/clients/reelbox\n"
        self.assertEqual(self.start(), (0, folder, "the-link\n", ["start", "link"]))
        mode = stat.S_IMODE((self.folder / "state").stat().st_mode)
        self.assertEqual(mode, 0o700)

    def test_it_starts_again_only_for_a_newer_image(self):
        """id: ADR-2026-12-23-8ka"""
        self.assertEqual(self.start(RUNNING="running new")[3], ["link"])
        self.assertEqual(self.start(RUNNING="running old")[3], ["start", "link"])

    def test_it_starts_nothing_without_the_image_or_on_another_port(self):
        """id: ADR-2026-12-23-8ka"""
        self.assertEqual(self.start(IMAGE_ID=""), (0, "", "", []))
        self.assertEqual(self.start(port="9450"), (0, "", "", []))

    def test_a_failure_stops_make_run(self):
        """id: ADR-2026-12-23-8ka"""
        status, folder, _link, _calls = self.start(LINK_STATUS="1")
        self.assertEqual((status, folder), (1, ""))
        self.write_podman("#!/bin/sh\nexit 125\n")
        self.assertEqual(self.start()[0], 125)
