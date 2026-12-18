"""Visual review model naam ka EK hi source of truth (17 Dec
Copilot finding 5): preflight jin model ko check kare, chain asal
mein wahi bulaye. Pehle preflight GEMINI_LITE_MODEL /
NVIDIA_LLAMA_VISION_MODEL override check karta tha par chain
hard-coded fallback bulati thi — override par preflight jhootha
sach bol sakta tha. Ab reel_factory chain aur model_preflight
dono yahi se model lete hain. Halka module hai (koi bhaari
import nahi) taaki preflight bina render deps ke chale.
"""

GEMINI_REVIEW_MODEL_DEFAULT = "gemini-3.5-flash-lite"
GEMINI_LITE_REVIEW_MODEL_DEFAULT = "gemini-3.8-flash"
GEMINI_JUDGE_REVIEW_MODEL_DEFAULT = "gemini-4-hydrogen"
GEMINI_DAILY_REVIEW_MODEL_DEFAULT = "gemini-3.5-flash-lite"
CLOUDFLARE_VISION_MODEL_DEFAULT = "@cf/meta/llama-3.2-11b-vision-instruct"
NVIDIA_VISION_MODEL_DEFAULT = "nvidia/nemotron-3.5-super-vl-120b-a12b"
NVIDIA_LLAMA_VISION_MODEL_DEFAULT = "nvidia/nemotron-nano-12b-v2-vl"
# Zhipu sirf free vision backup; paid model env se bhi kabhi nahi
# (balance $0, no-card niyam) — naam yahan band hai.
import json
import os

ZHIPU_VISION_MODEL = "glm-4.6v-flash"
VISION_PREFLIGHT_TIMEOUT_SECONDS = 15
VISION_CLOUDFLARE_DEFAULT_CAP = 25
_CLOUDFLARE_VISION_COUNT = 0


def _env_model(env, name, default):
    try:
        value = env.get(name) if env is not None else None
    except Exception:
        value = None
    if isinstance(value, str) and value.strip():
        return value.strip()
    return default


def gemini_review_models(env=None):
    """(primary, lite) — chain ke dono Gemini route ke model."""
    return (_env_model(env, "GEMINI_MODEL",
                       GEMINI_REVIEW_MODEL_DEFAULT),
            _env_model(env, "GEMINI_LITE_MODEL",
                       GEMINI_LITE_REVIEW_MODEL_DEFAULT))


def nvidia_review_models(env=None):
    """(nemotron, llama) — chain ke dono NVIDIA route ke model."""
    return (_env_model(env, "NVIDIA_VISION_MODEL",
                       NVIDIA_VISION_MODEL_DEFAULT),
            _env_model(env, "NVIDIA_LLAMA_VISION_MODEL",
                       NVIDIA_LLAMA_VISION_MODEL_DEFAULT))


def _load_preflight_results(preflight_results=None, env=None):
    if isinstance(preflight_results, list):
        return preflight_results
    try:
        path = None
        if isinstance(env, dict):
            path = env.get("MODEL_PREFLIGHT_PATH")
        if not isinstance(path, str) or not path.strip():
            path = os.environ.get("MODEL_PREFLIGHT_PATH")
        if not isinstance(path, str) or not path.strip():
            path = os.path.join(os.getcwd(), "model-preflight.json")
        if not os.path.isfile(path):
            return []
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data.get("results") if isinstance(data, dict) \
            and isinstance(data.get("results"), list) else []
    except Exception:
        return []


def active_vision_routes(env=None, preflight_results=None):
    """Muse 18 Dec order: Gemini -> Zhipu -> Cloudflare -> NVIDIA."""
    routes = [
        ("gemini", "gemini", gemini_review_models(env)[0]),
        ("zhipu-vision", "zhipu", ZHIPU_VISION_MODEL),
        ("cloudflare-vision", "cloudflare",
         CLOUDFLARE_VISION_MODEL_DEFAULT),
        ("nvidia", "nvidia", nvidia_review_models(env)[0]),
    ]
    results = _load_preflight_results(preflight_results, env)
    missing = {
        (str(row.get("provider") or "").strip().lower(),
         str(row.get("model") or "").strip())
        for row in results
        if isinstance(row, dict)
        and str(row.get("status") or "").strip().lower() == "missing"
    }
    alive = {
        str(row.get("provider") or "").strip().lower()
        for row in results
        if isinstance(row, dict)
        and str(row.get("status") or "").strip().lower() == "alive"
    }
    if alive:
        for route, provider, model in routes:
            if provider in alive:
                return [route]
        return []
    active = []
    for route, provider, model in routes:
        # Muse: Zhipu/Cloudflare are live-call tested; models-list
        # missing is not a dead verdict for these routes.
        if provider in ("zhipu", "cloudflare"):
            if provider in alive or not preflight_results:
                active.append(route)
            continue
        if (provider, model) in missing:
            continue
        active.append(route)
    return active


def vision_chain_names(env=None):
    return [
        gemini_review_models(env)[0],
        ZHIPU_VISION_MODEL,
        CLOUDFLARE_VISION_MODEL_DEFAULT,
        nvidia_review_models(env)[0],
    ]


def cloudflare_vision_call_limit(env=None):
    raw = env.get("VISION_CLOUDFLARE_MAX_CALLS") if isinstance(
        env, dict) else None
    if raw is None:
        return VISION_CLOUDFLARE_DEFAULT_CAP
    if isinstance(raw, bool):
        return VISION_CLOUDFLARE_DEFAULT_CAP
    try:
        value = int(raw)
        return value if value >= 0 else VISION_CLOUDFLARE_DEFAULT_CAP
    except Exception:
        return VISION_CLOUDFLARE_DEFAULT_CAP


def cloudflare_vision_allow(current, cap):
    if isinstance(current, bool) or not isinstance(current, int):
        return False
    if isinstance(cap, bool) or not isinstance(cap, int) or cap < 0:
        return False
    return current < cap


def cloudflare_vision_count():
    return _CLOUDFLARE_VISION_COUNT


def increment_cloudflare_vision_count(status="called", env=None):
    global _CLOUDFLARE_VISION_COUNT
    _CLOUDFLARE_VISION_COUNT += 1
    log_path = env.get("VISION_CLOUDFLARE_LOG") if isinstance(
        env, dict) else None
    if isinstance(log_path, str) and log_path.strip():
        try:
            import datetime
            with open(log_path, "a", encoding="utf-8") as handle:
                handle.write(
                    json.dumps({
                        "timestamp": datetime.datetime.now(
                            datetime.timezone.utc).isoformat(),
                        "route": "cloudflare-vision",
                        "status": str(status),
                        "vision_cloudflare_count":
                            _CLOUDFLARE_VISION_COUNT,
                    }, ensure_ascii=False) + "\n")
        except Exception:
            pass
    return _CLOUDFLARE_VISION_COUNT


def reset_cloudflare_vision_count():
    global _CLOUDFLARE_VISION_COUNT
    _CLOUDFLARE_VISION_COUNT = 0
    return 0
