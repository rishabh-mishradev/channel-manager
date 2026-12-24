# Mercury Draft — ace-song Workflow Hardening (15 Dec 2026)

Draft hai, asal `.github/workflows/ace-song.yml` apply **nahi** kiya. Ab **6 unapplied draft** hain (5 pehle + ye); 10 wala limit nahi aaya, repeat gap nahi.

## Gap (probe se sabit, repeat nahi)
`.github/workflows/ace-song.yml` par dedicated semantic hardening draft pehle nahi tha (pipeline module lagbhag saare cover ho chuke; ye workflow bacha tha).
- `ACE_LYRICS` 500 lines accept (line cap nahi, har line 500 char) — payload/quota jal sakta tha.
- Summary (stdout + GITHUB_STEP_SUMMARY) mein error verbatim: nakli hf_ token summary mein dikha, error ke ``` se markdown fence toota. Workflow mein secret scrub nahi tha.
- `upload-artifact` poori `output/ace_step_test/` directory uthata tha, allowlist nahi.
- Timeout hisaab saaf nahi: job 75 min, Kaggle poll 2700s + HF 1500s + fallback bina cap.
- `job["status"]` KeyError par summary bhi nahi banti thi; audio_file poora path summary mein.

## Mercury
Low, max 65536, ek call, kul **38,051 token** (prompt 2,700 + completion 35,351), finish stop.
Note: Mercury output mein ek env line `HF_TOKEN: <redacted>` bankar aayi thi (redaction mangling) — overlay jaanch mein asal `${{ secrets.HF_TOKEN }}` roop restore karke test kiya; apply lane wahi roop rakhe, neeche draft mein sudhaara hua hai.

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
- Hardened YAML parse ok; inline Python compile ok (186 line).
- Naya test **20/20 PASS** (standalone runner; pytest VM mein nahi hai).
- Inline scrub probe: hf_ token + `api_key:` redact, md_safe fence band.
- Artifact allowlist: sirf audio ext + *.json, retention 14.

## Behaviour owner ko batana hai
Lyrics cap 40 line / 8000 char early fail; ACE_TIMEOUT 1500→1200; timeout budget Kaggle 2400 + HF 1200 + fallback 600 = 4200s ≤ 75 min job; summary scrub + error cap 500 + basename; artifact allowlist.
Apply note: `run_with_timeout` daemon thread hai — timeout par thread/server-side Kaggle job chalta rah sakta hai (quota), apply lane is vyavhaar ko pakka kare; lyrics cap number owner confirm kare.

## NOT VERIFIED
Asal GitHub run, Kaggle/HF asal shape, Actions SHA pin (nakli SHA nahi likha), daemon-thread timeout live vyavhaar. Kuch post/push/deploy/network nahi, posting is workflow mein hai hi nahi.

---

# 1. Hardened `.github/workflows/ace-song.yml` (full file)

```yaml
# ACE-Step asal gaya gaana — sirf haath se (workflow_dispatch), schedule nahi.
# HF_TOKEN GitHub Secret se aata hai; code/chat mein kabhi nahi.
# Posting ismein hai hi nahi — audio sirf artifact mein milega.
# Chalane ka ek kadam: GitHub repo > Actions > ace-song > Run workflow,
# phir run ke neeche "ace-song" artifact download karo.
# Faisla 15 Dec 2026: Kaggle pehle (primary), HuggingFace backup.
# auto = Kaggle fail/na ho toh HF official, phir HF fallback Spaces.
#
# Hardening (15 Dec 2026):
# - Lyrics cap: max 40 lines, 8000 total chars — early fail, payload banne se pehle.
# - Secret scrub: env secret values + hf_/ghp_/gsk_/AIza/api_key patterns redact.
# - Summary markdown fence safe (backtick replace, ``` todne se bachao).
# - Error cap: har error field 500 chars tak trim.
# - Artifact allowlist: sirf audio (*.mp3/*.wav/*.flac/*.ogg/*.m4a) + *.json.
# - Timeout budget: 2400 (Kaggle) + 1200 (HF) + 600 (fallback) = 4200s <= 4500s job.
# - job/status guard: KeyError nahi, summary hamesha banti hai.
# - audio_file summary mein sirf basename.
name: ace-song
on:
  workflow_dispatch:
    inputs:
      lyrics:
        description: "Gaane ke lyrics (har line | se alag; khaali = Rishabh ke diye hue)"
        required: false
        default: ""
      bpm:
        description: "BPM (khaali = 84 pakki recipe)"
        required: false
        default: ""
      duration:
        description: "Gaane ki lambai second mein (khaali = 60)"
        required: false
        default: ""
      style:
        description: "Style prompt (khaali = pakki sad-ballad recipe)"
        required: false
        default: ""
      route:
        description: "auto = Kaggle pehle, HF backup; kaggle/official/fallback = sirf wahi"
        required: false
        default: "auto"
        type: choice
        options: ["auto", "kaggle", "official", "fallback"]
# Ek samay par ek hi run — do run saath chale toh quota dugna jalta hai.
concurrency:
  group: ace-song
  cancel-in-progress: false
permissions:
  contents: read
jobs:
  ace-song:
    runs-on: ubuntu-latest
    timeout-minutes: 75
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Secret jaanch (value kabhi print nahi)
        env:
          HF_TOKEN: ${{ secrets.HF_TOKEN }}
          KAGGLE_USERNAME: ${{ secrets.KAGGLE_USERNAME }}
          KAGGLE_KEY: ${{ secrets.KAGGLE_KEY }}
        run: |
          if [ -z "$KAGGLE_USERNAME" ] || [ -z "$KAGGLE_KEY" ]; then
            echo "::warning::Kaggle secret khaali hai — HF backup chalega"
          else
            echo "Kaggle secret maujood hai (value nahi dikhayi) — primary chalega"
          fi
          if [ -z "$HF_TOKEN" ]; then
            echo "::warning::HF_TOKEN khaali hai — HF backup band rahega"
          fi
          if { [ -z "$KAGGLE_USERNAME" ] || [ -z "$KAGGLE_KEY" ]; } && [ -z "$HF_TOKEN" ]; then
            echo "::error::Kaggle aur HF dono secret khaali hain — gaana nahi banega"
            exit 1
          fi
      - name: ACE-Step generation (Rishabh ke lyrics, recipe pakki)
        env:
          ACE_ENABLED: "true"
          # HF budget 1200s (20 min) — Kaggle 2400 + HF 1200 + fallback 600 = 4200s <= 4500s job
          ACE_TIMEOUT: "1200"
          ACE_LYRICS: ${{ inputs.lyrics }}
          ACE_BPM: ${{ inputs.bpm }}
          ACE_DURATION: ${{ inputs.duration }}
          ACE_STYLE: ${{ inputs.style }}
          ACE_ROUTE: ${{ inputs.route }}
          HF_TOKEN: ${{ secrets.HF_TOKEN }}
          KAGGLE_USERNAME: ${{ secrets.KAGGLE_USERNAME }}
          KAGGLE_KEY: ${{ secrets.KAGGLE_KEY }}
        run: |
          python - <<'PY'
          import json, os, re, sys, threading, time

          # --- Secret scrub (summary/error mein kabhi raw secret nahi) ---
          SECRET_ENV_KEYS = ("HF_TOKEN", "KAGGLE_KEY", "KAGGLE_USERNAME")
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

          # --- Markdown fence safe (``` todne se bachao) ---
          def md_safe(text):
              return text.replace("`", "'")

          # --- Timeout wrapper (daemon thread — main exit par mar jaata hai) ---
          def run_with_timeout(fn, timeout, label):
              box = {}
              def target():
                  try:
                      box["value"] = fn()
                  except Exception as e:
                      box["error"] = e
              t = threading.Thread(target=target, daemon=True)
              t.start()
              t.join(timeout)
              if t.is_alive():
                  return {"status": "error", "space": label,
                          "error": f"{label} timeout after {timeout}s"}
              if "error" in box:
                  return {"status": "error", "space": label,
                          "error": f"{label}: {box['error']}"}
              return box["value"]

          sys.path.insert(0, "pipeline")
          sys.path.insert(0, "pipeline/ace_kaggle")
          import reel_factory as rf

          # Khaali input env mein khaali string aati hai; ace_payload
          # ACE_BPM/ACE_DURATION ko int() karta hai — khaali par phatega,
          # isliye khaali env yahi hata do (recipe default lagega).
          for k in ("ACE_BPM", "ACE_DURATION", "ACE_STYLE", "ACE_LYRICS"):
              if not os.environ.get(k, "").strip():
                  os.environ.pop(k, None)

          # --- Lyrics cap (early fail — payload banne se pehle) ---
          MAX_LYRICS_LINES = 40
          MAX_LYRICS_CHARS = 8000
          lyrics_raw = os.environ.get("ACE_LYRICS", "")
          if lyrics_raw.strip():
              lines = [ln for ln in lyrics_raw.split("|") if ln.strip()]
              total_chars = sum(len(ln) for ln in lines)
              if len(lines) > MAX_LYRICS_LINES:
                  print(f"::error::Lyrics line count {len(lines)} > {MAX_LYRICS_LINES} cap — chhota karo")
                  sys.exit(1)
              if total_chars > MAX_LYRICS_CHARS:
                  print(f"::error::Lyrics total chars {total_chars} > {MAX_LYRICS_CHARS} cap — chhota karo")
                  sys.exit(1)

          payload = rf.ace_payload(rf.current_lyrics(allow_legacy_sample=True))
          route = os.environ.get("ACE_ROUTE") or "auto"
          job = None

          # --- Timeout budget (sab hisaab seconds mein) ---
          # Job timeout: 75 min = 4500s
          # Setup/upload overhead reserve: 300s
          # => Generation budget: 4200s
          #   Kaggle primary: 2400s (40 min)
          #   HF official (ACE_TIMEOUT): 1200s (20 min)
          #   Fallback Spaces: 600s (10 min)
          #   Total: 2400+1200+600 = 4200s <= 4200s ✓
          TOTAL_BUDGET = 4200
          KAGGLE_BUDGET = 2400
          HF_BUDGET = 1200
          FALLBACK_BUDGET = 600
          start = time.time()
          def remaining():
              return TOTAL_BUDGET - (time.time() - start)
          def phase_budget(cap):
              rem = remaining()
              if rem < 60:
                  return 0
              return min(cap, rem)
          def guarded_call(fn, cap, label):
              budget = phase_budget(cap)
              if budget <= 0:
                  return {"status": "error", "space": label,
                          "error": "Total time budget exhausted before " + label}
              return run_with_timeout(fn, budget, label)

          try:
              if route in ("auto", "kaggle"):
                  # Faisla 15 Dec: Kaggle pehle, HF backup.
                  import kaggle_api
                  if kaggle_api.configured(os.environ):
                      kjob = {"id": "ace-song",
                              "lyrics": payload["lyrics"],
                              "style": payload["style"], "bpm": payload["bpm"],
                              "duration": payload["duration"],
                              "vocal_language": payload.get("vocal_language", "hi"),
                              "seed": -1}
                      kres = guarded_call(
                          lambda: kaggle_api.run_song_job(
                              kjob, "output/ace_step_test", env=os.environ),
                          KAGGLE_BUDGET, "kaggle-primary")
                      print("kaggle:", scrub(str(kres.get("status") if isinstance(kres, dict) else kres)))
                      if isinstance(kres, dict) and kres.get("status") == "audio-ready":
                          job = {"status": "audio-ready",
                                 "audio_file": kres.get("audio_file"),
                                 "space": "kaggle-primary"}
                      elif route == "kaggle":
                          err = kres.get("error") if isinstance(kres, dict) else str(kres)
                          job = {"status": kres.get("status") if isinstance(kres, dict) else "error",
                                 "error": scrub(str(err))[:500],
                                 "space": "kaggle-primary"}
                  elif route == "kaggle":
                      job = {"status": "error", "space": "kaggle-primary",
                             "error": "Kaggle secret nahi hai"}
                  else:
                      print("Kaggle secret nahi — HF backup chalega")

              if job is None and route == "fallback":
                  import ace_spaces
                  job = guarded_call(
                      lambda: ace_spaces.submit_with_fallback(payload, "output/ace_step_test"),
                      FALLBACK_BUDGET, "fallback-spaces")
                  if not isinstance(job, dict):
                      job = {"status": "error", "space": "fallback-spaces", "error": str(job)}
              elif job is None:
                  job = guarded_call(
                      lambda: rf.ace_submit(payload, "output/ace_step_test"),
                      HF_BUDGET, "hf-official")
                  if not isinstance(job, dict):
                      job = {"status": "error", "space": "hf-official", "error": str(job)}
                  err = str(job.get("error") or job.get("generation_status") or "")
                  # Auto fallback: official Space model-init/down ho toh
                  # doosre Spaces khud try. Quota khatm ho toh nahi —
                  # quota caller-wise ek hi hai, jalana bekaar hai.
                  if route == "auto" and job.get("status") != "audio-ready" \
                          and "quota" not in err.lower() \
                          and "exceeded" not in err.lower():
                      import ace_spaces
                      fb = guarded_call(
                          lambda: ace_spaces.submit_with_fallback(payload, "output/ace_step_test"),
                          FALLBACK_BUDGET, "fallback-spaces")
                      if not isinstance(fb, dict):
                          fb = {"status": "error", "space": "fallback-spaces", "error": str(fb)}
                      fb["official_error"] = scrub(err)[:500]
                      job = fb
          except Exception as e:
              # Summary hamesha bane — koi bhi unexpected crash par
              job = {"status": "error", "space": "internal", "error": scrub(str(e))[:500]}

          # --- Summary hamesha bane (status key na ho toh bhi) ---
          if not isinstance(job, dict):
              job = {"status": "error", "error": str(job)}
          audio_path = job.get("audio_file") or ""
          summary = {k: job.get(k) for k in
                     ("status", "auth", "space", "audio_file",
                      "audio_bytes", "generation_status", "seed", "error")}
          if audio_path:
              summary["audio_file"] = os.path.basename(audio_path)
          # Scrub + error cap
          for k in ("error", "official_error", "generation_status"):
              if summary.get(k):
                  summary[k] = scrub(str(summary[k]))[:500]
          summary_json = json.dumps(summary, ensure_ascii=False, indent=2)
          summary_json = scrub(summary_json)
          print(summary_json)
          with open(os.environ["GITHUB_STEP_SUMMARY"], "a",
                    encoding="utf-8") as f:
              f.write("## ACE-Step nateeja\n\n```json\n"
                      + md_safe(summary_json)
                      + "\n```\n")
          sys.exit(0 if job.get("status") == "audio-ready" else 1)
          PY
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: ace-song
          # Allowlist: sirf audio + json (manifest). Poori dir nahi.
          path: |
            output/ace_step_test/*.mp3
            output/ace_step_test/*.wav
            output/ace_step_test/*.flac
            output/ace_step_test/*.ogg
            output/ace_step_test/*.m4a
            output/ace_step_test/*.json
          if-no-files-found: warn
          retention-days: 14
```

---

# 2. Offline test: `pipeline/tests/test_ace_song_workflow_hardening_15dec.py`

```python
"""
Offline test: ace-song workflow hardening (15 Dec 2026)
=======================================================

Kya jaanchta hai (checks):
- Workflow YAML parse hota hai aur required structure hai:
  permissions=contents:read, concurrency group=ace-song,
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
import yaml

WORKFLOW_PATH = os.path.join(
    os.path.dirname(__file__), "..", "..", ".github", "workflows", "ace-song.yml"
)

# YAML 1.1 `on` ko True parse karta hai — string key banao
class WorkflowLoader(yaml.SafeLoader):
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

WorkflowLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping
)

# --- Workflow inline logic ki copy (ace-song.yml jaisi hi) ---
SECRET_ENV_KEYS = ("HF_TOKEN", "KAGGLE_KEY", "KAGGLE_USERNAME")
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
    lines = [ln for ln in lyrics_raw.split("|") if ln.strip()]
    total_chars = sum(len(ln) for ln in lines)
    if len(lines) > MAX_LYRICS_LINES:
        return False, f"lines {len(lines)} > {MAX_LYRICS_LINES}"
    if total_chars > MAX_LYRICS_CHARS:
        return False, f"chars {total_chars} > {MAX_LYRICS_CHARS}"
    return True, ""

# --- Helpers ---
def load_workflow():
    with open(WORKFLOW_PATH, encoding="utf-8") as f:
        return yaml.load(f, Loader=WorkflowLoader)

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
    assert wf["concurrency"]["group"] == "ace-song"
    assert wf["concurrency"]["cancel-in-progress"] is False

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
    wf = load_workflow()
    gen = get_step(wf, "ACE-Step generation")
    run_script = gen["run"]
    assert "def scrub(" in run_script
    assert "def md_safe(" in run_script
    assert "run_with_timeout" in run_script
    assert "MAX_LYRICS_LINES = 40" in run_script
    assert "MAX_LYRICS_CHARS = 8000" in run_script
    assert "TOTAL_BUDGET = 4200" in run_script
    assert "KAGGLE_BUDGET = 2400" in run_script
    assert "HF_BUDGET = 1200" in run_script
    assert "FALLBACK_BUDGET = 600" in run_script
    assert "GITHUB_STEP_SUMMARY" in run_script
    assert 'job.get("status")' in run_script
    assert "except Exception as e:" in run_script
    assert "os.path.basename" in run_script
    assert "ACE_TIMEOUT" in gen["env"]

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
    assert "value nahi dikhayi" in run_script

# --- Standalone runner (pytest ke bina bhi chale) ---
if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except Exception as e:
            failed += 1
            print(f"FAIL {t.__name__}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
```

---

# 3. Behaviour badlav (owner ko batana hai)

1. **Lyrics cap (naya early fail):** `ACE_LYRICS` ab max 40 lines aur 8000 total chars tak. Zyada ho toh generation shuru hone se pehle exit 1, saaf `::error::` message. Pehle 500 lines tak chalti thi — quota/payload jal sakta tha.
2. **Secret scrub (naya):** Summary aur stdout dono mein ab secrets redact hote hain — env secret values (`HF_TOKEN`, `KAGGLE_KEY`, `KAGGLE_USERNAME`) + patterns (`hf_`, `ghp_`, `gsk_`, `AIza`, `api_key`). Pehle error verbatim jaata tha (fake `hf_` token summary mein dikha).
3. **Markdown fence safe:** Summary ke ` ```json ` block mein backticks replace hote hain (`'` se), taaki error mein ` ``` ` ho toh fence na toote.
4. **Error cap:** Har error/generation_status field 500 chars tak trim.
5. **Artifact allowlist:** `upload-artifact` ab sirf audio (`*.mp3`/`*.wav`/`*.flac`/`*.ogg`/`*.m4a`) aur `*.json` uthata hai. Pehle poori `output/ace_step_test/` uth jaati thi — koi bhi file artifact ban jaati thi.
6. **Timeout budget clear:** Ab explicit budget: Kaggle 2400s + HF 1200s + fallback 600s = 4200s (70 min) ≤ job timeout 75 min. Pehle Kaggle 2700s + HF 1500s + fallback (koi cap nahi) — kul budget saaf nahi tha, job beech mein kat sakta tha bina summary/artifact ke.
7. **job/status guard:** job dict mein `status` key na ho toh ab KeyError crash nahi — `job.get("status")` use hota hai, aur summary hamesha banti hai (try/except + hamesha write).
8. **audio_file basename:** Summary mein ab sirf file naam (basename), poora path nahi.
9. **ACE_TIMEOUT 1500 → 1200:** HF budget 20 min tak, taaki total budget fit ho.

---

# 4. NOT VERIFIED

1. **Actions SHA pins:** `actions/checkout@v4`, `actions/setup-python@v5`, `actions/upload-artifact@v4` — asal commit SHA verify nahi kiye. Owner ko SHA-pin karna hoga (NOT VERIFIED).
2. **Kaggle API shape:** `kaggle_api.configured` / `run_song_job` — asal signature aur poll behaviour verify nahi; workflow ke existing code par bharosa.
3. **HF shape:** `reel_factory.ace_payload` / `current_lyrics` / `ace_submit`, `ace_spaces.submit_with_fallback` — asal behaviour verify nahi.
4. **Asal GitHub run:** Yeh hardened version kisi live repo par run nahi hua — sirf static analysis + offline test.
5. **Timeout wrapper (daemon thread):** `run_with_timeout` ka production behaviour (thread kill, resource cleanup) live test nahi hua. Daemon thread main exit par mar jaata hai, par Kaggle server-side job chalta rah sakta hai (quota consume).
6. **Lyrics cap numbers:** 40 lines / 8000 chars — yeh arbitrary caps hain; owner ko confirm karna hoga ki yeh product requirements ke hisaab se sahi hain.