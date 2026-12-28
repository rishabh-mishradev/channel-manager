import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as rf


def visual_reviews(images):
    return [
        {"line_id": i, "image_sha256": rf.photo_review_key(img),
         "subject_match": True, "photorealistic": True,
         "face_status": "not_present", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True}
        for i, img in enumerate(images)]


class T(unittest.TestCase):
    def test_queue_five(self):
        self.assertEqual(len(rf.QUEUE), 5)
        kinds = [j["kind"] for j in rf.QUEUE]
        self.assertEqual(kinds, ["song", "shayari", "bakchodi", "editing", "ramtech"])
    def test_lyrics_exact(self):
        self.assertIn("Abhi shok ke liye likhta hu", rf.LYRICS)
        self.assertIn("Mohabbat ka khy kasur tha jalim", rf.SHAYARI)
    def test_ace_recipe(self):
        p = rf.ace_payload(rf.LYRICS)
        self.assertEqual((p["bpm"], p["steps"], p["vocal_language"]), (84, 8, "hi"))
        self.assertTrue(p["thinking"])
    def test_ace_gradio_data_shape(self):
        # Space generation_wrapper: 54 inputs (49 API + 5 gr.State),
        # recipe sahi jagah par, state jagah None
        d = rf.ace_gradio_data(rf.ace_payload(rf.LYRICS))
        self.assertEqual(len(d), 54)
        self.assertIsNone(d[40])
        self.assertEqual(d[50:], [None, None, None, None])
        self.assertEqual(d[0], "acestep-v15-turbo")
        self.assertEqual(d[1], "custom")
        self.assertIn("अभी शौक के लिए लिखता हूँ", d[5])
        self.assertEqual((d[6], d[9], d[10], d[16], d[32]), (84, "hi", 8, 1, True))
    def test_ace_dry_run_no_network(self):
        os.environ.pop("ACE_ENABLED", None)
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            job = rf.ace_submit(rf.ace_payload(rf.LYRICS), d)
            self.assertEqual(job["status"], "dry-run")
    def test_fallback_scripts(self):
        for j in rf.QUEUE:
            lines, src = rf.script_lines(j)
            self.assertGreaterEqual(len(lines), 4)

class QualityBar(unittest.TestCase):
    """Rishabh ka bar: blank/text-only reel reject, word-by-word asal."""

    def test_channel_names_pure(self):
        self.assertEqual(rf.CHANNEL_NAMES,
                         {"snap": "SnapBakchod", "editing": "FrameWala",
                          "ramtech": "RamTech Labs"})

    def test_word_timings_cumulative_pace(self):
        line = "Warna saanson mein bas tu hi thi bas tu hi thi"
        dur = rf.line_duration(line)
        t = rf.word_timings(line, dur)
        self.assertEqual([x["word"] for x in t], line.split())
        starts = [x["start"] for x in t]
        self.assertEqual(starts, sorted(starts))          # ek-ek karke
        self.assertTrue(all(x["start"] < x["end"] for x in t))
        self.assertEqual(t[-1]["end"], dur)               # hold mile
        # pace: lambi line ko zyada samay (sar-sar nahi)
        self.assertGreater(rf.line_duration(line),
                           rf.line_duration("Galtiya toh humse hui thi"))

    def test_gate_rejects_blank_gradient(self):
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (1080, 1920), (58, 16, 48))
        d = ImageDraw.Draw(img)
        for y in range(1920):                              # v1 jaisa gradient
            d.line([(0, y), (1080, y)],
                   fill=tuple(min(255, c + y // 14) for c in (58, 16, 48)))
        gate = rf.quality_gate([img] * 4, rf.SHAYARI, "shayari")
        self.assertFalse(gate["ok"])
        self.assertTrue(any("blank" in r for r in gate["reasons"]))

    def test_gate_accepts_drawn_scenes_and_they_differ(self):
        for kind, fn in (("ramtech", rf.ramtech_scene),
                         ("editing", rf.editing_scene)):
            lines, _ = rf.script_lines(
                [j for j in rf.QUEUE if j["kind"] == kind][0])
            scenes = [fn(i, len(lines)) for i in range(len(lines))]
            gate = rf.quality_gate(
                scenes, lines, kind, bg_source=(
                    "drawn-before-after MOCKUP" if kind == "editing" else None),
                visual_reviews=visual_reviews(scenes))
            if kind == "editing":
                self.assertFalse(gate["ok"], gate["reasons"])
                self.assertTrue(any("visual review" in r
                                    or "mockup" in r for r in gate["reasons"]))
            else:
                self.assertTrue(gate["ok"], gate["reasons"])
            # har line ka visual alag (static poster nahi)
            self.assertNotEqual(scenes[0].tobytes(), scenes[2].tobytes())

    def test_text_safe_zone_all_queue(self):
        for job in rf.QUEUE:
            lines, _ = rf.script_lines(job)
            for line in lines:
                self.assertTrue(
                    rf.boxes_in_safe_zone(rf.layout_boxes(line, job["kind"])),
                    (job["id"], line))

    def test_hero_prompt_no_anime_ramtech_no_painting(self):
        for kind in ("song", "shayari", "bakchodi"):
            p = rf.hero_prompt(kind)
            self.assertNotIn("anime", p.lower())
            self.assertIn("absolutely no writing, text, letters, captions", p)
            self.assertIn("fully clothed in modest", p)
        # RamTech painting BAN (run #81/#82): drawn scene band,
        # asal per-line photo chahiye — network band par saaf
        # SnapPhotoUnavailable, nakli background kabhi nahi.
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            job = dict([j for j in rf.QUEUE
                        if j["kind"] == "ramtech"][0])
            _old = os.environ.get("REEL_FACTORY_NO_NET")
            os.environ["REEL_FACTORY_NO_NET"] = "1"
            try:
                with self.assertRaises(rf.SnapPhotoUnavailable):
                    rf.backgrounds(job, 4, d, lines=["line"] * 4)
            finally:
                if _old is None:
                    os.environ.pop("REEL_FACTORY_NO_NET", None)
                else:
                    os.environ["REEL_FACTORY_NO_NET"] = _old

    def test_music_bed_chord_progression_not_sine_drone(self):
        import tempfile, wave
        import numpy as np
        for kind in rf.CHORDS:
            self.assertGreaterEqual(len(set(rf.CHORDS[kind])), 3, kind)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bed.wav")
            meta = rf.make_music_bed("song", [2.0, 2.0, 2.0, 2.0], path)
            self.assertGreaterEqual(meta["chords"], 3)
            with wave.open(path) as wf:
                frames = wf.readframes(wf.getnframes())
                sr = wf.getframerate()
            x = np.frombuffer(frames, dtype="<i2").reshape(-1, 2)[:, 0]
            self.assertGreater(np.abs(x).max(), 3000)      # awaaz hai
            # spectrum: ek hi sine hota toh 1 peak; chord pad mein kai
            spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
            freqs = np.fft.rfftfreq(len(x), 1 / sr)
            peaks = [f for f, m in zip(freqs, spec)
                     if m > spec.max() * 0.18 and 80 < f < 1200]
            self.assertGreater(len(peaks), 12)

    def test_shayari_spoken_display_unchanged(self):
        # screen spelling Rishabh ki, bolne ka roop alag (Devanagari)
        self.assertEqual(rf.SHAYARI[0], "Mohabbat ka khy kasur tha jalim")
        for line in rf.SHAYARI:
            spoken = rf.spoken_text(line)
            self.assertNotEqual(spoken, line)
            self.assertTrue(any("\u0900" <= c <= "\u097f" for c in spoken))
        self.assertEqual(rf.VOICE_PROFILES["shayari"]["rate"], "-8%")
        self.assertEqual(rf.MISRA_PAUSE, 0.75)

    def test_word_timings_voice_sync(self):
        line = rf.SHAYARI[3]
        t = rf.word_timings(line, 6.0, voice_start=0.35, voice_dur=4.0)
        self.assertEqual([x["word"] for x in t], line.split())
        self.assertAlmostEqual(t[0]["start"], 0.35, places=2)
        self.assertAlmostEqual(t[-1]["end"], 4.35, places=2)
        starts = [x["start"] for x in t]
        self.assertEqual(starts, sorted(starts))

    def test_gate_blocks_shayari_without_voice(self):
        scenes = [rf._fallback_scene("shayari", i, 4) for i in range(4)]
        gate = rf.quality_gate(scenes, rf.SHAYARI, "shayari",
                               {"voice": False})
        self.assertFalse(gate["ok"])
        self.assertTrue(any("awaaz nahi" in r for r in gate["reasons"]))
        gate2 = rf.quality_gate(scenes, rf.SHAYARI, "shayari",
                                {"voice": True, "mix_peak": 0.9,
                                 "bed_peak_dbfs": -25.9,
                                 "voice_line_durations": [2.0]*4},
                                visual_reviews=visual_reviews(scenes))
        self.assertTrue(gate2["ok"], gate2["reasons"])

    def test_bed_ducked_under_voice(self):
        import tempfile, wave
        import numpy as np
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bed.wav")
            meta = rf.make_music_bed("shayari", [3.0, 3.0], path,
                                     gain=rf.BED_GAIN_WITH_VOICE)
            self.assertLessEqual(meta["bed_peak_dbfs"], -25)
            with wave.open(path) as wf:
                x = np.frombuffer(wf.readframes(wf.getnframes()),
                                  dtype="<i2")
            self.assertLess(np.abs(x).max() / 32767, 0.06)

    def test_borrowed_hero_cannot_bypass_per_line_photo_gate(self):
        import tempfile
        from PIL import Image
        os.environ["REEL_FACTORY_NO_NET"] = "1"
        job = [j for j in rf.QUEUE if j["id"] == "snap-shayari"][0]
        with tempfile.TemporaryDirectory() as d:
            assets = os.path.join(d, "assets")
            os.makedirs(assets)
            # nakli par asal-size photo file (borrowed route jaanch)
            img = Image.effect_noise((576, 1024), 60).convert("RGB")
            img.save(os.path.join(assets, "snap-song-photo-hero.jpg"),
                     quality=92)
            with self.assertRaises(rf.SnapPhotoUnavailable):
                rf.backgrounds(job, 4, d)

    def test_render_smoke_word_reveal_file(self):
        """Asal render: labeled concept demo passes; pill stays on-screen
        while the photo moves, captions stay in their fixed safe zone."""
        import shutil, subprocess, tempfile
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg nahi")
        os.environ["REEL_FACTORY_NO_NET"] = "1"
        job = dict([j for j in rf.QUEUE if j["id"] == "ramtech-reel"][0])
        lines, _ = rf.script_lines(job)
        with tempfile.TemporaryDirectory() as d:
            # Run #82: drawn scene band — asal screenshot photo
            # + exact-image review ke saath render smoke.
            from PIL import Image as _Img
            _idir = os.path.join(d, "inputs", "ramtech")
            os.makedirs(_idir, exist_ok=True)
            for _i in range(2):
                _sp = os.path.join(_idir, f"shot-{_i}.jpg")
                _Img.effect_noise((720, 1280), 60).convert(
                    "RGB").save(_sp, quality=92)
            _bgs, _src = rf.backgrounds(job, 2, d, lines[:2])
            job["visual_reviews"] = visual_reviews(
                job.get("_raw_review_images") or _bgs)
            # 1.8s/line: kul ~3.3s, media probe ke 3s minimum se upar
            # (1.4 par file probe-fail hokar null ho jati thi).
            meta = rf.render_with_meta(job, lines[:2], d, line_seconds=1.8)
            self.assertEqual(meta["status"], "preview-ready")
            self.assertTrue(os.path.getsize(meta["file"]) > 50000)
            out = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries",
                 "format=duration", "-of", "csv=p=0", meta["file"]],
                capture_output=True, text=True)
            self.assertAlmostEqual(float(out.stdout.strip()),
                                   meta["duration_sec"], delta=0.3)
            from PIL import Image
            dot_x = rf.SAFE["x0"] + 38
            dot_y = rf.SAFE["y0"] + 36
            for idx, second in enumerate((0.2, 2.2)):
                frame_path = os.path.join(d, f"pill-check-{idx}.png")
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-ss", str(second),
                     "-i", meta["file"], "-frames:v", "1", frame_path],
                    check=True)
                pixel = Image.open(frame_path).convert("RGB").getpixel(
                    (dot_x, dot_y))
                self.assertGreater(pixel[0], pixel[1] * 1.3, pixel)
                self.assertGreater(pixel[1], pixel[2], pixel)

class AceIntegration14Dec(unittest.TestCase):
    """ACE sach: code juda hai, asal gaana abhi nahi bana."""

    def tearDown(self):
        for k in ("ACE_LYRICS", "ACE_ENABLED", "HF_TOKEN", "ACE_ANONYMOUS"):
            os.environ.pop(k, None)

    def test_current_lyrics_default_rishabh(self):
        os.environ.pop("ACE_LYRICS", None)
        self.assertEqual(rf.current_lyrics(), [])
        self.assertEqual(rf.current_lyrics(allow_legacy_sample=True), rf.LYRICS)

    def test_current_lyrics_env_new_song(self):
        os.environ["ACE_LYRICS"] = "Pehli baat|Dil ki baat"
        self.assertEqual(rf.current_lyrics(), ["Pehli baat", "Dil ki baat"])
        p = rf.ace_payload(rf.current_lyrics())
        # pronunciation map Devanagari; anjaan Roman ab payload
        # par rukta hai (input-pipe 28 Dec)
        self.assertIn("पहली बात", p["lyrics"])

    def test_ace_enabled_bina_token_network_nahi(self):
        # ACE_ENABLED=true par bhi token/anonymous bina call nahi jayegi
        os.environ["ACE_ENABLED"] = "true"
        os.environ.pop("HF_TOKEN", None)
        os.environ.pop("ACE_ANONYMOUS", None)
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            job = rf.ace_submit(rf.ace_payload(rf.LYRICS), d)
            self.assertEqual(job["status"], "dry-run")

    def test_workflows_ace_juda_quota_guard(self):
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        with open(os.path.join(root, ".github/workflows/ace-song.yml"),
                  encoding="utf-8") as f:
            ace = f.read()
        with open(os.path.join(root, ".github/workflows/nightly.yml"),
                  encoding="utf-8") as f:
            nightly = f.read()
        self.assertIn("ACE_ENABLED", ace)
        self.assertIn("current_lyrics", ace)
        self.assertIn("inputs.lyrics", ace)
        # roz schedule par wahi gaana dobara nahi — quota guard
        self.assertIn("github.event_name == 'workflow_dispatch'", nightly)

    def test_app_chotu_ace_sach(self):
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        with open(os.path.join(root, "app.js"), encoding="utf-8") as f:
            app = f.read()
        # naya v7 frontend: Gaana generation queue song_reel kind se jata hai
        self.assertIn("song_reel", app)


class PerLinePhoto(unittest.TestCase):
    """Rishabh 14 Dec: stock band, painting band, har line ki alag
    photo-realistic photo generate."""

    def test_line_prompts_alag_alag(self):
        for kind in ("song", "shayari", "bakchodi"):
            prompts = [rf.line_prompt(kind, i) for i in range(4)]
            self.assertEqual(len(set(prompts)), 4, kind)
            for p in prompts:
                self.assertIn("absolutely no writing, text, letters, captions, banners, watermark", p)
                self.assertIn("real-life photograph", p)
                self.assertIn("candid snapshot", p)
                # 14 Dec jad: prompt mein banned style ke shabd hi
                # painting/anime bula lete the — ab ek bhi nahi hoga
                for banned_word in ("painting", "anime", "cartoon",
                                    "illustration", "dusk", "diya",
                                    "golden hour", "haveli"):
                    self.assertNotIn(banned_word, p.lower())
                self.assertIn("fully clothed in modest", p)
                for banned in ("watercolor", "brushwork", "brush strokes",
                               "storybook", "Indian painting"):
                    self.assertNotIn(banned, p)

    def test_snap_stock_band(self):
        with open(rf.__file__, encoding="utf-8") as f:
            src = f.read().lower()
        for banned in ("pexels", "unsplash"):  # pixabay sirf quota-route naam map hai, stock fetch nahi
            self.assertNotIn(banned, src)

    def test_unverified_cached_photos_block_hoti_hain(self):
        import tempfile
        from PIL import Image
        os.environ["REEL_FACTORY_NO_NET"] = "1"
        job = [j for j in rf.QUEUE if j["id"] == "snap-shayari"][0]
        with tempfile.TemporaryDirectory() as d:
            assets = os.path.join(d, "assets"); os.makedirs(assets)
            for i in range(4):
                Image.effect_noise((576, 1024), 60).convert("RGB").save(
                    os.path.join(assets, f"snap-shayari-photo-line{i+1}.jpg"),
                    quality=92)
            with self.assertRaises(rf.SnapPhotoUnavailable):
                rf.backgrounds(job, 4, d, rf.SHAYARI)


if __name__ == "__main__":
    unittest.main()
