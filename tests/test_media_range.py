"""The part of a file that a Range header of GET /media/file asks for."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server.media_range import (  # noqa: E402
    ByteRange,
    RangeNotSatisfiable,
    requested_range,
)


class RequestedRangeTests(unittest.TestCase):
    def test_no_header_asks_for_the_whole_file(self):
        """id: ADR-2026-12-14-vyu"""
        whole = requested_range(None, 10)
        self.assertEqual(whole, ByteRange(0, 9, 10))
        self.assertFalse(whole.partial)

    def test_one_range_asks_for_its_bytes(self):
        """id: ADR-2026-12-14-vyu"""
        part = requested_range("bytes=2-4", 10)
        self.assertEqual((part.first, part.last, part.length), (2, 4, 3))
        self.assertTrue(part.partial)
        self.assertEqual(part.content_range(), "bytes 2-4/10")

    def test_an_open_end_and_a_suffix_stop_at_the_end_of_the_file(self):
        """id: ADR-2026-12-14-vyu"""
        self.assertEqual(requested_range("bytes=7-", 10), ByteRange(7, 9, 10))
        self.assertEqual(requested_range("bytes=3-99", 10), ByteRange(3, 9, 10))
        self.assertEqual(requested_range("bytes=-4", 10), ByteRange(6, 9, 10))
        self.assertEqual(requested_range("bytes=-40", 10), ByteRange(0, 9, 10))

    def test_a_header_this_api_does_not_split_gets_the_whole_file(self):
        """id: ADR-2026-12-14-vyu"""
        for header in ("bytes=0-1,4-5", "items=1-2", "bytes=5-2", "bytes=-"):
            self.assertEqual(requested_range(header, 10), ByteRange(0, 9, 10))

    def test_a_range_after_the_end_cannot_be_satisfied(self):
        """id: ADR-2026-12-14-vyu"""
        for header in ("bytes=10-", "bytes=-0"):
            with self.assertRaises(RangeNotSatisfiable):
                requested_range(header, 10)

    def test_an_empty_file_has_no_bytes_to_send(self):
        """id: ADR-2026-12-14-vyu"""
        empty = requested_range("bytes=0-", 0)
        self.assertEqual((empty.length, empty.partial), (0, False))


if __name__ == "__main__":
    unittest.main()
