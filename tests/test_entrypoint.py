import importlib.util
import os
import tempfile
import unittest
from pathlib import Path


def load_entrypoint():
    path = Path(__file__).resolve().parents[1] / "server" / "image" / "entrypoint.py"
    spec = importlib.util.spec_from_file_location("reelbox_entrypoint", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EntrypointTests(unittest.TestCase):
    def test_docstring_names_both_jars(self):
        """id: ADR-0001"""
        text = load_entrypoint().__doc__ or ""
        self.assertIn("instagram/cookies.txt", text)
        self.assertIn("youtube/cookies.txt", text)
        self.assertIn("~/.local/share/reelbox/instagram/cookies.txt", text)
        self.assertIn("~/.local/share/reelbox/youtube/cookies.txt", text)

    def test_rewrites_the_read_only_cookie_path(self):
        """id: ADR-0001"""
        entry = load_entrypoint()
        argv = entry.rewrite_cookie_args(
            [
                "--cookies",
                "/cookies/cookies.txt",
                "--no-update",
                "https://www.instagram.com/ada/saved/",
            ]
        )
        self.assertEqual(
            argv,
            [
                "--cookies",
                "/tmp/cookies.txt",
                "--no-update",
                "https://www.instagram.com/ada/saved/",
            ],
        )

    def test_leaves_other_cookie_paths_alone(self):
        """id: ADR-0001"""
        entry = load_entrypoint()
        argv = entry.rewrite_cookie_args(
            ["--cookies", "/elsewhere/cookies.txt", "https://example.com/a"]
        )
        self.assertEqual(
            argv, ["--cookies", "/elsewhere/cookies.txt", "https://example.com/a"]
        )

    def test_rewrites_the_equals_form(self):
        """id: ADR-0001"""
        entry = load_entrypoint()
        argv = entry.rewrite_cookie_args(["--cookies=/cookies/cookies.txt"])
        self.assertEqual(argv, ["--cookies=/tmp/cookies.txt"])

    def test_stages_the_jar_only_when_the_command_reads_it(self):
        """id: ADR-0001"""
        entry = load_entrypoint()
        self.assertTrue(
            entry.uses_cookie_mount(
                ["--cookies", "/cookies/cookies.txt", "--no-update"]
            )
        )
        self.assertTrue(entry.uses_cookie_mount(["--cookies=/cookies/cookies.txt"]))
        self.assertFalse(
            entry.uses_cookie_mount(["--no-update", "https://example.com/a"])
        )
        self.assertFalse(
            entry.uses_cookie_mount(["--cookies", "/elsewhere/cookies.txt"])
        )

    def test_cache_directory_follows_xdg_cache_home(self):
        """id: ADR-0002"""
        entry = load_entrypoint()
        previous = os.environ.get("XDG_CACHE_HOME")
        os.environ["XDG_CACHE_HOME"] = "/var/xdg/reelbox/"
        try:
            self.assertEqual(entry.cache_directory(), "/var/xdg/reelbox")
        finally:
            if previous is None:
                os.environ.pop("XDG_CACHE_HOME", None)
            else:
                os.environ["XDG_CACHE_HOME"] = previous
        self.assertEqual(entry.cache_directory(), "/tmp/cache")

    def test_ensure_cache_directory_creates_the_xdg_cache(self):
        """id: ADR-0002"""
        entry = load_entrypoint()
        previous = os.environ.get("XDG_CACHE_HOME")
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "reelbox"
            os.environ["XDG_CACHE_HOME"] = str(cache) + "/"
            try:
                entry.ensure_cache_directory()
            finally:
                if previous is None:
                    os.environ.pop("XDG_CACHE_HOME", None)
                else:
                    os.environ["XDG_CACHE_HOME"] = previous
            self.assertTrue(cache.is_dir())


if __name__ == "__main__":
    unittest.main()
