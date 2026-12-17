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
NVIDIA_VISION_MODEL_DEFAULT = "nvidia/nemotron-3.5-super-vl-120b-a12b"
NVIDIA_LLAMA_VISION_MODEL_DEFAULT = "meta/llama-3.2-90b-vision-instruct"
# Zhipu sirf free vision backup; paid model env se bhi kabhi nahi
# (balance $0, no-card niyam) — naam yahan band hai.
ZHIPU_VISION_MODEL = "glm-4.6v-flash"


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
