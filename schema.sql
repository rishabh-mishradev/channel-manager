-- Management App cloud table (Supabase free). Run once in Supabase SQL editor.
create table if not exists public.app_state (
  id text primary key,
  data jsonb not null,
  updated_at timestamptz not null default now()
);
alter table public.app_state enable row level security;
-- Policy ke saath table permission bhi zaroori hai, warna login sahi hone par bhi sync 403 dega.
grant select, insert, update, delete on public.app_state to authenticated;
-- Single user: login ke baad hi padhna/likhna. Policy apne user id se badlo.
create policy "owner only" on public.app_state
  for all using (auth.uid() is not null) with check (auth.uid() is not null);
