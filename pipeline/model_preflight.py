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
import urllib.error
import urllib.request

try:
    from vision_models import (ZHIPU_VISION_MODEL,
                               gemini_review_models,
                               nvidia_review_models)
except ImportError:  # package-style import par bhi chale
    from pipeline.vision_models import (ZHIPU_VISION_MODEL,
                                        gemini_review_models,
                                        nvidia_review_models)

TIMEOUT = 10


def extract_names(provider, payload):
    """Provider models-list jawab se model naam ki list (pure)."""
    names = []
    if not isinstance(payload, dict):
        return names
    if provider == "gemini":
        for m in payload.get("models") or []:
            if isinstance(m, dict) and isinstance(m.get("name"), str):
                names.append(m["name"].removeprefix("models/"))
    elif provider in ("nvidia", "groq", "zhipu"):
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
    try:
        payload = _get_json(url, headers)
    except Exception as exc:  # noqa: BLE001 - preflight kabhi na roke
        code = getattr(exc, "code", None)
        wajah = f"HTTP {code}" if code else type(exc).__name__
        return [{"provider": provider, "model": w,
                 "status": "unverified", "wajah": wajah}
                for w in wanted]
    return check_names(provider, wanted,
                       extract_names(provider, payload))


def run(env=None):
    env = os.environ if env is None else env
    results = []

    def key(name):
        return str(env.get(name) or "").strip()

    # Model naam vision_models se — wahi jo chain asal mein
    # bulayegi (17 Dec Copilot finding 5, ek hi source).
    gemini_wanted = list(gemini_review_models(env))
    if key("GEMINI_API_KEY"):
        results += _check(
            "gemini", gemini_wanted,
            "https://generativelanguage.googleapis.com/v1beta/models",
            {"x-goog-api-key": key("GEMINI_API_KEY")})
    else:
        results += [{"provider": "gemini", "model": w,
                     "status": "unverified", "wajah": "key nahi"}
                    for w in gemini_wanted]

    nvidia_wanted = list(nvidia_review_models(env))
    if key("NVIDIA_API_KEY"):
        results += _check(
            "nvidia", nvidia_wanted,
            "https://integrate.api.nvidia.com/v1/models",
            {"Authorization": "Bearer " + key("NVIDIA_API_KEY")})
    else:
        results += [{"provider": "nvidia", "model": w,
                     "status": "unverified", "wajah": "key nahi"}
                    for w in nvidia_wanted]

    groq_wanted = ["whisper-large-v3-turbo", "whisper-large-v3",
                   "openai/gpt-oss-120b"]
    if key("GROQ_API_KEY"):
        results += _check(
            "groq", groq_wanted,
            "https://api.groq.com/openai/v1/models",
            {"Authorization": "Bearer " + key("GROQ_API_KEY")})
    else:
        results += [{"provider": "groq", "model": w,
                     "status": "unverified", "wajah": "key nahi"}
                    for w in groq_wanted]

    cf_wanted = ["@cf/black-forest-labs/flux-2-klein-4b",
                 "@cf/black-forest-labs/flux-1-schnell"]
    _cf_token = key("CLOUDFLARE_API_TOKEN")
    if key("CLOUDFLARE_ACCOUNT_ID") and _cf_token:
        results += _check(
            "cloudflare", cf_wanted,
            "https://api.cloudflare.com/client/v4/accounts/"
            + key("CLOUDFLARE_ACCOUNT_ID")
            + "/ai/models/search?per_page=100",
            {"Authorization": "Bearer " + _cf_token})
    else:
        results += [{"provider": "cloudflare", "model": w,
                     "status": "unverified", "wajah": "key nahi"}
                    for w in cf_wanted]

    # Zhipu photo route nahi hai (17 Dec faisla: photo sirf
    # Cloudflare) — sirf free vision backup glm-4.6v-flash.
    # Models-list asal jaanch: key galat/mara model pehle dikhe,
    # par preflight run kabhi nahi rokta (unverified + wajah).
    _zhipu_key = key("ZHIPU_API_KEY")
    if _zhipu_key:
        results += _check(
            "zhipu", [ZHIPU_VISION_MODEL],
            "https://api.z.ai/api/paas/v4/models",
            {"Authorization": "Bearer " + _zhipu_key})
    else:
        results.append({
            "provider": "zhipu", "model": ZHIPU_VISION_MODEL,
            "status": "unverified",
            "wajah": "key nahi — Zhipu vision backup band, "
                     "Gemini/NVIDIA chalenge"})
    return results


def main():
    try:
        results = run()
    except Exception as exc:  # noqa: BLE001
        print(f"::warning::model-preflight khud fail "
              f"({type(exc).__name__}) — generation aage badhega")
        return 0
    for r in results:
        line = (f"model-preflight: {r['provider']} {r['model']} "
                f"{r['status'].upper()}")
        if r.get("wajah"):
            line += f" ({r['wajah']})"
        print(line)
        if r["status"] == "missing":
            print(f"::warning::mara/galat model pehle pakda gaya: "
                  f"{r['provider']} {r['model']} models-list mein "
                  f"nahi hai — ye route generation mein fail hoga, "
                  f"fallback chalega")
    try:
        with open("model-preflight.json", "w", encoding="utf-8") as fh:
            json.dump({"results": results}, fh, ensure_ascii=False)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
