"""Remotion template wiring — asal, par taale ke peeche (14 Dec, backend d).

Project: ../remotion/ (HookCard / WordCaption / BeforeAfter, 1080x1920).
Roz ka render FFmpeg hai (clip_engine); Remotion sirf khaas
motion-graphics ke liye hai kyunki:
  - free license sirf <=3 logo ki team tak (RamTech 2 bhai = theek,
    team badhe toh license lena padega — ye seema pakki hai),
  - Node + Chromium render bhaari hai (pehla render browser download
    karta hai ~150MB, har render GH Actions ke minute khata hai;
    private repo free seema 2,000 minute/mahina).
Isliye do taale: REMOTION_ENABLED=true + remotion/node_modules maujood.
Bina taale dry-run plan milta hai, npm install khud kabhi nahi hota
(ek baar haath se: cd remotion && npm install).
"""
import json, os, shutil, subprocess

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                    "remotion")
COMPOSITIONS = ("HookCard", "WordCaption", "BeforeAfter")


def status(env=None):
    env = env if env is not None else os.environ
    installed = os.path.isfile(os.path.join(
        ROOT, "node_modules", ".bin", "remotion"))
    return {"project": os.path.isdir(os.path.join(ROOT, "src")),
            "node": bool(shutil.which("node")),
            "installed": installed,
            "enabled": env.get("REMOTION_ENABLED") == "true",
            "compositions": list(COMPOSITIONS),
            "note": ("taiyaar hai" if installed else
                     "node_modules nahi hai — ek baar haath se: "
                     "cd remotion && npm install (Chromium pehle render "
                     "par download hoga)")}


def render(composition, props, out_mp4, env=None, timeout=900):
    """Composition render karo. Taala band = dry-run plan, network/
    install bilkul nahi. Galat composition par ValueError."""
    env = env if env is not None else os.environ
    if composition not in COMPOSITIONS:
        raise ValueError(f"composition {composition!r} nahi hai — "
                         f"{COMPOSITIONS} mein se chuno")
    props = props or {}
    cmd = ["npx", "remotion", "render", "src/index.ts", composition,
           os.path.abspath(out_mp4),
           "--props=" + json.dumps(props, ensure_ascii=False)]
    st = status(env)
    if not st["enabled"]:
        return {"dry_run": True, "composition": composition,
                "command": " ".join(cmd[:6]) + " --props=<json>",
                "note": "REMOTION_ENABLED=true nahi hai — dry-run, "
                        "render nahi hua (FFmpeg template roz ka raasta hai)"}
    if not st["installed"]:
        return {"error": "Remotion installed nahi hai — ek baar haath se "
                         "cd remotion && npm install karo; khud install "
                         "nahi hoga (bhaari download, GH minute)"}
    if not st["node"]:
        return {"error": "node is machine par nahi hai"}
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    try:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                           timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"error": f"Remotion render {timeout}s mein nahi hua"}
    if r.returncode != 0:
        return {"error": "Remotion render fail: "
                         + (r.stderr or r.stdout or "")[-400:]}
    if not os.path.isfile(out_mp4) or os.path.getsize(out_mp4) == 0:
        return {"error": "Remotion chala par file bani nahi"}
    return {"dry_run": False, "composition": composition, "file": out_mp4,
            "bytes": os.path.getsize(out_mp4)}
