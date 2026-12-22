"""The yt-dlp pin stands in one requirements file that Dependabot reads."""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = ROOT / "server" / "image" / "requirements.txt"
PIN_LINE = re.compile(r"yt-dlp\[default,curl-cffi,deno\]==(\d+(?:\.\d+)+)\n")
ANY_VERSION = re.compile(r"\b20\d\d\.\d\d?\.\d\d?\b")


def install_step(containerfile_text):
    """Return the shell script of the RUN step that installs yt-dlp."""
    joined = re.sub(r"\\\n", " ", containerfile_text)
    for line in joined.splitlines():
        if line.startswith("RUN ") and "YT_DLP_CHANNEL" in line:
            return line[len("RUN ") :]
    raise ValueError("Containerfile has no RUN step for yt-dlp.")


def pip_arguments(channel, version):
    """Run the install step with a pip that only prints its arguments."""
    script = install_step((ROOT / "Containerfile").read_text())
    with tempfile.TemporaryDirectory() as folder:
        pip = Path(folder) / "pip"
        pip.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
        pip.chmod(0o755)
        env = {
            "PATH": folder + os.pathsep + os.environ["PATH"],
            "YT_DLP_CHANNEL": channel,
            "YT_DLP_VERSION": version,
        }
        done = subprocess.run(
            ["sh", "-c", script], env=env, capture_output=True, text=True, check=True
        )
    return done.stdout.splitlines()


class YtDlpPinTests(unittest.TestCase):
    def test_the_requirements_file_holds_only_the_pin(self):
        """id: ADR-0006"""
        self.assertRegex(REQUIREMENTS.read_text(), r"\A" + PIN_LINE.pattern + r"\Z")

    def test_no_other_file_states_the_version(self):
        """id: ADR-0006"""
        for name in ("Containerfile", "Makefile", "README.md"):
            with self.subTest(name=name):
                self.assertIsNone(ANY_VERSION.search((ROOT / name).read_text()))

    def test_the_stable_channel_installs_the_requirements_file(self):
        """id: ADR-0006"""
        arguments = pip_arguments("stable", "")
        self.assertEqual(arguments[-2:], ["-r", "/tmp/yt-dlp-requirements.txt"])
        self.assertIn(
            "COPY server/image/requirements.txt /tmp/yt-dlp-requirements.txt\n",
            (ROOT / "Containerfile").read_text(),
        )

    def test_a_build_argument_replaces_the_pin(self):
        """id: ADR-0006"""
        arguments = pip_arguments("stable", "1.2.3")
        self.assertEqual(arguments[-1], "yt-dlp[default,curl-cffi,deno]==1.2.3")
        self.assertNotIn("-r", arguments)

    def test_the_nightly_channel_installs_the_newest_pre_release(self):
        """id: ADR-0006"""
        arguments = pip_arguments("nightly", "")
        self.assertEqual(arguments[-2:], ["--pre", "yt-dlp[default,curl-cffi,deno]"])

    def test_dependabot_watches_only_the_pin(self):
        """id: ADR-0006"""
        text = (ROOT / ".github" / "dependabot.yml").read_text()
        lines = [line.strip() for line in text.splitlines()]
        self.assertEqual(
            [line for line in lines if "package-ecosystem" in line],
            ["- package-ecosystem: pip"],
        )
        self.assertIn("directory: /server/image", lines)
        self.assertIn("interval: daily", lines)
        self.assertIn("open-pull-requests-limit: 1", lines)


if __name__ == "__main__":
    unittest.main()
