"""Run #81 P0-2/P0-3 (25 Dec 2026): dead model, preflight-summary,
package verdict — asal vyavhaar test, source-grep nahi.

1) MODEL_DEAD: known-dead naam preflight missing par dead, live
   alive saboot par dead nahi, saboot na ho toh dead ghoshit nahi.
2) Vision rescue: missing+live-dead route cap nahi khayega;
   sirf missing par rescue barkarar; live alive exact jeetega.
3) Agnes video dead lane quota cap khaye bina MODEL_DEAD fail.
4) preflight-summary line mein quota ank + kaggle key haan/na.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import vision_models as vm  # noqa: E402
import model_preflight as mp  # noqa: E402

_fails = []


def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name
          + ("" if cond else f" :: {extra!r}"))
    if not cond:
        _fails.append(name)


# 1) MODEL_DEAD classification
_missing = [{"provider": "agnes", "model": "agnes-video-retired",
             "status": "missing"}]
chk("1a known-dead + missing = MODEL_DEAD",
    vm.model_dead("agnes", "agnes-video-retired", _missing) is True)
chk("1b saboot nahi = dead ghoshit nahi",
    vm.model_dead("agnes", "agnes-video-retired", []) is False)
_alive = _missing + [{"provider": "agnes",
                      "model": "agnes-video-retired",
                      "status": "alive"}]
chk("1c live alive saboot dead ko hara dega",
    vm.model_dead("agnes", "agnes-video-retired", _alive) is False)
chk("1d sirf missing, known-dead nahi = dead nahi",
    vm.model_dead("gemini", "koi-model",
                  [{"provider": "gemini", "model": "koi-model",
                    "status": "missing"}]) is False)
chk("1e missing + live dead = dead",
    vm.model_dead("gemini", "koi-model",
                  [{"provider": "gemini", "model": "koi-model",
                    "status": "missing"},
                   {"provider": "gemini", "model": "koi-model",
                    "status": "dead", "http": 500}]) is True)
chk("1f hard HTTP 404 = dead",
    vm.model_dead("zhipu", vm.ZHIPU_VISION_MODEL,
                  [{"provider": "zhipu",
                    "model": vm.ZHIPU_VISION_MODEL,
                    "status": "dead", "http": 404}]) is True)

# 2) Vision rescue
_gem = vm.gemini_review_models()[0]
_rows_dead = [
    {"provider": "gemini", "model": _gem, "status": "alive"},
    {"provider": "zhipu", "model": vm.ZHIPU_VISION_MODEL,
     "status": "missing"},
    {"provider": "zhipu", "model": vm.ZHIPU_VISION_MODEL,
     "status": "dead", "http": 400},
]
chk("2a missing+live-dead zhipu rescue mein nahi",
    "zhipu-vision" not in vm.active_vision_routes(
        preflight_results=_rows_dead),
    vm.active_vision_routes(preflight_results=_rows_dead))
_rows_missing_only = _rows_dead[:2]
chk("2b known-dead missing rescue mein nahi (run82)",
    "zhipu-vision" not in vm.active_vision_routes(
        preflight_results=_rows_missing_only))
_rows_alive = _rows_dead + [
    {"provider": "zhipu", "model": vm.ZHIPU_VISION_MODEL,
     "status": "alive"}]
chk("2c retired zhipu route alive row par bhi chain mein nahi",
    "zhipu-vision" not in vm.active_vision_routes(
        preflight_results=_rows_alive))

# 3) Agnes video dead lane cap nahi khayegi
import json  # noqa: E402
import tempfile  # noqa: E402

os.environ.setdefault("AGNES_VIDEO_MODEL",
                      "agnes-video-retired")
import agnes_video as av  # noqa: E402

with tempfile.TemporaryDirectory() as _td:
    _pf = os.path.join(_td, "model-preflight.json")
    with open(_pf, "w", encoding="utf-8") as _fh:
        json.dump({"results": _missing}, _fh)
    _old = os.environ.get("MODEL_PREFLIGHT_PATH")
    os.environ["MODEL_PREFLIGHT_PATH"] = _pf
    _before = av._VIDEO_CALLS[0]
    try:
        av.generate_video("ek scene", _post=lambda *a, **k: None)
        chk("3a dead lane MODEL_DEAD fail", False, "raise nahi hua")
    except RuntimeError as _exc:
        chk("3a dead lane MODEL_DEAD fail",
            "lane band" in str(_exc), str(_exc))
    finally:
        if _old is None:
            os.environ.pop("MODEL_PREFLIGHT_PATH", None)
        else:
            os.environ["MODEL_PREFLIGHT_PATH"] = _old
    chk("3b dead lane ne quota cap nahi khaya",
        av._VIDEO_CALLS[0] == _before,
        (av._VIDEO_CALLS[0], _before))


# 4) preflight-summary quota line
os.environ["KAGGLE_USERNAME"] = "u"
os.environ["KAGGLE_KEY"] = "k"
_line = mp._route_plan_line([
    {"provider": "gemini", "model": _gem, "status": "alive"},
    {"provider": "cloudflare",
     "model": "@cf/black-forest-labs/flux-2-klein-4b",
     "status": "ok"},
    {"provider": "agnes", "model": "agnes-video-retired",
     "status": "missing"},
])
chk("4a summary line quota + dead model + kaggle haan",
    _line.startswith("preflight-summary: vision_alive=true")
    and "cf_neurons=2400/10000" in _line
    and "reset=05:30-IST" in _line
    and "kaggle_key=hai" in _line
    and "agnes:agnes-video-retired" in _line, _line)
os.environ.pop("KAGGLE_USERNAME", None)
os.environ.pop("KAGGLE_KEY", None)

print(f"\n{12 - len(_fails)}/12 pass" if not _fails
      else f"\nFAIL: {_fails}")
raise SystemExit(1 if _fails else 0)
