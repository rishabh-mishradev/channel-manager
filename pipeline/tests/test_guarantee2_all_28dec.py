"""Guarantee2-all: photo phase deadline guard (C-lane ki bachi jad).

Deadline mein 4 min se kam bache hon toh nayi per-line photo
generation shuru nahi hogi — step-kill se jeeta gaana nahi marega,
missing wajah deadline ke saath record hogi. Deadline door ho toh
generation aam taur par chalegi (ulta case: guard sahi kaam na roke).
"""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import reel_factory as rf  # noqa: E402


class TestPhotoDeadlineGuard(unittest.TestCase):
    def _run(self, epoch):
        job = {"id": "song-deadline-test", "kind": "song",
               "channel": "snap"}
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {
                    "GENERATION_DEADLINE_EPOCH": str(epoch)}):
                with mock.patch("gen_images.generate") as gen:
                    gen.side_effect = RuntimeError("quota test")
                    try:
                        rf.backgrounds(
                            job, 2, td,
                            ["pehli line yahan hai",
                             "dusri line yahan hai"])
                    except rf.SnapPhotoUnavailable as exc:
                        job["_exc_reasons"] = list(
                            getattr(exc, "reasons", []) or [])
                    return job, gen.call_count

    def test_deadline_paas_generation_skip(self):
        job, calls = self._run(time.time() + 120)  # 2 min bache
        self.assertEqual(calls, 0)
        manifest = job.get("photo_manifest") or []
        self.assertEqual(len(manifest), 2)
        for entry in manifest:
            self.assertEqual(entry["status"], "missing")
            self.assertIn("deadline",
                          " ".join(job.get("_exc_reasons") or []))

    def test_deadline_door_generation_chalta_hai(self):
        job, calls = self._run(time.time() + 3600)  # 60 min bache
        self.assertGreater(calls, 0)


if __name__ == "__main__":
    unittest.main()
