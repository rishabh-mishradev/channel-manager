-- Phase 5 schema migration DRAFT — NOT EXECUTED.
-- Rishabh ka SQL-editor kadam: pehle pre-check counts + backup,
-- phir ye chalao, constraint definition se verify karo, tabhi
-- PHASE5_NEW_STATUSES=true. Production par test row insert/delete nahi.
-- Pre-check: SELECT generation_status, count(*) FROM public.generation_jobs GROUP BY 1 ORDER BY 1;
alter table public.generation_jobs
  drop constraint if exists generation_jobs_generation_status_check;
alter table public.generation_jobs
  add constraint generation_jobs_generation_status_check
  check (generation_status in
    ('queued','running','rendered','uploaded','done','blocked','waiting',
     'WAITING_FOR_FREE_QUOTA','WAITING_FOR_FREE_GPU',
     'waiting_for_free_quota','waiting_for_free_gpu',
     'WAITING_FOR_LYRICS','WAITING_FOR_VOCAL_REVIEW',
     'WAITING_FOR_LYRIC_ALIGNMENT','QA_FAILED'));
-- Rollback warning: purana constraint lagane se pehle naye status
-- wali rows ko 'blocked' mein badalna hoga, warna rollback fail hoga.
-- Rows delete nahi karni. Backup bina migration nahi.
