# Mercury tests.yml hardening draft (15 Dec 2026)

Gap asal code se verify: `.github/workflows/tests.yml` mein khaali glob par 0/0 hara tick mil sakta tha, ek test hang ho toh poora 20-min job kha sakta tha, checkout persist-credentials band nahi tha, concurrency nahi thi, summary mein exact SHA nahi tha, pillow/numpy unpinned. Paths-filter wala purana C5 draft repeat nahi kiya.

Mercury low mode, ek-ek call: round1 3,673 token — tests.yml sahi aaya, par guard test kamzor tha (purani file ke ant mein comment mein shabd daalne par PASS, probe se pakda). Corrected round 2,842 token — comment hataaya par `.git` dhoondhne laga (VM copy mein .git nahi, fail hota), persist-credentials ki value jaanchi nahi, `timeout-minutes` se timeout check pass ho jata. Final guard Muse splice hai.

## Sudhra tests.yml (poora)

```yaml
# Sirf test — post/upload/secret kuch nahi (Phase 1.2).
# Offline suite: network/GPU/quota kharch bilkul nahi.
name: tests
on:
  push:
  pull_request:
  workflow_dispatch:

# Cancel older runs on same ref (safe for tests)
concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

permissions:
  contents: read

jobs:
  offline-tests:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - uses: actions/setup-node@v4
        with:
          node-version: "20"

      - name: Render deps (ffmpeg + fonts)
        run: |
          sudo apt-get update -qq
          sudo apt-get install -y -qq ffmpeg fonts-dejavu-core fonts-noto-core
          # TODO: Pin pillow and numpy to exact versions after verification
          # Currently NOT VERIFIED — do not use in production without pinning.
          python -m pip install -q pillow numpy

      - name: Pipeline tests (offline)
        run: |
          fail=0; pass=0; total=0
          TIMEOUT_SECS=300
          for f in pipeline/tests/test_*.py; do
            # Fail if glob matches nothing
            [ -e "$f" ] || { echo "No pipeline test files found"; exit 1; }
            total=$((total+1)); echo "== $f"
            if timeout $TIMEOUT_SECS python "$f"; then pass=$((pass+1)); else fail=$((fail+1)); fi
          done
          echo "PIPELINE TOTALS: $pass/$total file PASS, $fail FAIL (SHA: $GITHUB_SHA)" | tee -a "$GITHUB_STEP_SUMMARY"
          [ "$fail" -eq 0 ] && [ "$total" -gt 0 ]

      - name: JS tests (offline)
        if: always()
        run: |
          fail=0; pass=0; total=0
          TIMEOUT_SECS=300
          for f in tests/*.test.js; do
            [ -e "$f" ] || { echo "No JS test files found"; exit 1; }
            total=$((total+1)); echo "== $f"
            if timeout $TIMEOUT_SECS node "$f"; then pass=$((pass+1)); else fail=$((fail+1)); fi
          done
          echo "JS TOTALS: $pass/$total file PASS, $fail FAIL (SHA: $GITHUB_SHA)" | tee -a "$GITHUB_STEP_SUMMARY"
          [ "$fail" -eq 0 ] && [ "$total" -gt 0 ]
```

## Guard test `pipeline/tests/test_tests_yml_guard.py` (Muse splice)

```python
#!/usr/bin/env python3
"""tests.yml hardening guard — stdlib only, comment lines ignored."""
import re, sys
from pathlib import Path

def main():
    root = Path(__file__).resolve().parents[2]
    wf = root / ".github" / "workflows" / "tests.yml"
    if not wf.is_file():
        print("FAIL: tests.yml nahi mili", wf); return 1
    lines = [l.strip() for l in wf.read_text().splitlines()
             if l.strip() and not l.strip().startswith("#")]
    def has(pat): return any(re.search(pat, l) for l in lines)
    checks = {
        "persist-credentials false": has(r"^persist-credentials:\s*false$"),
        "concurrency cancel true": has(r"^cancel-in-progress:\s*true$"),
        "per-file timeout run": has(r"timeout\s+\$TIMEOUT_SECS\s+(python|node)\b"),
        "sha summary": any("GITHUB_SHA" in l and "GITHUB_STEP_SUMMARY" in l for l in lines),
        "empty glob guard": sum(1 for l in lines if '[ -e "$f" ]' in l) >= 2,
        "total gt 0 dono": sum(1 for l in lines if '"$total" -gt 0' in l) >= 2,
    }
    failed = [k for k, v in checks.items() if not v]
    if failed:
        print("FAIL:", ", ".join(failed)); return 1
    print("PASS: tests.yml hardening"); return 0

if __name__ == "__main__":
    sys.exit(main())
```

## Jaanch (offline asal run)
- Sudhri file par guard PASS, YAML parse OK.
- Purani asal tests.yml par guard FAIL (6 check) — khaali hara nahi.
- Comment-bypass probe FAIL — comment se pass nahi hota.
- Khaali glob shell tukda exit 1, timeout probe exit 124 (FAIL ginati mein jayega).

## Apply-ready / seema
Draft ke roop mein haan — asal workflow apply nahi kiya (Phase 8 apply batch chal raha hai). Apply par: tests.yml badlo + guard test jodo + C5 paths-filter draft ke saath jodo, phir laptop push par exact-SHA CI saboot. Seema: per-file 300s x 61 file job ke 20 min se zyada ho sakta hai, job timeout ant mein kaatega; pillow/numpy pin NOT VERIFIED (version invent nahi kiya); concurrency cancel-in-progress true hai — main par tez push mein purana run cancel hoga, exact-SHA saboot ke liye antim run hi gina jayega. Kuch post/deploy/push/network/secrets nahi, posting taale band.
