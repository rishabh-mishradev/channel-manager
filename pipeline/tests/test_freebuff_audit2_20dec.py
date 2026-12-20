"""Freebuff dusra audit 20 Dec — F1-F7 targeted test."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.chdir(os.path.join(os.path.dirname(__file__), "..", ".."))

import nightly_run as nr
import generation_jobs as gj
import model_health as mh

fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

# F6 Groq primary
import inspect
check("F6 groq live check 120b",
      "GROQ_WANTED[0]" in inspect.getsource(mh.groq_live_check)
      and mh.GROQ_WANTED[0] == "openai/gpt-oss-120b")

# F4 summary per-field
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "s.json")
    nr._write(p, {"ok": 1, "bad": {1, 2}, "raw": b"abc",
                  "obj": object()})
    data = json.load(open(p, encoding="utf-8"))
    check("F4 summary bacha", data.get("ok") == 1
          and "write_error" not in data)

# F3 preview preserve
r = {"media_url": "https://x/v.mp4", "approval_pending": {"a": 1}}
gj._preserve_preview_on_block(r)
check("F3 preview bacha", r.get("preview_only") is True
      and "approval_pending" not in r)

# F5 crash row source
src = inspect.getsource(nr.run)
check("F5 crash wajah", src.count('"generation_error": f"{type(e).__name__}: {e}"') >= 2)

# F7 auto thumbnail failure visible, job not blocked
r2 = {"file": "/nonexistent.mp4", "generation_status": "done"}
gj._auto_video_thumbnail(r2, {"id": "t1", "channel": "snap"},
                         tempfile.mkdtemp(), {}, None)
check("F7 thumbnail_error dikha", bool(r2.get("thumbnail_error"))
      and r2["generation_status"] == "done")

# F1 app.js tags migrate
app = open("app.js", encoding="utf-8").read()
check("F1 tags migrate", "tags:_tags" in app
      and "Array.isArray(j.tags)" in app
      and "thumbnail_error" in app)
check("F1 deploy mirror", app == open("deploy/app.js", encoding="utf-8").read())

# F2 seed placeholder source
import supabase_sync as ss
src2 = inspect.getsource(ss.apply_job_result)
check("F2 seed refill", "seed_placeholder" in src2
      and "Test reel — asal MP4 saboot" in src2)

print("SAB PASS" if not fails else f"FAIL: {fails}")
sys.exit(1 if fails else 0)
