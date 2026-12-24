"""Batch24 (15 Dec 2026): Mercury Remotion TSX + schema.sql hardening
drafts asal code se verify karke jude — ye test wahi bandish rakhta hai.

Juda: textUtils pure helper (bidi/secret/grapheme/contrast/src/cleanWords),
schema mein bucket force-private, CAS-safe updated_at trigger,
generation_jobs.channel check (NOT VALID), asset_registry owner index.
Reject (test mein bandish): 60s/600 cap (asal contract 120s/400),
legacy 'rishabh' select turant hatana, storage.objects andha policy
drop, session SET search_path, auth.uid() default "fix".
Posting taale band hi rahenge. Network nahi."""
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class RemotionHardening(unittest.TestCase):
    def test_textutils_caps_pipeline_contract_se_mile(self):
        tu = read("remotion", "src", "textUtils.ts")
        rr = read("pipeline", "remotion_render.py")
        self.assertIn("prev > 120", rr)          # asal duration contract
        self.assertIn("len(words) > 400", rr)    # asal shabd contract
        self.assertIn("MAX_REEL_SECONDS = 120", tu)
        self.assertIn("MAX_WORDS = 400", tu)
        self.assertIn("MAX_WORD_SECONDS = 10", tu)
        self.assertNotIn("MAX_REEL_SECONDS = 60", tu)   # draft cap reject
        self.assertNotIn("MAX_WORDS = 600", tu)

    def test_components_textutils_use_karte_hain(self):
        root = read("remotion", "src", "Root.tsx")
        self.assertIn("cleanWords(props?.words)", root)
        self.assertIn("MAX_REEL_SECONDS", root)
        for name, needle in (
                ("HookCard.tsx", "safeDisplayText(p.title, 60"),
                ("WordCaption.tsx", "cleanWords(p.words)"),
                ("BeforeAfter.tsx", "srcOf(p.afterSrc, beforeSrc)")):
            self.assertIn(needle, read("remotion", "src", name), name)
        # purane slice-wale guard wapas na aayein
        self.assertNotIn(".slice(0, 30)",
                         read("remotion", "src", "WordCaption.tsx"))
        self.assertNotIn("v.slice(0, max)",
                         read("remotion", "src", "HookCard.tsx"))

    def test_node_helper_test_pass(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node nahi hai")
        r = subprocess.run(
            [node, "--test", "test/textUtils.test.mjs"],
            cwd=os.path.join(ROOT, "remotion"),
            capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("fail 0", r.stdout)


class SchemaHardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = read("schema.sql")

    def test_bucket_force_private(self):
        self.assertIn("on conflict (id) do update set public = false",
                      self.schema)
        self.assertNotIn("on conflict (id) do nothing", self.schema)

    def test_updated_at_trigger_cas_safe(self):
        s = self.schema
        self.assertIn("create or replace function public.set_updated_at()", s)
        self.assertIn("set search_path = ''", s)
        # client CAS token kuchla nahi jata: sirf purana/barabar ho tab badhao
        self.assertIn("if new.updated_at <= old.updated_at then", s)
        self.assertIn("greatest(now(), old.updated_at", s)
        self.assertIn("trg_app_state_updated_at", s)
        self.assertIn("trg_generation_jobs_updated_at", s)

    def test_channel_check_not_valid(self):
        self.assertIn("generation_jobs_channel_check", self.schema)
        self.assertIn("check (channel in ('snap', 'editing', 'ramtech')) "
                      "not valid", self.schema)

    def test_asset_owner_index(self):
        self.assertIn("asset_registry_owner_idx", self.schema)
        self.assertIn("on public.asset_registry (owner_id, created_at)",
                      self.schema)

    def test_reject_hisse_nahi_jude(self):
        s = self.schema
        # C40 (24 Dec): legacy select hata, owner-only + migration
        # guard — purana "turant hatana reject" superseded hai
        self.assertNotIn("or id = 'rishabh'", s)
        self.assertIn('create policy "own row select"', s)
        self.assertIn("C40: legacy row mein data hai", s)
        # storage.objects andha policy-drop reject
        self.assertNotIn("execute format", s.lower())
        self.assertNotIn("drop policy if exists %i", s.lower())
        # session search_path ka dikhawa nahi
        self.assertNotIn("\nset search_path = public", s.lower())
        # auth.uid() default sahi tha, "fix" nahi juda
        self.assertIn("add column if not exists owner_id uuid "
                      "default auth.uid()", s)


class PostingLocks(unittest.TestCase):
    def test_taale_band_hain(self):
        wf = os.path.join(ROOT, ".github", "workflows")
        seen = 0
        for name in os.listdir(wf):
            if not name.endswith((".yml", ".yaml")):
                continue
            text = read(".github", "workflows", name)
            if "POSTING_ENABLED" in text:
                seen += 1
                self.assertNotIn('POSTING_ENABLED: "true"', text, name)
                self.assertNotIn("POSTING_ENABLED: 'true'", text, name)
                self.assertNotIn("POSTING_ENABLED: true", text, name)
            if "POSTING_NOT_BEFORE" in text and "2026-12-17" in text:
                self.assertIn('POSTING_NOT_BEFORE: "2026-12-17"', text, name)
        self.assertGreater(seen, 0)


if __name__ == "__main__":
    unittest.main()
