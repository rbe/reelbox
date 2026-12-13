import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock


def load_release():
    path = Path(__file__).resolve().parents[1] / "scripts" / "yt_dlp_release.py"
    spec = importlib.util.spec_from_file_location("yt_dlp_release", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def release_files(yanked=False):
    return [{"filename": "yt_dlp.whl", "yanked": yanked}]


RELEASES = {
    "2026.10.21": release_files(),
    "2026.11.23": release_files(),
    "2026.12.6": release_files(),
    "2026.12.12": release_files(),
    "2026.12.13.dev0": release_files(),
    "2026.12.14rc1": release_files(),
    "2026.12.15a1": release_files(),
    "2026.12.16b2": release_files(),
    "2026.12.17": release_files(yanked=True),
    "2026.12.18": [],
}


class YtDlpReleaseTests(unittest.TestCase):
    def setUp(self):
        self.release = load_release()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "Containerfile").write_text(
            '#   make build ARGS="--build-arg YT_DLP_VERSION=2026.10.21"\n'
            "ARG YT_DLP_CHANNEL=stable\n"
            "ARG YT_DLP_VERSION=2026.10.21\n"
        )
        (self.root / "README.md").write_text("pinned at **2026.10.21** here\n")
        self.feed = self.root / "pypi.json"
        self.feed.write_text(json.dumps({"releases": RELEASES}))

    def test_newest_stable_skips_dev_alpha_beta_rc_and_yanked(self):
        """id: ADR-0006"""
        self.assertEqual(self.release.newest_stable(RELEASES), "2026.12.12")

    def test_newest_stable_orders_numbers_not_text(self):
        """id: ADR-0006"""
        releases = {"2026.9.1": release_files(), "2026.10.2": release_files()}
        self.assertEqual(self.release.newest_stable(releases), "2026.10.2")

    def test_newest_stable_fails_without_a_stable_release(self):
        """id: ADR-0006"""
        with self.assertRaises(ValueError):
            self.release.newest_stable({"2026.12.1.dev0": release_files()})

    def test_newer_release_names_the_version_above_the_pin(self):
        """id: ADR-0006"""
        found = self.release.newer_release(
            self.feed.as_uri(), self.root / "Containerfile"
        )
        self.assertEqual(found, "2026.12.12")

    def test_newer_release_is_empty_when_the_pin_is_current(self):
        """id: ADR-0006"""
        containerfile = self.root / "Containerfile"
        containerfile.write_text("ARG YT_DLP_VERSION=2026.12.12\n")
        self.assertEqual(
            self.release.newer_release(self.feed.as_uri(), containerfile), ""
        )

    def test_bump_pin_rewrites_each_file_that_names_the_pin(self):
        """id: ADR-0006"""
        old = self.release.bump_pin(self.root, "2026.12.12")
        self.assertEqual(old, "2026.10.21")
        text = (self.root / "Containerfile").read_text()
        self.assertIn("ARG YT_DLP_VERSION=2026.12.12\n", text)
        self.assertIn('YT_DLP_VERSION=2026.12.12"', text)
        self.assertNotIn("2026.10.21", text)
        self.assertIn("**2026.12.12**", (self.root / "README.md").read_text())

    def test_bump_pin_refuses_an_unstable_version(self):
        """id: ADR-0006"""
        with self.assertRaises(ValueError):
            self.release.bump_pin(self.root, "2026.12.13.dev0")

    def test_pinned_version_fails_without_the_pin_line(self):
        """id: ADR-0006"""
        empty = self.root / "Empty"
        empty.write_text("FROM scratch\n")
        with self.assertRaises(ValueError):
            self.release.pinned_version(empty)

    def test_main_prints_the_newest_release_and_bumps(self):
        """id: ADR-0006"""
        with mock.patch.object(Path, "cwd", return_value=self.root):
            with mock.patch("builtins.print") as printed:
                self.assertEqual(self.release.main(["newest", self.feed.as_uri()]), 0)
                printed.assert_called_with("2026.12.12")
                self.assertEqual(self.release.main(["bump", "2026.12.12"]), 0)
                printed.assert_called_with("2026.10.21")
                self.assertEqual(self.release.main(["other"]), 2)
