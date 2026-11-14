import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FAKE_GH = r"""#!/usr/bin/env python3
import json, os, subprocess, sys
args = sys.argv[1:]
log = os.environ.get("GH_FAKE_LOG")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(args) + "\n")
if "-X" in args and "DELETE" in args:
    sys.exit(0)
endpoint = ""
for arg in args:
    if arg.startswith(("users/", "orgs/", "repos/")):
        endpoint = arg.split("?", 1)[0]
        break
fixture = json.load(open(os.environ["GH_FAKE_FIXTURE"], encoding="utf-8"))
if endpoint == "users/rbe":
    payload = fixture["user"]
elif "versions" in endpoint:
    payload = fixture["versions"]
else:
    sys.stderr.write("no fixture for %s\n" % endpoint)
    sys.exit(1)
if "--jq" in args:
    program = args[args.index("--jq") + 1]
    proc = subprocess.run(["jq", "-r", program], input=json.dumps(payload), text=True, capture_output=True)
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    sys.exit(proc.returncode)
sys.stdout.write(json.dumps(payload))
"""


def version(version_id, created_at, tags):
    return {
        "id": version_id,
        "created_at": created_at,
        "metadata": {"container": {"tags": tags}},
    }


class CleanupPlanTests(unittest.TestCase):
    def run_cleanup(self, versions, tag, dry_run="1", user_type="User", image="ghcr.io/rbe/reelbox"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        bindir = root / "bin"
        bindir.mkdir()
        gh = bindir / "gh"
        gh.write_text(FAKE_GH, encoding="utf-8")
        gh.chmod(0o755)
        fixture = root / "fixture.json"
        fixture.write_text(
            json.dumps({"user": {"type": user_type}, "versions": versions}),
            encoding="utf-8",
        )
        log = root / "gh.log"
        (root / "Makefile").write_bytes((ROOT / "Makefile").read_bytes())
        (root / "sdlc.mk").write_bytes((ROOT / "sdlc.mk").read_bytes())
        env = os.environ.copy()
        env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")
        env["GH_FAKE_FIXTURE"] = str(fixture)
        env["GH_FAKE_LOG"] = str(log)
        env["GH_TOKEN"] = "super-secret-token"
        env["PUBLISHED_TAG"] = tag
        if dry_run:
            env["DRY_RUN"] = dry_run
        else:
            env.pop("DRY_RUN", None)
        proc = subprocess.run(
            [
                "make",
                "-C",
                str(root),
                "--no-print-directory",
                f"IMAGE={image}",
                "cleanup-container-versions",
            ],
            env=env,
            text=True,
            capture_output=True,
        )
        text = proc.stdout + proc.stderr
        self.assertNotIn("super-secret-token", text)
        deletes = []
        if log.is_file():
            for line in log.read_text(encoding="utf-8").splitlines():
                args = json.loads(line)
                if "-X" in args and "DELETE" in args:
                    deletes.append(args[-1])
        return proc, deletes

    def test_one_version_deletes_nothing(self):
        proc, deletes = self.run_cleanup(
            [version(1, "2024-01-01T00:00:00Z", ["1.0.0-4"])],
            "1.0.0-4",
            dry_run="",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("status=kept", proc.stdout)
        self.assertIn("deleted=0", proc.stdout)
        self.assertEqual(deletes, [])
        self.assertNotIn("would delete", proc.stdout)

    def test_keeps_current_and_one_former(self):
        proc, deletes = self.run_cleanup(
            [
                version(1, "2024-01-01T00:00:00Z", ["1.0.0-1"]),
                version(2, "2024-02-01T00:00:00Z", ["1.0.0-2"]),
                version(3, "2024-03-01T00:00:00Z", ["1.0.0-3"]),
                version(4, "2024-04-01T00:00:00Z", ["1.0.0-4"]),
                version(5, "2024-05-01T00:00:00Z", ["1.0.0-5", "latest"]),
            ],
            "1.0.0-5",
            dry_run="",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("status=deleted", proc.stdout)
        self.assertIn("kept=2", proc.stdout)
        self.assertIn("deleted=3", proc.stdout)
        self.assertEqual(sorted(deletes), sorted([
            "users/rbe/packages/container/reelbox/versions/1",
            "users/rbe/packages/container/reelbox/versions/2",
            "users/rbe/packages/container/reelbox/versions/3",
        ]))

    def test_commit_sha_keeps_current_and_one_former(self):
        sha = "0123456789abcdef0123456789abcdef01234567"
        proc, deletes = self.run_cleanup(
            [
                version(1, "2024-01-01T00:00:00Z", ["1.0.0-1"]),
                version(2, "2024-02-01T00:00:00Z", ["1.0.0-2"]),
                version(3, "2024-03-01T00:00:00Z", [sha, "latest"]),
            ],
            sha,
            dry_run="",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("status=deleted", proc.stdout)
        self.assertIn("kept=2", proc.stdout)
        self.assertIn("deleted=1", proc.stdout)
        self.assertEqual(
            deletes,
            ["users/rbe/packages/container/reelbox/versions/1"],
        )

    def test_latest_is_not_a_third_version(self):
        proc, deletes = self.run_cleanup(
            [
                version(1, "2024-01-01T00:00:00Z", ["latest"]),
                version(2, "2024-02-01T00:00:00Z", ["1.0.0-2"]),
                version(3, "2024-03-01T00:00:00Z", ["1.0.0-3", "latest"]),
            ],
            "1.0.0-3",
            dry_run="1",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("status=dry-run", proc.stdout)
        self.assertIn("kept=2", proc.stdout)
        self.assertIn("would delete package version 1", proc.stdout)
        self.assertNotIn("would delete package version 2", proc.stdout)
        self.assertNotIn("would delete package version 3", proc.stdout)
        self.assertEqual(deletes, [])

    def test_bad_tag_deletes_nothing(self):
        for tag in ("latest", "edge", "A" * 40, "v1.0.0-4", "abc123"):
            with self.subTest(tag=tag):
                proc, deletes = self.run_cleanup(
                    [version(1, "2024-01-01T00:00:00Z", ["1.0.0-4", "latest"])],
                    tag,
                    dry_run="",
                )
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn("deleted=0", proc.stdout)
                self.assertIn("Refusing to delete", proc.stderr)
                self.assertEqual(deletes, [])

    def test_missing_tag_does_not_invent_one(self):
        proc, deletes = self.run_cleanup(
            [version(1, "2024-01-01T00:00:00Z", ["1.0.0-4", "latest"])],
            "",
            dry_run="",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("deleted=0", proc.stdout)
        self.assertIn("invent a version", proc.stderr)
        self.assertEqual(deletes, [])

    def test_duplicate_current_tag_deletes_nothing(self):
        proc, deletes = self.run_cleanup(
            [
                version(1, "2024-01-01T00:00:00Z", ["1.0.0-2"]),
                version(2, "2024-02-01T00:00:00Z", ["1.0.0-2", "latest"]),
            ],
            "1.0.0-2",
            dry_run="",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("not exactly one package version", proc.stderr)
        self.assertEqual(deletes, [])

    def test_refuses_a_non_ghcr_image(self):
        proc, _deletes = self.run_cleanup(
            [version(1, "2024-01-01T00:00:00Z", ["1.0.0-4"])],
            "1.0.0-4",
            image="docker.io/rbe/reelbox",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("ghcr.io/owner/name", proc.stderr)


if __name__ == "__main__":
    unittest.main()
