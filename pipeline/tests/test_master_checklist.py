"""Master checklist #05/#11/#12/#18/#21-#28/#30-#32 ke test.
Network kabhi nahi — opener mock. ffmpeg sirf chhota dry-run clip."""
import datetime, json, os, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from brand_bible import load_bible, channel_brand, validate_bible
from media_host import plan, validate_public_url, litterbox_upload, ig_container_payload, supabase_signed_url
from meta_token_refresh import refresh_due, refresh_token, write_env_file
from broll_mockup import broll_plan, pick_pixabay_variant, pick_pexels_variant, dedup_clips, phone_mockup, browser_mockup, fallback_card
from hook_rotation import next_hook, HOOK_IDS, HookState
from pacing import analyze_pacing, check_image_repetition
from thumbnail_engine import ab_variants, contrast_ratio
from human_ratio import ratio, HumanLog
from safe_zones import check_box, check_layout, caption_ass_margins, render_overlay_png, ZONES_9X16
from growth_pack import youtube_pack, instagram_pack, private_reply_payload
from analytics_api import normalize_rows, winner_flop, youtube_video_analytics, instagram_media_list, pull_all
from comment_dm_engine import classify, draft_reply, build_queue, send_payload, fetch_ig_comments
from guardrails import PublishLedger, kill_switch_on
from dry_run import run_dry_run, probe_media, report_markdown

def _png(path, color=(200, 80, 40), size=(400, 700)):
    # batch25: flat solid ab thumbnail flat-bg gate se reject hota hai — photo-jaisi texture
    from PIL import Image
    import random
    rng = random.Random(42)
    img = Image.new("RGB", size, color)
    px = img.load()
    for y in range(size[1]):
        for x in range(size[0]):
            px[x, y] = tuple(max(0, min(255, c + rng.randint(-60, 60))) for c in color)
    img.save(path)
    return path

class TestBrandBible(unittest.TestCase):
    def test_12_bible_three_channels(self):
        b = load_bible()
        self.assertEqual(set(b["channels"]), {"snap", "ramtech", "editing"})
        self.assertEqual(validate_bible(b), [])
        self.assertEqual(channel_brand("ramtech")["comment_keyword"], "DEMO")
        from dynamic_prompt_engine import BRAND_BIBLE
        self.assertIn("painting BAN", BRAND_BIBLE["ramtech"]["visual"])

class TestMediaHost(unittest.TestCase):
    def test_05_plan_routes(self):
        self.assertEqual(plan("facebook")["route"], "resumable")
        self.assertFalse(plan("facebook")["public_url_needed"])
        self.assertEqual(plan("instagram")["route"], "litterbox")
        self.assertEqual(plan("instagram", supabase_ready=True)["route"], "supabase_signed")
    def test_05_url_validation(self):
        self.assertTrue(validate_public_url("https://litter.catbox.moe/abc.mp4")["ok"])
        self.assertFalse(validate_public_url("http://x.com/a.mp4")["ok"])
        self.assertFalse(validate_public_url("https://drive.google.com/file/d/x/view")["ok"])
        bad = validate_public_url("https://x.com/a.mp4", opener=lambda u: (200, {"Content-Type": "text/html"}))
        self.assertFalse(bad["ok"])
    def test_05_litterbox_and_container(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "reel.mp4"); open(p, "wb").write(b"fakevideo")
            r = litterbox_upload(p, "72h", opener=lambda u, b, h: "https://litter.catbox.moe/xyz.mp4")
            self.assertTrue(r["url"].endswith(".mp4"))
            with self.assertRaises(ValueError):
                litterbox_upload(p, "7d", opener=lambda *a: "")
        c = ig_container_payload("17841455371095260", "caption", video_url="https://litter.catbox.moe/xyz.mp4")
        self.assertEqual(c["params"]["media_type"], "REELS")
        r2 = ig_container_payload("17841455371095260", "caption", resumable=True)
        self.assertEqual(r2["params"]["upload_type"], "resumable")
        self.assertNotIn("video_url", r2["params"])
        self.assertIn("error", supabase_signed_url("a.mp4", env={}))

class TestTokenRefresh(unittest.TestCase):
    def test_11_due_logic(self):
        now = datetime.datetime(2026, 12, 13, tzinfo=datetime.timezone.utc)
        self.assertFalse(refresh_due("2026-12-01", now)["due"])          # 12 din
        self.assertTrue(refresh_due("2026-10-20", now)["due"])           # 54 din
        self.assertTrue(refresh_due("2026-09-01", now)["expired"])       # >60 din
        self.assertFalse(refresh_due("2026-12-13", now)["due"])          # 24h se chhota
    def test_11_refresh_mock_and_no_leak(self):
        env = {"IG_ACCESS_TOKEN": "oldtoken123", "META_APP_ID": "1",
               "META_APP_SECRET": "s", "META_TOKEN_ISSUED_AT": "2026-10-20"}
        now = datetime.datetime(2026, 12, 13, tzinfo=datetime.timezone.utc)
        r = refresh_token(env, opener=lambda u: {"access_token": "newtoken456789012345", "expires_in": 5184000}, now=now)
        self.assertTrue(r["refreshed"])
        self.assertNotIn("newtoken456789012345", r["new_token_masked"])
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "env")
            write_env_file(r, p)
            if sys.platform != "win32":  # Windows par chmod 600 nahi lagta
                self.assertEqual(oct(os.stat(p).st_mode)[-3:], "600")
        self.assertFalse(refresh_token({}, opener=lambda u: {})["ok"])

class TestBrollMockup(unittest.TestCase):
    def test_18_plan_pick_dedup(self):
        self.assertEqual(len(broll_plan("ramtech", "cafe QR")["queries"]), 3)
        hit = {"pageURL": "https://pixabay.com/v/1", "user": "ram",
               "videos": {"large": {"url": "https://cdn/l.mp4", "width": 1920, "height": 1080, "size": 9_000_000},
                          "medium": {"url": "https://cdn/m.mp4", "width": 1080, "height": 1920, "size": 5_000_000}}}
        v = pick_pixabay_variant(hit)
        self.assertEqual(v["url"], "https://cdn/m.mp4")
        self.assertIn("ram", v["credit"])
        pv = pick_pexels_variant({"url": "https://pexels.com/v/1", "user": {"name": "sita"},
            "video_files": [{"link": "https://cdn/a.mp4", "width": 640, "height": 360},
                            {"link": "https://cdn/b.mp4", "width": 1080, "height": 1920}]})
        self.assertEqual(pv["url"], "https://cdn/b.mp4")
        self.assertEqual(len(dedup_clips([v, v], [])), 1)
        self.assertEqual(len(dedup_clips([v], [v["url"]])), 0)
    def test_18_mockups(self):
        with tempfile.TemporaryDirectory() as td:
            shot = _png(os.path.join(td, "shot.png"))
            for fn, name in ((phone_mockup, "phone.png"), (browser_mockup, "browser.png")):
                out = fn(shot, os.path.join(td, name), "demo")
                self.assertTrue(os.path.getsize(out) > 1000)
            self.assertTrue(os.path.exists(fallback_card(os.path.join(td, "fb.png"), "Cafe QR demo")))

class TestHooksPacing(unittest.TestCase):
    def test_21_no_repeat_in_cycle(self):
        history, seen = [], []
        for i in range(12):
            r = next_hook("snap", "intezaar", history, seed=i)
            seen.append(r["hook_id"]); history.append(r["hook_id"])
        self.assertEqual(set(seen), set(HOOK_IDS))
        r13 = next_hook("snap", "intezaar", history, seed=99)
        self.assertNotIn(r13["hook_id"], history[-3:])
        self.assertIn("intezaar", r13["hook_line"])
        with tempfile.TemporaryDirectory() as td:
            st = HookState(os.path.join(td, "hooks.json"))
            a = st.pick("ramtech", "cafe QR", seed=1)
            b = st.pick("ramtech", "cafe QR", seed=1)
            self.assertNotEqual(a["hook_id"], b["hook_id"])
    def test_22_pacing(self):
        good = [{"start": i * 3, "end": i * 3 + 3, "visual": f"v{i}", "words": 6} for i in range(10)]
        self.assertTrue(analyze_pacing(good)["ok"])
        bad = [{"start": 0, "end": 20, "visual": "same", "words": 80},
               {"start": 20, "end": 30, "visual": "same", "words": 10}]
        r = analyze_pacing(bad)
        self.assertFalse(r["ok"]); self.assertTrue(r["warnings"])
        with tempfile.TemporaryDirectory() as td:
            a = _png(os.path.join(td, "a.png")); b = _png(os.path.join(td, "b.png"))
            c = _png(os.path.join(td, "c.png"), color=(10, 10, 200))
            # ek-rang tasveer aHash ek jaisa hoga a/b ke liye
            self.assertFalse(check_image_repetition([a, b])["ok"])

class TestThumbnailHumanSafe(unittest.TestCase):
    def test_23_ab_variants_hinglish_and_hindi(self):
        with tempfile.TemporaryDirectory() as td:
            bg = _png(os.path.join(td, "bg.png"), size=(1280, 720))
            rs = ab_variants("Cafe mein QR se order, bina intezaar!", "ramtech", td, bg_image=bg)
            self.assertEqual([r["variant"] for r in rs], ["A", "B", "C"])
            for r in rs:
                self.assertTrue(r["safe_zone"]["ok"])
                self.assertGreater(r["contrast_text_bg"], 4.5)
                self.assertTrue(os.path.exists(r["html"]))
            hindi = ab_variants("दिल अब भी वही अटका है", "snap", td)
            self.assertTrue(any(w in hindi[0]["font"] for w in
                                ("Devanagari", "Nirmala", "mangal")))
    def test_24_human_ratio(self):
        today = datetime.date(2026, 12, 13)
        entries = [{"channel": "snap", "date": "2026-12-12", "kinds": ["ai_only"]},
                   {"channel": "snap", "date": "2026-12-11", "kinds": ["ai_only"]},
                   {"channel": "snap", "date": "2026-12-10", "kinds": ["ai_only"]}]
        r = ratio(entries, "snap", today=today)
        self.assertFalse(r["ok"]); self.assertTrue(r["next_slot_must_be_human"])
        entries.append({"channel": "snap", "date": "2026-12-13", "kinds": ["own_voice"]})
        entries.append({"channel": "snap", "date": "2026-12-13", "kinds": ["face"]})
        self.assertTrue(ratio(entries, "snap", today=today)["ok"])
        with tempfile.TemporaryDirectory() as td:
            log = HumanLog(os.path.join(td, "h.json"))
            log.add("editing", ["own_work"], date="2026-12-13")
            self.assertEqual(log.report("editing", today=today)["ratio"], 1.0)
    def test_25_safe_zones(self):
        self.assertTrue(check_box(ZONES_9X16["caption"])["ok"])
        self.assertFalse(check_box((0, 1700, 800, 200))["ok"])       # bottom UI
        self.assertFalse(check_box((950, 1000, 120, 200))["ok"])     # right rail
        self.assertFalse(check_box((1100, 640, 160, 70), "thumb")["ok"])  # duration badge
        self.assertTrue(check_layout({"caption": ZONES_9X16["caption"],
                                      "hook": ZONES_9X16["hook_title"]})["ok"])
        self.assertGreater(caption_ass_margins()["margin_v"], 300)
        with tempfile.TemporaryDirectory() as td:
            self.assertTrue(os.path.exists(render_overlay_png(os.path.join(td, "sz.png"))))

class TestGrowthAnalytics(unittest.TestCase):
    def test_26_27_packs_and_dm_guard(self):
        yp = youtube_pack("ramtech", "cafe QR ordering", "Ek tap mein order!",
                          segments=[{"start_s": 0, "title": "Hook"}, {"start_s": 65, "title": "Demo"},
                                {"start_s": 130, "title": "Setup"}],  # chapters >=3 segment lazmi (WP growth_pack)
                          long_video_title="Cafe QR poora setup", playlist="RamTech Demo")
        self.assertEqual(yp["chapters"][0], "0:00 Hook")
        self.assertIn("1:05 Demo", yp["description"])
        self.assertTrue(yp["pinned_comment"])
        ip = instagram_pack("ramtech", "cafe QR", "Ek tap mein order!")
        self.assertIn("DEMO", ip["caption"]); self.assertGreaterEqual(len(ip["hashtags"]), 9)
        self.assertIsNone(ip["location_id"])
        with self.assertRaises(ValueError):
            private_reply_payload("123", None, "hi")     # cold DM BAN
        p = private_reply_payload("123", "9009", "demo jaankari")
        self.assertEqual(p["json"]["recipient"]["comment_id"], "9009")
    def test_28_analytics_normalize_winner_skip(self):
        rows = normalize_rows([{"video": "a", "views": 100, "shares": 5},
                               {"video": "b", "views": 500}], "youtube")
        self.assertEqual(rows[0]["id"], "b")
        self.assertFalse(winner_flop(rows)["enough_data"])
        many = [{"title": f"v{i}", "views": i * 100, "shares": i, "saves": 0,
                 "comments": 0, "platform": "youtube"} for i in range(8)]
        wf = winner_flop(many)
        self.assertTrue(wf["enough_data"]); self.assertEqual(len(wf["winners"]), 3)
        for k in ("YT_OAUTH_ACCESS_TOKEN", "IG_ACCESS_TOKEN", "IG_USER_ID"):
            os.environ.pop(k, None)
        self.assertIn("error", youtube_video_analytics("2026-12-01", "2026-12-13"))
        self.assertIn("error", instagram_media_list())
        self.assertIn("youtube_videos", pull_all())

class TestCommentGuardDry(unittest.TestCase):
    def test_30_comment_engine(self):
        self.assertEqual(classify("DEMO chahiye bhai", "ramtech"), "keyword_lead")
        self.assertEqual(classify("free followers lo", "snap"), "spam")
        d = draft_reply({"id": "1001", "text": "DEMO"}, "ramtech")
        self.assertEqual(d["action"], "private_reply")
        self.assertTrue(d["needs_approval"])
        spam = draft_reply({"id": "c2", "text": "crypto earn money"}, "snap")
        self.assertEqual(spam["action"], "flag_hide"); self.assertIsNone(spam["draft"])
        q = build_queue([{"id": "c1", "text": "DEMO"}, {"id": "c1", "text": "DEMO"}], "ramtech")
        self.assertEqual(len(q["queue"]), 1); self.assertEqual(q["skipped_duplicates"], 1)
        payload = send_payload({**d, "needs_approval": False}, ig_user_id="123")  # approval ke baad
        self.assertEqual(payload["json"]["recipient"]["comment_id"], "1001")
        os.environ.pop("IG_ACCESS_TOKEN", None)
        self.assertIn("error", fetch_ig_comments("m1"))
    def test_31_cap_kill_approval(self):
        with tempfile.TemporaryDirectory() as td:
            led = PublishLedger(os.path.join(td, "ledger.json"))
            self.assertFalse(led.can_publish("snap", "youtube", approved=False)["ok"])
            self.assertTrue(led.can_publish("snap", "youtube", approved=True)["ok"])
            led.record_publish("snap", "youtube", "r1")
            led.record_publish("snap", "youtube", "r2")
            capped = led.can_publish("snap", "youtube", approved=True)
            self.assertFalse(capped["ok"]); self.assertIn("cap", capped["reasons"][0])
            killed = led.can_publish("editing", "instagram", approved=True,
                                     env={"PUBLISH_KILL_SWITCH": "1"})
            self.assertFalse(killed["ok"])
            self.assertTrue(kill_switch_on(env={"PUBLISH_KILL_SWITCH": "yes"})[0])
    def test_32_dry_run(self):
        with tempfile.TemporaryDirectory() as td:
            media = os.path.join(td, "reel.mp4")
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                            "color=c=blue:s=1080x1920:r=30:d=4",
                            "-f", "lavfi", "-i", "sine=frequency=440:d=4",
                            "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", media], check=True, capture_output=True)
            self.assertTrue(probe_media(media)["ok"])
            thumb = _png(os.path.join(td, "t.png"), size=(1280, 720))
            pack = {"channel": "ramtech", "title": "Cafe QR demo", "media_path": media,
                    "thumbnail_path": thumb,
                    "youtube_pack": youtube_pack("ramtech", "cafe QR", "Ek tap!"),
                    "instagram_pack": instagram_pack("ramtech", "cafe QR", "Ek tap!"),
                    "pacing": analyze_pacing([{"start": i*3, "end": i*3+3,
                                               "visual": f"v{i}", "words": 6} for i in range(4)]),
                    "layout": check_layout({"caption": ZONES_9X16["caption"]}),
                    "guardrail": {"ok": True, "reasons": []}}
            r = run_dry_run(pack)
            self.assertTrue(r["ok"], r["checks"])
            self.assertEqual(r["yt_private_payload"]["status"]["privacyStatus"], "private")
            self.assertIn("DRY-RUN PASS", report_markdown(r))
            bad = run_dry_run({"channel": "snap", "title": "x"})
            self.assertFalse(bad["ok"])

if __name__ == "__main__":
    unittest.main()
