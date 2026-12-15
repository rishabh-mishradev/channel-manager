"""Centralized path resolution for Channel Manager legacy pipeline scripts.

All functions are pure stdlib, offline, and accept an optional mapping-like
environment (e.g. ``os.environ`` or ``types.MappingProxyType``).
"""

import os
import sys


# Repository root: parent of the `pipeline/` directory containing this module.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Module-level root, overridable for tests.
_ROOT = REPO_ROOT


def _current_root():
    """Return the effective root (repo root unless overridden in tests)."""
    return _ROOT


def _set_root_for_tests(path):
    """Inject a fake root for offline tests.

    This is not part of the public API, but tests need to call it.
    """
    global _ROOT
    _ROOT = str(path)


# ---------------------------------------------------------------------------
# internal validators
# ---------------------------------------------------------------------------


def _clean_env_value(value, name):
    """Validate an env value: non-empty, no control chars, must be str."""
    if value is None:
        raise RuntimeError(f"Internal error: env {name} is None")
    if not isinstance(value, str):
        raise RuntimeError(
            f"Environment variable {name} must be a string (got {type(value).__name__})."
        )
    stripped = value.strip()
    if not stripped:
        raise RuntimeError(f"Environment variable {name} cannot be empty or whitespace only.")
    if any(ord(ch) < 32 for ch in stripped):
        raise RuntimeError(f"Environment variable {name} contains control characters.")
    return stripped


def _find_file_recursive(root, target):
    """Return first file named `target` under `root`, or None."""
    if os.name == "nt":  # case-insensitive on Windows
        target = target.lower()
        for dirpath, dirnames, filenames in os.walk(root):
            for fname in filenames:
                if fname.lower() == target:
                    return os.path.join(dirpath, fname)
    else:  # case-sensitive on POSIX
        for dirpath, dirnames, filenames in os.walk(root):
            for fname in filenames:
                if fname == target:
                    return os.path.join(dirpath, fname)
    return None


def _is_executable(path):
    return os.path.isfile(path) and os.access(path, os.X_OK)


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------


def output_dir(name, env=None):
    """Return the output directory for a given batch/version name.

    If ``CM_OUTPUT_ROOT`` is set, it is used as the parent directory;
    otherwise ``ROOT/output/<name>`` is used.
    Directory is NOT created.
    """
    env = os.environ if env is None else env
    key = "CM_OUTPUT_ROOT"
    if key in env:
        root = _clean_env_value(env[key], key)
        root = os.path.abspath(root)  # relative → absolute
        return os.path.join(root, name)
    return os.path.join(_current_root(), "output", name)


def legacy_assets(env=None):
    """Return path to the legacy shared assets directory (system_v5)."""
    env = os.environ if env is None else env
    key = "CM_LEGACY_ASSETS"
    if key in env:
        val = _clean_env_value(env[key], key)
        val = os.path.abspath(val)  # relative → absolute
        if not os.path.isdir(val):
            raise RuntimeError(
                f"CM_LEGACY_ASSETS does not point to an existing directory: {val}"
            )
        return val
    return os.path.join(_current_root(), "output", "system_v5", "assets")


def tunnel_path(env=None):
    """Return absolute path to the edge_tts_tunnel.py script.

    The file must exist; otherwise a loud RuntimeError is raised.
    """
    env = os.environ if env is None else env
    path = os.path.join(_current_root(), "pipeline", "edge_tts_tunnel.py")
    if not os.path.isfile(path):
        raise RuntimeError(
            f"Tunnel script not found at expected location: {path}"
        )
    return path


def tts_python(env=None):
    """Return a path to a working Python interpreter for local TTS.

    Priority:
    1. CM_TTS_PYTHON if set and valid (file or venv directory).
    2. /tmp/ttsvenv/bin/python if it exists and is executable.
    3. sys.executable (the current interpreter).

    Never returns a nonexistent path.
    """
    env = os.environ if env is None else env
    key = "CM_TTS_PYTHON"
    if key in env:
        val = _clean_env_value(env[key], key)
        val = os.path.abspath(val)  # relative → absolute
        if os.path.isdir(val):
            # It's a venv directory – look for the interpreter inside.
            candidates = []
            if sys.platform.startswith("win"):
                candidates.append(os.path.join(val, "Scripts", "python.exe"))
            else:
                candidates.append(os.path.join(val, "bin", "python"))
            for cand in candidates:
                if _is_executable(cand):
                    return cand
            raise RuntimeError(
                f"CM_TTS_PYTHON points to directory but no python executable found inside. "
                f"Searched: {candidates}."
            )
        if _is_executable(val):
            return val
        raise RuntimeError(
            f"CM_TTS_PYTHON value does not point to an existing executable: {val}"
        )

    # Default fallback
    default = "/tmp/ttsvenv/bin/python"
    if _is_executable(default):
        return default
    return sys.executable


def font_path(filename, env_var=None, env=None):
    """Locate a font file, searching a fixed set of directories.

    `env_var` can be set to an env variable name that provides an explicit
    override for this particular font. If `env_var` is given and the variable
    exists, it must point to an existing file; otherwise an error is raised.

    Without an explicit per‑font override, the search order is:
      1. CM_FONT_DIR (if set, recursive)
      2. ROOT/assets/fonts
      3. /usr/share/fonts/truetype/noto
      4. /usr/share/fonts/truetype/dejavu
      5. /usr/share/fonts
      6. ~/.local/share/fonts
      7. C:\\Windows\\Fonts (on Windows)

    The search under every existing directory is recursive for the exact
    filename. If not found, a loud RuntimeError is raised without silently
    substituting any other font.
    """
    env = os.environ if env is None else env
    if env_var is not None:
        if env_var in env:
            override = _clean_env_value(env[env_var], env_var)
            override = os.path.abspath(override)  # relative → absolute
            if not os.path.isfile(override):
                raise RuntimeError(
                    f"Font override {env_var} does not point to an existing file: {override}"
                )
            return override

    search_dirs = []

    if "CM_FONT_DIR" in env:
        font_dir = _clean_env_value(env["CM_FONT_DIR"], "CM_FONT_DIR")
        font_dir = os.path.abspath(font_dir)  # relative → absolute
        if not os.path.isdir(font_dir):
            raise RuntimeError(
                f"CM_FONT_DIR does not point to an existing directory: {font_dir}"
            )
        search_dirs.append(font_dir)

    search_dirs.append(os.path.join(_current_root(), "assets", "fonts"))
    search_dirs.extend(
        [
            "/usr/share/fonts/truetype/noto",
            "/usr/share/fonts/truetype/dejavu",
            "/usr/share/fonts",
            os.path.expanduser("~/.local/share/fonts"),
        ]
    )
    # Windows fonts directory is always a candidate (even if missing on non‑Windows).
    search_dirs.append(r"C:\Windows\Fonts")

    # Search only existing directories, but remember all for error reporting.
    for d in search_dirs:
        if os.path.isdir(d):
            found = _find_file_recursive(d, filename)
            if found:
                return found

    raise RuntimeError(
        f"Font file '{filename}' not found. "
        f"All candidate directories: {search_dirs}. "
        "Set CM_FONT_DIR or specify a per-font environment variable."
    )


def voice_src(env=None):
    """Return path to the voice source (.ogg) file.

    If CM_VOICE_SRC is set, it must point to an existing file.
    Otherwise the legacy default path is used; if that does not exist,
    a loud error is raised asking the user to set CM_VOICE_SRC.
    """
    env = os.environ if env is None else env
    key = "CM_VOICE_SRC"
    if key in env:
        val = _clean_env_value(env[key], key)
        val = os.path.abspath(val)  # relative → absolute
        if not os.path.isfile(val):
            raise RuntimeError(
                f"CM_VOICE_SRC does not point to an existing file: {val}"
            )
        return val

    legacy = os.path.expanduser("~/workspace/user/files/upload-8a92f3b5.ogg")
    if os.path.isfile(legacy):
        return legacy
    raise RuntimeError(
        f"Voice source file not found at expected legacy path: {legacy}. "
        "Set CM_VOICE_SRC to the correct .ogg file."
    )
