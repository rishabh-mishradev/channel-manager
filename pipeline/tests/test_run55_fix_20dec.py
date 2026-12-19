"""Run #55 jad-fix 20 Dec 2026 — 14 novelty conflict, snap photo,
FrameWala render, legacy signature. Network bilkul nahi.
Chalao: python3 pipeline/tests/test_run55_fix_20dec.py"""
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gen_images
import novelty_integration as ni
import novelty_registry as nr

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

# 1) Agnes 429 cooldown: dead-marked Agnes ruk kar try hoga,
#    turant skip karke fail nahi.
_orig_agnes = gen_images.agnes
_orig_cf = gen_images.cloudflare
_orig_sleep = time.sleep
sleeps = []
gen_images.time.sleep = lambda s: sleeps.append(s)
try:
    from PIL import Image
    import io, random
    def _photo_bytes():
        im = Image.new("RGB", (736, 1312))
        px = im.load()
        rnd = random.Random(7)
        for y in range(0, 1312, 4):
            for x in range(0, 736, 4):
                c = (rnd.randint(60, 200), rnd.randint(60, 180),
                     rnd.randint(60, 160))
                for dy in range(4):
                    for dx in range(4):
                        px[x + dx, y + dy] = c
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=90)
        return buf.getvalue()
    _data = _photo_bytes()
    gen_images.agnes = lambda prompt, seed=0, **kw: _data
    def _cf_dead(prompt, seed=0, **kw):
        raise RuntimeError("cloudflare HTTP 429 quota neuron")
    gen_images.cloudflare = _cf_dead
    gen_images._KNOWN_ROUTE_FNS["agnes"] = gen_images.agnes
    gen_images._KNOWN_ROUTE_FNS["cloudflare"] = gen_images.cloudflare
    _orig_routes = gen_images.ROUTES
    gen_images.ROUTES = [("cloudflare", gen_images.cloudflare),
                         ("agnes", gen_images.agnes)]
    gen_images._dead_routes["agnes"] = time.time() - 60
    gen_images._dead_route_ttls["agnes"] = 65
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "p.jpg")
        route = gen_images.generate(
            "a young Indian man at a tea stall at dawn", out, seed=3)
        chk("1 Agnes cooldown ruk kar photo bani", route == "agnes"
            and os.path.getsize(out) > 0 and sleeps)
finally:
    gen_images.ROUTES = _orig_routes
    gen_images.agnes = _orig_agnes
    gen_images.cloudflare = _orig_cf
    gen_images._KNOWN_ROUTE_FNS["agnes"] = _orig_agnes
    gen_images._KNOWN_ROUTE_FNS["cloudflare"] = _orig_cf
    gen_images.time.sleep = _orig_sleep
    gen_images._dead_routes.clear()
    gen_images._dead_route_ttls.clear()

# 2) Seed iraada: alag din/hafta = alag fingerprint; wahi din
#    wahi topic = ek jaisa (duplicate ab bhi blocked hoga).
def _seed(date, week):
    return {"seed_placeholder": True, "topic": "mohabbat ki raat",
            "kind": "shayari", "reel_kind": "shayari",
            "requested_at": date, "week_key": week,
            "script": "SEED PENDING placeholder"}
a = ni._candidate_fields(_seed("2026-12-20", "2026-W51"), "snap")
b = ni._candidate_fields(_seed("2026-12-21", "2026-W51"), "snap")
c = ni._candidate_fields(_seed("2026-12-20", "2026-W51"), "snap")
chk("2a alag din seed fingerprint alag", a["script"] != b["script"])
chk("2b wahi din wahi topic ek jaisa", a["script"] == c["script"])

# 3) Legacy stale entry: blocked job, media nahi = rok nahi;
#    done job = rok barkarar.
cand = nr.candidate(script="nayi shayari mohabbat", hook="mohabbat",
                    kind="photo_post")
sig = cand["script_sig"]
def _state(status, media=None):
    job = {"id": "mxpra8vvilpmd3", "generation_status": status}
    if media:
        job["media_url"] = media
    return {"generation_jobs": [job], "posts": [],
            "noveltyLedger": [{"channel": "snap", "kind": "photo_post",
                               "job_id": "mxpra8vvilpmd3",
                               "script_sig": sig}],
            "noveltyEvents": [], "noveltyReservations": []}
g1 = nr.gate(_state("blocked"), "snap",
             script="nayi shayari mohabbat", hook="mohabbat",
             kind="photo_post")
chk("3a stale blocked legacy entry rok nahi", g1.get("ok") is True)
g2 = nr.gate(_state("done", "https://x/y.jpg"), "snap",
             script="nayi shayari mohabbat", hook="mohabbat",
             kind="photo_post")
chk("3b done legacy entry ab bhi rokti hai", g2.get("ok") is not True)

# 4) snap/short kind alias master hai.
chk("4 snap/short alias reel", nr._canon_kind("snap") == "reel"
    and nr._canon_kind("short") == "reel")

print("FAILURES:", len(fails), fails)
sys.exit(1 if fails else 0)
