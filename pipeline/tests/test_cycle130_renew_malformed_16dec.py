"""Cycle130: renew_signed_urls malformed bucket/path/now/within_hours.

media_bucket=["b"], media_path=["a.mp4"] str() se launder hokar signer
ko "['b']"/"['a.mp4']" jata tha, renewed=1 aur galat path ka signed
URL asal media_url par likh jata tha. within_hours="48"/None TypeError
crash, now="2026-12-16" AttributeError crash, within_hours=True chup
1 ghanta, bada negative expired URL ka renew band kar deta tha.
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from supabase_sync import renew_signed_urls  # noqa: E402

PASS = []
CALLS = []


def check(name, cond):
    PASS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def signer(bucket, path):
    CALLS.append((bucket, path))
    return {"url": "https://example.com/new?token=1"}


def state(bucket="b", path="a.mp4", expires="2020-01-01T00:00:00+00:00"):
    return {"posts": [{"id": "p1", "media_bucket": bucket,
                       "media_path": path,
                       "media_url": "https://old.example/x?token=0",
                       "media_expires_at": expires}]}


# 1-3. list bucket/path: signer nahi, item untouched, skipped ginna
CALLS.clear()
st = state(bucket=["b"], path=["a.mp4"])
r = renew_signed_urls(st, signer)
check("list bucket/path no renew", r["renewed"] == 0 and not CALLS)
check("list bucket/path skipped counted", r["skipped_no_path"] == 1)
check("list bucket/path url untouched",
      st["posts"][0]["media_url"] == "https://old.example/x?token=0")

# 4. dict/int bucket bhi launder nahi
CALLS.clear()
r = renew_signed_urls(state(bucket={"b": 1}, path=123), signer)
check("dict/int bucket/path no renew", r["renewed"] == 0 and not CALLS)

# 5-6. malformed within_hours crash nahi, default 48 se expired renew
for bad in ("48", None, True, float("nan"), float("inf")):
    CALLS.clear()
    r = renew_signed_urls(state(), signer, within_hours=bad)
    check("within_hours %r no crash, renews expired" % (bad,),
          r["renewed"] == 1)

# 7. bada negative expired renew band nahi karta (clamp 0)
r = renew_signed_urls(state(), signer, within_hours=-99999)
check("negative within_hours still renews expired", r["renewed"] == 1)

# 8. malformed now crash nahi
r = renew_signed_urls(state(), signer, now="2026-12-16")
check("string now no crash, renews expired", r["renewed"] == 1)

# 9. normal string bucket/path pehle jaisa renew + player field
CALLS.clear()
st = state()
st["posts"][0]["video_url"] = "https://old.example/x?token=0"
r = renew_signed_urls(st, signer)
check("normal renew", r["renewed"] == 1
      and CALLS == [("b", "a.mp4")]
      and st["posts"][0]["media_url"].startswith("https://example.com/")
      and st["posts"][0]["video_url"] == st["posts"][0]["media_url"])

# 10. door ki expiry par renew nahi (barkarar)
CALLS.clear()
r = renew_signed_urls(state(expires="2999-01-01T00:00:00+00:00"), signer)
check("far expiry untouched", r["renewed"] == 0 and not CALLS)

# 11. aware non-UTC now UTC mein badal kar sahi tulna
ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
now_ist = datetime.datetime(2026, 12, 16, 10, 30, tzinfo=ist)
r = renew_signed_urls(state(expires="2026-12-16T06:00:00+00:00"),
                      signer, now=now_ist, within_hours=48)
check("aware IST now renews near expiry", r["renewed"] == 1)

print("%d/%d PASS" % (sum(PASS), len(PASS)))
sys.exit(0 if all(PASS) else 1)
