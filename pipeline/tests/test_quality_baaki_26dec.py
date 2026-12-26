"""26 Dec 2026: video quality baaki kaam — recipes, references, asli
learning loop (fail -> seekh -> badla prompt), owner feedback aur
anti-repeat. Live MP4/MP3/image/Chotu proof is run par pending (yahan
sirf local code-path proof).
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import dynamic_prompt_engine as dpe  # noqa: E402
import generation_jobs as gj  # noqa: E402
import nightly_pack as np  # noqa: E402
import quality_learning as ql  # noqa: E402
import quality_recipes as qr  # noqa: E402
import reel_factory as rf  # noqa: E402
import supabase_sync as ss  # noqa: E402
from real_photo_rules import (banned_style_in,  # noqa: E402
                              validate_real_photo_prompt)


def _fail_state():
    return {
        "posts": [],
        "generation_jobs": [
            {"id": "qj1", "channel": "snap", "kind": "bakchodi",
             "topic": "hostel ka khana", "format": "real_photo",
             "generation_status": "blocked",
             "generation_error": "photo gate fail: no real photo"},
            {"id": "qj2", "channel": "snap", "kind": "bakchodi",
             "topic": "hostel ka khana 2", "format": "real_photo",
             "generation_status": "blocked",
             "generation_error": "photo gate fail: no real photo"},
        ],
    }


class RecipesAndReferences(unittest.TestCase):
    def test_channel_recipe_suffix_safe_aur_alag(self):
        suffixes = []
        for ch in qr.CHANNELS:
            sfx = qr.recipe_photo_suffix(ch, None)
            self.assertIsNone(banned_style_in(sfx), (ch, banned_style_in(sfx)))
            self.assertLessEqual(len(sfx), 600)
            suffixes.append(sfx)
        self.assertEqual(len(set(suffixes)), 3)
        for kind in ("shayari", "bakchodi", "ramtech", "editing", "song"):
            sfx = qr.recipe_photo_suffix(None, kind)
            self.assertIsNone(banned_style_in(sfx), kind)
            prompt = qr.apply_photo_recipe(
                "ordinary Indian person at a shop counter in daylight",
                None, kind)
            validate_real_photo_prompt(prompt)
            self.assertLessEqual(len(prompt), 2000)
            self.assertIn(sfx, prompt)

    def test_script_brief_har_kind_alag(self):
        briefs = {k: qr.script_brief(None, k) for k in
                  ("shayari", "bakchodi", "ramtech", "editing", "song")}
        self.assertEqual(len(set(briefs.values())), 5)
        for k, b in briefs.items():
            self.assertIn("Hook:", b, k)
            self.assertIn("BAN:", b, k)
            self.assertLessEqual(len(b), 900)
        self.assertIn("Devanagari", briefs["shayari"])
        self.assertIn("editing", briefs["editing"])
        self.assertIn("system demo", briefs["ramtech"].lower())

    def test_line_prompt_aur_hero_prompt_mein_recipe(self):
        for kind in ("shayari", "bakchodi", "ramtech", "song"):
            sfx = qr.recipe_photo_suffix(None, kind)
            p0 = rf.line_prompt(kind, 0)
            self.assertIn(sfx, p0, kind)
            self.assertLessEqual(len(p0), 2000)
            ps = [rf.line_prompt(kind, i) for i in range(24)]
            self.assertEqual(len(set(ps)), 24, kind)
        self.assertIn("hostel", rf.line_prompt("snap", 0))
        for kind in ("shayari", "bakchodi", "snap"):
            hero = rf.hero_prompt(kind)
            self.assertIn(qr.recipe_photo_suffix(None, kind), hero)
        self.assertNotEqual(rf.line_prompt("shayari", 0),
                            rf.line_prompt("ramtech", 0))

    def test_reference_sach_text_only_video_zero(self):
        ref = qr.reference_summary()
        self.assertEqual(ref["total_links"], 6)
        self.assertEqual(ref["opened_text_only"], 6)
        self.assertEqual(ref["videos_watched"], 0)
        self.assertEqual(len(ref["links"]), 6)
        ids = {r["id"] for r in ref["links"]}
        self.assertEqual(ids, {"DfaSdEHTgqp", "DgdQoFKO7HN",
                               "DcxSO0sBUcF", "Dg1UBFjIu_f",
                               "Dfzyvg6Mkxf", "DgFmaSWCdC9"})
        for r in ref["links"]:
            self.assertIs(r["video_watched"], False)
            self.assertIs(r["opened_text_only"], True)
            self.assertTrue(r["owner_brief"])
        owner_ids = {r["id"] for r in ref["owner_references"]}
        self.assertIn("pucchi", owner_ids)
        self.assertIn("kuch_nahi_hua", owner_ids)
        self.assertIn("owner_song_lyrics", owner_ids)

    def test_song_painting_plan_route_bina_live_proof_band(self):
        self.assertEqual(qr.SONG_PAINTING_PLAN["reference"], "DfaSdEHTgqp")
        self.assertIn("not_switched", qr.SONG_PAINTING_PLAN["status"])
        line = "अभी शौक के लिए लिखता हूँ"
        prompt = qr.song_painting_prompt(0, line)
        self.assertIn(line, prompt)
        self.assertIn("miniature", prompt.lower())
        self.assertIn("9:16", prompt)
        self.assertEqual(qr.SNAP_KINETIC_POSTER["reference"],
                         "DcxSO0sBUcF")


class LearningLoop(unittest.TestCase):
    def test_fail_seekh_badla_prompt(self):
        state = _fail_state()
        ledger = ql.update_state(state)
        self.assertIn("qualityLearning", state)
        self.assertIn("qualityDirectives", state)
        snap = ledger["channels"]["snap"]
        self.assertEqual(snap["blocked"], 2)
        self.assertEqual(snap["failures"].get("PHOTO_GATE"), 2)
        self.assertTrue(snap["directives"])
        self.assertIn("bakchodi/real_photo", " ".join(snap["directives"]))
        self.assertIn("data nahi mila", ledger["analytics"]["note"])
        dirs = ql.directives_for(state, "snap")
        self.assertEqual(dirs, ledger["directives"]["snap"])
        base = dpe.generate("snap", "hostel ka khana", seed="s26",
                            use_llm=False, kind="bakchodi")
        learned = dpe.generate("snap", "hostel ka khana", seed="s26",
                               use_llm=False, kind="bakchodi",
                               research={"directives": dirs})
        self.assertNotIn("photo gate fail", base["prompt"])
        self.assertIn("photo gate fail", learned["prompt"])
        self.assertIn("Seekh (pichhle posts se):", learned["prompt"])
        self.assertNotEqual(base["hash"], learned["hash"])

    def test_owner_reject_format_band_aur_generation_badle(self):
        state = {"posts": [], "generation_jobs": [{
            "id": "qj4", "channel": "editing", "kind": "reel",
            "topic": "wedding edit", "format": "ai_before_after",
            "generation_status": "done",
            "owner_feedback": {
                "decision": "reject", "reason": "Dobara",
                "at": "2026-12-26T00:00:00Z",
                "previous_format": "ai_before_after",
                "previous_kind": "reel"}}]}
        ledger = ql.update_state(state)
        edit = ledger["channels"]["editing"]
        self.assertEqual(edit["rejected"], 1)
        self.assertEqual(edit["winning_format"], "")
        self.assertIn("reel/ai_before_after", edit["avoid_formats"])
        self.assertIn("owner ne reject kiya", " ".join(edit["directives"]))
        base = dpe.generate("editing", "shaadi ki photo", seed="e26",
                            use_llm=False, kind="editing")
        learned = dpe.generate(
            "editing", "shaadi ki photo", seed="e26", use_llm=False,
            kind="editing",
            research={"directives": ql.directives_for(state, "editing")})
        self.assertNotIn("owner ne reject kiya", base["prompt"])
        self.assertIn("owner ne reject kiya", learned["prompt"])
        self.assertNotEqual(base["hash"], learned["hash"])

    def test_dobara_source_aur_approve_feedback(self):
        state = {"posts": [
            {"id": "p1", "channel": "snap", "title": "hostel",
             "status": "APPROVED",
             "owner_feedback": {"decision": "approve", "reason": "Final OK",
                                "at": "2026-12-26T01:00:00Z"}},
            {"id": "p2", "channel": "snap", "title": "purana",
             "kind": "bakchodi", "topic": "purana",
             "generation_status": "queued",
             "source": "Dobara button (naya frontend)",
             "updated_at": "2026-12-26T01:05:00Z"},
        ]}
        ledger = ql.build_learning(state)
        fb = ledger["owner_feedback"]
        self.assertEqual(len(fb), 2)
        self.assertTrue(any(f["decision"] == "reject"
                            and f["source"] == "dobara_job" for f in fb))
        self.assertTrue(any(f["decision"] == "approve" for f in fb))
        self.assertEqual(ledger["channels"]["snap"]["approved"], 1)
        self.assertEqual(ledger["channels"]["snap"]["rejected"], 1)

    def test_views_data_asal_mile_tabhi_naya_faisla(self):
        no_data = ql.build_learning({"posts": [
            {"id": "p0", "channel": "snap", "status": "POSTED",
             "views": None}]})
        self.assertIn("data nahi mila", no_data["analytics"]["note"])
        self.assertEqual(no_data["analytics"]["rows_with_views"], 0)
        rows = [
            {"channel": "snap", "format": "shayari", "views": 1200},
            {"channel": "snap", "format": "shayari", "views": 1500},
            {"channel": "snap", "format": "bakchodi", "views": 300},
        ]
        with_data = ql.build_learning({"posts": []}, analytics_rows=rows)
        det = with_data["channels"]["snap"]
        self.assertIn("views data", det["analytics_basis"])
        self.assertIn("shayari", det["analytics_basis"])
        self.assertTrue(any("views data: 'shayari' aage" in d
                            for d in det["directives"]))
        zero = ql.build_learning(
            {"posts": []},
            analytics_rows=[{"channel": "snap", "format": "x", "views": 0}])
        self.assertIn("data nahi mila", zero["analytics"]["note"])

    def test_secret_feedback_scrub(self):
        state = {"posts": [{
            "id": "p9", "channel": "snap", "status": "MAKING",
            "owner_feedback": {"decision": "reject",
                               "reason": "galat Bearer secret123",
                               "at": "2026-12-26T00:00:00Z"}}]}
        led = ql.build_learning(state)
        joined = " ".join(str(f.get("reason", ""))
                          for f in led["owner_feedback"])
        self.assertNotIn("secret123", joined)
        self.assertLessEqual(len(led["attempts"]), ql.MAX_ATTEMPTS)
        self.assertLessEqual(len(led["directives"].get("snap") or []),
                             ql.MAX_DIRECTIVES)


class PipelineWiring(unittest.TestCase):
    def test_prepare_run_item_directives_job_tak(self):
        state = _fail_state()
        ql.update_state(state)
        item = {"id": "qj3", "channel": "snap", "kind": "bakchodi",
                "topic": "hostel ka khana 3", "title": "hostel ka khana 3"}
        run_item = gj._prepare_run_item(item, state, "reel", "qj3", [], {})
        self.assertTrue(run_item.get("quality_directives"))
        self.assertIn("bakchodi/real_photo",
                      " ".join(run_item["quality_directives"]))
        self.assertIn("photo gate fail", " ".join(
            run_item["quality_directives"]))

    def test_script_lines_research_directives_pass(self):
        state = _fail_state()
        ql.update_state(state)
        dirs = ql.directives_for(state, "snap")
        job = {"id": "qnext", "channel": "ramtech", "kind": "ramtech",
               "topic": "dukaan ka QR", "quality_directives": dirs}
        captured = {}
        real = dpe.generate

        def spy(channel, topic, **kw):
            captured.update(kw)
            kw["use_llm"] = False
            return real(channel, topic, **kw)

        with mock.patch.object(dpe, "generate", side_effect=spy):
            res = rf.script_lines(job, history=[], hook=None)
        self.assertEqual(len(res), 2)
        self.assertTrue(captured.get("research"))
        self.assertEqual(captured["research"]["directives"], dirs[:5])
        self.assertEqual(captured.get("kind"), "ramtech")

    def test_nightly_pack_research_aur_quality_learning(self):
        state = _fail_state()
        pack = np.build_pack(
            history=[], hook_history={},
            topics={"snap": "hostel ka khana",
                    "ramtech": "dukaan ka QR",
                    "editing": "shaadi ki photo"},
            analytics={"rows": []}, use_llm=False, state=state)
        self.assertTrue(pack["qualityLearning"]["present"])
        snap_prompts = [p for p in pack["prompts"]
                        if p.get("channel") == "snap"]
        self.assertTrue(snap_prompts)
        prompt = snap_prompts[0].get("prompt") or ""
        self.assertIn("Seekh (pichhle posts se):", prompt)
        self.assertIn("photo gate fail", prompt)
        self.assertIn("Recipe:", prompt)
        self.assertIs(pack["qualityLearning"]["publishing_permission"], False)

    def test_merge_pack_quality_state_mein(self):
        st, _ = ss.merge_pack_into_state({}, {
            "qualityLearning": {
                "present": True,
                "channels": {"snap": {"decision": "x"}},
                "directives": {"snap": ["photo gate fail sudharo"]}},
            "prompts": []})
        self.assertEqual(st["qualityLearning"]["channels"]["snap"]
                         ["decision"], "x")
        self.assertEqual(st["qualityDirectives"]["snap"],
                         ["photo gate fail sudharo"])

    def test_apply_job_result_owner_feedback_persist(self):
        st = {"posts": [], "generation_jobs": [
            {"id": "job-fb", "post_id": "post-fb", "channel": "snap",
             "kind": "bakchodi", "generation_status": "queued"},
            {"id": "post-fb", "channel": "snap", "kind": "bakchodi",
             "status": "MAKING"}]}
        n = ss.apply_job_result(st, "job-fb", {
            "generation_status": "done",
            "owner_feedback": {
                "decision": "reject",
                "reason": "Dobara — Bearer topsecret",
                "at": "2026-12-26T02:00:00Z",
                "previous_format": "kinetic_poster",
                "previous_kind": "bakchodi"}})
        self.assertGreaterEqual(n, 1)
        job = next(j for j in st["generation_jobs"]
                   if j.get("id") == "job-fb")
        self.assertEqual(job["owner_feedback"]["decision"], "reject")
        self.assertEqual(job["owner_feedback"]["previous_format"],
                         "kinetic_poster")
        self.assertNotIn("topsecret", job["owner_feedback"]["reason"])
        self.assertTrue(job.get("rejected_at"))
        st2 = {"posts": [], "generation_jobs": [
            {"id": "job-ok", "channel": "snap", "generation_status": "queued"}]}
        ss.apply_job_result(st2, "job-ok", {
            "generation_status": "done",
            "owner_feedback": {"decision": "approve", "reason": "Final OK",
                               "at": "2026-12-26T03:00:00Z"}})
        job2 = st2["generation_jobs"][0]
        self.assertEqual(job2["owner_feedback"]["decision"], "approve")
        self.assertNotIn("rejected_at", job2)


class AntiRepeat(unittest.TestCase):
    def test_history_mein_hash_hai_toh_naya_prompt_hash(self):
        g1 = dpe.generate("snap", "hostel ki chai", seed="fixed26",
                          use_llm=False, kind="bakchodi")
        g2 = dpe.generate("snap", "hostel ki chai", seed="fixed26",
                          history=[g1["hash"]], use_llm=False,
                          kind="bakchodi")
        self.assertIs(g2["repeat_90d"], False)
        self.assertNotEqual(g2["hash"], g1["hash"])
        self.assertNotIn(g2["hash"], [g1["hash"]])
        self.assertGreaterEqual(g2["dedupe_attempts"], 2)
        self.assertIn("Recipe:", g2["prompt"])

    def test_recipe_aur_directive_se_prompt_alag(self):
        base = dpe.generate("ramtech", "dukaan ka QR", seed="r26",
                            use_llm=False, kind="ramtech")
        dirs = ["'reel/ai_before_after' owner ne reject kiya — naya format"]
        newer = dpe.generate("ramtech", "dukaan ka QR", seed="r26",
                             use_llm=False, kind="ramtech",
                             research={"directives": dirs})
        self.assertNotEqual(base["hash"], newer["hash"])
        self.assertNotIn("owner ne reject kiya", base["prompt"])
        self.assertIn("owner ne reject kiya", newer["prompt"])
        shayari = dpe.generate("snap", "hostel ki chai", seed="fixed26",
                               use_llm=False, kind="shayari")
        self.assertNotEqual(shayari["hash"], dpe.generate(
            "snap", "hostel ki chai", seed="fixed26", use_llm=False,
            kind="bakchodi")["hash"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
