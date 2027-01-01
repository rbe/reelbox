"""The index of the downloaded files: titles, creators, search, and changes of the folder."""

import errno
import json
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import threading
import time
import unittest
import unicodedata
from contextlib import closing
from pathlib import Path, PurePosixPath
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server import media_scan  # noqa: E402
from server.job_commands import Command  # noqa: E402
from server.jobs import Job, JobQueue  # noqa: E402
from server.media_catalog import MediaCatalog  # noqa: E402
from server.media_label import MediaLabel, label_of_file, label_of_name  # noqa: E402
from server.media_scan import FolderScan, regular_status  # noqa: E402


def write_post(downloads: Path, name: str, info: object = None) -> Path:
    """A media file, and its info file when info is given."""
    media = downloads / name
    media.parent.mkdir(parents=True, exist_ok=True)
    media.touch()
    if info is not None:
        text = info if isinstance(info, str) else json.dumps(info)
        media.with_suffix(".info.json").write_text(text, encoding="utf-8")
    return media


class CatalogCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.downloads = Path(folder.name)

    def titles(self, catalog: MediaCatalog, **part) -> list[str]:
        return [item["title"] for item in catalog.page(**part)["items"]]


class LabelTests(CatalogCase):
    def label(self, name: str, info: object = None) -> MediaLabel:
        return label_of_file(
            write_post(self.downloads, name, info), PurePosixPath(name)
        )

    def test_the_info_file_gives_the_whole_title_and_the_creator(self):
        """id: ADR-2026-12-14-vyu"""
        label = self.label(
            "youtube/watch-later/videos/A long ti [x].mp4",
            {"title": "A long title", "uploader": "Ada"},
        )
        self.assertEqual((label.title, label.creator), ("A long title", "Ada"))

    def test_a_post_without_a_title_shows_the_first_line_of_its_text(self):
        """id: ADR-2026-12-14-vyu"""
        name = "instagram/me/Posts by ada/saved videos/unknown - x1.mp4"
        text = "✨\n\nBuild  a shelf\nMore"
        info = {"title": "Video by ada", "description": text, "channel": "ada"}
        label = self.label(name, info)
        self.assertEqual((label.title, label.creator), ("Build a shelf", "ada"))

    def test_a_title_that_only_names_the_creator_is_no_title(self):
        """id: ADR-2026-12-14-vyu"""
        info = {"title": "Video by ada", "uploader": "Ada"}
        info["extractor_key"] = "InstagramSaved"
        self.assertEqual(self.label("a/b/Ada - x1.mp4", info).title, "Ada - x1")

    def test_a_real_title_with_the_word_by_stays(self):
        """id: ADR-2026-12-14-vyu"""
        info = {"title": "Story by Story", "description": "Ad", "uploader": "Ada"}
        self.assertEqual(self.label("a.mp4", info).title, "Story by Story")

    def test_half_a_character_does_not_stop_the_answer(self):
        """id: ADR-2026-12-14-vyu"""
        half = "x \ud83d"
        label = self.label("a.mp4", {"title": half, "uploader": half})
        self.assertEqual((label.title, label.creator), ("x ?", "x ?"))

    def test_a_missing_or_damaged_info_file_leaves_the_names_of_the_path(self):
        """id: ADR-2026-12-14-vyu"""
        name = "instagram/me/Posts by ada/saved videos/Ada L - x1.mp4"
        for info in (
            None,
            "{",
            "[]",
            {"title": 7, "uploader": None},
            {"title": "Video by ada", "channel": ["x"], "uploader_id": "ada"},
            "[" * 200_000,
        ):
            label = self.label(name, info)
            self.assertEqual((label.title, label.creator), ("Ada L - x1", "ada"))

    def test_only_a_folder_that_names_a_creator_gives_one(self):
        """id: ADR-2026-12-14-vyu"""
        for name, creator in (
            ("Youtube/Ada/talk [x].mp4", "Ada"),
            ("Youtube/unknown/talk [x].mp4", ""),
            ("youtube/watch-later/videos/talk [x].mp4", ""),
            ("instagram/me/saved/x - 1.mp4", ""),
            ("instagram/me/x - 1.mp4", ""),
            ("instagram/me/Posts by unknown/saved/x - 1.mp4", ""),
            ("talk.mp4", ""),
        ):
            label = label_of_name(PurePosixPath(name))
            self.assertEqual(label.creator, creator, name)


class CatalogTests(CatalogCase):
    def setUp(self):
        super().setUp()
        for number, (name, title, creator) in enumerate(
            (
                ("a.mp4", "Bake bread", "Ada"),
                ("b.mp3", "Bread talk", "Bob"),
                ("c.mp4", "Paint a door", "Ada"),
            )
        ):
            info = {"title": title, "uploader": creator}
            media = write_post(self.downloads, name, info)
            os.utime(media, (number, number))
        index_folder = tempfile.TemporaryDirectory()
        self.addCleanup(index_folder.cleanup)
        self.index_file = Path(index_folder.name) / "reelbox" / "index.sqlite"
        self.catalog = self.opened()

    def opened(self) -> MediaCatalog:
        """A catalog on the index file that knows every file of the folder."""
        catalog = MediaCatalog(self.downloads, self.index_file)
        self.addCleanup(catalog.close)
        self.update(catalog)
        return catalog

    def update(self, catalog: MediaCatalog) -> None:
        """Wait until the folder is compared and each info file is read."""
        with mock.patch("builtins.print"):
            catalog.look_again()
            deadline = time.monotonic() + 5
            while catalog._working and time.monotonic() < deadline:
                time.sleep(0.005)
        self.assertFalse(catalog._working)

    def set_folder_time(self, seconds: int) -> None:
        """A time that is long ago, so the folder is not fresh."""
        os.utime(self.downloads, (seconds, seconds))


class SearchByNameTests(CatalogTests):
    def test_every_word_must_be_in_the_title_the_creator_or_the_file_name(self):
        """id: ADR-2026-12-14-vyu"""
        for name, titles in (
            ("bread", ["Bread talk", "Bake bread"]),
            ("ADA bread", ["Bake bread"]),
            ("c", ["Paint a door"]),
            ("a da bread", ["Bake bread"]),
            ("nothing", []),
            ('"bread" OR', []),
            ("bre*", []),
            ("%", []),
            ("\0", ["Paint a door", "Bread talk", "Bake bread"]),
        ):
            self.assertEqual(self.titles(self.catalog, name=name), titles, name)

    def test_the_part_and_the_total_count_only_the_files_that_match(self):
        """id: ADR-2026-12-14-vyu"""
        part = self.catalog.page(name="bread", offset=1, limit=1)
        titles = [item["title"] for item in part["items"]]
        self.assertEqual((titles, part["total"]), (["Bake bread"], 2))
        video = frozenset({"video"})
        self.assertEqual(self.catalog.page(video, name="bread")["total"], 1)

    def test_the_folder_and_the_channel_find_a_file_with_another_creator(self):
        """id: ADR-2026-12-14-vyu"""
        info = {"title": "Table", "uploader": "Bob", "channel": "bob_builds"}
        write_post(self.downloads, "instagram/me/Posts by shelf_guy/s/1.mp4", info)
        self.update(self.catalog)
        for name in ("shelf_guy", "bob_builds", "bob table"):
            self.assertEqual(self.titles(self.catalog, name=name), ["Table"], name)

    def test_an_umlaut_matches_in_both_of_its_forms(self):
        """id: ADR-2026-12-14-vyu"""
        write_post(self.downloads, unicodedata.normalize("NFD", "Küche.mp4"))
        self.update(self.catalog)
        for form in ("NFC", "NFD"):
            words = unicodedata.normalize(form, "KÜCHE")
            self.assertEqual(self.catalog.page(name=words)["total"], 1, form)


class FolderChangeTests(CatalogTests):
    def test_a_new_a_deleted_and_a_renamed_file_change_the_list(self):
        """id: ADR-2026-12-14-vyu"""
        write_post(self.downloads, "new/d.mp4", {"title": "New"})
        (self.downloads / "c.mp4").unlink()
        (self.downloads / "b.mp3").rename(self.downloads / "e.mp3")
        self.update(self.catalog)
        self.assertEqual(self.titles(self.catalog), ["New", "e", "Bake bread"])
        self.assertEqual(self.catalog.page(name="paint")["total"], 0)

    def test_a_deleted_folder_takes_its_files_with_it(self):
        """id: ADR-2026-12-14-vyu"""
        for name in ("x/y/1.mp4", "x/y/2.mp4"):
            write_post(self.downloads, name)
        self.update(self.catalog)
        self.assertEqual(self.catalog.page()["total"], 5)
        shutil.rmtree(self.downloads / "x")
        self.update(self.catalog)
        self.assertEqual(self.catalog.page()["total"], 3)

    def test_only_a_folder_with_another_time_is_listed(self):
        """id: ADR-2026-12-14-vyu"""
        write_post(self.downloads, "x/1.mp4")
        for folder in ("x", ""):
            os.utime(self.downloads / folder, (1000, 1000))
        self.update(self.catalog)
        scan = FolderScan(self.downloads, self.catalog._index, full=False).run()
        self.assertEqual((scan.checked, scan.listed), (2, 0))
        write_post(self.downloads, "x/2.mp4")
        scan = FolderScan(self.downloads, self.catalog._index, full=False).run()
        self.assertEqual((scan.listed, scan.changed), (1, 1))

    def test_a_full_scan_finds_a_file_that_changed_in_place(self):
        """id: ADR-2026-12-14-vyu"""
        self.set_folder_time(1000)
        self.update(self.catalog)
        (self.downloads / "a.mp4").write_bytes(b"12345")
        os.utime(self.downloads / "a.mp4", (0, 0))
        for full, size in ((False, 0), (True, 5)):
            FolderScan(self.downloads, self.catalog._index, full).run()
            self.assertEqual(self.catalog.page()["items"][2]["size"], size)

    def test_a_file_that_gets_its_time_after_its_name_is_read_again(self):
        """id: ADR-2026-12-14-vyu"""
        media = write_post(self.downloads, "new.mp4")
        self.update(self.catalog)
        self.assertEqual(self.titles(self.catalog)[0], "new")
        os.utime(media, (0.5, 0.5))
        self.update(self.catalog)
        self.assertEqual(self.titles(self.catalog)[2], "new")

    def test_an_info_file_that_comes_later_gives_the_title(self):
        """id: ADR-2026-12-14-vyu"""
        write_post(self.downloads, "late.mp4")
        self.update(self.catalog)
        self.assertEqual(self.titles(self.catalog, limit=1), ["late"])
        info = json.dumps({"title": "In time"})
        (self.downloads / "late.info.json").write_text(info, encoding="utf-8")
        self.update(self.catalog)
        self.assertEqual(self.titles(self.catalog, limit=1), ["In time"])

    def test_a_full_scan_reads_a_damaged_info_file_again(self):
        """id: ADR-2026-12-14-vyu"""
        write_post(self.downloads, "x.mp4", "{")
        self.update(self.catalog)
        self.assertEqual(self.catalog.page()["unread"], 0)
        (self.downloads / "x.info.json").write_text('{"title": "Whole"}')
        FolderScan(self.downloads, self.catalog._index, full=True).run()
        self.update(self.catalog)
        self.assertEqual(self.titles(self.catalog, limit=1), ["Whole"])

    def test_a_new_folder_that_failed_once_is_found_by_the_next_scan(self):
        """id: ADR-2026-12-14-vyu"""
        write_post(self.downloads, "x/y/1.mp4")
        for folder in ("x/y", "x", ""):
            os.utime(self.downloads / folder, (1000, 1000))
        scandir = os.scandir

        def fail(path):
            if Path(path).name == "x":
                raise OSError(errno.EIO, "x")
            return scandir(path)

        with mock.patch("os.scandir", fail):
            self.update(self.catalog)
        self.assertEqual(self.catalog.page()["total"], 3)
        self.update(self.catalog)
        self.assertEqual(self.catalog.page()["total"], 4)

    def test_one_odd_entry_does_not_stop_the_scan(self):
        """id: ADR-2026-12-14-vyu"""
        (self.downloads / "loop.mp4").symlink_to("loop.mp4")
        os.utime(write_post(self.downloads, "late.mp4"), ns=(0, 2**63))
        write_post(self.downloads, "d.mp4", {"title": "New"})
        self.update(self.catalog)
        self.assertEqual(
            self.titles(self.catalog, name="late") + self.titles(self.catalog)[1:2],
            ["late", "New"],
        )
        self.assertEqual(self.catalog.page()["total"], 5)

    def test_a_file_that_replaces_another_one_is_read_again(self):
        """id: ADR-2026-12-14-vyu"""
        new = write_post(self.downloads, "new", {"title": "Bake cake"})
        new.write_bytes(b"12345678")
        os.utime(new, (0, 0))
        (self.downloads / "new.info.json").replace(self.downloads / "a.info.json")
        new.replace(self.downloads / "a.mp4")
        self.update(self.catalog)
        item = self.catalog.page(name="cake")["items"][0]
        self.assertEqual((item["path"], item["size"]), ("a.mp4", 8))

    def test_other_file_numbers_after_a_restart_lose_no_title(self):
        """id: ADR-2026-12-14-vyu"""
        number = media_scan.file_number
        with mock.patch.object(media_scan, "file_number", lambda e: number(e) + 1):
            for full in (False, True):
                FolderScan(self.downloads, self.catalog._index, full).run()
                self.assertEqual(self.catalog.page()["unread"], 0)
        self.assertEqual(self.catalog.page(name="bake bread")["total"], 1)

    def test_a_folder_that_nobody_may_list_does_not_stop_the_scan(self):
        """id: ADR-2026-12-14-vyu"""
        write_post(self.downloads, "x/1.mp4")
        write_post(self.downloads, "y/2.mp4")
        scandir = os.scandir

        def refuse(path):
            if Path(path).name == "x":
                raise PermissionError
            return scandir(path)

        with mock.patch("os.scandir", refuse):
            self.update(self.catalog)
        self.assertEqual(self.catalog.page()["total"], 4)
        self.update(self.catalog)
        self.assertEqual(self.catalog.page()["total"], 5)

    def test_a_file_that_goes_while_its_folder_is_read_is_left_out(self):
        """id: ADR-2026-12-14-vyu"""
        with os.scandir(self.downloads) as listing:
            entry = next(entry for entry in listing if entry.name == "a.mp4")
        (self.downloads / "a.mp4").unlink()
        self.assertIsNone(regular_status(entry))

    def test_a_name_that_is_no_utf_8_is_left_out(self):
        """id: ADR-2026-12-14-vyu"""
        (self.downloads / os.fsdecode(b"bad\xff.mp4")).touch()
        self.update(self.catalog)
        self.assertEqual(self.catalog.page()["total"], 3)


class IndexFileTests(CatalogTests):
    def test_a_look_goes_before_the_info_files_that_wait(self):
        """id: ADR-2026-12-14-vyu"""
        self.catalog._working = True
        self.catalog._looked_at = float("-inf")
        self.catalog.look()
        self.assertTrue(self.catalog._again)
        # The page asks again, also when no file of its kind is unread.
        self.assertTrue(self.catalog.page(frozenset({"image"}))["updating"])
        self.catalog._looked.set()
        self.catalog._working = self.catalog._again = False

    def test_a_job_that_ends_starts_a_look(self):
        """id: ADR-2026-12-14-vyu"""
        looked = threading.Event()
        jobs = JobQueue(timeout=lambda: 5, finished=looked.set)
        command = Command([sys.executable, "-c", "pass"], {})
        jobs.add(Job("download", "title", command))
        self.assertTrue(looked.wait(10))

    def test_a_restart_answers_from_the_index_without_a_look_at_the_folder(self):
        """id: ADR-2026-12-14-vyu"""
        self.catalog.close()
        with mock.patch.object(MediaCatalog, "_start"):
            again = MediaCatalog(self.downloads, self.index_file)
            self.addCleanup(again.close)
            self.assertEqual(
                self.titles(again), ["Paint a door", "Bread talk", "Bake bread"]
            )

    def test_an_answer_does_not_wait_for_a_slow_folder(self):
        """id: ADR-2026-12-14-vyu"""
        go_on = threading.Event()
        scan = FolderScan.run

        def slow_scan(folder_scan):
            go_on.wait(5)
            return scan(folder_scan)

        write_post(self.downloads, "d.mp4", {"title": "New"})
        with (
            mock.patch.object(FolderScan, "run", slow_scan),
            mock.patch("builtins.print"),
        ):
            self.catalog.look_again()
            before = self.catalog.page()
            self.assertEqual((before["total"], before["updating"]), (3, True))
            go_on.set()
            self.assertTrue(self.catalog._looked.wait(5))
        self.update(self.catalog)
        after = self.catalog.page()
        self.assertEqual((after["total"], after["updating"]), (4, False))

    def test_one_look_serves_the_openings_of_the_next_seconds(self):
        """id: ADR-2026-12-14-vyu"""
        with mock.patch.object(MediaCatalog, "_start") as start:
            self.catalog.page()
            start.assert_not_called()
            self.catalog._looked_at = float("-inf")
            self.catalog.page(offset=1)
            start.assert_not_called()
            self.catalog.page()
            start.assert_called_once()

    def test_only_the_owner_can_read_the_index(self):
        """id: ADR-2026-12-14-vyu"""
        self.assertEqual(stat.S_IMODE(self.index_file.stat().st_mode), 0o600)

    def test_a_damaged_index_or_one_of_another_version_is_built_again(self):
        """id: ADR-2026-12-14-vyu"""
        self.catalog.close()
        other = self.index_file.with_name("other.sqlite")
        with closing(sqlite3.connect(other)) as database:
            database.execute("PRAGMA user_version = 99")
        for content in (b"no database" * 500, other.read_bytes()):
            self.index_file.write_bytes(content)
            catalog = self.opened()
            self.assertEqual(catalog.page()["total"], 3)
            catalog.close()

    def test_damage_while_reelbox_runs_starts_a_new_index(self):
        """id: ADR-2026-12-14-vyu"""
        damage = sqlite3.DatabaseError("database disk image is malformed")
        with (
            mock.patch.object(self.catalog._index, "unread_count") as count,
            mock.patch("builtins.print"),
        ):
            count.side_effect = [damage, 0]
            self.catalog.page()
        self.update(self.catalog)
        self.assertEqual(self.catalog.page()["total"], 3)

    def test_a_folder_that_refuses_the_index_leaves_it_in_memory(self):
        """id: ADR-2026-12-14-vyu"""
        blocked = self.downloads / "a.mp4" / "index.sqlite"
        with mock.patch("builtins.print") as log:
            catalog = MediaCatalog(self.downloads, blocked)
            self.addCleanup(catalog.close)
        self.assertIn("in memory only", log.call_args.args[0])
        self.update(catalog)
        self.assertEqual(catalog.page()["total"], 3)

    def test_an_error_of_the_look_is_logged_without_its_text(self):
        """id: ADR-2026-12-14-vyu"""
        error = OSError("/private/name")
        with (
            mock.patch.object(FolderScan, "run", side_effect=error),
            mock.patch("builtins.print") as log,
        ):
            self.catalog.look_again()
            self.assertTrue(self.catalog._looked.wait(5))
        self.assertIn("OSError", str(log.call_args))
        self.assertNotIn("private", str(log.call_args_list))
        self.update(self.catalog)
        self.assertEqual(self.catalog.page()["total"], 3)


if __name__ == "__main__":
    unittest.main()
