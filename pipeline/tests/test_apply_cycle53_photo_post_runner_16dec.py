"""Cycle53 apply (16 Dec 2026): Mercury photo-post runner draft asal
code mein, Muse 6 sudhaar ke saath — caption sirf caption->title
(script/topic kabhi nahi), seen_hashes malformed fail-closed,
validation image generation se pehle, asal wajah barkarar,
channel_formats sibling import, novelty_hash extra se done mein.
Chalao: python3 pipeline/tests/test_apply_cycle53_photo_post_runner_16dec.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import generation_jobs as gj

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
    return gj._done(p, "src.jpg", {"route": "fake"})


def fake_image_fail(item, out_dir, env):
    calls["image"] += 1
    return gj._blocked("photo route fail: asal wajah XYZ")


base = {"kind": "photo_post", "channel": "ramtech",
        "caption": "College ki asal kahani",
        "image_prompt": "students outside a college building, daylight"}

with tempfile.TemporaryDirectory() as td:
    # validation pehle: galat channel par image nahi chalegi
    gj._run_image = fake_image_ok
    calls["image"] = 0
    r = gj._run_photo_post({**base, "channel": "galat"}, td, {})
    chk("galat channel blocked", r["generation_status"] == "blocked", r)
    chk("galat channel par image nahi chali", calls["image"] == 0)

    # script/topic caption nahi banti
    r = gj._run_photo_post(
        {"kind": "photo_post", "channel": "ramtech",
         "script": "lambi script " * 50, "topic": "topic text",
         "image_prompt": "x"}, td, {})
    chk("script/topic caption nahi", r["generation_status"] == "blocked"
        and "caption missing" in r["generation_error"], r)
    chk("caption missing par image nahi chali", calls["image"] == 0)

    # non-string caption blocked
    r = gj._run_photo_post({**base, "caption": 5}, td, {})
    chk("non-string caption blocked",
        r["generation_status"] == "blocked", r)

    # title fallback chalta hai; each render gets its own output folder
    # so a previous file cannot mask the novelty_hash duplicate check.
    item = {k: v for k, v in base.items() if k != "caption"}
    item["title"] = "Title caption"
    title_dir = os.path.join(td, "title-fallback")
    os.makedirs(title_dir)
    r = gj._run_photo_post(item, title_dir, {})
    chk("title fallback done", r["generation_status"] == "done", r)
    chk("novelty_hash done mein",
        isinstance(r.get("novelty_hash"), str)
        and len(r["novelty_hash"]) == 64, r)
    chk("dry_run True", r.get("dry_run") is True, r)
    chk("output file asal hai", os.path.isfile(r.get("file") or ""), r)

    # Explicit lyrics_record must override title and appear in rendered QA.
    lyric_lines = ["Aaj teri yaad aayi", "Raat bhar sitare jagmagaye"]
    lyrics_dir = os.path.join(td, "lyrics-record")
    os.makedirs(lyrics_dir)
    r_lyrics = gj._run_photo_post(
        {**base, "lyrics_record": {"lines": [
            {"display_text": lyric_lines[0]},
            {"display_text": lyric_lines[1]},
        ]}}, lyrics_dir, {})
    chk("lyrics_record overlay done",
        r_lyrics["generation_status"] == "done"
        and r_lyrics.get("caption_lines") == lyric_lines, r_lyrics)

    # Hindi lyrics must use a Devanagari-capable font, never DejaVu tofu.
    import channel_formats as cf
    hindi_paths = cf._PHOTO_POST_FONTS["devanagari"]
    chk("photo Devanagari font excludes DejaVu",
        not any("DejaVuSans" in path for path in hindi_paths))
    hindi_font = cf._caption_font("दिल्ली की रात", 48)
    chk("photo Devanagari font loaded",
        hindi_font is not None
        and "DejaVuSans" not in str(getattr(hindi_font, "path", "")),
        getattr(hindi_font, "path", None))

    # Old/list-shaped lyrics_record payload is supported as well.
    # New words => new rendered pixels; exact repeats remain blocked.
    list_lyrics = ["Subah ne dastak di", "Nayi kahani ban gayi"]
    lyrics_list_dir = os.path.join(td, "lyrics-list")
    os.makedirs(lyrics_list_dir)
    r_list = gj._run_photo_post(
        {**base, "lyrics_record": list_lyrics}, lyrics_list_dir, {})
    chk("lyrics list overlay done",
        r_list["generation_status"] == "done"
        and r_list.get("caption_lines") == list_lyrics, r_list)

    # duplicate: wahi seen_hash dobara -> render reject, asal wajah
    r2_dir = os.path.join(td, "duplicate-different-caption")
    os.makedirs(r2_dir)
    r2 = gj._run_photo_post(
        {**base, "_photo_post_seen_hashes": [r["novelty_hash"]]},
        r2_dir, {})
    # caption alag hai isliye hash alag ho sakta hai; duplicate tabhi
    # jab render wahi bane — isliye seedha wahi item dobara:
    r3_dir = os.path.join(td, "duplicate-same-caption")
    os.makedirs(r3_dir)
    r3 = gj._run_photo_post(
        {**item, "_photo_post_seen_hashes": [r["novelty_hash"]]},
        r3_dir, {})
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
    fail_dir = os.path.join(td, "image-failure")
    os.makedirs(fail_dir)
    r = gj._run_photo_post(base, fail_dir, {})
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

gj._run_image = orig_image
print(f"\n{len(fails)} fail" if fails else "\nSAB PASS")
sys.exit(1 if fails else 0)
