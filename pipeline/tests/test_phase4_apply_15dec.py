"""Batch 9 Phase 4 splice — offline jaanch (15 Dec 2026).

Koi network/provider/post nahi. Asal ffmpeg/Pillow chhoti file par.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import clip_engine
import effect_recipe
import gen_images
import generation_jobs as gj
import media_probe
import pacing
import reel_factory as rf
import thumbnail_engine

PASS = []


def check(name, fn):
    fn()
    PASS.append(name)
    print("PASS", name)


def _ffmpeg(args):
    subprocess.run(["ffmpeg", "-y", "-v", "error"] + args,
                   check=True, timeout=120)


def t_caption_qa():
    good = [{"word": "a", "start": 0, "end": 0.4},
            {"word": "b", "start": 0.4, "end": 0.8}]
    assert pacing.caption_qa(good, 2, expected_text="a b")["ok"]
    assert not pacing.caption_qa(good, 2, expected_text="x y")["ok"]
    overlap = [{"word": "a", "start": 0, "end": 0.9},
               {"word": "b", "start": 0.5, "end": 1.0}]
    assert not pacing.caption_qa(overlap, 2)["ok"]
    tez = [{"word": str(i), "start": i * 0.1, "end": i * 0.1 + 0.09}
           for i in range(10)]
    assert not pacing.caption_qa(tez, 1)["ok"]


def t_audio_signal():
    with tempfile.TemporaryDirectory() as d:
        tone = os.path.join(d, "tone.mp3")
        silent = os.path.join(d, "silent.mp3")
        _ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                 tone])
        _ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                 "-t", "2", silent])
        assert media_probe.validate_audio_signal(tone)["ok"]
        assert not media_probe.validate_audio_signal(silent)["ok"]
        assert not media_probe.validate_audio_signal("/nope.mp3")["ok"]


def t_effect_manifest():
    recipe = effect_recipe.pick_recipe(category="lyric_typography",
                                       seed="batch9")
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"asal-source")
        path = f.name
    try:
        m = effect_recipe.validate_recipe_manifest(recipe, [path])
        assert m["ok"] and m["applied_effects"], m
        assert not effect_recipe.validate_recipe_manifest(recipe, [])["ok"]
        bad = dict(recipe, combo_key="0" * 16)
        assert not effect_recipe.validate_recipe_manifest(bad, [path])["ok"]
    finally:
        os.unlink(path)


def t_before_after_sakhti():
    with tempfile.TemporaryDirectory() as d:
        a = os.path.join(d, "a.mp4")
        b = os.path.join(d, "b.mp4")
        for p, color in ((a, "red"), (b, "blue")):
            _ffmpeg(["-f", "lavfi", "-i",
                     f"color=c={color}:s=320x568:r=10:d=1",
                     "-c:v", "libx264", "-pix_fmt", "yuv420p", p])
        try:
            clip_engine.before_after_reel(a, a, os.path.join(d, "o.mp4"),
                                          audio_path=a)
            raise AssertionError("same file chal gayi")
        except ValueError:
            pass
        try:
            clip_engine.before_after_reel(a, b, os.path.join(d, "o.mp4"))
            raise AssertionError("bina audio final chal gaya")
        except ValueError:
            pass


def t_thumbnail():
    with tempfile.TemporaryDirectory() as d:
        r = thumbnail_engine.render_thumbnail(
            "Test title", "ramtech", os.path.join(d, "t.png"), "A")
        assert r["contrast_badge"] >= 4.5 and r["contrast_cta"] >= 4.5
        orig = thumbnail_engine._font_path
        thumbnail_engine._font_path = lambda title: None
        try:
            try:
                thumbnail_engine.render_thumbnail(
                    "Test", "ramtech", os.path.join(d, "x.png"), "A")
                raise AssertionError("bina font render ho gaya")
            except ValueError:
                pass
        finally:
            thumbnail_engine._font_path = orig
        out = gj._run_thumbnail({"channel": "ramtech", "title": "Demo"},
                                d, {})
        assert out["generation_status"] == "done", out


def t_song_gate_flags():
    gate = rf.quality_gate([], ["line"], "song", {"voice": True})
    assert not gate["ok"]
    assert any("vocal_verified" in r for r in gate["reasons"])
    assert any("lyric_alignment" in r for r in gate["reasons"])


def t_snap_photo_wait():
    # no-net + cached draft route = WAIT, drawn fallback kabhi nahi
    with tempfile.TemporaryDirectory() as d:
        assets = os.path.join(d, "assets")
        os.makedirs(assets)
        from PIL import Image
        import random
        for i in (1, 2):
            p = os.path.join(assets, f"j1-photo-line{i}.jpg")
            rnd = random.Random(i)
            img = Image.new("RGB", (540, 960))
            img.putdata([(rnd.randrange(256), rnd.randrange(256),
                          rnd.randrange(256))
                         for _ in range(540 * 960)])
            img.save(p, quality=95)
            assert os.path.getsize(p) > 20000
            with open(p + ".route", "w") as f:
                f.write("pollinations")
        old = os.environ.get("REEL_FACTORY_NO_NET")
        os.environ["REEL_FACTORY_NO_NET"] = "1"
        try:
            try:
                rf.backgrounds({"id": "j1", "kind": "shayari",
                                "channel": "snap"}, 2, d)
                raise AssertionError("draft cached chal gaya")
            except rf.SnapPhotoUnavailable as e:
                assert e.missing == [1, 2], e.missing
                # Run #79: draft route reject quota nahi hai — blocked
                # saaf wajah ke saath; WAITING sirf asal quota par.
                assert e.quota_like is False, e.reasons
                wait = gj._snap_wait_response(
                    e, {"snap_plan": {"combo_key": "abc"}})
                assert wait["generation_status"] == "blocked", wait
                assert "quota sabit nahi" in wait["generation_error"], wait
                assert wait["snap_plan"] == {"combo_key": "abc"}
                q = rf.SnapPhotoUnavailable(
                    "shayari", [1], ["line1: quota 429"], quota_like=True)
                wq = gj._snap_wait_response(
                    q, {"snap_plan": {"combo_key": "abc"}})
                assert wq["generation_status"] == "WAITING_FOR_FREE_QUOTA", wq
                assert wq["snap_plan"] == {"combo_key": "abc"}
        finally:
            if old is None:
                os.environ.pop("REEL_FACTORY_NO_NET", None)
            else:
                os.environ["REEL_FACTORY_NO_NET"] = old


def t_sidecar_verify():
    with tempfile.TemporaryDirectory() as d:
        from PIL import Image
        p = os.path.join(d, "line.jpg")
        Image.new("RGB", (540, 960), (10, 90, 140)).save(p, quality=95)
        with open(p + ".route", "w") as f:
            f.write("cloudflare")
        ok, why = rf._verify_cached_line_photo(
            p, "cloudflare", {"cloudflare"})
        assert not ok and why == "sidecar missing"
        ok, why = rf._backfill_cached_line_photo(
            p, "cloudflare", {"cloudflare"})
        assert not ok and "regenerate" in why, why
        assert not os.path.exists(p + ".json")


def t_gen_images_sidecar():
    # route fn nakli (offline) — sidecar asal likha jaye
    from PIL import Image
    import io
    buf = io.BytesIO()
    # batch25: flat solid ab real-photo gate se reject — photo-jaisi texture
    import random
    rng = random.Random(7)
    img = Image.new("RGB", (540, 960), (200, 30, 30))
    px = img.load()
    for y in range(960):
        for x in range(540):
            px[x, y] = (200 + rng.randint(-60, 60), 30 + rng.randint(-25, 60), 30 + rng.randint(-25, 60))
    img.save(buf, "JPEG")
    data = buf.getvalue()
    orig = gen_images.ROUTES
    orig_known = dict(gen_images._KNOWN_ROUTE_FNS)
    fake_fn = lambda prompt, seed=42: data
    gen_images.ROUTES = [("cloudflare", fake_fn)]
    # batch22: tamper-identity jaanch — test fake known table mein bhi
    gen_images._KNOWN_ROUTE_FNS["cloudflare"] = fake_fn
    try:
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "img.jpg")
            route = gen_images.generate("test prompt", out, seed=7)
            assert route == "cloudflare"
            side = json.load(open(out + ".json"))
            assert side["version"] == 2 and side["route"] == "cloudflare"
            assert side["provider"] == "cloudflare-workers-ai"
            assert side["model"] == "flux-2-klein-4b"
            assert side["sha256"] == hashlib.sha256(data).hexdigest()
            assert side["source"] == "generated" and side["seed"] == 7
            assert open(out + ".route").read() == "cloudflare"
    finally:
        gen_images.ROUTES = orig
        gen_images._KNOWN_ROUTE_FNS.clear()
        gen_images._KNOWN_ROUTE_FNS.update(orig_known)


def t_template_waiting_and_remotion():
    with tempfile.TemporaryDirectory() as d:
        out = gj._run_template(
            {"id": "t1", "template": "hook_card", "title": "Hook"}, d, {})
        assert out["generation_status"] == "WAITING_FOR_MEDIA_REVIEW", out
        assert out["qa"]["final_or_intermediate"] == "intermediate"
        # remotion disabled = wajah ke saath blocked, nakli file nahi
        out2 = gj._run_template(
            {"id": "t2", "template": "remotion", "title": "Hook"}, d,
            {"REMOTION_ENABLED": "0"})
        assert out2["generation_status"] == "blocked", out2
        assert not os.path.exists(os.path.join(d, "t2.mp4")) or \
            os.path.getsize(os.path.join(d, "t2.mp4")) == 0


def t_common_gate():
    with tempfile.TemporaryDirectory() as d:
        fake = os.path.join(d, "fake.mp4")
        with open(fake, "wb") as f:
            f.write(b"not a real mp4 at all........")
        def runner(item, out_dir, env):
            return {"generation_status": "done", "file": fake,
                    "artifact": "fake.mp4"}
        r = gj.run_job({"id": "x", "generation_kind": "reel"}, d, env={},
                       runners={"reel": runner})
        assert r["generation_status"] == "blocked", r
        assert r["file"] == fake  # saboot barkarar
        fake_png = os.path.join(d, "fake.png")
        with open(fake_png, "wb") as f:
            f.write(b"GIF89a not png")
        def runner2(item, out_dir, env):
            return {"generation_status": "done", "file": fake_png,
                    "artifact": "fake.png"}
        r2 = gj.run_job({"id": "y", "generation_kind": "thumbnail"}, d,
                        env={}, runners={"thumbnail": runner2})
        assert r2["generation_status"] == "blocked", r2


def t_vocal_verify_fail_closed():
    with tempfile.TemporaryDirectory() as d:
        tone = os.path.join(d, "tone.mp3")
        _ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                 tone])
        # env khaali = whisper route nahi milega, fail-closed
        v = gj._verify_song_vocals(tone, ["abhi shok ke liye"], {})
        assert v["vocal_verified"] is False, v
        assert v["lyric_alignment_verified"] is False


def t_snap_plan_nonmutating():
    song = {"generation_status": "waiting", "generation_error": "x"}
    out = gj._with_snap_plan(song, {"snap_plan": {"combo_key": "k"}})
    assert out["snap_plan"] == {"combo_key": "k"}
    assert "snap_plan" not in song  # asal mutate nahi


def t_app_lifecycle():
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    texts = []
    for rel in ("app.js", os.path.join("deploy", "app.js")):
        texts.append(open(os.path.join(root, rel),
                          encoding="utf-8").read())
    assert texts[0] == texts[1], "app.js/deploy alag hain"
    assert 'st==="waiting_for_free_quota"' in texts[0]
    assert 'st==="WAITING_FOR_FREE_QUOTA"' not in texts[0]
    assert '"Waiting"' in texts[0] and '"QAFailed"' in texts[0]
    assert '"Hold"' in texts[0]


if __name__ == "__main__":
    check("caption_qa", t_caption_qa)
    check("audio_signal", t_audio_signal)
    check("effect_manifest", t_effect_manifest)
    check("before_after_sakhti", t_before_after_sakhti)
    check("thumbnail", t_thumbnail)
    check("song_gate_flags", t_song_gate_flags)
    check("snap_photo_wait", t_snap_photo_wait)
    check("sidecar_verify", t_sidecar_verify)
    check("gen_images_sidecar", t_gen_images_sidecar)
    check("template_waiting_remotion", t_template_waiting_and_remotion)
    check("common_gate", t_common_gate)
    check("vocal_verify_fail_closed", t_vocal_verify_fail_closed)
    check("snap_plan_nonmutating", t_snap_plan_nonmutating)
    check("app_lifecycle", t_app_lifecycle)
    print(f"\n{len(PASS)}/{len(PASS)} PASS")
