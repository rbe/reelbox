"""reelbox as the OrgMe subsystem reelbox: health, token, pod mode, jobs, hosts, search."""

import http.client
import json
import os
import re
import socket
import ssl
import stat
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server import api, job_commands, library, subsystem, tools  # noqa: E402
from server.allowed_hosts import (  # noqa: E402
    HostListInvalid,
    host_allowed,
    normalized_hosts,
    read_hosts,
    url_host,
    write_hosts,
)
from server.job_commands import Command  # noqa: E402
from server.jobs import Job, JobQueue, failure_text  # noqa: E402
from server.media_catalog import MAX_MEDIA_PAGE, MediaCatalog  # noqa: E402
from server.media_range import ByteRange  # noqa: E402
from server.tls import certificate_files, server_context  # noqa: E402
from shared.validate_openapi import load_spec, validate_response  # noqa: E402

TOKEN = "f" * 64


def temporary_folder(case: unittest.TestCase) -> Path:
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    return Path(tmp.name)


def write_media(downloads: Path, relative: str, transcript: str | None) -> Path:
    media = downloads / relative
    media.parent.mkdir(parents=True, exist_ok=True)
    media.write_bytes(b"\0")
    if transcript is not None:
        media.with_suffix(".txt").write_text(transcript, encoding="utf-8")
    return media


class TokenTests(unittest.TestCase):
    def test_a_missing_token_file_gets_a_new_token_with_mode_0600(self):
        """id: ADR-2026-12-14-vyu"""
        path = temporary_folder(self) / "data" / "token"
        token = subsystem.read_or_create_token(path)
        self.assertRegex(token, r"^[0-9a-f]{64}$")
        self.assertEqual(path.read_text(), token + "\n")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(subsystem.read_or_create_token(path), token)

    def test_a_token_file_that_others_can_read_stops_the_start(self):
        """id: ADR-2026-12-14-vyu"""
        path = temporary_folder(self) / "token"
        path.write_text("x\n")
        path.chmod(0o644)
        with self.assertRaises(subsystem.TokenFileRefused) as caught:
            subsystem.read_or_create_token(path)
        self.assertIn("0644", str(caught.exception))
        self.assertNotIn("x\n", str(caught.exception))

    def test_the_bearer_header_must_carry_the_token(self):
        """id: ADR-2026-12-14-vyu"""
        self.assertTrue(subsystem.bearer_accepted(f"Bearer {TOKEN}", TOKEN))
        self.assertFalse(subsystem.bearer_accepted(f"Basic {TOKEN}", TOKEN))
        self.assertFalse(subsystem.bearer_accepted("Bearer wrong", TOKEN))
        self.assertFalse(subsystem.bearer_accepted(None, TOKEN))


class FolderTests(unittest.TestCase):
    def test_pod_mode_keeps_every_file_in_the_data_folder(self):
        """id: ADR-2026-12-14-vyu"""
        folders = subsystem.folders_from({"ORGME_SUBSYSTEM_DIR": "/data"})
        self.assertTrue(folders.pod_mode)
        self.assertEqual(folders.downloads, Path("/data/downloads"))
        self.assertEqual(folders.models, Path("/data/models"))
        self.assertEqual(folders.allowed_hosts, Path("/data/allowed-hosts.json"))
        self.assertEqual(folders.tls, Path("/data/tls"))
        self.assertEqual(folders.jar("instagram"), Path("/data/instagram/cookies.txt"))

    def test_the_mac_keeps_the_folders_of_reelbox(self):
        """id: ADR-2026-12-14-vyu"""
        folders = subsystem.folders_from(
            {"HOME": "/h", "DOWNLOADS": "/d", "XDG_CONFIG_HOME": "/c"}
        )
        self.assertFalse(folders.pod_mode)
        self.assertEqual(folders.downloads, Path("/d"))
        self.assertEqual(folders.models, Path("/h/.cache/huggingface/hub"))
        self.assertEqual(folders.allowed_hosts, Path("/c/reelbox/allowed-hosts.json"))
        self.assertIsNone(folders.tls)

    def test_pod_mode_listens_on_the_contract_port(self):
        """id: ADR-2026-12-14-vyu"""
        args = mock.Mock(host="0.0.0.0", port=9999)
        pod = subsystem.folders_from({"ORGME_SUBSYSTEM_DIR": "/data"})
        mac = subsystem.folders_from({"HOME": "/h"})
        self.assertEqual(api.listen_address(args, pod), ("127.0.0.1", 8787))
        self.assertEqual(api.listen_address(args, mac), ("0.0.0.0", 9999))


class AllowedHostTests(unittest.TestCase):
    def test_the_list_is_empty_until_the_owner_adds_a_host(self):
        """id: ADR-2026-12-14-vyu"""
        path = temporary_folder(self) / "allowed-hosts.json"
        self.assertEqual(read_hosts(path), [])
        self.assertEqual(
            write_hosts(path, ["WWW.YouTube.com", "youtu.be", "youtube.com"]),
            ["youtu.be", "youtube.com"],
        )
        self.assertEqual(read_hosts(path), ["youtu.be", "youtube.com"])

    def test_a_save_that_stops_leaves_the_old_list(self):
        """id: ADR-2026-12-14-vyu"""
        path = temporary_folder(self) / "allowed-hosts.json"
        write_hosts(path, ["youtube.com"])
        # A folder at the place of the new file stops the save at its first write.
        (path.parent / "allowed-hosts.json.partial").mkdir()
        with self.assertRaises(OSError):
            write_hosts(path, ["instagram.com"])
        self.assertEqual(read_hosts(path), ["youtube.com"])

    def test_a_save_replaces_the_file_when_the_folder_is_writable(self):
        """id: ADR-2026-12-14-vyu"""
        path = temporary_folder(self) / "allowed-hosts.json"
        write_hosts(path, ["youtube.com"])
        before = path.stat().st_ino
        write_hosts(path, ["instagram.com"])
        self.assertNotEqual(path.stat().st_ino, before)
        self.assertEqual([p.name for p in path.parent.iterdir()], [path.name])

    def test_a_save_writes_in_place_when_the_folder_is_read_only(self):
        """id: ADR-2026-12-23-8ka"""
        path = temporary_folder(self) / "allowed-hosts.json"
        path.write_text('{"hosts": []}', encoding="utf-8")
        before = path.stat().st_ino
        with mock.patch("os.access", return_value=False):
            write_hosts(path, ["youtube.com"])
        self.assertEqual(path.stat().st_ino, before)
        self.assertEqual(read_hosts(path), ["youtube.com"])

    def test_a_damaged_list_is_refused(self):
        """id: ADR-2026-12-14-vyu"""
        path = temporary_folder(self) / "allowed-hosts.json"
        for damaged in (b"", b'{"hosts": ["you', b"\xff"):
            path.write_bytes(damaged)
            with self.assertRaises(HostListInvalid):
                read_hosts(path)

    def test_a_host_with_a_path_or_a_port_is_refused(self):
        """id: ADR-2026-12-14-vyu"""
        for bad in ("youtube.com/x", "youtube.com:443", "localhost", ""):
            with self.assertRaises(HostListInvalid):
                normalized_hosts([bad])

    def test_a_subdomain_of_an_entry_is_allowed(self):
        """id: ADR-2026-12-14-vyu"""
        self.assertTrue(host_allowed("www.instagram.com", ["instagram.com"]))
        self.assertTrue(host_allowed("instagram.com", ["instagram.com"]))
        self.assertFalse(host_allowed("evilinstagram.com", ["instagram.com"]))
        self.assertEqual(
            url_host("https://WWW.Instagram.com/reel/x"), "www.instagram.com"
        )
        self.assertIsNone(url_host("file:///etc/passwd"))


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.downloads = temporary_folder(self)
        write_media(
            self.downloads, "Youtube/ada/Talk one [abc].mp4", "Hello brave new World."
        )
        write_media(self.downloads, "Youtube/ada/Silent [def].mp3", None)
        (self.downloads / "Youtube" / "ada" / "photo.jpg").write_bytes(b"\0")

    def test_media_lists_video_audio_and_images_with_kind_and_transcript_flag(self):
        """id: ADR-2026-12-14-vyu"""
        (self.downloads / "Youtube" / "ada" / "notes.json").write_text("{}")
        items = {
            item["path"]: item for item in MediaCatalog(self.downloads).page()["items"]
        }
        self.assertEqual(
            {path: item["kind"] for path, item in items.items()},
            {
                "Youtube/ada/Talk one [abc].mp4": "video",
                "Youtube/ada/Silent [def].mp3": "audio",
                "Youtube/ada/photo.jpg": "image",
            },
        )
        self.assertTrue(items["Youtube/ada/Talk one [abc].mp4"]["transcript"])
        self.assertEqual(items["Youtube/ada/Talk one [abc].mp4"]["title"], "Talk one")
        self.assertFalse(items["Youtube/ada/Silent [def].mp3"]["transcript"])
        self.assertFalse(items["Youtube/ada/photo.jpg"]["transcript"])

    def test_every_file_of_a_large_folder_is_in_one_of_the_parts(self):
        """id: ADR-2026-12-14-vyu"""
        folder = temporary_folder(self)
        count = MAX_MEDIA_PAGE + 1
        for number in range(count):
            path = folder / f"{number:04}.mp4"
            path.touch()
            os.utime(path, (number, number))
        catalog = MediaCatalog(folder)
        first = catalog.page()
        rest = catalog.page(offset=MAX_MEDIA_PAGE)
        self.assertEqual((first["total"], rest["total"]), (count, count))
        self.assertEqual(first["items"][0]["title"], f"{count - 1:04}")
        self.assertEqual([item["title"] for item in rest["items"]], ["0000"])
        self.assertEqual(len(first["items"]), MAX_MEDIA_PAGE)

    def test_files_of_the_same_time_have_one_order(self):
        """id: ADR-2026-12-14-vyu"""
        folder = temporary_folder(self)
        for name in ("b.mp4", "c.mp4", "a.mp4"):
            (folder / name).touch()
            os.utime(folder / name, (1, 1))
        items = MediaCatalog(folder).page()["items"]
        self.assertEqual([item["title"] for item in items], ["a", "b", "c"])

    def test_a_search_reads_only_the_newest_files(self):
        """id: ADR-2026-12-14-vyu"""
        folder = temporary_folder(self)
        for number in (1, 2):
            os.utime(
                write_media(folder, f"{number}.mp4", "same words"), (number, number)
            )
        with mock.patch.object(library, "MAX_SEARCHED", 1):
            hits = library.search(folder, "words")
        self.assertEqual([hit["title"] for hit in hits], ["2"])

    def test_a_transcript_search_skips_images(self):
        """id: ADR-2026-12-14-vyu"""
        kinds = frozenset({"video", "audio"})
        files = library.downloaded_files(self.downloads, kinds)
        paths = [path.name for path in files]
        self.assertEqual(sorted(paths), ["Silent [def].mp3", "Talk one [abc].mp4"])

    def test_search_finds_every_word_and_links_the_downloads_page(self):
        """id: ADR-2026-12-14-vyu"""
        hits = library.search(self.downloads, "world HELLO")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["title"], "Talk one")
        self.assertIn("Hello brave new World.", hits[0]["text"])
        self.assertEqual(
            hits[0]["href"], "downloads?path=Youtube/ada/Talk%20one%20%5Babc%5D.mp4"
        )
        self.assertEqual(library.search(self.downloads, "hello moon"), [])
        self.assertEqual(library.search(self.downloads, "  "), [])

    def test_search_finds_the_title_of_a_file_without_transcript(self):
        """id: ADR-2026-12-14-vyu"""
        hits = library.search(self.downloads, "silent")
        self.assertEqual(
            hits,
            [
                {
                    "title": "Silent",
                    "text": "Youtube/ada/Silent [def].mp3",
                    "href": "downloads?path=Youtube/ada/Silent%20%5Bdef%5D.mp3",
                }
            ],
        )
        titles = [hit["title"] for hit in library.search(self.downloads, "photo")]
        self.assertEqual(titles, ["photo"])
        both = library.search(self.downloads, "talk brave")
        self.assertEqual([hit["title"] for hit in both], ["Talk one"])
        self.assertIn("brave", both[0]["text"])

    def test_a_file_route_names_only_a_downloaded_file(self):
        """id: ADR-2026-12-14-vyu"""
        self.assertEqual(
            library.downloaded_file(self.downloads, "Youtube/ada/photo.jpg").name,
            "photo.jpg",
        )
        self.assertEqual(
            library.downloaded_file(
                self.downloads, "Youtube/ada/Talk one [abc].txt"
            ).name,
            "Talk one [abc].txt",
        )
        (self.downloads / "Youtube" / "ada" / "notes.txt").write_text("x")
        with self.assertRaises(library.PathRefused):
            library.downloaded_file(self.downloads, "Youtube/ada/notes.txt")
        with self.assertRaises(library.PathRefused):
            library.downloaded_file(
                self.downloads, "Youtube/ada/Talk one [abc].info.json"
            )
        with self.assertRaises(FileNotFoundError):
            library.downloaded_file(self.downloads, "Youtube/ada/gone.mp4")
        with self.assertRaises(library.PathRefused):
            library.downloaded_file(self.downloads, "../x.mp4")

    def test_the_timeline_lists_the_files_of_the_days_by_download_day(self):
        """id: ADR-2026-12-14-vyu"""
        days = {
            "Youtube/ada/Talk one [abc].mp4": datetime(2026, 12, 15, 9, 30),
            "Youtube/ada/Silent [def].mp3": datetime(2026, 12, 14, 23, 59),
            "Youtube/ada/photo.jpg": datetime(2026, 12, 10, 12, 0),
        }
        for relative, moment in days.items():
            stamp = moment.timestamp()
            os.utime(self.downloads / relative, (stamp, stamp))
        items = library.timeline(self.downloads, date(2026, 12, 14), date(2026, 12, 15))
        self.assertEqual(
            [(item["date"], item["title"]) for item in items],
            [("2026-12-15", "Talk one"), ("2026-12-14", "Silent")],
        )
        self.assertEqual(
            items[0]["href"], "downloads?path=Youtube/ada/Talk%20one%20%5Babc%5D.mp4"
        )
        self.assertEqual(
            library.timeline(self.downloads, date(2026, 12, 1), date(2026, 12, 9)), []
        )

    def test_a_path_outside_the_downloads_folder_is_refused(self):
        """id: ADR-2026-12-14-vyu"""
        for bad in ("../x.mp4", "/etc/passwd", "", "a/../../x"):
            with self.assertRaises(library.PathRefused):
                library.relative_media(self.downloads, bad)
        outside = temporary_folder(self) / "x.mp4"
        outside.write_bytes(b"\0")
        (self.downloads / "link.mp4").symlink_to(outside)
        with self.assertRaises(library.PathRefused):
            library.relative_media(self.downloads, "link.mp4")

    def test_the_offered_models_say_whether_their_weights_are_here(self):
        """id: ADR-2026-12-14-vyu"""
        models = library.model_list(temporary_folder(self))
        self.assertEqual([m["name"] for m in models], list(library.OFFERED_MODELS))
        self.assertFalse(any(m["present"] for m in models))


class VanishingFileTests(unittest.TestCase):
    """yt-dlp removes a file while a request reads the downloads folder."""

    def setUp(self):
        self.downloads = temporary_folder(self)
        write_media(self.downloads, "a/stays.mp4", "words")

    def vanishing(self, name: str, after_first_status: bool):
        real = Path.stat

        def stat_of(path, *args, **kwargs):
            if path.name == name and not after_first_status:
                path.unlink(missing_ok=True)
            info = real(path, *args, **kwargs)
            if path.name == name:
                path.unlink(missing_ok=True)
            return info

        return mock.patch.object(Path, "stat", stat_of)

    def listed(self, name: str, after_first_status: bool) -> dict:
        today = date.today()
        found = {}
        calls = {
            "media": lambda: MediaCatalog(self.downloads).page()["items"],
            "timeline": lambda: library.timeline(self.downloads, today, today),
        }
        for key, call in calls.items():
            write_media(self.downloads, f"a/{name}", None)
            with self.vanishing(name, after_first_status):
                found[key] = [item["title"] for item in call()]
        return found

    def test_a_file_is_read_once_when_it_is_listed(self):
        """id: ADR-2026-12-14-vyu"""
        for titles in self.listed("part.mp4", True).values():
            self.assertEqual(sorted(titles), ["part", "stays"])

    def test_a_file_that_is_gone_is_not_listed(self):
        """id: ADR-2026-12-14-vyu"""
        for titles in self.listed("part.mp4", False).values():
            self.assertEqual(titles, ["stays"])

    def test_the_export_leaves_out_a_transcript_that_is_gone(self):
        """id: ADR-2026-12-14-vyu"""
        with self.vanishing("stays.txt", True):
            record = library.export_record(self.downloads, "a/stays.mp4")
        self.assertEqual(
            [item["name"] for item in record["files"]], ["stays.mp4", "stays.txt"]
        )

    def test_the_search_takes_a_transcript_that_is_gone_as_empty(self):
        """id: ADR-2026-12-14-vyu"""
        gone = mock.patch.object(Path, "read_text", side_effect=FileNotFoundError)
        with gone:
            self.assertEqual(library.search(self.downloads, "words"), [])


class JobCommandTests(unittest.TestCase):
    def test_a_pod_download_writes_into_the_data_folder_with_a_copy_of_the_jar(self):
        """id: ADR-2026-12-14-vyu"""
        data = temporary_folder(self)
        folders = subsystem.pod_folders(data)
        jar = folders.jar("instagram")
        jar.parent.mkdir(parents=True)
        jar.write_text("# Netscape HTTP Cookie File\n")
        command = job_commands.pod_download(
            folders, "https://www.instagram.com/reel/x/"
        )
        self.addCleanup(command.remove_cleanup)
        output = command.argv[command.argv.index("--output") + 1]
        self.assertTrue(
            output.startswith(str(data / "downloads") + "/%(extractor_key)s/")
        )
        self.assertIn(str(data / "downloads/instagram/.archive.txt"), command.argv)
        copy = Path(command.argv[command.argv.index("--cookies") + 1])
        self.assertNotEqual(copy, jar)
        self.assertEqual(copy.read_text(), jar.read_text())
        self.assertEqual(command.argv[-2:], ["--", "https://www.instagram.com/reel/x/"])
        command.remove_cleanup()
        self.assertFalse(copy.exists())
        self.assertTrue(jar.exists())

    def test_a_pod_download_from_youtube_uses_the_youtube_archive(self):
        """id: ADR-2026-12-14-vyu"""
        folders = subsystem.pod_folders(temporary_folder(self))
        command = job_commands.pod_download(folders, "https://youtu.be/aaaaaaaaaaa")
        archive = folders.downloads / "youtube" / ".archive.txt"
        self.assertIn(str(archive), command.argv)
        other = job_commands.pod_download(folders, "https://vimeo.com/1")
        self.assertNotIn("--download-archive", other.argv)

    def test_a_pod_transcript_never_downloads_a_model(self):
        """id: ADR-0005"""
        folders = subsystem.pod_folders(Path("/data"))
        command = job_commands.pod_transcribe(
            folders, Path("/data/downloads/a.mp4"), "small", None, False
        )
        self.assertIn("--no-download", command.argv)
        self.assertEqual(command.env["REELBOX_WHISPER_ALLOW_DOWNLOAD"], "0")
        self.assertEqual(command.env["HF_HUB_CACHE"], "/data/models")

    def test_only_the_model_job_may_download_a_model(self):
        """id: ADR-2026-12-14-vyu"""
        folders = subsystem.pod_folders(temporary_folder(self))
        command = job_commands.pod_model(folders, "small")
        self.assertEqual(command.argv[2:], ["--fetch-model", "--model", "small"])
        self.assertEqual(command.env["REELBOX_WHISPER_ALLOW_DOWNLOAD"], "1")

    def test_the_mac_runs_reelbox_with_the_container_path(self):
        """id: ADR-2026-12-14-vyu"""
        command = job_commands.host_transcribe("Youtube/a.mp4", None, "de", True)
        self.assertEqual(
            command.argv[1:],
            [
                "transcribe",
                "--no-download",
                "--language",
                "de",
                "--force",
                "--",
                "/downloads/Youtube/a.mp4",
            ],
        )
        self.assertEqual(
            job_commands.host_model("small").argv[1:],
            ["transcribe", "--fetch-model", "--model", "small"],
        )


class JobTests(unittest.TestCase):
    def test_download_lines_move_the_progress(self):
        """id: ADR-2026-12-14-vyu"""
        job = Job(kind="download", title="u", command=Command(argv=["true"]))
        job.read_line("[download]  42.5% of 10.00MiB at 1.00MiB/s")
        self.assertAlmostEqual(job.progress, 0.425)
        job.finish(0)
        self.assertEqual(
            (job.state, job.progress, job.result), ("done", 1.0, {"exit_code": 0})
        )

    def test_transcript_lines_move_the_progress_by_file(self):
        """id: ADR-2026-12-14-vyu"""
        job = Job(kind="transcribe", title="t", command=Command(argv=["true"]))
        job.read_line("transcribing 2 file(s) with Whisper small")
        job.read_line("wrote downloads/a.txt")
        self.assertEqual(job.progress, 0.5)

    def test_a_failed_job_names_its_exit_code_and_last_line(self):
        """id: ADR-2026-12-14-vyu"""
        job = Job(kind="download", title="u", command=Command(argv=["true"]))
        job.read_line("ERROR: Unsupported URL")
        job.finish(1)
        self.assertEqual(job.state, "failed")
        self.assertEqual(
            job.error,
            "The command ended with exit code 1. The last line was: ERROR: Unsupported URL",
        )
        self.assertIn("time limit", failure_text(124, []))

    def test_a_job_that_cannot_start_fails_and_the_next_job_runs(self):
        """id: ADR-2026-12-14-vyu"""
        jobs = JobQueue(timeout=lambda: None)
        with mock.patch("builtins.print"):
            broken = jobs.add(
                Job(kind="model", title="m", command=Command(argv=["true", "\0"]))
            )
            good = jobs.add(
                Job(kind="model", title="m", command=Command(argv=["true"]))
            )
            for _ in range(100):
                if good.state == "done":
                    break
                time.sleep(0.05)
        self.assertEqual((broken.state, good.state), ("failed", "done"))
        self.assertIn("ValueError", broken.error)
        self.assertNotIn("null byte", broken.error)


class PodApiTests(unittest.TestCase):
    """The HTTPS API in pod mode, with a token."""

    def setUp(self):
        self.data = temporary_folder(self)
        self.folders = subsystem.pod_folders(self.data)
        cert, key = certificate_files(self.data / "tls")
        self.service = api.Service(self.folders, TOKEN)
        httpd = api.make_server("127.0.0.1", 0, server_context(cert, key), self.service)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        host, port = httpd.server_address[:2]
        self.base = f"https://{host}:{port}"
        self.client = ssl.create_default_context(cafile=str(cert))
        self.spec = load_spec()

    def call(self, method, path, body=None, token=TOKEN):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            self.base + path, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(
                request, context=self.client, timeout=20
            ) as answer:
                return answer.status, json.load(answer), answer.headers
        except urllib.error.HTTPError as err:
            return err.code, json.load(err), err.headers

    def assert_contract(self, path, method, status, payload):
        self.assertEqual(
            validate_response(self.spec, path, method, status, payload), []
        )

    def wait_for(self, job_id):
        for _ in range(100):
            status, payload, _ = self.call("GET", f"/jobs/{job_id}")
            if payload["state"] in ("done", "failed"):
                return payload
            time.sleep(0.05)
        self.fail("the job did not end")

    def test_every_route_needs_the_token(self):
        """id: ADR-2026-12-14-vyu"""
        status, payload, headers = self.call("GET", "/health", token=None)
        self.assertEqual(status, 401)
        self.assertEqual(headers["WWW-Authenticate"], "Bearer")
        self.assert_contract("/health", "get", 401, payload)
        status, _payload, _ = self.call("GET", "/health", token="wrong")
        self.assertEqual(status, 401)
        status, payload, _ = self.call("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(
            payload,
            {
                "name": "reelbox",
                "version": subsystem.program_version(),
                "contract": 4,
                "search": True,
                "timeline": True,
                "export": True,
                "tools": True,
            },
        )
        self.assertNotIn(TOKEN, json.dumps(payload))

    def test_the_tools_answer_the_contract(self):
        """id: ADR-2026-12-14-vyu"""
        status, payload, _ = self.call("GET", "/tools")
        self.assertEqual(status, 200)
        self.assert_contract("/tools", "get", 200, payload)
        names = [tool["name"] for tool in payload["tools"]]
        self.assertEqual(len(names), len(set(names)))
        external = [tool["name"] for tool in payload["tools"] if tool["external"]]
        self.assertEqual(external, ["download", "sync_instagram", "sync_youtube"])
        status, _payload, _ = self.call("GET", "/tools", token=None)
        self.assertEqual(status, 401)

    def test_each_tool_names_a_route_and_its_arguments(self):
        """id: ADR-2026-12-14-vyu"""
        for tool in tools.TOOLS:
            with self.subTest(tool=tool["name"]):
                operation = self.spec["paths"][tool["path"]][tool["method"].lower()]
                accepted = self.accepted_arguments(tool, operation)
                given = set(tool["input"]["properties"])
                self.assertLessEqual(given, accepted)
                required = set(tool["input"].get("required", []))
                self.assertLessEqual(required, given)
                for part in tool["path"].split("/"):
                    if part.startswith("{"):
                        self.assertIn(part.strip("{}"), required)

    def accepted_arguments(self, tool, operation):
        """The names a route takes: path and query parameters, or the body."""
        names = {p["name"] for p in operation.get("parameters", [])}
        names |= {
            part.strip("{}") for part in tool["path"].split("/") if part.startswith("{")
        }
        body = operation.get("requestBody")
        if body:
            ref = body["content"]["application/json"]["schema"]["$ref"]
            schema = self.spec["components"]["schemas"][ref.rsplit("/", 1)[1]]
            names |= set(schema["properties"])
        return names

    def test_a_sync_tool_names_its_host_because_no_argument_does(self):
        """id: ADR-2026-12-14-vyu"""
        hosts = {tool["name"]: tool["hosts"] for tool in tools.TOOLS if "hosts" in tool}
        self.assertEqual(
            hosts,
            {"sync_instagram": ["instagram.com"], "sync_youtube": ["youtube.com"]},
        )

    def test_a_tool_of_kind_read_does_not_post(self):
        """id: ADR-2026-12-14-vyu"""
        for tool in tools.TOOLS:
            if tool["kind"] == "read":
                self.assertEqual(tool["method"], "GET", tool["name"])
            else:
                self.assertNotEqual(tool["method"], "GET", tool["name"])

    def test_the_command_routes_are_not_served_in_pod_mode(self):
        """id: ADR-2026-12-14-vyu"""
        status, payload, _ = self.call("POST", "/doctor", {})
        self.assertEqual(status, 404)
        self.assertIn("Pod mode does not serve", payload["error"])

    def test_a_download_needs_an_allowed_host(self):
        """id: ADR-2026-12-14-vyu"""
        status, payload, _ = self.call(
            "POST", "/jobs/download", {"url": "https://www.youtube.com/watch?v=x"}
        )
        self.assertEqual(status, 403)
        self.assertIn("www.youtube.com", payload["error"])
        self.assert_contract("/jobs/download", "post", 403, payload)
        status, payload, _ = self.call(
            "POST", "/jobs/download", {"url": "ftp://youtube.com/x"}
        )
        self.assertEqual(status, 400)
        self.assertEqual(self.service.jobs.bodies(), [])

    def test_a_damaged_host_list_answers_an_error_until_the_owner_deletes_it(self):
        """id: ADR-2026-12-14-vyu"""
        route = "/settings/allowed-hosts"
        self.folders.allowed_hosts.write_text("", encoding="utf-8")
        status, payload, _ = self.call("GET", route)
        self.assertEqual(status, 500)
        self.assertIn("Delete the file allowed-hosts.json", payload["error"])
        self.assert_contract(route, "get", 500, payload)
        status, payload, _ = self.call(
            "POST", "/jobs/download", {"url": "https://www.youtube.com/watch?v=x"}
        )
        self.assertEqual(status, 500)
        self.assert_contract("/jobs/download", "post", 500, payload)
        self.assertEqual(self.service.jobs.bodies(), [])
        self.folders.allowed_hosts.unlink()
        self.assertEqual(self.call("GET", route)[:2], (200, {"hosts": []}))

    def test_a_download_of_an_allowed_host_is_a_job(self):
        """id: ADR-2026-12-14-vyu"""
        status, payload, _ = self.call(
            "PUT", "/settings/allowed-hosts", {"hosts": ["youtube.com"]}
        )
        self.assertEqual((status, payload), (200, {"hosts": ["youtube.com"]}))
        fake = Command(argv=["sh", "-c", "echo '[download]  50.0% of 1MiB'; echo done"])
        with mock.patch.object(
            job_commands, "pod_download", return_value=fake
        ) as build:
            status, payload, _ = self.call(
                "POST", "/jobs/download", {"url": "https://www.youtube.com/watch?v=x"}
            )
        self.assertEqual(status, 202)
        self.assert_contract("/jobs/download", "post", 202, payload)
        build.assert_called_once_with(self.folders, "https://www.youtube.com/watch?v=x")
        job = self.wait_for(payload["id"])
        self.assert_contract("/jobs/{id}", "get", 200, job)
        self.assertEqual(
            (job["state"], job["progress"], job["result"]),
            ("done", 1.0, {"exit_code": 0}),
        )
        self.assertEqual(job["log"], ["[download]  50.0% of 1MiB", "done"])
        status, listing, _ = self.call("GET", "/jobs")
        self.assertEqual([item["id"] for item in listing["jobs"]], [payload["id"]])
        self.assert_contract("/jobs", "get", 200, listing)

    def test_an_unknown_job_is_404(self):
        """id: ADR-2026-12-14-vyu"""
        status, payload, _ = self.call("GET", "/jobs/" + "0" * 32)
        self.assertEqual(status, 404)
        self.assert_contract("/jobs/{id}", "get", 404, payload)
        status, _payload, _ = self.call("GET", "/jobs/{id}")
        self.assertEqual(status, 404)

    def test_a_transcript_job_takes_a_media_file_of_the_downloads_folder(self):
        """id: ADR-2026-12-14-vyu"""
        write_media(self.folders.downloads, "a/b [x].mp4", None)
        status, _payload, _ = self.call(
            "POST", "/jobs/transcribe", {"path": "../token"}
        )
        self.assertEqual(status, 400)
        status, _payload, _ = self.call(
            "POST", "/jobs/transcribe", {"path": "a/missing.mp4"}
        )
        self.assertEqual(status, 404)
        fake = Command(
            argv=[
                "sh",
                "-c",
                "echo 'transcribing 1 file(s) with Whisper small'; echo 'wrote downloads/a/b [x].txt'",
            ]
        )
        with mock.patch.object(job_commands, "pod_transcribe", return_value=fake):
            status, payload, _ = self.call(
                "POST", "/jobs/transcribe", {"path": "a/b [x].mp4", "model": "small"}
            )
        self.assertEqual(status, 202)
        job = self.wait_for(payload["id"])
        self.assertEqual(
            (job["kind"], job["title"], job["state"]),
            ("transcribe", "a/b [x].mp4", "done"),
        )

    def fetch_bytes(self, path, headers):
        request = urllib.request.Request(
            self.base + path,
            headers={"Authorization": f"Bearer {TOKEN}", **headers},
        )
        try:
            with urllib.request.urlopen(
                request, context=self.client, timeout=20
            ) as answer:
                return answer.status, answer.read(), answer.headers
        except urllib.error.HTTPError as err:
            return err.code, err.read(), err.headers

    def test_the_file_route_sends_the_bytes_and_one_asked_range(self):
        """id: ADR-2026-12-14-vyu"""
        clip = self.folders.downloads / "a" / "Clip [x].mp4"
        clip.parent.mkdir(parents=True)
        clip.write_bytes(bytes(range(10)))
        path = "/media/file?path=a%2FClip%20%5Bx%5D.mp4"
        status, body, headers = self.fetch_bytes(path, {})
        self.assertEqual((status, body), (200, bytes(range(10))))
        self.assertEqual(headers["Content-Type"], "video/mp4")
        self.assertEqual(headers["Accept-Ranges"], "bytes")
        status, body, headers = self.fetch_bytes(path, {"Range": "bytes=2-4"})
        self.assertEqual((status, body), (206, bytes([2, 3, 4])))
        self.assertEqual(headers["Content-Range"], "bytes 2-4/10")
        status, body, headers = self.fetch_bytes(path, {"Range": "bytes=20-"})
        self.assertEqual(status, 416)
        self.assertEqual(headers["Content-Range"], "bytes */10")
        self.assert_contract("/media/file", "get", 416, json.loads(body))
        status, body, _ = self.fetch_bytes(path, {"Authorization": "Bearer wrong"})
        self.assertEqual(status, 401)
        status, _body, _ = self.fetch_bytes("/media/file?path=..%2Fx.mp4", {})
        self.assertEqual(status, 400)
        status, _body, _ = self.fetch_bytes("/media/file?path=a%2Fgone.mp4", {})
        self.assertEqual(status, 404)

    def test_the_export_route_gives_the_file_and_its_transcripts(self):
        """id: ADR-2026-12-14-vyu"""
        media = write_media(self.folders.downloads, "a/Talk [x].mp4", "Ein Satz.")
        media.with_suffix(".vtt").write_text("WEBVTT\n", encoding="utf-8")
        status, payload, _ = self.call("GET", "/export?path=a%2FTalk%20%5Bx%5D.mp4")
        self.assertEqual(status, 200)
        self.assert_contract("/export", "get", 200, payload)
        self.assertEqual(payload["title"], "Talk")
        self.assertEqual(
            [(item["name"], item["size"]) for item in payload["files"]],
            [("Talk [x].mp4", 1), ("Talk [x].txt", 9), ("Talk [x].vtt", 7)],
        )
        status, body, headers = self.fetch_bytes(payload["files"][1]["href"], {})
        self.assertEqual((status, body), (200, "Ein Satz.".encode()))
        self.assertEqual(headers["Content-Type"], "text/plain; charset=utf-8")
        for query, expected in (
            ("", 400),
            ("?path=..%2Fx.mp4", 400),
            ("?path=a%2FTalk%20%5Bx%5D.txt", 400),
            ("?path=a%2Fgone.mp4", 404),
        ):
            status, payload, _ = self.call("GET", f"/export{query}")
            self.assertEqual(status, expected, query)
            self.assert_contract("/export", "get", expected, payload)

    def export_of(self, info: str | None, name="Talk [x].mp4") -> dict:
        media = write_media(self.folders.downloads, f"a/{name}", "Ein Satz.")
        if info is not None:
            media.with_suffix(".info.json").write_text(info, encoding="utf-8")
        path = urllib.parse.quote(f"a/{name}", safe="")
        status, payload, _ = self.call("GET", f"/export?path={path}")
        self.assertEqual(status, 200)
        self.assert_contract("/export", "get", 200, payload)
        return payload

    def test_the_export_names_the_media_file_of_a_transcript(self):
        """id: ADR-2026-12-14-vyu"""
        files = self.export_of(None)["files"]
        self.assertNotIn("transcriptOf", files[0])
        self.assertEqual(files[1]["transcriptOf"], "Talk [x].mp4")

    def test_the_text_beside_an_image_is_no_transcript(self):
        """id: ADR-2026-12-14-vyu"""
        files = self.export_of(None, name="Photo [x].jpg")["files"]
        self.assertEqual([item["name"] for item in files], ["Photo [x].jpg"])

    def test_the_export_names_the_origin_that_yt_dlp_recorded(self):
        """id: ADR-2026-12-14-vyu"""
        info = {
            "webpage_url": "https://www.youtube.com/watch?v=x",
            "uploader": "Anna  Beispiel",
            "timestamp": 1772352000,
            "upload_date": "20260301",
            "http_headers": {"Cookie": "secret"},
        }
        self.assertEqual(
            self.export_of(json.dumps(info))["origin"],
            {
                "url": "https://www.youtube.com/watch?v=x",
                "author": "Anna Beispiel",
                "published": "2026-03-01T08:00:00Z",
            },
        )

    def test_the_export_leaves_out_what_is_not_known(self):
        """id: ADR-2026-12-14-vyu"""
        day = {"upload_date": "20260301", "timestamp": None, "uploader": " "}
        self.assertEqual(
            self.export_of(json.dumps(day))["origin"], {"published": "2026-03-01"}
        )
        unusable = (
            None,
            "{",
            "[]",
            json.dumps({"webpage_url": "file:///etc/passwd"}),
            json.dumps({"webpage_url": "https://anna:geheim@example.org/x"}),
            json.dumps({"webpage_url": "https://[broken"}),
            json.dumps({"upload_date": "20261399", "timestamp": 1e30}),
        )
        for number, info in enumerate(unusable):
            self.assertNotIn("origin", self.export_of(info, name=f"{number} [x].mp4"))

    def test_the_timeline_route_takes_two_days(self):
        """id: ADR-2026-12-14-vyu"""
        write_media(self.folders.downloads, "a/Talk [x].mp4", None)
        today = date.today().isoformat()
        status, payload, _ = self.call("GET", f"/timeline?from={today}&to={today}")
        self.assertEqual(status, 200)
        self.assert_contract("/timeline", "get", 200, payload)
        self.assertEqual([item["title"] for item in payload["items"]], ["Talk"])
        for query in (
            f"from={today}",
            f"from=15.12.2026&to={today}",
            f"from=20261215&to={today}",
            "from=2026-12-15&to=2026-12-14",
        ):
            status, payload, _ = self.call("GET", f"/timeline?{query}")
            self.assertEqual(status, 400, query)
            self.assert_contract("/timeline", "get", 400, payload)

    def test_media_answers_the_kinds_the_part_and_the_one_file_that_a_query_names(self):
        """id: ADR-2026-12-14-vyu"""
        for number, name in enumerate(("a.jpg", "b.mp3", "c.mp4")):
            os.utime(write_media(self.folders.downloads, name, None), (number, number))
        for query, names, total in (
            ("", ["c.mp4", "b.mp3", "a.jpg"], 3),
            ("?kind=video&kind=audio", ["c.mp4", "b.mp3"], 2),
            ("?offset=1&limit=1", ["b.mp3"], 3),
            ("?offset=9", [], 3),
            ("?q=B", ["b.mp3"], 1),
            ("?q=b&kind=video", [], 0),
            ("?path=a.jpg", ["a.jpg"], 1),
            ("?path=gone.mp4", [], 0),
            ("?path=notes.json", [], 0),
        ):
            status, payload, _ = self.call("GET", f"/media{query}")
            self.assertEqual(status, 200, query)
            self.assert_contract("/media", "get", 200, payload)
            paths = [item["path"] for item in payload["items"]]
            self.assertEqual((paths, payload["total"]), (names, total), query)

    def test_media_refuses_a_query_outside_the_contract(self):
        """id: ADR-2026-12-14-vyu"""
        for query in (
            "limit=0",
            "limit=2001",
            "offset=-1",
            "offset=x",
            "offset=",
            "limit=",
            "kind=text",
            "kind=",
            "path=..%2Fx.mp4",
            "path=",
            "q=",
            "q=%20",
            f"q={'a' * 201}",
        ):
            status, payload, _ = self.call("GET", f"/media?{query}")
            self.assertEqual(status, 400, query)
            self.assert_contract("/media", "get", 400, payload)

    def test_media_transcript_and_search_answer_the_contract(self):
        """id: ADR-2026-12-14-vyu"""
        write_media(self.folders.downloads, "a/Talk [x].mp4", "Ein Satz über Bäume.")
        status, payload, _ = self.call("GET", "/media")
        self.assertEqual(status, 200)
        self.assert_contract("/media", "get", 200, payload)
        self.assertEqual(payload["total"], 1)
        status, payload, _ = self.call(
            "GET", "/transcripts/text?path=a%2FTalk%20%5Bx%5D.mp4"
        )
        self.assertEqual((status, payload["text"]), (200, "Ein Satz über Bäume."))
        self.assert_contract("/transcripts/text", "get", 200, payload)
        status, payload, _ = self.call("GET", "/search?q=b%C3%A4ume")
        self.assertEqual((status, len(payload["hits"])), (200, 1))
        self.assert_contract("/search", "get", 200, payload)
        status, payload, _ = self.call("GET", "/search?q=")
        self.assertEqual(status, 400)
        status, payload, _ = self.call("GET", "/models")
        self.assertEqual(status, 200)
        self.assert_contract("/models", "get", 200, payload)

    def send_raw(self, request: bytes) -> tuple[bytes, bool]:
        """Every byte that the server answers, and True when it closed the connection."""
        host, port = self.base.removeprefix("https://").split(":")
        received = b""
        with socket.create_connection((host, int(port)), timeout=6) as plain:
            with self.client.wrap_socket(plain, server_hostname=host) as tls:
                tls.sendall(request)
                try:
                    while chunk := tls.recv(65536):
                        received += chunk
                except TimeoutError:
                    return received, False
        return received, True

    def test_an_unread_body_is_never_the_next_request(self):
        """id: ADR-2026-12-14-vyu"""
        auth = f"Authorization: Bearer {TOKEN}\r\n"
        inner = f"GET /health HTTP/1.1\r\nHost: x\r\n{auth}\r\n".encode()
        length = f"Content-Length: {len(inner)}\r\n"
        plain = "Content-Type: text/plain\r\n" + length
        cases = {
            "401": ("POST /jobs/download", plain, 401),
            "404": ("POST /nothing", auth + plain, 404),
            "405": ("POST /health", auth + plain, 405),
            "query": ("POST /jobs/model?a=1", auth + plain, 400),
            "content type": ("POST /jobs/model", auth + plain, 400),
            "GET": ("GET /health", auth + length, 200),
            "PATCH": ("PATCH /health", auth + length, 405),
            "too large": (
                "POST /jobs/model",
                auth + f"Content-Length: {api.MAX_BODY + 1}\r\n",
                400,
            ),
            "chunked": (
                "POST /jobs/model",
                auth + "Transfer-Encoding: chunked\r\n",
                None,
            ),
            "two lengths": (
                "GET /health",
                auth + "Content-Length: 0\r\n" + length,
                200,
            ),
        }
        for name, (line, headers, status) in cases.items():
            with self.subTest(name):
                head = f"{line} HTTP/1.1\r\nHost: x\r\n{headers}\r\n".encode()
                answer, closed = self.send_raw(head + inner)
                self.assertEqual(answer.count(b"HTTP/1.1 "), 1, answer)
                self.assertTrue(closed)
                self.assertIn(b"Connection: close", answer)
                if status:
                    self.assertTrue(answer.startswith(f"HTTP/1.1 {status}".encode()))

    def test_requests_that_are_read_whole_share_one_connection(self):
        """id: ADR-2026-12-14-vyu"""
        host, port = self.base.removeprefix("https://").split(":")
        link = http.client.HTTPSConnection(
            host, int(port), context=self.client, timeout=20
        )
        self.addCleanup(link.close)
        auth = {"Authorization": f"Bearer {TOKEN}"}
        json_type = {**auth, "Content-Type": "application/json"}
        calls = [
            ("PUT", "/settings/allowed-hosts", '{"hosts": []}', json_type),
            ("POST", "/jobs/download", '{"url": "ftp://x"}', json_type),
            ("GET", "/health", None, auth),
        ]
        sockets = []
        for method, path, body, headers in calls:
            link.request(method, path, body, headers)
            answer = link.getresponse()
            answer.read()
            self.assertIsNone(answer.headers["Connection"], path)
            sockets.append(link.sock)
        self.assertEqual(len(set(sockets)), 1)

    def test_a_file_that_shrinks_ends_the_connection(self):
        """id: ADR-2026-12-14-vyu"""
        write_media(self.folders.downloads, "a/clip.mp4", None)
        request = (
            "GET /media/file?path=a%2Fclip.mp4 HTTP/1.1\r\nHost: x\r\n"
            f"Authorization: Bearer {TOKEN}\r\n\r\n"
        ).encode()
        with mock.patch.object(
            api, "requested_range", return_value=ByteRange(0, 9, 10)
        ):
            answer, closed = self.send_raw(request)
        self.assertIn(b"Content-Length: 10", answer)
        self.assertTrue(closed)

    def test_an_unexpected_error_answers_500(self):
        """id: ADR-2026-12-14-vyu"""
        with (
            mock.patch.object(MediaCatalog, "page", side_effect=OSError("/private")),
            mock.patch("builtins.print") as log,
        ):
            status, payload, _ = self.call("GET", "/media")
        self.assertEqual((status, payload["code"]), (500, "internal"))
        self.assertEqual(sorted(payload), ["code", "error"])
        self.assertNotIn("/private", payload["error"] + str(log.call_args))

    def test_an_error_after_the_headers_only_closes_the_connection(self):
        """id: ADR-2026-12-14-vyu"""
        write_media(self.folders.downloads, "a/clip.mp4", None)
        request = (
            "GET /media/file?path=a%2Fclip.mp4 HTTP/1.1\r\nHost: x\r\n"
            f"Authorization: Bearer {TOKEN}\r\n\r\n"
        ).encode()
        with (
            mock.patch.object(api.Handler, "copy_part", side_effect=OSError("gone")),
            mock.patch("builtins.print"),
        ):
            answer, closed = self.send_raw(request)
        self.assertEqual(answer.count(b"HTTP/1.1 "), 1, answer)
        self.assertTrue(closed)

    def test_a_name_that_is_too_long_is_404(self):
        """id: ADR-2026-12-14-vyu"""
        # The kernel reads the length of a name only below a folder that exists.
        self.folders.downloads.mkdir(parents=True, exist_ok=True)
        long = "a" * 300
        for route in ("/transcripts/text", "/export", "/media/file"):
            with self.subTest(route):
                status, payload, _ = self.call("GET", f"{route}?path={long}.mp4")
                self.assertEqual((status, payload["code"]), (404, "not_found"))
        status, _payload, _ = self.call(
            "POST", "/jobs/transcribe", {"path": f"{long}.mp4"}
        )
        self.assertEqual(status, 404)
        status, payload, _ = self.call("GET", f"/media?path={long}.mp4")
        self.assertEqual(
            (status, payload), (200, {"items": [], "total": 0, "unread": 0})
        )

    def test_a_control_character_in_a_program_argument_is_400(self):
        """id: ADR-2026-12-14-vyu"""
        for path, body in (
            ("/jobs/download", {"url": "https://youtube.com/a\0"}),
            ("/jobs/transcribe", {"path": "a.mp4", "model": "small\0"}),
            ("/jobs/transcribe", {"path": "a.mp4", "language": "d\ne"}),
        ):
            with self.subTest(body=body):
                status, payload, _ = self.call("POST", path, body)
                self.assertEqual(status, 400)
                self.assertIn("control character", payload["error"])
        self.assertEqual(self.service.jobs.bodies(), [])


class UiPackageTests(unittest.TestCase):
    def test_the_ui_package_ships_each_file_that_its_pages_import(self) -> None:
        """id: ADR-2026-12-14-vyu"""
        shipped = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        pages = ROOT / "ui" / "src"
        outside = set()
        for source in pages.rglob("*.ts*"):
            text = source.read_text(encoding="utf-8")
            for target in re.findall(r'from "(\.[^"]+)"', text):
                path = (source.parent / target).resolve()
                if not path.is_relative_to(pages):
                    outside.add(f"{path.relative_to(ROOT).as_posix()}.ts")
        self.assertIn("shared/types.ts", outside)
        self.assertLessEqual(outside, set(shipped["files"]))


class EntrypointTests(unittest.TestCase):
    def entrypoint(self):
        import importlib.util

        path = ROOT / "server" / "image" / "entrypoint.py"
        spec = importlib.util.spec_from_file_location("reelbox_entrypoint_api", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_the_image_serves_the_api_on_port(self):
        """id: ADR-2026-12-23-8ka"""
        self.assertEqual(
            self.entrypoint().api_command({"PORT": "8080"})[1:],
            ["-m", "server", "--host", "0.0.0.0", "--port", "8080"],
        )

    def test_the_image_serves_the_api_in_pod_mode_with_orgme_subsystem_dir(self):
        """id: ADR-2026-12-14-vyu"""
        module = self.entrypoint()
        self.assertIsNone(module.api_command({}))
        self.assertIsNone(module.api_command({"ORGME_SUBSYSTEM_DIR": " "}))
        self.assertEqual(
            module.api_command({"ORGME_SUBSYSTEM_DIR": "/data", "PORT": "8080"})[1:],
            ["-m", "server"],
        )


class FetchModelTests(unittest.TestCase):
    def test_fetch_model_downloads_only_a_missing_model(self):
        """id: ADR-2026-12-14-vyu"""
        transcriber = library.transcriber()
        models = temporary_folder(self)
        with (
            mock.patch.object(transcriber, "snapshot_directory", return_value=None),
            mock.patch.object(transcriber, "prepare_model_dir") as prepare,
        ):
            self.assertEqual(
                transcriber.fetch_model("small", models, stdout=mock.Mock()), 0
            )
        prepare.assert_called_once_with("small", models, allow_download=True)
        with (
            mock.patch.object(transcriber, "snapshot_directory", return_value=models),
            mock.patch.object(transcriber, "prepare_model_dir") as prepare,
        ):
            transcriber.fetch_model("small", models, stdout=mock.Mock())
        prepare.assert_not_called()


class TokenFromEnvironmentTests(unittest.TestCase):
    def test_without_orgme_token_file_there_is_no_token(self):
        """id: ADR-2026-12-14-vyu"""
        self.assertEqual(subsystem.token_from({}), "")
        path = temporary_folder(self) / "token"
        with mock.patch.dict(os.environ, {}):
            self.assertRegex(
                subsystem.token_from({"ORGME_TOKEN_FILE": str(path)}), r"^[0-9a-f]{64}$"
            )


if __name__ == "__main__":
    unittest.main()
