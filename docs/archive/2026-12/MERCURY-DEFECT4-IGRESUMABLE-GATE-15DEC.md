# Mercury draft — posting.py ig_post_reel_resumable gate (15 Dec 2026, 06:50 IST jaanch)

Status: DRAFT apply-ready, asal pipeline mein apply NAHI hua. Kuch post nahi hua, posting taale band.
Mercury kul 26,922 token (draft 6,366 + corrected 11,784 + corrected2 8,772).
Gap: ig_post_reel_resumable bina gate ke tha — caption/video_path type crash, opener/transport/sleep non-callable par asal network fallback, blank token, container non-dict/blank id, rupload uri http/private-IP par OAuth token+bytes, file size badalne par galat file_size, transport exception/malformed return crash aur error mein token leak.
Probe (stub opener/transport, network zero): pehla draft 21/28 — non-canonical numeric IP (2130706433, 0x7f000001, 0177.0.0.1, 127.1), foo.localhost, localhost. aur sleep=None chook. Corrected 29/30 — ::1 regression. Corrected2 30/30 PASS — happy/dry-run/pending, saare uri block, redact, blank media_id.
Apply karte waqt: pichhle ig_post_reel gate draft (docs/MERCURY-DEFECT4-IGPOST-GATE-15DEC.md) ke helper (_ig_sanitize_status/_ig_validate_poll/hardened _ig_wait_finished/_ig_publish) pehle ya saath mein lagao; ye function unpar nirbhar hai. Agla gap: yt_access_token/yt_analytics/ig_insights/wiring_status.

```python
def ig_post_reel_resumable(channel, video_path, caption, opener=None,
                           transport=None, today=None, state=None, sleep=time.sleep,
                           poll_interval=10, poll_timeout=600):
    """Reel (resumable upload): bytes seedha Meta rupload ko, public
    host hi nahi. Sirf Facebook Login wale Meta app mein chalta hai —
    app Instagram Login wala ho toh ye fail hoga aur video_url raasta
    (Litterbox temp host) chalega; isliye default route video_url hai,
    ye IG_UPLOAD_ROUTE=resumable par hi chunta hai.
    transport(method, url, headers, body)->(status, headers, body)."""
    _check_channel(channel)
    uid = IG_USER_ID[channel]

    # Type validation before anything else (even dry-run/pending)
    if not isinstance(caption, str):
        return {"error": "caption must be a string"}
    if not isinstance(video_path, str) or not video_path.strip():
        return {"error": "video_path must be a non-empty string"}

    # Validate callables and poll
    for nm, fn in (("opener", opener), ("transport", transport), ("sleep", sleep)):
        if fn is not None and not callable(fn):
            return {"error": f"{nm} must be callable or None"}
    poll_err = _ig_validate_poll(poll_interval, poll_timeout)
    if poll_err:
        return {"error": poll_err}

    # sleep=None means default time.sleep
    if sleep is None:
        sleep = time.sleep

    # Pending block (unchanged, but after type validation)
    _pb = _pending_block(channel, "instagram")
    if _pb:
        _pb.update(ig_user_id=uid, route="resumable",
                   video_path=video_path)
        return _pb

    # Determine size for dry-run reporting (file may be missing)
    size = None
    if os.path.isfile(video_path):
        try:
            size = os.path.getsize(video_path)
        except OSError:
            pass  # keep None

    allowed, why = posting_gate(today=today, state=state)
    if not allowed:
        return {"dry_run": True, "platform": "instagram",
                "channel": channel, "ig_user_id": uid,
                "route": "resumable", "video_path": video_path,
                "video_bytes": size,
                "plan": "container upload_type=resumable -> rupload uri "
                        "par bytes (offset/file_size) -> FINISHED "
                        "intezaar -> media_publish",
                "note": why}

    # Gate open: file must exist and be non-empty
    if size is None:
        return {"error": f"video file nahi mili/khaali hai: {video_path}"}
    if size == 0:
        return {"error": f"video file khaali hai: {video_path}"}

    # Token validation (blank/whitespace/non-str)
    token = _ig_token(channel)
    if not isinstance(token, str) or not token.strip():
        return {"error": f"IG_TOKEN_{channel.upper()} nahi — GitHub Secrets jaancho"}

    call = opener or _request
    send = transport or _raw_request

    # Step 1: Create container via opener
    try:
        c = call(f"{GRAPH}/{uid}/media",
                 data={"media_type": "REELS", "upload_type": "resumable",
                       "caption": caption, "share_to_feed": "true",
                       "access_token": token})
    except Exception as e:
        msg = _ig_sanitize_status(str(e), token)
        return {"error": f"Container call exception: {msg}"}

    if not isinstance(c, dict):
        return {"error": "IG container response must be a dict"}

    cid = c.get("id")
    uri = c.get("uri")
    if not isinstance(cid, str) or not cid.strip():
        return {"error": "IG container response missing non-blank id"}
    if not isinstance(uri, str) or not uri.strip():
        return {"error": "IG container response missing non-blank uri"}

    # URI safety: https, no creds, hostname, not local/private
    try:
        from urllib.parse import urlparse
        import ipaddress
        import re
        p = urlparse(uri)
        if p.scheme != "https":
            return {"error": "rupload uri must be https"}
        if p.username is not None or p.password is not None:
            return {"error": "rupload uri must not contain credentials"}
        # Validate port (will raise ValueError if invalid)
        _ = p.port
        host = p.hostname
        if not host:
            return {"error": "rupload uri missing hostname"}
        # Normalize trailing dot
        host = host.rstrip('.')
        host_lower = host.lower()
        if host_lower == "localhost" or host_lower.endswith(".localhost") or host_lower == "localhost.localdomain":
            return {"error": "rupload uri cannot be localhost"}

        def _blocked_v4(v4):
            return (v4.is_private or v4.is_loopback or v4.is_link_local or
                    v4.is_reserved or v4.is_multicast or v4.is_unspecified)

        def _parse_ipv4_literal(s):
            parts = s.split('.')
            if len(parts) > 4:
                return None
            nums = []
            for part in parts:
                if not part:
                    return None
                base = 10
                p_part = part.lower()
                if p_part.startswith('0x'):
                    base = 16
                    part = part[2:]
                elif len(part) > 1 and part.startswith('0'):
                    base = 8
                try:
                    val = int(part, base)
                except ValueError:
                    return None
                nums.append(val)
            if len(nums) == 1:
                if nums[0] > 0xFFFFFFFF:
                    return None
                return ipaddress.IPv4Address(nums[0])
            if len(nums) == 2:
                a, b = nums
                if a > 255 or b > 0xFFFFFF:
                    return None
                return ipaddress.IPv4Address((a << 24) | b)
            if len(nums) == 3:
                a, b, c = nums
                if a > 255 or b > 255 or c > 0xFFFF:
                    return None
                return ipaddress.IPv4Address((a << 24) | (b << 16) | c)
            if len(nums) == 4:
                a, b, c, d = nums
                if any(x > 255 for x in nums):
                    return None
                return ipaddress.IPv4Address((a << 24) | (b << 16) | (c << 8) | d)
            return None

        if ':' in host:
            # IPv6 literal: must be valid and must not be local/reserved.
            try:
                candidate = host
                zone = None
                if '%' in candidate:
                    candidate, zone = candidate.split('%', 1)
                ip6 = ipaddress.IPv6Address(candidate)
            except Exception:
                return {"error": "Invalid rupload uri IPv6"}
            if zone is not None:
                return {"error": "rupload uri cannot use IPv6 zone id"}
            if (ip6.is_multicast or ip6.is_unspecified or ip6.is_loopback or
                ip6.is_link_local or ip6.is_reserved or ip6.is_private or
                ip6 in ipaddress.IPv6Network('fc00::/7') or
                ip6 in ipaddress.IPv6Network('fec0::/10')):
                return {"error": "rupload uri cannot be private/loopback/link-local/reserved/unspecified/multicast/site-local"}
            mapped = ip6.ipv4_mapped
            if mapped is not None and _blocked_v4(mapped):
                return {"error": "rupload uri cannot be private/loopback/link-local/reserved/unspecified/multicast"}
        else:
            ip = _parse_ipv4_literal(host)
            if ip is not None:
                if _blocked_v4(ip):
                    return {"error": "rupload uri cannot be private/loopback/link-local/reserved/unspecified/multicast"}
            else:
                # Could not parse; block if it looks numeric-ish
                if re.fullmatch(r'\d+(\.\d+)*', host):
                    return {"error": "rupload uri cannot be numeric IP (unparseable)"}
                if '0x' in host.lower():
                    return {"error": "rupload uri cannot be hex IP literal"}
    except Exception:
        return {"error": "Invalid rupload uri"}

    # Read file bytes
    try:
        with open(video_path, "rb") as f:
            data = f.read()
    except Exception as e:
        msg = _ig_sanitize_status(str(e), token)
        return {"error": f"File read failed: {msg}"}
    if len(data) != size:
        return {"error": "File size changed between stat and read"}

    headers = {"Authorization": f"OAuth {token}", "offset": "0",
               "file_size": str(size)}
    try:
        result = send("POST", uri, headers, data)
    except Exception as e:
        msg = _ig_sanitize_status(str(e), token)
        return {"error": f"Transport exception: {msg}", "container_id": cid}

    # Validate transport return
    if (not isinstance(result, tuple) or len(result) != 3):
        return {"error": "Transport must return (status, headers, body)", "container_id": cid}
    status, hdrs, body = result
    if not isinstance(status, int) or isinstance(status, bool):
        return {"error": "Transport status must be an int", "container_id": cid}
    if not isinstance(body, (bytes, str)):
        return {"error": "Transport body must be bytes or str", "container_id": cid}

    if status not in (200, 201):
        detail = body[:300] if isinstance(body, bytes) else body[:300]
        if isinstance(detail, bytes):
            detail = detail.decode("utf-8", "replace")
        detail = _ig_sanitize_status(detail, token)
        return {"error": f"IG rupload fail (HTTP {status})",
                "detail": detail, "container_id": cid}

    # Wait for finished
    ok, wajah = _ig_wait_finished(cid, token, call, sleep,
                                  poll_interval, poll_timeout)
    if not ok:
        return {"error": wajah, "container_id": cid}

    # Publish
    pub = _ig_publish(uid, cid, token, call)
    if "error" in pub:
        return pub

    media_id = pub.get("media_id")
    if not isinstance(media_id, str) or not media_id.strip():
        return {"error": "Publish response missing non-blank media_id", "container_id": cid}

    return {"dry_run": False, "platform": "instagram", "channel": channel,
            "route": "resumable", "container_id": cid,
            "media_id": media_id}
```
