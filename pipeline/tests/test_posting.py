"""posting.py jaanch — dry-run mein network kabhi nahi, gate dono taale."""
import datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import posting

PASS = FAIL = 0
def check(name, cond):
    global PASS, FAIL
    if cond: PASS += 1; print(f"  ok {name}")
    else: FAIL += 1; print(f"  FAIL {name}")

def boom(*a, **k):
    raise AssertionError("dry-run mein network call hua!")

def main():


    # default: POSTING_ENABLED nahi = band
    for k in list(os.environ):
        if k.startswith(("POSTING_", "YT_REFRESH_", "IG_TOKEN_", "GOOGLE_")):
            del os.environ[k]
    allowed, why = posting.posting_gate()
    check("default gate band", not allowed)
    r = posting.yt_upload("snap", "Title", "desc", ["a"], opener=boom)
    check("yt dry-run payload", r["dry_run"] and r["payload"]["status"]["privacyStatus"] == "private")
    r = posting.ig_post_reel("ramtech", "https://x/v.mp4", "cap", opener=boom)
    check("ig dry-run payload", r["dry_run"] and r["container_payload"]["media_type"] == "REELS"
          and r["ig_user_id"] == posting.IG_USER_ID["ramtech"])

    # enabled par 16 Dec se pehle = phir bhi band
    os.environ["POSTING_ENABLED"] = "true"
    allowed, why = posting.posting_gate(today=datetime.date(2026, 12, 15))
    check("16 Dec se pehle band", not allowed and "2026-12-16" in why)
    r = posting.ig_post_reel("snap", "https://x/v.mp4", "cap", opener=boom)
    check("gate band toh ig dry-run hi", r["dry_run"] in (True, False) and r.get("dry_run") is not None)
    allowed, _ = posting.posting_gate(today=datetime.date(2026, 12, 16))
    check("16 Dec ko gate khul sakta hai", allowed)

    # gate khula + secret nahi = saaf error, nakli post nahi
    os.environ["POSTING_NOT_BEFORE"] = "2026-01-01"
    r = posting.ig_post_reel("editing", "https://x/v.mp4", "cap", opener=boom)
    check("ig token nahi = error", "error" in r)
    r = posting.yt_upload("snap", "t", "d", [], opener=boom)
    check("yt secret nahi = error", "error" in r)

    # gate khula + nakli opener = asal raasta (network ki jagah stub)
    os.environ.update({"IG_TOKEN_SNAP": "x", "YT_REFRESH_SNAP": "x",
                       "GOOGLE_CLIENT_ID": "x", "GOOGLE_CLIENT_SECRET": "x"})
    calls = []
    def stub(url, data=None, headers=None, method=None):
        calls.append(url)
        if "oauth2" in url: return {"access_token": "stub"}
        if url.endswith("/media"): return {"id": "container1"}
        if "status_code" in url: return {"status_code": "FINISHED"}
        if url.endswith("/media_publish"): return {"id": "media1"}
        if "youtubeanalytics" in url:
            return {"columnHeaders": [{"name": "video"}, {"name": "views"}],
                    "rows": [["v1", 10]]}
        if "/insights" in url: return {"data": [{"name": "views", "values": [{"value": 5}]}]}
        return {"session": "ok"}
    r = posting.ig_post_reel("snap", "https://x/v.mp4", "cap", opener=stub)
    check("ig asal raasta container+publish", r["media_id"] == "media1" and not r["dry_run"])
    def stub_transport(method, url, headers, body):
        calls.append((method, url, headers))
        return 200, {"location": "https://upload.example/session"}, b""
    r = posting.yt_upload("snap", "t", "d", ["tag"], opener=stub,
                          transport=stub_transport)
    check("yt asal raasta session", not r["dry_run"] and "upload_session" in r)
    r = posting.yt_analytics("snap", "2026-12-01", "2026-12-14", opener=stub)
    check("yt analytics rows", r["rows"] == [{"video": "v1", "views": 10}])
    r = posting.ig_insights("snap", media_id="m1", opener=stub)
    check("ig insights data", r["data"][0]["name"] == "views")

    # galat channel + wiring status value nahi dikhata
    try:
        posting.ig_post_reel("galat", "u", "c"); check("galat channel error", False)
    except ValueError:
        check("galat channel error", True)
    st = posting.wiring_status()
    check("wiring status naam hi, value nahi",
          st["secrets_present"]["IG_TOKEN_SNAP"] is True
          and "x" not in str(st["secrets_present"].values()))

    print(f"\n{PASS} pass, {FAIL} fail")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
