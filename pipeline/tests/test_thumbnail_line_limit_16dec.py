"""Thumbnail approval validator accepts exactly 1-4 rendered lines."""
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import generation_jobs


class ThumbnailLineLimitTests(unittest.TestCase):
    def test_accepts_one_through_four_lines(self):
        for value in (1, 2, 3, 4):
            with self.subTest(value=value):
                self.assertTrue(generation_jobs._valid_thumbnail_line_count(value))

    def test_rejects_out_of_range_and_non_integer_values(self):
        for value in (0, 5, -1, True, False, 4.0, "4"):
            with self.subTest(value=value):
                self.assertFalse(generation_jobs._valid_thumbnail_line_count(value))


if __name__ == "__main__":
    unittest.main()
