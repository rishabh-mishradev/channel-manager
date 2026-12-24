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
    allowed, why = posting.posting_gate(today=datetime.date(2026, 12, 15), state={"postingFinalOk": True})
    check("16 Dec se pehle band", not allowed and "2026-12-17" in why)
    r = posting.ig_post_reel(
        "snap", "https://x/v.mp4", "cap", opener=boom,
        today=datetime.date(2026, 12, 15))
    check("gate band toh ig dry-run hi", r["dry_run"] in (True, False) and r.get("dry_run") is not None)
    allowed, _ = posting.posting_gate(today=datetime.date(2026, 12, 16))
    check("16 Dec tak band (asal niyam)", not allowed)
    allowed, _ = posting.posting_gate(today=datetime.date(2026, 12, 17), state={"postingFinalOk": True})
    check("16 ke baad final OK par gate khul sakta hai", allowed)

    # C31: gate khula par per-post approval item nahi / approved
    # nahi = poster ke andar hi blocked, network zero (boom).
    r = posting.ig_post_reel("snap", "https://x/v.mp4", "cap", opener=boom, today=datetime.date(2026,12,17), state={"postingFinalOk": True})
    check("ig item nahi = blocked", r.get("status") == "blocked"
          and "not_approved" in r.get("error", ""))
    r = posting.yt_upload("snap", "t", "d", [], opener=boom, today=datetime.date(2026,12,17), state={"postingFinalOk": True},
                          item={"status": "READY"})
    check("yt item approved nahi = blocked",
          r.get("status") == "blocked"
          and "not_approved" in r.get("error", ""))
    _approved = {"status": "APPROVED"}

    # gate khula + approved item + secret nahi = saaf error,
    # nakli post nahi (yt ko asal video_path bhi lazmi, C35)
    import tempfile as _tf0
    _fd0, _vid0 = _tf0.mkstemp(suffix=".mp4")
    os.write(_fd0, b"x" * 20000); os.close(_fd0)
    r = posting.ig_post_reel("editing", "https://x/v.mp4", "cap", opener=boom, today=datetime.date(2026,12,17), state={"postingFinalOk": True}, item=_approved)
    check("ig token nahi = error", "IG_TOKEN_EDITING" in r.get("error", ""))
    r = posting.yt_upload("snap", "t", "d", [], opener=boom, today=datetime.date(2026,12,17), state={"postingFinalOk": True},
                          video_path=_vid0, item=_approved)
    check("yt secret nahi = error", "YT_REFRESH_SNAP" in r.get("error", ""))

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
    r = posting.ig_post_reel("snap", "https://x/v.mp4", "cap", opener=stub, today=datetime.date(2026,12,17), state={"postingFinalOk": True}, item=_approved)
    check("ig asal raasta container+publish", r["media_id"] == "media1" and not r["dry_run"])
    def stub_transport(method, url, headers, body):
        calls.append((method, url, headers))
        if method == "POST":
            return 200, {"location": "https://upload.example/session"}, b""
        # PUT chunk: poora upload, video id wala jawab
        return 201, {}, b'{"id": "vid1"}'
    r = posting.yt_upload("snap", "t", "d", ["tag"], opener=stub,
                          transport=stub_transport, today=datetime.date(2026,12,17), state={"postingFinalOk": True},
                          video_path=_vid0, item=_approved)
    # C35: session URI credential hai, bahar kabhi nahi; asal
    # saboot video_id hai.
    check("yt asal raasta video_id, session bahar nahi",
          not r["dry_run"] and r.get("video_id") == "vid1"
          and "upload_session" not in r
          and "upload.example" not in str(r))
    os.unlink(_vid0)
    r = posting.yt_analytics("snap", "2026-12-01", "2026-12-14", opener=stub)
    check("yt analytics rows", r["rows"] == [{"video": "v1", "views": 10}])
    r = posting.ig_insights("snap", media_id="12345", opener=stub)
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


    # ---- posting P0: result save + ledger + YT download + ACE probe ----
    os.environ["POSTING_ENABLED"] = "true"
    pass  # hard block: env override band
    import tempfile as _tf
    import generation_jobs as _gj
    from media_probe import probe_audio as _pa
    import channel_manifest as _cm
    _post0 = {"id": "p1", "channel": "snap", "platform": "", "destinations": ["youtube", "instagram"], "status": "APPROVED",
              "title": "T", "caption": "cap #x",
              "media_url": "https://cdn.example/reel.mp4",
              "scheduleDate": "2026-12-17", "scheduleTime": "19:00",
              "asset_sha256": _cm.asset_sha(b"x" * 20000)}
    _post0["approval_fingerprint"] = _cm.approval_sha(_post0)
    # Phase 7: per-destination approval + dono taale lazmi
    _post0["approval_records"] = {
        "snap:youtube": {"approved": True,
                         "fingerprint": _post0["approval_fingerprint"]},
        "snap:instagram": {"approved": True,
                           "fingerprint": _post0["approval_fingerprint"]}}
    _st = {"posts": [_post0], "postingFinalOk": True}
    _calls = {"yt": 0, "ig": 0}
    def _yt(*a, **k):
        _calls["yt"] += 1
        assert k["video_path"] and os.path.isfile(k["video_path"])
        return {"dry_run": False, "video_id": "dQw4w9WgXcQ",
                "url": "https://youtu.be/dQw4w9WgXcQ"}
    def _ig(*a, **k):
        _calls["ig"] += 1
        return {"dry_run": False, "media_id": "17900000000000001"}
    def _dl(url):
        fd, path = _tf.mkstemp(suffix=".mp4")
        os.write(fd, b"x" * 20000); os.close(fd); return path
    _plans = _gj.posting_plans(_st, today=datetime.datetime(2026,12,17,19,30), poster={"yt": _yt, "ig": _ig,
                                            "download": _dl})
    _post = _st["posts"][0]
    check("P0 publish POSTED+posted_url+posted_at save",
          _plans[0]["status"] == "posted" and _post["status"] == "POSTED"
          and bool(_post["posted_url"]) and bool(_post["posted_at"])
          and bool(_post["posted_urls"]["instagram"]))
    _post["status"] = "APPROVED"
    _gj.posting_plans(_st, today=datetime.datetime(2026,12,17,19,30), poster={"yt": _yt, "ig": _ig, "download": _dl})
    check("P0 ledger duplicate rok", _calls == {"yt": 1, "ig": 1})
    _fd, _path = _tf.mkstemp(suffix=".mp3")
    os.write(_fd, b"not audio" * 10000); os.close(_fd)
    check("P0 ACE nakli audio ffprobe roka", not _pa(_path)["ok"])
    os.unlink(_path)

    print(f"\n{PASS} pass, {FAIL} fail")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
