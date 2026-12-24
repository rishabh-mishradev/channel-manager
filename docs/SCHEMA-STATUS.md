# Schema status (C40/C41/C52, 24 Dec 2026)

**NOT VERIFIED (live):** schema.sql Supabase par applied hai ya nahi,
signup band hai ya nahi, legacy `id='rishabh'` row migrate hui ya
nahi — ye repo se pakka nahi hota. Live jaanch Rishabh ke saath
hogi; tab tak koi daava nahi.

Jaanch query (Supabase SQL editor mein chalao, nateeja tareekh ke
saath yahan likho):

```sql
select policyname, cmd, qual from pg_policies
where schemaname='public' and tablename='app_state';
select id from public.app_state;
```

Legacy-read (`id = 'rishabh'` select policy) tabhi hategi jab
upar ki jaanch se pakka ho ki data user-id row par aa gaya hai —
pehle hatane se app ka data band ho sakta hai. Signup-off ka saboot
Supabase Auth settings se milega, repo se nahi.
