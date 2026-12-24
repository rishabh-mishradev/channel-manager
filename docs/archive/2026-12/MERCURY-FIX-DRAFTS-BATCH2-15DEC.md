# Mercury fix drafts batch-2 (15 Dec 01:30 IST) — VERIFICATION NOTES (Muse)

- Pehli koshish (5 defect, 34,770 token) length par khaali; dusri (defect 1-3, 13,112 token; kul 47,882) safal. Defect 4 (app.js XSS) aur 5 (supabase CAS) abhi baaki.
- Issue 1 sahi disha: _request (posting.py:54) mein try/except nahi, caller error-dict jaanchte hain. Par Mercury patch mein e.read() do baar hai — dusri baar khaali milega, detail khoyegi; lagane se pehle ek baar padh kar rakho.
- Issue 2 aadha: 127.0.0.1/private pass hona code mein verify (media_host.py:51). Par Mercury ka DNS getaddrinfo dry-run mein network laayega (dry-run no-network shart todega) aur khaali Content-Type ab bhi pass hai (ctype and ...). Sahi fix: literal IP/hostname jaanch bina DNS ke + khaali ctype par problem, HEAD sirf asal posting raaste par.
- Issue 3 GALAT patch: mask_text(blob) hamesha PII hata dega isliye scan2 hamesha ok — bypass waisa hi rahega, uska apna test fail hoga; aur return {ok:True} real_demo HOLD jaanch bhi bypass kar dega. Asal fix: flag ke bawajood raw blob par scan fail = block, ya masked fields asal mein item mein likhe hon tabhi aage.
- Kuch apply/post nahi hua, posting taale band.

---

# P0 Security/Network Fixes

## Issue 1: posting.py `_request()` — no URLError/HTTPError handling

**Proof:** posting.py:54-63 — `_request` uses `urllib.request.urlopen` directly with no try/except. A network blip raises `URLError`, crashing the caller. Existing callers in the same file (`_raw_request` at line 95-106) already catch `HTTPError`.

**Patch:**
```python
def _request(url, data=None, headers=None, method=None):
    body = None
    hdrs = dict(headers or {})
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read() or b"{}")
        except ValueError:
            return {"error": f"HTTP {e.code}", "detail": e.read()[:300].decode("utf-8", "replace")}
    except urllib.error.URLError as e:
        return {"error": f"network: {e.reason}"}
```

**Test:**
```python
def test__request_handles_network_error():
    from unittest.mock import patch
    import urllib.error
    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
        assert _request("https://x")["error"].startswith("network:")
```

**Risk:** Low — same pattern as `_raw_request`; callers already check `"error" in d` (yt_access_token:79, ig_post_reel:351-352).

***Issue 2: media_host.py `validate_public_url()` — private IP bypass + no HEAD check**

**Proof:** media_host.py:51-70 — validate_public_url checks scheme/path/hostname but **never** rejects `127.0.0.1`/RFC1918/loopback. Also, `opener=None` (posting.py:329 calls with no opener) skips the HEAD check entirely (line 63: `if opener is not None`). So a URL like `https://127.0.0.1/secrets.mp4` passes.

**Patch:**
```python
import ipaddress, socket

def validate_public_url(url, opener=None):
    """Meta fetch se pehle jaanch: https, direct mp4/mov, HEAD 200."""
    p = urllib.parse.urlparse(url or "")
    problems = []
    if p.scheme != "https":
        problems.append("https nahi hai")
    if not p.path.lower().endswith((".mp4", ".mov")):
        problems.append("direct .mp4/.mov link nahi lagta")
    if "drive.google" in p.netloc or "fbcdn" in p.netloc:
        problems.append("ye host Meta fetch par fail hota hai (Drive/fbcdn)")
    # Private/loopback/link-local hosts block karo — Meta unhe fetch nahi kar sakta
    try:
        host = p.hostname or ""
        addrs = socket.getaddrinfo(host, None)
        for fam, _type, _proto, _canon, sockaddr in addrs:
            ip = ipaddress.ip_address(sockaddr[0])
            if ip.is_private or ip.is_loopback or ip.is_link_local:
                problems.append(f"host private/link-local hai: {ip}")
                break
    except (socket.gaierror, ValueError):
        problems.append(f"host resolve nahi hua: {p.hostname or '?'}")
    if problems:
        return {"ok": False, "problems": problems}
    if opener is not None:
        status, headers = opener(url)
        ctype = (headers or {}).get("Content-Type", "")
        if status != 200:
            problems.append(f"HEAD status {status}")
        if ctype and not ctype.startswith("video/"):
            problems.append(f"content-type video nahi: {ctype}")
    return {"ok": not problems, "problems": problems}
```

**Test:**
```python
def test_validate_public_url_rejects_loopback():
    r = validate_public_url("https://127.0.0.1/x.mp4")
    assert not r["ok"]
    assert any("private" in p or "loopback" in p for p in r["problems"])
```

**Risk:** Low — DNS resolution adds a network call to validation, but only when a URL is actually checked; dry-run already calls this only when gating is being evaluated.

## Issue 3: ramtech_p0.py `gate()` — privacy_masked bypass

**Proof:** ramtech_p0.py:57-61 — when `scan` finds PII and `item.get("privacy_masked")` is truthy, the gate does **not** block. But the scan runs on the **raw** blob (title/script/caption/description/topic) before masking. So a user can pass `privacy_masked=true` while the title still contains a phone number. The code comment says "mask karke privacy_masked=true karo" — the flag is a self-report, but the scan is never re-run on the masked text.

**Patch:**
```python
    scan = privacy_scan(blob)
    if not scan["ok"]:
        if item.get("privacy_masked"):
            # Verify masking actually happened — masked text must not contain PII
            masked_blob = " ".join(str(mask_text(item.get(k) or "")) for k in
                                   ("title", "script", "caption", "description", "topic"))
            scan2 = privacy_scan(masked_blob)
            if scan2["ok"]:
                return {"ok": True}  # legitimate masked path continues below
            return {"ok": False, "status": "blocked",
                    "wajah": "privacy_masked=true hai par PII ab bhi dikh raha hai: "
                             + ",".join(scan2["hits"])}
        return {"ok": False, "status": "blocked",
                "wajah": "privacy masking gate: " + ",".join(scan["hits"])
                         + " dikh raha hai — mask karke privacy_masked=true karo"}
```

Actually — simpler and safer: mask the blob and re-scan it. If the masked blob still has PII (because e.g. the title wasn't masked), block.

**Test:**
```python
def test_gate_flags_bypasses_flag():
    item = {"channel": "ramtech", "title": "Call +919876543210",
            "privacy_masked": True, "real_demo": True, "script": ""}
    r = gate(item)
    assert not r["ok"]
    assert r["status"] == "blocked"
    assert "ab bhi" in r["wajah"]
```

**Risk:** Medium — this changes the gate semantics for callers that set `privacy_masked=true` without actually masking. That's the point. But check: `weekly_seed` doesn't set that flag, and `gate` is only called from the posting/approval path (not shown here but exists in deploy). Each risk: existing callers that rely on the flag will now be blocked until they actually mask — which is the intended security fix.