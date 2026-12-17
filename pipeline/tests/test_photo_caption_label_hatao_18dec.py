"""18 Dec 2026 Rishabh aadesh: photo par 'Gaana reel — ...' jaisi
caption patti SAB HATAO.

- photo_post par title/caption label kabhi overlay nahi hoga.
- Sirf asal lyric lines (lyrics/lyrics_record/lines/song script)
  photo par aayengi, ek baar; lyrics na hon toh saaf photo.
- Thumbnail FLUX: env os.environ (Mapping, dict nahi) aaye toh
  Cloudflare key gayab nahi hogi (nightly #43 jad).
- Snap/editing photo_post par exact-image visual review chalega;
  bigde haath wali photo review fail par blocked, wajah ke saath.
Chalao: python3 pipeline/tests/test_photo_caption_label_hatao_18dec.py
"""
import hashlib
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_formats as cf
import generation_jobs as gj
import gen_images
import supabase_sync

fails = []


def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name
          + (f" {extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


def fake_image_ok(item, out_dir, env):
    from PIL import Image
    p = os.path.join(out_dir, "src.jpg")
    img = Image.new("RGB", (900, 1100), (30, 30, 90))
    for x in range(0, 900, 30):
        for y in range(0, 1100, 30):
            img.paste(((x * 7) % 200, (y * 5) % 200, 120),
                      (x, y, x + 15, y + 15))
    img.save(p, "JPEG")
    with open(p, "rb") as f:
        raw = f.read()
    prompt = str(item.get("image_prompt") or item.get("prompt")
                 or item.get("topic") or item.get("title") or "")
    proof = {
        "version": 1, "verified": True, "source": "generated",
        "route": "cloudflare", "model": "test-photo-model",
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "source_bytes": len(raw), "source_width": 900,
        "source_height": 1100,
        "prompt_sha256": hashlib.sha256(
            gen_images.scene_prompt(prompt).encode("utf-8")).hexdigest(),
        "seed": 42,
    }
    return gj._done(p, "src.jpg", {
        "route": "cloudflare", "image_route": "cloudflare",
        "image_model": "test-photo-model", "image_route_proof": proof})


orig_image = gj._run_image
gj._run_image = fake_image_ok
try:
    with tempfile.TemporaryDirectory() as td:
        # 1) Renderer: khaali caption = saaf photo, patti nahi
        src = os.path.join(td, "src.jpg")
        fake_image_ok({"image_prompt": "x"}, td, {})
        r = cf.render_photo_post(src, "", "ramtech", td)
        chk("render khaali caption saaf photo ok",
            r.get("status") == "ok" and r.get("caption_lines") == [], r)

        # 2) Title-only job: label overlay nahi, saaf photo done
        r = gj._run_photo_post(
            {"kind": "photo_post", "channel": "ramtech",
             "title": "Gaana reel — Rishabh ke shabd",
             "caption": "Gaana reel — Rishabh ke shabd",
             "image_prompt": "young man on a bench, daylight"}, td, {})
        chk("title/caption label overlay nahi — saaf photo done",
            r.get("generation_status") == "done"
            and r.get("caption_lines") == [], r)
        proof = r.get("image_route_proof") or {}
        chk("saaf photo proof caption_line_count 0",
            proof.get("caption_line_count") == 0
            and proof.get("caption_lines_sha256")
            == supabase_sync.photo_caption_lines_sha256([]), proof)

        # 3) Multiline caption field bhi label hai, lyrics nahi
        td3 = os.path.join(td, "multi")
        os.makedirs(td3)
        r = gj._run_photo_post(
            {"kind": "photo_post", "channel": "ramtech",
             "title": "Gaana reel",
             "caption": "Gaana reel — Rishabh ke shabd\nDusri patti line",
             "image_prompt": "young man on a bench, evening"}, td3, {})
        chk("multiline caption patti bhi overlay nahi",
            r.get("generation_status") == "done"
            and r.get("caption_lines") == [], r)

        # 4) Asal lyrics barkarar — ek baar, wahi lines
        lines = ["Abhi shok ke liye likhta hu",
                 "Kabhi jarurat ban jayegi"]
        r = gj._run_photo_post(
            {"kind": "photo_post", "channel": "ramtech",
             "title": "Gaana reel — Rishabh ke shabd",
             "lyrics": "\n".join(lines),
             "image_prompt": "young man writing, daylight"}, td, {})
        chk("asal lyric lines overlay barkarar",
            r.get("generation_status") == "done"
            and r.get("caption_lines") == lines, r)

        # 5) Apply writer: saaf photo proof READY band nahi karega
        td5 = os.path.join(td, "apply")
        os.makedirs(td5)
        clean = gj._run_photo_post(
            {"kind": "photo_post", "channel": "ramtech",
             "title": "Gaana reel — Rishabh ke shabd",
             "image_prompt": "young man on a bench, morning"}, td5, {})
        cproof = dict(clean.get("image_route_proof") or {})
        state = {
            "posts": [{"id": "pp-clean", "channel": "ramtech",
                       "status": "MAKING",
                       "generation_kind": "photo_post"}],
            "generation_jobs": [{"id": "pp-clean", "post_id": "pp-clean",
                                 "generation_kind": "photo_post",
                                 "status": "running"}],
        }
        result = {
            "kind": "photo_post", "generation_status": "done",
            "media_url": "https://media.example/photo.jpg",
            "media_sha256": "sha256-" + str(cproof.get("final_sha256")),
            "media_bytes": cproof.get("final_bytes"),
            "remote_verified": True,
            "image_route": "cloudflare",
            "image_model": "test-photo-model",
            "image_route_proof": cproof,
            "caption_lines": clean.get("caption_lines"),
        }
        supabase_sync.apply_job_result(state, "pp-clean", result)
        job = state["generation_jobs"][0]
        chk("apply saaf photo done barkarar + proof bacha",
            job.get("generation_status") == "done"
            and job.get("photo_caption_lines") == []
            and (job.get("image_route_proof") or {}).get(
                "caption_line_count") == 0, job)
finally:
    gj._run_image = orig_image

# 6) Thumbnail FLUX env Mapping (os.environ jaisa) — key gayab nahi
captured = {}
orig_thumb = gj._run_thumbnail


def fake_thumb(item, out_dir, env):
    captured["env"] = env
    p = os.path.join(out_dir, "t.png")
    with open(p, "wb") as f:
        f.write(b"\x89PNG" + b"x" * 100)
    return gj._done(p, "t.png",
                    {"route": "cloudflare-flux+thumbnail-engine"})


gj._run_thumbnail = fake_thumb
try:
    env_map = types.MappingProxyType({
        "CLOUDFLARE_ACCOUNT_ID": "acc-test",
        "CLOUDFLARE_API_TOKEN": "tok-test"})
    with tempfile.TemporaryDirectory() as td:
        out = gj.make_prompt_thumbnail(
            {"channel": "snap", "hook_line": "Hook", "topic": "topic"},
            td, env=env_map)
    chk("make_prompt_thumbnail Mapping env key barkarar",
        isinstance(captured.get("env"), dict)
        and captured["env"].get("CLOUDFLARE_API_TOKEN") == "tok-test"
        and out.get("generation_status") == "done",
        captured.get("env"))
finally:
    gj._run_thumbnail = orig_thumb

# _flux_bg seedha Mapping env par bhi FLUX route chalaye
orig_routes = gen_images.ROUTES


def fake_cf(scene, w, h, seed):
    gen_images._last_cf_model = gen_images.CF_PHOTO_MODEL
    from PIL import Image
    import io
    img = Image.new("RGB", (w, h), (40, 80, 120))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    return buf.getvalue()


gen_images.ROUTES = [("cloudflare", fake_cf)]
try:
    with tempfile.TemporaryDirectory() as td:
        path, route = gj._flux_bg(
            "bench scene", td,
            types.MappingProxyType({
                "CLOUDFLARE_ACCOUNT_ID": "acc-test",
                "CLOUDFLARE_API_TOKEN": "tok-test"}))
    chk("_flux_bg Mapping env par FLUX chala",
        bool(path) and route == "cloudflare", (path, route))
finally:
    gen_images.ROUTES = orig_routes

# 7) Snap photo_post visual review: fail = blocked wajah ke saath,
#    pass = done + review result mein
import reel_factory as rf

orig_produce = rf.produce_visual_reviews_detailed
orig_render = cf.render_photo_post


def fake_render(**kw):
    from PIL import Image
    out = os.path.join(kw["output_dir"], "rendered.jpg")
    Image.new("RGB", (1080, 1350), (30, 30, 40)).save(out, "JPEG")
    raw = open(out, "rb").read()
    lines = [ln for ln in kw["caption"].splitlines() if ln.strip()]
    return {"status": "ok", "output_path": out,
            "novelty_hash": hashlib.sha256(raw).hexdigest(),
            "dimensions": [1080, 1350], "contrast_ratio": 5.0,
            "caption_lines": lines}


gj._run_image = fake_image_ok
cf.render_photo_post = fake_render
try:
    with tempfile.TemporaryDirectory() as td:
        rf.produce_visual_reviews_detailed = (
            lambda *a, **k: (None, "vision wajah XYZ"))
        r = gj._run_photo_post(
            {"kind": "photo_post", "channel": "snap",
             "title": "Gaana reel — Rishabh ke shabd",
             "image_prompt": "young man on a bench"}, td, {})
        chk("snap photo visual review fail blocked + wajah",
            r.get("generation_status") == "blocked"
            and "vision wajah XYZ" in str(r.get("generation_error")), r)

        rf.produce_visual_reviews_detailed = lambda *a, **k: ([{
            "line_id": 0, "line": a[1][0],
            "image_sha256": "a" * 64, "subject_match": True,
            "photorealistic": True, "face_status": "uncropped",
            "detail_ok": False, "route": "gemini",
            "reason": "haath jude hue bigde hain"}], "")
        r = gj._run_photo_post(
            {"kind": "photo_post", "channel": "snap",
             "title": "Gaana reel — Rishabh ke shabd",
             "image_prompt": "young man on a bench"}, td, {})
        chk("bigde haath hadd par blocked + wajah poori",
            r.get("generation_status") == "blocked"
            and "haath" in str(r.get("generation_error"))
            and "3/3" in str(r.get("generation_error")), r)

        def _produce_pass(*a, **k):
            # Producer PIL Image leta hai, path nahi
            assert hasattr(a[0][0], "convert"), type(a[0][0])
            return ([{
                "line_id": 0, "line": a[1][0],
                "image_sha256": "a" * 64, "subject_match": True,
                "photorealistic": True, "face_status": "uncropped",
                "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True, "route": "gemini", "reason": ""}], "")
        rf.produce_visual_reviews_detailed = _produce_pass
        r = gj._run_photo_post(
            {"kind": "photo_post", "channel": "snap",
             "title": "Gaana reel — Rishabh ke shabd",
             "image_prompt": "young man on a bench"}, td, {})
        chk("snap photo visual review pass done, label nahi",
            r.get("generation_status") == "done"
            and r.get("caption_lines") == []
            and bool(r.get("visual_reviews")), r)
finally:
    rf.produce_visual_reviews_detailed = orig_produce
    cf.render_photo_post = orig_render
    gj._run_image = orig_image


# 7b) Regeneration loop (18 Dec dusra aadesh): bigdi photo rukte
# hi wajah ke sudhaar ke saath dobara bane, fir check, hadd 3.
gj._run_image = fake_image_ok
cf.render_photo_post = fake_render
_prompts_seen = []
_orig_fake_ok = fake_image_ok
def _capturing_image(item, out_dir, env):
    _prompts_seen.append(str(item.get("image_prompt") or ""))
    return _orig_fake_ok(item, out_dir, env)
gj._run_image = _capturing_image
try:
    with tempfile.TemporaryDirectory() as td:
        _calls = {"n": 0}
        def _produce_fail_then_pass(*a, **k):
            _calls["n"] += 1
            if _calls["n"] == 1:
                return ([{"line_id": 0, "line": a[1][0],
                          "image_sha256": "a" * 64,
                          "subject_match": True,
                          "photorealistic": False,
                          "face_status": "uncropped",
                          "detail_ok": False, "route": "gemini",
                          "reason": "haath jude hue, AI look"}], "")
            return ([{"line_id": 0, "line": a[1][0],
                      "image_sha256": "b" * 64,
                      "subject_match": True, "photorealistic": True,
                      "face_status": "uncropped", "detail_ok": True, "natural_appearance": True, "anatomy_ok": True, "text_free": True,
        "natural_appearance": True, "anatomy_ok": True,
        "text_free": True,
                      "route": "gemini", "reason": ""}], "")
        rf.produce_visual_reviews_detailed = _produce_fail_then_pass
        _prompts_seen.clear()
        r = gj._run_photo_post(
            {"kind": "photo_post", "channel": "snap",
             "title": "Gaana reel — Rishabh ke shabd",
             "image_prompt": "young man on a bench"}, td, {})
        chk("bigdi photo regeneration se pass done",
            r.get("generation_status") == "done"
            and r.get("regeneration_attempts") == 2, r)
        chk("dusri koshish prompt mein haath sudhaar ghusa",
            len(_prompts_seen) == 2
            and "five natural fingers" in _prompts_seen[1]
            and "no text" in _prompts_seen[1].lower(),
            _prompts_seen)
        chk("dusri koshish prompt mein AI-look sudhaar ghusa",
            len(_prompts_seen) == 2
            and "natural skin" in _prompts_seen[1], _prompts_seen)
        _routes = [a.get("route") for a in r.get("attempts") or []]
        chk("quota attempts mein dono photo + dono review gine",
            _routes.count("cloudflare") == 2
            and _routes.count("gemini") == 2, _routes)

        # Hadd: har baar fail -> 3 koshish, wajah poori, chup nahi
        rf.produce_visual_reviews_detailed = lambda *a, **k: ([{
            "line_id": 0, "line": a[1][0], "image_sha256": "a" * 64,
            "subject_match": True, "photorealistic": True,
            "face_status": "uncropped", "detail_ok": False,
            "route": "gemini", "reason": "haath bigde hain"}], "")
        _prompts_seen.clear()
        r = gj._run_photo_post(
            {"kind": "photo_post", "channel": "snap",
             "title": "Gaana reel",
             "image_prompt": "young man on a bench"}, td, {})
        chk("hadd 3/3 par blocked, wajah poori",
            r.get("generation_status") == "blocked"
            and len(_prompts_seen) == 3
            and "3/3" in str(r.get("generation_error"))
            and "haath bigde" in str(r.get("generation_error")), r)
        _routes = [a.get("route") for a in r.get("attempts") or []]
        chk("hadd par bhi attempts quota mein gine",
            _routes.count("cloudflare") == 3
            and _routes.count("gemini") == 3, _routes)

        # Vision route hi mare toh regeneration quota barbaad nahi
        rf.produce_visual_reviews_detailed = (
            lambda *a, **k: (None, "vision route fail XYZ"))
        _prompts_seen.clear()
        r = gj._run_photo_post(
            {"kind": "photo_post", "channel": "snap",
             "title": "Gaana reel",
             "image_prompt": "young man on a bench"}, td, {})
        chk("vision route fail par ek hi photo, wajah saaf",
            r.get("generation_status") == "blocked"
            and len(_prompts_seen) == 1
            and "vision route fail XYZ" in str(
                r.get("generation_error")), r)
finally:
    rf.produce_visual_reviews_detailed = orig_produce
    cf.render_photo_post = orig_render
    gj._run_image = orig_image

# 8) App taraf: caption/title lazmi wala gate gaya, saaf photo
#    proof (count 0) app mein bhi chalega — dono copy
root = os.path.join(os.path.dirname(__file__), "..", "..")
for rel in ("app.js", os.path.join("deploy", "app.js")):
    text = open(os.path.join(root, rel), encoding="utf-8").read()
    chk(f"{rel} caption/title lazmi gate nahi",
        "caption ya title zaroori" not in text)
    chk(f"{rel} saaf photo proof count 0 chalega",
        "caption_line_count<1" not in text)

print(f"\n{len(fails)} FAIL" if fails else "\nSAB PASS")
sys.exit(1 if fails else 0)
