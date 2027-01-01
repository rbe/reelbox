"""The titles and creators of the downloaded files, and the search by name."""

import json
import os
import sys
import tempfile
import threading
import time
import unittest
import unicodedata
from pathlib import Path, PurePosixPath
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server import media_catalog  # noqa: E402
from server.media_catalog import MediaCatalog  # noqa: E402
from server.media_label import MediaLabel, label_of_file, label_of_name  # noqa: E402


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


class SearchByNameTests(CatalogCase):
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
        self.catalog = MediaCatalog(self.downloads)

    def test_every_word_must_be_in_the_title_the_creator_or_the_file_name(self):
        """id: ADR-2026-12-14-vyu"""
        self.catalog.page()
        for name, titles in (
            ("bread", ["Bread talk", "Bake bread"]),
            ("ADA bread", ["Bake bread"]),
            ("c", ["Paint a door"]),
            ("nothing", []),
        ):
            self.assertEqual(self.titles(self.catalog, name=name), titles, name)

    def test_the_part_and_the_total_count_only_the_files_that_match(self):
        """id: ADR-2026-12-14-vyu"""
        self.catalog.page()
        part = self.catalog.page(name="bread", offset=1, limit=1)
        titles = [item["title"] for item in part["items"]]
        self.assertEqual((titles, part["total"]), (["Bake bread"], 2))

    def test_the_folder_and_the_channel_find_a_file_with_another_creator(self):
        """id: ADR-2026-12-14-vyu"""
        info = {"title": "Table", "uploader": "Bob", "channel": "bob_builds"}
        write_post(self.downloads, "instagram/me/Posts by shelf_guy/s/1.mp4", info)
        self.catalog.page()
        for name in ("shelf_guy", "bob_builds", "bob table"):
            self.assertEqual(self.titles(self.catalog, name=name), ["Table"], name)

    def test_an_info_file_that_comes_later_gives_the_title(self):
        """id: ADR-2026-12-14-vyu"""
        write_post(self.downloads, "late.mp4")
        self.assertEqual(self.titles(self.catalog, limit=1), ["late"])
        info = json.dumps({"title": "In time"})
        (self.downloads / "late.info.json").write_text(info, encoding="utf-8")
        self.assertEqual(self.titles(self.catalog, limit=1), ["In time"])

    def test_an_umlaut_matches_in_both_of_its_forms(self):
        """id: ADR-2026-12-14-vyu"""
        write_post(self.downloads, unicodedata.normalize("NFD", "Küche.mp4"))
        for form in ("NFC", "NFD"):
            words = unicodedata.normalize(form, "KÜCHE")
            self.assertEqual(self.catalog.page(name=words)["total"], 1, form)

    def test_the_first_answer_does_not_wait_for_every_info_file(self):
        """id: ADR-2026-12-14-vyu"""
        go_on = threading.Event()
        read = MediaCatalog._read_all

        def read_later(catalog, listing):
            go_on.wait(5)
            read(catalog, listing)

        with mock.patch.object(MediaCatalog, "_read_all", read_later):
            first = self.catalog.page(limit=1)
            self.assertEqual(first["items"][0]["title"], "Paint a door")
            self.assertEqual(first["unread"], 2)
            self.assertEqual(self.catalog.page(name="bread")["total"], 0)
            go_on.set()
            self.catalog._reader.join(5)
        found = self.catalog.page(name="bread")
        self.assertEqual((found["total"], found["unread"]), (2, 0))

    def test_one_answer_reads_a_limited_number_of_info_files(self):
        """id: ADR-2026-12-14-vyu"""
        with (
            mock.patch.object(media_catalog, "MAX_READ_FOR_ANSWER", 1),
            mock.patch.object(MediaCatalog, "_read_behind"),
        ):
            answer = self.catalog.page()
        titles = [item["title"] for item in answer["items"]]
        self.assertEqual(titles, ["Paint a door", "b", "a"])
        self.assertEqual(answer["unread"], 2)

    @mock.patch.object(media_catalog, "FIRST_PART_SECONDS", -1)
    def test_the_list_shows_a_new_file_and_forgets_a_deleted_one(self):
        """id: ADR-2026-12-14-vyu"""
        self.catalog.page()
        (self.downloads / "c.mp4").unlink()
        write_post(self.downloads, "d.mp4", {"title": "New"})
        self.assertEqual(self.titles(self.catalog), ["New", "Bread talk", "Bake bread"])
        self.catalog._read_all(self.catalog._listing)
        self.assertNotIn(self.downloads / "c.mp4", self.catalog._labels)

    def test_a_later_part_uses_the_walk_of_the_first_one(self):
        """id: ADR-2026-12-14-vyu"""
        walk = media_catalog.listed_files
        with mock.patch.object(media_catalog, "listed_files", side_effect=walk) as spy:
            self.catalog.page(limit=1)
            self.catalog.page(offset=1, limit=1)
            self.catalog.page(name="bread")
            self.catalog.page(kinds=frozenset({"audio"}))
            self.assertEqual(spy.call_count, 1)
            with mock.patch.object(media_catalog, "FIRST_PART_SECONDS", -1):
                self.catalog.page()
            self.assertEqual(spy.call_count, 2)

    def test_requests_at_the_same_time_share_one_walk(self):
        """id: ADR-2026-12-14-vyu"""
        calls = []

        def slow_walk(*_args):
            calls.append(1)
            time.sleep(0.05)
            return []

        # The walk is longer than the time that a first part may use it.
        with (
            mock.patch.object(media_catalog, "listed_files", slow_walk),
            mock.patch.object(media_catalog, "FIRST_PART_SECONDS", 0.04),
        ):
            threads = [threading.Thread(target=self.catalog.page) for _ in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(len(calls), 1)

    @mock.patch.object(media_catalog, "FIRST_PART_SECONDS", -1)
    def test_a_file_that_was_replaced_is_read_again(self):
        """id: ADR-2026-12-14-vyu"""
        self.catalog.page()
        media = write_post(self.downloads, "c.mp4", {"title": "Paint a wall"})
        os.utime(media, (9, 9))
        self.assertEqual(self.titles(self.catalog, limit=1), ["Paint a wall"])


if __name__ == "__main__":
    unittest.main()
