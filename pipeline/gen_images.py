"""Free image generation router — no card, no paisa.

Routes (in order):
1. Cloudflare Workers AI FLUX.1 schnell — 10,000 neurons/day free
   (~170 images/day at 1024x1024). Needs CLOUDFLARE_ACCOUNT_ID + CLOUDFLARE_API_TOKEN env.
2. Zhipu CogView-3-Flash — free model, concurrency-limited.
   Needs ZHIPU_API_KEY env.
3. OVHcloud SDXL anonymous — 2 req/min per IP, retires 2027-02-10.
4. Pollinations Classic — no key, 1 image / 45s per IP, small logo,
   max 768x768 pixel area. Backup only.
5. AI Horde — anonymous key, volunteer queue, slow. Last resort.

Keys come from environment / app settings only, never hardcoded.
"""
import base64, json, os, time, urllib.request, urllib.parse

_last_pollinations = 0.0

def _post(url, payload, headers=None, timeout=180):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers.get_content_type()

def cloudflare(prompt, w=768, h=1344, seed=42):
    acc = os.environ.get("CLOUDFLARE_ACCOUNT_ID") or os.environ.get("CF_ACCOUNT_ID")
    tok = os.environ.get("CLOUDFLARE_API_TOKEN") or os.environ.get("CF_API_TOKEN")
    if not acc or not tok:
        raise RuntimeError("CF keys not set")
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    data, _ = _post(url, {"prompt": prompt, "steps": 4, "seed": seed},
                    {"Authorization": f"Bearer {tok}"})
    return base64.b64decode(json.loads(data)["result"]["image"])

def zhipu(prompt, w=768, h=1344, seed=42):
    key = os.environ.get("ZHIPU_API_KEY")
    if not key:
        raise RuntimeError("ZHIPU_API_KEY not set")
    data, _ = _post("https://open.bigmodel.cn/api/paas/v4/images/generations",
        {"model": "cogview-3-flash", "prompt": prompt, "size": f"{w}x{h}"},
        {"Authorization": f"Bearer {key}"})
    img_url = json.loads(data)["data"][0]["url"]
    with urllib.request.urlopen(img_url, timeout=120) as r:
        return r.read()

def pollinations(prompt, w=576, h=1024, seed=42):
    global _last_pollinations
    wait = 46 - (time.time() - _last_pollinations)
    if wait > 0:
        time.sleep(wait)
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
           + f"?width={w}&height={h}&seed={seed}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = r.read()
    _last_pollinations = time.time()
    return data

ROUTES = [("cloudflare", cloudflare), ("zhipu", zhipu), ("pollinations", pollinations)]

def generate(prompt, out_path, seed=42):
    """Try each free route in order; save first success. Returns route name."""
    errors = []
    for name, fn in ROUTES:
        try:
            data = fn(prompt, seed=seed)
            if len(data) < 5000:
                raise RuntimeError("too small")
            with open(out_path, "wb") as f:
                f.write(data)
            return name
        except Exception as e:
            errors.append(f"{name}: {e}")
    raise RuntimeError("all routes failed: " + " | ".join(errors))

PAINTING_STYLE = ("hand-painted Indian watercolor storybook illustration, "
    "deep blue and warm golden palette, soft brush strokes, "
    "same art style throughout, vertical composition, no text, no watermark")

def scene_prompt(line_scene):
    return f"{line_scene}, {PAINTING_STYLE}"

if __name__ == "__main__":
    import sys
    print(generate(scene_prompt(sys.argv[1]), sys.argv[2],
                   seed=int(sys.argv[3]) if len(sys.argv) > 3 else 42))
