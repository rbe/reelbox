import json
import os
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SDLC = ROOT / "sdlc.mk"

FAKE_GH = r"""#!/usr/bin/env python3
import json, os, subprocess, sys
args = sys.argv[1:]
log = os.environ.get("GH_FAKE_LOG")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(args) + "\n")
token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
if os.environ.get("GH_FAKE_REQUIRE_TOKEN") == "1" and not token:
    sys.stderr.write("authentication required\n")
    sys.exit(1)
if "-X" in args and "DELETE" in args:
    sys.exit(0)
endpoint = ""
for arg in args:
    if arg.startswith(("users/", "orgs/", "repos/")):
        endpoint = arg.split("?", 1)[0]
        break
fixture = json.load(open(os.environ["GH_FAKE_FIXTURE"], encoding="utf-8"))
if "artifacts" in endpoint:
    payload = fixture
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


def artifact(artifact_id, name, created_at, run_id):
    return {
        "id": artifact_id,
        "name": name,
        "size_in_bytes": 32,
        "expired": False,
        "created_at": created_at,
        "workflow_run": {"id": run_id},
    }


def stamp(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class SelectDeletionTests(unittest.TestCase):
    def run_cleanup(
        self, artifacts, run_id="99", token="super-secret-token", require_token=False
    ):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        bindir = root / "bin"
        bindir.mkdir()
        gh = bindir / "gh"
        gh.write_text(FAKE_GH, encoding="utf-8")
        gh.chmod(0o755)
        fixture = root / "fixture.json"
        fixture.write_text(json.dumps({"artifacts": artifacts}), encoding="utf-8")
        log = root / "gh.log"
        (root / "Makefile").write_text(
            "IMAGE ?= ghcr.io/rbe/reelbox\nPACKAGE ?= rbe/reelbox\ninclude "
            + str(SDLC)
            + "\n",
            encoding="utf-8",
        )
        env = os.environ.copy()
        env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")
        env["GH_FAKE_FIXTURE"] = str(fixture)
        env["GH_FAKE_LOG"] = str(log)
        env["GITHUB_RUN_ID"] = run_id
        env.pop("GITHUB_TOKEN", None)
        if token:
            env["GH_TOKEN"] = token
        else:
            env.pop("GH_TOKEN", None)
        if require_token:
            env["GH_FAKE_REQUIRE_TOKEN"] = "1"
        proc = subprocess.run(
            [
                "make",
                "-C",
                str(root),
                "--no-print-directory",
                "cleanup-actions-artifacts",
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

    def test_deletes_old_image_and_pydeps(self):
        old = stamp(datetime.now(timezone.utc) - timedelta(days=11))
        proc, deletes = self.run_cleanup(
            [
                artifact(1, "image", old, 10),
                artifact(2, "pydeps", old, 10),
                artifact(4, "run-setup", old, 10),
            ]
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("deleted artifact 1 image", proc.stdout)
        self.assertIn("deleted artifact 2 pydeps", proc.stdout)
        self.assertIn("deleted artifact 4 run-setup", proc.stdout)
        self.assertEqual(len(deletes), 3)

    def test_keeps_report_and_docs(self):
        old = stamp(datetime.now(timezone.utc) - timedelta(days=11))
        proc, deletes = self.run_cleanup(
            [
                artifact(1, "image", old, 10),
                artifact(3, "report", old, 10),
                artifact(6, "docs", old, 10),
            ]
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("deleted artifact 1 image", proc.stdout)
        self.assertNotIn("deleted artifact 3", proc.stdout)
        self.assertNotIn("deleted artifact 6", proc.stdout)
        self.assertEqual(len(deletes), 1)

    def test_keeps_the_current_run(self):
        old = stamp(datetime.now(timezone.utc) - timedelta(days=2))
        proc, deletes = self.run_cleanup(
            [artifact(7, "image", old, 99), artifact(8, "pydeps", old, 99)],
            run_id="99",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("deleted artifact", proc.stdout)
        self.assertEqual(deletes, [])

    def test_keeps_a_young_archive_from_another_run(self):
        recent = stamp(datetime.now(timezone.utc) - timedelta(minutes=10))
        proc, deletes = self.run_cleanup([artifact(5, "image", recent, 40)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("deleted artifact", proc.stdout)
        self.assertEqual(deletes, [])

    def test_missing_token_deletes_nothing(self):
        old = stamp(datetime.now(timezone.utc) - timedelta(days=2))
        proc, deletes = self.run_cleanup(
            [artifact(1, "image", old, 10)],
            token="",
            require_token=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("deleted artifact", proc.stdout)
        self.assertEqual(deletes, [])


if __name__ == "__main__":
    unittest.main()
