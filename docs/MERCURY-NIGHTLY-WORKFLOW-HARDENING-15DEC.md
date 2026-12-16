# Mercury Draft — nightly Workflow Hardening (15 Dec 2026)

Draft hai, asal `.github/workflows/nightly.yml` apply **nahi** kiya. Ab **8 unapplied draft** hain (7 pehle + ye); 10 wala limit nahi aaya, repeat gap nahi.

## Gap (probe se sabit, repeat nahi)
`.github/workflows/nightly.yml` par dedicated semantic hardening draft pehle nahi tha (nightly_run/pack module hardening alag ho chuka; workflow bacha tha). Probe (asal file): ref guard nahi, pack `if-no-files-found: warn`, dono media artifact poori directory, dispatch-only `if` 2 jagah (probe + ACE), numpy unpinned.
- `workflow_dispatch` par main-ref guard nahi — kisi branch se dispatch par us branch ka code saare secrets (SUPABASE_SERVICE_ROLE_KEY, YT_REFRESH_*, IG_TOKEN_* samet) ke saath chalta; `POSTING_ENABLED=false` env branch code ignore kar sakta tha.
- `upload-artifact` allowlist nahi: `output/generation/` aur `ace-out/` poori directory — sidecar/secret-naam file bhi artifact ban sakti thi.
- Schedule run par saboot gate nahi: MP4 ffprobe sirf dispatch par; pack artifact warn — schedule bina pack/sync ke hara ho sakta tha.
- Lazmi secret preflight nahi: SUPABASE missing par sync chup-chaap skip, run green, app update nahi.
- Timeout budget saaf nahi: job 45 min, main step par apna timeout nahi, ACE 18 min alag.
- `requirements-render.txt` mein numpy unpinned (baaki pin).
- ACE `continue-on-error` + summary print mein error/route bina scrub.

## Mercury
Low, max 65536, ek call, kul **24,355 token** (prompt 3,613 + completion 20,742), finish stop.
Muse sudhaar (as-is nahi liya): artifact allowlist Mercury ne sirf `*.mp4` rakhi thi — gaana MP3/WAV aur thumbnail kho jata; media ext (mp4/mp3/wav/jpg/png/json, ace-out mein mp4/mp3/wav/json) tak badhaya. Test mein yaml `on` -> `True` (YAML 1.1) chook thi, sudhaari. Secret naam asal file se bilkul mel (diff khaali), taale barkarar.

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
- Hardened YAML parse ok; inline Python 3 block compile ok.
- Naya test **13/13 PASS** (sudhaar ke baad; pehle 12/13, ek `on` chook).
- Probe dobara asal file par upar wale gap sabit.

## Behaviour owner ko batana hai
Dispatch sirf `main` se (branch dispatch fail); job timeout 45→60 min, main step 25 min cap (7 job render 25 min se zyada lage toh kat sakta hai — apply lane asal samay jaanche); pack artifact na mile toh run FAIL; MP4 probe schedule par bhi (generation job ho tabhi lazmi); SUPABASE secret missing par run FAIL (pehle skip); **numpy pin na ho toh run FAIL — apply se pehle requirements-render.txt mein asal numpy version pin karna lazmi, warna nightly band**; ACE fail par run FAIL (continue-on-error hata, status done na ho toh exit 1) — gaana quota fail par poora run laal hoga, owner confirm kare.

## NOT VERIFIED
Asal GitHub run, `output/generation/` asal layout/glob mel, media_probe zero-MP4 vyavhaar (wrapper summary se tolerate karta hai), main step 25 min paryapt hai ya nahi, Actions SHA pin (nakli SHA nahi likha). Kuch post/push/deploy/network nahi, posting taale band (`POSTING_ENABLED: "false"`, `POSTING_NOT_BEFORE: "2026-12-17"`).

---

# 1. Hardened `.github/workflows/nightly.yml` (full file)

```yaml
# Raat ka official chakkar — bot scroll/scrape kabhi nahi.
# Repo Rishabh ke GitHub par PRIVATE. Private free limit 2,000 Linux
# minute/mahina — pack halka hai; queued generation job ho tabhi render
# hota hai (ek raat mein manifest quota 7 tak: Snap 3, FrameWala 2, RamTech 2).
# SECRETS (GitHub repo Settings > Secrets, code/browser mein kabhi nahi):
# GROQ_API_KEY, GEMINI_API_KEY, CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN,
# ZHIPU_API_KEY (gen_images CogView portrait route — secret abhi banana hai,
#   bina iske Zhipu route nightly mein bhi band rahega; 14 Dec jaanch),
# HF_TOKEN, PIXABAY_API_KEY, TELEGRAM_BOT_TOKEN,
# YOUTUBE_API_KEY, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET,
# YT_REFRESH_SNAP, YT_REFRESH_RAMTECH, YT_REFRESH_EDITING,
# IG_TOKEN_SNAP, IG_TOKEN_RAMTECH, IG_TOKEN_EDITING,
# NVIDIA_API_KEY (Nemotron, channel-manager key; expiry Dec 2027),
# TELEGRAM_CHAT_ID (bot ko hi ke baad getUpdates se),
# SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY (Bug 2, 14 Dec 2026: nightly
#   pack seedha Supabase app_state mein likhta hai, manual import khatm.
#   Service role key SIRF yahan GitHub Secret mein — browser/app/chat
#   mein kabhi nahi. Na ho toh sync saaf skip + artifact fallback.)
# POSTING GATE (Rishabh, 14 Dec 2026): 16 Dec tak kuch post nahi.
# POSTING_ENABLED=false + POSTING_NOT_BEFORE=2026-12-17 (16 tak band, 16 ke baad final OK) dono taale.
# Chalu karna ho toh Rishabh ke final OK ke baad hi POSTING_ENABLED=true.
#
# HARDENING (15 Dec 2026):
# - workflow_dispatch sirf main branch se (ref guard).
# - Artifact allowlist: sirf *.mp4 files (sidecar/secret-naam files nahi).
# - nightly-pack if-no-files-found=error (schedule bina pack green nahi).
# - MP4 ffprobe saboot ab har run par (schedule par bhi).
# - Lazmi secret preflight (SUPABASE_URL/SERVICE_ROLE missing = fail).
# - Step-level timeout budget (main 25m, ACE 18m, probe 5m, job 60m).
# - numpy pin preflight (requirements-render.txt).
# - ACE step continue-on-error hataya + error/route scrub.
name: nightly-channel-loop
on:
  schedule:
    - cron: "30 20 * * *"   # 02:00 IST
  workflow_dispatch:
permissions:
  contents: read
concurrency:
  group: nightly-channel-loop
  cancel-in-progress: false
jobs:
  trends-and-prompts:
    runs-on: ubuntu-latest
    timeout-minutes: 60
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false

      - name: Guard — dispatch sirf main branch se
        if: github.event_name == 'workflow_dispatch' && github.ref != 'refs/heads/main'
        run: |
          echo "::error::workflow_dispatch sirf main branch se chalta hai (current: ${{ github.ref }})"
          exit 1

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Preflight — lazmi secrets (SUPABASE)
        timeout-minutes: 2
        env:
          SUPABASE_URL: ${{ secrets.SUPABASE_URL }}
          SUPABASE_SERVICE_ROLE_KEY: ${{ secrets.SUPABASE_SERVICE_ROLE_KEY }}
        run: |
          if [ -z "$SUPABASE_URL" ] || [ -z "$SUPABASE_SERVICE_ROLE_KEY" ]; then
            echo "::error::SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY missing — sync skip nahi hoga"
            exit 1
          fi
          echo "SUPABASE secrets present"

      - name: Preflight — numpy pin (requirements-render.txt)
        timeout-minutes: 2
        run: |
          if ! grep -Eq '^numpy==[0-9]+\.[0-9]+\.[0-9]+' requirements-render.txt; then
            echo "::error::numpy unpinned in requirements-render.txt (baaki pin hain)"
            exit 1
          fi
          echo "numpy pinned ok"

      - name: Render deps (ffmpeg + fonts — runner par bharosa nahi)
        timeout-minutes: 8
        run: |
          pip install --quiet -r requirements-render.txt
          sudo apt-get update -qq
          # Run #5 jad (14 Dec): ubuntu runner par ffmpeg tha hi nahi,
          # render wahi gira. Ab pakka install + asal jaanch neeche.
          sudo apt-get install -y -qq ffmpeg fonts-noto-core fonts-noto-extra fonts-dejavu-core
          ffmpeg -version | head -1
          ffprobe -version | head -1
          ffmpeg -hide_banner -encoders 2>/dev/null | grep -q libx264
          ffmpeg -hide_banner -encoders 2>/dev/null | grep -qw aac
          python3 - <<'PYEOF'
          import sys; sys.path.insert(0, "pipeline")
          import reel_factory as rf
          checks = rf.font_check()
          for name, c in checks.items():
              print(name, c)
          bad = [n for n, c in checks.items() if not c["ok"]]
          if bad:
              raise SystemExit(f"font asal load fail: {bad}")
          import edge_tts, websockets
          print("edge-tts/websockets import ok")
          PYEOF

      - name: Nightly chakkar (pack + queued job + Supabase sync)
        timeout-minutes: 25
        env:
          POSTING_ENABLED: "false"
          POSTING_NOT_BEFORE: "2026-12-17"
          # Song job asal raasta: official Space, fail par fallback
          # Spaces; quota khatm par fallback band (code mein gate).
          # Ek raat ek gaana — ZeroGPU quota ~5 min/roz.
          ACE_ROUTE: "auto"
          ACE_SONGS_PER_NIGHT: "1"
          ACE_TIMEOUT: "1200"
          # Har nightly prompt ka thumbnail: Snap FLUX bg + Pillow
          # text, RamTech/FrameWala brand-rang (AI bg wahan BAN).
          THUMBNAIL_NIGHTLY: "true"
          GENERATION_JOBS_LIMIT: "7"  # manifest: Snap3+FrameWala2+RamTech2
          # Haath se Run workflow = asal MP4 saboot: queue khaali ho
          # toh ek test-reel job seed hoga (din mein ek). Schedule
          # par band — roz quota nahi jalega.
          ENSURE_REEL_JOB: ${{ github.event_name == 'workflow_dispatch' }}
          SUPABASE_URL: ${{ secrets.SUPABASE_URL }}
          SUPABASE_SERVICE_ROLE_KEY: ${{ secrets.SUPABASE_SERVICE_ROLE_KEY }}
          # Optional: app ki user-id row pakki karni ho toh ye secret
          # banao; na ho toh backend khud user-id row dhoondhta hai,
          # legacy 'rishabh' sirf fallback hai (supabase_sync.py).
          SUPABASE_STATE_ROW_ID: ${{ secrets.SUPABASE_STATE_ROW_ID }}
          SUPABASE_MEDIA_BUCKET: "media-temp"
          GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          CLOUDFLARE_ACCOUNT_ID: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}
          CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}
          ZHIPU_API_KEY: ${{ secrets.ZHIPU_API_KEY }}
          HF_TOKEN: ${{ secrets.HF_TOKEN }}
          # Kaggle gaana system khud chalata hai (kaggle_api) —
          # ek baar Kaggle API token bana kar ye do secret dalo.
          KAGGLE_USERNAME: ${{ secrets.KAGGLE_USERNAME }}
          KAGGLE_KEY: ${{ secrets.KAGGLE_KEY }}
          PIXABAY_API_KEY: ${{ secrets.PIXABAY_API_KEY }}
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          YOUTUBE_API_KEY: ${{ secrets.YOUTUBE_API_KEY }}
          GOOGLE_CLIENT_ID: ${{ secrets.GOOGLE_CLIENT_ID }}
          GOOGLE_CLIENT_SECRET: ${{ secrets.GOOGLE_CLIENT_SECRET }}
          YT_REFRESH_SNAP: ${{ secrets.YT_REFRESH_SNAP }}
          YT_REFRESH_RAMTECH: ${{ secrets.YT_REFRESH_RAMTECH }}
          YT_REFRESH_EDITING: ${{ secrets.YT_REFRESH_EDITING }}
          IG_TOKEN_SNAP: ${{ secrets.IG_TOKEN_SNAP }}
          IG_TOKEN_RAMTECH: ${{ secrets.IG_TOKEN_RAMTECH }}
          IG_TOKEN_EDITING: ${{ secrets.IG_TOKEN_EDITING }}
          NVIDIA_API_KEY: ${{ secrets.NVIDIA_API_KEY }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
          TELEGRAM_ALERTS_ENABLED: "false"
          # Telegram archive (backend e): private archive channel ki id
          # secret mein dalne + ARCHIVE_ENABLED=true karne par hi bhejega
          TG_ARCHIVE_CHAT_ID: ${{ secrets.TG_ARCHIVE_CHAT_ID }}
          ARCHIVE_ENABLED: "false"
          # IG route: video_url = temp host (Litterbox/Supabase signed);
          # resumable sirf Facebook Login app pakka ho tab
          IG_UPLOAD_ROUTE: "video_url"
          # Remotion nightly mein band (GH minute + Chromium bhaari);
          # khaas motion-graphics local/haath se
          REMOTION_ENABLED: "false"
        run: python pipeline/nightly_run.py

      # Saboot gate — ab HAR run par (schedule bhi): agar generation
      # jobs hue hain toh asal MP4 hona hi chahiye. Agar koi job nahi
      # hui (quota khatm / kuch queue nahi) toh probe skip hota hai.
      # ChatGPT salah, 14 Dec; schedule coverage 15 Dec.
      - name: MP4 saboot jaanch (ffprobe)
        timeout-minutes: 5
        run: |
          python3 - <<'PY'
          import subprocess, sys, json
          r = subprocess.run(["python3", "pipeline/media_probe.py"])
          if r.returncode == 0:
              print("MP4 probe OK")
              sys.exit(0)
          # Probe fail — sirf tab tolerate jab koi generation job nahi hui
          try:
              s = json.load(open("nightly-summary.json"))
          except Exception:
              print("::error::no nightly-summary.json — probe fail")
              sys.exit(1)
          jobs = s.get("generation_jobs") or []
          if not jobs:
              print("No generation jobs — probe skipped")
              sys.exit(0)
          print("::error::probe failed with generation jobs present")
          sys.exit(1)
          PY

      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: nightly-pack
          path: |
            nightly-pack.json
            nightly-summary.json
          if-no-files-found: error
          retention-days: 14

      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: generation-media
          path: |
            output/generation/**/*.mp4
            output/generation/**/*.mp3
            output/generation/**/*.wav
            output/generation/**/*.jpg
            output/generation/**/*.png
            output/generation/**/*.json
          if-no-files-found: ignore
          retention-days: 14

      # ACE-Step gaya gaana — token yahi hai (GitHub Secret), local nahi.
      # Anonymous route 14 Dec fail hua (Space error null). Ek attempt.
      # Hardening 15 Dec: continue-on-error hataya — fail ho toh run
      # FAIL (silent skip nahi). Print mein error/route scrub — sirf
      # status dikhta hai.
      - name: ACE-Step song (SnapBakchod lyrics)
        # Sirf haath se Run workflow par — roz schedule par wahi gaana
        # dobara bana kar HF quota jalana band (14 Dec sudhaar).
        if: github.event_name == 'workflow_dispatch'
        timeout-minutes: 18
        env:
          ACE_TIMEOUT: "1200"
          HF_TOKEN: ${{ secrets.HF_TOKEN }}
        run: |
          python - <<'PY'
          import json, os, sys
          try:
              summ = json.load(open("nightly-summary.json"))
          except Exception:
              summ = {}
          # Run #10 jad: blocked song job par bhi ACE step skip ho
          # gaya, gaana bana hi nahi. Skip sirf tab jab gaana asal
          # mein ban gaya ho ya quota khatm ho (dobara try bekaar).
          ran = [j for j in summ.get("generation_jobs") or []
                 if (j.get("kind") == "song"
                     or str(j.get("route") or "").startswith("ace-"))
                 and (j.get("generation_status") == "done"
                      or "quota" in str(j.get("error") or "").lower())]
          if ran:
              # Scrub: sirf safe fields — raw error/route kabhi nahi
              print("ACE skip: gaana ban gaya / quota khatm "
                    f"({ran[0].get('id')}, "
                    f"{ran[0].get('generation_status')})")
              raise SystemExit(0)
          sys.path.insert(0, "pipeline")
          # Official Space band ho toh fallback bhi — auto route,
          # sirf ace_submit (official) nahi.
          import generation_jobs as gj
          import reel_factory as rf
          env = dict(os.environ, ACE_ROUTE="auto")
          job = gj._run_song(
              {"id": "ace-nightly", "lyrics": rf.current_lyrics()},
              "ace-out", env)
          # Scrub: status hi print, raw error/route nahi
          status = job["generation_status"]
          print("ace status:", status)
          if status != "done":
              raise SystemExit(1)
          PY

      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: ace-song
          path: |
            ace-out/**/*.mp4
            ace-out/**/*.mp3
            ace-out/**/*.wav
            ace-out/**/*.json
          if-no-files-found: ignore
          retention-days: 14
```

# 2. Test `pipeline/tests/test_nightly_workflow_hardening_15dec.py`

```python
"""Hardening tests for .github/workflows/nightly.yml (15 Dec 2026).

Reads the actual workflow file and asserts the hardening contracts:
- posting gate locked (POSTING_ENABLED=false, POSTING_NOT_BEFORE=2026-12-17)
- dispatch ref guard (main only)
- artifact allowlists (media ext only, poori directory nahi)
- nightly-pack requires files (error, not warn)
- required secret preflight (SUPABASE_URL / SERVICE_ROLE)
- step-level timeout budget
- ACE step: no continue-on-error, scrubbed output
- numpy pin preflight
"""

import unittest
import yaml
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "nightly.yml"


class TestNightlyWorkflowHardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wf = yaml.safe_load(WORKFLOW_PATH.read_text())
        cls.job = cls.wf["jobs"]["trends-and-prompts"]
        cls.steps = cls.job["steps"]

    def _step_by_name(self, prefix):
        for s in self.steps:
            if s.get("name", "").startswith(prefix):
                return s
        self.fail(f"no step starts with {prefix!r}")

    # --- posting gate ---

    def test_posting_gate_locked(self):
        nightly = self._step_by_name("Nightly chakkar")
        env = nightly["env"]
        self.assertEqual(env["POSTING_ENABLED"], "false")
        self.assertEqual(env["POSTING_NOT_BEFORE"], "2026-12-17")

    def test_schedule_cron_preserved(self):
        on = self.wf.get("on", self.wf.get(True))  # yaml 1.1: on -> True
        crons = [s["cron"] for s in on["schedule"]]
        self.assertIn("30 20 * * *", crons)

    def test_ensure_reel_job_only_dispatch(self):
        nightly = self._step_by_name("Nightly chakkar")
        self.assertEqual(
            nightly["env"]["ENSURE_REEL_JOB"],
            "${{ github.event_name == 'workflow_dispatch' }}",
        )

    # --- ref guard ---

    def test_dispatch_ref_guard(self):
        guard = self._step_by_name("Guard")
        cond = guard.get("if", "")
        self.assertIn("github.event_name == 'workflow_dispatch'", cond)
        self.assertIn("github.ref != 'refs/heads/main'", cond)
        self.assertIn("exit 1", guard.get("run", ""))

    # --- preflight ---

    def test_secret_preflight(self):
        pre = self._step_by_name("Preflight — lazmi secrets")
        env = pre.get("env", {})
        self.assertIn("SUPABASE_URL", env)
        self.assertIn("SUPABASE_SERVICE_ROLE_KEY", env)
        self.assertIn("exit 1", pre.get("run", ""))

    def test_numpy_preflight(self):
        pre = self._step_by_name("Preflight — numpy")
        run = pre.get("run", "")
        self.assertIn("grep", run)
        self.assertIn("numpy==", run)

    # --- artifacts ---

    def test_generation_media_allowlist(self):
        gen = next(s for s in self.steps
                   if s.get("with", {}).get("name") == "generation-media")
        path = gen["with"]["path"]
        self.assertIn("output/generation/**/*.mp4", path)
        self.assertIn("output/generation/**/*.mp3", path)
        self.assertNotIn("output/generation/\n", path + "\n")

    def test_ace_song_allowlist(self):
        ace = next(s for s in self.steps
                   if s.get("with", {}).get("name") == "ace-song")
        path = ace["with"]["path"]
        self.assertIn("ace-out/**/*.mp3", path)
        self.assertIn("ace-out/**/*.wav", path)

    def test_nightly_pack_requires_files(self):
        pack = next(s for s in self.steps
                    if s.get("with", {}).get("name") == "nightly-pack")
        self.assertEqual(pack["with"].get("if-no-files-found"), "error")

    # --- timeout budget ---

    def test_job_timeout_at_least_60(self):
        self.assertGreaterEqual(self.job.get("timeout-minutes", 0), 60)

    def test_step_timeouts_explicit(self):
        nightly = self._step_by_name("Nightly chakkar")
        self.assertIn("timeout-minutes", nightly)
        self.assertLessEqual(nightly["timeout-minutes"], 30)
        ace = self._step_by_name("ACE-Step")
        self.assertIn("timeout-minutes", ace)
        probe = self._step_by_name("MP4 saboot")
        self.assertIn("timeout-minutes", probe)

    # --- ACE hardening ---

    def test_ace_no_continue_on_error(self):
        ace = self._step_by_name("ACE-Step")
        self.assertNotIn("continue-on-error", ace)

    def test_ace_output_scrubbed(self):
        ace = self._step_by_name("ACE-Step")
        run = ace.get("run", "")
        self.assertNotIn("generation_error", run)
        for line in run.splitlines():
            if line.strip().startswith("print"):
                self.assertNotIn("error", line)
                self.assertNotIn("route", line)


if __name__ == "__main__":
    unittest.main()
```
