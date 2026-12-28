"""Model health check (18 Dec 2026, Rishabh aadesh).

Run chal padne ke baad pata chale ki model mara tha — ye band.
Generation shuru hone se PEHLE har provider se:
  1. models-list fetch (jahan API deta hai) — configured naam
     list mein hai ya nahi, apne aap pata chale;
  2. har vision route par chhoti asal live call — pehle zinda
     route par rukna NAHI, sabki haalat ek saath dikhe;
  3. naam + zinda/mara + wajah saaf table aur model-health.json
     mein, taaki run se pehle hi faisla ho sake.

Ye step run kabhi nahi rokta (media-first gate barkarar):
vision sab mare toh ::error:: VISION_ROUTE_DEAD dikhega, media
banega, Approval/proof gate band rahega. Secret value kabhi
print/log nahi hoti — sirf provider, model naam, status, wajah.
"""
import contextlib
import io
import json
import os
import re
import urllib.error
import urllib.request

try:
    from vision_models import (ZHIPU_VISION_MODEL,
                               OPENROUTER_VISION_MODELS,
                               gemini_review_models,
                               nvidia_review_models,
                               CLOUDFLARE_VISION_MODEL_DEFAULT)
    import model_preflight as _pf
except ImportError:  # package-style import par bhi chale
    from pipeline.vision_models import (ZHIPU_VISION_MODEL,
                                        OPENROUTER_VISION_MODELS,
                                        gemini_review_models,
                                        nvidia_review_models,
                                        CLOUDFLARE_VISION_MODEL_DEFAULT)
    from pipeline import model_preflight as _pf

TIMEOUT = 15
GROQ_WANTED = ("openai/gpt-oss-120b", "openai/gpt-oss-20b",
               "whisper-large-v3-turbo")
CLOUDFLARE_PHOTO_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"


def _key(env, name):
    return str((env or {}).get(name) or "").strip()


def wanted_models(env):
    """Provider -> configured model naam (ek hi source:
    vision_models, wahi jo chain asal mein bulayegi)."""
    return {
        "gemini": list(gemini_review_models(env)),
        "zhipu": [ZHIPU_VISION_MODEL],
        "nvidia": list(nvidia_review_models(env)),
        "openrouter": list(OPENROUTER_VISION_MODELS),
        "cloudflare": [CLOUDFLARE_VISION_MODEL_DEFAULT,
                       CLOUDFLARE_PHOTO_MODEL],
        "groq": list(GROQ_WANTED),
        "agnes": ["agnes-image-2.5-flash", "agnes-video-v2.0"],
    }


def list_endpoint(provider, env):
    """(url, headers) ya (None, wajah) — key na ho toh wajah."""
    if provider == "gemini":
        k = _key(env, "GEMINI_API_KEY")
        if not k:
            return None, "GEMINI_API_KEY env mein nahi"
        return ("https://generativelanguage.googleapis.com"
                "/v1beta/models", {"x-goog-api-key": k})
    if provider == "nvidia":
        k = _key(env, "NVIDIA_API_KEY")
        if not k:
            return None, "NVIDIA_API_KEY env mein nahi"
        return ("https://integrate.api.nvidia.com/v1/models",
                {"Authorization": "Bearer " + k})
    if provider == "groq":
        k = _key(env, "GROQ_API_KEY")
        if not k:
            return None, "GROQ_API_KEY env mein nahi"
        return ("https://api.groq.com/openai/v1/models",
                {"Authorization": "Bearer " + k})
    if provider == "openrouter":
        # Models list public hai; key ho toh saath bhejo taaki
        # account wali haalat bhi wahi dikhe.
        k = _key(env, "OPENROUTER_API_KEY")
        headers = {"Authorization": "Bearer " + k} if k else {}
        return "https://openrouter.ai/api/v1/models", headers
    if provider == "zhipu":
        k = _key(env, "ZHIPU_API_KEY")
        if not k:
            return None, "ZHIPU_API_KEY env mein nahi"
        return ("https://api.z.ai/api/paas/v4/models",
                {"Authorization": "Bearer " + k})
    if provider == "agnes":
        k = _key(env, "AGNES_API_KEY")
        if not k:
            return None, "AGNES_API_KEY env mein nahi (photo backup band)"
        return ("https://apihub.agnes-ai.com/v1/models",
                {"Authorization": "Bearer " + k})
    if provider == "cloudflare":
        account = _key(env, "CLOUDFLARE_ACCOUNT_ID")
        token = _key(env, "CLOUDFLARE_API_TOKEN")
        if not account or not token:
            return None, "CLOUDFLARE account/token env mein nahi"
        return ("https://api.cloudflare.com/client/v4/accounts/"
                + account + "/ai/models/search?per_page=100",
                {"Authorization": "Bearer " + token})
    return None, "anjaan provider"


def fetch_model_names(provider, env, opener=None):
    """Provider se asal model naam fetch. (names, wajah) —
    names None ho toh wajah mein asal karan (HTTP code/body)."""
    endpoint, extra = list_endpoint(provider, env)
    if endpoint is None:
        return None, extra
    req = urllib.request.Request(endpoint, headers=extra)
    try:
        if opener is not None:
            resp = opener(req, timeout=TIMEOUT)
        else:
            resp = urllib.request.urlopen(req, timeout=TIMEOUT)
        raw = resp.read(4_000_000)
        if isinstance(raw, (bytes, bytearray)):
            raw = bytes(raw).decode("utf-8", "replace")
        payload = json.loads(raw)
    except Exception as exc:  # noqa: BLE001 - health kabhi na roke
        code = getattr(exc, "code", None)
        detail = ""
        try:
            body = exc.read(1024)
            if isinstance(body, (bytes, bytearray)):
                detail = _pf._scrub_main(
                    bytes(body).decode("utf-8", "replace"))
        except Exception:
            detail = ""
        wajah = (f"models-list HTTP {code}" if code
                 else f"models-list {type(exc).__name__}")
        if detail:
            wajah += f" body={detail}"
        return None, wajah
    try:
        return _pf.extract_names(provider, payload), ""
    except Exception as exc:  # noqa: BLE001
        return None, f"models-list parse fail: {type(exc).__name__}"


def _wajah_from_probe_log(text):
    """live_probe_result ke log se aakhiri dead wajah nikalo."""
    wajah = ""
    http = ""
    for line in str(text or "").splitlines():
        m = re.search(r"http=(\S+).*?status=dead\s+wajah=(.*)$",
                      line)
        if m:
            http, wajah = m.group(1), m.group(2).strip()
            continue
        m = re.search(r"status=dead\s+wajah=(.*)$", line)
        if m:
            wajah = m.group(1).strip()
    # Run #89 jad: http string "403" aata tha, consumer int
    # check karte the — hard-dead exclusion kabhi chalta hi
    # nahi tha, mara NVIDIA route rescue mein wapas ghusta tha.
    try:
        http = int(http) if str(http).strip().isdigit() else None
    except Exception:  # noqa: BLE001
        http = None
    return http, _pf._scrub_main(wajah)


def live_check(provider, model, env, probe=None):
    """Ek route par chhoti asal call. Hamesha dict:
    zinda ho ya mara, wajah ke saath."""
    probe = probe or _pf.live_probe_result
    # Har route ko apna budget — ek route ki retry dusre ka
    # hissa na khaye (NVIDIA ke 3 model ek hi route-key share
    # karte hain; bina reset teesra model bina call marega).
    _pf.reset_live_call_budget()
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            result = probe(provider, model, env)
    except Exception as exc:  # noqa: BLE001
        return {"provider": provider, "model": model,
                "live": "dead",
                "wajah": f"probe khud fail: {type(exc).__name__}"}
    log = buf.getvalue()
    if log.strip():
        print(log, end="" if log.endswith("\n") else "\n",
              flush=True)
    if isinstance(result, dict) and result.get("status") == "alive":
        return {"provider": provider, "model": model,
                "live": "alive", "http": result.get("http", 200),
                "wajah": "asal call par jawab aaya, verdict parse hua"}
    http, wajah = _wajah_from_probe_log(log)
    return {"provider": provider, "model": model, "live": "dead",
            "http": http or None,
            "wajah": wajah or "asal call fail, wajah log mein nahi"}


def groq_live_check(env, opener=None):
    """Groq text route par sabse chhoti asal call (vision nahi
    hai; script/Chotu ka dimaag hai, isliye haalat chahiye)."""
    model = GROQ_WANTED[0]  # primary 120b hi parkho (Freebuff F6)
    k = _key(env, "GROQ_API_KEY")
    if not k:
        return {"provider": "groq", "model": model, "live": "dead",
                "wajah": "GROQ_API_KEY env mein nahi"}
    data = {"model": model,
            "messages": [{"role": "user", "content": "ping"}],
            "max_tokens": 5, "temperature": 0}
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + k}, method="POST")
    try:
        if opener is not None:
            resp = opener(req, timeout=TIMEOUT)
        else:
            resp = urllib.request.urlopen(req, timeout=TIMEOUT)
        raw = resp.read(65536)
        payload = json.loads(
            bytes(raw).decode("utf-8", "replace")
            if isinstance(raw, (bytes, bytearray)) else str(raw))
        if payload.get("choices"):
            return {"provider": "groq", "model": model,
                    "live": "alive", "http": 200,
                    "wajah": "asal call par jawab aaya"}
        return {"provider": "groq", "model": model, "live": "dead",
                "http": 200,
                "wajah": "HTTP 200 par choices khaali"}
    except Exception as exc:  # noqa: BLE001
        code = getattr(exc, "code", None)
        detail = ""
        try:
            body = exc.read(1024)
            if isinstance(body, (bytes, bytearray)):
                detail = _pf._scrub_main(
                    bytes(body).decode("utf-8", "replace"))
        except Exception:
            detail = ""
        wajah = f"HTTP {code}" if code else type(exc).__name__
        if detail:
            wajah += f" body={detail}"
        return {"provider": "groq", "model": model, "live": "dead",
                "http": code, "wajah": wajah}


def vision_routes(env):
    """Saare vision route kram mein — sab parkhe jayenge,
    pehle zinda par rukna nahi hai."""
    routes = (
        ("gemini", gemini_review_models(env)[0]),
        ("gemini", gemini_review_models(env)[1]),
        ("zhipu", ZHIPU_VISION_MODEL),
        *[("nvidia", m) for m in nvidia_review_models(env)],
        *[("openrouter", m) for m in OPENROUTER_VISION_MODELS],
        ("cloudflare", CLOUDFLARE_VISION_MODEL_DEFAULT),
    )
    seen, unique = set(), []
    for route in routes:
        if route not in seen:
            seen.add(route)
            unique.append(route)
    return tuple(unique)


def health_report(env=None, opener=None, probe=None,
                  live=True):
    """Poori haalat: har provider list-fetch + har route live."""
    env = os.environ if env is None else env
    wanted = wanted_models(env)
    rows = []
    for provider, models in wanted.items():
        names, wajah = fetch_model_names(provider, env,
                                         opener=opener)
        for model in models:
            if names is None:
                rows.append({"provider": provider, "model": model,
                             "list": "unverified",
                             "list_wajah": wajah})
            else:
                rows.append({
                    "provider": provider, "model": model,
                    "list": "ok" if model in names else "missing",
                    "list_wajah": ("" if model in names else
                                   "models-list mein naam nahi — "
                                   "mara/galat model"),
                    "fetched_count": len(names)})
    live_rows = []
    if live:
        for provider, model in vision_routes(env):
            live_rows.append(live_check(provider, model, env,
                                        probe=probe))
        live_rows.append(groq_live_check(env, opener=opener))
    alive = [r for r in live_rows if r.get("live") == "alive"
             and r.get("provider") != "groq"]
    return {"models": rows, "live": live_rows,
            "vision_alive": bool(alive),
            "alive_routes": [f"{r['provider']}:{r['model']}"
                             for r in alive]}


def print_report(report):
    print("=== MODEL HEALTH (run se pehle ki asal haalat) ===",
          flush=True)
    for r in report.get("models") or []:
        line = (f"model-list provider={r['provider']} "
                f"model={r['model']} list={r['list']}")
        if r.get("fetched_count") is not None:
            line += f" fetched={r['fetched_count']}"
        if r.get("list_wajah"):
            line += f" wajah={r['list_wajah']}"
        print(line, flush=True)
    for r in report.get("live") or []:
        line = (f"model-live provider={r['provider']} "
                f"model={r['model']} "
                f"status={'ALIVE' if r.get('live') == 'alive' else 'DEAD'}")
        if r.get("http"):
            line += f" http={r['http']}"
        if r.get("wajah"):
            line += f" wajah={r['wajah']}"
        print(line, flush=True)
    if report.get("vision_alive"):
        print("MODEL HEALTH: vision zinda hai — "
              + ", ".join(report.get("alive_routes") or []),
              flush=True)
    else:
        print("::error::VISION_ROUTE_DEAD: koi vision route zinda "
              "nahi — upar har route ki wajah hai. Generation "
              "chalegi, media banega, par visual review/Approval "
              "gate band rahega.", flush=True)


def main():
    try:
        report = health_report()
    except Exception as exc:  # noqa: BLE001
        print(f"::warning::model-health khud fail "
              f"({type(exc).__name__}) — generation aage badhega")
        return 0
    print_report(report)
    try:
        with open("model-health.json", "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False)
    except OSError:
        pass  # C49:BEST-EFFORT-WRITE
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
