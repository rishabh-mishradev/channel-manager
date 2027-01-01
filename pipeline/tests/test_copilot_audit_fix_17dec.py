"""Copilot final audit (17 Dec 22:47 IST) ke 5 findings + har-line
sudhar ke regression test. Har test fix se pehle fail, baad mein
pass hona chahiye. Network bilkul nahi.
Chalao: python pipeline/tests/test_copilot_audit_fix_17dec.py"""
import datetime as dt
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")

import generation_jobs as gj
import legacy_guard
import model_preflight
import nightly_run as nr
import provider_quota as pq
import reel_factory as rf
import supabase_sync as ss

NOW = dt.datetime(2026, 12, 17, tzinfo=dt.timezone.utc)
CF = {"CLOUDFLARE_ACCOUNT_ID": "x", "CLOUDFLARE_API_TOKEN": "y"}


class TestRequeueVeto(unittest.TestCase):
    """Finding 1: duplicate/legacy kabhi resume nahi, wajah bache."""

    def _item(self, err, **kw):
        d = {"generation_status": "blocked",
             "generation_kind": "photo_post",
             "generation_error": err, "retry_count": 0}
        d.update(kw)
        return d

    def test_duplicate_photo_never_requeues(self):
        # Copilot reproduce case 1
        item = self._item("duplicate photo: same SHA already seen")
        self.assertFalse(ss._maybe_requeue_blocked(item, now=NOW))
        self.assertEqual(item["generation_status"], "blocked")

    def test_generic_legacy_never_requeues(self):
        # Copilot reproduce case 2
        item = self._item("legacy item visual review HTTP 503")
        self.assertFalse(ss._maybe_requeue_blocked(item, now=NOW))
        self.assertEqual(item["generation_status"], "blocked")

    def test_structured_veto_fields(self):
        for kw in ({"legacy": True}, {"legacy_signature": "abc"},
                   {"exact_duplicate": True}, {"duplicate_of": "p1"},
                   {"owner_review": True},
                   {"manual_intervention": True},
                   {"rights": "red"},
                   {"generation_error_code": "duplicate_content"}):
            item = self._item("visual review HTTP 503", **kw)
            self.assertFalse(ss._maybe_requeue_blocked(item, now=NOW),
                             kw)
            self.assertEqual(item["generation_status"], "blocked", kw)

    def test_veto_words(self):
        for err in ("manual kaam chahiye visual review",
                    "corrupt file visual review",
                    "owner review baaki visual review",
                    "waiting_for_lyrics visual review",
                    "lyrics nahi hain visual review",
                    "rights red visual review"):
            item = self._item(err)
            self.assertFalse(ss._maybe_requeue_blocked(item, now=NOW),
                             err)

    def test_retryable_requeues_and_history_keeps_original(self):
        item = self._item("visual review HTTP 503 gemini down")
        self.assertTrue(ss._maybe_requeue_blocked(item, now=NOW))
        self.assertEqual(item["generation_status"], "queued")
        hist = item.get("fix_resume_history") or []
        self.assertEqual(len(hist), 1)
        self.assertIn("visual review HTTP 503",
                      hist[0]["original_error"])
        self.assertEqual(hist[0]["original_status"], "blocked")


class TestQuotaFailClosed(unittest.TestCase):
    """Finding 2: malformed persisted ledger fail-open nahi."""

    def test_corrupt_outer_ledger_gate_waits(self):
        # Copilot reproduce: daily_ledger('CORRUPT') -> gate ready tha
        led = pq.daily_ledger("CORRUPT", "2026-12-17")
        self.assertTrue(led.get("corrupt"), led)
        gate = pq.gate_with_ledger("image", CF, led)
        self.assertNotEqual(gate["status"], "ready", gate)
        self.assertIn("corrupt", gate.get("wajah") or "")

    def test_non_dict_usage_corrupt(self):
        led = pq.daily_ledger(
            {"date": "2026-12-17", "usage": "CORRUPT",
             "recorded_ids": []}, "2026-12-17")
        self.assertTrue(led.get("corrupt"), led)
        gate = pq.gate_with_ledger("image", CF, led["usage"]
                                   if not led.get("corrupt") else led)
        self.assertNotEqual(gate["status"], "ready", gate)

    def test_bad_recorded_ids_corrupt(self):
        led = pq.daily_ledger(
            {"date": "2026-12-17", "usage": {},
             "recorded_ids": "x:script"}, "2026-12-17")
        self.assertTrue(led.get("corrupt"), led)

    def test_future_date_corrupt(self):
        led = pq.daily_ledger(
            {"date": "2027-01-01", "usage": {}, "recorded_ids": []},
            "2026-12-17")
        self.assertTrue(led.get("corrupt"), led)

    def test_valid_daily_reset_barkarar(self):
        raw = {"date": "2026-12-16", "usage": {"groq": 99},
               "recorded_ids": ["x:script"]}
        fresh = pq.daily_ledger(raw, "2026-12-17")
        self.assertEqual(fresh, {"date": "2026-12-17", "usage": {},
                                 "recorded_ids": []})
        same = pq.daily_ledger(raw, "2026-12-16")
        self.assertEqual(same["usage"], {"groq": 99})
        self.assertFalse(same.get("corrupt"))

    def test_first_run_none_fresh(self):
        led = pq.daily_ledger(None, "2026-12-17")
        self.assertEqual(led["usage"], {})
        self.assertFalse(led.get("corrupt"))

    def test_nightly_gate_corrupt_state_waits_with_wajah(self):
        state = {"provider_usage_ledger": "CORRUPT",
                 "generation_jobs": [
                     {"id": "i1", "generation_kind": "image",
                      "generation_status": "queued"}]}
        decisions = nr._provider_quota_gate(state, CF)
        job = state["generation_jobs"][0]
        self.assertEqual(job["generation_status"],
                         "WAITING_FOR_FREE_QUOTA")
        self.assertIn("corrupt", job["generation_error"])
        self.assertTrue(decisions)

    def test_record_on_corrupt_records_nothing(self):
        state = {"provider_usage_ledger": "CORRUPT"}
        out = nr._record_provider_usage(
            state, [{"id": "i1", "generation_kind": "image",
                     "generation_status": "done"}], CF)
        self.assertEqual(out["recorded"], [])
        self.assertTrue(state["provider_usage_ledger"].get("corrupt"))


class TestQuotaAccounting(unittest.TestCase):
    """Finding 3: asal route, failed attempts bhi ginno."""

    def _state(self):
        return {"provider_usage_ledger": {
            "date": nr._ist_today(), "usage": {}, "recorded_ids": []}}

    def test_hf_fallback_counts_hf_not_kaggle(self):
        # Copilot reproduce: HF success Kaggle mein count hua tha
        state = self._state()
        jobs = [{"id": "song-hf", "generation_kind": "song",
                 "generation_status": "done",
                 "route": "ace-step-hf-spaces-fallback"}]
        env = {"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k",
               "HF_TOKEN": "t"}
        out = nr._record_provider_usage(state, jobs, env)
        usage = state["provider_usage_ledger"]["usage"]
        self.assertEqual(usage.get("hf_zerogpu"), 1, usage)
        self.assertNotIn("kaggle", usage)
        self.assertEqual(out["recorded"][0]["route"], "hf_zerogpu")

    def test_failed_attempts_count_both_providers(self):
        state = self._state()
        jobs = [{"id": "song-fail", "generation_kind": "song",
                 "generation_status": "blocked",
                 "route": "ace-step-kaggle",
                 "attempts": ["kaggle: error — HTTP Error 500",
                              "hf fallback: error — HTTP 500"]}]
        nr._record_provider_usage(state, jobs, {})
        usage = state["provider_usage_ledger"]["usage"]
        self.assertEqual(usage.get("kaggle"), 1, usage)
        self.assertEqual(usage.get("hf_zerogpu"), 1, usage)

    def test_skipped_and_missing_key_not_counted(self):
        state = self._state()
        jobs = [{"id": "song-skip", "generation_kind": "song",
                 "generation_status": "blocked",
                 "route": "ace-step-kaggle",
                 "attempts": ["kaggle: credentials missing/invalid",
                              "hf fallback: skipped (not configured)"]}]
        nr._record_provider_usage(state, jobs, {})
        self.assertEqual(state["provider_usage_ledger"]["usage"], {})

    def test_failed_image_attempts_count_each_try(self):
        state = self._state()
        jobs = [{"id": "i1", "generation_kind": "image",
                 "generation_status": "blocked",
                 "route": "cloudflare",
                 "attempts": [{"route": "cloudflare", "try": 1,
                               "ok": False},
                              {"route": "cloudflare", "try": 2,
                               "ok": False}]}]
        nr._record_provider_usage(state, jobs, CF)
        usage = state["provider_usage_ledger"]["usage"]
        self.assertEqual(usage.get("cloudflare_flux"), 2, usage)

    def test_dedupe_rerun_no_double(self):
        state = self._state()
        jobs = [{"id": "song-hf", "generation_kind": "song",
                 "generation_status": "done",
                 "route": "ace-step-hf-spaces-fallback"}]
        nr._record_provider_usage(state, jobs, {})
        again = nr._record_provider_usage(state, jobs, {})
        self.assertEqual(again["recorded"], [])
        self.assertEqual(
            state["provider_usage_ledger"]["usage"]["hf_zerogpu"], 1)


class TestVisualWajahAurLock(unittest.TestCase):
    """Finding 4: wajah cap mein na kate, review ek samay par ek."""

    def test_cap_bada_hai(self):
        self.assertGreaterEqual(rf.VISUAL_REVIEW_ERROR_MAX, 20000)

    def test_global_lock_serializes_reviews(self):
        self.assertTrue(hasattr(rf, "_VISUAL_REVIEW_LOCK"))
        active = []
        peak = []

        def fake_inner(img, line, kind, env, opener,
                       dead_routes=None, **kwargs):
            active.append(1)
            peak.append(len(active))
            time.sleep(0.05)
            active.pop()
            return None, "route fail"

        with patch.object(rf, "_vision_review_one_detailed_inner",
                          side_effect=fake_inner):
            threads = [threading.Thread(
                target=rf._vision_review_one_detailed,
                args=(b"x", "line", "song", {}, None))
                for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(max(peak), 1)


class TestModelSingleSource(unittest.TestCase):
    """Finding 5: preflight wahi model jo chain asal mein bulaye."""

    def test_vision_models_module(self):
        import vision_models as vm
        env = {"GEMINI_MODEL": "gemini-x", "GEMINI_LITE_MODEL": "gemini-y",
               "NVIDIA_VISION_MODEL": "nv/a",
               "NVIDIA_LLAMA_VISION_MODEL": "nv/b"}
        self.assertEqual(vm.gemini_review_models(env),
                         ("gemini-x", "gemini-y"))
        self.assertEqual(vm.nvidia_review_models(env),
                         ("nv/a", "z-ai/glm-5.3-flash", "nv/b"))
        self.assertEqual(vm.gemini_review_models({}),
                         ("gemini-3.5-flash-lite", "gemini-3.8-flash"))
        self.assertEqual(vm.ZHIPU_VISION_MODEL, "zhipu-vision-retired")

    def test_preflight_uses_same_models(self):
        env = {"GEMINI_LITE_MODEL": "gemini-y-override",
               "NVIDIA_LLAMA_VISION_MODEL": "nv/b-override"}
        results = model_preflight.run(env)
        models = {r["model"] for r in results}
        self.assertIn("gemini-y-override", models)
        self.assertIn("nv/b-override", models)

    def test_chain_uses_env_override_models(self):
        # Chain ke route model env override se aayein, hard-code nahi
        src = open(os.path.join(ROOT, "pipeline", "reel_factory.py"),
                   encoding="utf-8").read()
        chain = src.split("def _vision_review_one_detailed_inner")[1]
        chain = chain.split("def _vision_review_one(")[0]
        self.assertIn("gemini_review_models", chain)
        self.assertIn("nvidia_review_models", chain)
        self.assertNotIn('"meta/llama-3.2-90b-vision-instruct"', chain)
        self.assertNotIn('"gemini-3.8-flash"', chain)


class TestWindowsSuite(unittest.TestCase):
    """Har-line 1: batch28 tests explicit UTF-8; legacy 8.3 alias."""

    def test_batch28_explicit_utf8(self):
        for name in ("test_apply_batch28_bgm_cover_15dec.py",):
            src = open(os.path.join(ROOT, "pipeline", "tests", name),
                       encoding="utf-8").read()
            for line in src.splitlines():
                if ".read()" in line and "open(" in line \
                        and '"rb"' not in line and "'rb'" not in line:
                    self.assertIn("encoding=", line, name + ": " + line)

    def test_legacy_parent_component_check(self):
        # Asal symlink parent ab bhi reject (guard kamzor nahi)
        with tempfile.TemporaryDirectory() as td:
            real = os.path.join(td, "real")
            os.makedirs(real)
            link = os.path.join(td, "link")
            try:
                os.symlink(real, link)
            except (OSError, NotImplementedError):
                self.skipTest("symlink not supported")
            with self.assertRaises(RuntimeError):
                legacy_guard.safe_fetch(
                    "https://translate.google.com/x",
                    os.path.join(link, "a.mp3"),
                    opener=lambda req, timeout: None)
        # Source mein realpath-mismatch wala purana check nahi
        src = open(os.path.join(ROOT, "pipeline", "legacy_guard.py"),
                   encoding="utf-8").read()
        self.assertNotIn("normcase(os.path.realpath", src)
        self.assertIn("_parent_has_link_component", src)


class TestSecretScanBinary(unittest.TestCase):
    """Har-line 2: binary mein secret chhup na sake, skip dikhe."""

    def test_binary_secret_pakda_jaye(self):
        with tempfile.TemporaryDirectory() as td:
            fake = ("sk-" + "A" * 24).encode()
            with open(os.path.join(td, "photo.png"), "wb") as fh:
                fh.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100 + fake)
            with open(os.path.join(td, "saaf.txt"), "w",
                      encoding="utf-8") as fh:
                fh.write("kuch nahi\n")
            p = subprocess.run(
                [sys.executable,
                 os.path.join(ROOT, "tools", "secret_scan.py"),
                 "--root", td],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace")
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertIn("photo.png", p.stdout)
            self.assertNotIn(fake.decode(), p.stdout + p.stderr)

    def test_oversize_secret_pakda_jaye(self):
        with tempfile.TemporaryDirectory() as td:
            fake = ("ghp_" + "B" * 36).encode()
            with open(os.path.join(td, "bada.bin"), "wb") as fh:
                fh.write(b"\x00" * 2_100_000 + fake)
            p = subprocess.run(
                [sys.executable,
                 os.path.join(ROOT, "tools", "secret_scan.py"),
                 "--root", td],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace")
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertIn("bada.bin", p.stdout)


class TestSongQaBackup(unittest.TestCase):
    """Har-line 3: Kaggle audio QA fail -> HF backup try ho."""

    LYR = ["Abhi shok ke liye likhta hu", "Kabhi jarurat ban jayegi",
           "Aaj lafzon mein bayaan karta hoon,",
           "Kal yehi mohabbat ban jayegi"]

    def _run(self, td, kaggle_ret, fallback, qa_side):
        import kaggle_api
        env = {"ACE_ENABLED": "true", "ACE_ROUTE": "kaggle",
               "KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k",
               "HF_TOKEN": "t"}
        with patch("song_factory.canonical_lyrics_record",
                   return_value={"status": "approved-lyrics",
                                 "lyrics_id": "a" * 64}), \
             patch("reel_factory.ace_payload",
                   return_value={"lyrics": "x", "style": "s",
                                 "bpm": 84, "duration": 60,
                                 "vocal_language": "hi"}), \
             patch.object(kaggle_api, "configured", return_value=True), \
             patch.object(kaggle_api, "run_song_job",
                          return_value=kaggle_ret), \
             patch("song_audio_quality.inspect_song_audio",
                   side_effect=qa_side), \
             patch.dict(gj.ACE_SUBMITTERS, {"fallback": fallback}):
            return gj._run_song(
                {"id": "snap-song-qa", "title": "Gaana",
                 "lines": self.LYR}, td, env)

    def test_kaggle_qa_fail_hf_backup_chale(self):
        with tempfile.TemporaryDirectory() as td:
            kag = os.path.join(td, "kag.wav")
            hf = os.path.join(td, "hf.wav")
            for p in (kag, hf):
                with open(p, "wb") as fh:
                    fh.write(b"RIFF" + b"\x00" * 100)
            fallback = Mock(return_value={
                "status": "audio-ready", "audio_file": hf})
            qa = [{"ok": False, "problems": ["crackling"]},
                  {"ok": True, "audio_sha256": "x"}]
            result = self._run(
                td, {"status": "audio-ready", "audio_file": kag},
                fallback, qa)
            self.assertEqual(fallback.call_count, 1, result)
            self.assertEqual(result["generation_status"], "done",
                             result)
            self.assertEqual(result["route"],
                             "ace-step-hf-spaces-fallback", result)

    def test_kaggle_running_duplicate_generation_nahi(self):
        with tempfile.TemporaryDirectory() as td:
            fallback = Mock(side_effect=AssertionError("HF chala"))
            result = self._run(
                td, {"status": "running", "error": "still running"},
                fallback, [])
            self.assertEqual(fallback.call_count, 0)
            self.assertEqual(result["generation_status"],
                             "WAITING_FOR_FREE_GPU", result)


class TestStaleAurWaiting(unittest.TestCase):
    """Har-line 5: stale limit 3, waiting resume seema/duplicate-rok."""

    def test_stale_running_limit_3(self):
        item = {"generation_status": "running",
                "crash_requeue_count": 3}
        self.assertFalse(ss._handle_stale_running(item, now=NOW))
        self.assertEqual(item["generation_status"], "blocked")
        item2 = {"generation_status": "running",
                 "crash_requeue_count": 2}
        self.assertTrue(ss._handle_stale_running(item2, now=NOW))
        self.assertEqual(item2["generation_status"], "queued")
        self.assertEqual(item2["crash_requeue_count"], 3)

    def test_waiting_resume_seema(self):
        old = (NOW - dt.timedelta(hours=13)).isoformat()
        state = {"generation_jobs": [
            {"id": "w1", "generation_kind": "song",
             "generation_status": "WAITING_FOR_FREE_GPU",
             "waiting_since": old, "resume_count": 3},
            {"id": "w2", "generation_kind": "song",
             "generation_status": "WAITING_FOR_LYRIC_ALIGNMENT",
             "waiting_since": old, "resume_count": 0}]}
        out = ss.auto_resume_waiting(
            state, env={"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k"},
            now=NOW)
        # Guarantee2-C: gaana resume seema par naya cycle lega
        # (w1 queued), alignment wait owner ka barkarar (w2 nahi).
        self.assertEqual(out["resumed"], ["w1"])
        self.assertEqual(
            state["generation_jobs"][0]["generation_status"],
            "queued")
        self.assertNotEqual(
            state["generation_jobs"][1]["generation_status"],
            "queued")


class TestPreviewAurPackage(unittest.TestCase):
    """Har-line 6: preview approve band, adhoora package READY nahi."""

    def test_package_ready_teeno_lazmi(self):
        full = {"teaser": {"media_url": "u", "upload_status": "uploaded",
                           "remote_verified": True},
                "long": {"media_url": "u", "upload_status": "uploaded",
                         "remote_verified": True},
                "mp3": {"media_url": "u", "upload_status": "uploaded",
                        "remote_verified": True}}
        item = {"generation_kind": "song"}
        self.assertTrue(gj._package_ready(
            {"song_outputs": full}, item))
        for key in ("teaser", "long", "mp3"):
            broken = dict(full)
            broken[key] = {"media_url": "u",
                           "upload_status": "uploaded",
                           "remote_verified": False}
            self.assertFalse(gj._package_ready(
                {"song_outputs": broken}, item), key)

    def test_preview_approve_early_return(self):
        src = open(os.path.join(ROOT, "app.js"),
                   encoding="utf-8").read()
        self.assertIn("preview_only===true", src)
        self.assertIn("approve band hai", src)
        self.assertIn("if(p&&p.preview_only===true)return false", src)


class TestModelCacheDocs(unittest.TestCase):
    """Har-line 4: slug na ho download allowed, docs saaf."""

    def test_workflow_require_slug_par_hi(self):
        for wf in ("nightly.yml", "ace-song.yml"):
            src = open(os.path.join(ROOT, ".github", "workflows", wf),
                       encoding="utf-8").read()
            self.assertIn(
                "ACE_REQUIRE_MODEL_CACHE: "
                "${{ vars.ACE_MODEL_DATASET_SLUG != '' }}", src, wf)

    def test_readme_sach_bolti_hai(self):
        src = open(os.path.join(ROOT, "pipeline", "ace_kaggle",
                                "README.md"), encoding="utf-8").read()
        self.assertNotIn("slug missing ho toh Kaggle fail-fast", src)
        self.assertIn("download allowed", src)


class TestRedTeam17Dec(unittest.TestCase):
    """Angle 2 dushman nazar: kharab input se todne ki koshish."""

    def test_requeue_case_and_status_variants(self):
        for status, err in (
                ("WAITING_FOR_VOCAL_REVIEW", "DUPLICATE vocal fail"),
                ("QA_FAILED", "Legacy alignment fail"),
                ("blocked", "visual review fail; rights: RED"),
                ("blocked", "manual-check visual review HTTP 500")):
            item = {"generation_status": status,
                    "generation_kind": "reel",
                    "generation_error": err, "retry_count": 0}
            self.assertFalse(ss._maybe_requeue_blocked(item, now=NOW),
                             (status, err))

    def test_quota_corrupt_variants(self):
        for raw in ({"date": "2026-12-17", "usage": [],
                     "recorded_ids": []},
                    {"date": "2026-12-17", "usage": {},
                     "recorded_ids": [1, 2]},
                    {"date": "kal", "usage": {}, "recorded_ids": []},
                    {"usage": {}, "recorded_ids": []},
                    ["ledger"], 42):
            led = pq.daily_ledger(raw, "2026-12-17")
            self.assertTrue(led.get("corrupt"), raw)
            gate = pq.gate_with_ledger("song", {}, led)
            self.assertEqual(gate["status"], "WAITING_FOR_FREE_GPU",
                             raw)

    def test_quota_corrupt_usage_value_gate(self):
        led = {"date": "2026-12-17",
               "usage": {"cloudflare_flux": "bahut"},
               "recorded_ids": []}
        gate = pq.gate_with_ledger("image", CF, led)
        self.assertNotEqual(gate["status"], "ready", gate)

    def test_corrupt_ledger_agle_din_bhi_chupchaap_saaf_nahi(self):
        led = pq.daily_ledger("CORRUPT", "2026-12-17")
        led2 = pq.daily_ledger(led, "2026-12-18")
        self.assertTrue(led2.get("corrupt"), led2)

    def test_accounting_route_variants(self):
        self.assertEqual(pq.canonical_actual_route(
            "pillow-thumbnail-engine (FLUX nahi chala)"), "local")
        self.assertEqual(pq.canonical_actual_route("gemini-lite"),
                         "gemini")
        self.assertIsNone(pq.canonical_actual_route("pollinations"))
        self.assertIsNone(pq.canonical_actual_route(
            "hf fallback: skipped (not configured)"))
        self.assertEqual(pq.canonical_actual_route(
            "ace-step-hf-spaces-fallback"), "hf_zerogpu")

    def test_record_route_unknown_amount_guard(self):
        usage = {}
        self.assertFalse(pq.record_route_usage(
            usage, "pollinations")["recorded"])
        self.assertFalse(pq.record_route_usage(
            usage, "kaggle", amount=-1)["recorded"])
        self.assertEqual(usage, {})

    def test_secret_scan_chunk_boundary(self):
        with tempfile.TemporaryDirectory() as td:
            fake = ("sk-" + "C" * 24).encode()
            with open(os.path.join(td, "kinara.png"), "wb") as fh:
                fh.write(b"\x89PNG" + b"\x00" * 999_990 + fake)
            p = subprocess.run(
                [sys.executable,
                 os.path.join(ROOT, "tools", "secret_scan.py"),
                 "--root", td],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace")
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertIn("binary", p.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
