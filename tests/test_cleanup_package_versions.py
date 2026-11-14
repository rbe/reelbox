import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


def load_cleanup():
    path = Path(__file__).resolve().parents[1] / "scripts" / "cleanup_package_versions.py"
    spec = importlib.util.spec_from_file_location("cleanup_package_versions", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cleanup = load_cleanup()


def version(version_id, created_at, tags):
    return cleanup.PackageVersion(version_id, created_at, tags)


class CleanupPlanTests(unittest.TestCase):
    def test_one_version_deletes_nothing(self):
        versions = [version(1, "2024-01-01T00:00:00Z", ["1.0.0-4"])]
        plan = cleanup.plan_cleanup(versions, "1.0.0-4")
        self.assertEqual(plan.delete_ids, [])
        self.assertEqual([item.id for item in plan.keep], [1])

    def test_two_versions_delete_nothing(self):
        versions = [
            version(1, "2024-01-01T00:00:00Z", ["1.0.0-4", "latest"]),
            version(2, "2024-02-01T00:00:00Z", ["1.0.0-5"]),
        ]
        plan = cleanup.plan_cleanup(versions, "1.0.0-5")
        self.assertEqual(plan.delete_ids, [])
        self.assertEqual(sorted(item.id for item in plan.keep), [1, 2])

    def test_keeps_current_and_one_former(self):
        versions = [
            version(1, "2024-01-01T00:00:00Z", ["1.0.0-1"]),
            version(2, "2024-02-01T00:00:00Z", ["1.0.0-2"]),
            version(3, "2024-03-01T00:00:00Z", ["1.0.0-3"]),
            version(4, "2024-04-01T00:00:00Z", ["1.0.0-4"]),
            version(5, "2024-05-01T00:00:00Z", ["1.0.0-5", "latest"]),
        ]
        plan = cleanup.plan_cleanup(versions, "1.0.0-5")
        self.assertEqual([item.id for item in plan.keep], [5, 4])
        self.assertEqual(plan.delete_ids, [1, 2, 3])
        self.assertEqual(len(plan.keep), 2)
        self.assertNotIn(5, plan.delete_ids)
        self.assertNotIn(4, plan.delete_ids)

    def test_former_is_the_most_recent_other_version(self):
        versions = [
            version(1, "2024-01-01T00:00:00Z", ["1.0.0-1"]),
            version(5, "2024-05-01T00:00:00Z", ["1.0.0-9", "latest"]),
            version(9, "2024-06-01T00:00:00Z", ["1.0.0-10"]),
            version(3, "2024-03-01T00:00:00Z", ["1.0.0-3"]),
        ]
        plan = cleanup.plan_cleanup(versions, "1.0.0-9")
        self.assertEqual([item.id for item in plan.keep], [5, 9])
        self.assertEqual(plan.delete_ids, [1, 3])

    def test_latest_is_not_a_third_version(self):
        versions = [
            version(1, "2024-01-01T00:00:00Z", ["latest"]),
            version(2, "2024-02-01T00:00:00Z", ["1.0.0-2"]),
            version(3, "2024-03-01T00:00:00Z", ["1.0.0-3", "latest"]),
        ]
        plan = cleanup.plan_cleanup(versions, "1.0.0-3")
        self.assertEqual(len(plan.keep), 2)
        self.assertEqual([item.id for item in plan.keep], [3, 2])
        self.assertEqual(plan.delete_ids, [1])
        self.assertNotIn(1, [item.id for item in plan.keep])
        tagged = [item for item in versions if "1.0.0-3" in item.tags]
        self.assertEqual(len(tagged), 1)
        self.assertIn("latest", tagged[0].tags)

    def test_waits_until_latest_moves_before_deleting(self):
        versions = [
            version(1, "2024-01-01T00:00:00Z", ["1.0.0-1"]),
            version(2, "2024-02-01T00:00:00Z", ["1.0.0-2", "latest"]),
            version(3, "2024-03-01T00:00:00Z", ["1.0.0-3"]),
        ]
        with self.assertRaises(cleanup.NotReady):
            cleanup.plan_cleanup(versions, "1.0.0-3")

    def test_missing_current_tag_deletes_nothing_until_it_is_listed(self):
        versions = [version(1, "2024-01-01T00:00:00Z", ["1.0.0-1", "latest"])]
        with self.assertRaises(cleanup.NotReady):
            cleanup.plan_cleanup(versions, "1.0.0-2")

    def test_duplicate_current_tag_is_fatal(self):
        versions = [
            version(1, "2024-01-01T00:00:00Z", ["1.0.0-2"]),
            version(2, "2024-02-01T00:00:00Z", ["1.0.0-2", "latest"]),
        ]
        with self.assertRaises(cleanup.FatalCleanup):
            cleanup.plan_cleanup(versions, "1.0.0-2")

    def test_equal_timestamps_keep_the_higher_id_as_former(self):
        versions = [
            version(1, "2024-02-01T00:00:00Z", ["1.0.0-1"]),
            version(2, "2024-02-01T00:00:00Z", ["1.0.0-2"]),
            version(3, "2024-03-01T00:00:00Z", ["1.0.0-3", "latest"]),
        ]
        plan = cleanup.plan_cleanup(versions, "1.0.0-3")
        self.assertEqual([item.id for item in plan.keep], [3, 2])
        self.assertEqual(plan.delete_ids, [1])

    def test_retries_until_the_current_tag_is_listed(self):
        calls = {"n": 0}

        def fetch():
            calls["n"] += 1
            if calls["n"] < 2:
                return [version(1, "2024-01-01T00:00:00Z", ["1.0.0-1"])]
            return [version(2, "2024-02-01T00:00:00Z", ["1.0.0-2"])]

        slept = []
        plan = cleanup.wait_for_plan(fetch, "1.0.0-2", attempts=3, pause=5, sleep=slept.append)
        self.assertEqual(plan.delete_ids, [])
        self.assertEqual([item.id for item in plan.keep], [2])
        self.assertEqual(slept, [5])

    def test_stops_retrying_when_the_tag_is_ambiguous(self):
        slept = []

        def fetch():
            return [
                version(1, "2024-01-01T00:00:00Z", ["1.0.0-2"]),
                version(2, "2024-02-01T00:00:00Z", ["1.0.0-2", "latest"]),
            ]

        with self.assertRaises(cleanup.FatalCleanup):
            cleanup.wait_for_plan(fetch, "1.0.0-2", attempts=3, pause=5, sleep=slept.append)
        self.assertEqual(slept, [])

    def test_gives_up_without_a_plan(self):
        slept = []
        with self.assertRaises(cleanup.NotReady) as caught:
            cleanup.wait_for_plan(lambda: [], "1.0.0-2", attempts=2, pause=1, sleep=slept.append)
        self.assertIn("not listed", str(caught.exception))
        self.assertEqual(slept, [1])


class CleanupApiTests(unittest.TestCase):
    def test_user_and_org_paths(self):
        self.assertEqual(
            cleanup.package_versions_path("User", "rbe", "reelbox"),
            "/users/rbe/packages/container/reelbox/versions",
        )
        self.assertEqual(
            cleanup.package_versions_path("Organization", "rbe", "reelbox"),
            "/orgs/rbe/packages/container/reelbox/versions",
        )

    def test_image_name_is_ghcr(self):
        self.assertEqual(cleanup.parse_image_name("ghcr.io/rbe/reelbox"), ("rbe", "reelbox"))
        with self.assertRaises(cleanup.FatalCleanup):
            cleanup.parse_image_name("docker.io/rbe/reelbox")

    def test_next_link_and_api_host(self):
        header = (
            '<https://api.github.com/users/rbe/packages/container/reelbox/versions?page=2>; rel="next", '
            '<https://api.github.com/users/rbe/packages/container/reelbox/versions?page=5>; rel="last"'
        )
        self.assertEqual(
            cleanup.next_link(header),
            "https://api.github.com/users/rbe/packages/container/reelbox/versions?page=2",
        )
        self.assertIsNone(cleanup.next_link('<https://api.github.com/x>; rel="last"'))
        self.assertIsNone(cleanup.next_link(None))
        cleanup.ensure_api_url(
            "https://api.github.com/users/rbe/packages/container/reelbox/versions",
            "https://api.github.com",
        )
        with self.assertRaises(cleanup.FatalCleanup):
            cleanup.ensure_api_url("https://api.github.com.evil/users/rbe", "https://api.github.com")
        with self.assertRaises(cleanup.FatalCleanup):
            cleanup.ensure_api_url("http://api.github.com/users/rbe", "https://api.github.com")

    def test_parse_version_reads_both_tags_as_one_version(self):
        parsed = cleanup.parse_version(
            {
                "id": 9,
                "name": "sha256:abc",
                "created_at": "2024-05-01T00:00:00Z",
                "metadata": {"container": {"tags": ["1.0.0-9", "latest"]}},
            }
        )
        self.assertEqual(parsed.id, 9)
        self.assertEqual(parsed.tags, ("1.0.0-9", "latest"))


class CleanupCommandTests(unittest.TestCase):
    def run_cleanup(self, publish_text, token="super-secret-token"):
        script = Path(__file__).resolve().parents[1] / "scripts" / "cleanup_package_versions.py"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        reports = root / "reports"
        reports.mkdir()
        (reports / "publish.txt").write_text(publish_text, encoding="utf-8")
        env = os.environ.copy()
        env["GITHUB_TOKEN"] = token
        env["REPORTS"] = str(reports)
        proc = subprocess.run(
            [sys.executable, str(script)],
            cwd=root,
            env=env,
            text=True,
            capture_output=True,
        )
        report_path = reports / "cleanup-package-versions.txt"
        report = report_path.read_text(encoding="utf-8") if report_path.is_file() else ""
        return proc, report

    def test_refuses_when_publish_did_not_succeed(self):
        for result in ("failed", "skipped", ""):
            with self.subTest(result=result):
                publish = f"result={result}\ntag=1.0.0-4\nimage_name=ghcr.io/rbe/reelbox\n"
                proc, report = self.run_cleanup(publish)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn("deleted nothing", proc.stderr)
                self.assertIn("deleted=0", report)
                self.assertNotIn("super-secret-token", proc.stdout + proc.stderr + report)

    def test_commit_sha_is_a_published_tag(self):
        sha = "a" * 40
        self.assertTrue(cleanup.is_published_tag(sha))
        self.assertTrue(cleanup.is_published_tag("1.2.3-4"))
        for tag in ("edge", "latest", "abc123", "v1.0.0-4", "A" * 40, sha + "-1"):
            self.assertFalse(cleanup.is_published_tag(tag), tag)

    def test_commit_sha_keeps_current_and_one_former(self):
        sha = "b" * 40
        older = "c" * 40
        versions = [
            version(1, "2024-01-01T00:00:00Z", [older]),
            version(2, "2024-02-01T00:00:00Z", ["1.0.0-2"]),
            version(3, "2024-03-01T00:00:00Z", [sha, "latest"]),
        ]
        plan = cleanup.plan_cleanup(versions, sha)
        self.assertEqual([item.id for item in plan.keep], [3, 2])
        self.assertEqual(plan.delete_ids, [1])

    def test_edge_latest_and_short_names_delete_nothing(self):
        for tag in ("edge", "latest", "v1.0.0-4", "abc123"):
            with self.subTest(tag=tag):
                publish = f"result=pushed\ntag={tag}\nimage_name=ghcr.io/rbe/reelbox\n"
                proc, report = self.run_cleanup(publish)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn("deleted nothing", proc.stderr)
                self.assertIn("deleted=0", report)
                self.assertNotIn("super-secret-token", proc.stdout + proc.stderr)

    def test_missing_token_deletes_nothing(self):
        publish = "result=pushed\ntag=1.0.0-4\nimage_name=ghcr.io/rbe/reelbox\n"
        proc, report = self.run_cleanup(publish, token="")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("deleted nothing", proc.stderr)
        self.assertIn("GITHUB_TOKEN is missing", proc.stderr)
        self.assertIn("deleted=0", report)


if __name__ == "__main__":
    unittest.main()
