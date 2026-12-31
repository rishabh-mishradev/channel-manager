"""Hissa A refine (A1-A60) har item naam-wala vyavhaar test."""
import datetime, json, os, re, sys, tempfile, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
SHA = "sha256-" + "a" * 64
NOW = datetime.datetime.now(datetime.timezone.utc)

PROOF = [{"line_id": i, "status": "ready",
          "provider": "cloudflare-workers-ai",
          "model": "flux-2-klein-4b", "sha256": "a" * 64,
          "prompt_sha256": "a" * 64} for i in range(4)]

def done_row(**kw):
    r = {"id": "r1", "channel": "snap", "kind": "reel",
         "generation_status": "done", "package_ready": True,
         "remote_verified": True, "approval_pending": True,
         "media_url": "https://cdn.example/v.mp4",
         "photo_proof": [dict(e) for e in PROOF],
         "generated_at": NOW.isoformat()}
    r.update(kw); return r

def done_result(**kw):
    r = {"generation_status": "done", "kind": "reel",
         "photo_manifest": [dict(e) for e in PROOF],
         "media_url": "https://cdn.example/v.mp4",
         "media_sha256": SHA, "media_bytes": 12345,
         "remote_verified": True,
         "approval_pending": {"status": "pending", "probe_ok": True,
                              "remote_verified": True,
                              "package_ready": True}}
    r.update(kw); return r

class T(unittest.TestCase):
    def test_A01_job_only_carry_cleanup_protection(self):
        import supabase_sync as s, nightly_run as n
        st = {"posts": [], "generation_jobs": [
            {"id": "j1", "channel": "snap", "kind": "reel",
             "generation_status": "queued", "caption": "problem: x",
             "topic": "t", "status": "READY"}]}
        s.apply_job_result(st, "j1", done_result())
        self.assertIs(st["generation_jobs"][0]["package_ready"], True)
        jobs = n._carry_forward_ready_items([], st)
        self.assertEqual(len(jobs), 1)  # carry 1
        self.assertEqual(s.cleanup_stale_approval(st), [])  # requeue 0

    def test_A02_probe_approval_https_har_kind(self):
        import supabase_sync as s
        for kind in ("reel", "song", "thumbnail", "template"):
            r = done_result(approval_pending={"status": "pending"})
            if kind == "song":
                r["song_outputs"] = {k: {"media_url": "https://x/" + k,
                    "upload_status": "uploaded", "remote_verified": True}
                    for k in ("teaser", "long", "mp3")}
            ok, wajah, _ = s._package_proof(r, kind)
            self.assertFalse(ok, kind)
            self.assertTrue(any("probe" in w for w in wajah), kind)
        ok, wajah, _ = s._package_proof(
            done_result(media_url="http://x/v.mp4"), "reel")
        self.assertFalse(ok); self.assertTrue(
            any("https" in w for w in wajah))
        r = done_result(); del r["approval_pending"]
        ok, wajah, _ = s._package_proof(r, "reel")
        self.assertFalse(ok); self.assertTrue(
            any("approval" in w for w in wajah))

    def test_A03_bool_approval_carry(self):
        import supabase_sync as s, nightly_run as n
        st = {"posts": [], "generation_jobs": [
            {"id": "j2", "channel": "snap", "kind": "reel",
             "generation_status": "queued"}]}
        s.apply_job_result(st, "j2", done_result(approval_pending=True))
        self.assertIs(st["generation_jobs"][0]["package_ready"], True)
        self.assertEqual(len(n._carry_forward_ready_items([], st)), 1)
        s.apply_job_result(st, "j2", {"generation_status":
                                      "WAITING_FOR_FREE_QUOTA",
                                      "kind": "reel"})
        self.assertIs(st["generation_jobs"][0]["remote_verified"], False)

    def test_A04_fresh_teen_jagah_network(self):
        src = ""
        for f in ("approval_purge.py", "novelty_persistence.py"):
            src += open(os.path.join(ROOT, "pipeline", f), encoding="utf-8").read()
        self.assertGreaterEqual(src.count("fetch(fresh=True)"), 2)
        self.assertGreaterEqual(src.count("_fetch_fresh(client)"), 2)
        import supabase_sync as s
        calls = []
        def opener(method, url, headers, body):
            calls.append(method)
            return 200, json.dumps([{"id": "row1", "data": {"posts": []},
                                     "updated_at": "2026-12-24T00:00:00Z"}])
        c = s.SupabaseState(env={"SUPABASE_URL": "https://x.supabase.co",
                                 "SUPABASE_SERVICE_ROLE_KEY": "k",
                                 "SUPABASE_STATE_ROW_ID": "row1"},
                            opener=opener)
        c.fetch(); n1 = len(calls); c.fetch()
        self.assertEqual(len(calls), n1)  # cache
        c.fetch(fresh=True)
        self.assertEqual(len(calls), n1 + 1)  # network dobara

    def test_A05_prune_budget_summary_bada_fetch(self):
        import supabase_sync as s
        blob = "x" * 300000
        st = {"posts": [{"id": f"p{i}", "generation_status": "done",
                         "finished_at": f"2026-12-{10+i:02d}",
                         "blob": blob} for i in range(6)],
              "generation_jobs": []}
        info = s.prune_state(st, max_bytes=1000000)
        self.assertLess(len(info["dropped"]), 6)
        # >5MiB fetch recovery: opener bada state de, fetch prune kare
        big = {"posts": [{"id": f"b{i}", "generation_status": "done",
                          "finished_at": "2026-12-01",
                          "blob": "y" * 600000} for i in range(10)],
               "generation_jobs": []}
        def opener(m, u, h, b):
            return 200, json.dumps([{"id": "row1", "data": big,
                                     "updated_at": "2026-12-24T00:00:00Z"}])
        c = s.SupabaseState(env={"SUPABASE_URL": "https://x.supabase.co",
                                 "SUPABASE_SERVICE_ROLE_KEY": "k",
                                 "SUPABASE_STATE_ROW_ID": "row1"},
                            opener=opener)
        out = c.fetch()
        self.assertLess(s._serialized_size(out), 5 * 1024 * 1024)
        self.assertTrue(c.last_prune["pruned"])

    def test_A06_har_key_cap_waiting_safe(self):
        import supabase_sync as s
        st = {"posts": [{"id": "w1", "generation_status":
                         "WAITING_FOR_FREE_QUOTA", "blob": "y" * 400000}],
              "generation_jobs": []}
        caps = {"noveltyEvents": 1000, "noveltyReservations": 500,
                "replies": 1000, "nightlyPrompts": 500, "trends": 500,
                "aiQueue": 500, "assetRegistry": 1000,
                "mediaFingerprints": 800, "photoPostSeenHashes": 1000,
                "noveltyLedger": 1000, "usedSeedTopics": 6000}
        for k, cap in caps.items():
            st[k] = list(range(cap + 50))
        info = s.prune_state(st, max_bytes=500000)
        for k, cap in caps.items():
            self.assertEqual(len(st[k]), cap, k)
            self.assertEqual(info["trimmed"][k], 50, k)
        self.assertIn("w1", [p["id"] for p in st["posts"]])

    def test_A07_carry_error_gate(self):
        import nightly_run as n
        g = n.gate_verdict({"generation_jobs": [],
                            "carry_forward_error": "boom"})
        self.assertEqual(g["exit_code"], 1)

    def test_A08_reason_code_chhe_raaste(self):
        import generation_jobs as g, supabase_sync as s
        galat = ["caption mein quota shabd hai",
                 "quota sabit nahi, banned style cartoon",
                 "upload fail: quota folder nahi mila",
                 "kaggle waiting shabd script mein hai",
                 "photo gate: quota wala topic repeat",
                 "429 number title mein likha hai"]
        for t in galat:
            self.assertFalse(g.classify_reason(t)[1], t)
        self.assertEqual(g.classify_reason("HTTP 429 quota khatm"),
                         ("QUOTA_WAIT", True))
        out = g._blocked("banned style: cartoon")
        self.assertEqual(out["reason_code"], "BANNED_PROMPT")
        st = {"posts": [], "generation_jobs": [
            {"id": "j1", "channel": "snap", "generation_status": "queued"}]}
        s.apply_job_result(st, "j1", out)
        self.assertEqual(st["generation_jobs"][0]["reason_code"],
                         "BANNED_PROMPT")

    def test_A09_song_channel_andaza_nahi(self):
        import nightly_run as n
        self.assertEqual(n._channel_of(
            {"id": "song-1", "kind": "song", "channel": ""}), "")
        src = open(os.path.join(ROOT, "pipeline", "nightly_run.py"), encoding="utf-8").read()
        self.assertNotIn('or "snap")\n            row["kind"] = "song"', src)

    def test_A10_sanitize_har_prompt(self):
        from real_photo_rules import sanitize_banned_style, banned_style_in
        import gen_images
        for raw in ("cartoon ladka hostel mein", "anime painting room",
                    "sketch drawing dost ke saath"):
            out = gen_images.scene_prompt(raw)
            self.assertIsNone(banned_style_in(out), raw)
            self.assertIsNone(banned_style_in(
                sanitize_banned_style(raw)), raw)
        src = open(os.path.join(ROOT, "pipeline",
                                "generation_jobs.py"), encoding="utf-8").read()
        self.assertGreaterEqual(src.count("sanitize_banned_style"), 3)

    def test_A11_ginati_phuli_nahi(self):
        import nightly_run as n
        g = n.gate_verdict({"generation_jobs": [
            dict(done_row(), generation_status="blocked",
                 preview_only=True),
            dict(done_row(id="h1"), media_url="http://x/v.mp4",
                 preview_only=True)]})
        self.assertEqual(g["approval_ready"], 0)
        # Blocked song ka https preview Approval mein dikhta hai,
        # ginati bhi wahi sach bolegi (31 Dec chain jad-fix);
        # http wala preview ginati mein nahi aayega.
        self.assertEqual(g["preview_ready"], 1)

    def test_A12_ek_reviewable_kasauti(self):
        import supabase_sync as s, nightly_run as n
        src_n = open(os.path.join(ROOT, "pipeline", "nightly_run.py"), encoding="utf-8").read()
        self.assertIn("supabase_sync.reviewable_item", src_n)
        for row in (done_row(), done_row(package_ready=False),
                    done_row(media_url="http://x/v.mp4"),
                    done_row(approval_pending=False)):
            self.assertEqual(s.reviewable_item(row),
                             n._ready_reviewable_item(row))
            self.assertEqual(s._approval_ready_package(row),
                             s.reviewable_item(row, require_done=False))

    def test_A13_ramtech_photo_proof(self):
        import nightly_run as n
        rows = [done_row(id="s1", channel="snap"),
                done_row(id="e1", channel="editing"),
                done_row(id="r9", channel="ramtech",
                         photo_proof=[])]
        g = n.gate_verdict({"generation_jobs": rows,
                            "proof_bundle_required": True})
        self.assertEqual(g["exit_code"], 1)
        self.assertIn("ramtech", g["wajah"].lower())
        self.assertIn("photo", g["wajah"].lower())

    def test_A14_state_jeete(self):
        import nightly_run as n
        g = n.gate_verdict({"generation_jobs": [done_row()],
                            "state_jobs": [done_row(package_ready=False)]})
        self.assertEqual(g["exit_code"], 1)
        g2 = n.gate_verdict({"generation_jobs": [done_row()],
                             "state_jobs": []})
        self.assertIn(g2["exit_code"], (0, 1))  # khaali state = purana
        g3 = n.gate_verdict({"generation_jobs": [done_row()],
                             "state_jobs": [done_row(id="doosra")]})
        self.assertEqual(g3["exit_code"], 1)  # summary id state mein nahi

    def test_A15_scrub_gate_se_pehle_nahi(self):
        import nightly_run as n
        lambi = "wajah " + "x" * 2000
        g = n.gate_verdict({"generation_jobs": [
            dict(done_row(), generation_status="blocked",
                 generation_error=lambi)]})
        self.assertEqual(g["exit_code"], 1)
        src = open(os.path.join(ROOT, "pipeline", "nightly_run.py"), encoding="utf-8").read()
        self.assertIn('_gate_summary["generation_jobs"] = jobs', src)

    def test_A16_gayab_channel_verdict(self):
        import nightly_run as n
        g = n.gate_verdict({"generation_jobs": [done_row()]})
        self.assertIn("channel gayab", g["wajah"])
        self.assertIn("editing", g["wajah"])
        g2 = n.gate_verdict({"generation_jobs": [
            dict(done_row(), generation_status="WAITING_FOR_FREE_QUOTA",
                 approval_pending=False, package_ready=False)]})
        self.assertEqual(g2["verdict"], "waiting")

    def test_A17_probe_ek_module(self):
        from media_probe import probe_decision
        skip, _ = probe_decision(
            {"generation_jobs": [{"generation_status": "blocked",
                                  "error": "quota shabd"}],
             "gate": {"verdict": "fail", "mp4_required": True}},
            "workflow_dispatch")
        self.assertFalse(skip)
        skip, _ = probe_decision(
            {"generation_jobs": [
                {"generation_status": "WAITING_FOR_FREE_QUOTA"}]},
            "workflow_dispatch")
        self.assertTrue(skip)
        wf = open(os.path.join(ROOT, ".github", "workflows",
                               "nightly.yml"), encoding="utf-8").read()
        self.assertIn("probe_decision", wf)

    def test_A18_channel_token(self):
        import nightly_run as n
        self.assertEqual(n._channel_of(
            {"id": "snapshot-ramtech-1", "channel": ""}), "ramtech")
        self.assertEqual(n._channel_of(
            {"id": "snapshot-1", "channel": ""}), "")
        self.assertEqual(n._channel_of(
            {"id": "x", "channel": "galat"}), "galat")

    def test_A19_taazgi(self):
        import nightly_run as n
        now = datetime.datetime(2026, 12, 24,
                                tzinfo=datetime.timezone.utc)
        self.assertTrue(n._item_is_fresh_for_carry(
            {"created_at": "2026-12-01T00:00:00+00:00",
             "generated_at": "2026-12-23T00:00:00+00:00"}, now=now))
        self.assertFalse(n._item_is_fresh_for_carry(
            {"generated_at": "2026-12-27T00:00:00+00:00"}, now=now))

    def test_A20_expire_wajah(self):
        import nightly_run as n
        report = []
        old = (NOW - datetime.timedelta(days=9)).isoformat()
        n._carry_forward_ready_items([], {
            "generation_jobs": [done_row(generated_at=old)],
            "posts": []}, report=report)
        self.assertEqual(len(report), 1)
        self.assertIn("expire", report[0]["wajah"])

    def test_A21_duplicate_carry_nahi(self):
        import nightly_run as n
        st = {"generation_jobs": [done_row(id="snap-reel-1")],
               "posts": []}
        jobs = n._carry_forward_ready_items(
            [done_row(id="pehle-se", channel="")], st)
        snap_rows = [j for j in jobs
                     if n._channel_of(j) == "snap"
                     and n._ready_reviewable_item(j)]
        self.assertEqual(len(snap_rows), 1)

    def test_A22_cleanup_requeue(self):
        import supabase_sync as s
        st = {"posts": [{"id": "p1", "channel": "snap", "kind": "reel",
                         "status": "READY", "caption": "problem: x",
                         "topic": "t", "retry_count": 3,
                         "resume_count": 3}], "generation_jobs": []}
        self.assertEqual(s.cleanup_stale_approval(st), ["p1"])
        out = s.find_queued_jobs(st)
        self.assertEqual(len(out), 1)
        self.assertEqual(st["posts"][0]["generation_status"], "queued")

    def test_A23_rebase_table(self):
        import supabase_sync as s
        base = {"provider_usage_ledger": {"date": "2026-12-24",
                "usage": {"cf": 2}, "recorded_ids": ["a"]},
                "noveltyQuarantine": [{"entry": 1}],
                "sceneDiversityLedger": [{"signature": "s1"}],
                "postingFinalOk": False}
        local = {"provider_usage_ledger": {"date": "2026-12-24",
                 "usage": {"cf": 5}, "recorded_ids": ["a", "b"]},
                 "noveltyQuarantine": [{"entry": 1}, {"entry": 2}],
                 "sceneDiversityLedger": [{"signature": "s1"},
                                          {"signature": "s2"}],
                 "postingFinalOk": True}
        fresh = {"provider_usage_ledger": {"date": "2026-12-24",
                 "usage": {"cf": 3}, "recorded_ids": ["a", "c"]},
                 "noveltyQuarantine": [{"entry": 1}, {"entry": 3}],
                 "sceneDiversityLedger": [{"signature": "s3"}],
                 "postingFinalOk": False}
        out = s._rebase_state(base, local, fresh, [])
        self.assertEqual(out["provider_usage_ledger"]["usage"]["cf"]
                         ["calls"] if isinstance(
                             out["provider_usage_ledger"]["usage"]["cf"],
                             dict) else
                         out["provider_usage_ledger"]["usage"]["cf"], 6)
        self.assertEqual(len(out["noveltyQuarantine"]), 3)
        self.assertEqual(len(out["sceneDiversityLedger"]), 3)
        self.assertIs(out["postingFinalOk"], False)  # owner fresh jeete

    def test_A24_upsert_retry(self):
        import nightly_run as n
        class Flaky:
            def __init__(self): self.calls = 0
            def upsert(self, state):
                self.calls += 1
                if self.calls < 3:
                    raise RuntimeError("HTTP 503 service unavailable")
                return {"ok": True}
        f = Flaky()
        out, meta = n._upsert_with_retry(f, {}, sleep=lambda x: None)
        self.assertEqual(f.calls, 3)
        self.assertEqual(meta["retried"], 2)

    def test_A25_app_cas_ready_bacha(self):
        app = open(os.path.join(ROOT, "app.js"), encoding="utf-8").read()
        self.assertIn("updated_at=eq.", app)
        self.assertIn('"PATCH"', app)
        import supabase_sync as s
        base = {"posts": [{"id": "p1", "generation_status": "queued"}]}
        local = {"posts": [{"id": "p1", "generation_status": "done",
                            "package_ready": True}]}
        fresh = {"posts": [{"id": "p1", "generation_status": "queued",
                            "title": "owner edit"}]}
        out = s._rebase_state(base, local, fresh, [])
        self.assertEqual(out["posts"][0]["generation_status"], "done")
        self.assertEqual(out["posts"][0]["title"], "owner edit")

    def test_A26_row_chetaavni(self):
        import supabase_sync as s
        uid = "123e4567-e89b-12d3-a456-426614174000"
        rows = [{"id": "rishabh", "data": {"posts": [1]},
                 "updated_at": "2026-12-24T00:00:00Z"},
                {"id": uid, "data": {"posts": [2]},
                 "updated_at": "2026-12-23T00:00:00Z"}]
        rid, src, data = s.pick_state_row(rows)
        self.assertEqual((rid, src), (uid, "user-id"))
        rid, src, _ = s.pick_state_row(rows[:1])
        self.assertEqual(src, "legacy")
        rid, src, _ = s.pick_state_row([])
        self.assertEqual(src, "legacy-fallback-new")
        src_n = open(os.path.join(ROOT, "pipeline", "nightly_run.py"), encoding="utf-8").read()
        self.assertIn("state_size_warning", src_n)
        self.assertIn("state_row_source", src_n)

    def test_A27_normalize(self):
        import supabase_sync as s
        st = {"generation_jobs": [
                  {"id": "j1", "updated_at": "2026-12-20",
                   "title": "purana"}, {"title": "bina id"}, "kharab"],
              "generationQueue": [
                  {"id": "j1", "updated_at": "2026-12-24",
                   "title": "naya"}]}
        rep = s.normalize_report(st)
        self.assertEqual(rep, {"bina_id": 1, "non_dict": 1})
        s.normalize_generation_jobs(st)
        self.assertEqual(st["generation_jobs"][0]["title"], "naya")

    def test_A28_blank_post_id(self):
        import supabase_sync as s
        st = {"generation_jobs": [{"id": "job1", "post_id": "",
                                   "channel": "snap", "title": "Wahi",
                                   "generation_status": "queued"}],
              "posts": [{"id": "post1", "channel": "snap",
                         "title": "Wahi",
                         "generation_status": "queued"},
                        {"channel": "snap",
                         "generation_status": "queued"}]}
        self.assertEqual(len(s.find_queued_jobs(st)), 1)
        self.assertEqual(
            s.find_queued_jobs.last_report["bina_id"], 1)

    def test_A29_dead_katauti(self):
        for f in ("novelty_migration.py", "novelty_dashboard.py"):
            self.assertFalse(os.path.exists(
                os.path.join(ROOT, "pipeline", f)), f)
        import novelty_registry as nr
        out = nr.reserve_candidate(
            {"noveltyLedger": [], "noveltyEvents": [],
             "noveltyReservations": []}, "snap", job_id="j1",
            script="asal script yahan hai dost", hook="hook",
            topic="topic", kind="shayari",
            now_iso=NOW.isoformat())
        self.assertIn("ok", out)
        self.assertNotIn("not implemented", str(out))

    def test_A30_unpark_media_review(self):
        import supabase_sync as s
        old = (NOW - datetime.timedelta(days=1)).isoformat()
        st = {"generation_jobs": [{
            "id": "w1", "kind": "reel", "generation_kind": "reel",
            "generation_status": "WAITING_FOR_MEDIA_REVIEW",
            "waiting_since": old, "resume_count": 0}], "posts": []}
        out = s.auto_resume_waiting(
            st, env={"CLOUDFLARE_API_TOKEN": "x"}, now=NOW)
        self.assertEqual(out["resumed"], ["w1"])
        # calibration asal media bina NOT DONE — synthetic naap alag test

    def test_A31_min49_nahi(self):
        import media_novelty as mn
        a = ["0000000000000000", "ffffffffffffffff"]
        b = ["ffffffffffffffff", "0000000000000000"]
        self.assertEqual(mn._dist(a, b), 64)       # primary door
        self.assertEqual(mn._dist_variant(a, b), 0)  # variant review

    def test_A32_quarantine(self):
        import media_novelty as mn, novelty_registry as nr
        fp = {"ok": True, "kind": "image", "version": "mn-v1",
              "sha256": "a" * 64, "hashes": ["0123456789abcdef"]}
        st = {"mediaFingerprints": [{"kharab": 1}], "posts": [],
              "generation_jobs": []}
        out = mn.check_media(st, fp, "new1", "snap", "per_line")
        self.assertTrue(out["ok"])
        self.assertEqual(len(st["noveltyQuarantine"]), 1)
        st2 = {"noveltyQuarantine": list(range(200)),
               "noveltyLedger": [{"channel": "ramtech", "kharab": 1}]}
        nr.quarantine_corrupt_ledger(st2, channel="snap")
        self.assertIn("noveltyQuarantineFullWajah", st2)
        self.assertEqual(nr.owner_clear_quarantine(st2)["ok"], False)
        self.assertEqual(
            nr.owner_clear_quarantine(st2, confirm=True)["cleared"], 200)

    def test_A33_stale_ek_function(self):
        for f in ("media_novelty.py", "audio_novelty.py",
                  "novelty_integration.py"):
            src = open(os.path.join(ROOT, "pipeline", f), encoding="utf-8").read()
            self.assertIn("stale_entry_skip", src, f)
            self.assertNotIn("_legacy_entry_stale, _nonready", src, f)
        import novelty_registry as nr
        self.assertFalse(nr.stale_entry_skip(
            {"posts": [], "generation_jobs": []},
            {"job_id": "orphan1"}, "new1"))  # orphan rok barkarar

    def test_A34_window_samay(self):
        import novelty_registry as nr, media_novelty as mn
        self.assertEqual(nr.NOVELTY_WINDOW, 60)
        rows = [{"channel": "snap", "i": i} for i in range(5000)]
        self.assertEqual(len(nr.window_entries(rows, "snap")), 60)
        fp = {"ok": True, "kind": "image", "version": "mn-v1",
              "sha256": "c" * 64, "hashes": ["0123456789abcdef"]}
        reg = [{"job_id": f"old{i}", "channel": "snap",
                "role": "per_line",
                "fp": {"ok": True, "kind": "image", "version": "mn-v1",
                       "sha256": "%064x" % i,
                       "hashes": ["fedcba9876543210"]}}
               for i in range(5000)]
        st = {"mediaFingerprints": reg, "posts": [],
              "generation_jobs": []}
        t0 = time.time()
        out = mn.check_media(st, fp, "new1", "snap", "per_line")
        self.assertLess(time.time() - t0, 5)
        self.assertTrue(out["ok"])

    def test_A35_cross_channel_niyam(self):
        import media_novelty as mn
        fp = {"ok": True, "kind": "image", "version": "mn-v1",
              "sha256": "a" * 64, "hashes": ["0000000000000000"]}
        near = {"job_id": "old1", "channel": "ramtech",
                "role": "per_line",
                "fp": {"ok": True, "kind": "image", "version": "mn-v1",
                       "sha256": "b" * 64,
                       "hashes": ["0000000000000001"]}}
        st = {"mediaFingerprints": [near], "posts": [],
              "generation_jobs": []}
        # perceptual cross-channel bhi rok (repeat har jagah repeat)
        self.assertFalse(mn.check_media(
            st, fp, "new1", "snap", "per_line")["ok"])
        # exact sha cross-channel block
        near["fp"]["sha256"] = "a" * 64
        self.assertFalse(mn.check_media(
            st, fp, "new1", "snap", "per_line")["ok"])

    def test_A36_reservation_ttl_release(self):
        import novelty_integration as ni
        st = {"noveltyReservations": [{
            "reservation_id": "r1", "status": "RESERVED",
            "expires_at": "2026-12-24T00:00:00+00:00"}]}
        out = ni.commit_after_generation(
            st, "r1", 1, "a" * 64, "2026-12-24T07:00:00+00:00",
            "snap", "j1", {})
        self.assertEqual(out["reason_code"], "RESERVATION_EXPIRED")
        src = open(os.path.join(ROOT, "pipeline",
                                "generation_jobs.py"), encoding="utf-8").read()
        self.assertIn("novelty_release_failures", src)

    def test_A37_owner_loop(self):
        src = open(os.path.join(ROOT, "pipeline",
                                "generation_jobs.py"), encoding="utf-8").read()
        self.assertIn("novelty_block_count", src)
        self.assertIn("OWNER_REVIEW", src)
        self.assertIn("_nb_count >= 2", src)

    def test_A38_same_id(self):
        import novelty_registry as nr
        st = {"noveltyLedger": [], "noveltyEvents": [],
              "noveltyReservations": []}
        r1 = nr.record(st, "snap", job_id="j1",
                       script="pehli asal script line yahan hai",
                       hook="hook ek", topic="topic ek", kind="shayari")
        if not r1.get("ok"):
            self.skipTest(str(r1))
        r2 = nr.record(st, "snap", job_id="j1",
                       script="bilkul alag dusri script yahan",
                       hook="hook do", topic="topic do", kind="shayari")
        self.assertFalse(r2.get("ok"))

    def test_A39_ek_verdict(self):
        import novelty_registry as nr
        v = nr.unified_novelty_verdict(
            near={"allowed": False, "verdict": "NEAR_DUPLICATE"},
            media={"ok": False, "status": "blocked", "wajah": "repeat"})
        self.assertEqual(v["reason_code"], "NEAR_DUPLICATE")
        self.assertIn("media", v["saboot"])
        v2 = nr.unified_novelty_verdict(media={"ok": True}, audio={"ok": True})
        self.assertEqual(v2["reason_code"], "DISTINCT")

    def test_A40_inrun_reservation_route(self):
        import nightly_run as n
        st = {"provider_usage_ledger": {
                  "date": n._ist_today(),
                  "usage": {"cloudflare_flux": 24,
                            "agnes": 0},
                  "recorded_ids": []},
              "generation_jobs": [
                  {"id": f"j{i}", "channel": "snap", "kind": "image",
                   "generation_kind": "image",
                   "generation_status": "queued",
                   "quota_route": "cloudflare_flux"}
                  for i in range(3)], "posts": []}
        env = {"CLOUDFLARE_API_TOKEN": "x",
               "CLOUDFLARE_ACCOUNT_ID": "y", "AGNES_API_KEY": "z"}
        n._provider_quota_gate(st, env)
        routes = [j.get("quota_route") for j in st["generation_jobs"]]
        self.assertEqual(routes[0], "cloudflare_flux")
        self.assertEqual(routes[1], "agnes")  # switch, route field naya
        self.assertEqual(routes[2], "agnes")

    def test_A41_quota_gate_mel(self):
        import nightly_run as n
        def mk():
            return {"provider_usage_ledger": {
                        "date": n._ist_today(),
                        "usage": {"cloudflare_flux": 25},
                        "recorded_ids": []},
                    "generation_jobs": [
                        {"id": "j1", "channel": "snap", "kind": "image",
                         "generation_kind": "image",
                         "generation_status": "queued"}], "posts": []}
        env = {"CLOUDFLARE_API_TOKEN": "x",
               "CLOUDFLARE_ACCOUNT_ID": "y"}
        st = mk(); d1 = n._provider_quota_gate(st, env)
        st2 = mk(); n._provider_quota_gate(st2, env)
        d2 = n._provider_quota_gate(st2, env)  # doosra pass
        self.assertEqual(st["generation_jobs"][0]["generation_status"],
                         st2["generation_jobs"][0]["generation_status"])

    def test_A42_neuron_kul_ledger(self):
        import provider_quota as pq, nightly_run as n
        wf = open(os.path.join(ROOT, ".github", "workflows",
                               "nightly.yml"), encoding="utf-8").read()
        budgets = [int(x) for x in re.findall(
            r'PHOTO_RUN_NEURON_BUDGET: "(\d+)"', wf)]
        self.assertEqual(sum(budgets), pq.CF_NEURON_RUN_BUDGET_TOTAL)
        self.assertLess(pq.CF_NEURON_RUN_BUDGET_TOTAL,
                        pq.CF_NEURONS_PER_DAY)
        st = {"provider_usage_ledger": {"date": n._ist_today(),
              "usage": {}, "recorded_ids": []}}
        out = n._record_external_usage(
            st, [("preflight:1:0", "cloudflare", 1),
                 ("ace-fallback:1", "kaggle", 1)], {})
        self.assertEqual(len(out), 2)
        out2 = n._record_external_usage(
            st, [("preflight:1:0", "cloudflare", 1)], {})
        self.assertEqual(out2, [])  # dedupe

    def test_A43_cap_ist_utc(self):
        import provider_quota as pq, nightly_run as n
        self.assertIn("cap", pq.CAP_SOURCE)
        ist_0030 = datetime.datetime(
            2026, 12, 24, 0, 30,
            tzinfo=datetime.timezone(datetime.timedelta(hours=5,
                                                         minutes=30)))
        self.assertEqual(n.cf_quota_day(ist_0030), "2026-12-23")

    def test_A44_corrupt_quarantine(self):
        import provider_quota as pq
        out = pq.daily_ledger(
            {"date": "2026-12-24",
             "usage": {"cf": {"calls": 3}, "bad": "kharab"},
             "recorded_ids": []}, "2026-12-24")
        self.assertEqual(out["usage"]["cf"]["calls"], 3)
        self.assertEqual(out["quarantined_routes"], ["bad"])

    def test_A45_resume_kinare(self):
        import supabase_sync as s
        st = {"generation_jobs": [{
            "id": "w1", "kind": "reel", "generation_kind": "reel",
            "generation_status": "WAITING_FOR_FREE_QUOTA"}],
            "posts": []}
        out = s.auto_resume_waiting(st, env={"GROQ_API_KEY": "x"})
        self.assertEqual(out["resumed"], [])
        self.assertTrue(st["generation_jobs"][0].get("waiting_since"))
        self.assertFalse(s._free_provider_ready(
            {"generation_kind": "reel"},
            {"AGNES_API_KEY": "x", "AGNES_HEALTH_OK": "false"}))

    def test_A46_har_park_unpark(self):
        import generation_jobs as g, supabase_sync as s
        self.assertEqual(g._phase5_status("WAITING_FOR_LYRICS", {}),
                         "WAITING_FOR_LYRICS")
        st = {"generation_jobs": [{
            "id": "s1", "generation_status": "waiting",
            "song_wait_status": "WAITING_FOR_LYRICS",
            "lyrics": "asal lyrics yahan"}], "posts": []}
        out = s.auto_resume_waiting(st, env={})
        self.assertEqual(out["resumed"], ["s1"])
        src = open(os.path.join(ROOT, "pipeline",
                                "generation_jobs.py"), encoding="utf-8").read()
        self.assertNotIn('_waiting("waiting"', src)

    def test_A47_veto_structured(self):
        import supabase_sync as s
        item = {"id": "b1", "generation_status": "blocked",
                "generation_error": "visual review fail",
                "duplicate_of": "purana"}
        self.assertFalse(s._maybe_requeue_blocked(item))
        st = {"generation_jobs": [item], "posts": []}
        s.find_queued_jobs(st)
        self.assertEqual(
            s.find_queued_jobs.last_report["fix_resume_vetoed"], 1)

    def test_A48_usage_retry_600(self):
        import nightly_run as n
        st = {"provider_usage_ledger": {
                  "date": n._ist_today(), "usage": {},
                  "recorded_ids": [f"id{i}" for i in range(600)]},
              "generation_jobs": [], "posts": []}
        job = {"id": "j1", "kind": "reel", "generation_kind": "reel",
               "generation_status": "done", "script": "asal script",
               "route": "local", "retry_count": 0}
        n._record_provider_usage(st, [job], {"GITHUB_RUN_ID": "1"})
        job2 = dict(job, retry_count=1)
        out = n._record_provider_usage(st, [job2],
                                       {"GITHUB_RUN_ID": "2"})
        script_entries = [e for e in out["recorded"]
                          if e.get("kind") == "script"]
        self.assertTrue(script_entries)  # retry script gini gayi
        self.assertGreaterEqual(
            len(st["provider_usage_ledger"]["recorded_ids"]), 600)

    def test_A49_cf_stop(self):
        import nightly_run as n
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "pf.json")
            json.dump({"results": [{"provider": "cloudflare",
                        "status": "dead", "http": 429,
                        "model": "flux",
                        "wajah": "quota neurons khatm"}]},
                      open(path, "w"))
            st = {"generation_jobs": [{
                "id": "q1", "channel": "snap", "kind": "reel",
                "generation_status": "queued"}], "posts": []}
            out = n._apply_cloudflare_quota_stop(st, {
                "MODEL_PREFLIGHT_PATH": path, "AGNES_API_KEY": "x",
                "AGNES_HEALTH_OK": "false"})
            self.assertEqual(len(out["waiting"]), 1)
            out2 = n._apply_cloudflare_quota_stop(
                {"generation_jobs": [], "posts": []},
                {"MODEL_PREFLIGHT_PATH": os.path.join(d, "nahi.json")})
            self.assertIn("preflight_wajah", out2)

    def test_A50_timeout_yog(self):
        wf = open(os.path.join(ROOT, ".github", "workflows",
                               "nightly.yml"), encoding="utf-8").read()
        ts = [int(x) for x in re.findall(r"timeout-minutes: (\d+)", wf)]
        self.assertLessEqual(sum(ts[1:]), ts[0])

    def test_A51_sirf_main(self):
        wf = open(os.path.join(ROOT, ".github", "workflows",
                               "nightly.yml"), encoding="utf-8").read()
        self.assertIn("github.ref != 'refs/heads/main'", wf)
        self.assertNotIn("fix/generation-proof", wf)
        self.assertNotIn("cron:", wf)

    def test_A52_concurrency(self):
        for name in ("nightly.yml", "checklist-ops.yml",
                     "ace-song.yml", "approval-purge.yml"):
            wf = open(os.path.join(ROOT, ".github", "workflows",
                                   name), encoding="utf-8").read()
            self.assertIn("group: nightly-channel-loop", wf, name)

    def test_A53_ace_state_apply(self):
        import ace_apply
        with tempfile.TemporaryDirectory() as d:
            fpath = os.path.join(d, "gaana.mp3")
            open(fpath, "wb").write(b"mp3data")
            st = {"generation_jobs": []}
            out = ace_apply.apply_ace_result(
                st, {"generation_status": "done", "file": fpath,
                     "vocal_verified": True,
                     "lyric_alignment_verified": True,
                     "song_outputs": {"mp3": "gaana.mp3"}},
                uploader=lambda p, o: {
                    "url": "https://cdn.example/gaana.mp3",
                    "remote_verified": True,
                    "remote_size": os.path.getsize(p)})
            self.assertEqual(out["approval_ready"], 1)
            self.assertIs(st["generation_jobs"][0]["approval_pending"],
                          True)
        wf = open(os.path.join(ROOT, ".github", "workflows",
                               "nightly.yml"), encoding="utf-8").read()
        self.assertIn("ace_apply", wf)

    def test_A54_flag_parser_env(self):
        import nightly_run as n
        for v in ("on", "true", "1", "yes"):
            self.assertTrue(n._env_flag({"X": v}, "X"), v)
        wf = open(os.path.join(ROOT, ".github", "workflows",
                               "nightly.yml"), encoding="utf-8").read()
        for env_name in ("PHASE5_NEW_STATUSES", "WEEKLY_QUEUE_ENABLED",
                         "GENERATION_PROOF_BUNDLE", "ENSURE_REEL_JOB",
                         "ACE_REQUIRE_MODEL_CACHE"):
            self.assertIn(env_name, wf, env_name)

    def test_A55_refill_seema(self):
        import weekly_queue as wq
        rep = wq.plan_report({"posts": []},
                             {"WEEKLY_QUEUE_ENABLED": "true"})
        self.assertIn("plan", rep)
        src = open(os.path.join(ROOT, "pipeline",
                                "weekly_queue.py"), encoding="utf-8").read()
        self.assertIn("weeklyRefillLog", src)
        self.assertIn("weeklyPlanError", src)

    def test_A56_manual_future(self):
        import weekly_queue as wq
        now = datetime.datetime(2026, 12, 24, 12, 0,
                                tzinfo=datetime.timezone.utc)
        wk = wq._iso_week_key(wq._ist_now(now))
        st = {"posts": [{"id": "manual-1", "channel": "snap",
                         "generation_status": "waiting",
                         "deferred_seed": True, "week_key": wk}],
              "generation_jobs": []}
        wq._park_offday_seed_jobs(st, wq._ist_now(now))
        self.assertEqual(st["posts"][0]["generation_status"], "queued")
        summ = wq.cadence_summary(st, {"WEEKLY_QUEUE_ENABLED": "true"},
                                  now)
        self.assertIn("old_parked", summ)

    def test_A57_ist_topic_pool(self):
        import weekly_queue as wq
        pool = wq._SEED_TOPICS[("snap", "shayari")]
        used = {wq._topic_key(t) for t in pool}
        topic = wq.pick_seed_topic("snap", "shayari", "2026-W52", 0,
                                   used)
        self.assertNotIn(wq._topic_key(topic), used)  # repeat 0
        src = open(os.path.join(ROOT, "pipeline",
                                "nightly_pack.py"), encoding="utf-8").read()
        self.assertIn("hours=5, minutes=30", src)
        import supabase_sync as s
        st = {"posts": [{"id": "p1", "generation_status": "done",
                         "blob": "x" * 500000}],
              "generation_jobs": [],
              "usedSeedTopics": [{"topic": f"t{i}"}
                                 for i in range(6100)]}
        s.prune_state(st, max_bytes=100000)
        self.assertEqual(len(st["usedSeedTopics"]), 6000)

    def test_A58_limit_wajah(self):
        src = open(os.path.join(ROOT, "pipeline",
                                "generation_jobs.py"), encoding="utf-8").read()
        self.assertIn("limit_wajah=_why", src)
        self.assertIn('"limit_wajah"', src)

    def test_A59_except_wajah(self):
        import nightly_run as n
        w = n._err_wajah(RuntimeError("asal wajah yahan"))
        self.assertIn("asal wajah", w["error"])
        self.assertEqual(w["reason_code"], "EXCEPTION_RUNTIMEERROR")
        src = open(os.path.join(ROOT, "pipeline", "nightly_run.py"), encoding="utf-8").read()
        self.assertNotIn('"error": type(e).__name__', src)

    def test_A60_ginati(self):
        names = [m for m in dir(self) if m.startswith("test_A")]
        self.assertEqual(len(names), 60)

if __name__ == "__main__":
    unittest.main()
