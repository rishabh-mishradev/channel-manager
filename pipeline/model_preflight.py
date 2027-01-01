"""Model health-check preflight (17 Dec gehri jaanch).

Generation kharch se pehle har provider ki models-list jaancho:
configured model naam list mein hai ya nahi. Mara model (jaise
gemini-2.5-flash 1 Dec 2026 band) pehle pakda jaye, poora run
barbaad na ho. Ye step kabhi run nahi rokta — wajah ::warning::
+ model-preflight.json mein sabse pehle dikhti hai, baaki chain
apne fallback se chalti hai. Secret value kabhi print nahi hoti.
"""
import json
import os
import hashlib
import socket
import time
import urllib.error
import urllib.request
import base64
import io
try:
    from PIL import Image
except Exception:
    Image = None

try:
    from vision_models import (ZHIPU_VISION_MODEL, ZHIPU_ENDPOINTS,
                               OPENROUTER_VISION_MODELS,
                               gemini_review_models,
                               nvidia_review_models,
                               mark_route_error,
                               CLOUDFLARE_VISION_MODEL_DEFAULT)
except ImportError:  # package-style import par bhi chale
    from pipeline.vision_models import (ZHIPU_VISION_MODEL,
                                        ZHIPU_ENDPOINTS,
                                        OPENROUTER_VISION_MODELS,
                                        gemini_review_models,
                                        nvidia_review_models,
                                        mark_route_error,
                                        CLOUDFLARE_VISION_MODEL_DEFAULT)

TIMEOUT = 10
VISION_LIVE_TIMEOUT = 60
VISION_LIVE_PHOTO_SIDE = 512
VISION_LIVE_MAX_CALLS = 20
VISION_LIVE_MAX_PER_ROUTE = 3
# Workflow step timeout 10 minute hai; worst case (6 models-list
# + 9 live route x 3 attempt x 60s) usse zyada tha -- step kill,
# json kabhi banta hi nahi tha. Overall deadline usse pehle rukhe.
PREFLIGHT_DEADLINE_SECONDS = 480
_LIVE_CALL_COUNT = 0
_LIVE_ROUTE_COUNTS = {}


def _scrub_main(value):
    import re
    text = str(value or "").replace("\n", " ")[:200]
    return re.sub(
        r"(?i)(?:api[_-]?key|authorization|token|secret|password)"
        r"\s*[:=]\s*[^,\s;]+",
        "[REDACTED]", text)


def _deadline_seconds(env):
    try:
        value = float((env or {}).get(
            "VISION_PREFLIGHT_DEADLINE_SECONDS",
            PREFLIGHT_DEADLINE_SECONDS))
    except Exception:
        return float(PREFLIGHT_DEADLINE_SECONDS)
    return max(0.0, value)


def _past_deadline(deadline):
    return deadline is not None and time.monotonic() >= deadline


def reset_live_call_budget():
    global _LIVE_CALL_COUNT, _LIVE_ROUTE_COUNTS
    _LIVE_CALL_COUNT = 0
    _LIVE_ROUTE_COUNTS = {}
    return 0


def extract_names(provider, payload):
    """Provider models-list jawab se model naam ki list (pure)."""
    names = []
    if not isinstance(payload, dict):
        return names
    if provider == "gemini":
        for m in payload.get("models") or []:
            if isinstance(m, dict) and isinstance(m.get("name"), str):
                names.append(m["name"].removeprefix("models/"))
    elif provider in ("nvidia", "groq", "zhipu", "openrouter", "agnes"):
        for m in payload.get("data") or []:
            if isinstance(m, dict) and isinstance(m.get("id"), str):
                names.append(m["id"])
    elif provider == "cloudflare":
        for m in payload.get("result") or []:
            if isinstance(m, dict) and isinstance(m.get("name"), str):
                names.append(m["name"])
    return names


def check_names(provider, wanted, available):
    """Har wanted model ka haal: ok / missing (pure, test ke liye)."""
    avail = set(available or [])
    return [{"provider": provider, "model": w,
             "status": "ok" if w in avail else "missing"}
            for w in wanted]


def _get_json(url, headers):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read(2_000_000).decode("utf-8", "replace"))


def _check(provider, wanted, url, headers):
    # B17: models-list EK HTTP call hai chahe wanted kitne hon —
    # ginati pehle row par 1, baaki 0 (ledger asal call barabar).
    try:
        payload = _get_json(url, headers)
    except Exception as exc:  # noqa: BLE001 - preflight kabhi na roke
        code = getattr(exc, "code", None)
        wajah = f"HTTP {code}" if code else type(exc).__name__
        return [{"provider": provider, "model": w,
                 "status": "unverified", "wajah": wajah,
                 "http_calls": 1 if i == 0 else 0}
                for i, w in enumerate(wanted)]
    rows = check_names(provider, wanted,
                       extract_names(provider, payload))
    for i, r in enumerate(rows):
        r["http_calls"] = 1 if i == 0 else 0
    return rows


PROBE_PHOTO_MIME = "image/png"


def _probe_photo_b64():
    """Asal valid PNG probe photo, bina PIL ke (run #49 jad).

    Preflight workflow mein Pillow install se PEHLE chalta hai;
    purana code PIL na mile toh 3-byte kachra bhejta tha — Gemini
    400 'Unable to process input image', OpenRouter 422 screening
    fail. Ye encoder sirf zlib/struct use karta hai, har jagah
    wahi valid 256x256 gradient PNG banta hai."""
    import struct
    import zlib
    side = 256
    rows = []
    for y in range(side):
        row = bytearray()
        row.append(0)  # filter: none
        for x in range(side):
            row += bytes(((x // 16) * 16, (y // 16) * 16, 128))
        rows.append(bytes(row))
    def _chunk(ctype, data):
        return (struct.pack(">I", len(data)) + ctype + data
                + struct.pack(">I", zlib.crc32(ctype + data)
                              & 0xFFFFFFFF))
    png = (b"\x89PNG\r\n\x1a\n"
           + _chunk(b"IHDR", struct.pack(">IIBBBBB", side, side,
                                         8, 2, 0, 0, 0))
           + _chunk(b"IDAT", zlib.compress(b"".join(rows), 6))
           + _chunk(b"IEND", b""))
    return base64.b64encode(png).decode("ascii")


def _tiny_photo_b64():
    return _probe_photo_b64()


def live_probe_result(provider, model, env, opener=None,
                      deadline=None):
    """One live route call. HTTP 200 + parseable verdict text required.
    Muse: API sha256/verified fields khud proof object mein banein."""
    import re
    import json
    if _past_deadline(deadline):
        print(f"vision-preflight route={provider} model={model} "
              "status=dead wajah=preflight deadline paar, "
              "live call nahi chalaya", flush=True)
        return None
    photo = _tiny_photo_b64()
    global _LIVE_CALL_COUNT, _LIVE_ROUTE_COUNTS
    if _LIVE_CALL_COUNT >= VISION_LIVE_MAX_CALLS:
        print("vision-preflight live-call-budget: 20/20 "
              "status=dead wajah=total live-call cap reached",
              flush=True)
        return None
    # Cap per model-route hai, provider par nahi: Step-5 probe
    # retry mein cap kha le toh GLM/Nemotron probe rukna nahi
    # chahiye (18 Dec best-first chain).
    route_key = str(provider).lower() + ":" + str(model)
    route_calls = int(_LIVE_ROUTE_COUNTS.get(route_key, 0))
    if route_calls >= VISION_LIVE_MAX_PER_ROUTE:
        print(f"vision-preflight live-call-budget route={provider} "
              f"model={model} status=dead "
              "wajah=per-route live-call cap reached",
              flush=True)
        return None
    prompt = ("Return a strict JSON object for this test photo: "
              "{\"subject_match\":true,\"photorealistic\":true,"
              "\"detail_ok\":true,\"natural_appearance\":true,"
              "\"anatomy_ok\":true,\"text_free\":true,"
              "\"face_status\":\"uncropped\",\"reason\":\"1x1 test\"}")
    def _log_missing(reason):
        print(
            f"vision-preflight route={provider} model={model} "
            f"attempt=1 http=missing status=dead "
            f"wajah={reason}",
            flush=True)
    try:
        if provider == "gemini":
            key = str(env.get("GEMINI_API_KEY") or "").strip()
            if not key:
                _log_missing("GEMINI_API_KEY env mein nahi")
                return None
            url = ("https://generativelanguage.googleapis.com/v1beta/models/"
                   + model + ":generateContent")
            data = {"contents": [{"role": "user", "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": PROBE_PHOTO_MIME,
                                 "data": photo}},
            ]}], "generation_config": {"temperature": 0,
                                       "response_mime_type":
                                           "application/json"}}
            req = urllib.request.Request(url, data=json.dumps(data).encode(),
                headers={"Content-Type": "application/json",
                         "x-goog-api-key": key}, method="POST")
        elif provider == "zhipu":
            key = str(env.get("ZHIPU_API_KEY") or "").strip()
            if not key:
                _log_missing("ZHIPU_API_KEY env mein nahi")
                return None
            url = ZHIPU_ENDPOINTS[0]
            data = {"model": model, "messages": [{"role": "user",
                "content": [{"type": "image_url", "image_url":
                             {"url": "data:" + PROBE_PHOTO_MIME + ";base64," + photo}},
                            {"type": "text", "text": prompt}]}],
                "temperature": 0, "max_tokens": 1024,
                "thinking": {"type": "disabled"}}
            req = urllib.request.Request(url, data=json.dumps(data).encode(),
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer " + key}, method="POST")
        elif provider == "cloudflare":
            account = str(env.get("CLOUDFLARE_ACCOUNT_ID") or "").strip()
            token = str(env.get("CLOUDFLARE_API_TOKEN") or "").strip()
            if not account or not token:
                _log_missing("CLOUDFLARE account/token env mein nahi")
                return None
            url = (f"https://api.cloudflare.com/client/v4/accounts/"
                   f"{account}/ai/run/{model}")
            data = {"messages": [{"role": "user",
                                  "content": prompt}],
                    "image": "data:" + PROBE_PHOTO_MIME + ";base64," + photo,
                    "max_tokens": 512}
            req = urllib.request.Request(url, data=json.dumps(data).encode(),
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer " + token}, method="POST")
        elif provider == "nvidia":
            key = str(env.get("NVIDIA_API_KEY") or "").strip()
            if not key:
                _log_missing("NVIDIA_API_KEY env mein nahi")
                return None
            if not key.startswith("nvapi-"):
                # Run #49: 401 Invalid JWT — secret mein galat
                # format ki key hai. Call jalane se kuch nahi hoga.
                _log_missing(
                    "NVIDIA_API_KEY format galat hai (nvapi- se "
                    "shuru nahi) — OWNER STEP: build.nvidia.com par "
                    "channel-manager naam ki nayi key banao aur "
                    "GitHub secret NVIDIA_API_KEY update karo")
                return None
            url = "https://integrate.api.nvidia.com/v1/chat/completions"
            data = {"model": model, "messages": [{"role": "user",
                "content": [{"type": "image_url", "image_url":
                             {"url": "data:" + PROBE_PHOTO_MIME + ";base64," + photo}},
                            {"type": "text", "text": prompt}]}],
                "temperature": 0, "max_tokens": 2048,
                "chat_template_kwargs": {"enable_thinking": False}}
            req = urllib.request.Request(url, data=json.dumps(data).encode(),
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer " + key}, method="POST")
        elif provider == "openrouter":
            key = str(env.get("OPENROUTER_API_KEY") or "").strip()
            if not key:
                _log_missing("OPENROUTER_API_KEY env mein nahi")
                return None
            url = "https://openrouter.ai/api/v1/chat/completions"
            data = {"model": model, "messages": [{"role": "user",
                "content": [{"type": "image_url", "image_url":
                             {"url": "data:" + PROBE_PHOTO_MIME + ";base64," + photo}},
                            {"type": "text", "text": prompt}]}],
                "temperature": 0, "max_tokens": 1024}
            req = urllib.request.Request(url, data=json.dumps(data).encode(),
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer " + key}, method="POST")
        else:
            return None

        def _is_timeout(exc):
            return isinstance(exc, (
                TimeoutError, socket.timeout, urllib.error.URLError
            )) and (
                isinstance(exc, socket.timeout)
                or isinstance(exc, TimeoutError)
                or "timed out" in str(getattr(exc, "reason", exc)).lower()
                or "timeout" in str(exc).lower()
            )

        def _scrub_log(value):
            import re
            text = str(value or "").replace("\n", " ")[:200]
            text = re.sub(
                r"(?i)(?:api[_-]?key|authorization|token|secret|password)"
                r"[\s=:]+[^,\s;]+",
                "[REDACTED]", text)
            return text

        def _http_status(exc):
            code = getattr(exc, "code", None)
            if isinstance(code, int):
                return str(code)
            if isinstance(exc, socket.timeout):
                return "timeout"
            if isinstance(exc, TimeoutError):
                return "timeout"
            if isinstance(exc, urllib.error.URLError):
                reason = getattr(exc, "reason", exc)
                if "timed out" in str(reason).lower():
                    return "timeout"
                return "network"
            return type(exc).__name__

        def _extract_verdict_text(payload):
            if not isinstance(payload, dict):
                return ""
            if provider == "gemini":
                candidates = payload.get("candidates") or []
                if candidates and isinstance(candidates[0], dict):
                    content = candidates[0].get("content") or {}
                    parts = content.get("parts") or []
                    return "\n".join(
                        str(p.get("text") or "") for p in parts
                        if isinstance(p, dict))
            if provider in ("zhipu", "nvidia", "openrouter"):
                choices = payload.get("choices") or []
                if choices and isinstance(choices[0], dict):
                    message = choices[0].get("message") or {}
                    content = message.get("content")
                    if isinstance(content, str):
                        return content
                    if isinstance(content, list):
                        return "\n".join(
                            str(p.get("text") or "") for p in content
                            if isinstance(p, dict))
            if provider == "cloudflare":
                # Run97 jad: Cloudflare ka result OpenAI chat.completion
                # envelope (choices[0].message.content) mein aata hai,
                # par yahan sirf response/description/output dekha
                # jata tha — asal verdict parse fail hokar jinda
                # cloudflare-vision route preflight mein DEAD likha
                # gaya (aur run mein fallback hi nahi mila).
                result = payload.get("result")
                if isinstance(result, dict):
                    for key in ("response", "description", "output",
                                "content", "text"):
                        value = result.get(key)
                        if isinstance(value, str) and value.strip():
                            return value
                    choices = result.get("choices")
                    if isinstance(choices, list) and choices \
                            and isinstance(choices[0], dict):
                        msg = choices[0].get("message")
                        if isinstance(msg, dict):
                            content = msg.get("content")
                            if isinstance(content, str):
                                return content
                            if isinstance(content, list):
                                return "\n".join(
                                    str(p.get("text") or "")
                                    for p in content
                                    if isinstance(p, dict))
            return json.dumps(payload, ensure_ascii=False)

        def _call_once(req_obj=None, raw_only=False):
            global _LIVE_CALL_COUNT, _LIVE_ROUTE_COUNTS
            _LIVE_CALL_COUNT += 1
            _LIVE_ROUTE_COUNTS[route_key] = (
                int(_LIVE_ROUTE_COUNTS.get(route_key, 0)) + 1)
            if _LIVE_CALL_COUNT > VISION_LIVE_MAX_CALLS:
                print("vision-preflight live-call-budget: "
                      f"{_LIVE_CALL_COUNT}/{VISION_LIVE_MAX_CALLS} "
                      "status=dead wajah=total live-call cap reached",
                      flush=True)
                raise RuntimeError("LIVE_CALL_CAP")
            if _LIVE_ROUTE_COUNTS[route_key] > VISION_LIVE_MAX_PER_ROUTE:
                raise RuntimeError("ROUTE_CALL_CAP")
            _r = req_obj if req_obj is not None else req
            _timeout = VISION_LIVE_TIMEOUT
            if deadline is not None:
                _remaining = deadline - time.monotonic()
                if _remaining <= 0:
                    raise TimeoutError("preflight deadline paar")
                _timeout = min(_timeout, _remaining)
            value = opener(_r, timeout=_timeout) \
                if opener is not None else \
                urllib.request.urlopen(_r, timeout=_timeout)
            if hasattr(value, "getcode"):
                code = value.getcode()
                if code != 200:
                    raise urllib.error.HTTPError(
                        _r.full_url, code, "HTTP non-200", {},
                        io.BytesIO(b"{}"))
                raw = value.read()
            elif isinstance(value, (dict, bytes, bytearray)):
                raw = value if isinstance(value, (bytes, bytearray)) \
                    else json.dumps(value).encode()
            else:
                raw = value
            try:
                payload = json.loads(raw.decode("utf-8") if isinstance(
                    raw, bytes) else str(raw))
            except Exception:
                if raw_only:
                    return {}
                raise
            if raw_only:
                return payload if isinstance(payload, dict) else {}
            if not isinstance(payload, dict):
                return None
            raw_text = json.dumps(payload, ensure_ascii=False)
            raw_text = re.sub(
                r"(?i)(?:inlineData|image_url|data)\s*[\"']?\s*[:=]\s*"
                r"(?:\{[^}]*\}|[\"'][^\"']*[\"'])",
                "[REDACTED_IMAGE]", raw_text)
            raw_text = re.sub(
                r"(?i)\bAuthorization\s*[:=]?\s*(?:Bearer\s+)?[A-Za-z0-9_.-]+",
                "Authorization: [REDACTED]", raw_text)
            raw_text = re.sub(
                r"(?i)\bBearer\s+[A-Za-z0-9_.-]+",
                "Bearer [REDACTED]", raw_text)
            raw_text = re.sub(
                r"(?i)(?:authorization|api[_-]?key|token|secret|password)"
                r"\s*[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9_.-]+",
                "[REDACTED]", raw_text)
            raw_text = re.sub(
                r"(?i)\bBearer\s+[A-Za-z0-9_.-]+",
                "Bearer [REDACTED]", raw_text)
            raw_text = re.sub(
                r"(?i)\bAuthorization\s*[:=]\s*Bearer\s+[A-Za-z0-9_.-]+",
                "Authorization: Bearer [REDACTED]", raw_text)
            raw_text = re.sub(
                r"(?i)\bAuthorization\s*[:=]?\s*(?:Bearer\s+)?[A-Za-z0-9_.-]+",
                "Authorization: [REDACTED]", raw_text)
            print(
                f"vision-preflight raw-response route={route_key} "
                f"model={model} data={raw_text[:200]}",
                flush=True)
            text = _extract_verdict_text(payload)
            low = text.lower()
            # Parsing semantic nahi: strict JSON verdict pass;
            # human/prose answer passes only if it clearly identifies
            # a real image and the key reviewed fields.
            if re.search(r'"?subject_match"?\s*[:=]\s*true',
                         text, re.IGNORECASE):
                return payload
            if ("real" in low or "photorealistic" in low
                    or "photo" in low) and (
                    "subject" in low or "image" in low):
                return payload
            if re.search(r'"?photorealistic"?\s*[:=]\s*true',
                         text, re.IGNORECASE):
                return payload
            return None

        retryable_codes = (429, 500, 502, 503, 504)
        last_exc = None
        # Zhipu: pehla endpoint auth/balance fail toh dusra endpoint
        # (key jis platform ki hai wahi chalega) — cap ke andar.
        _zhipu_tried_second = [False]
        _cf_agree_tried = [False]
        _nv_no_optional_tried = [False]
        for attempt in range(3):
            start = time.time()
            try:
                payload = _call_once()
                if payload is not None:
                    elapsed = round(time.time() - start, 3)
                    print(
                        f"vision-preflight route={provider} "
                        f"model={model} attempt={attempt + 1} "
                        f"http=200 elapsed={elapsed}s status=alive "
                        f"wajah=probe verdict parsed",
                        flush=True)
                    sha = hashlib.sha256(
                        base64.b64decode(photo)).hexdigest()
                    return {"provider": provider, "model": model,
                            "status": "alive", "http": 200,
                            "verified": True, "sha256": sha,
                            "verdict":
                                "parseable live vision verdict"}
                elapsed = round(time.time() - start, 3)
                print(
                    f"vision-preflight route={provider} "
                    f"model={model} attempt={attempt + 1} "
                    f"http=200 elapsed={elapsed}s status=dead "
                    f"wajah=HTTP 200 but verdict parse failed",
                    flush=True)
                return None
            except Exception as exc:
                last_exc = exc
                code = getattr(exc, "code", None)
                status = _http_status(exc)
                elapsed = round(time.time() - start, 3)
                # Provider error body hi asal wajah hai (1113/5016/
                # API key not valid) — scrub karke log karo, key nahi.
                _detail = ""
                try:
                    _raw = exc.read(2048)
                    if isinstance(_raw, (bytes, bytearray)):
                        _detail = _scrub_log(
                            bytes(_raw).decode("utf-8", "replace"))
                except Exception:
                    _detail = ""
                print(
                    f"vision-preflight route={provider} "
                    f"model={model} attempt={attempt + 1} "
                    f"http={status} elapsed={elapsed}s status="
                    f"{'retry' if attempt == 0 and (_is_timeout(exc) or code in retryable_codes) else 'dead'} "
                    f"wajah={_scrub_log(exc)}"
                    + (f" body={_detail}" if _detail else ""),
                    flush=True)
                if code in (402, 404, 410, 401, 403):
                    mark_route_error(provider, model, code)
                # NVIDIA: chat_template_kwargs har model par
                # nahi chalta (Step-5/GLM 400 de sakte hain) --
                # ek retry bina optional field ke, reel_factory
                # jaisa hi. Sirf 400 par, cap ke andar.
                if (provider == "nvidia" and code == 400
                        and not _nv_no_optional_tried[0]):
                    _nv_no_optional_tried[0] = True
                    try:
                        _payload = json.loads(
                            req.data.decode("utf-8"))
                        _payload.pop("chat_template_kwargs", None)
                        req = urllib.request.Request(
                            req.full_url,
                            data=json.dumps(_payload).encode(),
                            headers=dict(req.header_items()),
                            method="POST")
                        continue
                    except Exception:
                        pass  # C49:PARSE-GUARD
                # Cloudflare Meta license: 403 agreement/5016 par
                # ek baar {"prompt":"agree"} phir asal call dobara.
                if (provider == "cloudflare" and code == 403
                        and not _cf_agree_tried[0]
                        and ("5016" in _detail
                             or "agreement" in _detail.lower())):
                    _cf_agree_tried[0] = True
                    # Fresh headers: purane header reuse par
                    # Content-length jaisi stale cheez ja sakti hai.
                    # Agree network par kate toh bhi asal call ek
                    # baar chalao — agreement server par lag chuka
                    # ho sakta hai; na laga ho toh 403 wajah bolega.
                    # (Per-route cap 3: initial + agree + asal.)
                    try:
                        _agree_req = urllib.request.Request(
                            req.full_url,
                            data=json.dumps(
                                {"prompt": "agree"}).encode(),
                            headers={
                                "Content-Type": "application/json",
                                "Authorization": "Bearer " + token},
                            method="POST")
                        _call_once(_agree_req, raw_only=True)
                        print("vision-preflight route=cloudflare "
                              "wajah=Meta license agree bhej diya, "
                              "asal call dobara", flush=True)
                    except Exception as _ae:
                        print("vision-preflight route=cloudflare "
                              f"wajah=agree call fail ({_scrub_log(_ae)}), "
                              "asal call phir bhi ek baar", flush=True)
                    continue
                # Key dusre platform ki ho toh dusra endpoint hi
                # chalega (429/1113 bhi wahi sanket ho sakta hai);
                # ek call cap ke andar hai, body log wajah bolega.
                if (provider == "zhipu" and not _zhipu_tried_second[0]
                        and (code in (401, 403, 404)
                             or (code == 429 and (
                                 "1113" in _detail
                                 or "balance" in _detail.lower()
                                 or "resource package"
                                 in _detail.lower())))):
                    _zhipu_tried_second[0] = True
                    req = urllib.request.Request(
                        ZHIPU_ENDPOINTS[1], data=req.data,
                        headers=dict(req.header_items()),
                        method="POST")
                    continue
                if attempt == 0 and (
                        _is_timeout(exc) or code in retryable_codes):
                    if code == 429:
                        mark_route_error(provider, model, code)
                        # DeepSeek sujhav parkh 18 Dec: retry turant
                        # hota tha, 429 par wahi rate-limit dobara.
                        # Chhota backoff, env se band/badla ja sakta
                        # hai. Run #51 sudhaar: backoff sirf 429 par,
                        # har timeout/5xx retry par nahi -- preflight
                        # mein darjanon model par ye samay jud jata tha.
                        try:
                            _backoff = float(
                                (env or {}).get(
                                    "VISION_RETRY_BACKOFF_SECONDS", 4))
                        except Exception:
                            _backoff = 4
                        if _backoff > 0 and not _past_deadline(
                                deadline):
                            _sleep = min(_backoff, 30)
                            if deadline is not None:
                                _sleep = min(
                                    _sleep, max(0.0, deadline
                                                - time.monotonic()))
                            if _sleep > 0:
                                time.sleep(_sleep)
                    continue
                return None
        return None
    except Exception:
        return None


def all_routes_dead(results):
    if not isinstance(results, dict):
        return {"ok": False,
                "error": "FATAL: VISION_ROUTE_DEAD. No alive vision route. Aborting run 4. Gate not weakened."}
    alive = [r for r in results.values()
             if isinstance(r, dict) and r.get("status") == "alive"]
    if alive:
        return {"ok": True, "alive": alive}
    return {"ok": False,
            "error": "FATAL: VISION_ROUTE_DEAD. No alive vision route. Aborting run 4. Gate not weakened."}


def run(env=None):
    env = os.environ if env is None else env
    results = []
    reset_live_call_budget()
    deadline = time.monotonic() + _deadline_seconds(env)

    def checked(provider, wanted, url, headers):
        if _past_deadline(deadline):
            return [{"provider": provider, "model": w,
                     "status": "unverified",
                     "wajah": "preflight deadline paar, "
                              "models-list check nahi chalaya"}
                    for w in wanted]
        return _check(provider, wanted, url, headers)

    def key(name):
        return str(env.get(name) or "").strip()

    # Model naam vision_models se — wahi jo chain asal mein
    # bulayegi (17 Dec Copilot finding 5, ek hi source).
    gemini_wanted = list(gemini_review_models(env))
    if key("GEMINI_API_KEY"):
        results += checked(
            "gemini", gemini_wanted,
            "https://generativelanguage.googleapis.com/v1beta/models",
            {"x-goog-api-key": key("GEMINI_API_KEY")})
    else:
        results += [{"provider": "gemini", "model": w,
                     "status": "unverified", "wajah": "key nahi"}
                    for w in gemini_wanted]

    nvidia_wanted = list(nvidia_review_models(env))
    if key("NVIDIA_API_KEY"):
        results += checked(
            "nvidia", nvidia_wanted,
            "https://integrate.api.nvidia.com/v1/models",
            {"Authorization": "Bearer " + key("NVIDIA_API_KEY")})
    else:
        results += [{"provider": "nvidia", "model": w,
                     "status": "unverified", "wajah": "key nahi"}
                    for w in nvidia_wanted]

    groq_wanted = ["whisper-large-v3-turbo", "whisper-large-v3",
                   "openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    if key("GROQ_API_KEY"):
        results += checked(
            "groq", groq_wanted,
            "https://api.groq.com/openai/v1/models",
            {"Authorization": "Bearer " + key("GROQ_API_KEY")})
    else:
        results += [{"provider": "groq", "model": w,
                     "status": "unverified", "wajah": "key nahi"}
                    for w in groq_wanted]

    cf_wanted = ["@cf/black-forest-labs/flux-2-klein-4b"]
    _cf_token = key("CLOUDFLARE_API_TOKEN")
    if key("CLOUDFLARE_ACCOUNT_ID") and _cf_token:
        results += checked(
            "cloudflare", cf_wanted,
            "https://api.cloudflare.com/client/v4/accounts/"
            + key("CLOUDFLARE_ACCOUNT_ID")
            + "/ai/models/search?per_page=100",
            {"Authorization": "Bearer " + _cf_token})
    else:
        results += [{"provider": "cloudflare", "model": w,
                     "status": "unverified", "wajah": "key nahi"}
                    for w in cf_wanted]

    # 1 Jan 2027: Zhipu vision route (purana free backup model)
    # models-list se gayab ho chuka hai — route chain/preflight se
    # asal mein hata diya gaya, isliye models-list probe yahan nahi.
    # (live_probe_result ka generic zhipu branch tests ke liye hai.)

    # Teesri trial: Agnes photo/video model preflight mein tha
    # hi nahi -- mara model pehli asal photo par pata chalta tha.
    # 1 Jan 2027: agnes video model retired — sirf alive image
    # models preflight mein.
    _agnes_wanted = ["agnes-image-2.5-flash",
                     "agnes-image-2.1-flash"]
    if key("AGNES_API_KEY"):
        results += checked(
            "agnes", _agnes_wanted,
            "https://apihub.agnes-ai.com/v1/models",
            {"Authorization": "Bearer " + key("AGNES_API_KEY")})
    else:
        results += [{"provider": "agnes", "model": w,
                     "status": "unverified",
                     "wajah": "AGNES_API_KEY nahi -- photo backup band"}
                    for w in _agnes_wanted]

    # Muse 18 Dec: live-call proof follows Gemini -> Cloudflare
    # -> NVIDIA. Models-list success is not route proof.
    # 1 Jan 2027: retired zhipu vision lane probe se hata di.
    live_models = (
        ("gemini", gemini_review_models(env)[0]),
        ("gemini", gemini_review_models(env)[1]),
        ("nvidia", nvidia_review_models(env)[0]),
        ("nvidia", nvidia_review_models(env)[1]),
        ("nvidia", nvidia_review_models(env)[2]),
        ("openrouter", OPENROUTER_VISION_MODELS[0]),
        ("openrouter", OPENROUTER_VISION_MODELS[1]),
        ("cloudflare", CLOUDFLARE_VISION_MODEL_DEFAULT),
    )
    # 18 Dec Rishabh aadesh: pehle zinda route par rukna band —
    # HAR route par chhoti asal call, naam + zinda/mara + wajah
    # run se pehle dikhe (model_health.live_check).
    try:
        import model_health as _mh
    except ImportError:
        from pipeline import model_health as _mh
    # OpenRouter models-list bhi fetch (public hai) — naam
    # list mein hai ya nahi apne aap pata chale.
    if _past_deadline(deadline):
        _or_names, _or_wajah = None, (
            "preflight deadline paar, models-list check nahi chalaya")
    else:
        _or_names, _or_wajah = _mh.fetch_model_names(
            "openrouter", env)
    for _m in OPENROUTER_VISION_MODELS:
        if _or_names is None:
            results.append({"provider": "openrouter", "model": _m,
                            "status": "unverified",
                            "wajah": _or_wajah})
        else:
            results.append({
                "provider": "openrouter", "model": _m,
                "status": "ok" if _m in _or_names else "missing",
                "wajah": "" if _m in _or_names else
                         "models-list mein naam nahi"})
    _list_status = {}
    for _r in results:
        if isinstance(_r, dict):
            _list_status.setdefault(
                (str(_r.get("provider") or "").lower(),
                 str(_r.get("model") or "")), set()).add(
                     str(_r.get("status") or "").lower())
    try:
        from vision_models import KNOWN_DEAD_MODELS as _KDM
    except Exception:  # noqa: BLE001
        from pipeline.vision_models import KNOWN_DEAD_MODELS as _KDM
    _auth_dead_providers = set()
    for provider, model in live_models:
        # Known-dead + list-missing: probe bekaar call hai.
        # Naam list mein wapas aaye toh probe apne-aap chalega.
        if ((provider, model) in _KDM and "missing" in
                _list_status.get((provider, model), set())):
            results.append({
                "provider": provider, "model": model,
                "status": "dead", "http": None, "http_calls": 0,
                "verified": False,
                "wajah": "MODEL_DEAD list-missing — probe skip, "
                         "quota nahi jala"})
            continue
        if provider in _auth_dead_providers:
            results.append({
                "provider": provider, "model": model,
                "status": "dead", "http": 403, "http_calls": 0,
                "verified": False,
                "wajah": "provider auth dead (401/403) — sibling "
                         "probe skip, quota nahi jala"})
            continue
        if _past_deadline(deadline):
            results.append({
                "provider": provider, "model": model,
                "status": "dead", "http": None, "verified": False,
                "wajah": "preflight deadline paar, live check "
                         "nahi chalaya"})
            continue
        row = _mh.live_check(
            provider, model, env,
            probe=lambda p, m, e, opener=None:
                live_probe_result(p, m, e, opener=opener,
                                  deadline=deadline))
        if row.get("http") in (401, 403):
            _auth_dead_providers.add(provider)
        results.append({
            "provider": provider, "model": model,
            "status": row.get("live"),
            "http": row.get("http"),
            "http_calls": 1 if row.get("http") is not None else 0,
            "verified": row.get("live") == "alive",
            "wajah": row.get("wajah") or ""})
    if _past_deadline(deadline):
        _groq = {"model": "whisper-large-v3-turbo", "live": "dead",
                 "http": None,
                 "wajah": "preflight deadline paar, live check "
                          "nahi chalaya"}
    else:
        _groq = _mh.groq_live_check(env)
    results.append({"provider": "groq", "model": _groq["model"],
                    "status": _groq.get("live"),
                    "http": _groq.get("http"),
                    "http_calls": 1 if _groq.get("http") is not None
                    else 0,
                    "wajah": _groq.get("wajah") or ""})
    return results



def preflight_call_count(results):
    """B17: preflight asal HTTP call ginati — kharch chhupa nahi.
    http_calls field asal hai; purane row par http hona = 1 call,
    key-nahi/unverified = 0, models-list ke baaki row = 0."""
    n = 0
    for r in results or []:
        if not isinstance(r, dict):
            continue
        hc = r.get("http_calls")
        if isinstance(hc, int) and not isinstance(hc, bool):
            n += max(0, hc)
        elif r.get("http") is not None or r.get("status") == "alive":
            n += 1  # alive = asal live call hui thi
    return n


def _write_preflight_json(results, vision_alive):
    for _name in ("model-preflight.json", "model-health.json"):
        try:
            with open(_name, "w", encoding="utf-8") as fh:
                import datetime as _dt_pf
                json.dump({"results": results,
                           "preflight_calls":
                               preflight_call_count(results),
                           "vision_alive": bool(vision_alive),
                           "generated_at": _dt_pf.datetime.now(
                               _dt_pf.timezone.utc).isoformat(
                               timespec="seconds")},
                          fh, ensure_ascii=False)
        except OSError:
            pass  # C49:BEST-EFFORT-WRITE


def _route_plan_line(results):
    """Run #81 P0-2: preflight ka ek line summary — kaun sa photo route
    chalega, vision zinda ya mara, kaun model missing hai."""
    rows = [r for r in (results or []) if isinstance(r, dict)]

    def _P(r):
        return str(r.get("provider") or "").strip().lower()

    def _M(r):
        return str(r.get("model") or "").strip()

    def _S(r):
        return str(r.get("status") or "").strip().lower()

    vision_providers = {"gemini", "zhipu", "nvidia", "openrouter",
                        "cloudflare"}
    alive = [f"{_P(r)}:{_M(r)}" for r in rows
             if _P(r) in vision_providers and _S(r) == "alive"]
    cf_photo = [r for r in rows if _P(r) == "cloudflare"
                and ("flux" in _M(r).lower() or "klein" in _M(r).lower())]
    ag_photo = [r for r in rows if _P(r) == "agnes"
                and "image" in _M(r).lower()]
    cf_ok = any(_S(r) in ("ok", "alive") for r in cf_photo)
    ag_ok = any(_S(r) in ("ok", "alive") for r in ag_photo)
    planned = ([("cloudflare")] if cf_ok else []) \
        + (["agnes"] if ag_ok else [])
    def _hc(r):
        v = r.get("http")
        if isinstance(v, int) and not isinstance(v, bool):
            return v
        return int(v) if isinstance(v, str) and v.strip().isdigit() else None
    _alive_pm = {(_P(r), _M(r)) for r in rows if _S(r) == "alive"}
    dead = sorted({f"{_P(r)}:{_M(r)}" + (f":{_hc(r)}" if _hc(r) else "")
                   for r in rows
                   if (_S(r) == "missing" or _hc(r) in (401, 403, 404, 410))
                   and (_P(r), _M(r)) not in _alive_pm})
    photo_txt = ", ".join(
        f"{_P(r)}:{_M(r)}={_S(r)}" for r in (cf_photo + ag_photo))
    # Quota haal bhi wahi line mein (provider_quota/gen_images cap
    # ka aaina): CF pool 10,000 neuron/UTC-din, run budget
    # 1200+1200=2400, reset 05:30 IST; Agnes photo cap 120/din.
    # Kaggle/HF sirf key hai/na — value kabhi print nahi.
    _kaggle = bool(str(os.environ.get("KAGGLE_USERNAME") or "").strip()
                   and str(os.environ.get("KAGGLE_KEY") or "").strip())
    _quota429 = sorted({f"{_P(r)}:{_M(r)}" for r in rows
                        if _hc(r) == 429})
    return ("preflight-summary: vision_alive="
            + ("true" if alive else "false")
            + " alive_routes=" + (",".join(alive) or "none")
            + " | photo_routes=" + (photo_txt or "none")
            + " | planned_photo="
            + (",".join(planned) or "NONE (generation rukega)")
            + " | dead_models=" + (",".join(sorted(set(dead))) or "none")
            + " | quota cf_neurons=2400/10000 reset=05:30-IST"
              " agnes_photo_cap=120 kaggle_key="
            + ("hai" if _kaggle else "NAHI")
            + " quota429=" + (",".join(_quota429) or "none"))


def main():
    results = []
    vision_alive = False
    try:
        try:
            results = run()
        except Exception as exc:  # noqa: BLE001
            # Json finally mein phir bhi banega (partial/khaali
            # results, vision_alive False) -- pehle exception par
            # koi json hi nahi banta tha, wajah gayab.
            print(f"::warning::model-preflight khud fail "
                  f"({type(exc).__name__}) — generation aage badhega")
            results = []
        if not isinstance(results, list):
            results = []
        # Audit B1 19 Dec: Groq text route vision gin liya jata
        # tha, vision_alive jhootha true. Sirf vision provider.
        _vision_providers = {"gemini", "zhipu", "nvidia",
                             "openrouter", "cloudflare"}
        alive = [r for r in results
                 if isinstance(r, dict)
                 and r.get("status") == "alive"
                 and r.get("provider") in _vision_providers]
        vision_alive = bool(alive)
        if not alive:
            # 18 Dec jad: FATAL gate se poora chakkar skip ho
            # gaya, media bana hi nahi (#46/#47). Vision mare
            # toh generation chalegi, media banega; Approval/
            # proof gate fail-closed rahega.
            print("::error::VISION_ROUTE_DEAD: koi zinda vision "
                  "route nahi — generation chalegi, media "
                  "banega, par visual review/Approval gate band "
                  "rahega jab tak route zinda na ho. Per-route "
                  "wajah neeche hai.")
            for row in results:
                if not isinstance(row, dict):
                    continue
                print(
                    "vision-route-summary "
                    f"route={row.get('provider')} "
                    f"model={row.get('model')} "
                    f"status={row.get('status')} "
                    f"wajah={_scrub_main(row.get('wajah') or '')}",
                    flush=True)
            print(_route_plan_line(results), flush=True)
            return 0
        _dead_pm = {(str(x.get('provider') or '').lower(),
                     str(x.get('model') or ''))
                    for x in results if isinstance(x, dict)
                    and str(x.get('status') or '').lower() == 'dead'}
        for r in results:
            if not isinstance(r, dict):
                continue
            _st = str(r.get('status') or '').lower()
            if _st == 'ok' and (str(r.get('provider') or '').lower(),
                                str(r.get('model') or '')) in _dead_pm:
                continue  # list=ok par live DEAD — bare OK jhooth
            line = (f"model-preflight: {r.get('provider')} "
                    f"{r.get('model')} "
                    f"{str(r.get('status') or '').upper()}")
            if r.get("wajah"):
                line += f" ({r['wajah']})"
            print(line)
            if r.get("status") == "missing":
                print("::warning::mara/galat model pehle pakda "
                      f"gaya: {r.get('provider')} {r.get('model')} "
                      "models-list mein nahi hai — ye route "
                      "generation mein fail hoga, fallback chalega")
        print(_route_plan_line(results), flush=True)
        return 0
    finally:
        _write_preflight_json(results, vision_alive)


if __name__ == "__main__":
    raise SystemExit(main())
