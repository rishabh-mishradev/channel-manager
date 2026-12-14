"""Free image generation router — no card, no paisa.

Routes asal mein implemented (in order) — sirf ye 3:
1. Cloudflare Workers AI FLUX.1 schnell — 10,000 neurons/day free.
   Needs CLOUDFLARE_ACCOUNT_ID + CLOUDFLARE_API_TOKEN env.
   NOTE: schnell par size control NAHI hai, output hamesha 1024x1024
   square — 9:16 reel mein crop/stretch hoga. Asal portrait Zhipu deta hai.
2. Zhipu CogView-3-Flash — free model, 768x1344 asal portrait.
   Needs ZHIPU_API_KEY env (abhi kahin set nahi — local bhi nahi,
   nightly workflow mein bhi nahi tha; 14 Dec jaanch).
3. Pollinations Classic — no key, 576x1024 portrait, 46s throttle.
   13 Dec asal render mein HTTP 402/500 aaya — bharosa mat karo.
OVHcloud SDXL / AI Horde sirf plan the, code mein kabhi bane NAHI.

Keys come from environment / app settings only, never hardcoded.
"""
import base64, json, os, sys, time, urllib.request, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from real_photo_rules import (REAL_LIFE_STYLE, ensure_real_photo_prompt,
                              validate_real_photo_prompt)

_last_pollinations = 0.0

def _post(url, payload, headers=None, timeout=180):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers.get_content_type()

def cloudflare(prompt, w=768, h=1344, seed=42):
    """Asal photo route: FLUX.2 klein-4b (multipart, asal 768x1344
    portrait, schnell se zyada asal chehre/haath). Fail ho toh
    flux-1-schnell steps=8 fallback (square hoga)."""
    acc = os.environ.get("CLOUDFLARE_ACCOUNT_ID") or os.environ.get("CF_ACCOUNT_ID")
    tok = os.environ.get("CLOUDFLARE_API_TOKEN") or os.environ.get("CF_API_TOKEN")
    if not acc or not tok:
        raise RuntimeError("CF keys not set")
    base = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/"
    try:
        boundary = "----channelmanagerphoto"
        body = b""
        for k, v in (("prompt", prompt), ("width", str(w)),
                     ("height", str(h)), ("seed", str(seed))):
            body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                     f'name="{k}"\r\n\r\n{v}\r\n').encode()
        body += f"--{boundary}--\r\n".encode()
        req = urllib.request.Request(
            base + "@cf/black-forest-labs/flux-2-klein-4b", data=body,
            headers={"Authorization": f"Bearer {tok}",
                     "Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=180) as r:
            data = r.read()
        return base64.b64decode(json.loads(data)["result"]["image"])
    except Exception:
        data, _ = _post(base + "@cf/black-forest-labs/flux-1-schnell",
                        {"prompt": prompt, "steps": 8, "seed": seed},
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

def ovh(prompt, w=1024, h=1536, seed=42):
    """OVHcloud AI Endpoints SDXL, anonymous (bina key)."""
    data, _ = _post(
        "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/images/generations",
        {"model": "stable-diffusion-xl-base-v10", "prompt": prompt,
         "n": 1, "size": "1024x1536"})
    d = json.loads(data)["data"][0]
    if d.get("b64_json"):
        return base64.b64decode(d["b64_json"])
    with urllib.request.urlopen(d["url"], timeout=120) as r:
        return r.read()

def pollinations(prompt, w=768, h=1344, seed=42):
    global _last_pollinations
    import urllib.error
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
           + f"?width={w}&height={h}&seed={seed}&model=flux")
    for attempt in range(2):
        wait = 46 - (time.time() - _last_pollinations)
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                data = r.read()
            _last_pollinations = time.time()
            return data
        except urllib.error.HTTPError as e:
            _last_pollinations = time.time()
            if e.code == 402 and attempt == 0:
                # 402 paisa nahi, pacing hai: Retry-After tak ruko
                retry = e.headers.get("Retry-After") if e.headers else None
                time.sleep(min(float(retry) if retry else 46, 90))
                _last_pollinations = 0.0
                continue
            raise

# Sirf ye 2 route asal normal photo dete hain. Pollinations anonymous
# Flux aur OVH SDXL soft/painting-jaisi tasveer dete hain (14 Dec asal
# test) — woh sirf DRAFT hain, unki reel quality gate par rukegi.
PHOTO_QUALITY_ROUTES = {"cloudflare", "zhipu"}
ROUTES = [("cloudflare", cloudflare), ("zhipu", zhipu),
          ("pollinations", pollinations), ("ovh-sdxl", ovh)]

# Ek run mein jo route pakke taur par band hai (key nahi / 401/402/403),
# use har line par dobara try karke samay barbaad mat karo (14 Dec fix).
_dead_routes = set()
_PERMANENT = ("not set", "401", "402", "403", "Payment Required",
              "Unauthorized", "Forbidden")

def _is_image(data):
    """Asal image bytes hai ya error page? JPEG/PNG/WebP magic check.
    Bina iske 5KB+ ka error HTML .jpg bankar cache mein chipak jata tha
    aur PIL par poora render girta tha."""
    return (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n"
            or (data[:4] == b"RIFF" and data[8:12] == b"WEBP"))

def generate(prompt, out_path, seed=42):
    """Try each free route in order; save first success. Returns route name.
    Prompt yahin pakka real-life photo banta hai — caller kuch bhi
    bheje, painting/anime/cartoon maang reject, style hamesha lagega."""
    prompt = ensure_real_photo_prompt(prompt)
    errors = []
    for name, fn in ROUTES:
        if name in _dead_routes:
            errors.append(f"{name}: is run mein band (pehle pakka fail)")
            continue
        try:
            data = fn(prompt, seed=seed)
            if len(data) < 5000 or not _is_image(data):
                raise RuntimeError(f"image nahi aayi ({len(data)} bytes)")
            tmp = out_path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, out_path)  # aadhi file cache mein kabhi nahi
            # route ka saboot saath rakho — cache se uthne par bhi
            # quality gate ko pata rahe photo kis route se aayi thi
            with open(out_path + ".route", "w") as f:
                f.write(name)
            return name
        except Exception as e:
            errors.append(f"{name}: {e}")
            if any(p in str(e) for p in _PERMANENT):
                _dead_routes.add(name)
    raise RuntimeError("all routes failed: " + " | ".join(errors))

PHOTO_STYLE = REAL_LIFE_STYLE

def scene_prompt(line_scene):
    return ensure_real_photo_prompt(line_scene)

if __name__ == "__main__":
    import sys
    print(generate(scene_prompt(sys.argv[1]), sys.argv[2],
                   seed=int(sys.argv[3]) if len(sys.argv) > 3 else 42))
