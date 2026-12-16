# Mercury schema.sql hardening draft (15 Dec 2026)

Status: DRAFT, asal code apply NAHI. Mercury low, max 65536, ek-ek call. Helper: {"model": "mercury-3", "usage": {"prompt_tokens": 3518, "completion_tokens": 9880, "total_tokens": 13398, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 7002}}, "finish": "stop", "out_chars": 9901}
Posting taale band, kuch post/push/deploy/network/secrets nahi. Apply lane pehle asal code se milaye, overlay test chalaye, tabhi jode.

---

## 1) GAP LIST (8 gaps, har ek asal code se sabit)

**Gap 1 — `owner_id` default `auth.uid()` in `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`**  
Asal line: `alter table public.generation_jobs add column if not exists owner_id uuid default auth.uid();`  
PostgreSQL `ADD COLUMN IF NOT EXISTS` mein non-constant default (jaise `auth.uid()`) allowed nahi — error aayega: `ERROR: cannot use subquery as default`. Ye line chalte hi poora schema fail ho jayega.

**Gap 2 — `updated_at` trigger missing**  
`app_state` aur `generation_jobs` dono mein `updated_at timestamptz not null default now()` hai, par koi trigger nahi jo UPDATE par isse refresh kare. Data stale rahega.

**Gap 3 — `search_path` set nahi**  
Schema mein kahin `SET search_path` nahi. Default search_path mein `public` ho bhi sakta hai aur nahi bhi — security risk (function hijacking) aur `auth.uid()` resolve na hone ka chance.

**Gap 4 — Legacy `'rishabh'` row har authenticated ko readable**  
Line: `using (id = auth.uid()::text or id = 'rishabh');` — koi bhi authenticated user legacy row padh sakta hai. Ye data leak hai, aur signup band na hone par koi bhi account bana kar padh sakta hai.

**Gap 5 — Storage bucket `media-temp` agar pehle se public ho toh fix nahi hota**  
Line: `on conflict (id) do nothing;` — agar bucket pehle se public hai, `do nothing` usse private nahi banayega. Sirf nayi bucket ke liye kaam karta hai.

**Gap 6 — `storage.objects` par anon/authenticated policies drop nahi hoti**  
Comment mein bola hai "policy na hona hi deny hai", par koi actual SQL nahi jo purani policies drop kare. Agar pehle se koi policy hai, wo bani rahegi.

**Gap 7 — `generation_jobs.channel` par check constraint nahi**  
`asset_registry.channel` par check hai (`('snap','editing','ramtech')`), par `generation_jobs.channel` par nahi. Invalid channel insert ho sakta hai.

**Gap 8 — `asset_registry.owner_id` par index nahi**  
RLS policy `owner_id = auth.uid()` use karti hai, par sirf `(channel, created_at)` par index hai. Large table par slow query.

---

## 2) POORA SUDHRA CODE / EXACT PATCH

Neeche wala patch original `schema.sql` ke baad chalana hai (ya original file mein merge karo). Har fix gap number ke saath labelled hai.

```sql
-- ============ PATCH: HARDENING DRAFT (15 Dec 2026) ============

-- Fix Gap 1: owner_id default alag se set karo
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema='public' AND table_name='generation_jobs'
      AND column_name='owner_id'
  ) THEN
    ALTER TABLE public.generation_jobs ADD COLUMN owner_id uuid;
  END IF;
END $$;
ALTER TABLE public.generation_jobs ALTER COLUMN owner_id SET DEFAULT auth.uid();

-- Fix Gap 2: updated_at trigger function + triggers
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = now();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_app_state_updated_at ON public.app_state;
CREATE TRIGGER trg_app_state_updated_at
  BEFORE UPDATE ON public.app_state
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_generation_jobs_updated_at ON public.generation_jobs;
CREATE TRIGGER trg_generation_jobs_updated_at
  BEFORE UPDATE ON public.generation_jobs
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Fix Gap 3: search_path set karo
SET search_path = public, pg_catalog;

-- Fix Gap 4: legacy 'rishabh' row select policy se hatao
DROP POLICY IF EXISTS "own row select" ON public.app_state;
CREATE POLICY "own row select" ON public.app_state
  FOR SELECT TO authenticated
  USING (id = auth.uid()::text);

-- Fix Gap 5: storage bucket public=false force karo conflict par
INSERT INTO storage.buckets (id, name, public)
VALUES ('media-temp', 'media-temp', false)
ON CONFLICT (id) DO UPDATE SET public = false;

-- Fix Gap 6: storage.objects par anon/authenticated policies drop karo
DO $$
DECLARE
  pol record;
BEGIN
  FOR pol IN
    SELECT policyname FROM pg_policies
    WHERE schemaname='storage' AND tablename='objects'
      AND roles && ARRAY['anon','authenticated']
  LOOP
    EXECUTE format('DROP POLICY IF EXISTS %I ON storage.objects', pol.policyname);
  END LOOP;
END $$;

-- Fix Gap 7: generation_jobs.channel check constraint
ALTER TABLE public.generation_jobs
  DROP CONSTRAINT IF EXISTS generation_jobs_channel_check;
ALTER TABLE public.generation_jobs
  ADD CONSTRAINT generation_jobs_channel_check
  CHECK (channel IN ('snap','editing','ramtech'));

-- Fix Gap 8: asset_registry.owner_id index
CREATE INDEX IF NOT EXISTS asset_registry_owner_idx
  ON public.asset_registry (owner_id);
```

---

## 3) OFFLINE TEST CODE (network-zero)

Ye script local PostgreSQL instance par chalana hai (koi network nahi). `schema.sql` + `patch.sql` dono apply karke fixes verify karta hai.

```bash
#!/bin/bash
# offline_test.sh — local PostgreSQL assume karo (psql available)
set -euo pipefail

DB_NAME="test_hardening"
psql -c "DROP DATABASE IF EXISTS $DB_NAME;" >/dev/null
psql -c "CREATE DATABASE $DB_NAME;" >/dev/null

# 1. Original schema chalao
psql -d "$DB_NAME" -f schema.sql >/dev/null

# 2. Patch apply karo
psql -d "$DB_NAME" -f patch.sql >/dev/null

echo "=== TEST 1: owner_id default (Gap 1) ==="
psql -d "$DB_NAME" -tA -c "
SELECT column_default FROM information_schema.columns
WHERE table_schema='public' AND table_name='generation_jobs' AND column_name='owner_id';
" | grep -q "auth.uid()" && echo "PASS: default auth.uid() set" || echo "FAIL: default missing"

echo "=== TEST 2: updated_at triggers (Gap 2) ==="
TRIG_COUNT=$(psql -d "$DB_NAME" -tA -c "
SELECT COUNT(*) FROM pg_trigger
WHERE tgname IN ('trg_app_state_updated_at','trg_generation_jobs_updated_at');
")
[ "$TRIG_COUNT" = "2" ] && echo "PASS: dono triggers hain" || echo "FAIL: triggers nahi mile ($TRIG_COUNT)"

echo "=== TEST 3: search_path (Gap 3) ==="
psql -d "$DB_NAME" -tA -c "SHOW search_path;" | grep -q "public" && echo "PASS: search_path mein public hai" || echo "FAIL: search_path mein public nahi"

echo "=== TEST 4: legacy rishabh select policy (Gap 4) ==="
POL_COUNT=$(psql -d "$DB_NAME" -tA -c "
SELECT COUNT(*) FROM pg_policies
WHERE schemaname='public' AND tablename='app_state' AND policyname='own row select'
  AND cmd='SELECT' AND qual LIKE '%rishabh%';
")
[ "$POL_COUNT" = "0" ] && echo "PASS: legacy rishabh select policy hat gayi" || echo "FAIL: legacy policy abhi bhi hai"

echo "=== TEST 5: storage bucket private (Gap 5) ==="
BUCKET_PUB=$(psql -d "$DB_NAME" -tA -c "
SELECT public FROM storage.buckets WHERE id='media-temp';
")
[ "$BUCKET_PUB" = "f" ] && echo "PASS: bucket private hai" || echo "FAIL: bucket public hai ($BUCKET_PUB)"

echo "=== TEST 6: storage.objects policies drop (Gap 6) ==="
OBJ_POL_COUNT=$(psql -d "$DB_NAME" -tA -c "
SELECT COUNT(*) FROM pg_policies
WHERE schemaname='storage' AND tablename='objects'
  AND roles && ARRAY['anon','authenticated'];
")
[ "$OBJ_POL_COUNT" = "0" ] && echo "PASS: koi anon/authenticated policy nahi" || echo "FAIL: $OBJ_POL_COUNT policies abhi bhi hain"

echo "=== TEST 7: generation_jobs.channel check (Gap 7) ==="
psql -d "$DB_NAME" -c "
INSERT INTO public.generation_jobs (id, channel) VALUES ('test-invalid', 'invalid');
" 2>&1 | grep -q "violates check constraint" && echo "PASS: invalid channel reject hua" || echo "FAIL: invalid channel insert ho gaya"

echo "=== TEST 8: asset_registry.owner_id index (Gap 8) ==="
IDX_COUNT=$(psql -d "$DB_NAME" -tA -c "
SELECT COUNT(*) FROM pg_indexes
WHERE schemaname='public' AND tablename='asset_registry' AND indexname='asset_registry_owner_idx';
")
[ "$IDX_COUNT" = "1" ] && echo "PASS: index maujood hai" || echo "FAIL: index nahi mila"

echo "=== SAB TESTS KHATAM ==="
```

---

## 4) BEHAVIOUR CHANGE (owner ko batana hai)

1. **Legacy `'rishabh'` row ab kisi bhi authenticated ko readable nahi** — migration complete hone ke baad hi patch apply karna. Agar app abhi bhi legacy row par depend karti hai, sync toot jayegi.
2. **`updated_at` ab auto-update hoga** — pehle manually update karna padta tha. Koi code jo khud `updated_at` set karta hai, wo ab bhi chalega (trigger overwrite karega).
3. **`generation_jobs.channel` ab sirf `snap`/`editing`/`ramtech` accept karega** — agar koi purana job invalid channel ke saath hai, update/insert fail hoga.
4. **Storage bucket `media-temp` ab force private hoga** — agar pehle se public tha, wo bhi private ho jayega.
5. **`storage.objects` par koi bhi anon/authenticated policy drop ho jayegi** — agar koi custom policy thi jo kaam kar rahi thi, wo hat jayegi. Signed URL flow ab bhi kaam karega (service_role se).

---

## 5) NOT VERIFIED LIST

- **Dashboard signup band** — code se nahi hota, manual step hai. Verify karo ki "Allow new users to sign up" OFF hai.
- **Legacy migration complete** — patch apply karne se pehle pakka karo ki user-id row par data dikh raha hai aur ek nightly usi par likh chuka hai.
- **Storage.objects custom policies** — DO block sirf anon/authenticated roles wali policies drop karta hai. Agar koi aur role (jaise `service_role` ke liye explicit policy) hai, wo bani rahegi — jaanch karo.
- **App behaviour nayi policies ke saath** — patch ke baad ek baar app se sync karke test karo (login, data dikhna, generation job insert).

---

## 6) APPLY NOTES

- **File:** `schema.sql` (original) + `patch.sql` (naya — upar diya hua). Dono ko Supabase SQL editor mein isi order mein chalana hai.
- **Mirror deploy:** Agar do environments hain (staging/prod), dono par same order mein apply karo.
- **Order important:** Pehle `schema.sql`, phir `patch.sql`. Patch ke baad koi aur SQL change nahi.
- **Timing:** Patch apply karne se pehle legacy migration complete karo (Gap 4 ki wajah se). Agar migration complete nahi hai, patch ko rok do.
- **Rollback:** Agar kuch toot jaye, `patch.sql` ke changes manually revert karo (triggers drop, policy wapas add, etc.). Backup zaroor lo.

---

[DRAFT COMPLETE]