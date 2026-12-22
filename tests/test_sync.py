"""The sync of saved posts: what it reads, its command, its login, and its counts."""

import json
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server import api, job_commands, saved_posts, subsystem  # noqa: E402
from server.allowed_hosts import write_hosts  # noqa: E402
from server.cookie_jar import JarRefused, check_login  # noqa: E402
from server.job_commands import Command  # noqa: E402
from server.saved_posts import SyncRefused, saved_list  # noqa: E402
from server.sync_job import SyncJob  # noqa: E402
from shared.validate_openapi import load_spec, validate_instance  # noqa: E402

NOW = 1_800_000_000
PLAYLIST = "PL0123456789abc"


def cookie_line(domain: str, name: str, expiry: int = 0) -> str:
    return "\t".join([domain, "TRUE", "/", "TRUE", str(expiry), name, "EXAMPLE"])


def write_jar(jar: Path, lines: list[str], mode: int = 0o600) -> Path:
    jar.parent.mkdir(parents=True, exist_ok=True)
    jar.write_text("# Netscape HTTP Cookie File\n" + "\n".join(lines) + "\n")
    jar.chmod(mode)
    return jar


def instagram_cookies(expiry: int = 0) -> list[str]:
    return [
        "#HttpOnly_" + cookie_line(".instagram.com", "sessionid", expiry),
        cookie_line(".instagram.com", "csrftoken"),
        cookie_line(".instagram.com", "ds_user_id"),
    ]


class FolderCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folders = subsystem.pod_folders(Path(tmp.name))


class SavedListTests(unittest.TestCase):
    def test_instagram_takes_the_saved_feed_with_videos_and_photos(self):
        """id: ADR-2026-12-14-vyu"""
        saved = saved_list({"source": "instagram", "username": "@ada"})
        self.assertEqual(saved.url, "https://www.instagram.com/ada/saved/")
        self.assertIn("instagramsaved:include=all", saved.options)
        self.assertEqual((saved.limit, saved.needs_login), (50, True))
        self.assertTrue(
            saved.output.startswith(
                "instagram/%(playlist_id)s/Posts by %(channel|unknown)s/"
            )
        )
        self.assertNotIn("list_name", saved.output)

    def test_a_collection_is_part_of_the_address_and_of_the_folder(self):
        """id: ADR-0003"""
        saved = saved_list(
            {"source": "instagram", "username": "ada", "collection": "Rad & Tour"}
        )
        self.assertTrue(saved.url.endswith("/saved/?collection=Rad%20%26%20Tour"))
        self.assertIn("/%(list_name)s/%(playlist_title)s/", saved.output)

    def test_youtube_takes_watch_later_liked_an_id_or_an_address(self):
        """id: ADR-2026-12-14-vyu"""
        address = f"https://www.youtube.com/watch?v=x&list={PLAYLIST}"
        expected = {
            "watch-later": ("WL", "watch-later", True),
            "liked": ("LL", "liked", True),
            PLAYLIST: (PLAYLIST, PLAYLIST, False),
            address: (PLAYLIST, PLAYLIST, False),
        }
        for given, (found, folder, login) in expected.items():
            with self.subTest(playlist=given):
                saved = saved_list({"source": "youtube", "playlist": given})
                self.assertTrue(saved.url.endswith(f"/playlist?list={found}"))
                self.assertTrue(saved.output.startswith(f"youtube/{folder}/videos/"))
                self.assertEqual(saved.needs_login, login)
        self.assertEqual(
            saved_list({"source": "youtube"}).title, "YouTube: watch-later"
        )

    def test_a_request_that_names_no_saved_list_is_refused(self):
        """id: ADR-2026-12-14-vyu"""
        for body in (
            {"source": "instagram"},
            {"source": "instagram", "username": "../ada"},
            {"source": "instagram", "username": ".."},
            {"source": "instagram", "username": "ada", "collection": "a\nb"},
            {"source": "instagram", "username": "ada", "playlist": "liked"},
            {"source": "instagram", "username": "ada", "collection": "\ud800"},
            {"source": "youtube", "username": "ada"},
            {"source": "youtube", "playlist": "https://[x"},
            {"source": "youtube", "playlist": "../x"},
            {"source": "youtube", "playlist": "https://evil.example/?list=WL"},
            {"source": "youtube", "playlist": "https://www.youtube.com/@ada"},
        ):
            with self.subTest(body=body), self.assertRaises(SyncRefused):
                saved_list(body)


class SyncCommandTests(FolderCase):
    def test_a_pod_sync_reads_a_copy_of_the_jar_and_stops_at_its_limit(self):
        """id: ADR-2026-12-14-vyu"""
        jar = write_jar(self.folders.jar("instagram"), instagram_cookies())
        saved = saved_list({"source": "instagram", "username": "ada", "limit": 7})
        command = saved_posts.pod_sync(self.folders, saved)
        self.addCleanup(command.remove_cleanup)
        argv = command.argv
        archive = self.folders.downloads / "instagram" / ".archive.txt"
        self.assertEqual(argv[argv.index("--download-archive") + 1], str(archive))
        self.assertEqual(argv[argv.index("--max-downloads") + 1], "7")
        self.assertEqual(argv[argv.index("--sleep-requests") + 1], "2")
        copy = Path(argv[argv.index("--cookies") + 1])
        self.assertNotEqual(copy, jar)
        self.assertEqual(copy.read_text(), jar.read_text())
        self.assertEqual(argv[-2:], ["--", saved.url])

    def test_a_youtube_sync_knows_the_files_of_earlier_downloads(self):
        """id: ADR-2026-12-14-vyu"""
        folder = self.folders.downloads / "Youtube" / "ada"
        folder.mkdir(parents=True)
        for name in (
            "Talk [aaaaaaaaaaa].mp4",
            "Talk [aaaaaaaaaaa].info.json",
            "Half [bbbbbbbbbbb].mp4.part",
        ):
            (folder / name).write_bytes(b"\0")
        saved = saved_list({"source": "youtube", "playlist": PLAYLIST})
        saved_posts.pod_sync(self.folders, saved)
        saved_posts.pod_sync(self.folders, saved)
        archive = self.folders.downloads / "youtube" / ".archive.txt"
        self.assertEqual(archive.read_text(), "youtube aaaaaaaaaaa\n")

    def test_the_mac_runs_the_saved_commands_of_reelbox(self):
        """id: ADR-2026-12-14-vyu"""
        folders = replace(self.folders, pod_mode=False)
        instagram = saved_posts.host_sync(
            folders, saved_list({"source": "instagram", "username": "ada"})
        )
        self.assertEqual(
            instagram.argv[1:3],
            ["instagram-saved", "https://www.instagram.com/ada/saved/"],
        )
        self.assertEqual(instagram.env, {"INCLUDE": "all"})
        youtube = saved_posts.host_sync(folders, saved_list({"source": "youtube"}))
        self.assertEqual(
            youtube.argv[1:3],
            ["youtube-saved", "https://www.youtube.com/playlist?list=WL"],
        )
        self.assertEqual(youtube.env, {})
        self.assertIn("--max-downloads", youtube.argv)

    def test_the_mac_knows_the_youtube_files_of_earlier_downloads(self):
        """id: ADR-2026-12-14-vyu"""
        folders = replace(self.folders, pod_mode=False)
        video = folders.downloads / "Youtube" / "ada" / "Talk [aaaaaaaaaaa].mp4"
        video.parent.mkdir(parents=True)
        video.write_bytes(b"\0")
        saved_posts.host_sync(folders, saved_list({"source": "youtube"}))
        archive = folders.downloads / "youtube" / ".archive.txt"
        self.assertEqual(archive.read_text(), "youtube aaaaaaaaaaa\n")
        url = "https://youtu.be/aaaaaaaaaaa"
        self.assertEqual(
            job_commands.host_download(folders, url).argv[1:],
            ["download", "--download-archive", "/downloads/youtube/.archive.txt", url],
        )


class LoginTests(FolderCase):
    def refusal(self, provider: str = "instagram") -> str:
        with self.assertRaises(JarRefused) as caught:
            check_login(self.folders.jar(provider), provider, now=NOW)
        self.assertNotIn("EXAMPLE", str(caught.exception))
        return str(caught.exception)

    def test_a_complete_login_is_accepted(self):
        """id: ADR-0001"""
        jar = self.folders.jar("instagram")
        check_login(write_jar(jar, instagram_cookies(NOW + 1)), "instagram", now=NOW)
        check_login(write_jar(jar, instagram_cookies(0)), "instagram", now=NOW)
        youtube = [
            cookie_line(".youtube.com", "LOGIN_INFO"),
            cookie_line(".youtube.com", "__Secure-3PAPISID"),
        ]
        check_login(write_jar(self.folders.jar("youtube"), youtube), "youtube", now=NOW)

    def test_a_missing_an_expired_and_an_open_jar_are_refused(self):
        """id: ADR-0001"""
        jar = self.folders.jar("instagram")
        self.assertIn("login is missing", self.refusal())
        write_jar(jar, instagram_cookies(NOW))
        self.assertIn("has expired", self.refusal())
        write_jar(jar, instagram_cookies(), mode=0o644)
        self.assertIn("mode to 600", self.refusal())

    def test_a_cookie_of_another_site_is_no_login(self):
        """id: ADR-0001"""
        lines = instagram_cookies()[1:]
        lines.append(cookie_line(".notinstagram.com", "sessionid"))
        write_jar(self.folders.jar("instagram"), lines)
        self.assertIn("no cookie sessionid", self.refusal())
        write_jar(self.folders.jar("youtube"), [cookie_line("youtube.com", "SAPISID")])
        self.assertIn("no cookie LOGIN_INFO", self.refusal("youtube"))


class SyncJobTests(unittest.TestCase):
    def job(self, lines: list[str], exit_code: int) -> SyncJob:
        job = SyncJob(kind="sync", title="t", command=Command(argv=["true"]), limit=4)
        for line in lines:
            job.read_line(line)
        job.finish(exit_code)
        spec = load_spec()
        state = {"$ref": "#/components/schemas/JobState"}
        self.assertEqual(validate_instance(spec, state, job.body()), [])
        return job

    def test_the_progress_is_the_share_of_the_limit(self):
        """id: ADR-2026-12-14-vyu"""
        job = SyncJob(kind="sync", title="t", command=Command(argv=["true"]), limit=4)
        job.read_line("[download]  90.0% of 1MiB")
        self.assertIsNone(job.progress)
        job.read_line("[reelbox] new file a")
        self.assertEqual(job.progress, 0.25)

    def test_one_failed_post_does_not_fail_the_sync(self):
        """id: ADR-2026-12-14-vyu"""
        job = self.job(
            [
                "[reelbox] new file a",
                "[download] b: has already been recorded in the archive",
                "[download] Downloading item 3 of N/A",
                "ERROR: [youtube] c: Private video",
                "[download] Finished downloading playlist: My list",
            ],
            1,
        )
        self.assertEqual(job.state, "done")
        self.assertEqual(
            job.result,
            {
                "exit_code": 1,
                "new": 1,
                "skipped": 1,
                "failed": 1,
                "limit_reached": False,
            },
        )

    def test_the_limit_ends_the_sync_as_done(self):
        """id: ADR-2026-12-14-vyu"""
        job = self.job(["[reelbox] new file a"], 101)
        self.assertEqual((job.state, job.result["limit_reached"]), ("done", True))

    def test_a_list_that_was_not_read_fails_and_counts_its_new_files(self):
        """id: ADR-2026-12-14-vyu"""
        job = self.job(["[reelbox] new file a", "ERROR: login required"], 1)
        self.assertEqual((job.state, job.result), ("failed", None))
        self.assertIn("login required", job.error)
        self.assertIn("New files before that: 1.", job.error)
        self.assertIn("time limit", self.job([], 124).error)
        self.assertIn("exit code 2", self.job([], 2).error)

    def test_a_list_that_breaks_after_its_first_page_is_failed(self):
        """id: ADR-2026-12-14-vyu"""
        lines = [
            "[download] Downloading item 1 of N/A",
            "[reelbox] new file a",
            "ERROR: Instagram rejected the saved posts (checkpoint)",
            "[download] Finished downloading playlist: saved videos",
        ]
        job = self.job(lines, 1)
        self.assertEqual((job.state, job.failed), ("failed", 0))
        self.assertIn("checkpoint", job.error)
        lines[0:2] = ["[download] b: has already been recorded in the archive"]
        self.assertEqual(self.job(lines, 1).state, "failed")

    def test_a_refusal_of_reelbox_on_the_mac_is_the_reason(self):
        """id: ADR-2026-12-14-vyu"""
        job = self.job(["Cookie jar not found."], 2)
        self.assertIn("Cookie jar not found.", job.error)

    def test_a_list_whose_posts_all_failed_is_failed(self):
        """id: ADR-2026-12-14-vyu"""
        lines = [
            "[download] Downloading item 1 of N/A",
            "ERROR: blocked",
            "[download] Finished downloading playlist: x",
        ]
        self.assertEqual(self.job(lines, 1).state, "failed")


class SyncRouteTests(FolderCase):
    def setUp(self):
        super().setUp()
        self.service = mock.Mock(folders=self.folders)

    def refused(self, body: dict) -> tuple[int, str]:
        with self.assertRaises(api.ApiError) as caught:
            api.start_sync(self.service, body)
        return caught.exception.status, caught.exception.code

    def test_a_sync_needs_a_list_an_allowed_host_and_a_login(self):
        """id: ADR-2026-12-14-vyu"""
        body = {"source": "instagram", "username": "ada"}
        self.assertEqual(self.refused({"source": "instagram"}), (400, "bad_request"))
        self.assertEqual(self.refused(body), (403, "host_not_allowed"))
        write_hosts(self.folders.allowed_hosts, ["instagram.com"])
        self.assertEqual(self.refused(body), (409, "login_missing"))
        write_jar(self.folders.jar("instagram"), instagram_cookies())
        job = api.start_sync(self.service, body)
        self.addCleanup(job.command.remove_cleanup)
        self.assertEqual((job.kind, job.title), ("sync", "Instagram: ada"))
        self.assertNotIn("EXAMPLE", json.dumps(job.body()))

    def test_a_public_playlist_needs_no_login(self):
        """id: ADR-2026-12-14-vyu"""
        write_hosts(self.folders.allowed_hosts, ["youtube.com"])
        self.assertEqual(self.refused({"source": "youtube"}), (409, "login_missing"))
        job = api.start_sync(self.service, {"source": "youtube", "playlist": PLAYLIST})
        self.assertNotIn("--cookies", job.command.argv)

    def test_the_api_on_the_mac_leaves_the_login_to_reelbox(self):
        """id: ADR-2026-12-14-vyu"""
        folders = subsystem.host_folders(
            {
                "HOME": "/h",
                "XDG_CONFIG_HOME": str(self.folders.data),
                "DOWNLOADS": str(self.folders.downloads),
            }
        )
        write_hosts(folders.allowed_hosts, ["youtube.com"])
        job = api.start_sync(mock.Mock(folders=folders), {"source": "youtube"})
        self.assertEqual(job.command.argv[1], "youtube-saved")
