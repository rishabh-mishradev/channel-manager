## 1. Corrected source (replacement for `comment_dm_engine.py` chunk)

```python
# top import line:
import hashlib, os, re, socket, urllib.error, urllib.parse, urllib.request, json


def _is_outcome_unknown(e):
    """Used only after an actual send attempt has started."""
    if isinstance(e, (TimeoutError, socket.timeout)):
        return True
    if isinstance(e, urllib.error.HTTPError):
        return e.code >= 500
    if isinstance(e, urllib.error.URLError):
        return True
    code = getattr(e, "code", None)
    if isinstance(code, int) and code >= 500:
        return True
    return False


def send_reply(reply, state=None, opener=None, today=None, persist=None):
    """Approval + ledger dedupe + posting taale.

    Phase pre_send: token/validation failures are definite failed/retryable.
    Phase sending: network/HTTP/timeout/URLError classification applies.
    """
    import datetime, posting
    state = state if isinstance(state, dict) else {}
    dedup = reply.get("dedup_key") or hashlib.sha256(
        f"{reply.get('channel')}:{reply.get('comment_id') or reply.get('id')}".encode()
    ).hexdigest()[:16]
    reply["dedup_key"] = dedup

    if reply.get("status") != "APPROVED" and not reply.get("approved_at"):
        return {"status": "blocked", "error": "approval nahi — Rishabh ki haan pehle"}
    if reply.get("action") == "flag_hide" or not reply.get("draft"):
        return {"status": "blocked", "error": "flag/draft-khaali par bhejna nahi"}

    led = _reply_ledger(state)
    prev = next((x for x in led if x.get("dedup_key") == dedup), None)
    if prev and prev.get("status") in ("sent", "attempting", "outcome_unknown"):
        return {"status": "already-" + prev["status"], "dedup_key": dedup,
                "note": "duplicate rok — ledger mein pehle se hai"}

    _pb = posting._pending_block(
        reply.get("channel"),
        "youtube" if reply.get("platform") == "youtube" else "instagram")
    if _pb:
        return {"status": "blocked", "error": _pb["error"], "dedup_key": dedup}
    allowed, why = posting.posting_gate(today=today, state=state)
    if not allowed:
        return {"status": "dry-run", "dry_run": True, "dedup_key": dedup, "note": why}

    entry = prev or {"dedup_key": dedup,
                     "comment_id": reply.get("comment_id") or reply.get("id"),
                     "channel": reply.get("channel"),
                     "platform": reply.get("platform", "instagram")}
    if prev is None:
        led.append(entry)
    entry.update(status="attempting",
                 attempted_at=datetime.datetime.now(datetime.timezone.utc).isoformat())

    # Persist attempting BEFORE network. If this fails, do not send.
    if persist is not None:
        try:
            persist(state)
        except Exception as pe:
            entry.update(status="failed", error=f"persist-attempting fail: {pe}"[:300])
            reply["reply_error"] = entry["error"]
            return {"status": "failed", "error": entry["error"],
                    "dedup_key": dedup}

    phase = "pre_send"
    call = opener or posting._request
    try:
        if reply.get("platform") == "youtube":
            tok = posting.yt_access_token(reply["channel"], opener=opener)
            if "error" in tok:
                raise RuntimeError(tok["error"])
            phase = "sending"
            import urllib.request as _u
            req = _u.Request(
                "https://www.googleapis.com/youtube/v3/comments?part=snippet",
                data=json.dumps({"snippet": {
                    "parentId": entry["comment_id"],
                    "textOriginal": reply["draft"]}}).encode(),
                headers={"Authorization": f"Bearer {tok['access_token']}",
                         "Content-Type": "application/json"},
                method="POST")
            with _u.urlopen(req, timeout=60) as r:
                d = json.loads(r.read() or b"{}")
            rid = d.get("id", "")
        else:
            token = os.environ.get(f"IG_TOKEN_{str(reply.get('channel','')).upper()}")
            if not token:
                raise RuntimeError("IG token nahi — GitHub Secrets jaancho")
            if reply.get("action") == "private_reply":
                uid = posting.IG_USER_ID[reply["channel"]]
                phase = "sending"
                d = call(f"{posting.GRAPH}/{uid}/messages", data={
                    "recipient": json.dumps({"comment_id": entry["comment_id"]}),
                    "message": json.dumps({"text": reply["draft"]}),
                    "access_token": token})
            else:
                phase = "sending"
                d = call(f"{posting.GRAPH}/{entry['comment_id']}/replies",
                         data={"message": reply["draft"], "access_token": token})
            if isinstance(d, dict) and d.get("error"):
                raise RuntimeError(str(d["error"])[:300])
            rid = (d or {}).get("id", "")
    except Exception as e:
        status = "outcome_unknown" if phase == "sending" and _is_outcome_unknown(e) else "failed"
        entry.update(status=status, error=str(e)[:300])
        reply["reply_error"] = str(e)[:300]
        if persist is not None:
            try:
                persist(state)
            except Exception as pe:
                entry.setdefault("persist_error", str(pe)[:200])
        return {"status": status, "error": str(e)[:300], "dedup_key": dedup}

    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    entry.update(status="sent", sent_at=now, reply_id=str(rid))
    reply.update(status="SENT", sent_at=now, reply_id=str(rid))
    if persist is not None:
        try:
            persist(state)
        except Exception as pe:
            entry["persist_error"] = str(pe)[:200]
    return {"status": "sent", "sent_at": now, "reply_id": str(rid),
            "dedup_key": dedup}


def process_approved_replies(state, opener=None, today=None, persist=None):
    out = []
    for r in state.get("replies") or []:
        if isinstance(r, dict) and (r.get("status") == "APPROVED" or r.get("approved_at")) \
                and r.get("status") != "SENT":
            out.append({"id": r.get("id"), **send_reply(
                r, state=state, opener=opener, today=today, persist=persist)})
    return out
```

Nightly wiring (keep previous patch):

```diff
 # pipeline/nightly_run.py
-        summary["reply_sends"] = process_approved_replies(state)
+        summary["reply_sends"] = process_approved_replies(state, persist=client.upsert)
```

---

## 2. Complete test file: `pipeline/tests/test_mercury_defect12.py`

```python
import os, sys
import datetime as _dt

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

os.environ.setdefault("IG_TOKEN_SNAP", "fake-snap")
os.environ.setdefault("IG_TOKEN_RAMTECH", "fake-ramtech")
os.environ.setdefault("IG_TOKEN_EDITING", "fake-editing")
os.environ.setdefault("YT_REFRESH_SNAP", "r")
os.environ.setdefault("YT_REFRESH_RAMTECH", "r")
os.environ.setdefault("YT_REFRESH_EDITING", "r")
os.environ.setdefault("GOOGLE_CLIENT_ID", "i")
os.environ.setdefault("GOOGLE_CLIENT_SECRET", "s")

import urllib.error
import comment_dm_engine as dm
import posting as P

_ORIG_PENDING = P._pending_block
_ORIG_GATE = P.posting_gate
_ORIG_YT = P.yt_access_token

P._pending_block = lambda *a, **kw: None
P.posting_gate = lambda *a, **kw: (True, None)


def _make_reply(**overrides):
    r = {
        "id": "r1", "comment_id": "c1", "channel": "ramtech",
        "platform": "instagram", "action": "public_reply",
        "draft": "Hello!", "status": "APPROVED",
        "approved_at": "2026-01-01T00:00:00Z", "dedup_key": "dup1",
    }
    r.update(overrides)
    return r


def send(reply, state, opener=None, persist=None):
    return dm.send_reply(reply, state=state, opener=opener, persist=persist,
                         today=_dt.date(2026, 12, 17))


def test_urlerror_unknown_and_blocked():
    reply = _make_reply()
    state = {"replies": [reply], "replyLedger": []}
    calls = []

    def boom(*a, **k):
        calls.append(1)
        raise urllib.error.URLError("connection dropped")

    res = send(reply, state, boom)
    assert res["status"] == "outcome_unknown", res
    assert state["replyLedger"][0]["status"] == "outcome_unknown"
    assert len(calls) == 1

    res2 = send(reply, state, boom)
    assert res2["status"] == "already-outcome_unknown", res2
    assert len(calls) == 1


def test_http_400_failed_retryable():
    reply = _make_reply()
    state = {"replies": [reply], "replyLedger": []}
    calls = []

    def bad_request(*a, **k):
        calls.append(1)
        raise urllib.error.HTTPError("http://x", 400, "Bad Request", {}, None)

    res = send(reply, state, bad_request)
    assert res["status"] == "failed", res
    assert state["replyLedger"][0]["status"] == "failed"

    res2 = send(reply, state, bad_request)
    assert res2["status"] == "failed", res2
    assert len(calls) == 2


def test_http_503_unknown_and_blocked():
    reply = _make_reply()
    state = {"replies": [reply], "replyLedger": []}
    calls = []

    def unavailable(*a, **k):
        calls.append(1)
        raise urllib.error.HTTPError("http://x", 503, "Service Unavailable", {}, None)

    res = send(reply, state, unavailable)
    assert res["status"] == "outcome_unknown", res
    assert len(calls) == 1

    res2 = send(reply, state, unavailable)
    assert res2["status"] == "already-outcome_unknown", res2
    assert len(calls) == 1


def test_missing_ig_token_failed():
    reply = _make_reply()
    state = {"replies": [reply], "replyLedger": []}
    old = os.environ.get("IG_TOKEN_RAMTECH")
    os.environ.pop("IG_TOKEN_RAMTECH", None)
    calls = []

    def opener(*a, **k):
        calls.append(1)
        return {"id": "x"}

    try:
        res = send(reply, state, opener)
    finally:
        if old is not None:
            os.environ["IG_TOKEN_RAMTECH"] = old

    assert res["status"] == "failed", res
    assert res["status"] != "outcome_unknown"
    assert calls == []


def test_yt_token_error_failed():
    reply = _make_reply(platform="youtube", dedup_key="yt1")
    state = {"replies": [reply], "replyLedger": []}
    calls = []
    orig = P.yt_access_token
    P.yt_access_token = lambda *a, **k: {"error": "refresh_failed"}
    try:
        def opener(*a, **k):
            calls.append(1)
            return {"id": "x"}
        res = send(reply, state, opener)
    finally:
        P.yt_access_token = orig

    assert res["status"] == "failed", res
    assert res["status"] != "outcome_unknown"
    assert calls == []


def test_yt_token_raise_urlerror_still_failed():
    reply = _make_reply(platform="youtube", dedup_key="yt2")
    state = {"replies": [reply], "replyLedger": []}
    calls = []
    orig = P.yt_access_token

    def raise_refresh(*a, **k):
        raise urllib.error.URLError("oauth down")

    P.yt_access_token = raise_refresh
    try:
        def opener(*a, **k):
            calls.append(1)
            return {"id": "x"}
        res = send(reply, state, opener)
    finally:
        P.yt_access_token = orig

    assert res["status"] == "failed", res
    assert res["status"] != "outcome_unknown"
    assert calls == []


def test_persist_order_and_sent():
    reply = _make_reply()
    state = {"replies": [reply], "replyLedger": []}
    events = []

    def persist(s):
        events.append("persist:" + s["replyLedger"][0]["status"])

    def opener(*a, **k):
        events.append("opener")
        return {"id": "rep1"}

    res = send(reply, state, opener, persist)
    assert res["status"] == "sent", res
    assert events == ["persist:attempting", "opener", "persist:sent"], events
    assert state["replyLedger"][0]["status"] == "sent"


def test_persist_failure_no_network():
    reply = _make_reply()
    state = {"replies": [reply], "replyLedger": []}
    calls = []

    def bad_persist(s):
        raise RuntimeError("db down")

    def opener(*a, **k):
        calls.append(1)
        return {"id": "x"}

    res = send(reply, state, opener, bad_persist)
    assert res["status"] == "failed", res
    assert "persist-attempting fail" in res["error"]
    assert calls == []


def test_process_approved_replies_persist():
    reply = _make_reply()
    state = {"replies": [reply], "replyLedger": []}
    persists = []

    def persist(s):
        persists.append(s)

    def opener(*a, **k):
        return {"id": "proc1"}

    out = dm.process_approved_replies(state, opener=opener,
                                      today=_dt.date(2026, 12, 17),
                                      persist=persist)
    assert out[0]["status"] == "sent", out
    assert len(persists) >= 2


test_urlerror_unknown_and_blocked()
test_http_400_failed_retryable()
test_http_503_unknown_and_blocked()
test_missing_ig_token_failed()
test_yt_token_error_failed()
test_yt_token_raise_urlerror_still_failed()
test_persist_order_and_sent()
test_persist_failure_no_network()
test_process_approved_replies_persist()

P._pending_block = _ORIG_PENDING
P.posting_gate = _ORIG_GATE
P.yt_access_token = _ORIG_YT

print("mercury-defect12-tests PASS")
```

---

## 3. Assumptions

- `persist` is a synchronous callback taking the `state` dict; nightly passes the real bound `client.upsert`.
- `posting` is a sibling module on the repo path; tests patch its attributes directly, without weakening production gate logic.
- No YT/IG endpoints or API payload shapes were changed; no new dependencies are introduced.