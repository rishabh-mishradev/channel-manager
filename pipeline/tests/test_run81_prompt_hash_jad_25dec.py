"""Run #81 jad (25 Dec 2026): regen photo ka sidecar prompt hash.

Run #80 sach: snap song ke 4 lines par "generated sidecar verify fail:
prompt mismatch". Photo bani thi, par regen suffix ka trailing '.'
generate() ke sanitize mein strip ho jata tha — sidecar hash sanitized
prompt ka tha aur verify raw prompt ka. Ab ek canonical_prompt hai
(sanitize + subject-lock) jo generate(), scene_prompt(),
_cached_prompt_sha() aur manifest gate — sab yahi use karte hain.

Ye test asal gen_images.generate() chalata hai (network route fake,
par sidecar asal likhta hai) aur phir asal _verify_cached_line_photo()
+ _photo_manifest_problems() parkhta hai. Source-grep nahi.
"""
import hashlib
import json
import os
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))

from PIL import Image  # noqa: E402
import random  # noqa: E402

import gen_images as gi  # noqa: E402
import reel_factory as rf  # noqa: E402

PASS = []


def ok(name, cond, extra=""):
    if not cond:
        raise AssertionError(f"{name} — {extra}")
    PASS.append(name)
    print("PASS:", name)


def _noisy_jpeg(path, w=576, h=1024):
    rnd = random.Random(81)
    im = Image.new("RGB", (w, h))
    im.putdata([(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256))
                for _ in range(w * h)])
    im.save(path, "JPEG", quality=92)
    return path


def _fake_route(prompt, seed=42):
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tf:
        tmp = tf.name
    try:
        _noisy_jpeg(tmp)
        with open(tmp, "rb") as fh:
            return fh.read()
    finally:
        os.unlink(tmp)


def main():
    line = "Aaj lafzon mein bayaan karta hoon,"
    base_prompt = rf.line_prompt("song", 0, line)
    # Run #80 ka route: visual review fail ke baad regen suffix (ends '.')
    regen_prompt = (base_prompt + rf._REGEN_PHOTO_SUFFIX
                    + rf._regen_feedback_extra(
                        {"text_free": "text_in_image"}))
    ok("regen prompt trailing '.' se khatam hota hai",
       regen_prompt.endswith("."))

    # canonical_prompt idempotent + dono roop mel
    c1 = gi.canonical_prompt(regen_prompt)
    ok("canonical_prompt trailing '.' saaf karta hai",
       not c1.endswith(".") and gi.canonical_prompt(c1) == c1)
    ok("_cached_prompt_sha canonical se milta hai",
       rf._cached_prompt_sha(regen_prompt)
       == hashlib.sha256(c1.encode("utf-8")).hexdigest())

    orig = {
        "cloudflare": gi.cloudflare,
        "ROUTES": list(gi.ROUTES),
        "known": dict(gi._KNOWN_ROUTE_FNS),
        "photo_allow": gi.photo_allow,
        "gate": gi._check_real_photo_image,
        "dead": dict(gi._dead_routes),
        "ttl": dict(gi._dead_route_ttls),
    }
    try:
        gi.cloudflare = _fake_route
        gi._KNOWN_ROUTE_FNS["cloudflare"] = _fake_route
        gi.ROUTES = [("cloudflare", _fake_route)]
        gi.photo_allow = lambda now=None: True
        gi._check_real_photo_image = lambda data, prompt: {
            "is_real_photo": True}
        gi._dead_routes.clear()
        gi._dead_route_ttls.clear()
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "line1.jpg")
            route = gi.generate(regen_prompt, out, seed=42)
            ok("asal generate() ne route chuna", route == "cloudflare", route)
            with open(out + ".json", encoding="utf-8") as fh:
                sidecar = json.load(fh)
            ok("sidecar canonical prompt ka hash rakhta hai",
               sidecar["prompt_sha256"]
               == hashlib.sha256(c1.encode("utf-8")).hexdigest(),
               sidecar.get("prompt_sha256"))
            verified, why = rf._verify_cached_line_photo(
                out, route, {"cloudflare"}, expected_prompt=regen_prompt)
            ok("regen photo ka sidecar verify PASS (run #80 jad)",
               verified is True, why)
            manifest = [{
                "line_id": 0, "path": out, "route": route,
                "status": "ready", "provider": sidecar["provider"],
                "model": sidecar["model"], "sha256": sidecar["sha256"],
                "prompt_sha256": sidecar["prompt_sha256"],
                "prompt": regen_prompt, "line": line}]
            problems = rf._photo_manifest_problems(manifest, [line])
            ok("manifest gate prompt mismatch nahi deta",
               not any("prompt SHA" in p for p in problems), problems)
            # galat prompt ab bhi reject (gate dheela nahi)
            ok("dusra prompt ab bhi reject",
               rf._verify_cached_line_photo(
                   out, route, {"cloudflare"},
                   expected_prompt=base_prompt)[0] is False)
    finally:
        gi.cloudflare = orig["cloudflare"]
        gi.ROUTES = orig["ROUTES"]
        gi._KNOWN_ROUTE_FNS.clear()
        gi._KNOWN_ROUTE_FNS.update(orig["known"])
        gi.photo_allow = orig["photo_allow"]
        gi._check_real_photo_image = orig["gate"]
        gi._dead_routes.clear()
        gi._dead_routes.update(orig["dead"])
        gi._dead_route_ttls.clear()
        gi._dead_route_ttls.update(orig["ttl"])

    # Gate annotation: har hissa alag, 1000-char seema ke andar, beech
    # shabd nahi kata (run #80 mein 'line2: generation fa' par kata).
    import nightly_run as nr
    long_why = ("proof bundle incomplete: snap short not reviewable "
                + " ".join(f"line{i}: generation fail: generated sidecar "
                           "verify fail: prompt mismatch;"
                           for i in range(1, 5))
                + " ramtech short missing verified real-photo proof")
    anns = nr._gate_annotations({"exit_code": 1, "wajah": long_why,
                                 "approval_ready": 0, "preview_ready": 0})
    ok("annotation tukde 1000 char ke andar",
       all(len(a) <= 1000 for a in anns), [len(a) for a in anns])
    ok("har annotation prefix ke saath",
       all(a.startswith("::error title=Nightly gate fail::")
           for a in anns))
    joined = " ".join(anns)
    ok("saari line wajah poori (beech shabd nahi kata)",
       all(f"line{i}: generation fail" in joined for i in range(1, 5))
       and "prompt mismatch" in joined)
    ok("ginati aakhri annotation mein",
       "approval_ready=0" in anns[-1] and "preview_ready=0" in anns[-1])
    ok("pass gate par koi annotation nahi",
       nr._gate_annotations({"exit_code": 0, "wajah": "pass"}) == [])

    # Canonical ginati: approval_ready = reviewable_item, preview_only
    # alag ginti — dono takraye nahi.
    ready = {"generation_status": "done", "approval_pending": True,
             "package_ready": True, "remote_verified": True,
             "media_url": "https://x/a.mp4", "channel": "snap",
             "kind": "reel"}
    adhoora = {"generation_status": "done", "approval_pending": True,
               "media_url": "https://x/b.mp4", "channel": "editing",
               "kind": "reel"}
    preview = {"generation_status": "done", "preview_only": True,
               "media_url": "https://x/p.mp4", "channel": "ramtech",
               "kind": "reel"}
    g = nr.gate_verdict({"generation_jobs": [ready, adhoora, preview]})
    ok("adhoora approval_pending ginti mein nahi",
       g["approval_ready"] == 1, g)
    ok("preview_only alag ginti (takraye nahi)",
       g["preview_ready"] == 1, g)

    print(f"run81 prompt hash jad: {len(PASS)} PASS")


if __name__ == "__main__":
    main()
