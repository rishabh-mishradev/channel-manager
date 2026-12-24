# Schema status — ek-jagah saboot (C40/C41/C52, 24 Dec 2026)

Ye file schema/signup/legacy ka **ek hi sach-jagah** hai. Baaki docs
purane ho sakte hain; live haal ka daava sirf yahan tareekh + nateeja
ke saath likha jayega. Nateeja khaali = **NOT VERIFIED (live)** —
repo/code/test se live Supabase ka haal pakka nahi hota, aur yahan
koi daava bina saboot nahi likha jayega.

## Haal-soochi

| Cheez | Repo sach (code mein) | Live haal | Saboot (nateeja + tareekh) |
|---|---|---|---|
| `public.app_state` table + RLS | schema.sql mein hai, RLS on, anon/public revoke | NOT VERIFIED | — |
| `own row select` policy | C40: owner-only `id = auth.uid()::text`, legacy clause gayab | NOT VERIFIED | — |
| `own row insert` / `own row update` / `own row delete` | owner-only | NOT VERIFIED | — |
| Legacy `id='rishabh'` row | kisi authenticated ko SELECT nahi; migration guard ekmatra auth user ki row par copy karta hai, >1 user par schema rukta hai | NOT VERIFIED (row hai/migrate hui, pata nahi) | — |
| `app_state_backup_legacy` | sirf comment mein sujhaya backup, schema khud nahi banata | NOT VERIFIED (banaya ya nahi) | — |
| `public.generation_jobs` table + RLS | owner_id policy, channel/status check | NOT VERIFIED | — |
| `own jobs select` / `own jobs insert` / `own jobs update` / `own jobs delete` | owner-only | NOT VERIFIED | — |
| `generation_jobs_status_idx`, `generation_jobs_owner_idx` | schema.sql mein hain | NOT VERIFIED | — |
| `public.asset_registry` table + RLS | append-only, owner policy | NOT VERIFIED | — |
| `own assets select` / `own assets insert` | owner-only, update/delete revoke | NOT VERIFIED | — |
| `asset_registry_owner_idx`, `asset_registry_channel_idx` | schema.sql mein hain | NOT VERIFIED | — |
| `public.set_updated_at` function | CAS-safe, `search_path = ''` | NOT VERIFIED | — |
| `trg_app_state_updated_at`, `trg_generation_jobs_updated_at` | schema.sql mein hain | NOT VERIFIED | — |
| Bucket `media-temp`, `media-test` | private (`public=false`) upsert | NOT VERIFIED | — |
| Public signup band | app mein signup code hai hi nahi (sirf password login); band karna dashboard kadam hai | NOT VERIFIED | — |
| Anon/publishable key app.js mein | public hone ke liye bani hai, asal suraksha RLS hai; owner-only ke baad ajnabi account bhi owner data nahi padh sakta | repo sach, live RLS par nirbhar | — |
| Meta token umar/refresh | warning due se 15 din pehle, refresh manual/auto-opt-in, secret-write haath se | NOT VERIFIED — `docs/IG-MEDIA-HOST-AND-TOKEN.md` | — |

## Live jaanch (Rishabh ke saath, Supabase SQL editor)

Pehle signup band karo: Supabase dashboard > Authentication >
Sign In / Providers > Email > "Allow new users to sign up" OFF.
Phir ye query chalao aur nateeja upar tareekh ke saath likho
(email/secret yahan kabhi mat likho, sirf ginati/haan-na):

```sql
-- 1. Auth user ginati (1 honi chahiye; zyada ho toh ajnabi hatao,
--    schema ka C40 guard warna ruk jayega)
select count(*) from auth.users;
-- 2. app_state policy — own row select mein sirf auth.uid() hona
--    chahiye, 'rishabh' clause nahi
select policyname, cmd, qual from pg_policies
where schemaname = 'public' and tablename = 'app_state';
-- 3. Rows kaunsi hain (user-id row par data hai ya legacy par)
select id, length(data::text) as data_len, updated_at
from public.app_state;
-- 4. Bucket private hai ya nahi
select id, public from storage.buckets
where id in ('media-temp', 'media-test');
-- 5. storage.objects par anon/authenticated policy nahi honi chahiye
select policyname, roles, cmd from pg_policies
where schemaname = 'storage' and tablename = 'objects';
```

Schema chalana Rishabh ka kadam hai (SQL editor). Chalane se pehle
upar query 1 aur 3 ka nateeja dekho: legacy row mein data ho aur
auth user ek se zyada ho toh schema khud ruk jayega — pehle signup
band karke ajnabi user hatao, phir chalao. Chal jaye toh app khol
kar Sync karke data dikhe, tabhi upar "live haal" badlo.

## Sach jo badla nahi

- Posting band hai, schedule-off hai — schema jaanch se posting
  nahi khulti.
- Ye file live saboot nahi hai; saboot upar wali query ka asal
  nateeja hai, jo abhi aana baaki hai.
