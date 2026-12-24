# Mercury Draft — checklist-ops.yml Workflow Hardening (15 Dec 2026)

Cycle sthiti: ye **10th unapplied draft** hai — limit aa gaya, **Mercury yahin ruka, ab pehle saare 10 draft apply karne hain, uske baad hi naya gap cycle.**
Asal workflow/module apply NAHI kiya. Draft /tmp overlay mein jaancha gaya.

## Gap (probe se sabit, repeat nahi)
`.github/workflows/checklist-ops.yml` par dedicated semantic hardening pehle nahi tha (pipeline/checklist_ops.py module hardening alag ho chuka tha).
- Schedule (09:00 IST roz, Sunday 23:30 IST) par `python pipeline/checklist_ops.py` ka `__main__` `ops_report(topics)` default `allow_network=False, send_morning_alert=False` se bulata tha — keep-alive aur subah alert asal mein chalte hi nahi, phir bhi exit 0 hara tick. Nakli safalta.
- Report JSON `[:4000]` kat kar print, koi GITHUB_STEP_SUMMARY/artifact nahi, subsystem fail par bhi exit 0.
- `workflow_dispatch` par main-ref guard nahi — kisi branch ka code saare secrets (SUPABASE_SERVICE_ROLE_KEY, IG_TOKEN_*, META_APP_SECRET, TELEGRAM_BOT_TOKEN) ke saath chal sakta tha, jabki defaults band hone se ye istemal hi nahi hote the.
- Lazmi secret preflight nahi — SUPABASE missing par bhi green.
- Gehri chook probe mein mili: `morning_alert()` send_alert dry-run/fail par bhi `ok=True, sent=True` bolta hai (asal sthiti `status.ok` mein hai) — __main__ ko wahi jaanchna hoga, warna alert chalu karke bhi nakli hara rahega.

## Mercury
Low, max 65536, ek-ek call, 2 round kul **57,181 token** (37,818 + 19,363).
- R1: workflow sahi aaya, par __main__ patch mein invented `report["subsystems"]` shape tha (asal keys: plans/supabase_keepalive/meta_refresh/self_improvement/morning_alert) — bad hamesha khaali, exit hamesha 0. As-is reject.
- R2 corrected: asal keys, SKIPPED band subsystem, pacing NOT_VERIFIED exit-wajah nahi. Par test `-m pipeline.checklist_ops` chalata tha (asal repo mein growth_pack bare-import se tootta hai) aur `--report-file` argparse tha jo workflow env se mel nahi khata.
- Muse splice adaptations (draft code mein shamil): argparse hata kar `CHECKLIST_REPORT_FILE` env (default checklist-report.json, artifact se mel), `__main__` mein `import sys`, morning_alert safalta ke liye `status.ok is True` lazmi, test script-path se chalata hai + saaf env + structural workflow jaanch (comment hata kar).

## Jaanch (offline /tmp overlay, asal code untouched, network-zero)
- Hardened YAML parse ok, module+test compile ok.
- Adapted contract test **7/7 PASS** nayi fileon par; purani workflow+module par **6/7 FAIL**.
- Band subsystem SKIPPED + meta tareekh ho toh exit 0; meta fail / network chalu+keepalive down / telegram chalu+alert na gaya toh exit 1; pura report >4000 akshar file mein; summary mein secret-shape nahi.

## Hardened workflow draft
```yaml
# Checklist ops chakkar — keep-alive, token jaanch, subah alert.
# Posting yahan kabhi nahi hota; sirf jaanch/khabar. Secrets naam hi,
# value GitHub Secrets mein. TELEGRAM_ALERTS_ENABLED tabhi true karo
# jab TELEGRAM_CHAT_ID secret dal jaye.
# 15 Dec 2026: IG token jaanch (IG_TOKEN_SNAP/RAMTECH/EDITING) +
# META_APP_ID/SECRET (meta_token_refresh) env mein pass — sirf jaanch ke liye.
# Posting locks BAND hi rahenge: POSTING_ENABLED=false +
# POSTING_NOT_BEFORE=2026-12-17; Rishabh ke final OK bina mat kholo.
# Cron pakka: 30 3 UTC = 09:00 IST roz; 0 18 UTC Sunday = 23:30 IST.
#
# HARDENING (15 Dec 2026):
# - workflow_dispatch sirf main branch se.
# - Secret preflight: jo secret asal istemal ho wahi lazmi; whitespace-only fail.
# - TELEGRAM_ALERTS_ENABLED / ARCHIVE_ENABLED / CHECKLIST_ALLOW_NETWORK
#   default false; owner true kare toh module asal mein kaam karta hai
#   aur fail ho toh laal.
# - Report pura JSON file mein (truncate nahi); summary GITHUB_STEP_SUMMARY
#   mein; subsystem status (FAILED/NOT_VERIFIED) par exit 1.
# - SUPABASE_SERVICE_ROLE_KEY env se hata diya — defaults band hone par
#   istemal hi nahi hota tha (fallback path active nahi). Zaroorat ho toh
#   wapas add karo aur preflight mein daalo.
name: checklist-ops
on:
  schedule:
    - cron: "30 3 * * *"    # 09:00 IST subah approval alert + keep-alive
    - cron: "0 18 * * 0"    # Sunday 23:30 IST self-improvement review
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: checklist-ops
  cancel-in-progress: false

jobs:
  ops:
    runs-on: ubuntu-latest
    timeout-minutes: 10   # saaf budget: 10 min
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      # --- Manual dispatch sirf main branch se ---
      - name: Enforce main branch for workflow_dispatch
        if: github.event_name == 'workflow_dispatch'
        shell: bash
        run: |
          if [[ "${{ github.ref }}" != "refs/heads/main" ]]; then
            echo "::error::workflow_dispatch is only allowed from main (got ${{ github.ref }})."
            exit 1
          fi
          echo "Dispatch from main confirmed."

      # --- Secret preflight: jo secret asal istemal ho wahi lazmi ---
      - name: Secret preflight (mandatory secrets)
        shell: bash
        env:
          SUPABASE_URL: ${{ secrets.SUPABASE_URL }}
          SUPABASE_ANON_KEY: ${{ secrets.SUPABASE_ANON_KEY }}
          IG_TOKEN_SNAP: ${{ secrets.IG_TOKEN_SNAP }}
          IG_TOKEN_RAMTECH: ${{ secrets.IG_TOKEN_RAMTECH }}
          IG_TOKEN_EDITING: ${{ secrets.IG_TOKEN_EDITING }}
          META_APP_ID: ${{ secrets.META_APP_ID }}
          META_APP_SECRET: ${{ secrets.META_APP_SECRET }}
          META_TOKEN_ISSUED_AT: ${{ secrets.META_TOKEN_ISSUED_AT }}
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
          TG_ARCHIVE_CHAT_ID: ${{ secrets.TG_ARCHIVE_CHAT_ID }}
          TELEGRAM_ALERTS_ENABLED: "false"
          ARCHIVE_ENABLED: "false"
        run: |
          set -u
          # Always-mandatory secrets (whitespace-only counts as missing)
          for var in \
            SUPABASE_URL SUPABASE_ANON_KEY \
            IG_TOKEN_SNAP IG_TOKEN_RAMTECH IG_TOKEN_EDITING \
            META_APP_ID META_APP_SECRET META_TOKEN_ISSUED_AT
          do
            val="${!var:-}"
            if [[ -z "${val//[[:space:]]/}" ]]; then
              echo "::error::Missing mandatory secret/env: ${var}"
              exit 1
            fi
          done
          # Conditional: agar alerts on hain toh Telegram secrets lazmi
          if [[ "${TELEGRAM_ALERTS_ENABLED}" == "true" ]]; then
            for var in TELEGRAM_BOT_TOKEN TELEGRAM_CHAT_ID; do
              val="${!var:-}"
              if [[ -z "${val//[[:space:]]/}" ]]; then
                echo "::error::TELEGRAM_ALERTS_ENABLED=true but ${var} is missing"
                exit 1
              fi
            done
          fi
          # Conditional: agar archive on hai toh archive chat id lazmi
          if [[ "${ARCHIVE_ENABLED}" == "true" ]]; then
            val="${TG_ARCHIVE_CHAT_ID:-}"
            if [[ -z "${val//[[:space:]]/}" ]]; then
              echo "::error::ARCHIVE_ENABLED=true but TG_ARCHIVE_CHAT_ID is missing"
              exit 1
            fi
          fi
          echo "Secret preflight OK."

      # --- Asal report run ---
      - name: Checklist ops report
        env:
          SUPABASE_URL: ${{ secrets.SUPABASE_URL }}
          SUPABASE_ANON_KEY: ${{ secrets.SUPABASE_ANON_KEY }}
          IG_TOKEN_SNAP: ${{ secrets.IG_TOKEN_SNAP }}
          IG_TOKEN_RAMTECH: ${{ secrets.IG_TOKEN_RAMTECH }}
          IG_TOKEN_EDITING: ${{ secrets.IG_TOKEN_EDITING }}
          META_APP_ID: ${{ secrets.META_APP_ID }}
          META_APP_SECRET: ${{ secrets.META_APP_SECRET }}
          META_TOKEN_ISSUED_AT: ${{ secrets.META_TOKEN_ISSUED_AT }}
          # Telegram secrets sirf tab consume hote hain jab
          # TELEGRAM_ALERTS_ENABLED=true (owner faisla). Abhi false.
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
          TELEGRAM_ALERTS_ENABLED: "false"
          # Archive chat id sirf tab jab ARCHIVE_ENABLED=true. Abhi false.
          TG_ARCHIVE_CHAT_ID: ${{ secrets.TG_ARCHIVE_CHAT_ID }}
          ARCHIVE_ENABLED: "false"
          # Posting locks BAND — kabhi mat kholo.
          POSTING_ENABLED: "false"
          POSTING_NOT_BEFORE: "2026-12-17"
          # Keep-alive network call sirf tab jab owner true kare. Abhi false.
          CHECKLIST_ALLOW_NETWORK: "false"
          # Report/summary file paths
          CHECKLIST_REPORT_FILE: "checklist-report.json"
          CHECKLIST_SUMMARY_FILE: "checklist-summary.md"
        run: python pipeline/checklist_ops.py

      # --- Artifact: pura report (truncate nahi) ---
      - name: Upload checklist report artifact
        uses: actions/upload-artifact@v4
        with:
          name: checklist-report
          path: checklist-report.json
        if: always()
```

## __main__ patch draft (pipeline/checklist_ops.py, sirf aakhiri block badle)
```python
# pipeline/checklist_ops.py — __main__ patch (sudhaara hua)
# Sirf __main__ block badla hai; ops_report() aur workflow YAML wahi rahenge.

def main() -> int:
    """Checklist ops entrypoint."""
    import argparse
    import json
    import os
    import sys
    from pathlib import Path


    # Asal topics dict (contract shape)
    topics = {
        "snap": "shayari intezaar",
        "ramtech": "cafe QR ordering demo",
        "editing": "wedding before after",
    }

    # Env gates default OFF
    allow_network = os.environ.get("CHECKLIST_ALLOW_NETWORK", "").strip().lower() == "true"
    send_morning_alert = os.environ.get("TELEGRAM_ALERTS_ENABLED", "").strip().lower() == "true"

    report = ops_report(
        topics,
        send_morning_alert=send_morning_alert,
        allow_network=allow_network,
    )

    # Write full report (no truncation, default=str for non-serializable)
    report_file = Path(os.environ.get("CHECKLIST_REPORT_FILE", "checklist-report.json"))
    report_file.parent.mkdir(parents=True, exist_ok=True)
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, default=str)

    # Build summary (safe fields only — no wajah/secret-shaped strings)
    lines: list[str] = []
    exit_code = 0

    # --- supabase_keepalive ---
    ka = report.get("supabase_keepalive", {})
    if ka.get("dry_run"):
        lines.append(f"supabase_keepalive: SKIPPED (dry_run) ok={ka.get('ok')}")
        if allow_network and not ka.get("ok"):
            exit_code = 1
    elif ka.get("ok"):
        lines.append("supabase_keepalive: OK")
    else:
        lines.append(f"supabase_keepalive: FAIL ok={ka.get('ok')}")
        if allow_network:
            exit_code = 1

    # --- meta_refresh (mandatory — no env gate) ---
    mr = report.get("meta_refresh", {})
    if mr.get("ok"):
        lines.append(f"meta_refresh: OK expired={mr.get('expired')}")
    else:
        lines.append("meta_refresh: FAIL (mandatory)")
        exit_code = 1

    # --- morning_alert ---
    ma = report.get("morning_alert", {})
    if ma.get("dry_run"):
        lines.append(
            f"morning_alert: SKIPPED (dry_run) "
            f"sent={ma.get('sent')} count={ma.get('count')}"
        )
        if send_morning_alert and (not ma.get("sent") or not ma.get("ok")):
            exit_code = 1
    elif ma.get("sent") and ma.get("ok") and (ma.get("status") or {}).get("ok") is True:
        lines.append(f"morning_alert: OK sent=True count={ma.get('count')}")
    else:
        lines.append(f"morning_alert: FAIL sent={ma.get('sent')} ok={ma.get('ok')}")
        if send_morning_alert:
            exit_code = 1

    # --- self_improvement ---
    si = report.get("self_improvement", {})
    lines.append(
        f"self_improvement: sunday_review={si.get('sunday_review')} "
        f"winner_flop={len(si.get('winner_flop', {}))} "
        f"rules={len(si.get('rules', []))}"
    )

    # --- plans ---
    plans = report.get("plans", [])
    not_verified = sum(
        1 for p in plans
        if p.get("pacing_plan", {}).get("status") == "NOT_VERIFIED"
    )
    lines.append(f"plans: total={len(plans)} pacing_NOT_VERIFIED={not_verified}")

    # Status line
    status = "PASS" if exit_code == 0 else "FAIL"
    lines.insert(0, f"checklist_ops status: {status}")

    # Print to stdout
    print("\n".join(lines))

    # GitHub step summary: SHA / ref / event + status line
    gh_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if gh_summary:
        sha = os.environ.get("GITHUB_SHA", "")
        ref = os.environ.get("GITHUB_REF", "")
        event = os.environ.get("GITHUB_EVENT_NAME", "")
        with open(gh_summary, "a", encoding="utf-8") as f:
            f.write("## Checklist Ops Report\n")
            f.write(f"- SHA: `{sha}`\n")
            f.write(f"- Ref: `{ref}`\n")
            f.write(f"- Event: `{event}`\n")
            f.write(f"- Status: **{status}**\n")
            for line in lines[1:]:
                f.write(f"- {line}\n")

    return exit_code


if __name__ == "__main__":
    import sys
    sys.exit(main())
```

## Contract test draft (pipeline/tests/test_checklist_ops_workflow_hardening_15dec.py)
```python
"""Contract test: checklist-ops workflow hardening (15 Dec 2026).
Purani workflow/module par FAIL, hardened par PASS. Structural + asal run.
"""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "checklist-ops.yml"
MODULE = REPO_ROOT / "pipeline" / "checklist_ops.py"
CLEAN = ("SUPABASE_URL","SUPABASE_ANON_KEY","SUPABASE_SERVICE_ROLE_KEY",
         "META_TOKEN_ISSUED_AT","TELEGRAM_BOT_TOKEN","TELEGRAM_CHAT_ID",
         "IG_TOKEN_SNAP","IG_TOKEN_RAMTECH","IG_TOKEN_EDITING",
         "META_APP_ID","META_APP_SECRET","GITHUB_STEP_SUMMARY")

class TestChecklistOpsWorkflowHardening(unittest.TestCase):
    def _run_ops(self, env_extra=None, report_file=None):
        env = {k: v for k, v in os.environ.items() if k not in CLEAN}
        env["CHECKLIST_ALLOW_NETWORK"] = "false"
        env["TELEGRAM_ALERTS_ENABLED"] = "false"
        if report_file is not None:
            env["CHECKLIST_REPORT_FILE"] = str(report_file)
        if env_extra:
            env.update(env_extra)
        return subprocess.run([sys.executable, "pipeline/checklist_ops.py"],
                              cwd=REPO_ROOT, env=env, capture_output=True,
                              text=True, timeout=90)

    def test_workflow_main_guard_preflight_locks(self):
        # comment hata kar asal structure jaancho
        lines = [l for l in WORKFLOW.read_text(encoding="utf-8").splitlines()
                 if not l.strip().startswith("#")]
        text = "\n".join(lines)
        self.assertIn("refs/heads/main", text)
        self.assertIn("workflow_dispatch", text)
        self.assertIn("Secret preflight", text)
        self.assertIn('POSTING_ENABLED: "false"', text)
        self.assertIn('POSTING_NOT_BEFORE: "2026-12-17"', text)
        self.assertIn('TELEGRAM_ALERTS_ENABLED: "false"', text)
        self.assertIn('CHECKLIST_ALLOW_NETWORK: "false"', text)
        self.assertNotIn("SUPABASE_SERVICE_ROLE_KEY", text)
        self.assertIn("upload-artifact", text)
        self.assertIn("checklist-report.json", text)

    def test_report_has_real_keys_not_subsystems(self):
        with tempfile.TemporaryDirectory() as tmp:
            rf = Path(tmp) / "report.json"
            proc = self._run_ops(report_file=rf)
            self.assertTrue(rf.exists(), proc.stderr)
            report = json.loads(rf.read_text(encoding="utf-8"))
            for key in ("supabase_keepalive","meta_refresh","morning_alert",
                        "self_improvement","plans"):
                self.assertIn(key, report)
            self.assertNotIn("subsystems", report)
            self.assertGreater(len(rf.read_text(encoding="utf-8")), 4000)

    def test_meta_refresh_failure_exits_1(self):
        proc = self._run_ops()
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("meta_refresh: FAIL", proc.stdout)

    def test_disabled_show_skipped_pacing_not_exit_cause(self):
        proc = self._run_ops({"META_TOKEN_ISSUED_AT": "2026-12-13"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("supabase_keepalive: SKIPPED", proc.stdout)
        self.assertIn("morning_alert: SKIPPED", proc.stdout)
        self.assertIn("pacing_NOT_VERIFIED=3", proc.stdout)

    def test_network_enabled_keepalive_down_exits_1(self):
        proc = self._run_ops({"META_TOKEN_ISSUED_AT": "2026-12-13",
                              "CHECKLIST_ALLOW_NETWORK": "true"})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("supabase_keepalive", proc.stdout)

    def test_telegram_enabled_alert_not_sent_exits_1(self):
        proc = self._run_ops({"META_TOKEN_ISSUED_AT": "2026-12-13",
                              "TELEGRAM_ALERTS_ENABLED": "true"})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("morning_alert", proc.stdout)

    def test_no_secret_shape_in_summary(self):
        proc = self._run_ops({"META_TOKEN_ISSUED_AT": "2026-12-13"})
        for pat in ("sk-", "bearer ", "api_key="):
            self.assertNotIn(pat, proc.stdout.lower())

if __name__ == "__main__":
    unittest.main()
```

## Behaviour / owner notes
- Dispatch sirf main se; preflight mein SUPABASE_URL/ANON, IG_TOKEN_*, META_APP_ID/SECRET/ISSUED_AT lazmi (whitespace-only fail) — **apply se pehle pakka karo ye secrets asal mein set hain, warna roz ka run laal hoga.**
- `SUPABASE_SERVICE_ROLE_KEY` env se hata (anon lazmi hai, fallback zaroorat nahi).
- `CHECKLIST_ALLOW_NETWORK` / `TELEGRAM_ALERTS_ENABLED` default `"false"` — chalu karna Rishabh ka faisla; band = summary mein SKIPPED (laal nahi), chalu karke fail = laal.
- meta_refresh hamesha mandatory — tareekh missing/expired par laal.
- Pacing NOT_VERIFIED summary mein dikhega, exit wajah nahi.
- Report pura JSON artifact + GITHUB_STEP_SUMMARY mein SHA/ref/event/status. Posting taale band barkarar (`POSTING_ENABLED: "false"`, `POSTING_NOT_BEFORE: "2026-12-17"`).

## NOT VERIFIED
Asal GitHub run, Supabase keepalive network call, Telegram asal send, META_TOKEN_ISSUED_AT asal secret set hai ya nahi, Actions SHA pin. Kuch post/push/deploy/network nahi kiya.
