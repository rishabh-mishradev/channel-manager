"""Cycle53 apply (16 Dec 2026): Mercury photo-post runner draft asal
code mein, Muse 6 sudhaar ke saath — caption sirf caption->title
(script/topic kabhi nahi), seen_hashes malformed fail-closed,
validation image generation se pehle, asal wajah barkarar,
channel_formats sibling import, novelty_hash extra se done mein.
Chalao: python3 pipeline/tests/test_apply_cycle53_photo_post_runner_16dec.py"""
import hashlib
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj

# Windows runners can deny Python's profile TEMP despite the repository being
# writable.  Keep this rendering integration test self-contained and clean
# its per-run children through TemporaryDirectory rather than using %TEMP%.
TEST_WORKDIR = os.path.join(os.path.dirname(__file__), ".work-photo-render")
os.makedirs(TEST_WORKDIR, exist_ok=True)

fails = []


def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name
          + (f" {extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


chk("kind photo_post", gj.job_kind({"kind": "photo_post"}) == "photo_post")
chk("kind photo-post", gj.job_kind({"kind": "photo-post"}) == "photo_post")
chk("kind ajnabee None", gj.job_kind({"kind": "foo"}) is None)
chk("runner registered",
    gj._DEFAULT_RUNNERS.get("photo_post") is gj._run_photo_post)

calls = {"image": 0}
orig_image = gj._run_image


def fake_image_ok(item, out_dir, env):
    calls["image"] += 1
    from PIL import Image
    p = os.path.join(out_dir, "src.jpg")
    img = Image.new("RGB", (900, 1100), (30, 30, 90))
    # texture taaki real-photo/contrast gate solid par na atke (ramtech)
    for x in range(0, 900, 30):
        for y in range(0, 1100, 30):
            img.paste(((x * 7) % 200, (y * 5) % 200, 120), (x, y, x + 15, y + 15))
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
            __import__("gen_images").scene_prompt(prompt).encode("utf-8")).hexdigest(),
        "seed": 42,
    }
    return gj._done(p, "src.jpg", {
        "route": "cloudflare", "image_route": "cloudflare",
        "image_model": "test-photo-model", "image_route_proof": proof})


def fake_image_fail(item, out_dir, env):
    calls["image"] += 1
    return gj._blocked("photo route fail: asal wajah XYZ")


base = {"kind": "photo_post", "channel": "ramtech",
        "caption": "College ki asal kahani",
        "image_prompt": "students outside a college building, daylight"}

with tempfile.TemporaryDirectory(dir=TEST_WORKDIR) as td:
    # validation pehle: galat channel par image nahi chalegi
    gj._run_image = fake_image_ok
    calls["image"] = 0
    r = gj._run_photo_post({**base, "channel": "galat"}, td, {})
    chk("galat channel blocked", r["generation_status"] == "blocked", r)
    chk("galat channel par image nahi chali", calls["image"] == 0)

    # 18 Dec: script/topic/title/caption label photo par kabhi
    # nahi — lyrics na hon toh saaf photo banti hai
    sub53 = os.path.join(td, "saaf")
    os.makedirs(sub53)
    r = gj._run_photo_post(
        {"kind": "photo_post", "channel": "ramtech",
         "script": "lambi script " * 50, "topic": "topic text",
         "image_prompt": "x"}, sub53, {})
    chk("script/topic label nahi, saaf photo done",
        r["generation_status"] == "done"
        and r.get("caption_lines") == [], r)

    # non-string caption label hai, overlay nahi — saaf photo
    sub53b = os.path.join(td, "saaf2")
    os.makedirs(sub53b)
    r = gj._run_photo_post({**base, "caption": 5}, sub53b, {})
    chk("non-string caption label ignore, saaf photo",
        r["generation_status"] == "done"
        and r.get("caption_lines") == [], r)

    # title label overlay nahi hota (18 Dec aadesh)
    item = {k: v for k, v in base.items() if k != "caption"}
    item["title"] = "Title caption"
    r = gj._run_photo_post(item, td, {})
    chk("title label nahi, saaf photo done",
        r["generation_status"] == "done"
        and r.get("caption_lines") == [], r)
    chk("novelty_hash done mein",
        isinstance(r.get("novelty_hash"), str)
        and len(r["novelty_hash"]) == 64, r)
    chk("dry_run True", r.get("dry_run") is True, r)
    chk("output file asal hai", os.path.isfile(r.get("file") or ""), r)

    # Explicit lyrics_record must override title and appear in rendered QA.
    lyric_lines = ["Aaj teri yaad aayi", "Raat bhar sitare jagmagaye"]
    r_lyrics = gj._run_photo_post(
        {**base, "lyrics_record": {"lines": [
            {"display_text": lyric_lines[0]},
            {"display_text": lyric_lines[1]},
        ]}}, td, {})
    chk("lyrics_record overlay done",
        r_lyrics["generation_status"] == "done"
        and r_lyrics.get("caption_lines") == lyric_lines, r_lyrics)
    _proof = r_lyrics.get("image_route_proof") or {}
    chk("photo route proves Cloudflare provider",
        r_lyrics.get("image_route") == "cloudflare"
        and _proof.get("route") == "cloudflare"
        and _proof.get("model") == "test-photo-model", r_lyrics)
    with open(r_lyrics.get("file") or "", "rb") as _lyric_photo_file:
        _lyric_photo_data = _lyric_photo_file.read()
    chk("photo route proof binds final file SHA/bytes",
        _proof.get("final_sha256") == hashlib.sha256(
            _lyric_photo_data).hexdigest()
        and _proof.get("final_bytes") == os.path.getsize(r_lyrics.get("file") or "")
        and (_proof.get("final_width"), _proof.get("final_height")) == (1080, 1350),
        _proof)

    # Hindi lyrics must use a Devanagari-capable font, never DejaVu tofu.
    import channel_formats as cf
    with open(r_lyrics.get("file") or "", "rb") as _photo_file:
        _photo_data = _photo_file.read()
    _embedded_photo_proof = cf.read_photo_evidence_jpeg(_photo_data) or {}
    chk("JPEG contains lyrics and route proof, bound to rendered bytes",
        _embedded_photo_proof.get("version") == 1
        and _embedded_photo_proof.get("verified") is True
        and _embedded_photo_proof.get("route") == "cloudflare"
        and _embedded_photo_proof.get("model") == "test-photo-model"
        and _embedded_photo_proof.get("source_sha256")
        == _proof.get("source_sha256")
        and _embedded_photo_proof.get("prompt_sha256")
        == _proof.get("prompt_sha256")
        and _embedded_photo_proof.get("caption_lines") == lyric_lines
        and _embedded_photo_proof.get("caption_lines_sha256")
        == _proof.get("caption_lines_sha256")
        and (_embedded_photo_proof.get("final_width"),
             _embedded_photo_proof.get("final_height")) == (1080, 1350)
        and hashlib.sha256(cf.strip_photo_evidence_jpeg(
            _photo_data)).hexdigest()
        == _embedded_photo_proof.get("rendered_sha256")
        and hashlib.sha256(_photo_data).hexdigest()
        == _proof.get("final_sha256"))
    from PIL import Image
    with Image.open(r_lyrics.get("file") or "") as _embedded_image:
        _embedded_image.load()
        chk("embedded JPEG remains decodable without pixel changes",
            _embedded_image.size == (1080, 1350)
            and hashlib.sha256(
                _embedded_image.convert("RGB").tobytes()).hexdigest()
                == _embedded_photo_proof.get("pixel_sha256"))
    hindi_paths = cf._PHOTO_POST_FONTS["devanagari"]
    chk("photo Devanagari font excludes DejaVu",
        not any("DejaVuSans" in path for path in hindi_paths))
    hindi_font = cf._caption_font("दिल्ली की रात", 48)
    chk("photo Devanagari font loaded",
        hindi_font is not None
        and "DejaVuSans" not in str(getattr(hindi_font, "path", "")),
        getattr(hindi_font, "path", None))

    # Old/list-shaped lyrics_record payload is supported as well.
    list_dir = os.path.join(td, "list-fixture")
    os.makedirs(list_dir)
    r_list = gj._run_photo_post(
        {**base, "lyrics_record": lyric_lines}, list_dir, {})
    chk("lyrics list overlay done",
        r_list["generation_status"] == "done"
        and r_list.get("caption_lines") == lyric_lines, r_list)

    # duplicate: wahi seen_hash dobara -> render reject, asal wajah
    r2 = gj._run_photo_post(
        {**base, "_photo_post_seen_hashes": [r["novelty_hash"]]},
        td, {})
    # caption alag hai isliye hash alag ho sakta hai; duplicate tabhi
    # jab render wahi bane — isliye seedha wahi item dobara:
    r3 = gj._run_photo_post(
        {**item, "_photo_post_seen_hashes": [r["novelty_hash"]]},
        td, {})
    chk("duplicate seen_hash blocked",
        r3["generation_status"] == "blocked"
        and "duplicate" in r3["generation_error"], r3)

    # malformed seen_hashes fail-closed, image se pehle
    calls["image"] = 0
    for bad in ("abc", [5], ["xyz"], None, {"a": 1}):
        r = gj._run_photo_post(
            {**base, "_photo_post_seen_hashes": bad}, td, {})
        chk(f"malformed seen {type(bad).__name__} blocked",
            r["generation_status"] == "blocked"
            and "fail-closed" in r["generation_error"], r)
    chk("malformed par image nahi chali", calls["image"] == 0)

    # image fail: asal wajah barkarar
    gj._run_image = fake_image_fail
    r = gj._run_photo_post(base, td, {})
    chk("image asal wajah barkarar",
        r["generation_status"] == "blocked"
        and "asal wajah XYZ" in r["generation_error"], r)

    # run_job raaste se bhi (common gate photo_post par)
    gj._run_image = fake_image_ok
    sub = os.path.join(td, "runjob")
    os.makedirs(sub)
    r = gj.run_job({**base, "id": "pp1"}, sub, env={})
    chk("run_job photo_post done", r["generation_status"] == "done"
        and r.get("kind") == "photo_post", r)

# Test the real image runner against stubbed providers: Cloudflare provenance
# is recorded and draft-only Pollinations is never called.
import gen_images
from PIL import Image
import io
old_routes = gen_images.ROUTES
old_cf_model = getattr(gen_images, "_last_cf_model", None)
provider_calls = {"cloudflare": 0, "pollinations": 0}
def _mock_cloudflare(scene, w, h, seed):
    provider_calls["cloudflare"] += 1
    image = Image.new("RGB", (w, h), (35, 70, 110))
    for x in range(0, w, 32):
        for y in range(0, h, 32):
            image.paste(((x * 3) % 255, (y * 5) % 255, 125),
                        (x, y, min(x + 16, w), min(y + 16, h)))
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=92)
    return buf.getvalue()
def _mock_pollinations(*args, **kwargs):
    provider_calls["pollinations"] += 1
    raise AssertionError("draft provider must not be called")
gen_images.ROUTES = [("cloudflare", _mock_cloudflare),
                     ("pollinations", _mock_pollinations)]
gen_images._last_cf_model = "cf-test-model"
# The earlier title/lyrics tests inject fake_image_ok. Restore the production
# runner before asserting the actual configured provider router.
gj._run_image = orig_image
with tempfile.TemporaryDirectory(dir=TEST_WORKDIR) as td:
    image_result = gj._run_image(
        {"id": "provider-proof", "image_prompt": "street documentary photo"},
        td, {"CLOUDFLARE_ACCOUNT_ID": "test-account",
             "CLOUDFLARE_API_TOKEN": "test-token"})
    _ip = image_result.get("image_route_proof") or {}
    chk("real image runner records provider and model",
        image_result.get("generation_status") == "done"
        and image_result.get("image_route") == "cloudflare"
        and image_result.get("image_model") == "cf-test-model", image_result)
    chk("real image runner source SHA binds exact bytes",
        _ip.get("source_sha256") == hashlib.sha256(
            open(image_result.get("file") or "", "rb").read()).hexdigest()
        and _ip.get("source_bytes") == os.path.getsize(
            image_result.get("file") or ""), _ip)
    chk("draft provider route is never called",
        provider_calls == {"cloudflare": 1, "pollinations": 0},
        provider_calls)
gen_images.ROUTES = old_routes
if old_cf_model is None:
    try:
        del gen_images._last_cf_model
    except AttributeError:
        pass
else:
    gen_images._last_cf_model = old_cf_model

# Apply writer: only a complete provider/final-media proof can reach READY.
# Use deterministic provider fixture after real-router integration test.
gj._run_image = fake_image_ok
with tempfile.TemporaryDirectory(dir=TEST_WORKDIR) as td:
    photo_ready = gj._run_photo_post(
        {**base, "id": "photo-proof-1"}, td, {})
    proof = dict(photo_ready.get("image_route_proof") or {})
    final_sha = proof.get("final_sha256", "")
    final_bytes = proof.get("final_bytes", 0)
    import supabase_sync
    state = {
        "posts": [{"id": "photo-proof-1", "channel": "ramtech",
                   "status": "MAKING", "generation_kind": "photo_post"}],
        "generation_jobs": [{"id": "photo-proof-1", "post_id": "photo-proof-1",
                             "generation_kind": "photo_post", "status": "running"}],
    }
    result = {
        "kind": "photo_post", "generation_status": "done",
        "media_url": "https://media.example/photo.jpg",
        "media_sha256": "sha256-" + final_sha,
        "media_bytes": final_bytes, "remote_verified": True,
        "approval_pending": {"status": "pending", "probe_ok": True},
        "image_route": "cloudflare", "image_model": "test-photo-model",
        "image_route_proof": proof,
        "caption_lines": photo_ready.get("caption_lines"),
    }
    with open(photo_ready.get("file") or "", "rb") as _photo_file:
        _ready_photo_data = _photo_file.read()
    chk("photo final proof binds actual rendered JPEG",
        photo_ready.get("generation_status") == "done"
        and os.path.isfile(photo_ready.get("file") or "")
        and proof.get("final_sha256") == hashlib.sha256(
            _ready_photo_data).hexdigest()
        and proof.get("final_sha256") != photo_ready.get("novelty_hash")
        and proof.get("final_width") == 1080
        and proof.get("final_height") == 1350, photo_ready)
    _embedded = cf.read_photo_evidence_jpeg(_ready_photo_data)
    chk("embedded photo evidence survives the READY handoff",
        isinstance(_embedded, dict)
        and _embedded.get("caption_lines")
        == photo_ready.get("caption_lines")
        and _embedded.get("route") == "cloudflare")
    supabase_sync.apply_job_result(state, "photo-proof-1", result)
    post = state["posts"][0]
    chk("valid photo provider proof reaches READY",
        post.get("status") == "READY" and post.get("image_route") == "cloudflare"
        and post.get("image_route_proof", {}).get("final_sha256") == final_sha
        and post.get("photo_caption_lines") == photo_ready.get("caption_lines"), post)
    bad_state = {
        "posts": [{"id": "photo-proof-2", "channel": "ramtech",
                   "status": "MAKING", "generation_kind": "photo_post"}],
        "generation_jobs": [{"id": "photo-proof-2", "post_id": "photo-proof-2",
                             "generation_kind": "photo_post", "status": "running"}],
    }
    bad = dict(result)
    bad["image_route"] = "pollinations"
    bad_proof = dict(proof)
    bad_proof["route"] = "pollinations"
    bad["image_route_proof"] = bad_proof
    supabase_sync.apply_job_result(bad_state, "photo-proof-2", bad)
    chk("draft provider cannot enter READY",
        bad_state["posts"][0].get("status") != "READY"
        and bad_state["posts"][0].get("generation_status") == "blocked",
        bad_state["posts"][0])

# Approval UI only displays a usable provider proof; deploy copy stays equal.
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
with open(os.path.join(_root, "app.js"), encoding="utf-8") as f:
    _app = f.read()
with open(os.path.join(_root, "deploy", "app.js"), encoding="utf-8") as f:
    _deploy_app = f.read()
chk("Approval UI enforces and displays provider proof",
    "imageRouteProofReady" in _app and "imageRouteProofHTML" in _app
    and "image_route_proof" in _app)
chk("deploy/app.js mirrors app.js", _app == _deploy_app)

gj._run_image = orig_image
print(f"\n{len(fails)} fail" if fails else "\nSAB PASS")
sys.exit(1 if fails else 0)
