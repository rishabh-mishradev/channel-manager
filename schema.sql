-- Management App cloud table (Supabase free). Run once in Supabase SQL editor.
-- Poora file idempotent hai — dobara chalane par error nahi aayega, aur
-- purani dheeli policy bhi nayi sakht policy se badal jayegi.
--
-- SACH / KADAM (Rishabh ke liye, 14 Dec 2026):
-- 1. Ye SQL Supabase dashboard ke SQL editor mein CHALANA RISHABH KA
--    KADAM hai — code se ye apne aap nahi chalta, aur chalaye bina
--    purani dheeli RLS hi rehti hai.
-- 2. Chalane se pehle app khol kar ek baar Sync kar lo, taaki user-id
--    wali row ban jaye aur data usi par dikhe (legacy 'rishabh' row se
--    migration app khud karta hai). Backend nightly bhi user-id row
--    khud dhoondhta hai; service_role key RLS bypass karti hai, isliye
--    nightly sync is SQL se nahi rukta.
-- 3. Legacy-read wala hissa (neeche select policy mein id='rishabh')
--    TABHI hatana jab migration sync pakka ho jaye — user-id row par
--    data dikh raha ho aur ek nightly bhi usi row par likh chuka ho.
--    Hatane ka SQL file ke aakhir mein comment mein diya hai.
create table if not exists public.app_state (
  id text primary key,
  data jsonb not null,
  updated_at timestamptz not null default now()
);
alter table public.app_state enable row level security;
-- Policy ke saath table permission bhi zaroori hai, warna login sahi hone par bhi sync 403 dega.
grant select, insert, update, delete on public.app_state to authenticated;
revoke all on public.app_state from anon, public;
-- Sakht niyam: login wala sirf APNI row (id = auth.uid()) padhe/likhe.
-- Purani legacy row id='rishabh' sirf PADH sakta hai (migration ke
-- liye), us par likh nahi sakta — app likhta bhi user-id row par hi
-- hai, isliye maujooda sync nahi toot-ta. Bina user-id wala purana
-- login legacy par likhne jayega toh 403 aayega: dobara login karo,
-- user_id aa jayega aur sync user-id row par chalega.
drop policy if exists "owner only" on public.app_state;
drop policy if exists "own row select" on public.app_state;
drop policy if exists "own row insert" on public.app_state;
drop policy if exists "own row update" on public.app_state;
drop policy if exists "own row delete" on public.app_state;
create policy "own row select" on public.app_state
  for select to authenticated
  using (id = auth.uid()::text or id = 'rishabh');
create policy "own row insert" on public.app_state
  for insert to authenticated
  with check (id = auth.uid()::text);
create policy "own row update" on public.app_state
  for update to authenticated
  using (id = auth.uid()::text)
  with check (id = auth.uid()::text);
create policy "own row delete" on public.app_state
  for delete to authenticated
  using (id = auth.uid()::text);

-- Generation jobs (Tab QA backend, 14 Dec 2026): app queue ke
-- generation_status='queued' item ka hisaab. Asal queue app_state ke
-- data.generation_jobs mein rehti hai (app ka db.generation_jobs, wahi
-- naam) aur nightly wahi se uthata hai, nateeja wahi wapas likhta hai;
-- ye table usi ka saaf ledger hai taaki job history state blob se alag
-- bhi dikhe. Nightly GitHub Actions service_role key se likhta hai
-- (RLS bypass sirf server par, key kabhi browser mein nahi).
create table if not exists public.generation_jobs (
  id text primary key,
  channel text not null default 'snap',
  kind text not null default 'reel',
  generation_status text not null default 'queued'
    check (generation_status in
      ('queued','running','rendered','uploaded','done','blocked',
      'WAITING_FOR_FREE_QUOTA','WAITING_FOR_FREE_GPU','waiting_for_free_quota','waiting_for_free_gpu','waiting','WAITING_FOR_LYRICS','WAITING_FOR_VOCAL_REVIEW','WAITING_FOR_LYRIC_ALIGNMENT','WAITING_FOR_MEDIA_REVIEW','QA_FAILED')),
  media_url text not null default '',
  generation_error text not null default '',
  payload jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
-- Owner-only ke liye malik ka column. App se insert ho toh default
-- auth.uid() bhar jayega; nightly service_role se likhta hai, wahan
-- owner_id null rehta hai aur woh row kisi login wale ko dikhti hi
-- nahi (owner-only se bhi sakht) — asal status app_state mein dikhta hai.
alter table public.generation_jobs
  add column if not exists owner_id uuid default auth.uid();
-- Purani table par lifecycle ke naye status (rendered/uploaded,
-- 14 Dec P0) check constraint mein nahi the — ledger insert wahi
-- girta. Idempotent: purana constraint hata kar naya lagao.
alter table public.generation_jobs
  drop constraint if exists generation_jobs_generation_status_check;
alter table public.generation_jobs
  add constraint generation_jobs_generation_status_check
  check (generation_status in
    ('queued','running','rendered','uploaded','done','blocked',
      'WAITING_FOR_FREE_QUOTA','WAITING_FOR_FREE_GPU','waiting_for_free_quota','waiting_for_free_gpu','waiting','WAITING_FOR_LYRICS','WAITING_FOR_VOCAL_REVIEW','WAITING_FOR_LYRIC_ALIGNMENT','WAITING_FOR_MEDIA_REVIEW','QA_FAILED'));
alter table public.generation_jobs enable row level security;
grant select, insert, update, delete on public.generation_jobs to authenticated;
revoke all on public.generation_jobs from anon, public;
drop policy if exists "owner only" on public.generation_jobs;
drop policy if exists "own jobs select" on public.generation_jobs;
drop policy if exists "own jobs insert" on public.generation_jobs;
drop policy if exists "own jobs update" on public.generation_jobs;
drop policy if exists "own jobs delete" on public.generation_jobs;
create policy "own jobs select" on public.generation_jobs
  for select to authenticated
  using (owner_id = auth.uid());
create policy "own jobs insert" on public.generation_jobs
  for insert to authenticated
  with check (owner_id = auth.uid());
create policy "own jobs update" on public.generation_jobs
  for update to authenticated
  using (owner_id = auth.uid())
  with check (owner_id = auth.uid());
create policy "own jobs delete" on public.generation_jobs
  for delete to authenticated
  using (owner_id = auth.uid());
create index if not exists generation_jobs_status_idx
  on public.generation_jobs (generation_status, created_at);
create index if not exists generation_jobs_owner_idx
  on public.generation_jobs (owner_id, created_at);

-- Signed-URL renewal ke liye bucket/path ledger mein bhi (asal sach
-- app_state ke media_bucket/media_path mein hai; ye sirf hisaab hai).
alter table public.generation_jobs
  add column if not exists media_bucket text not null default '';
alter table public.generation_jobs
  add column if not exists media_path text not null default '';
alter table public.generation_jobs
  add column if not exists media_expires_at timestamptz;

-- RLS LEGACY MIGRATION TAIYAARI (backup ke bina live par kuch NAHI):
-- 1. Pehle backup: Supabase dashboard > Database > Backups pakka karo,
--    ya SQL editor mein ye chalakar nateeja surakshit rakho:
--      create table if not exists public.app_state_backup_legacy as
--        select * from public.app_state where id = 'rishabh';
--    (ye line comment mein hai — jaan-bujh kar khud chalani hai)
-- 2. App se Sync karke user-id row par poora data dikhe, ek nightly
--    bhi usi row par likhe — tabhi neeche wala legacy-read hatao.
-- 3. Backup table tab tak rakho jab tak kuch din sab theek na chale.

-- Generated media ke liye private bucket (nightly upload karke signed
-- URL deta hai, 7 din). Public NAHI hai — signed link hi bahar jayega.
-- Bucket pehle se public ho toh bhi neeche wala upsert use private
-- kar dega (Batch24: pehle "do nothing" tha, public bucket public
-- hi reh jata).

-- Backend (service_role) ko bhi table permission chahiye — bina iske
-- nightly run 403 par fail hua tha (14 Dec asal run #1). RLS bypass
-- service_role khud karta hai, par GRANT alag se lagta hai.
grant select, insert, update, delete on public.app_state to service_role;
grant select, insert, update, delete on public.generation_jobs to service_role;

insert into storage.buckets (id, name, public)
values ('media-temp', 'media-temp', false),
       ('media-test', 'media-test', false)
on conflict (id) do update set public = false;

-- MIGRATION KE BAAD (upar kadam 3 pakka ho tabhi, pehle NAHI):
-- legacy-read hatana aur purani row saaf karna ho toh ye chalao:
--   drop policy if exists "own row select" on public.app_state;
--   create policy "own row select" on public.app_state
--     for select to authenticated using (id = auth.uid()::text);
--   -- delete from public.app_state where id = 'rishabh';
-- Delete wali line tabhi chalana jab user-id row par poora data
-- pakka dikh raha ho — wahi purani copy ka aakhri backup hai.

-- Asset registry (Phase 1.2, 14 Dec 2026): exact file ka SHA-256,
-- append-only. Wahi file dusre job/channel par dobara nahi jayegi;
-- approval isi SHA se bandha hai, file badli toh approval bekaar.
-- Ye SQL bhi Rishabh ko Supabase SQL editor mein chalana hai —
-- code se apne aap nahi chalta, chalaye bina ye table live nahi hai.
create table if not exists public.asset_registry (
  asset_id text primary key,
  sha256 text not null unique
    check (sha256 ~ '^sha256-[0-9a-f]{64}$'),
  channel text not null check (channel in ('snap','editing','ramtech')),
  job_id text not null default '',
  content_type text not null default '',
  source text not null default '',
  rights text not null default '',
  media_ref text not null default '',
  thumbnail_sha text not null default '',
  audio_sha text not null default '',
  metadata_sha text not null default '',
  owner_id uuid default auth.uid(),
  created_at timestamptz not null default now()
);
alter table public.asset_registry enable row level security;
grant select, insert on public.asset_registry to authenticated;
revoke update, delete on public.asset_registry from authenticated;
revoke all on public.asset_registry from anon, public;
grant select, insert on public.asset_registry to service_role;
revoke update, delete on public.asset_registry from service_role;
drop policy if exists "own assets select" on public.asset_registry;
drop policy if exists "own assets insert" on public.asset_registry;
create policy "own assets select" on public.asset_registry
  for select to authenticated using (owner_id = auth.uid());
create policy "own assets insert" on public.asset_registry
  for insert to authenticated with check (owner_id = auth.uid());
create index if not exists asset_registry_channel_idx
  on public.asset_registry (channel, created_at);

-- ============================================================
-- CLAUDE AUDIT HARDENING (15 Dec 2026) — Rishabh ke kadam
-- ============================================================
-- 1. PUBLIC SIGNUP BAND KARO (code se nahi hota, dashboard se hota hai):
--    Supabase dashboard > Authentication > Sign In / Providers >
--    Email > "Allow new users to sign up" OFF. App mein signup ka
--    code hai hi nahi (sirf password login), par dashboard par signup
--    khula ho toh koi bhi account bana kar authenticated ban sakta hai.
--    RLS own-row use Rishabh ki user-id row se rokta hai, LEKIN legacy
--    id='rishabh' row abhi har authenticated ko SELECT milti hai
--    (migration ke liye rakhi thi) — isliye signup band + legacy-read
--    hatana (upar MIGRATION KE BAAD wala hissa) dono zaroori hain.
-- 2. STORAGE: media-temp bucket private hai (public=false upar).
--    storage.objects par anon/authenticated ke liye koi policy NAHI
--    banani — policy na hona hi deny hai; nightly service_role se
--    upload karta hai aur app signed URL (7 din) se chalata hai.
--    Jaanch (SQL editor mein chalakar dekho, kuch badlega nahi):
--      select id, name, public from storage.buckets
--        where id = 'media-temp';   -- public = false aana chahiye
--      select policyname, roles, cmd from pg_policies
--        where schemaname = 'storage' and tablename = 'objects';
--    Agar wahan anon/authenticated ko select/insert dene wali koi
--    policy dikhe toh use drop karo (naam dekh kar, andaze se nahi).
-- 3. Ye SQL chalana Rishabh ka kadam hai; chalaye bina live haal
--    NOT VERIFIED hai.

-- ============================================================
-- BATCH24 SCHEMA HARDENING (15 Dec 2026) — Mercury draft
-- (docs/MERCURY-SCHEMA-SQL-15DEC.md) asal code se verify karke joda.
-- REJECT hue hisse (wajah ke saath, taaki dobara na judein):
-- - Gap1 "add column default auth.uid() error dega": galat —
--   auth.uid() function hai, subquery nahi; ADD COLUMN par volatile
--   default PostgreSQL mein chalta hai. Line jaisi hai waisi sahi.
-- - Gap3 session "SET search_path": sirf usi session par lagta hai,
--   kuch persist nahi hota; saare naam yahan public./storage./auth.
--   se qualified hain. Asal sudhaar neeche function-level
--   search_path = '' hai.
-- - Gap4 legacy 'rishabh' select turant hatana: jaan-bujh kar rakha
--   hai, migration pakka hone par hatane ka SQL upar comment mein
--   hai; abhi hataya toh sync tootega.
-- - Gap6 storage.objects ki saari anon/authenticated policy andha
--   drop: upar wala niyam hi sahi hai — naam dekh kar drop karo,
--   andaze se nahi (dusri policy bhi ud sakti hai).
-- ============================================================

-- updated_at trigger: UPDATE par samay aage badhe, par CAS token
-- suraksha ke saath. app.js / pipeline/supabase_sync.py updated_at ko
-- CAS token maante hain aur khud aage ka token likhte hain — client
-- ne token aage badhaya ho toh wahi rakho, nahi badhaya (purana ya
-- barabar) toh server samay se aage badhao, kabhi peeche nahi.
-- Draft ka seedha "new.updated_at = now()" client token ko kuchal
-- deta, isliye ye roop joda.
create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if new.updated_at <= old.updated_at then
    new.updated_at := greatest(now(), old.updated_at + interval '1 microsecond');
  end if;
  return new;
end;
$$;
drop trigger if exists trg_app_state_updated_at on public.app_state;
create trigger trg_app_state_updated_at
  before update on public.app_state
  for each row execute function public.set_updated_at();
drop trigger if exists trg_generation_jobs_updated_at on public.generation_jobs;
create trigger trg_generation_jobs_updated_at
  before update on public.generation_jobs
  for each row execute function public.set_updated_at();

-- generation_jobs.channel check (asset_registry par pehle se hai;
-- channel ke asal naam har jagah snap/editing/ramtech hi hain).
-- NOT VALID: purani galat row ho toh poora schema beech mein nahi
-- girega; nayi insert/update par bandish turant lagegi. Purani rows
-- saaf pakki hon tab khud chalao:
--   alter table public.generation_jobs
--     validate constraint generation_jobs_channel_check;
do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'generation_jobs_channel_check'
      and conrelid = 'public.generation_jobs'::regclass
  ) then
    alter table public.generation_jobs
      add constraint generation_jobs_channel_check
      check (channel in ('snap', 'editing', 'ramtech')) not valid;
  end if;
end $$;

-- asset_registry RLS owner_id = auth.uid() par chalta hai; usi par
-- index (generation_jobs_owner_idx jaisa roop).
create index if not exists asset_registry_owner_idx
  on public.asset_registry (owner_id, created_at);
