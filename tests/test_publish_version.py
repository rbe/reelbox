import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SDLC = ROOT / "sdlc.mk"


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
    (repo / "Makefile").write_text(
        "IMAGE ?= ghcr.io/rbe/reelbox\nPACKAGE ?= rbe/reelbox\ninclude " + str(SDLC) + "\n",
        encoding="utf-8",
    )


def project_makefile(repo):
    (repo / "Makefile").write_bytes((ROOT / "Makefile").read_bytes())
    (repo / "sdlc.mk").write_bytes((ROOT / "sdlc.mk").read_bytes())


def head_sha(repo):
    return subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "HEAD"],
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()


def run_make(repo, run, *make_args, github_ref=None, default_branch=None):
    env = os.environ.copy()
    if run is None:
        env.pop("GITHUB_RUN_NUMBER", None)
    else:
        env["GITHUB_RUN_NUMBER"] = run
    env.pop("GITHUB_REF", None)
    env.pop("SDLC_DEFAULT_BRANCH", None)
    if github_ref is not None:
        env["GITHUB_REF"] = github_ref
    if default_branch is not None:
        env["SDLC_DEFAULT_BRANCH"] = default_branch
    return subprocess.run(
        ["make", "-C", str(repo), "--no-print-directory", *make_args],
        env=env,
        text=True,
        capture_output=True,
    )


def run_publish_tag(repo, run):
    return run_make(repo, run, "publish-tag")


def run_version(repo, run, *make_args):
    return run_make(repo, run, "version", *make_args)


class PublishVersionTests(unittest.TestCase):
    def test_strips_v_and_appends_run_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            proc = run_version(repo, "15")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "1.0.0-15\n")
        self.assertFalse(proc.stdout.startswith("v"))
        self.assertNotIn("latest", proc.stdout)
        self.assertNotIn("edge", proc.stdout)

    def test_no_tag_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            proc = run_version(repo, "4")
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")
        self.assertIn("invent a version", proc.stderr)

    def test_ignores_edge_and_sha_tags(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            git(repo, "commit", "--allow-empty", "-m", "later")
            git(repo, "tag", "edge")
            git(repo, "tag", "a" * 40)
            proc = run_version(repo, "8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "1.0.0-8\n")

    def test_nearest_tag_wins_over_an_older_higher_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v2.0.0")
            git(repo, "commit", "--allow-empty", "-m", "later")
            git(repo, "tag", "v1.4.0")
            proc = run_version(repo, "3")
        self.assertEqual(proc.stdout, "1.4.0-3\n")

    def test_ancestor_tag_is_used_when_head_is_untagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            git(repo, "commit", "--allow-empty", "-m", "later")
            git(repo, "tag", "v1.2.0")
            git(repo, "commit", "--allow-empty", "-m", "newer")
            proc = run_version(repo, "9")
        self.assertEqual(proc.stdout, "1.2.0-9\n")

    def test_same_commit_uses_git_describe(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            git(repo, "tag", "v1.0.2")
            described = subprocess.run(
                ["git", "-C", str(repo), "describe", "--tags", "--abbrev=0", "--match", "v[0-9]*"],
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            proc = run_version(repo, "2")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, described[1:] + "-2\n")
        self.assertRegex(described, r"^v1\.0\.[02]$")

    def test_nearer_prerelease_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            git(repo, "commit", "--allow-empty", "-m", "later")
            git(repo, "tag", "v1.2.0-rc.1")
            proc = run_version(repo, "4")
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")
        self.assertIn("invent a version", proc.stderr)
        self.assertIn("v1.2.0-rc.1", proc.stderr)

    def test_incomplete_tags_are_not_versions(self):
        for tag in ("v1.0", "v1.0.0-rc.1", "v01.2.3", "latest", "edge"):
            with self.subTest(tag=tag):
                with tempfile.TemporaryDirectory() as tmp:
                    repo = Path(tmp)
                    init_repo(repo)
                    git(repo, "tag", tag)
                    proc = run_version(repo, "1")
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn("invent a version", proc.stderr)

    def test_missing_or_zero_run_number_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            for run in ("", "0", "01", "sha", "1.0"):
                with self.subTest(run=run):
                    proc = run_version(repo, run)
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertIn("GITHUB_RUN_NUMBER", proc.stderr)

    def test_print_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            proc = run_version(repo, "15", "PRINT=tag")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "v1.0.0\n")

    def test_publish_tag_uses_the_commit_sha_when_no_version_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            project_makefile(repo)
            sha = head_sha(repo)
            proc = run_publish_tag(repo, "")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, sha + "\n")
        self.assertEqual(len(sha), 40)
        self.assertNotIn("-", sha)

    def test_publish_tag_keeps_a_strict_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            project_makefile(repo)
            proc = run_publish_tag(repo, "15")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "1.0.0-15\n")

    def test_publish_tag_refuses_a_nearer_prerelease(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            git(repo, "commit", "--allow-empty", "-m", "later")
            git(repo, "tag", "v1.2.0-rc.1")
            project_makefile(repo)
            proc = run_publish_tag(repo, "4")
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")
        self.assertIn("invent a version", proc.stderr)
        self.assertIn("v1.2.0-rc.1", proc.stderr)

    def test_publish_tag_refuses_a_shallow_clone_without_a_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            origin = Path(tmp) / "origin"
            clone = Path(tmp) / "clone"
            init_repo(origin)
            subprocess.run(
                ["git", "clone", "--depth", "1", "--no-tags", f"file://{origin}", str(clone)],
                check=True,
                text=True,
                capture_output=True,
            )
            project_makefile(clone)
            proc = run_publish_tag(clone, "4")
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")
        self.assertIn("invent a version", proc.stderr)

    def test_shallow_clone_fetches_the_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            origin = Path(tmp) / "origin"
            clone = Path(tmp) / "clone"
            init_repo(origin)
            git(origin, "tag", "v1.0.0")
            subprocess.run(
                ["git", "clone", "--depth", "1", "--no-tags", f"file://{origin}", str(clone)],
                check=True,
                text=True,
                capture_output=True,
            )
            (clone / "Makefile").write_text(
                "IMAGE ?= ghcr.io/rbe/reelbox\nPACKAGE ?= rbe/reelbox\ninclude " + str(SDLC) + "\n",
                encoding="utf-8",
            )
            proc = run_version(clone, "6")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "1.0.0-6\n")

    def test_publish_tags_prints_latest_on_the_default_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            proc = run_make(repo, "15", "publish-tags", github_ref="refs/heads/main", default_branch="main")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "1.0.0-15\nlatest\n")

    def test_publish_tags_skips_latest_off_the_default_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            proc = run_make(repo, "15", "publish-tags", github_ref="refs/heads/feature", default_branch="main")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "1.0.0-15\n")
        self.assertNotIn("latest", proc.stdout)

    def test_publish_tags_prints_latest_when_the_ref_is_unset(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            init_repo(repo)
            git(repo, "tag", "v1.0.0")
            proc = run_make(repo, "15", "publish-tags")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "1.0.0-15\nlatest\n")


if __name__ == "__main__":
    unittest.main()
