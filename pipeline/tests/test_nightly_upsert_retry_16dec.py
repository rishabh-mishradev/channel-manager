"""Transient Supabase state-write retry proof.

Runs the same boundary used by nightly_run: a completed generation has a
state dict ready for Approval, the first state write gets a real-world-style
503/timeout error, and only then may the next write succeed.  Validation and
CAS conflicts must not be retried.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nightly_run
import supabase_sync


class Client:
    def __init__(self, errors):
        self.errors = list(errors)
        self.calls = 0

    def upsert(self, state):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return {"ok": True, "cas_retries": 0}


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print("PASS", name)


state = {"posts": [{"id": "p-live-like", "status": "READY",
                    "media_url": "https://media.example/photo.jpg"}]}
sleeps = []
client = Client([RuntimeError("app_state likhna fail HTTP 503: upstream")])
result, meta = nightly_run._upsert_with_retry(
    client, state, sleep=lambda seconds: sleeps.append(seconds))
check("503 then successful Approval-state persistence retries once",
      result["ok"] is True and client.calls == 2
      and meta == {"attempts": 2, "retried": 1} and sleeps == [1])

client = Client([RuntimeError("app_state likhna fail HTTP 400: bad request")])
try:
    nightly_run._upsert_with_retry(client, state, sleep=lambda _: None)
    raise AssertionError("400 must raise")
except RuntimeError:
    pass
check("400 validation failure is not retried", client.calls == 1)

client = Client([supabase_sync.SupabaseConflictError("CAS conflict")])
try:
    nightly_run._upsert_with_retry(client, state, sleep=lambda _: None)
    raise AssertionError("CAS conflict must raise")
except supabase_sync.SupabaseConflictError:
    pass
check("CAS conflict is not hidden by transport retry", client.calls == 1)
