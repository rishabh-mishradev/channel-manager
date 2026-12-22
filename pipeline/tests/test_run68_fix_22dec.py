import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reel_factory as r
import vision_models as vm

def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: raise SystemExit(1)

scripts = []
for nv in range(3):
    j = {"id": "ramtech-reels-2026-W52-0", "kind": "ramtech",
         "channel": "ramtech", "topic": "cafe QR menu",
         "occupation": "cafe", "service": "QR menu",
         "novelty_variation": nv}
    scripts.append(r.script_lines(j)[0])
check("ramtech retry scripts alag", len({tuple(s) for s in scripts}) == 3)
check("fixed fallback gayab", all(
    "Dukaan hai, website nahi?" not in s for s in scripts))
shared = set(scripts[0]) & set(scripts[1])
check("retry shared line <=1", len(shared) <= 1)

res = [{"provider": "gemini", "model": vm.gemini_review_models({})[0],
        "status": "alive"},
       {"provider": "nvidia", "model": vm.nvidia_review_models({})[0],
        "status": "dead", "http": 429},
       {"provider": "zhipu", "model": vm.ZHIPU_VISION_MODEL,
        "status": "dead", "http": 401}]
routes = vm.active_vision_routes({}, res)
check("alive pehla", routes[0] == "gemini")
check("429 rescue mein", "nvidia" in routes)
check("401 rescue mein nahi", "zhipu-vision" not in routes)

y = open(os.path.join(os.path.dirname(__file__), "..", "..",
         ".github/workflows/nightly.yml"), encoding="utf-8").read()
check("deadline 100", 'GENERATION_DEADLINE_MINUTES: "100"' in y)
check("step 110", "timeout-minutes: 110" in y)
check("schedule band", "schedule:" not in y)
print("ALL PASS")
src = open(os.path.join(os.path.dirname(__file__), "..",
           "reel_factory.py"), encoding="utf-8").read()
check("alive-first sort", "_rank.get(t[0]" in src)
res2 = [{"provider": "cloudflare",
         "model": vm.CLOUDFLARE_VISION_MODEL_DEFAULT, "status": "alive"}]
check("cloudflare alive pehla",
      vm.active_vision_routes({}, res2)[0] == "cloudflare-vision")
