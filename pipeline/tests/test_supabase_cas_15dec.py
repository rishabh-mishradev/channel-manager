"""Defect 6 Supabase CAS fault-injection (15 Dec 2026, offline).

Fake PostgREST asal Postgres vyavhaar ki nakal karta hai:
  PATCH app_state?id=eq.X&updated_at=eq.T  -> ek atomic
  UPDATE ... WHERE id=X AND updated_at=T; match na ho toh 200 [].
  POST ignore-duplicates+representation   -> row ho toh 201 [],
  na ho toh insert karke 201 [row].
Beech mein doosra writer (app) ghusakar conflict, rebase, retry,
row-delete, race-insert aur persistent conflict jaancha jata hai.
Network bilkul nahi, posting taale chhue nahi.
"""
import copy
import json
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import supabase_sync

PASS = FAIL = 0


def chk(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS", name)
    else:
        FAIL += 1
        print("FAIL", name)


ENV = {"SUPABASE_URL": "https://example.supabase.co",
       "SUPABASE_SERVICE_ROLE_KEY": "sb_secret_TEST_do_not_print"}
ROW = "11111111-2222-3333-4444-555555555555"
T0 = "2026-12-15T01:00:00.000000+00:00"


class FakePostgrest:
    """Ek row wali app_state table + beech-mein-writer hook."""

    def __init__(self, row=None):
        self.row = copy.deepcopy(row) if row else None
        self.calls = []
        self.before_write = None   # callable(fake) har write se pehle

    def other_writer(self, data, token="2026-12-15T01:00:01.123Z"):
        self.row = {"id": ROW, "data": copy.deepcopy(data),
                    "updated_at": token}

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, headers, body))
        parsed = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(parsed.query)
        if method == "GET":
            if self.row is None:
                return 200, "[]"
            want = (qs.get("id") or [None])[0]
            if want and want != "eq." + self.row["id"]:
                return 200, "[]"
            return 200, json.dumps([self.row])
        if self.before_write:
            hook, self.before_write = self.before_write, None
            hook(self)
        payload = json.loads(body.decode())
        if method == "POST":
            if self.row is not None:
                return 201, "[]"          # ignore-duplicates
            self.row = {"id": payload["id"], "data": payload["data"],
                        "updated_at": payload["updated_at"]}
            return 201, json.dumps([self.row])
        if method == "PATCH":
            want_id = (qs.get("id") or [""])[0][3:]
            want_ts = (qs.get("updated_at") or [""])[0][3:]
            if (self.row is None or self.row["id"] != want_id
                    or str(self.row["updated_at"]) != want_ts):
                return 200, "[]"          # CAS mismatch: zero row
            self.row = {"id": want_id, "data": payload["data"],
                        "updated_at": payload["updated_at"]}
            return 200, json.dumps([self.row])
        return 405, ""


def client(fake, env=None):
    return supabase_sync.SupabaseState(env=env or dict(ENV), opener=fake)


def main():
    base = {"posts": [{"id": "p1", "status": "IDEA", "title": "purana"}],
            "postingFinalOk": True, "nightlyPrompts": [],
            "usage": {"groq": {"calls": 5, "last": "t0"}},
            "updatedAt": "2026-12-15T01:00:00Z"}

    # 1. CAS success: PATCH filter mein padha token, doosri likhai
    #    naye token se, POST merge-duplicates kabhi nahi
    fake = FakePostgrest({"id": ROW, "data": base, "updated_at": T0})
    c = client(fake)
    state = c.fetch()
    state["nightlyPrompts"] = [{"id": "n1"}]
    r1 = c.upsert(state)
    state["nightlyPrompts"] = [{"id": "n1"}, {"id": "n2"}]
    r2 = c.upsert(state)
    methods = [m for m, *_ in fake.calls]
    patch_urls = [u for m, u, *_ in fake.calls if m == "PATCH"]
    chk("CAS PATCH gaya, blind POST nahi",
        # egress jad-fix: pehle meta GET, phir data GET
        methods == ["GET", "GET", "PATCH", "PATCH"] and r1["ok"] and r2["ok"])
    chk("pehle PATCH mein fetched token filter",
        "updated_at=eq." + urllib.parse.quote(T0, safe="") in patch_urls[0])
    chk("doosra PATCH naye token se (cache pin)",
        patch_urls[0] != patch_urls[1]
        and fake.row["data"]["nightlyPrompts"][1]["id"] == "n2")
    chk("naya token microsecond, purane se aage",
        supabase_sync._parse_ts(fake.row["updated_at"])
        > supabase_sync._parse_ts(T0)
        and not str(fake.row["updated_at"]).endswith(".000000Z"))

    # 2. Conflict + rebase: app ne postingFinalOk band kiya, post
    #    approve kiya, naya post joda; nightly ne prompt + usage badhaya
    fake = FakePostgrest({"id": ROW, "data": base, "updated_at": T0})
    c = client(fake)
    state = c.fetch()
    state["nightlyPrompts"] = [{"id": "n1"}]
    state["usage"]["groq"]["calls"] = 8
    state["posts"][0]["generation_status"] = "done"

    def app_writer(f):
        d = copy.deepcopy(base)
        d["postingFinalOk"] = False
        d["posts"][0]["status"] = "APPROVED"
        d["posts"].append({"id": "p2", "status": "IDEA"})
        d["usage"]["groq"]["calls"] = 6
        f.other_writer(d)
    fake.before_write = app_writer
    r = c.upsert(state)
    saved = fake.row["data"]
    chk("conflict par rebase-retry safal", r["ok"] and r["cas_retries"] == 1)
    chk("postingFinalOk fresh (band) jeeta, nightly ne taala nahi khola",
        saved["postingFinalOk"] is False)
    chk("post ke alag field dono bache (APPROVED + done)",
        saved["posts"][0]["status"] == "APPROVED"
        and saved["posts"][0]["generation_status"] == "done")
    chk("app ka naya post + nightly prompt dono bache",
        any(p["id"] == "p2" for p in saved["posts"])
        and saved["nightlyPrompts"] == [{"id": "n1"}])
    chk("usage delta merge 6+(8-5)=9",
        saved["usage"]["groq"]["calls"] == 9)
    chk("caller state wahin sync (agla persist purana nahi)",
        state["postingFinalOk"] is False
        and any(p["id"] == "p2" for p in state["posts"]))

    # 3. Ek hi field takkar: fresh jeete + note
    fake = FakePostgrest({"id": ROW, "data": base, "updated_at": T0})
    c = client(fake)
    state = c.fetch()
    state["posts"][0]["title"] = "nightly wala"
    fake.before_write = lambda f: f.other_writer(
        {**copy.deepcopy(base),
         "posts": [{"id": "p1", "status": "IDEA", "title": "owner wala"}]})
    r = c.upsert(state)
    chk("same-field takkar fresh jeeta + note",
        fake.row["data"]["posts"][0]["title"] == "owner wala"
        and any("title" in n for n in r["rebase_notes"]))

    # 4. App ki generationQueue khoyi nahi: generation_jobs mein fold
    fake = FakePostgrest({"id": ROW, "data": base, "updated_at": T0})
    c = client(fake)
    state = c.fetch()
    state["nightlyPrompts"] = [{"id": "n1"}]
    fake.before_write = lambda f: f.other_writer(
        {**copy.deepcopy(base),
         "generationQueue": [{"id": "q1", "status": "queued"}]})
    c.upsert(state)
    chk("fresh generationQueue generation_jobs mein bachi",
        any(j["id"] == "q1"
            for j in fake.row["data"].get("generation_jobs") or [])
        and "generationQueue" not in fake.row["data"])

    # 5. Persistent conflict: har baar doosra writer, bounded retry
    #    ke baad SupabaseConflictError, andha overwrite nahi
    fake = FakePostgrest({"id": ROW, "data": base, "updated_at": T0})
    c = client(fake)
    state = c.fetch()
    state["nightlyPrompts"] = [{"id": "n1"}]
    bump = {"n": 0}

    def always(f):
        bump["n"] += 1
        d = copy.deepcopy(base)
        d["updatedAt"] = f"writer-{bump['n']}"
        f.other_writer(d, token=f"2026-12-15T01:00:0{bump['n']}.5Z")
        f.before_write = always
    fake.before_write = always
    try:
        c.upsert(state)
        chk("persistent conflict error", False)
    except supabase_sync.SupabaseConflictError:
        chk("persistent conflict SupabaseConflictError", True)
    chk("bounded retry (1+3 write koshish)",
        len([m for m, *_ in fake.calls if m == "PATCH"]) == 4)
    chk("doosre writer ka data kuchla nahi",
        fake.row["data"]["updatedAt"].startswith("writer-")
        and fake.row["data"]["nightlyPrompts"] == [])

    # 6. Row delete: conflict error, chup-chaap dobara nahi bani
    fake = FakePostgrest({"id": ROW, "data": base, "updated_at": T0})
    c = client(fake)
    state = c.fetch()
    fake.before_write = lambda f: setattr(f, "row", None)
    try:
        c.upsert(state)
        chk("row delete error", False)
    except supabase_sync.SupabaseConflictError:
        chk("row delete SupabaseConflictError", True)
    chk("delete hui row dobara nahi bani", fake.row is None)

    # 7. Pehli likhai insert-if-absent; race insert par rebase
    fake = FakePostgrest(None)
    c = client(fake, env=dict(ENV, SUPABASE_STATE_ROW_ID=ROW))
    r = c.upsert({"nightlyPrompts": [{"id": "n1"}],
                  "postingFinalOk": True})
    chk("row na ho toh insert safal",
        r["ok"] and fake.row["data"]["nightlyPrompts"])
    fake = FakePostgrest(None)
    c = client(fake, env=dict(ENV, SUPABASE_STATE_ROW_ID=ROW))
    c.fetch()
    fake.before_write = lambda f: f.other_writer(
        {"posts": [{"id": "p9"}], "postingFinalOk": False})
    r = c.upsert({"nightlyPrompts": [{"id": "n1"}],
                  "postingFinalOk": True})
    chk("race insert kuchla nahi, rebase se dono bache",
        r["ok"] and r["cas_retries"] == 1
        and fake.row["data"]["posts"] == [{"id": "p9"}]
        and fake.row["data"]["postingFinalOk"] is False
        and fake.row["data"]["nightlyPrompts"] == [{"id": "n1"}])

    # 8. Caller integration: reply persist (attempting) conflict ke
    #    baad bhi safal, ledger entry fresh data ke saath bachi
    fake = FakePostgrest({"id": ROW, "data": base, "updated_at": T0})
    c = client(fake)
    state = c.fetch()
    state["replyLedger"] = [{"id": "r1", "status": "attempting"}]
    fake.before_write = lambda f: f.other_writer(
        {**copy.deepcopy(base), "postingFinalOk": False})
    persist = c.upsert           # nightly_run persist=client.upsert
    r = persist(state)
    chk("reply persist conflict-rebase se safal",
        r["ok"]
        and fake.row["data"]["replyLedger"][0]["status"] == "attempting"
        and fake.row["data"]["postingFinalOk"] is False)

    # 9. on_status raasta: baar-baar upsert ek hi client se
    fake = FakePostgrest({"id": ROW, "data": base, "updated_at": T0})
    c = client(fake)
    state = c.fetch()
    for status in ("running", "done"):
        state["generation_jobs"] = [{"id": "j1",
                                     "generation_status": status}]
        c.upsert(state)          # on_status=lambda st: client.upsert(st)
    chk("on_status baar-baar CAS safal",
        fake.row["data"]["generation_jobs"][0]["generation_status"]
        == "done")

    # 10. Malformed PATCH jawab fail-closed, retry-andha nahi
    fake = FakePostgrest({"id": ROW, "data": base, "updated_at": T0})
    c = client(fake)
    c.fetch()
    orig = fake.__call__

    def bad(method, url, headers, body):
        if method == "PATCH":
            return 200, "<html>proxy error</html>"
        return orig(method, url, headers, body)
    c.opener = bad
    try:
        c.upsert({"posts": []})
        chk("malformed jawab error", False)
    except RuntimeError:
        chk("malformed jawab RuntimeError fail-closed", True)

    # 11. Unknown key takkar fresh + note; nightly* takkar local
    notes = []
    merged = supabase_sync._rebase_state(
        {"foo": 1, "nightlyPackBuilt": "a"},
        {"foo": 2, "nightlyPackBuilt": "local"},
        {"foo": 3, "nightlyPackBuilt": "fresh"}, notes)
    chk("unknown takkar fresh, nightly takkar local, note dono",
        merged["foo"] == 3 and merged["nightlyPackBuilt"] == "local"
        and len(notes) == 2)

    print(f"TOTAL {PASS} pass {FAIL} fail")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
