# Mercury checklist-ops/nightly permissions+concurrency audit — bulk draft (15 Dec 2026)

Gap: workflows/schema fixes draft ke baad checklist-ops/nightly permissions+concurrency audit bacha tha. Asal sthiti verify: checklist-ops mein permissions NAHI, concurrency NAHI (2 cron + dispatch overlap sakta hai), timeout 10 hai; nightly mein concurrency hai (nightly-channel-loop, cancel false) par permissions NAHI, timeout 45 hai. ace-song/tests par contents:read pehle se, deploy-pages C3 draft mein tay. Dono script mein git push/commit nahi (grep verified). Checklist SUPABASE_ANON_KEY se jaanch/khabar, nightly service role se app_state likhta hai. Draft hai, asal workflows apply NAHI kiya. Koi workflow run/deploy/post/push/network/secrets nahi, posting taale band.

## Muse verification (offline, /tmp splice)
- Mercury kul 4 round, 8,842+6,390+16,965+11,890 = 44,087 token. Round1 length-khaali (adhoora). Round2 chook: shared group bola par dono group naam alag (overlap rukta hi nahi), patch context invent (step/artifact naam, requirements.txt, ace_check.py, checklist par service-role secret), actions:read galat daava (upload-artifact runtime token use karta hai). Round3 corrected: alag group faisla sahi (checklist read-only anon, shared group mein pending run cancel hokar schedule gir sakta hai), diff asal line par; par jawab length par kata, guard mein import yaml (repo requirements mein nahi), group naam channel-manager-supabase-state gumrah-kun, persist-credentials chhoot gaya. Round4 guard: path pipeline/workflows galat, koi-bhi-env-true par fail (nightly THUMBNAIL_NIGHTLY true asal hai), apply order mein POSTING_ENABLED=true flip invent — teeno REJECT/sudhaare.
- Splice sudhaar: group naam checklist-ops, dono checkout par persist-credentials: false, guard path .github/workflows, env-true jaanch sirf POSTING_ENABLED tak.
- /tmp patched copy (C2 date samet) par guard 5/5 PASS, dono YAML parse OK, permissions/concurrency asal parse mein sahi. Asal unpatched file par guard FAILED (6 failure) — matlab guard khaali hara nahi deta. contents:write probe par bhi FAILED. 
- Apply-ready: Haan draft ke roop mein, shart: C2 date badlaav (2026-12-16 -> 2026-12-17) pehle ya saath lage, warna guard date par fail hoga — ye jaan-boojh kar hai. GitHub repo default token permissions yahan se NOT VERIFIED; explicit contents:read use override karta hai.

---

## Faisla: alag concurrency group (Mercury round3, Muse sahmat)
Checklist read-only hai (anon key, jaanch/khabar), nightly service role se likhta hai — overlap par data bigadne ka khatra nahi, zyada se zyada purani sthiti padhega. Shared group ka nuksaan asal hai: GitHub concurrency mein ek group mein sirf ek pending run rehta hai, naya pending purane pending ko cancel kar deta hai — manual dispatch schedule run gira sakta hai. Isliye checklist ko apna group checklist-ops (cancel-in-progress: false, taaki subah alert wala run dispatch se kate nahi, queue ho), nightly ka group barkarar.

## Audit table
| Workflow | Permissions asal | Chahiye | Concurrency asal | Chahiye | Timeout |
|---|---|---|---|---|---|
| checklist-ops.yml | nahi (repo default, NOT VERIFIED) | contents: read | nahi | group checklist-ops, cancel false | 10 (barkarar) |
| nightly.yml | nahi (repo default, NOT VERIFIED) | contents: read | nightly-channel-loop, cancel false | barkarar | 45 (barkarar) |

upload-artifact ko GITHUB_TOKEN permission nahi chahiye (runtime token); checkout ko contents:read kaafi; git push/commit kahin nahi isliye persist-credentials: false dono par (token git config mein nahi bachega).

## Exact diff: checklist-ops.yml
```diff
   workflow_dispatch:
+permissions:
+  contents: read
+concurrency:
+  group: checklist-ops
+  cancel-in-progress: false
 jobs:
   ops:
     steps:
       - uses: actions/checkout@v4
+        with:
+          persist-credentials: false
```
POSTING_NOT_BEFORE line yahan chhui nahi gayi — woh C2 draft se 2026-12-17 hogi.

## Exact diff: nightly.yml
```diff
   workflow_dispatch:
+permissions:
+  contents: read
 concurrency:
   group: nightly-channel-loop
   cancel-in-progress: false
 ...
       - uses: actions/checkout@v4
+        with:
+          persist-credentials: false
```

## Guard test: pipeline/tests/test_workflow_permissions_guard.py (stdlib only)
```python
#!/usr/bin/env python3
"""Guard for workflow permissions/env hardening (stdlib only)."""
import re
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

WORKFLOWS = {
    "checklist-ops": ROOT / ".github" / "workflows" / "checklist-ops.yml",
    "nightly": ROOT / ".github" / "workflows" / "nightly.yml",
}


def get_block(lines, key):
    for i, line in enumerate(lines):
        if re.match(rf"^{key}:\s*$", line):
            block = []
            for l in lines[i + 1 :]:
                if not l.strip():
                    continue
                if len(l) - len(l.lstrip()) <= 0:
                    break
                block.append(l)
            return block
    return None


def _clean_value(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1]
    return v


def parse_env_items(lines):
    items = {}
    i = 0
    while i < len(lines):
        m = re.match(r"^(\s*)env:\s*$", lines[i])
        if m:
            parent_indent = len(m.group(1))
            j = i + 1
            while j < len(lines):
                l = lines[j]
                if not l.strip() or l.lstrip().startswith("#"):
                    j += 1
                    continue
                indent = len(l) - len(l.lstrip())
                if indent <= parent_indent:
                    break
                kv = re.match(r"^\s*([A-Za-z0-9_.-]+):\s*(.*?)\s*$", l)
                if kv:
                    items[kv.group(1)] = _clean_value(kv.group(2))
                j += 1
            i = j
        else:
            i += 1
    return items


def extract_steps(lines):
    steps = []
    current = None
    for line in lines:
        if re.match(r"^(\s*)-\s+(?:name|uses):", line):
            if current is not None:
                steps.append(current)
            current = [line]
        elif current is not None:
            current.append(line)
    if current is not None:
        steps.append(current)
    return steps


class WorkflowPermissionsGuardTests(unittest.TestCase):
    def test_top_level_permissions_block(self):
        for name, path in WORKFLOWS.items():
            with self.subTest(workflow=name):
                lines = path.read_text().splitlines()
                inline = [l for l in lines if re.search(r'^permissions:\s*"?read"?\s*$', l)]
                if inline:
                    top_level = [l for l in lines if re.match(r"^permissions:", l)]
                    self.assertEqual(len(top_level), 1)
                    continue
                block = get_block(lines, "permissions")
                self.assertIsNotNone(block, f"{name}: no top-level permissions block")
                clean = [l.strip() for l in block if l.strip() and not l.lstrip().startswith("#")]
                self.assertEqual(clean, ["contents: read"], f"{name}: permissions block = {clean}")

    def test_concurrency_settings(self):
        expected = {
            "checklist-ops": ("checklist-ops", "false"),
            "nightly": ("nightly-channel-loop", "false"),
        }
        for name, path in WORKFLOWS.items():
            with self.subTest(workflow=name):
                lines = path.read_text().splitlines()
                block = get_block(lines, "concurrency")
                self.assertIsNotNone(block, f"{name}: no concurrency block")
                d = {}
                for l in block:
                    m = re.match(r"^\s*([A-Za-z0-9_-]+):\s*(.*?)\s*$", l)
                    if m:
                        d[m.group(1)] = _clean_value(m.group(2))
                group, cancel = expected[name]
                self.assertEqual(d.get("group"), group)
                self.assertEqual(d.get("cancel-in-progress"), cancel)

    def test_posting_env(self):
        for name, path in WORKFLOWS.items():
            with self.subTest(workflow=name):
                lines = path.read_text().splitlines()
                env = parse_env_items(lines)
                self.assertEqual(env.get("POSTING_ENABLED"), "false",
                                 f"{name}: POSTING_ENABLED should be false")
                # sirf POSTING_ENABLED jaancho; THUMBNAIL_NIGHTLY jaise
                # doosre true env asal hain, unpar fail galat hoga

    def test_posting_not_before(self):
        cutoff = date(2026, 12, 17)
        for name, path in WORKFLOWS.items():
            with self.subTest(workflow=name):
                lines = path.read_text().splitlines()
                env = parse_env_items(lines)
                raw = env.get("POSTING_NOT_BEFORE")
                self.assertIsNotNone(raw, f"{name}: POSTING_NOT_BEFORE missing in env")
                self.assertGreaterEqual(date.fromisoformat(raw), cutoff,
                                        f"{name}: date {raw} < 2026-12-17")

    def test_checkout_persist_credentials(self):
        for name, path in WORKFLOWS.items():
            with self.subTest(workflow=name):
                lines = path.read_text().splitlines()
                steps = extract_steps(lines)
                checkout = [s for s in steps
                            if any(re.search(r"uses:\s*actions/checkout", l) for l in s)]
                self.assertTrue(checkout, f"{name}: no actions/checkout step found")
                for step in checkout:
                    self.assertTrue(
                        any(re.search(r"persist-credentials:\s*false", l) for l in step),
                        f"{name}: persist-credentials: false missing in checkout step",
                    )


if __name__ == "__main__":
    unittest.main()
```

## Apply order + rollback
1. C2 date badlaav ke saath ya uske baad dono workflow patch + guard test ek saath lagao (guard date >= 2026-12-17 maangta hai).
2. Offline: python3 pipeline/tests/test_workflow_permissions_guard.py — 5/5 PASS hona chahiye.
3. Rishabh push kare, exact-SHA CI dekho. Workflow haath se chalakar jaanchna Rishabh ke kehne par hi (nightly dispatch asal generation/quota jala sakta hai).
Rollback: commit revert; permissions/concurrency hatane se purani sthiti wapas, posting taale isse nahi khulte.
POSTING_ENABLED=true karna is draft ka hissa NAHI hai — woh sirf 17 Dec 2026 ke baad Rishabh ke final OK par, alag faisla.

## Risks / NOT VERIFIED
- Repo default token permissions NOT VERIFIED (explicit block override karta hai, baaki workflow C3 draft ke baad sab par block hoga).
- Regex guard YAML parser nahi hai; ajeeb formatting par chook sakta hai, par asal file roop par probe pass hai.
- persist-credentials: false se koi submodule/auth flow tootta hai ya nahi — repo mein submodule verified nahi, NOT VERIFIED.
- Checklist overlap par purani sthiti padh sakta hai; alert ek chakkar purana ho sakta hai, kabul kiya gaya risk.
