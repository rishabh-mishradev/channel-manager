"""Apply batch 10 Phase5 gate — offline, network/posting zero."""
import os, socket, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import generation_jobs as gj
import nightly_run as nr
import reel_factory as rf
import song_factory
import supabase_sync as ss
import p0_amal

class Batch10(unittest.TestCase):
    def setUp(self):
        self.p=[mock.patch("socket.socket.connect",side_effect=AssertionError("network")),
                mock.patch("socket.create_connection",side_effect=AssertionError("network"))]
        [x.start() for x in self.p]
    def tearDown(self): [x.stop() for x in self.p]

    def test_canonical_known_and_review(self):
        r=song_factory.canonical_lyrics_record(rf.LYRICS,"T")
        self.assertEqual(r["status"],"approved-lyrics")
        self.assertIn("शौक",r["lines"][0]["singing_text"])
        r2=song_factory.canonical_lyrics_record(["unknownword"],"T")
        self.assertEqual(r2["status"],"needs-pronunciation-review")

    def test_weekly_seed_wait_and_idempotent(self):
        st={"posts":[],"generation_jobs":[]}
        r=nr.ensure_song_reel_job(st,{"ENSURE_REEL_JOB":"true"})
        self.assertEqual(r["song_wait_status"],"WAITING_FOR_LYRICS")
        self.assertEqual(st,{"posts":[],"generation_jobs":[]})
        env={"ENSURE_REEL_JOB":"true","ACE_LYRICS":"|".join(rf.LYRICS)}
        self.assertTrue(nr.ensure_song_reel_job(st,env)["seeded"])
        self.assertFalse(nr.ensure_song_reel_job(st,env)["seeded"])
        self.assertTrue(st["posts"][0]["id"].startswith("snap-song-"))

    def test_missing_lyrics_run_song_waits_no_provider(self):
        old=dict(gj.ACE_SUBMITTERS); calls=[]
        gj.ACE_SUBMITTERS["official"]=lambda *a: calls.append(1)
        try:
            with tempfile.TemporaryDirectory() as d:
                r=gj._run_song({"id":"x"},d,{"HF_TOKEN":"t"})
            self.assertEqual(r["song_wait_status"],"WAITING_FOR_LYRICS")
            self.assertEqual(calls,[])
        finally:
            gj.ACE_SUBMITTERS.clear(); gj.ACE_SUBMITTERS.update(old)

    def test_explicit_hf_route_is_blocked_before_any_provider_call(self):
        import kaggle_api
        old=dict(gj.ACE_SUBMITTERS); oldk=kaggle_api.run_song_job; calls=[]
        gj.ACE_SUBMITTERS["official"]=lambda p,o,e: calls.append("official") or {"status":"error","error":"down"}
        gj.ACE_SUBMITTERS["fallback"]=lambda p,o,e: calls.append("fallback") or {"status":"error","error":"down"}
        kaggle_api.run_song_job=lambda *a,**k: calls.append("kaggle") or {"status":"error"}
        try:
            with tempfile.TemporaryDirectory() as d:
                r=gj._run_song({"id":"x","lyrics":["मोहब्बत"]},d,
                               {"HF_TOKEN":"t","ACE_ROUTE":"official"})
            self.assertEqual(calls,[])
            self.assertEqual(r["generation_status"],"blocked")
            self.assertIn("HF ZeroGPU route disabled",r["generation_error"])
        finally:
            gj.ACE_SUBMITTERS.clear(); gj.ACE_SUBMITTERS.update(old)
            kaggle_api.run_song_job=oldk

    def test_payload_no_duplicate_instrumental(self):
        p=rf.ace_payload(rf.LYRICS,env={})
        self.assertIs(p["instrumental"],False)
        self.assertNotIn("[Chorus]",p["lyrics"])
        self.assertEqual(song_factory.ace_payload_contract(p),[])
        self.assertEqual(rf.current_lyrics(env={}),[])

    def test_fn_index_none_blocks(self):
        with self.assertRaises(rf.AceFnUnresolved):
            rf._ace_fn_index(None,config={"dependencies":[]})

    def test_p0_pair(self):
        o=p0_amal.song_outputs()
        self.assertTrue(p0_amal.validate_song_output_pair(o["long"],o["teaser"])["ok"])

    def test_lifecycle_resume_review_untouched(self):
        for st in ("WAITING_FOR_LYRICS","WAITING_FOR_VOCAL_REVIEW",
                   "WAITING_FOR_LYRIC_ALIGNMENT","QA_FAILED"):
            self.assertEqual(ss.lifecycle_of(st),st)
        state={"generation_jobs":[{"id":"j","generation_status":"WAITING_FOR_LYRICS"}],"posts":[]}
        self.assertFalse(ss.resume_waiting(state,"j",env={"HF_TOKEN":"x"})["resumed"])

    def test_posting_locks_text(self):
        root=os.path.join(os.path.dirname(__file__),"..","..")
        app=open(os.path.join(root,"app.js"),encoding="utf-8").read()
        self.assertIn("17 Dec 2026 IST se pehle band",app)
        # Purana taala-text 16 Dec tha; ab comment mein 16 Dec tareekh
        # aati hai, isliye sirf taale wala purana jumla band hai.
        self.assertNotIn("16 Dec 2026 IST se pehle band",app)
        self.assertNotIn("posting 16 Dec",app)
        self.assertIn("WaitingForVocalReview",app)
        self.assertIn("songPackageHTML",app)

if __name__=="__main__":
    unittest.main(verbosity=1)
