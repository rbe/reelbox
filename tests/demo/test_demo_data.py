import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from server.library import export_record, search, timeline
from server.media_catalog import MediaCatalog
from tests.demo.demo_data import DEMO_MARKER_FILE, NotADemoFolder, write_demo_data

TODAY = date(2026, 3, 2)


class DemoDataTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.demo = Path(folder.name) / "demo"
        self.downloads = self.demo / "orgme" / "reelbox" / "downloads"

    def test_the_downloads_are_of_every_kind_with_one_transcript(self):
        """id: ADR-2026-12-14-vyu"""
        write_demo_data(self.demo, TODAY)
        items = MediaCatalog(self.downloads).page()["items"]
        self.assertEqual(
            sorted(item["kind"] for item in items),
            ["audio", "image", "video", "video"],
        )
        self.assertEqual(
            [item["title"] for item in items if item["transcript"]],
            ["Küchenfront lackieren"],
        )
        self.assertEqual(len(search(self.downloads, "Grundierung")), 1)

    def test_the_timeline_shows_them_around_the_given_day(self):
        """id: ADR-2026-12-14-vyu"""
        write_demo_data(self.demo, TODAY)
        days = [
            item["date"]
            for item in timeline(self.downloads, TODAY - timedelta(days=30), TODAY)
        ]
        self.assertEqual(days, ["2026-03-02", "2026-02-27", "2026-02-21", "2026-02-10"])

    def test_a_known_and_an_unknown_origin_are_exported(self):
        """id: ADR-2026-12-14-vyu"""
        write_demo_data(self.demo, TODAY)
        records = {
            item["title"]: export_record(self.downloads, item["path"])
            for item in MediaCatalog(self.downloads).page()["items"]
        }
        self.assertEqual(
            records["Küchenfront lackieren"]["origin"],
            {
                "url": "https://example.com/watch?v=demo-video01",
                "author": "Holzwerkstatt Nord",
                "published": "2025-12-23",
            },
        )
        self.assertEqual(len(records["Küchenfront lackieren"]["files"]), 3)
        self.assertFalse(records["Video ohne Herkunft"].get("origin"))

    def test_a_second_run_replaces_only_the_folder_of_reelbox(self):
        """id: ADR-2026-12-14-vyu"""
        write_demo_data(self.demo, TODAY)
        journal = self.demo / "orgme" / "journal.md"
        journal.write_text("OrgMe", encoding="utf-8")
        added = self.downloads / "added.mp4"
        added.touch()
        write_demo_data(self.demo, TODAY)
        self.assertTrue(journal.is_file())
        self.assertFalse(added.exists())

    def test_a_folder_without_the_marker_stays_unchanged(self):
        """id: ADR-2026-12-14-vyu"""
        write_demo_data(self.demo, TODAY)
        (self.demo / DEMO_MARKER_FILE).unlink()
        own = self.downloads / "own.mp4"
        own.touch()
        with self.assertRaises(NotADemoFolder):
            write_demo_data(self.demo, TODAY)
        self.assertTrue(own.is_file())


if __name__ == "__main__":
    unittest.main()
