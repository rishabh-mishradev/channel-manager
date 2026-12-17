"""Package ingest tests (17 Dec 2026) — ChatGPT packages system-layak.

Flag band = state untouched; flag on = validate, no-repeat ledger,
cadence din par queue, repeat-ingest band.
"""
import datetime
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import package_ingest as pi
import weekly_queue as wq

ENV = {"PACKAGE_INGEST_ENABLED": "true"}
# 14 Dec 2026 Somvaar (IST subah) — shayari/editing/ramtech ka din
MON = datetime.datetime(2026, 12, 14, 4, 0,
                        tzinfo=datetime.timezone.utc)


def entry(pid="framewala-01", channel="framewala", kind="reels",
          topic="portrait grade ki teen galtiyaan", **kw):
    base = {
        "package_id": pid, "channel": channel, "kind": kind,
        "topic": topic,
        "hook": "Photo dull lag rahi hai? Ye teen galtiyaan hain",
        "script": ["Pehli galti: zyada saturation",
                   "Dusri galti: skin tone bigaadna",
                   "Teesri galti: background bhool jana"],
        "caption": "Portrait grade ki teen aam galtiyaan #editing",
        "tags": ["photoediting", "portrait", "framewala"],
    }
    base.update(kw)
    return base


class ValidateTests(unittest.TestCase):
    def test_alias_channel_canonical(self):
        clean, errors = pi.validate_package_entry(entry())
        self.assertEqual(errors, [])
        self.assertEqual(clean["channel"], "editing")
        self.assertEqual(clean["visual_source"],
                         "ai_photo_edit_filter")

    def test_ramtech_concept_label_zabardasti(self):
        clean, _ = pi.validate_package_entry(entry(
            pid="ramtech-01", channel="ramtechlabs",
            topic="kirana billing ka hisaab"))
        self.assertTrue(clean["concept_only"])
        self.assertEqual(clean["concept_label"], "concept demo")

    def test_galat_kind_reject(self):
        clean, errors = pi.validate_package_entry(
            entry(kind="shayari"))
        self.assertIsNone(clean)
        self.assertTrue(errors)

    def test_secret_aur_bidi_reject(self):
        for bad in (entry(caption="api_key=abc123 dekho"),
                    entry(hook="hook\u202e ulta")):
            clean, _ = pi.validate_package_entry(bad)
            self.assertIsNone(clean)

    def test_purani_shayari_reject(self):
        clean, errors = pi.validate_package_entry(entry(
            pid="snap-01", channel="snap", kind="shayari",
            topic="purani wali",
            script=["Mohabbat ka khy kasur tha jalim"]))
        self.assertIsNone(clean)
        self.assertTrue(any("purani shayari" in e for e in errors))

    def test_lamba_caption_reject(self):
        clean, _ = pi.validate_package_entry(
            entry(caption="x" * 501))
        self.assertIsNone(clean)


class IngestTests(unittest.TestCase):
    def test_flag_band_state_untouched(self):
        state = {"posts": []}
        for flag in ("True", "TRUE", "", None):
            env = {} if flag is None else {
                "PACKAGE_INGEST_ENABLED": flag}
            summary = pi.ingest_packages(state, [entry()], env, MON)
            self.assertFalse(summary["enabled"])
            self.assertEqual(state, {"posts": []})

    def test_somvaar_editing_queued_aaj(self):
        state = {"posts": [], "generation_jobs": []}
        summary = pi.ingest_packages(state, [entry()], ENV, MON)
        self.assertEqual(summary["accepted"], 1)
        job = state["posts"][0]
        self.assertEqual(job["id"], "pkg-framewala-01")
        self.assertEqual(job["generation_status"], "queued")
        self.assertEqual(job["scheduled_date"], "2026-12-14")
        self.assertFalse(job["seed_placeholder"])
        self.assertTrue(job["package_source"])
        self.assertEqual(job["hook_line"],
                         "Photo dull lag rahi hai? Ye teen galtiyaan hain")
        self.assertEqual(len(job["lines"]), 3)
        # No-repeat ledger mein topic gaya
        self.assertIn(wq._topic_key(job["topic"]),
                      wq.used_topic_keys(state))
        self.assertEqual(state["packageLedger"][0]["package_id"],
                         "framewala-01")

    def test_repeat_ingest_band(self):
        state = {"posts": []}
        pi.ingest_packages(state, [entry()], ENV, MON)
        summary = pi.ingest_packages(state, [entry()], ENV, MON)
        self.assertEqual(summary["accepted"], 0)
        self.assertEqual(len(state["posts"]), 1)

    def test_topic_repeat_ledger_se_reject(self):
        state = {"posts": [], "usedSeedTopics": [
            {"topic": "portrait grade ki teen galtiyaan",
             "channel": "editing"}]}
        summary = pi.ingest_packages(state, [entry()], ENV, MON)
        self.assertEqual(summary["accepted"], 0)
        self.assertIn("no-repeat", summary["rejected"][0]["wajah"])

    def test_cadence_ek_din_ek_job(self):
        # Teen FrameWala package Somvaar ko: Som/Mangal/Budh
        state = {"posts": []}
        entries = [entry(pid=f"framewala-0{i}",
                         topic=f"alag vishay number {i} photo")
                   for i in (1, 2, 3)]
        summary = pi.ingest_packages(state, entries, ENV, MON)
        self.assertEqual(summary["accepted"], 3)
        dates = [j["scheduled_date"] for j in state["posts"]]
        self.assertEqual(dates, ["2026-12-14", "2026-12-15",
                                 "2026-12-16"])
        statuses = [j["generation_status"] for j in state["posts"]]
        self.assertEqual(statuses, ["queued", "waiting", "waiting"])

    def test_ravivaar_editing_chhutti(self):
        # 20 Dec 2026 Ravivaar: FrameWala Somvaar 21 ko jayega
        sun = datetime.datetime(2026, 12, 20, 4, 0,
                                tzinfo=datetime.timezone.utc)
        state = {"posts": []}
        pi.ingest_packages(state, [entry()], ENV, sun)
        self.assertEqual(state["posts"][0]["scheduled_date"],
                         "2026-12-21")
        self.assertEqual(state["posts"][0]["generation_status"],
                         "waiting")

    def test_release_din_aane_par(self):
        state = {"posts": []}
        entries = [entry(pid=f"framewala-0{i}",
                         topic=f"release vishay {i} photo")
                   for i in (1, 2)]
        pi.ingest_packages(state, entries, ENV, MON)
        tue = datetime.datetime(2026, 12, 15, 4, 0,
                                tzinfo=datetime.timezone.utc)
        self.assertEqual(pi.release_due_package_jobs(state, ENV, tue),
                         1)
        self.assertEqual(state["posts"][1]["generation_status"],
                         "queued")
        # Flag band par release nahi
        self.assertEqual(
            pi.release_due_package_jobs(state, {}, tue), 0)

    def test_snap_shayari_cadence(self):
        # Mangalvaar shayari ka din nahi (Som/Budh/Shukra)
        tue = datetime.datetime(2026, 12, 15, 4, 0,
                                tzinfo=datetime.timezone.utc)
        state = {"posts": []}
        pi.ingest_packages(state, [entry(
            pid="snap-01", channel="snapbakchod", kind="shayari",
            topic="baarish aur intezaar ki raat")], ENV, tue)
        job = state["posts"][0]
        self.assertEqual(job["scheduled_date"], "2026-12-16")
        self.assertEqual(job["reel_kind"], "shayari")

    def test_malformed_state_crash_nahi(self):
        self.assertEqual(pi.ingest_packages([], [entry()], ENV, MON)
                         ["accepted"], 0)
        self.assertEqual(pi.ingest_packages({"posts": "x"}, [entry()],
                                            ENV, MON)["accepted"], 0)


class LoadFilesTests(unittest.TestCase):
    def test_files_padho_malformed_dikhao(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "framewala.json"), "w",
                      encoding="utf-8") as fh:
                json.dump([entry()], fh)
            with open(os.path.join(tmp, "toota.json"), "w",
                      encoding="utf-8") as fh:
                fh.write("{toota")
            entries, errors = pi.load_package_files(tmp)
            self.assertEqual(len(entries), 1)
            self.assertEqual(len(errors), 1)

    def test_apply_flag_band(self):
        state = {"posts": []}
        summary = pi.apply_package_ingest(state, {}, MON)
        self.assertFalse(summary["enabled"])
        self.assertEqual(state, {"posts": []})


if __name__ == "__main__":
    unittest.main()
