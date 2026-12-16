# Mercury draft — posting.py ig_post_reel gate (15 Dec 2026, 06:45 IST jaanch)

Status: DRAFT apply-ready, asal pipeline mein apply NAHI hua. Kuch post nahi hua, posting taale band.
Mercury kul 31,836 token (pehli koshish length-khaali 13,999 + draft 7,953 + corrected 9,884).
Gap: ig_post_reel/_ig_wait_finished/_ig_publish bina gate ke the — caption/url/poll malformed crash ya infinite poll, opener exception/non-dict crash, container/publish id blank/int pass, server error detail mein token leak, blank token env pass.
Probe (asal posting.py copy par splice, stub opener, network zero): pehla draft 24/28 — status sanitize keyword redact karta tha value nahi (access_token=... leak), timeout wajah mein status_code jaisa-aaya echo, opener=0 falsy par asal _request network fallback, galat channel par ValueError ki jagah error dict. Corrected round ke baad 28/28 PASS: dry happy/bad-url bina network, caption dict/2201, url int/blank, poll 0/bool/NaN, sleep non-callable sab blocked, caption None dry ok, pending blocked, allowed happy media_id, container exception/list/bad-id/error-secret bina leak blocked, wait ERROR status value redact, timeout status_code echo nahi, publish blank/list/secret blocked, blank token blocked, opener=0 network fallback nahi, galat channel ValueError waisa hi.
Apply karte waqt: neeche ke helper + chaar function (_ig_token/_ig_wait_finished/_ig_publish/ig_post_reel) ek saath badlo; ig_post_reel_resumable abhi purana hai — woh agla gap hai.

```python
def _ig_token(channel):
    return os.environ.get(f"IG_TOKEN_{channel.upper()}")


def _ig_sanitize_status(text, token=None):
    import re
    try:
        s = str(text)
    except Exception:
        return ""
    if token:
        s = s.replace(token, "[REDACTED]")
    s = re.sub(
        r"\b(?:token|access_token|secret|password|passwd|apikey|api_key)\b"
        r"\s*(?:=|:)?\s*\S+",
        "[REDACTED]", s, flags=re.IGNORECASE)
    s = re.sub(
        r"\b(?:token|access_token|secret|password|passwd|apikey|api_key)\b",
        "[REDACTED]", s, flags=re.IGNORECASE)
    return s[:200]


def _ig_validate_url(video_url):
    try:
        from media_host import validate_public_url
    except Exception:
        return {"ok": False, "problems": ["URL validator unavailable"]}
    try:
        result = validate_public_url(video_url)
    except Exception:
        return {"ok": False, "problems": ["URL validation failed"]}
    if not isinstance(result, dict):
        return {"ok": False, "problems": ["URL validation returned malformed result"]}
    ok = result.get("ok")
    problems = result.get("problems")
    if type(ok) is not bool:
        return {"ok": False, "problems": ["URL validation ok flag invalid"]}
    if not isinstance(problems, list) or any(not isinstance(p, str) for p in problems):
        return {"ok": False, "problems": ["URL validation problems malformed"]}
    return {"ok": ok, "problems": problems}


def _ig_validate_poll(poll_interval, poll_timeout):
    import math
    if (type(poll_interval) not in (int, float) or isinstance(poll_interval, bool)
            or not math.isfinite(poll_interval) or poll_interval <= 0):
        return "poll_interval must be a positive finite number"
    if (type(poll_timeout) not in (int, float) or isinstance(poll_timeout, bool)
            or not math.isfinite(poll_timeout) or poll_timeout < 0):
        return "poll_timeout must be a non-negative finite number"
    return None


def _ig_wait_finished(container_id, token, call, sleep, poll_interval,
                      poll_timeout):
    if not isinstance(container_id, str) or not container_id.strip():
        return False, "Invalid container_id"
    if not isinstance(token, str) or not token.strip():
        return False, "Invalid token"
    if not callable(call):
        return False, "call must be callable"
    if not callable(sleep):
        return False, "sleep must be callable"
    poll_err = _ig_validate_poll(poll_interval, poll_timeout)
    if poll_err:
        return False, poll_err

    known_codes = {"IN_PROGRESS", "FINISHED", "ERROR", "EXPIRED", "PUBLISHED"}
    waited = 0
    while True:
        q = urllib.parse.urlencode(
            {"fields": "status_code,status", "access_token": token})
        try:
            d = call(f"{GRAPH}/{container_id}?{q}")
        except Exception:
            return False, "IG container status check failed"
        if not isinstance(d, dict):
            return False, "IG container status returned malformed response"
        try:
            code = str(d.get("status_code") or "").upper()
        except Exception:
            code = ""
        if code == "FINISHED":
            return True, "FINISHED"
        if code in ("ERROR", "EXPIRED"):
            status_text = _ig_sanitize_status(d.get("status") or "", token)
            return False, f"IG container {code} — {status_text}"
        if waited >= poll_timeout:
            safe_code = code if code in known_codes else "?"
            return False, (
                f"IG container {poll_timeout}s mein FINISHED nahi hua "
                f"(aakhri status {safe_code}) — video_url zinda rakho, "
                "container 24h mein expire hota hai, phir dobara koshish karo"
            )
        try:
            sleep(poll_interval)
        except Exception:
            return False, "sleep failed during polling"
        waited += poll_interval


def _ig_publish(uid, container_id, token, call):
    if not isinstance(uid, str) or not uid.strip():
        return {"error": "Invalid IG user id"}
    if not isinstance(container_id, str) or not container_id.strip():
        return {"error": "Invalid container id"}
    if not isinstance(token, str) or not token.strip():
        return {"error": "Invalid token"}
    if not callable(call):
        return {"error": "call must be callable"}
    try:
        p = call(f"{GRAPH}/{uid}/media_publish",
                 data={"creation_id": container_id, "access_token": token})
    except Exception:
        return {"error": "IG publish request failed"}
    if not isinstance(p, dict):
        return {"error": "IG publish returned malformed response"}
    media_id = p.get("id")
    if not isinstance(media_id, str) or not media_id.strip():
        return {"error": "IG publish returned invalid media id"}
    return {"media_id": media_id}


def ig_post_reel(channel, video_url, caption, opener=None, today=None, state=None,
                 sleep=time.sleep, poll_interval=10, poll_timeout=600):
    _check_channel(channel)

    # Input validation (before pending block / network)
    if opener is not None and not callable(opener):
        return {"error": "opener must be callable"}
    if caption is None:
        caption = ""
    if not isinstance(caption, str):
        return {"error": "caption must be a string"}
    if len(caption) > 2200:
        return {"error": "caption exceeds 2200 characters"}
    if not isinstance(video_url, str) or not video_url.strip():
        return {"error": "video_url must be a non-empty string"}
    poll_err = _ig_validate_poll(poll_interval, poll_timeout)
    if poll_err:
        return {"error": poll_err}
    if not callable(sleep):
        return {"error": "sleep must be callable"}

    uid = IG_USER_ID.get(channel)
    if not isinstance(uid, str) or not uid.strip():
        return {"error": "IG user id missing for channel"}

    _pb = _pending_block(channel, "instagram")
    if _pb:
        _pb.update(ig_user_id=uid, container_payload={
            "media_type": "REELS", "video_url": video_url,
            "caption": caption, "share_to_feed": "true"})
        return _pb

    container = {"media_type": "REELS", "video_url": video_url,
                 "caption": caption, "share_to_feed": "true"}

    url_check = _ig_validate_url(video_url)
    allowed, why = posting_gate(today=today, state=state)
    if not allowed:
        return {"dry_run": True, "platform": "instagram",
                "channel": channel, "ig_user_id": uid,
                "container_payload": container,
                "publish_payload": {"creation_id": "<container_id>"},
                "url_ok": url_check["ok"],
                "url_problems": url_check["problems"],
                "plan": "container -> status_code FINISHED intezaar "
                        "-> media_publish (URL tab tak zinda)",
                "note": why}

    if not url_check["ok"]:
        return {"error": "video_url Meta ke kaam ka nahi: "
                         + "; ".join(url_check["problems"])}

    token = _ig_token(channel)
    if not token or not token.strip():
        return {"error": f"IG_TOKEN_{channel.upper()} nahi — GitHub Secrets jaancho"}

    call = opener if opener is not None else _request
    try:
        c = call(f"{GRAPH}/{uid}/media", data={**container, "access_token": token})
    except Exception:
        return {"error": "IG container creation request failed"}
    if not isinstance(c, dict):
        return {"error": "IG container creation returned malformed response"}
    container_id = c.get("id")
    if not isinstance(container_id, str) or not container_id.strip():
        return {"error": "IG container creation returned invalid id"}

    ok, wajah = _ig_wait_finished(container_id, token, call, sleep,
                                  poll_interval, poll_timeout)
    if not ok:
        return {"error": wajah, "container_id": container_id}

    pub = _ig_publish(uid, container_id, token, call)
    if "error" in pub:
        return pub
    return {"dry_run": False, "platform": "instagram", "channel": channel,
            "container_id": container_id, "media_id": pub["media_id"]}
```
