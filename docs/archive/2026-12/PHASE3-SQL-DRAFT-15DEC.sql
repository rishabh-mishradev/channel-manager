-- Phase 3 novelty SQL DRAFT — 15 Dec 2026
-- YE LIVE NAHI CHALA HAI. Rishabh Supabase SQL editor mein khud
-- chalayega, tabhi. Additive hai: purani table/data delete nahi.
-- Chalane se pehle app_state ka backup/snapshot lena.
-- Note: abhi system state JSON (noveltyLedger/noveltyEvents/
-- noveltyReservations) par chalta hai; ye table uske baad ka
-- kadam hai, code abhi in table ko padhta/likhta NAHI hai.

create table if not exists public.novelty_events (
    seq bigint generated always as identity,
    event_id uuid primary key,
    creative_id uuid,
    channel text check (channel in ('snap', 'editing', 'ramtech')),
    event_type text check (event_type in (
        'CANDIDATE_CREATED', 'NOVELTY_CHECKED', 'NOVELTY_RESERVED',
        'GENERATION_STARTED', 'GENERATION_SUCCEEDED',
        'GENERATION_FAILED', 'RESERVATION_RELEASED',
        'RESERVATION_EXPIRED', 'EXPIRED', 'OWNER_APPROVED',
        'OWNER_REJECTED', 'OWNER_OVERRIDE', 'ASSET_CHANGED',
        'PUBLISHED', 'ARCHIVED', 'MIGRATION_IMPORTED',
        'MIGRATION_CONFLICT')),
    event_version int default 1,
    job_id text,
    reservation_id uuid,
    candidate_fingerprint jsonb,
    prior_event_id uuid,
    idempotency_key text unique,
    reason_code text,
    reason_detail text,
    actor_type text,
    actor_id text,
    payload_version int default 1,
    created_at timestamptz default now(),
    user_id uuid
);

create table if not exists public.novelty_reservations (
    reservation_id uuid primary key,
    creative_id uuid,
    channel text check (channel in ('snap', 'editing', 'ramtech')),
    job_id text,
    fingerprint_hash text,
    candidate_fingerprint jsonb,
    status text check (status in (
        'RESERVED', 'GENERATING', 'RELEASED', 'EXPIRED',
        'GENERATED', 'FAILED')),
    lease_owner text,
    lease_version int default 1,
    expires_at timestamptz,
    created_at timestamptz default now(),
    user_id uuid
);

-- ek channel+fingerprint par ek hi active reservation
create unique index if not exists ux_novelty_res_ch_fp
    on public.novelty_reservations (channel, fingerprint_hash)
    where status in ('RESERVED', 'GENERATING');

alter table public.novelty_events enable row level security;
alter table public.novelty_reservations enable row level security;

create policy owner_select_events on public.novelty_events
    for select to authenticated using (auth.uid() = user_id);
create policy owner_insert_events on public.novelty_events
    for insert to authenticated with check (auth.uid() = user_id);
create policy owner_select_res on public.novelty_reservations
    for select to authenticated using (auth.uid() = user_id);
create policy owner_insert_res on public.novelty_reservations
    for insert to authenticated with check (auth.uid() = user_id);
create policy owner_update_res on public.novelty_reservations
    for update to authenticated
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

grant select, insert on public.novelty_events to authenticated;
grant select, insert, update on public.novelty_reservations
    to authenticated;
-- service_role ko sirf inhi do table par (saari table par nahi)
grant select, insert, update on public.novelty_events to service_role;
grant select, insert, update on public.novelty_reservations
    to service_role;

revoke update, delete on public.novelty_events from authenticated;
revoke delete on public.novelty_reservations from authenticated;

-- RPC (reserve_novelty) abhi sketch hai, is draft mein nahi hai:
-- asal function tab banega jab code table par shift hoga, CAS
-- test ke saath. Aadha function live mat chalana.
