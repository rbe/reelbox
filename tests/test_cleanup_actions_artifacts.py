import importlib.util
import os
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path


def load_cleanup():
    path = Path(__file__).resolve().parents[1] / "scripts" / "cleanup_actions_artifacts.py"
    spec = importlib.util.spec_from_file_location("cleanup_actions_artifacts", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cleanup = load_cleanup()
NOW = datetime(2026, 11, 13, 16, 0, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)


def artifact(artifact_id, name, created_at, run_id):
    return cleanup.ActionArtifact(artifact_id, name, created_at, run_id)


class SelectDeletionTests(unittest.TestCase):
    def test_deletes_old_image_and_pydeps(self):
        old = NOW - timedelta(days=11)
        chosen = cleanup.select_deletions(
            [
                artifact(1, "image", old, 10),
                artifact(2, "pydeps", old + timedelta(minutes=1), 10),
                artifact(3, "report", old, 10),
                artifact(4, "run-setup", old, 10),
            ],
            now=NOW,
            current_run_id=99,
            max_age=HOUR,
        )
        self.assertEqual([item.id for item in chosen], [1, 2])

    def test_keeps_the_current_run(self):
        old = NOW - timedelta(days=2)
        chosen = cleanup.select_deletions(
            [artifact(7, "image", old, 99), artifact(8, "pydeps", old, 99)],
            now=NOW,
            current_run_id=99,
            max_age=HOUR,
        )
        self.assertEqual(chosen, [])

    def test_keeps_a_young_archive_from_another_run(self):
        recent = NOW - timedelta(minutes=10)
        chosen = cleanup.select_deletions(
            [artifact(5, "image", recent, 40)],
            now=NOW,
            current_run_id=99,
            max_age=HOUR,
        )
        self.assertEqual(chosen, [])

    def test_deletes_oldest_first(self):
        older = NOW - timedelta(days=3)
        newer = NOW - timedelta(days=1)
        chosen = cleanup.select_deletions(
            [
                artifact(20, "image", newer, 2),
                artifact(10, "pydeps", older, 1),
            ],
            now=NOW,
            current_run_id=99,
            max_age=HOUR,
        )
        self.assertEqual([item.id for item in chosen], [10, 20])

    def test_an_hour_old_archive_is_deleted(self):
        boundary = NOW - HOUR
        chosen = cleanup.select_deletions(
            [artifact(6, "image", boundary, 40)],
            now=NOW,
            current_run_id=99,
            max_age=HOUR,
        )
        self.assertEqual([item.id for item in chosen], [6])


class MainGuardTests(unittest.TestCase):
    def test_missing_token_deletes_nothing(self):
        env = os.environ.copy()
        env.pop("GITHUB_TOKEN", None)
        env["GITHUB_REPOSITORY"] = "rbe/reelbox"
        result = subprocess.run(
            [sys.executable, "scripts/cleanup_actions_artifacts.py"],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("deleted nothing", result.stderr)
        self.assertNotIn("api.github.com", result.stderr + result.stdout)
