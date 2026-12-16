"""Cycle67 apply (16 Dec 2026): failed ledger entry ke baad retry par
nayi attempting entry append hoti thi jo final loop/_save (pehli entry
dekhte hain) se kabhi resolve nahi hoti thi — stale attempting
publish_ledger_view rank se genuine fail ke baad retry hamesha ke liye
"duplicate attempting" par atka deta tha (reproduce kiya gaya). Fix:
attempting creation purani failed/blocked entry reuse karta hai, aur
_already_posted saari matching entries scan karta hai (posted >
attempting) taaki purani duplicate entries ke peeche chhupa
posted/attempting duplicate post na khole. Asal post kuch nahi.
Chalao: python3 pipeline/tests/test_cycle67_ledger_retry_16dec.py"""
import datetime
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import channel_manifest as cm
import generation_jobs as gj

fails = []


def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name
          + (f" {extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


def plan_state(ledger=None):
    post = {"id": "p1", "channel": "snap", "platform": "",
            "destinations": ["instagram"],
            "status": "APPROVED", "scheduleDate": "2026-12-17",
            "scheduleTime": "19:00", "title": "Photo kahani",
            "caption": "cap #tag", "generation_kind": "photo_post",
            "media_url": "https://example.com/p.jpg",
            "asset_sha256": cm.asset_sha(b"photo-bytes")}
    post["approval_fingerprint"] = cm.approval_sha(post)
    post["approval_records"] = {
        "snap:instagram": {"approved": True,
                           "fingerprint": post["approval_fingerprint"]}}
    st = {"posts": [post], "postingFinalOk": True}
    if ledger is not None:
        st["postingLedger"] = ledger
    return st


img = os.path.join(tempfile.gettempdir(), "cycle67_photo.jpg")
with open(img, "wb") as fh:
    fh.write(b"photo-bytes")

os.environ.update(POSTING_ENABLED="true", POSTING_NOT_BEFORE="2026-12-17")
TODAY = datetime.datetime(2026, 12, 17, 19, 30)


def run(st, poster):
    return gj.posting_plans(st, local_files={"p1": img}, today=TODAY,
                            poster=poster, persist=lambda s: None)


def boom(*a, **k):
    raise RuntimeError("poster down")


# retry-fail -> ledger ek hi entry, failed resolve, stale attempting nahi
st = plan_state(ledger=[{"post_id": "p1", "platform": "instagram",
                         "status": "failed", "error": "purani fail"}])
plans = run(st, {"ig_photo": boom})
chk("retry-fail status attempted", plans[0]["status"] == "attempted", plans)
chk("retry-fail ledger ek entry", len(st["postingLedger"]) == 1,
    st["postingLedger"])
chk("retry-fail ledger failed resolve",
    st["postingLedger"][0]["status"] == "failed", st["postingLedger"])

# retry-fail ke baad retry-success: poster chale, posted, ek entry
calls = []
def ok(*a, **k):
    calls.append("ig")
    return {"dry_run": False, "media_id": "12345678901"}
plans = run(st, {"ig_photo": ok})
chk("retry-success status posted", plans[0]["status"] == "posted", plans)
chk("retry-success poster chala", calls == ["ig"], calls)
chk("retry-success ledger ek posted entry",
    len(st["postingLedger"]) == 1
    and st["postingLedger"][0]["status"] == "posted",
    st["postingLedger"])

# retry-fail -> retry-fail: dono baar poster chale, stale attempting nahi
st = plan_state(ledger=[{"post_id": "p1", "platform": "instagram",
                         "status": "failed", "error": "purani fail"}])
run(st, {"ig_photo": boom})
plans = run(st, {"ig_photo": boom})
chk("dusri retry bhi attempted", plans[0]["status"] == "attempted", plans)
chk("dusri retry ledger ek failed entry",
    len(st["postingLedger"]) == 1
    and st["postingLedger"][0]["status"] == "failed",
    st["postingLedger"])

# purani duplicate entries [failed, stale attempting]: duplicate-rok
# barkarar, poster zero (crash wala attempting kabhi retry nahi)
calls = []
st = plan_state(ledger=[
    {"post_id": "p1", "platform": "instagram", "status": "failed"},
    {"post_id": "p1", "platform": "instagram", "status": "attempting"}])
plans = run(st, {"ig_photo": lambda *a, **k: calls.append("ig") or {}})
chk("stale attempting poster zero", calls == [], calls)
chk("stale attempting already-attempting",
    str(plans[0]["instagram"].get("status", "")).startswith(
        "already-attempting"), plans)

# purani duplicate entries [failed, posted]: posted duplicate-rok
calls = []
st = plan_state(ledger=[
    {"post_id": "p1", "platform": "instagram", "status": "failed"},
    {"post_id": "p1", "platform": "instagram", "status": "posted",
     "posted_url": "https://www.instagram.com/reel/12345678901/"}])
plans = run(st, {"ig_photo": lambda *a, **k: calls.append("ig") or {}})
chk("chhupa posted poster zero", calls == [], calls)
chk("chhupa posted already-posted",
    plans[0]["instagram"].get("status") == "already-posted", plans)

print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
