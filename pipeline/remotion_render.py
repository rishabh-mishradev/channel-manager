"""Remotion template wiring — hardened version.

Behaviour is unchanged except stricter validation, secret scrubbing,
atomic MP4 verification, and a clean error-dict return path.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Mapping


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "remotion")
COMPOSITIONS = ("HookCard", "WordCaption", "BeforeAfter")

_SECRET_WORDS = ("token", "secret", "password", "api_key", "apikey", "authorization")


def _normalize_env(env):
    if env is None:
        return dict(os.environ)
    if isinstance(env, Mapping):
        return dict(env)
    raise ValueError("env must be a mapping or None")


def _contains_secret_key(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str):
                kl = k.lower().replace("-", "_")
                if any(word in kl for word in _SECRET_WORDS):
                    return True
            if _contains_secret_key(v):
                return True
    elif isinstance(obj, list):
        return any(_contains_secret_key(x) for x in obj)
    return False


def _scrub(text):
    if not text:
        return ""
    # Redact common secret-looking assignments, leave everything else.
    text = re.sub(
        r"(?i)\b(token|secret|password|api[_-]?key|authorization)\b[=:]\s*\S+",
        r"\1=[REDACTED]",
        text,
    )
    return text[-400:]


def status(env=None):
    env = _normalize_env(env)

    installed = False
    bin_path = os.path.join(ROOT, "node_modules", ".bin", "remotion")
    if os.path.exists(bin_path):
        if os.path.islink(bin_path):
            real = os.path.realpath(bin_path)
            nm_root = os.path.join(ROOT, "node_modules")
            installed = real.startswith(nm_root + os.sep)
        else:
            installed = os.path.isfile(bin_path)

    return {
        "project": os.path.isdir(os.path.join(ROOT, "src")),
        "node": bool(shutil.which("node")),
        "installed": installed,
        "enabled": env.get("REMOTION_ENABLED") == "true",
        "compositions": list(COMPOSITIONS),
        "note": (
            "taiyaar hai"
            if installed
            else "node_modules nahi hai — ek baar haath se: "
            "cd remotion && npm install (Chromium pehle render "
            "par download hoga)"
        ),
    }


# --- composition-wise props contract (15 Dec draft apply) ---
import math as _math
_HEX6 = re.compile(r"^#[0-9a-fA-F]{6}$")
_SRC_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*\.(jpg|jpeg|png|webp)$", re.I)
_DEFAULTS = {
    "HookCard": {"title": "Hook yahan likho", "subtitle": "", "channel": "SnapBakchod", "accent": "#f5c518"},
    "WordCaption": {"words": [{"word": "ek", "start": 0, "end": 0.6}, {"word": "shabd", "start": 0.6, "end": 1.2}], "accent": "#f5c518"},
    "BeforeAfter": {"beforeLabel": "BEFORE", "afterLabel": "AFTER", "accent": "#f5c518"},
}

def _pstr(p, k, comp, maxlen, allow_empty=False):
    v = p[k]
    if not isinstance(v, str) or any(ord(c) < 32 or ord(c) == 127 for c in v):
        raise ValueError(f"[{comp}] {k} saaf string hona chahiye")
    if not allow_empty and not v.strip():
        raise ValueError(f"[{comp}] {k} khaali nahi ho sakta")
    if len(v) > maxlen:
        raise ValueError(f"[{comp}] {k} {maxlen} akshar se bada hai")

def _paccent(p, comp):
    if not isinstance(p["accent"], str) or not _HEX6.match(p["accent"]):
        raise ValueError(f"[{comp}] accent #RRGGBB hex hona chahiye")

def validate_props(composition, props):
    """Merged props lautata hai; galat par ValueError. BeforeAfter src
    par default NAHI — khaali card nakli output hoga."""
    if composition not in _DEFAULTS:
        raise ValueError(f"composition {composition!r} nahi hai")
    if props is None:
        props = {}
    if not isinstance(props, dict):
        raise ValueError("props must be a dict or None")
    known = set(_DEFAULTS[composition]) | ({"beforeSrc", "afterSrc"} if composition == "BeforeAfter" else set())
    unknown = set(props) - known
    if unknown:
        raise ValueError(f"[{composition}] unknown prop(s): {sorted(map(str, unknown))}")
    p = dict(_DEFAULTS[composition]); p.update(props)
    _paccent(p, composition)
    if composition == "HookCard":
        _pstr(p, "title", composition, 60); _pstr(p, "subtitle", composition, 140, True); _pstr(p, "channel", composition, 40)
    elif composition == "WordCaption":
        words = p["words"]
        if not isinstance(words, list) or not words or len(words) > 400:
            raise ValueError("[WordCaption] words 1..400 ki list honi chahiye")
        prev = 0.0
        for i, w in enumerate(words):
            if not isinstance(w, dict) or set(w) != {"word", "start", "end"}:
                raise ValueError(f"[WordCaption] words[{i}] mein sirf word/start/end hon")
            _pstr(w, "word", composition, 30)
            s, e = w["start"], w["end"]
            if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not _math.isfinite(x) for x in (s, e)):
                raise ValueError(f"[WordCaption] words[{i}] start/end finite number hon")
            if s < prev or e <= s or e - s > 10:
                raise ValueError(f"[WordCaption] words[{i}] sorted, overlap-free, 0<duration<=10s ho")
            prev = e
        if prev > 120:
            raise ValueError("[WordCaption] kul duration 120s se bada hai")
    else:
        _pstr(p, "beforeLabel", composition, 24); _pstr(p, "afterLabel", composition, 24)
        for k in ("beforeSrc", "afterSrc"):
            v = p.get(k)
            if not isinstance(v, str) or not _SRC_OK.match(v) or ".." in v.split("/"):
                raise ValueError(f"[BeforeAfter] {k} public/ ke andar ka relative jpg/png/webp naam ho; URL/absolute/traversal band")
    return p

def render(composition, props, out_mp4, env=None, timeout=900):
    """Render a Remotion composition.

    Returns error dict on any subprocess/validation failure that does not
    represent a caller mistake. Raises ValueError for invalid arguments.
    """
    if composition not in COMPOSITIONS:
        raise ValueError(f"composition {composition!r} nahi hai — {COMPOSITIONS} mein se chuno")

    env = _normalize_env(env)

    # props validation
    if props is None:
        props = {}
    if not isinstance(props, dict):
        raise ValueError("props must be a dict or None")
    if _contains_secret_key(props):
        raise ValueError("props contain secret-looking keys; these are not allowed on argv")
    props = validate_props(composition, props)
    try:
        props_json = json.dumps(props, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as e:
        raise ValueError("props must be JSON-serializable (allow_nan=False)") from e
    if len(props_json.encode("utf-8")) > 65536:
        raise ValueError("props serialized size exceeds 64KB")

    # out_mp4 validation
    if not isinstance(out_mp4, str) or not out_mp4.strip():
        raise ValueError("out_mp4 must be a non-blank string")
    if not out_mp4.lower().endswith(".mp4"):
        raise ValueError("out_mp4 must end with .mp4")
    if os.path.islink(out_mp4):
        raise ValueError("out_mp4 cannot be a symlink")

    # timeout validation
    if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 3600:
        raise ValueError("timeout must be an int in 1..3600")

    out_abs = os.path.abspath(out_mp4)
    out_dir = os.path.dirname(out_abs)

    # -- dry run / gate checks --
    st = status(env)
    if not st["enabled"]:
        return {
            "dry_run": True,
            "composition": composition,
            "command": " ".join(
                ["npx", "remotion", "render", "src/index.ts", composition, out_abs]
            ) + " --props=<json>",
            "note": "REMOTION_ENABLED=true nahi hai — dry-run, render nahi hua "
                    "(FFmpeg template roz ka raasta hai)",
        }
    if not st["installed"]:
        return {"error": "Remotion installed nahi hai — ek baar haath se "
                         "cd remotion && npm install karo; khud install nahi hoga "
                         "(bhaari download, GH minute)"}
    if not st["node"]:
        return {"error": "node is machine par nahi hai"}

    # -- subprocess environment: strip secrets from os.environ --
    proc_env = {}
    for k, v in os.environ.items():
        kl = k.lower().replace("-", "_")
        if any(word in kl for word in _SECRET_WORDS):
            continue
        proc_env[k] = v
    proc_env.setdefault("PATH", "/usr/bin:/bin")
    proc_env.setdefault("HOME", os.path.expanduser("~"))

    # -- temp output in same directory (atomic final replace) --
    os.makedirs(out_dir, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(dir=out_dir, suffix=".mp4")
    os.close(fd)

    cmd = [
        "npx", "remotion", "render", "src/index.ts", composition,
        temp_path, "--props=" + props_json,
    ]

    try:
        r = subprocess.run(
            cmd, cwd=ROOT, env=proc_env,
            capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": f"Remotion render {timeout}s mein nahi hua"}
    except (subprocess.SubprocessError, OSError) as e:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": f"Remotion subprocess error: {_scrub(str(e))}"}

    if r.returncode != 0:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        combined = _scrub((r.stderr or "") + (r.stdout or ""))
        return {"error": "Remotion render fail: " + combined}

    # Verify temp file is a real non-empty MP4
    if not os.path.isfile(temp_path) or os.path.getsize(temp_path) == 0:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": "Remotion chala par file bani nahi"}

    try:
        with open(temp_path, "rb") as f:
            head = f.read(12)
        if len(head) < 8 or head[4:8] != b"ftyp":
            raise ValueError("not ftyp")
    except (OSError, ValueError):
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": "Output is not a valid MP4 file"}

    # Atomic replace of final output
    try:
        os.replace(temp_path, out_abs)
    except OSError:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return {"error": "Could not replace output MP4"}

    return {
        "dry_run": False,
        "composition": composition,
        "file": out_abs,
        "bytes": os.path.getsize(out_abs),
    }
