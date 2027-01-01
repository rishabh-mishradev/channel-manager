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
# 18 Dec 2026 Rishabh aadesh: jo best vision model available ho
# wahi use mein. NVIDIA catalogue (build.nvidia.com, free
# endpoint) se exact ID: Step-5 Preview ~600B/27B active sabse
# bada, phir GLM-5.3-Flash 320B/18B active 1M context, phir
# Nemotron 3.5 Super VL backup. Ek mare toh dusra zinda rahe.
NVIDIA_VISION_MODELS_DEFAULT = (
    "stepfun-ai/step-5-preview",
    "z-ai/glm-5.3-flash",
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
)
NVIDIA_VISION_ROUTES = ("nvidia", "nvidia-glm", "nvidia-nemotron")
NVIDIA_VISION_MODEL_DEFAULT = NVIDIA_VISION_MODELS_DEFAULT[0]
NVIDIA_SECOND_VISION_MODEL_DEFAULT = NVIDIA_VISION_MODELS_DEFAULT[1]
NVIDIA_NEMOTRON_VISION_MODEL_DEFAULT = NVIDIA_VISION_MODELS_DEFAULT[2]
# Purana naam sirf compat ke liye; asal teesra route Nemotron hai.
NVIDIA_LLAMA_VISION_MODEL_DEFAULT = NVIDIA_NEMOTRON_VISION_MODEL_DEFAULT
# Zhipu vision route (purana free backup model) 1 Jan 2027 ko
# models-list se gayab ho gaya tha aur har run warning + dead probe
# de rahi thi. Route chain/preflight se asal mein hata diya gaya
# hai; naam sirf retired-guard (KNOWN_DEAD_MODELS) mein hai taaki
# koi purana env/state use wapas lane par na bheje.
import json
import os

ZHIPU_VISION_MODEL = "zhipu-vision-retired"
ZHIPU_ENDPOINTS = (
    "https://api.z.ai/api/paas/v4/chat/completions",
    "https://open.bigmodel.cn/api/paas/v4/chat/completions",
)
OPENROUTER_VISION_MODELS = (
    "nvidia/nemotron-3.5-super-vl:free",
    "google/gemma-4-31b-it:free",
)
OPENROUTER_RPM_CAP = 20
OPENROUTER_DAY_CAP = 50
_OPENROUTER_CALLS = []
_SESSION_DISABLED = set()
_INVALID_MODELS = set()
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
    # B32: vision model alag env, text GEMINI_MODEL se takkar nahi.
    return (_env_model(env, "GEMINI_VISION_MODEL", None)
            or _env_model(env, "GEMINI_MODEL",
                          GEMINI_REVIEW_MODEL_DEFAULT),
            _env_model(env, "GEMINI_LITE_MODEL",
                       GEMINI_LITE_REVIEW_MODEL_DEFAULT))


def nvidia_review_models(env=None):
    """(best, dusra, nemotron-backup) -- 18 Dec best-first kram.
    Env override: NVIDIA_VISION_MODEL pehla, NVIDIA_SECOND_
    VISION_MODEL dusra, NVIDIA_NEMOTRON_VISION_MODEL teesra;
    purana NVIDIA_LLAMA_VISION_MODEL teesre ka legacy override."""
    third = _env_model(env, "NVIDIA_NEMOTRON_VISION_MODEL", None)
    if third is None:
        third = _env_model(env, "NVIDIA_LLAMA_VISION_MODEL",
                           NVIDIA_NEMOTRON_VISION_MODEL_DEFAULT)
    return (_env_model(env, "NVIDIA_VISION_MODEL",
                       NVIDIA_VISION_MODEL_DEFAULT),
            _env_model(env, "NVIDIA_SECOND_VISION_MODEL",
                       NVIDIA_SECOND_VISION_MODEL_DEFAULT),
            third)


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
    """18 Dec latest order: Gemini -> Zhipu -> NVIDIA ->
    OpenRouter nemotron:free -> OpenRouter gemma:free ->
    Cloudflare emergency (sabse aakhir)."""
    routes = [
        ("gemini", "gemini", gemini_review_models(env)[0]),
        ("gemini-lite", "gemini", gemini_review_models(env)[1]),
        ("nvidia", "nvidia", nvidia_review_models(env)[0]),
        ("nvidia-glm", "nvidia", nvidia_review_models(env)[1]),
        ("nvidia-nemotron", "nvidia", nvidia_review_models(env)[2]),
        ("openrouter-nemotron", "openrouter",
         OPENROUTER_VISION_MODELS[0]),
        ("openrouter-gemma", "openrouter",
         OPENROUTER_VISION_MODELS[1]),
        ("cloudflare-vision", "cloudflare",
         CLOUDFLARE_VISION_MODEL_DEFAULT),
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
    alive_exact = {
        (str(row.get("provider") or "").strip().lower(),
         str(row.get("model") or "").strip())
        for row in results
        if isinstance(row, dict)
        and str(row.get("status") or "").strip().lower() == "alive"
    }
    # Preflight par 503/timeout se mara route transient ho sakta hai
    # (run #63: gemini-3.5 quota 429 ke baad gemini-3.8 503 se dead
    # tha, par demand kam hote hi zinda ho sakta hai). Provider ka
    # koi model alive ho toh aise transient sibling ko chain mein rakho.
    transient_dead = set()
    for row in results:
        if not isinstance(row, dict):
            continue
        st = str(row.get("status") or "").strip().lower()
        if st == "alive":
            continue
        http = _http_code(row)
        wajah = str(row.get("wajah") or "").lower()
        _hard_429 = (http == 429 and any(
            x in wajah for x in ("quota", "billing", "daily limit",
                                 "current quota", "exceeded")))
        if ((isinstance(http, int) and not isinstance(http, bool)
             and http in (408, 500, 502, 503, 504))
                or (isinstance(http, int) and not isinstance(http, bool)
                    and http == 429 and not _hard_429)
                or any(x in wajah for x in
                       ("503", "502", "504", "high demand",
                        "timeout", "timed out", "temporarily"))):
            transient_dead.add((
                str(row.get("provider") or "").strip().lower(),
                str(row.get("model") or "").strip()))
    # 4th trial C1: groq jaisa non-vision provider alive ho toh
    # chain khaali ho jati thi. Sirf vision provider ginno.
    alive = alive & {"gemini", "zhipu", "nvidia", "openrouter",
                     "cloudflare"}
    if alive:
        # Run #50 jad: pehla zinda route milte hi chain ek route par
        # sikud jati thi -- Gemini+Cloudflare dono zinda hon toh bhi
        # Cloudflare dusri raay kabhi chalti hi nahi thi, ek model
        # ka false-negative poori reel blocked kar deta tha. Ab
        # saare zinda route kram mein rahenge, producer negative
        # par dusri raay lega.
        exact = [route for route, provider, model in routes
                 if ((provider, model) in alive_exact
                     or (provider, model) in transient_dead)]
        # 1 Jan 2027: preflight-jinda route pehle, transient-dead
        # rescue baad mein. Run97: nvidia ke 3 timeout route exact
        # mein pehle aane se route-call cap 4 kha gaye aur jinda
        # cloudflare-vision tak baari hi nahi pahunchi.
        _pm_by_route = {route: (provider, model)
                        for route, provider, model in routes}
        exact = sorted(exact,
                       key=lambda r: 0 if _pm_by_route.get(r)
                       in alive_exact else 1)
        if exact:
            # Rescue = baaki ZINDA route (dusri raay / fail par
            # agla), mare route nahi. Preflight har route ko live
            # probe karta hai, isliye jo alive nahi woh abhi mara
            # sabit hai -- use chain mein rakhna har line par
            # timeout/quota barbaad karta hai aur route-call cap
            # kha kar asal zinda backup tak pahunchne nahi deta.
            # Run68 jad: ek alive route poora run kha gaya, snap
            # ke baad woh mara toh editing ki har line missing --
            # rescue route bulaya hi nahi gaya. Ab exact ke baad
            # rescue: hard-dead (401/403/404/410/missing) chhodkar
            # baaki sab. Producer route-call cap 4 barkarar hai,
            # isliye samay/quota deewar nahi tootegi.
            # Run #74b: zhipu/cloudflare/openrouter live-call se
            # parkhe jate hain — sirf models-list missing unhe
            # hard-dead nahi banata (401/403/404/410 live fail
            # par hi hard-dead). Taaki kam se kam do alag vision
            # provider rescue ke liye zinda reh sakein.
            _live_tested = {"zhipu", "cloudflare", "openrouter"}
            hard = {(str(r.get("provider") or "").strip().lower(),
                     str(r.get("model") or "").strip())
                    for r in results if isinstance(r, dict)
                    and (_http_code(r) in (401, 403, 404, 410)
                         or (str(r.get("status") or "").strip().lower()
                             == "missing"
                             and str(r.get("provider") or "").strip().lower()
                             not in _live_tested))}
            # Run #81 P0-2: models-list missing + live probe dead
            # (transient 5xx/429-rate nahi) = MODEL_DEAD pakka —
            # rescue mein wapas ghuskar route-call cap nahi khayega.
            # Sirf missing (live saboot nahi) par purana rescue
            # barkarar hai; live alive ho toh exact jeetega.
            _dead_exact = {
                (str(r.get("provider") or "").strip().lower(),
                 str(r.get("model") or "").strip())
                for r in results if isinstance(r, dict)
                and str(r.get("status") or "").strip().lower()
                == "dead"}
            hard |= {pm for pm in (missing & _dead_exact)
                     if pm not in alive_exact
                     and pm not in transient_dead}
            # Run #81/#82: known-dead naam (retired) live
            # list mein missing hai — rescue mein ghuskar har
            # line par route-call cap khata tha, asal backup
            # (cloudflare) tak pahunch hi nahi hoti thi. Live
            # alive saboot aaye tabhi wapas aayega.
            hard |= {pm for pm in (missing & KNOWN_DEAD_MODELS)
                     if pm not in alive_exact}
            # 401/403 provider-level hai (key mari) — teeno
            # sibling bahar, sirf probe hua model nahi.
            _auth_dead = {p for (p, _m) in hard
                          if any(_http_code(r) in (401, 403)
                                 for r in results
                                 if isinstance(r, dict)
                                 and str(r.get("provider") or "")
                                 .strip().lower() == p)}
            hard |= {(provider, model)
                     for _route, provider, model in routes
                     if provider in _auth_dead}
            hard -= alive_exact
            rescue = [route for route, provider, model in routes
                      if route not in exact
                      and (provider, model) not in hard]
            return exact + rescue
        by_provider = [route for route, provider, model in routes
                       if provider in alive]
        if by_provider:
            # Provider zinda hai par model naam mel nahi khata
            # (env override badla hoga) -- sirf usi provider ke
            # route rescue mein, baaki mare provider nahi.
            return by_provider
        # Koi vision route alive sabit nahi — poori chain try
        # karo, gate fail-closed rahega (khaali chain = pakka fail).
        alive = set()
    active = []
    for route, provider, model in routes:
        # Preflight par koi provider alive nahi aur models-list
        # missing hai -> drop (test_fourth_run_sudhra_18dec contract).
        # Jab kam se kam ek provider alive ho, upar rescue branch
        # zhipu/cloudflare/openrouter ko live-call ke liye rakhta hai.
        if (provider, model) in missing:
            continue
        if any(_http_code(r) in (401, 403, 404, 410)
               for r in results if isinstance(r, dict)
               and str(r.get("provider") or "").strip().lower()
               == provider
               and str(r.get("model") or "").strip() == model):
            continue  # hard-dead, koi alive na ho tab bhi bahar
        if provider in ("zhipu", "cloudflare", "openrouter"):
            if (provider in alive or not results
                    or (provider, model) in transient_dead):
                active.append(route)
            continue
        active.append(route)
    return active


def is_model_missing_in_preflight(provider, model, preflight_results=None,
                                  env=None):
    """True jab model-preflight.json mein provider+model missing ho."""
    p = str(provider or "").strip().lower()
    m = str(model or "").strip()
    if not p or not m:
        return False
    results = _load_preflight_results(preflight_results, env)
    for row in results:
        if not isinstance(row, dict):
            continue
        if (str(row.get("provider") or "").strip().lower() == p
                and str(row.get("model") or "").strip() == m
                and str(row.get("status") or "").strip().lower()
                == "missing"):
            return True
    return False


# Run #81 P0-2 (25 Dec 2026): ye model live models-list mein
# nahi mile; replacement live verify nahi hua, isliye naam
# andaze se badalna band hai. Lane tabhi chalegi jab preflight
# live probe use alive sabit kare — warna MODEL_DEAD/VISION_DEAD
# wajah ke saath band, backup route chalega, chup-chaap fail nahi.
def _http_code(row):
    """Row ka http int mein — purani json ki string "403" bhi."""
    v = row.get("http") if isinstance(row, dict) else None
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str) and v.strip().isdigit():
        return int(v.strip())
    return None


KNOWN_DEAD_MODELS = {
    ("agnes", "agnes-video-retired"),
    ("zhipu", ZHIPU_VISION_MODEL),
}


def model_dead(provider, model, preflight_results=None, env=None):
    """MODEL_DEAD pakka hai kya (pure, preflight rows par).

    Sach tabhi: (a) live probe dead + models-list missing, ya
    (b) hard HTTP 401/403/404/410, ya (c) known-dead naam aur
    preflight mein missing — aur koi live alive saboot na ho.
    Sirf models-list missing akela dead nahi (live probe jeetega);
    preflight saboot hi na ho toh known-dead naam bhi dead nahi
    ghoshit hoga (anjaan ko mara bolna jhooth hoga)."""
    p = str(provider or "").strip().lower()
    m = str(model or "").strip()
    if not p or not m:
        return False
    results = _load_preflight_results(preflight_results, env)
    statuses = set()
    hard_http = False
    for row in results:
        if not isinstance(row, dict):
            continue
        if (str(row.get("provider") or "").strip().lower() != p
                or str(row.get("model") or "").strip() != m):
            continue
        statuses.add(str(row.get("status") or "").strip().lower())
        if _http_code(row) in (401, 403, 404, 410):
            hard_http = True
    if "alive" in statuses:
        return False
    if hard_http:
        return True
    if "missing" in statuses and "dead" in statuses:
        return True
    return (p, m) in KNOWN_DEAD_MODELS and "missing" in statuses


def lane_band(provider, model, preflight_results=None, env=None):
    """Lane chalegi ya band (run #81/#82).

    Known-dead naam par live alive saboot hi lane kholega —
    preflight file na ho tab bhi mara model quota nahi khayega,
    backup route chalega. Naya/anjaan model naam band nahi hoga
    (env se verified replacement aate hi lane khul jayegi)."""
    p = str(provider or "").strip().lower()
    m = str(model or "").strip()
    if (p, m) not in KNOWN_DEAD_MODELS:
        return False
    results = _load_preflight_results(preflight_results, env)
    _list_ok = _dead = False
    for row in results:
        if not (isinstance(row, dict)
                and str(row.get("provider") or "").strip().lower() == p
                and str(row.get("model") or "").strip() == m):
            continue
        _st = str(row.get("status") or "").strip().lower()
        if _st == "alive":
            return False
        if _st == "ok":
            _list_ok = True
        if _st in ("dead", "missing") or _http_code(row) in (
                401, 403, 404, 410):
            _dead = True
    # Model list mein wapas aaya aur dead saboot nahi — ek asal
    # attempt ka raasta khula (warna lane hamesha band rehti,
    # live probe agnes-video ka hai hi nahi). Guess nahi hai.
    if _list_ok and not _dead:
        return False
    return True


def vision_chain_names(env=None):
    return [
        gemini_review_models(env)[0],
        gemini_review_models(env)[1],
        *nvidia_review_models(env),
        OPENROUTER_VISION_MODELS[0],
        OPENROUTER_VISION_MODELS[1],
        CLOUDFLARE_VISION_MODEL_DEFAULT,
    ]


def reset_openrouter_budget():
    _OPENROUTER_CALLS.clear()
    return 0


def openrouter_allow(now=None):
    """20 RPM + 50/day — saare free model milakar ek budget."""
    import time as _time
    now = _time.time() if now is None else now
    recent = [t for t in _OPENROUTER_CALLS if now - t < 60]
    day = [t for t in _OPENROUTER_CALLS if now - t < 86400]
    return len(recent) < OPENROUTER_RPM_CAP and \
        len(day) < OPENROUTER_DAY_CAP


def openrouter_record(now=None):
    import time as _time
    now = _time.time() if now is None else now
    _OPENROUTER_CALLS.append(now)
    return len(_OPENROUTER_CALLS)


def reset_route_registry():
    _SESSION_DISABLED.clear()
    _INVALID_MODELS.clear()
    _QUOTA_EXHAUSTED.clear()
    return 0


_QUOTA_EXHAUSTED = set()


def mark_route_quota_exhausted(provider, model):
    """Provider ka daily/plan quota 429 is run mein khatm — route
    dobara call mat karo (har line/attempt par 429 dohrana time
    aur quota dono barbaad karta hai)."""
    p = str(provider or "").strip().lower()
    m = str(model or "").strip()
    if p and m:
        _QUOTA_EXHAUSTED.add((p, m))
    return 1


def route_quota_exhausted(provider, model):
    return (str(provider or "").strip().lower(),
            str(model or "").strip()) in _QUOTA_EXHAUSTED


def mark_route_error(provider, model, code):
    """402 = provider session band; 404 = model invalid;
    429 = ek backoff retry, phir route band (caller karega)."""
    provider = str(provider or "").strip().lower()
    if code == 402:
        _SESSION_DISABLED.add(provider)
        return "session_disabled"
    if code in (404, 410):
        _INVALID_MODELS.add((provider, str(model or "")))
        return "invalid_model"
    if code == 429:
        return "backoff_retry"
    if code in (401, 403):
        _SESSION_DISABLED.add(provider)
        return "session_disabled"
    return "transient"


def route_blocked(provider, model):
    provider = str(provider or "").strip().lower()
    return provider in _SESSION_DISABLED or \
        (provider, str(model or "")) in _INVALID_MODELS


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
            pass  # C49:OPTIONAL-IMPORT
    return _CLOUDFLARE_VISION_COUNT


def reset_cloudflare_vision_count():
    global _CLOUDFLARE_VISION_COUNT
    _CLOUDFLARE_VISION_COUNT = 0
    return 0
