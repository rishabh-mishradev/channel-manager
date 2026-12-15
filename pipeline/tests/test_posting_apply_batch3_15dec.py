"""Batch 3 posting-side gate splice jaanch — offline, network zero."""
import datetime, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
for k in list(os.environ):
    if k.startswith(("POSTING_", "YT_REFRESH_", "IG_TOKEN_", "GOOGLE_", "META_")):
        del os.environ[k]
os.environ["POSTING_ENABLED"] = "false"
import posting, generation_jobs as gj, media_host, meta_token_refresh, youtube_auth

PASS = FAIL = 0
def check(name, cond):
    global PASS, FAIL
    if cond: PASS += 1; print(" ok", name)
    else: FAIL += 1; print(" FAIL", name)

calls = []
def boom(*a, **k):
    calls.append((a, k)); raise AssertionError("network/opener call hua")

# Taale: final OK nahi = band; final OK ho tab bhi 17 Dec se pehle band.
check("default final OK nahi band", not posting.posting_gate(today=datetime.date(2026,12,20))[0])
check("final OK par 16 Dec band", not posting.posting_gate(
    today=datetime.date(2026,12,16), state={"postingFinalOk": True})[0])
check("postingFinalOk=1 truthy band", not posting.posting_gate(
    today=datetime.date(2026,12,20), state={"postingFinalOk": 1})[0])

# Dry-run: opener/transport kabhi nahi bulaega.
r = posting.yt_upload("snap", "T", "d", ["x"], opener=boom, transport=boom)
check("yt dry-run network zero", r.get("dry_run") is True and not calls)
r = posting.ig_post_reel("snap", "https://cdn.example/v.mp4", "cap", opener=boom)
check("ig dry-run network zero", r.get("dry_run") is True and not calls)
r = posting.ig_post_reel_resumable("snap", "/nope.mp4", "cap", opener=boom, transport=boom)
check("ig resumable dry-run network zero", r.get("dry_run") is True and not calls)

# Malformed dry-run mein bhi saaf block, crash/network nahi.
r = posting.yt_upload("snap", "T", "d", "tags-string", opener=boom)
check("yt tags string block", "error" in r and not calls)
r = posting.yt_upload("snap", "T", "d", [], video_url="javascript:alert(1)", opener=boom)
check("yt js url block", "error" in r and not calls)
r = posting.ig_post_reel("snap", "http://127.0.0.1/v.mp4", "cap", opener=boom)
check("ig private http url dry problems", r.get("dry_run") is True
      and r.get("url_ok") is False and not calls)
r = posting.ig_post_reel_resumable("snap", "/nope.mp4", 123, opener=boom)
check("ig resumable caption type block", "error" in r and not calls)

# Wrapper/raw: galat URL/method/header network se pehle ValueError.
for name, fn in [
    ("request http block", lambda: posting._request("http://example.com")),
    ("request private block", lambda: posting._request("https://127.0.0.1/x")),
    ("raw method block", lambda: posting._raw_request("get", "https://example.com")),
    ("raw header CRLF block", lambda: posting._raw_request(
        "GET", "https://example.com", {"X-Test": "a\r\nInjected: 1"})),
]:
    try: fn(); check(name, False)
    except Exception: check(name, True)
check("range malformed fallback", posting._range_next({"range": "bytes=5-99"}, 7) == 7)
check("range sahi", posting._range_next({"range": "bytes=0-99"}, 7) == 100)

# Token/analytics/insights: blank secret + malformed bina network.
os.environ["IG_TOKEN_SNAP"] = "   "
r = posting.ig_insights("snap", media_id="12345", opener=boom)
check("ig blank token block", "error" in r and not calls)
r = posting.ig_insights("snap", media_id="123/../me", opener=boom)
check("ig media id injection block", "error" in r and not calls)
r = posting.yt_analytics("snap", "20261201", "2026-12-14", opener=boom)
check("yt analytics basic date block", "error" in r and not calls)
st = posting.wiring_status(state="galat")
check("wiring malformed state band", st["posting_allowed"] is False)

# posting_plans dry-run: poster kabhi nahi, ledger attempting nahi.
state = {"posts": [{"id": "p1", "channel": "snap", "status": "APPROVED",
                    "title": "T", "caption": "cap", "scheduleDate": "2026-12-15",
                    "scheduleTime": "19:00", "destinations": ["youtube"],
                    "media_url": "https://cdn.example/v.mp4",
                    "asset_sha256": "a" * 64}]}
import channel_manifest as cm
state["posts"][0]["approval_fingerprint"] = cm.approval_sha(state["posts"][0])
plan_calls = []
def dry_poster(*a, **k):
    plan_calls.append((a, k)); return {"dry_run": True, "status": "dry-run"}
plans = gj.posting_plans(state, today=datetime.datetime(2026,12,15,19,30),
                         poster={"yt": dry_poster, "ig": boom, "download": boom})
check("posting_plans dry-run download/ig zero", plans[0]["status"] == "dry-run"
      and len(plan_calls) == 1 and not calls)
check("posting_plans malformed state", gj.posting_plans("galat") == [] or
      gj.posting_plans("galat")[0]["status"] == "blocked")

# media_host / meta / youtube_auth gates.
try: media_host.plan("galat"); check("media plan unknown block", False)
except ValueError: check("media plan unknown block", True)
check("media validate private block",
      not media_host.validate_public_url("https://127.0.0.1/v.mp4")["ok"])
check("meta check bina issued network nahi",
      meta_token_refresh.main(["--check"]) == 1)
try: youtube_auth.secret_name("../snap"); check("ytauth traversal block", False)
except BaseException: check("ytauth traversal block", True)
check("ytauth secret naam", youtube_auth.secret_name("snap") == "YT_REFRESH_SNAP")

print(f"\n{PASS} pass, {FAIL} fail")
sys.exit(1 if FAIL else 0)
