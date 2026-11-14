import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


def load_publish_version():
    path = Path(__file__).resolve().parents[1] / "scripts" / "publish_version.py"
    spec = importlib.util.spec_from_file_location("publish_version", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


publish_version = load_publish_version()


def git(repo, *args):
    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=Reelbox Test",
            "-c",
            "user.email=test@example.com",
            *args,
        ],
        check=True,
        text=True,
        capture_output=True,
    )


def init_repo(repo):
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-b", "main")
    git(repo, "commit", "--allow-empty", "-m", "start")


def head_sha(repo):
    result = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        check=True,
        text=True,
        capture_output=True,
    )
    return result.stdout.strip()


class PublishVersionTests(unittest.TestCase):
    def test_strips_v_and_appends_run_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "-a", "v1.0.0", "-m", "v1.0.0")
            published = publish_version.resolve(repo, "15")
        self.assertEqual(published, "1.0.0-15")
        self.assertFalse(published.startswith("v"))
        self.assertNotEqual(published, "latest")
        self.assertNotEqual(published, "edge")

    def test_no_tag_uses_the_commit_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            sha = head_sha(repo)
            self.assertEqual(publish_version.resolve(repo, "4"), sha)
            self.assertEqual(publish_version.resolve(repo, ""), sha)
        self.assertEqual(len(sha), 40)
        self.assertNotIn("-", sha)
        self.assertNotEqual(sha, "0.0.0-4")

    def test_ignores_edge_and_sha_tags(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            git(repo, "commit", "--allow-empty", "-m", "later")
            git(repo, "tag", "edge")
            git(repo, "tag", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
            published = publish_version.resolve(repo, "8")
        self.assertEqual(published, "1.0.0-8")

    def test_nearest_tag_wins_over_an_older_higher_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v2.0.0")
            git(repo, "commit", "--allow-empty", "-m", "later")
            git(repo, "tag", "v1.4.0")
            self.assertEqual(publish_version.resolve(repo, "3"), "1.4.0-3")

    def test_ancestor_tag_is_used_when_head_is_untagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            git(repo, "commit", "--allow-empty", "-m", "later")
            git(repo, "tag", "v1.2.0")
            git(repo, "commit", "--allow-empty", "-m", "newer")
            self.assertEqual(publish_version.resolve(repo, "9"), "1.2.0-9")

    def test_same_commit_keeps_the_highest_semver(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            git(repo, "tag", "v1.0.2")
            self.assertEqual(publish_version.resolve(repo, "2"), "1.0.2-2")

    def test_incomplete_and_prerelease_tags_are_not_versions(self):
        for tag in ("v1.0", "v1.0.0-rc.1", "v01.2.3", "latest", "edge"):
            with self.subTest(tag=tag):
                with tempfile.TemporaryDirectory() as tmp:
                    repo = Path(tmp)
                    init_repo(repo)
                    git(repo, "tag", tag)
                    published = publish_version.resolve(repo, "1")
                    sha = head_sha(repo)
                self.assertEqual(published, sha)
                self.assertNotIn(tag.lstrip("v"), published)

    def test_missing_or_zero_run_number_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            for run in ("", "0", "01", "sha", "1.0"):
                with self.subTest(run=run):
                    with self.assertRaises(publish_version.NoVersion) as caught:
                        publish_version.resolve(repo, run)
                    self.assertIn("GITHUB_RUN_NUMBER", str(caught.exception))

    def test_shallow_clone_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            origin = Path(tmp) / "origin"
            clone = Path(tmp) / "clone"
            init_repo(origin)
            git(origin, "tag", "v1.0.0")
            git(origin, "commit", "--allow-empty", "-m", "later")
            subprocess.run(
                ["git", "clone", "--depth", "1", f"file://{origin}", str(clone)],
                check=True,
                text=True,
                capture_output=True,
            )
            with self.assertRaises(publish_version.NoVersion) as caught:
                publish_version.resolve(clone, "6")
        self.assertIn("shallow", str(caught.exception))

    def test_cli_prints_only_the_tag(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "publish_version.py"
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            env = os.environ.copy()
            env["GITHUB_RUN_NUMBER"] = "15"
            proc = subprocess.run(
                [sys.executable, str(script)],
                cwd=repo,
                env=env,
                text=True,
                capture_output=True,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "1.0.0-15\n")

    def test_cli_prints_the_commit_sha_without_a_tag(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "publish_version.py"
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            sha = head_sha(repo)
            env = os.environ.copy()
            env["GITHUB_RUN_NUMBER"] = "4"
            proc = subprocess.run(
                [sys.executable, str(script)],
                cwd=repo,
                env=env,
                text=True,
                capture_output=True,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, sha + "\n")
        self.assertNotIn("0.0.0", proc.stdout)


if __name__ == "__main__":
    unittest.main()
