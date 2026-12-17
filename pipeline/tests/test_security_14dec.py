#!/usr/bin/env python3
"""ChatGPT security fix jaanch: ACE auto, Kaggle fail-fast, XSS cleanId,
headers, signed-URL renewal bucket/path, RLS legacy taiyaari."""
import datetime, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
sys.path.insert(0, os.path.join(ROOT, "pipeline", "ace_kaggle"))
import supabase_sync, media_host
import ace_kaggle_generate as kg

def read(*p): return open(os.path.join(ROOT, *p), encoding="utf-8").read()

# Manual ACE workflow keeps Kaggle primary; HF Spaces is credential-gated backup.
wf = read(".github", "workflows", "ace-song.yml")
assert 'default: "kaggle"' in wf and 'route not in ("kaggle", "fallback")' in wf
assert 'if job is None and route in ("fallback", "kaggle")' in wf
assert 'HF_TOKEN: ${{ secrets.HF_TOKEN }}' in wf
assert 'ACE_MODEL_DATASET_SLUG: ${{ vars.ACE_MODEL_DATASET_SLUG }}' in wf
assert "quota" in wf and "KAGGLE_POLL_MAX_SECONDS" in wf

# Kaggle fail-fast: init nateeja sakhti se, buri job id roki
assert kg._init_ok(True) and kg._init_ok(None) and kg._init_ok((True, "ok"))
assert not kg._init_ok(False) and not kg._init_ok((False, "missing model"))
assert not kg._init_ok({"success": False})
assert not kg._init_ok("Model not fully initialized. Missing components")
try:
    kg.load_jobs.__wrapped__ if hasattr(kg.load_jobs, "__wrapped__") else None
    import json, tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump([{"id": "../evil", "lyrics": "x"}], f); path = f.name
    kg.load_jobs(path); raise AssertionError("buri id pass ho gayi")
except ValueError:
    pass

# XSS cleanId: har creation darwaza, media URL sakht
app = read("app.js")
assert "isCleanId" in app and "post.id=cleanId(post.id)" in app
assert "cleanBucket" in app and "cleanObjectPath" in app
assert "media_bucket:cleanBucket" in app and "media_path:cleanObjectPath" in app

# Headers dono jagah ek jaise, CSP/frame/nosniff pakke
h1, h2 = read("_headers"), read("deploy", "_headers")
assert h1 == h2
for s in ("Content-Security-Policy", "frame-ancestors 'none'",
          "X-Content-Type-Options: nosniff", "Referrer-Policy",
          "Permissions-Policy", "object-src 'none'"):
    assert s in h1, s

# Signed URL renewal: expiry paas ho toh bucket/path se naya, door ho toh nahi
now = datetime.datetime(2026, 12, 14, tzinfo=datetime.timezone.utc)
state = {"posts": [{"id": "p1", "media_url": "https://x/old?token=1",
                    "video_url": "https://x/old?token=1",
                    "media_bucket": "media-temp",
                    "media_path": "generation/p1/reel.mp4",
                    "media_expires_at": "2026-12-15T00:00:00+00:00"},
                   {"id": "p2", "media_url": "https://x/fresh?token=2",
                    "media_bucket": "media-temp",
                    "media_path": "generation/p2/reel.mp4",
                    "media_expires_at": "2026-12-25T00:00:00+00:00"},
                   {"id": "p3", "media_url": "https://x/nopath?token=3"}],
         "generation_jobs": [{"id": "j1", "media_url": "https://x/old?token=1",
                              "media_bucket": "media-temp",
                              "media_path": "generation/p1/reel.mp4",
                              "media_expires_at": "2026-12-15T00:00:00+00:00"}]}
calls = []
def signer(bucket, path):
    calls.append((bucket, path)); return {"url": "https://x/new?token=9"}
out = supabase_sync.renew_signed_urls(state, signer, now=now)
assert out["renewed"] == 2 and len(calls) == 1, out   # ek path, ek call
assert state["posts"][0]["media_url"].endswith("token=9")
assert state["posts"][0]["video_url"].endswith("token=9")
assert state["posts"][1]["media_url"].endswith("token=2")  # fresh chhua nahi
assert out["skipped_no_path"] == 1
# Bura path signer tak jata hi nahi
bad = media_host.supabase_signed_url("../secret.mp4", env={
    "SUPABASE_URL": "https://x.supabase.co", "SUPABASE_SERVICE_KEY": "k"})
assert "error" in bad

# RLS legacy taiyaari: backup kadam comment mein, live delete nahi
schema = read("schema.sql")
assert "app_state_backup_legacy" in schema
assert "media_bucket" in schema and "media_path" in schema
for line in schema.splitlines():
    assert not line.strip().lower().startswith("delete from public.app_state"), line

print("security-14dec PASS")
