# Mercury Cycle58 — ig_post_photo + dispatcher (16 Dec 2026 ~04:20 IST)

> Muse-verify: pehli call reasoning mein khaali gayi (finish=length, 11,491 token, output 0) — chhota jawab bolkar dobara manga. Draft ki signature galtiyaan sudhaari: _check_channel raise karta hai (dict nahi), _metadata_gate/posting_gate tuple dete hain, _ig_validate_url dict deta hai, opener data= leta hai, _ig_wait_finished/_ig_publish asal signature. Sudhra code pipeline/posting.py mein apply, test pipeline/tests/test_cycle58_photo_posting_16dec.py 12/12 PASS + Cycle56 regression PASS. Gate band = dry-run network zero saboot ke saath; asal post/push/deploy nahi, posting 17 Dec + final OK tak band. Live IG photo post NOT VERIFIED.

```python
"""
Channel Manager — IG photo post + dispatcher.
"""

import os


# ─── ig_post_photo ────────────────────────────────────────────────

def ig_post_photo(channel, image_url, caption, opener=None, today=None, state=None):
    """
    IG photo post — mirrors ig_post_reel safety pattern exactly.

    Status poll: YES, needed for safety. Photo containers usually finish
    quickly, but we poll to confirm before publish (safe either way).
    """
    # 1. channel check — channel sahi hai?
    chk = _check_channel(channel)
    if chk and not chk.get("ok", True):
        return chk

    # 2. caption validation — caption hona chahiye
    if not caption or not isinstance(caption, str):
        return {"ok": False, "error": "invalid_caption",
                "detail": "caption must be non-empty string"}

    # 3. metadata gate — metadata check karo
    gate = _metadata_gate("instagram", channel, caption)
    if gate and not gate.get("ok", True):
        return gate

    # 4. url non-empty check — url khali nahi hona chahiye
    if not image_url:
        return {"ok": False, "error": "empty_url",
                "detail": "image_url required"}

    # 5. IG user id — user id lo
    uid = IG_USER_ID.get(channel)
    if not uid:
        return {"ok": False, "error": "no_user_id",
                "detail": f"IG_USER_ID missing for {channel}"}

    # 6. pending block — pending block check karo
    blocked = _pending_block(channel, "instagram")
    if blocked:
        return blocked

    # 7. posting gate → dry run (NO network) — gate band hai toh dry run
    if not posting_gate(today, state):
        return {
            "ok": True,
            "dry_run": True,
            "container_payload": {"image_url": image_url, "caption": caption},
            "publish_payload": {},
            "note": "posting_gate closed — dry run",
        }

    # 8. url validation — url validate karo
    if not _ig_validate_url(image_url):
        return {"ok": False, "error": "invalid_url",
                "detail": "image_url failed validation"}

    # 9. token — gate khula hai, ab token lo (output me kabhi nahi)
    token = os.environ.get(f"IG_TOKEN_{channel}")
    if not token:
        return {"ok": False, "error": "missing_token",
                "detail": f"IG_TOKEN_{channel} not set"}

    # 10–12. network ops — container banao → poll karo → publish karo
    container_payload = {"image_url": image_url, "caption": caption}
    url = f"{GRAPH}/{uid}/media"

    try:
        if opener:
            resp = opener(url, json={**container_payload, "access_token": token})
        else:
            resp = _request("POST", url, json={**container_payload, "access_token": token})

        if not resp.get("ok"):
            return {"ok": False, "error": "container_failed", "detail": resp}

        container_id = resp.get("id")
        if not container_id:
            return {"ok": False, "error": "no_container_id", "detail": resp}

        status = _ig_wait_finished(container_id, token, opener=opener)
        if not status.get("ok"):
            return {"ok": False, "error": "container_not_finished", "detail": status}

        return _ig_publish(container_id, token, opener=opener)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": "network_failed", "detail": str(e)}


# ─── post_approved_item ───────────────────────────────────────────

def post_approved_item(item, opener=None, today=None, state=None):
    """
    Dispatcher — routes approved item to correct poster.
    Never raises; always returns dict.
    """
    if not isinstance(item, dict):
        return {"ok": False, "error": "malformed_item",
                "detail": "item must be dict"}

    kind = item.get("kind")
    if not kind:
        return {"ok": False, "error": "malformed_item",
                "detail": "missing kind"}

    if kind == "photo_post":
        channel = item.get("channel")
        if not channel:
            return {"ok": False, "error": "malformed_item",
                    "detail": "missing channel"}

        media_url = item.get("media_url") or ""
        caption = item.get("caption") or item.get("title") or ""

        if not media_url.startswith("https://"):
            return {"ok": False, "error": "invalid_media_url",
                    "detail": "media_url must be https"}

        return ig_post_photo(channel, media_url, caption,
                             opener=opener, today=today, state=state)

    if kind in ("reel", "video"):
        return {"ok": False, "error": "not_routed",
                "detail": f"kind '{kind}' not routed in post_approved_item"}

    return {"ok": False, "error": "unknown_kind",
            "detail": f"kind '{kind}' unknown"}
```

**UNKNOWN:** `_ig_wait_finished` / `_ig_publish` / `_request` exact signatures assumed; `_ig_validate_url` returns bool assumed.

---

### Test List (fake opener)

```
# T1. Gate closed → dry_run + opener never called
#     mock posting_gate → False
#     ig_post_photo("snap", "https://x.jpg", "cap", opener=fake)
#     assert: ok=True, dry_run=True, container_payload has image_url+caption,
#             publish_payload={}, note present
#     assert: fake NOT called

# T2. Pending block
#     mock _pending_block → {"ok": False, "blocked": True,
#                             "container_payload": {...}}
#     ig_post_photo(...) → assert returns blocked dict, fake NOT called

# T3. Bad inputs
#     bad channel: mock _check_channel → {"ok": False, "error": "bad_channel"}
#     empty url → "empty_url"; empty caption → "invalid_caption"
#     mock _ig_validate_url → False → "invalid_url"

# T4. Gate open + fake opener
#     mock posting_gate → True
#     fake opener returns {"ok": True, "id": "123"}
#     mock _ig_wait_finished → {"ok": True}
#     mock _ig_publish → {"ok": True, "publish_id": "abc"}
#     ig_post_photo("snap", "https://x.jpg", "cap", opener=fake)
#     assert: fake called with f"{GRAPH}/{uid}/media",
#             json={"image_url","caption","access_token"}
#     assert: _ig_wait_finished called with ("123", token)
#     assert: _ig_publish called with ("123", token)
#     assert: result == {"ok": True, "publish_id": "abc"}

# T5. Dispatcher
#     photo_post valid → routes to ig_post_photo (mock it)
#     photo_post missing media_url → "invalid_media_url"
#     photo_post non-https media_url → "invalid_media_url"
#     photo_post missing channel → "malformed_item"
#     reel/video → "not_routed"
#     unknown kind → "unknown_kind"
#     item=None / "str" / {} → "malformed_item"
```