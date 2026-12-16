"""Cycle56 saboot (16 Dec 2026): photo_post job run_job raaste se
media_sha256 populate karta hai ya nahi — Mercury Gap3 ka jawab.
Fake image + fake uploader; asal network/post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle56_photo_sha_16dec.py"""
import hashlib
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj
import supabase_sync as ss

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
    with open(p, "rb") as fh:
        raw = fh.read()
    import gen_images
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


base = {"kind": "photo_post", "channel": "ramtech", "id": "pp-sha1",
        "caption": "College ki asal kahani",
        "image_prompt": "students outside a college building, daylight"}

orig_image = gj._run_image
gj._run_image = fake_image_ok
try:
    with tempfile.TemporaryDirectory() as td:
        def fake_uploader(fpath, object_path):
            return {"url": "https://example.invalid/" + object_path,
                    "bucket": "fake-bucket", "object_path": object_path,
                    "remote_verified": True,
                    "remote_size": os.path.getsize(fpath)}

        r = gj.run_job(dict(base), td, env={}, uploader=fake_uploader)
        chk("run_job photo_post done",
            r.get("generation_status") == "done"
            and r.get("kind") == "photo_post", r)
        fpath = r.get("file") or ""
        chk("output file asal hai", os.path.isfile(fpath), r)
        expect = ""
        if os.path.isfile(fpath):
            with open(fpath, "rb") as fh:
                expect = "sha256-" + hashlib.sha256(fh.read()).hexdigest()
        chk("media_sha256 file ke asal SHA se milta hai",
            bool(expect) and r.get("media_sha256") == expect,
            {k: r.get(k) for k in ("media_sha256", "file")})
        chk("media_bytes asal size",
            os.path.isfile(fpath)
            and r.get("media_bytes") == os.path.getsize(fpath), r)
        chk("upload uploaded + media_url",
            r.get("upload_status") == "uploaded"
            and str(r.get("media_url") or "").startswith("https://"), r)
        ap = r.get("approval_pending") or {}
        chk("approval_pending sha wahi hai",
            ap.get("sha256") == expect and ap.get("kind") == "photo_post"
            and ap.get("status") == "pending", ap)

        # state mein apply: media_sha256 + asset_sha256 dono likhe jayein
        state = {"generation_jobs": [dict(base)]}
        ss.apply_job_result(state, "pp-sha1", r)
        item = state["generation_jobs"][0]
        chk("state media_sha256 likha", item.get("media_sha256") == expect,
            item.get("media_sha256"))
        chk("state asset_sha256 wahi (app mediaShaHex yahi padhta hai)",
            item.get("asset_sha256") == expect, item.get("asset_sha256"))

        # bina uploader bhi SHA banta hai (upload alag kadam hai)
        sub = os.path.join(td, "noupload")
        os.makedirs(sub)
        r2 = gj.run_job({**base, "id": "pp-sha2"}, sub, env={})
        chk("bina uploader bhi media_sha256 hai",
            str(r2.get("media_sha256") or "").startswith("sha256-")
            and len(r2["media_sha256"]) == 7 + 64, r2.get("media_sha256"))
finally:
    gj._run_image = orig_image

print(f"\n{len(fails)} fail" if fails else "\nSAB PASS")
sys.exit(1 if fails else 0)
