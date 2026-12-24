"""Backend a-c jaanch (14 Dec 2026): prompt dedupe/hook rotation,
ACE song job asal raasta/gate, FLUX thumbnail wiring.
Network/quota bilkul nahi — submitter/route nakli inject hain."""
import io
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import dynamic_prompt_engine as dpe
import generation_jobs as gj
import gen_images
import nightly_pack
import nightly_run
import supabase_sync
from hook_rotation import next_hook

# Asal key env mein ho toh bhi test network na mare
for _k in ("GROQ_API_KEY", "GEMINI_API_KEY", "NVIDIA_API_KEY",
           "HF_TOKEN", "CLOUDFLARE_API_TOKEN", "ZHIPU_API_KEY",
           "TELEGRAM_BOT_TOKEN"):
    os.environ.pop(_k, None)


def _pack(hist, hooks, day):
    old_collect, old_reply = nightly_pack.collect, \
        nightly_pack.nightly_reply_drafts
    nightly_pack.collect = lambda: []
    nightly_pack.nightly_reply_drafts = lambda: ([], {"ok": True})
    try:
        return nightly_pack.build_pack(
            history=hist, hook_history=hooks, today=day,
            analytics={}, use_llm=False)
    finally:
        nightly_pack.collect = old_collect
        nightly_pack.nightly_reply_drafts = old_reply


class TestPromptDedupeHook(unittest.TestCase):
    def test_repeat_hash_par_naya_combo(self):
        a = dpe.generate("snap", "shayari intezaar", history=[],
                         seed="2026-12-14:snap", use_llm=False)
        b = dpe.generate("snap", "shayari intezaar",
                         history=[a["hash"]], seed="2026-12-14:snap",
                         use_llm=False)
        self.assertNotEqual(a["hash"], b["hash"])
        self.assertFalse(b["repeat_90d"])
        self.assertGreater(b["dedupe_attempts"], 1)

    def test_hook_prompt_aur_hash_mein(self):
        hook = next_hook("snap", "intezaar", history=[], seed=1)
        with_hook = dpe.local_generate("snap", "intezaar", hook=hook)
        without = dpe.local_generate("snap", "intezaar")
        self.assertIn(hook["hook_line"], with_hook["prompt"])
        self.assertEqual(with_hook["hook_id"], hook["hook_id"])
        self.assertNotEqual(with_hook["hash"], without["hash"])

    def test_chaar_raat_prompt_hook_repeat_nahi(self):
        hist, hooks, seen_hash, seen_hooks = [], {}, set(), {}
        state = {"noveltyLedger": [], "posts": []}
        # future date ab band hai (nightly hardening) — pichhli 4 raatein
        for day in ("2026-12-11", "2026-12-12", "2026-12-13",
                    "2026-12-14"):
            pack = _pack(hist, hooks, day)
            for pr in pack["prompts"]:
                self.assertFalse(pr["repeat_90d"])
                self.assertNotIn(pr["hash"], seen_hash)
                seen_hash.add(pr["hash"])
                ch_hooks = seen_hooks.setdefault(pr["channel"], [])
                self.assertNotIn(pr["hook_id"], ch_hooks)
                ch_hooks.append(pr["hook_id"])
            # checklist plan ka hook wahi jo prompt ka
            for plan, pr in zip(pack["checklistOps"]["plans"],
                                pack["prompts"]):
                self.assertEqual(plan["hook"]["hook_id"], pr["hook_id"])
            state, summ = supabase_sync.merge_pack_into_state(state, pack)
            self.assertEqual(summ["posts_added"], 3,
                             f"{day}: IDEA post har raat judna chahiye")
            hist, hooks = pack["promptHistory"], pack["hookHistory"]
        self.assertEqual(len(state["posts"]), 12)
        # App migrate top-level history uda de toh bhi prompts se mile
        migrated = {k: v for k, v in state.items()
                    if k not in ("nightlyPromptHistory",
                                 "nightlyHookHistory")}
        h2, hooks2 = supabase_sync.extract_histories(migrated)
        self.assertEqual(set(h2), seen_hash)
        for ch, lst in seen_hooks.items():
            self.assertEqual(hooks2[ch], lst)

    def test_nightly_run_state_pehle_padhta_hai(self):
        calls = []

        class FakeClient:
            ready = True
            url = "https://x.supabase.co"
            _key = "secret"
            state_id = "rishabh"
            row_source = "legacy"

            def fetch(self):
                calls.append("fetch")
                return {"noveltyLedger": [], "posts": [],
                        "nightlyPromptHistory": ["purana-hash"],
                        "nightlyHookHistory": {"snap": ["pov"]}}

            def upsert(self, state):
                calls.append("upsert")

            def upload_media(self, path, obj):
                return {"url": "https://x/" + obj}

            def upsert_generation_job(self, job):
                return {"ok": True}

        seen = {}
        old_build = nightly_pack.build_pack

        def fake_build(history=None, hook_history=None, **kw):
            calls.append("build_pack")
            seen["history"] = history
            seen["hooks"] = hook_history
            return {"built": "2026-12-14T20:30:00", "prompts": [],
                    "replyDrafts": [], "usage": {}, "trends": [],
                    "promptHistory": history, "hookHistory": hook_history,
                    "historySource": "supabase-state"}

        nightly_pack.build_pack = fake_build
        try:
            with tempfile.TemporaryDirectory() as td:
                summ = nightly_run.run(
                    env={"POSTING_ENABLED": "false",
                         "POSTING_NOT_BEFORE": "2026-12-16"},
                    client=FakeClient(),
                    out_dir=os.path.join(td, "gen"),
                    pack_path=os.path.join(td, "p.json"),
                    summary_path=os.path.join(td, "s.json"))
        finally:
            nightly_pack.build_pack = old_build
        self.assertEqual(calls[:2], ["fetch", "build_pack"])
        self.assertEqual(seen["history"], ["purana-hash"])
        self.assertEqual(seen["hooks"], {"snap": ["pov"]})
        self.assertTrue(summ["supabase"]["synced"])
        # pehla upsert generation se pehle + doosra aakhir mein
        self.assertGreaterEqual(calls.count("upsert"), 2)


class TestAceSongJob(unittest.TestCase):
    def setUp(self):
        self.old = dict(gj.ACE_SUBMITTERS)
        self.calls = []

    def tearDown(self):
        gj.ACE_SUBMITTERS.clear()
        gj.ACE_SUBMITTERS.update(self.old)

    def _fake(self, name, status="audio-ready", error=None):
        def submit(payload, out_dir, env, expected_version=None):
            self.calls.append((name, payload, dict(env)))
            os.makedirs(out_dir, exist_ok=True)
            if status == "audio-ready":
                path = os.path.join(out_dir, f"ace-{name}.mp3")
                # Asal audio (ffprobe acceptance) — nakli bytes nahi.
                import subprocess
                subprocess.check_call(
                    ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                     "-i", "sine=frequency=440:duration=6",
                     "-codec:a", "libmp3lame", path])
                return {"status": status, "audio_file": path}
            return {"status": status, "error": error or "Space down"}
        return submit

    # Legacy explicit-HF env fixture: the runtime must reject it fail-closed.
    ENV = {"ACE_ENABLED": "true", "ACE_ROUTE": "official",
           "HF_TOKEN": "test-token"}

    def test_lyrics_bina_blocked_purana_gaana_nahi(self):
        gj.ACE_SUBMITTERS["official"] = self._fake("official")
        with tempfile.TemporaryDirectory() as td:
            r = gj._run_song({"id": "s1", "title": "naya gaana"}, td,
                             dict(self.ENV))
        self.assertEqual(r["generation_status"], "WAITING_FOR_LYRICS")  # plain waiting band 24Dec
        self.assertEqual(r["song_wait_status"], "WAITING_FOR_LYRICS")
        self.assertIn("lyrics", r["generation_error"])
        self.assertEqual(self.calls, [])      # quota bilkul nahi jala

    def test_gate_env_aur_kaggle_submitter_env_ek(self):
        # The selected Kaggle route receives the caller's environment;
        # this is a mocked success and spends no external GPU quota.
        import kaggle_api
        fake = self._fake("kaggle")
        item = {"id": "s2", "lyrics": ["मोहब्बत", "मोहब्बत"],
                "bpm": 90, "duration": 45}
        env = dict(self.ENV, ACE_ROUTE="kaggle",
                   KAGGLE_USERNAME="testuser", KAGGLE_KEY="testkey123")
        with tempfile.TemporaryDirectory() as td:
            with patch.object(kaggle_api, "configured", return_value=True), \
                 patch.object(kaggle_api, "run_song_job", side_effect=fake):
                r = gj._run_song(item, td, env)
        self.assertEqual(r["generation_status"], "done")
        self.assertEqual(r["route"], "ace-step-kaggle-api")
        name, payload, submitted_env = self.calls[0]
        self.assertEqual(name, "kaggle")
        self.assertEqual(submitted_env["ACE_ROUTE"], "kaggle")
        self.assertEqual(submitted_env["KAGGLE_USERNAME"], "testuser")
        self.assertEqual(payload["bpm"], 90)
        self.assertEqual(payload["duration"], 45)
        self.assertIn("मोहब्बत", payload["lyrics"])

    def test_explicit_hf_routes_fail_closed_without_provider_calls(self):
        gj.ACE_SUBMITTERS["official"] = self._fake("official")
        gj.ACE_SUBMITTERS["fallback"] = self._fake("fallback")
        for route in ("official", "fallback"):
            with tempfile.TemporaryDirectory() as td:
                r = gj._run_song(
                    {"id": "s3", "lyrics": ["मोहब्बत"]}, td,
                    dict(self.ENV, ACE_ROUTE=route))
            self.assertEqual(r["generation_status"], "blocked")
            self.assertIn("HF ZeroGPU route disabled",
                          r["generation_error"])
        self.assertEqual(self.calls, [])

    def test_kaggle_failure_uses_configured_hf_spaces_backup(self):
        import kaggle_api
        gj.ACE_SUBMITTERS["fallback"] = self._fake("fallback")
        env = {"ACE_ENABLED": "true", "ACE_ROUTE": "kaggle",
               "KAGGLE_USERNAME": "testuser", "KAGGLE_KEY": "testkey123",
               "HF_TOKEN": "test-hf-token"}
        with tempfile.TemporaryDirectory() as td:
            with patch.object(kaggle_api, "configured", return_value=True), \
                 patch.object(kaggle_api, "run_song_job", return_value={
                     "status": "error",
                     "error": "Kaggle API: HTTP Error 429: quota rate limit"}):
                r = gj._run_song({"id": "s4", "lyrics": ["मोहब्बत"]},
                                 td, env)
            kaggle = os.path.join(td, "ace-kaggle-jobs.json")
            self.assertTrue(os.path.isfile(kaggle))
            jobs = json.load(open(kaggle, encoding="utf-8"))["jobs"]
            self.assertEqual(jobs[0]["id"], "s4")
            self.assertIn("मोहब्बत", jobs[0]["lyrics"])
        self.assertEqual(r["generation_status"], "done")
        self.assertEqual([call[0] for call in self.calls], ["fallback"])
        self.assertEqual(r["route"], "ace-step-hf-spaces-fallback")
        self.assertTrue(any("hf fallback" in a for a in r["attempts"]))

    def test_failed_hf_backup_preserves_kaggle_quota_wait(self):
        import kaggle_api
        gj.ACE_SUBMITTERS["fallback"] = self._fake(
            "fallback", status="error", error="Space unavailable")
        env = {"ACE_ENABLED": "true", "ACE_ROUTE": "kaggle",
               "KAGGLE_USERNAME": "testuser", "KAGGLE_KEY": "testkey123",
               "HF_TOKEN": "test-hf-token"}
        with tempfile.TemporaryDirectory() as td:
            with patch.object(kaggle_api, "configured", return_value=True), \
                 patch.object(kaggle_api, "run_song_job", return_value={
                     "status": "error",
                     "error": "Kaggle API: HTTP Error 429: quota rate limit"}):
                result = gj._run_song(
                    {"id": "s6", "lyrics": ["मोहब्बत"]}, td, env)
        self.assertEqual(result["generation_status"],
                         "WAITING_FOR_FREE_GPU")
        self.assertIn("HF Spaces backup", result["generation_error"])
        self.assertIn("Space unavailable", result["generation_error"])
        self.assertEqual([call[0] for call in self.calls], ["fallback"])

    def test_kaggle_poll_timeout_hf_backup_try_hota_hai(self):
        # Gehri jaanch 22 Dec: poll budget khatm = is run mein
        # Kaggle output nahi milega; HF (alag provider) backup
        # chalega, dusra Kaggle push nahi hoga.
        import kaggle_api
        gj.ACE_SUBMITTERS["fallback"] = self._fake("fallback")
        env = {"ACE_ENABLED": "true", "ACE_ROUTE": "kaggle",
               "KAGGLE_USERNAME": "testuser", "KAGGLE_KEY": "testkey123",
               "HF_TOKEN": "test-hf-token"}
        with tempfile.TemporaryDirectory() as td:
            with patch.object(kaggle_api, "configured", return_value=True), \
                 patch.object(kaggle_api, "run_song_job", return_value={
                     "status": "error", "existing_state": "running_timeout",
                     "error": "Kaggle poll budget khatm; kernel running"}):
                result = gj._run_song(
                    {"id": "s7", "lyrics": ["मोहब्बत"]}, td, env)
        self.assertEqual(result["generation_status"], "done")
        self.assertEqual([call[0] for call in self.calls], ["fallback"])
        self.assertEqual(result["route"], "ace-step-hf-spaces-fallback")

    def test_kaggle_failure_without_hf_credentials_skips_backup(self):
        import kaggle_api
        gj.ACE_SUBMITTERS["fallback"] = self._fake("fallback")
        env = {"ACE_ENABLED": "true", "ACE_ROUTE": "kaggle",
               "KAGGLE_USERNAME": "testuser", "KAGGLE_KEY": "testkey123"}
        with tempfile.TemporaryDirectory() as td:
            with patch.object(kaggle_api, "configured", return_value=True), \
                 patch.object(kaggle_api, "run_song_job", return_value={
                     "status": "error", "error": "Kaggle unavailable"}):
                result = gj._run_song(
                    {"id": "s5", "lyrics": ["मोहब्बत"]}, td, env)
        self.assertNotEqual(result.get("route"),
                            "ace-step-hf-spaces-fallback")
        self.assertEqual(self.calls, [])
        self.assertIn("backup not configured", result["generation_error"])

    def test_kaggle_html_audio_never_passes_qa(self):
        import kaggle_api
        def bad_audio(job, out_dir, env=None, expected_version=None):
            os.makedirs(out_dir, exist_ok=True)
            path = os.path.join(out_dir, "ace-song.mp3")
            with open(path, "wb") as f:
                f.write(b"<html>error</html>" + b"x" * 30000)
            return {"status": "audio-ready", "audio_file": path}
        with tempfile.TemporaryDirectory() as td:
            lyrics = [
                "अभी शौक़ के लिए लिखता हूँ",
                "कभी ज़रूरत बन जाएगी",
                "आज लफ़्ज़ों में बयान करता हूँ",
                "कल यही मोहब्बत बन जाएगी",
            ]
            with patch.object(kaggle_api, "configured", return_value=True), \
                 patch.object(kaggle_api, "run_song_job", side_effect=bad_audio), \
                 patch.dict(gj.ACE_SUBMITTERS, {"fallback": lambda *a: {
                     "status": "error", "error": "HF Spaces HTTP 500"}}):
                r = gj._run_song(
                    {"id": "s5", "lyrics": lyrics}, td,
                    dict(self.ENV, ACE_ROUTE="kaggle",
                         KAGGLE_USERNAME="testuser",
                         KAGGLE_KEY="testkey123"))
        self.assertNotEqual(r["generation_status"], "done")
        self.assertEqual(r.get("song_wait_status"), "QA_FAILED")

    def test_ek_raat_ek_gaana_cap(self):
        import kaggle_api
        state = {"noveltyLedger": [], "generation_jobs": [
            {"id": f"g{i}", "channel": "snap",
             "generation_kind": "song", "generation_status": "queued",
             "lyrics": ["मोहब्बत"]} for i in range(2)], "posts": []}
        fake = self._fake("kaggle")
        env = dict(self.ENV, ACE_ROUTE="kaggle",
                   KAGGLE_USERNAME="testuser", KAGGLE_KEY="testkey123",
                   GENERATION_JOBS_LIMIT="3")
        with tempfile.TemporaryDirectory() as td:
            with patch.object(kaggle_api, "configured", return_value=True), \
                 patch.object(kaggle_api, "run_song_job", side_effect=fake):
                jobs = gj.run_queued_jobs(state, td, env=env)
        self.assertEqual([j["generation_status"] for j in jobs],
                         ["done", "queued"])
        self.assertIn("ACE_SONGS_PER_NIGHT", jobs[1]["error"])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0][0], "kaggle")


class TestFluxThumbnail(unittest.TestCase):
    def test_thumbnail_kind_image_se_alag(self):
        self.assertEqual(gj.job_kind({"generation_kind": "thumbnail"}),
                         "thumbnail")

    def test_flux_key_bina_pillow_note_saaf(self):
        with tempfile.TemporaryDirectory() as td:
            r = gj._run_thumbnail(
                {"channel": "snap", "title": "Intezaar | SnapBakchod"},
                td, {})
            self.assertEqual(r["generation_status"], "done")
            self.assertIn("FLUX nahi chala", r["route"])
            self.assertIn("photo key nahi", r["generation_note"])
            self.assertEqual([v["variant"]
                              for v in r["thumbnail_variants"]],
                             ["A", "B"])
            from PIL import Image
            with Image.open(r["file"]) as img:
                self.assertEqual(img.size, (1280, 720))

    def test_require_flux_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            r = gj._run_thumbnail(
                {"channel": "snap", "title": "X", "require_flux": True},
                td, {})
        self.assertEqual(r["generation_status"], "blocked")
        self.assertIn("FLUX", r["generation_error"])

    def test_ramtech_par_flux_band(self):
        # CF key hone par bhi RamTech par FLUX call nahi jayegi
        old_routes = gen_images.ROUTES

        def boom(*a, **k):
            raise AssertionError("RamTech par FLUX chala!")

        gen_images.ROUTES = [("cloudflare", boom)]
        try:
            with tempfile.TemporaryDirectory() as td:
                r = gj._run_thumbnail(
                    {"channel": "ramtech", "title": "Cafe QR demo"}, td,
                    {"CLOUDFLARE_ACCOUNT_ID": "a",
                     "CLOUDFLARE_API_TOKEN": "t"})
        finally:
            gen_images.ROUTES = old_routes
        self.assertEqual(r["generation_status"], "done")
        self.assertIn("niyam se band", r["generation_note"])

    def test_snap_flux_bg_variant_c(self):
        from PIL import Image
        buf = io.BytesIO()
        # noise-jaisi tasveer taaki 5KB se badi ho
        img = Image.new("RGB", (1280, 720))
        px = img.load()
        for x in range(0, 1280, 4):
            for y in range(0, 720, 4):
                px[x, y] = (x % 256, y % 256, (x + y) % 256)
        img.save(buf, "PNG")
        png = buf.getvalue()
        self.assertGreater(len(png), 5000)
        seen = {}

        def fake_flux(prompt, w=768, h=1344, seed=42):
            seen.update(w=w, h=h, prompt=prompt)
            gen_images._last_cf_model = gen_images.CF_PHOTO_MODEL
            return png

        old_routes = gen_images.ROUTES
        gen_images.ROUTES = [("cloudflare", fake_flux),
                             ("pollinations", fake_flux)]
        try:
            with tempfile.TemporaryDirectory() as td:
                r = gj._run_thumbnail(
                    {"channel": "snap", "title": "Intezaar wali raat",
                     "topic": "hostel raat"}, td,
                    {"CLOUDFLARE_ACCOUNT_ID": "a",
                     "CLOUDFLARE_API_TOKEN": "t"})
        finally:
            gen_images.ROUTES = old_routes
        # Run #54 quota bachat: thumbnail bg 1024x576 (4 tile)
        self.assertEqual((seen["w"], seen["h"]), (1024, 576))
        self.assertEqual(r["generation_status"], "done")
        self.assertEqual(r["route"], "cloudflare-flux+thumbnail-engine")
        self.assertEqual(r.get("background_provider"),
                         "cloudflare-workers-ai")
        self.assertEqual(r.get("background_model"),
                         gen_images.CF_PHOTO_MODEL)
        self.assertTrue(r["artifact"].endswith("_C.png"))
        self.assertEqual([v["variant"]
                          for v in r["thumbnail_variants"]],
                         ["A", "B", "C"])

    def test_job_thumbnail_url_state_tak(self):
        state = {"noveltyLedger": [], "posts": [{"id": "p1", "channel": "snap",
                            "title": "Intezaar", "status": "IDEA",
                            "generation_status": "queued",
                            "generation_kind": "thumbnail"}]}
        with tempfile.TemporaryDirectory() as td:
            jobs = gj.run_queued_jobs(
                state, td, env={},
                uploader=lambda path, obj: {
                    "url": "https://x.supabase.co/" + obj})
        self.assertEqual(jobs[0]["generation_status"], "done")
        self.assertTrue(jobs[0]["thumbnail_url"].endswith(".png"))
        post = state["posts"][0]
        self.assertEqual(post["thumbnail_url"], jobs[0]["thumbnail_url"])
        self.assertIn("route:", post["analysisNote"])

    def test_nightly_thumbnail_gate(self):
        pack = {"prompts": [{"channel": "snap", "topic": "intezaar",
                             "hook_line": "Intezaar kabhi khatm nahi"}]}
        with tempfile.TemporaryDirectory() as td:
            band = nightly_run._nightly_thumbnails(pack, {}, None, td)
            self.assertEqual(band, [])
            khula = nightly_run._nightly_thumbnails(
                pack, {"THUMBNAIL_NIGHTLY": "true"},
                lambda path, obj: {"url": "https://x/" + obj}, td)
            # 19 Dec final jaanch ka naya sach: bina asal photo bg
            # Snap thumbnail preview-only hai — URL post/prompt par
            # jaan-boojh kar nahi lagta (generation_jobs
            # make_prompt_thumbnail), warna Pillow-only thumbnail
            # Approval-ready jaisa dikhega.
            self.assertEqual(len(khula), 1)
            self.assertEqual(khula[0]["thumbnail_url"], "")
            self.assertIn("preview-only", khula[0]["note"])
            self.assertFalse(pack["prompts"][0].get("thumbnail_url"))
            # Gate khula hone par asal URL raasta bhi parkho:
            # RamTech par AI bg niyam se band hai, preview-only
            # nahi, isliye thumbnail URL banta aur prompt tak jata hai.
            pack2 = {"prompts": [{"channel": "ramtech",
                                  "topic": "cafe qr demo",
                                  "hook_line": "Cafe QR demo"}]}
            khula2 = nightly_run._nightly_thumbnails(
                pack2, {"THUMBNAIL_NIGHTLY": "true"},
                lambda path, obj: {"url": "https://x/" + obj}, td)
        self.assertEqual(len(khula2), 1)
        self.assertTrue(khula2[0]["thumbnail_url"].endswith(".png"))
        self.assertEqual(pack2["prompts"][0]["thumbnail_url"],
                         khula2[0]["thumbnail_url"])


if __name__ == "__main__":
    unittest.main()
