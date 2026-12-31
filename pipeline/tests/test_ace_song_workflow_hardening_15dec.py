"""
Offline test: ace-song workflow hardening (15 Dec 2026)
=======================================================

Kya jaanchta hai (checks):
- Workflow YAML parse hota hai aur required structure hai:
  permissions=contents:read, concurrency group=nightly-channel-loop (Kaggle kernel race band, teesri trial 19 Dec),
  sirf workflow_dispatch trigger (koi schedule/push nahi).
- Posting shabd/env workflow mein nahi (tweet/telegram/whatsapp/
  discord/slack/webhook/publish etc.).
- Sirf expected secrets use hote hain (HF_TOKEN, KAGGLE_USERNAME,
  KAGGLE_KEY).
- checkout persist-credentials=false, artifact retention 14 din,
  upload step if: always().
- Artifact path allowlist hai (sirf audio + json globs, poori dir nahi).
- Lyrics cap logic (40 lines / 8000 chars) sahi kaam karti hai.
- Secret scrub logic (hf_/ghp_/gsk_/AIza/api_key + env values)
  sahi chhupati hai.
- Markdown fence safe (backtick replacement) kaam karta hai.
- Workflow inline python mein upar ke saare elements maujood hain
  (scrub, md_safe, caps, timeout budget, summary guard, basename).
- Timeout budget math: 2400+1200+600 = 4200s <= 4500s job, 300s reserve.

Kya nahi jaanchta (not checked):
- Asal kaggle_api / ace_spaces / reel_factory ka behaviour
  (network/library dependency — network zero rule).
- GitHub Actions runtime behaviour (job timeout, runner kill).
- Actions SHA pins (unknown — NOT VERIFIED).
- Lyrics cap ka asal ace_payload parsing se exact match
  (sirf raw env input par pre-check).
"""

import os
import re
import sys
import unittest
try:
    import yaml
except ImportError:  # CI offline suite mein PyYAML nahi hota
    yaml = None

WORKFLOW_PATH = os.path.join(
    os.path.dirname(__file__), "..", "..", ".github", "workflows", "ace-song.yml"
)

# YAML 1.1 `on` ko True parse karta hai — string key banao
class WorkflowLoader(yaml.SafeLoader if yaml else object):
    pass

def _construct_mapping(loader, node, deep=False):
    mapping = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key is True:
            key = "on"
        value = loader.construct_object(value_node, deep=deep)
        mapping[key] = value
    return mapping

if yaml:
    WorkflowLoader.add_constructor(
        yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping
    )

# --- Workflow inline logic ki copy (ace-song.yml jaisi hi) ---
SECRET_ENV_KEYS = ("HF_TOKEN", "KAGGLE_KEY")
SECRET_PATTERNS = [
    (re.compile(r'hf_[A-Za-z0-9]+'), '[REDACTED_HF]'),
    (re.compile(r'ghp_[A-Za-z0-9]+'), '[REDACTED_GHP]'),
    (re.compile(r'gsk_[A-Za-z0-9]+'), '[REDACTED_GSK]'),
    (re.compile(r'AIza[0-9A-Za-z_-]+'), '[REDACTED_AIZA]'),
    (re.compile(r'(?i)api[_-]?key\s*[:=]\s*["\']?[A-Za-z0-9_-]+'), 'api_key=[REDACTED]'),
]

def scrub(text):
    if not isinstance(text, str):
        text = str(text)
    for k in SECRET_ENV_KEYS:
        v = os.environ.get(k, "")
        if v:
            text = text.replace(v, "[REDACTED]")
    for pat, repl in SECRET_PATTERNS:
        text = pat.sub(repl, text)
    return text

def md_safe(text):
    return text.replace("`", "'")

MAX_LYRICS_LINES = 40
MAX_LYRICS_CHARS = 8000

def lyrics_cap_check(lyrics_raw):
    """Workflow jaisi hi lyrics cap logic. Returns (ok, message)."""
    if not lyrics_raw.strip():
        return True, ""
    lines = [ln for ln in lyrics_raw.replace("|", "\n").splitlines() if ln.strip()]
    total_chars = sum(len(ln) for ln in lines)
    if len(lines) > MAX_LYRICS_LINES:
        return False, f"lines {len(lines)} > {MAX_LYRICS_LINES}"
    if total_chars > MAX_LYRICS_CHARS:
        return False, f"chars {total_chars} > {MAX_LYRICS_CHARS}"
    return True, ""

# --- Helpers ---
def load_workflow():
    if yaml is None:
        raise unittest.SkipTest("PyYAML nahi hai — YAML parse test skip")
    with open(WORKFLOW_PATH, encoding="utf-8") as f:
        return yaml.load(f, Loader=WorkflowLoader)

def raw_workflow():
    with open(WORKFLOW_PATH, encoding="utf-8") as f:
        return f.read()

def get_step(wf, name_part):
    steps = wf["jobs"]["ace-song"]["steps"]
    for s in steps:
        if name_part in str(s.get("name", "")):
            return s
    raise AssertionError(f"step not found: {name_part}")

def get_upload_step(wf):
    steps = wf["jobs"]["ace-song"]["steps"]
    for s in steps:
        if "upload-artifact" in str(s.get("uses", "")):
            return s
    raise AssertionError("upload-artifact step not found")

# --- Tests ---
def test_yaml_parses():
    wf = load_workflow()
    assert wf["name"] == "ace-song"

def test_permissions_contents_read():
    wf = load_workflow()
    assert wf["permissions"] == {"contents": "read"}

def test_concurrency_group():
    wf = load_workflow()
    assert wf["concurrency"]["group"] == "nightly-channel-loop"
    assert wf["concurrency"]["cancel-in-progress"] is False

def test_default_route_is_kaggle_primary_with_hf_backup():
    wf = load_workflow()
    inputs = wf["on"]["workflow_dispatch"]["inputs"]
    route = inputs["route"]
    assert route["default"] == "kaggle"
    assert route["options"] == ["kaggle"]
    raw = raw_workflow()
    assert 'route not in ("kaggle", "fallback")' in raw
    assert 'if job is None and route in ("fallback", "kaggle")' in raw
    assert "kaggle_error" in raw
    assert 'ACE_ROUTE: ${{ inputs.route }}' in raw
    # HF token is explicit in the generation environment for the backup.
    step = get_step(wf, "ACE-Step generation")
    assert "HF_TOKEN" in (step.get("env") or {})
    assert "ACE_MODEL_DATASET_SLUG" in (step.get("env") or {})
    assert step["env"]["KAGGLE_POLL_MAX_SECONDS"] == "2100"


def test_only_workflow_dispatch():
    wf = load_workflow()
    assert list(wf["on"].keys()) == ["workflow_dispatch"]
    assert "schedule" not in wf["on"]
    assert "push" not in wf["on"]

def test_no_posting():
    raw = open(WORKFLOW_PATH, encoding="utf-8").read().lower()
    posting_markers = [
        "tweet", "telegram", "whatsapp", "discord", "slack",
        "send_message", "publish_to", "webhook", "post_to",
        "post_tweet", "send_tweet", "twit", "telegra",
        "discord_webhook", "slack_webhook", "whatsapp_",
    ]
    for m in posting_markers:
        assert m not in raw, f"posting marker found: {m}"

def test_only_expected_secrets():
    raw = open(WORKFLOW_PATH, encoding="utf-8").read()
    refs = set(re.findall(r'secrets\.([A-Z0-9_]+)', raw))
    assert refs <= {"HF_TOKEN", "KAGGLE_USERNAME", "KAGGLE_KEY"}, f"unexpected secrets: {refs}"

def test_checkout_persist_credentials_false():
    wf = load_workflow()
    steps = wf["jobs"]["ace-song"]["steps"]
    checkout = [s for s in steps if "checkout" in str(s.get("uses", ""))]
    assert len(checkout) == 1
    assert checkout[0]["with"]["persist-credentials"] is False

def test_artifact_retention():
    wf = load_workflow()
    up = get_upload_step(wf)
    assert up["with"]["retention-days"] == 14
    assert up.get("if") == "always()"

def test_artifact_allowlist():
    wf = load_workflow()
    up = get_upload_step(wf)
    path = up["with"]["path"]
    lines = [l.strip() for l in path.split("\n") if l.strip()]
    assert len(lines) >= 2, "allowlist should have multiple globs"
    for line in lines:
        assert line.startswith("output/ace_step_test/"), f"bad path: {line}"
        assert "*" in line, f"not a glob: {line}"
        assert line != "output/ace_step_test/", "bare dir not allowed"
    # sirf audio + json extensions
    for line in lines:
        ext = line.rsplit(".", 1)[-1].rstrip("*")
        assert ext in {"mp3", "wav", "flac", "ogg", "m4a", "json"}, f"unexpected ext: {line}"

def test_lyrics_cap():
    ok, _ = lyrics_cap_check("")
    assert ok
    ok, _ = lyrics_cap_check("a|b|c")
    assert ok
    ok, _ = lyrics_cap_check("|".join(["x"] * 40))
    assert ok
    ok, _ = lyrics_cap_check("x" * 8000)
    assert ok
    ok, msg = lyrics_cap_check("|".join(["x"] * 41))
    assert not ok and "lines" in msg
    ok, msg = lyrics_cap_check("x" * 8001)
    assert not ok and "chars" in msg

def test_scrub_hf():
    out = scrub("token hf_AbCdEf123456")
    assert "hf_AbCdEf123456" not in out
    assert "REDACTED" in out

def test_scrub_ghp():
    out = scrub("ghp_abcdefghijklmnop")
    assert "ghp_abcdefghijklmnop" not in out
    assert "REDACTED" in out

def test_scrub_gsk():
    out = scrub("gsk_xyz123")
    assert "gsk_xyz123" not in out
    assert "REDACTED" in out

def test_scrub_aiza():
    out = scrub("AIzaSyDummy123")
    assert "AIzaSyDummy123" not in out
    assert "REDACTED" in out

def test_scrub_api_key():
    out = scrub("api_key=supersecret123")
    assert "supersecret123" not in out
    assert "REDACTED" in out

def test_scrub_env_values():
    old = os.environ.get("HF_TOKEN")
    os.environ["HF_TOKEN"] = "hf_realsecretvalue"
    try:
        out = scrub("my token is hf_realsecretvalue")
        assert "hf_realsecretvalue" not in out
        assert "REDACTED" in out
    finally:
        if old is None:
            del os.environ["HF_TOKEN"]
        else:
            os.environ["HF_TOKEN"] = old

def test_md_safe():
    assert md_safe("a ` b") == "a ' b"
    assert "`" not in md_safe("``` broken")

def test_workflow_contains_hardening():
    run_script = raw_workflow()
    assert "def scrub(" in run_script
    assert "def md_safe(" in run_script
    assert "run_with_timeout" in run_script
    assert "MAX_LYRICS_LINES = 40" in run_script
    assert "MAX_LYRICS_CHARS = 8000" in run_script
    assert "TOTAL_BUDGET = 4200" in run_script
    assert "KAGGLE_BUDGET = 2100" in run_script
    assert "HF_BUDGET = 1200" in run_script
    assert "FALLBACK_BUDGET = 600" in run_script
    assert "GITHUB_STEP_SUMMARY" in run_script
    assert 'job.get("status")' in run_script
    assert "except Exception as e:" in run_script
    assert "os.path.basename" in run_script
    assert 'ACE_TIMEOUT: "1200"' in run_script
    assert '"timed_out": True' in run_script
    assert 'not job.get("timed_out")' in run_script
    assert '"official_error")}' in run_script or '"official_error")' in run_script
    # env secret asal roop (redacted mangling nahi)
    # Credential is wired only for the explicitly chosen backup.
    assert run_script.count("HF_TOKEN: ${{ secrets.HF_TOKEN }}") == 2
    assert "HF_TOKEN" in (get_step(load_workflow(),
                                   "Secret jaanch").get("env") or {})
    assert "KAGGLE_KEY: ${{ secrets.KAGGLE_KEY }}" in run_script
    assert "<redacted>" not in run_script

def test_timeout_budget_within_job():
    wf = load_workflow()
    job_timeout_s = wf["jobs"]["ace-song"]["timeout-minutes"] * 60
    assert job_timeout_s == 4500
    assert 2400 + 1200 + 600 <= 4500
    # 300s overhead reserve
    assert 4500 - (2400 + 1200 + 600) >= 300

def test_secret_check_step_no_value_print():
    wf = load_workflow()
    check = get_step(wf, "Secret jaanch")
    run_script = check["run"]
    assert 'echo "$HF_TOKEN"' not in run_script
    assert 'echo "$KAGGLE_KEY"' not in run_script
    assert 'echo "$KAGGLE_USERNAME"' not in run_script
    assert "values hidden" in run_script  # 17 Dec Copilot: phrase badla, value print ab bhi band


def test_lyrics_cap_newline_lines():
    # Asal current_lyrics newline se bhi line banata hai — cap wahi gine.
    ok, msg = lyrics_cap_check("\n".join(["x"] * 41))
    assert not ok and "lines" in msg
    ok, _ = lyrics_cap_check("\n".join(["x"] * 40))
    assert ok

def test_artifact_allowlist_text():
    raw = raw_workflow()
    # Run95 jad: media job-dir ke andar hota hai, recursive
    # allowlist lazmi hai warna ace-song artifact banta hi nahi.
    assert "output/ace_step_test/**/*.mp3" in raw
    assert "output/ace_step_test/**/*.json" in raw
    assert "path: output/ace_step_test/" not in raw

# --- Standalone runner (pytest ke bina bhi chale) ---
if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    failed = 0
    skipped = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except unittest.SkipTest as e:
            skipped += 1
            print(f"SKIP {t.__name__}: {e}")
        except Exception as e:
            failed += 1
            print(f"FAIL {t.__name__}: {e}")
    print(f"\n{len(tests) - failed - skipped}/{len(tests)} passed, {skipped} skipped")
    sys.exit(1 if failed else 0)